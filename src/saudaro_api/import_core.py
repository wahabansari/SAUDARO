"""Bulk product upload (docs/backend-module5.md section 5.7): file safety, row rules, duplicates and publishing.

Rows are checked one by one and the seller fixes the red ones. Picture links are never fetched (conflict 7).
"""

import csv
import io
import re
import zipfile
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import filetype
from openpyxl import Workbook, load_workbook
from rapidfuzz import fuzz
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import entitlements as ent
from saudaro_api import media
from saudaro_api.errors import AppError
from saudaro_api.invoice_calc import INCOTERMS
from saudaro_api.models_m2 import Category, Product
from saudaro_api.models_m5 import ImportJob, ImportRow
from saudaro_api.money import CURRENCIES
from saudaro_api.textutil import clean_text, unique_slug

MAX_BYTES = 5 * media.MB
MAX_ROWS = 500
BATCH = 50
MAX_ENTRIES = 200
MAX_UNCOMPRESSED = 40 * media.MB
MAX_RATIO = 100
UNITS = ("MT", "kg", "piece", "carton")
DUPLICATE_SCORE = 92
JOB_DAYS = 7
REQUIRED = ("name", "category", "price", "unit", "moq", "incoterm")
HEADERS = (
    "name",
    "category",
    "hs_code",
    "price",
    "currency",
    "unit",
    "moq",
    "incoterm",
    "description",
    "picture_links",
)
PRICE = re.compile(r"^\d{1,12}(\.\d{1,2})?$")
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
XLSX_MIME = media.XLSX


def file_invalid(message: str = "Upload the template as .xlsx or .csv, up to 5 MB.") -> AppError:
    return AppError("IMPORT_FILE_INVALID", message, 422)


