"""Bulk product upload (docs/backend-module5.md section 6.3)."""

import contextlib
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Query, Response, UploadFile
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from saudaro_api import import_core as imp
from saudaro_api import media, ratelimit
from saudaro_api import order_base as ob
from saudaro_api.access import StoreAny, StoreEditor, throttle_subject
from saudaro_api.deps import DbSession, Svc
from saudaro_api.errors import AppError
from saudaro_api.models_m5 import ImportJob, ImportRow
from saudaro_api.rfq_core import field_errors, not_found, uuid_or_404
from saudaro_api.schemas_m5 import ImportPublishIn, ImportRowPatchIn
from saudaro_api.storage import DEAL_BUCKET, StorageUnavailable


async def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/v1/product-imports", tags=["imports"], dependencies=[Depends(no_store)])
XLSX = "attachment; filename=saudaro-products-template.xlsx"


def job_out(j: ImportJob) -> dict[str, Any]:
    return {
        "id": j.id, "status": j.status, "original_name": j.original_name, "total_rows": j.total_rows,
        "ok_rows": j.ok_rows, "error_rows": j.error_rows, "published_rows": j.published_rows,
        "fail_reason": j.fail_reason, "expires_at": j.expires_at, "created_at": j.created_at,
    }  # fmt: skip


def row_out(r: ImportRow) -> dict[str, Any]:
    return {"row_no": r.row_no, "status": r.status, "values": r.parsed, "raw": r.raw, "errors": r.errors,
            "product_id": r.product_id}  # fmt: skip


async def own_job(session: DbSession, job_id: str, company_id: str, *, lock: bool = False) -> ImportJob:
    stmt = select(ImportJob).where(ImportJob.id == uuid_or_404(job_id), ImportJob.company_id == company_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    job = (await session.execute(stmt)).scalar_one_or_none()
    if job is None or job.status == "expired":
        raise not_found()
    return job


@router.get("/template.xlsx")
async def template_xlsx(member: StoreAny) -> Response:
    return Response(imp.template_xlsx(), media_type=imp.XLSX_MIME, headers={"Content-Disposition": XLSX})


@router.get("/template.csv")
async def template_csv(member: StoreAny) -> Response:
    return Response(imp.template_csv(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=saudaro-products-template.csv"})  # fmt: skip


@router.get("")
async def list_jobs(member: StoreAny, session: DbSession) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(ImportJob)
            .where(ImportJob.company_id == member.company_id, ImportJob.status != "expired")
            .order_by(ImportJob.created_at.desc())
            .limit(20)
        )
    ).scalars()
    return {"items": [job_out(j) for j in rows]}


@router.post("", status_code=201)
async def create_job(
    file: Annotated[UploadFile, File()], member: StoreEditor, session: DbSession, svc: Svc
) -> dict[str, Any]:
    await throttle_subject(svc, ratelimit.IMPORT_JOBS, member.company_id)
    data = await media.read_limited(file, imp.MAX_BYTES)
    table = await run_in_threadpool(imp.read_table, data)
    job = ImportJob(company_id=member.company_id, created_by=member.user_id, status="parsing",
                    original_name=media.display_name(file.filename), file_sha256=media.sha256(data))  # fmt: skip
    session.add(job)
    await session.flush()
    job.file_path = f"imports/{member.company_id}/{job.id}"
    try:
        await svc.storage.put(DEAL_BUCKET, job.file_path, data, "application/octet-stream")
    except StorageUnavailable:
        raise AppError("STORAGE_UNAVAILABLE", "File storage is not available. Please try again shortly.", 503) from None
    await imp.parse_into_job(session, job, table)
    return job_out(job)


@router.get("/{job_id}")
async def get_job(job_id: str, member: StoreAny, session: DbSession) -> dict[str, Any]:
    return job_out(await own_job(session, job_id, member.company_id))


@router.get("/{job_id}/rows")
async def get_rows(
    job_id: str, member: StoreAny, session: DbSession, status: Annotated[str | None, Query(pattern="^(ok|error|published|skipped)$")] = None,
    after: Annotated[int, Query(ge=0)] = 0, limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, Any]:  # fmt: skip
    job = await own_job(session, job_id, member.company_id)
    stmt = select(ImportRow).where(ImportRow.job_id == job.id, ImportRow.row_no > after)
    if status:
        stmt = stmt.where(ImportRow.status == status)
    rows = list((await session.execute(stmt.order_by(ImportRow.row_no).limit(limit + 1))).scalars())
    more = len(rows) > limit
    return {"items": [row_out(r) for r in rows[:limit]], "next_after": rows[limit - 1].row_no if more else None}


async def _row(session: DbSession, job: ImportJob, n: int) -> ImportRow:
    row = (
        await session.execute(
            select(ImportRow).where(ImportRow.job_id == job.id, ImportRow.row_no == n).with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found()
    return row


@router.patch("/{job_id}/rows/{row_no}")
async def patch_row(
    job_id: str, row_no: int, body: ImportRowPatchIn, member: StoreEditor, session: DbSession
) -> dict[str, Any]:
    job = await own_job(session, job_id, member.company_id, lock=True)
    if job.status != "ready":
        raise ob.conflict("IMPORT_NOT_READY", "This upload cannot be edited now.")
    row = await _row(session, job, row_no)
    if row.status in ("published", "skipped"):
        raise ob.conflict("ROW_NOT_OK", "This row is already done.", 422)
    changes = {
        ("name" if k == "name" else k): v for k, v in body.model_dump(exclude_unset=True).items() if v is not None
    }
    await imp.refix_row(session, job, row, changes)
    return row_out(row)


@router.post("/{job_id}/rows/{row_no}/skip")
async def skip_row(job_id: str, row_no: int, member: StoreEditor, session: DbSession) -> dict[str, Any]:
    job = await own_job(session, job_id, member.company_id, lock=True)
    if job.status != "ready":
        raise ob.conflict("IMPORT_NOT_READY", "This upload cannot be edited now.")
    row = await _row(session, job, row_no)
    if row.status == "published":
        raise ob.conflict("ROW_NOT_OK", "This product was already created.", 422)
    row.status = "skipped"
    await session.flush()
    await imp.recount(session, job)
    return row_out(row)


@router.post("/{job_id}/publish")
async def publish(job_id: str, body: ImportPublishIn, member: StoreEditor, session: DbSession) -> dict[str, Any]:
    job = await own_job(session, job_id, member.company_id, lock=True)
    if job.status not in ("ready", "done"):
        raise ob.conflict("IMPORT_NOT_READY", "This upload is not ready.")
    rows = list(
        (
            await session.execute(select(ImportRow).where(ImportRow.job_id == job.id).order_by(ImportRow.row_no))
        ).scalars()
    )
    errors = [r.row_no for r in rows if r.status == "error"]
    if errors and not body.only_ok:
        raise AppError("ROW_NOT_OK", "Fix or skip the rows with problems first.", 422, extra={"rows": errors[:50]})
    todo = [r for r in rows if r.status == "ok"]
    if not todo:
        raise field_errors([{"field": "rows", "message": "There is nothing to create."}])
    await imp.check_capacity(session, job, len(todo))
    cats = await imp.category_ids(session)
    job.status = "publishing"
    for start in range(0, len(todo), imp.BATCH):
        async with session.begin_nested():
            await imp.create_products(session, job, todo[start : start + imp.BATCH], cats)
    job.status = "done"
    job.updated_at = datetime.now(UTC)
    await imp.recount(session, job)
    return {**job_out(job), "created": len(todo), "needs_pictures": len(todo)}


@router.get("/{job_id}/errors.csv")
async def errors_csv(job_id: str, member: StoreAny, session: DbSession) -> Response:
    job = await own_job(session, job_id, member.company_id)
    rows = list(
        (
            await session.execute(
                select(ImportRow)
                .where(ImportRow.job_id == job.id, ImportRow.status == "error")
                .order_by(ImportRow.row_no)
            )
        ).scalars()
    )
    return Response(imp.errors_csv(rows), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=saudaro-import-problems.csv"})  # fmt: skip


@router.delete("/{job_id}", status_code=204)
async def delete_job(job_id: str, member: StoreEditor, session: DbSession, svc: Svc) -> Response:
    job = await own_job(session, job_id, member.company_id, lock=True)
    if job.status == "publishing":
        raise ob.conflict("IMPORT_NOT_READY", "This upload is being created.")
    if job.file_path:
        with contextlib.suppress(StorageUnavailable):
            await svc.storage.delete(DEAL_BUCKET, [job.file_path])
    await session.delete(job)
    await session.flush()
    return Response(status_code=204)