def safe_cell(value: Any) -> str:
    """CSV cells that a spreadsheet would run as a formula are quoted with a leading apostrophe (conflict 11)."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(FORMULA_START) else text


# ------------------------------------------------------------------ reading the file
def _check_zip(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            if len(infos) > MAX_ENTRIES or sum(i.file_size for i in infos) > MAX_UNCOMPRESSED:
                raise file_invalid("This file is too large once opened.")
            for i in infos:
                name = i.filename
                if name.startswith(("/", "\\")) or ".." in name.split("/"):
                    raise file_invalid()
                if "vbaProject" in name or name.startswith("xl/externalLinks/"):
                    raise file_invalid("Files with macros or links to other files are not allowed.")
                if i.compress_size and i.file_size / i.compress_size > MAX_RATIO:
                    raise file_invalid("This file is not a normal spreadsheet.")
            types = (
                z.read("[Content_Types].xml").decode("utf-8", "ignore")
                if "[Content_Types].xml" in infos_names(infos)
                else ""
            )
            if "macroEnabled" in types:
                raise file_invalid("Files with macros are not allowed. Save it as .xlsx.")
    except zipfile.BadZipFile:
        raise file_invalid() from None


def infos_names(infos: list[zipfile.ZipInfo]) -> set[str]:
    return {i.filename for i in infos}


def _xlsx_rows(data: bytes) -> list[list[str]]:
    _check_zip(data)
    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise file_invalid() from None
    try:
        sheet = book.worksheets[0]
        out: list[list[str]] = []
        for row in sheet.iter_rows(values_only=True, max_row=MAX_ROWS + 20):
            out.append([_cell(v) for v in row])
        return out
    finally:
        book.close()


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _csv_rows(data: bytes) -> list[list[str]]:
    if b"\x00" in data[:4096]:
        raise file_invalid()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    sample = text[:4096]
    delimiter = ";" if sample.count(";") > sample.count(",") else ","
    return [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter)]


def read_table(data: bytes) -> list[dict[str, str]]:
    """Header + data rows as dicts. Raises the IMPORT_* errors of the doc; blank lines are skipped."""
    kind = filetype.guess(data[:8192])
    if kind is not None and kind.mime == XLSX_MIME:
        grid = _xlsx_rows(data)
    elif kind is None:
        grid = _csv_rows(data)
    else:
        raise file_invalid()
    grid = [r for r in grid if any(c for c in r)]
    if not grid:
        raise file_invalid("The file is empty.")
    header = [c.strip().lower().replace(" ", "_") for c in grid[0]]
    missing = [h for h in REQUIRED if h not in header]
    if missing:
        raise AppError(
            "IMPORT_HEADER_INVALID", "Use the template: some columns are missing.", 422, extra={"missing": missing}
        )
    body = grid[1:]
    if len(body) > MAX_ROWS:
        raise AppError(
            "IMPORT_TOO_MANY_ROWS", f"A file can have {MAX_ROWS} products at most.", 422, extra={"rows": len(body)}
        )
    return [{h: (r[i] if i < len(r) else "") for i, h in enumerate(header) if h} for r in body]


# ------------------------------------------------------------------ rows
async def category_map(session: AsyncSession) -> dict[str, str]:
    rows = (await session.execute(select(Category.slug, Category.name).where(Category.is_active.is_(True)))).all()
    out = {slug.lower(): slug for slug, _ in rows}
    out.update({name.lower(): slug for slug, name in rows})
    return out


def check_row(
    raw: dict[str, str], categories: dict[str, str], seen: list[str], existing: list[str]
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """(parsed values, errors). A row with no errors is ok."""
    errors: list[dict[str, str]] = []

    def bad(field: str, message: str) -> None:
        errors.append({"field": field, "message": message})

    name = clean_text(raw.get("name", ""))
    if not 3 <= len(name) <= 140:
        bad("name", "The name needs 3 to 140 characters.")
    elif name.startswith(FORMULA_START):
        bad("name", "A name cannot start with =, +, - or @.")
    category = categories.get(raw.get("category", "").strip().lower())
    if category is None:
        bad("category", "Use a category from the list in the template.")
    hs = re.sub(r"[.\s]", "", raw.get("hs_code", ""))
    if hs and not re.fullmatch(r"\d{6,10}", hs):
        bad("hs_code", "An HS code has 6 to 10 digits.")
    price = raw.get("price", "").strip()
    if not PRICE.fullmatch(price) or Decimal(price) <= 0:
        bad("price", "Write the price as a plain number, like 450 or 450.50.")
    currency = (raw.get("currency", "") or "USD").strip().upper()
    if currency not in CURRENCIES:
        bad("currency", "Choose a supported currency.")
    unit = next((u for u in UNITS if u.lower() == raw.get("unit", "").strip().lower()), None)
    if unit is None:
        bad("unit", "Use MT, kg, piece or carton.")
    moq = raw.get("moq", "").strip()
    try:
        moq_value = Decimal(moq)
        if not moq_value.is_finite() or moq_value <= 0 or moq_value >= Decimal("1e11"):
            raise InvalidOperation
    except InvalidOperation:
        bad("moq", "The minimum order must be a number above 0.")
    incoterm = raw.get("incoterm", "").strip().upper()
    if incoterm not in INCOTERMS:
        bad("incoterm", "Use an Incoterm such as FOB or CIF.")
    description = clean_text(raw.get("description", ""))[:2000]
    if name and len(name) >= 3 and not any(e["field"] == "name" for e in errors):
        for other in (*seen, *existing):
            if fuzz.token_set_ratio(name.lower(), other.lower()) > DUPLICATE_SCORE:
                bad("name", f"This looks like a duplicate of “{other[:60]}”. Change the name or skip the row.")
                break
    parsed = {
        "name": name, "category_slug": category, "hs_code": hs or None, "price": price, "currency": currency,
        "unit": unit, "moq": moq, "incoterm": incoterm, "description": description or None,
    }  # fmt: skip
    return parsed, errors


async def parse_into_job(session: AsyncSession, job: ImportJob, rows: list[dict[str, str]]) -> None:
    categories = await category_map(session)
    existing = [
        str(t)
        for t in (
            await session.execute(
                select(Product.title).where(Product.company_id == job.company_id, Product.status != "removed")
            )
        ).scalars()
    ]
    seen: list[str] = []
    ok = bad = 0
    for n, raw in enumerate(rows, start=1):
        parsed, errors = check_row(raw, categories, seen, existing)
        if not errors:
            seen.append(parsed["name"])
        session.add(
            ImportRow(
                job_id=job.id,
                row_no=n,
                raw={k: v[:500] for k, v in raw.items()},
                parsed=parsed,
                status="error" if errors else "ok",
                errors=errors,
            )
        )
        ok, bad = ok + (not errors), bad + bool(errors)
    job.total_rows, job.ok_rows, job.error_rows = len(rows), ok, bad
    job.status = "ready"
    job.expires_at = datetime.now(UTC) + timedelta(days=JOB_DAYS)
    await session.flush()


async def recount(session: AsyncSession, job: ImportJob) -> None:
    counts = dict(
        (
            await session.execute(
                select(ImportRow.status, func.count()).where(ImportRow.job_id == job.id).group_by(ImportRow.status)
            )
        ).all()
    )
    job.ok_rows, job.error_rows = int(counts.get("ok", 0)), int(counts.get("error", 0))
    job.published_rows = int(counts.get("published", 0))
    job.updated_at = datetime.now(UTC)
    await session.flush()


async def refix_row(session: AsyncSession, job: ImportJob, row: ImportRow, changes: dict[str, str]) -> ImportRow:
    raw = {**row.raw, **{k: v for k, v in changes.items() if v is not None}}
    others = [
        str(r.parsed.get("name"))
        for r in (
            await session.execute(
                select(ImportRow).where(
                    ImportRow.job_id == job.id,
                    ImportRow.status.in_(("ok", "published")),
                    ImportRow.row_no != row.row_no,
                )
            )
        ).scalars()
    ]
    existing = [
        str(t)
        for t in (
            await session.execute(
                select(Product.title).where(Product.company_id == job.company_id, Product.status != "removed")
            )
        ).scalars()
    ]
    parsed, errors = check_row(raw, await category_map(session), others, existing)
    row.raw, row.parsed, row.errors = raw, parsed, errors
    row.status = "error" if errors else "ok"
    await session.flush()
    await recount(session, job)
    return row


# ------------------------------------------------------------------ publishing
async def check_capacity(session: AsyncSession, job: ImportJob, adding: int) -> None:
    limit = (await ent.plan_of(session, job.company_id)).limits.get("listings")
    if limit is None:
        return
    used = int(
        (
            await session.execute(
                select(func.count()).where(Product.company_id == job.company_id, Product.status != "removed")
            )
        ).scalar_one()
    )
    if used + adding > int(limit):
        raise AppError("LISTING_LIMIT", f"Your plan allows {limit} listings. Upgrade or publish fewer.", 402,
                       extra={"limit": int(limit), "used": used, "can_publish": max(0, int(limit) - used)})  # fmt: skip


async def create_products(
    session: AsyncSession, job: ImportJob, rows: list[ImportRow], category_ids: dict[str, str]
) -> int:
    """Creates each product as a draft (pictures are added in the editor, then it goes live there)."""
    made = 0
    for row in rows:
        p = row.parsed

        async def taken(slug: str) -> bool:
            return (
                await session.execute(
                    select(Product.id).where(Product.company_id == job.company_id, Product.slug == slug)
                )
            ).first() is not None

        slug = await unique_slug(p["name"], taken, max_length=100)
        pid = (
            await session.execute(
                insert(Product)
                .values(
                    company_id=job.company_id,
                    slug=slug,
                    title=p["name"],
                    description=p["description"],
                    category_id=category_ids[p["category_slug"]],
                    hs_code=p["hs_code"],
                    price_min=Decimal(p["price"]),
                    price_currency=p["currency"],
                    moq_qty=Decimal(p["moq"]),
                    moq_unit=p["unit"],
                    incoterms=[p["incoterm"]],
                    status="draft",
                    import_job_id=job.id,
                )
                .returning(Product.id)
            )
        ).scalar_one()
        row.status, row.product_id = "published", pid
        made += 1
    await session.flush()
    return made


async def category_ids(session: AsyncSession) -> dict[str, str]:
    return {str(s): str(i) for s, i in (await session.execute(select(Category.slug, Category.id))).all()}


# ------------------------------------------------------------------ template and error report
def template_rows() -> list[list[str]]:
    return [
        list(HEADERS),
        ["Basmati rice 1121", "rice", "100630", "950", "USD", "MT", "25", "FOB", "Extra long grain, 2025 crop", ""],
    ]


def template_xlsx() -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Products"
    for row in template_rows():
        sheet.append(row)
    help_sheet = book.create_sheet("Help")
    for line in (
        ["Column", "Rule"], ["name", "3 to 140 characters"], ["category", "a category name or slug"],
        ["hs_code", "6 to 10 digits, optional"], ["price", "plain number, no symbols"],
        ["unit", ", ".join(UNITS)], ["moq", "minimum order, a number above 0"], ["incoterm", ", ".join(INCOTERMS)],
        ["picture_links", "ignored: add pictures after the upload"],
    ):  # fmt: skip
        help_sheet.append(line)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def template_csv() -> bytes:
    out = io.StringIO()
    csv.writer(out).writerows(template_rows())
    return out.getvalue().encode("utf-8-sig")


def errors_csv(rows: list[ImportRow]) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["row", "problems", *HEADERS])
    for r in rows:
        problems = "; ".join(f"{e['field']}: {e['message']}" for e in r.errors)
        writer.writerow([r.row_no, safe_cell(problems), *(safe_cell(r.raw.get(h, "")) for h in HEADERS)])
    return out.getvalue().encode("utf-8-sig")
