"""The seller's own store: profile, products, images, documents and certificates (doc section 6, seller side).

The company always comes from the membership row. A product, image or paper of another company answers 404.
"""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Query, Request, UploadFile
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from saudaro_api import audit, entitlements, media, ratelimit
from saudaro_api.access import StoreAdmin, StoreAny, StoreEditor, throttle_subject
from saudaro_api.accounts import write_audit
from saudaro_api.deps import DbSession, Svc
from saudaro_api.errors import AppError
from saudaro_api.mfa_core import require_enrolled_if_required
from saudaro_api.models import Company
from saudaro_api.models_m2 import (
    Category,
    CertificationType,
    PriceTier,
    Product,
    ProductCertification,
    ProductDocument,
    ProductHistory,
    ProductImage,
    ProductSpec,
    StoreDailyStat,
    StoreProfile,
)
from saudaro_api.presenters import image_urls, lead_days
from saudaro_api.schemas_m2 import (
    Moq,
    PriceOut,
    ProductCreateIn,
    ProductPatchIn,
    SelfDocumentOut,
    SelfImageOut,
    SelfProductOut,
    SelfProductPage,
    SelfProductRow,
    SelfStoreOut,
    SpecIn,
    SpecOut,
    SpecsIn,
    StoreCreateIn,
    StorePatchIn,
    TierIn,
    TierOut,
    TiersIn,
)
from saudaro_api.storage import PUBLIC_BUCKET, StorageUnavailable
from saudaro_api.textutil import unique_slug

router = APIRouter(prefix="/v1/store", tags=["store"])

PRODUCT_LIMITS = {0: 0, 1: 25, 2: 200, 3: 1000}
MAX_IMAGES = 8
MAX_DOCS_PER_PRODUCT = 10
TRACKED = ("title", "price_min", "price_max", "price_currency", "moq_qty", "moq_unit", "status")


def not_found() -> AppError:
    return AppError("NOT_FOUND", "Not found.", 404)


def storage_down() -> AppError:
    return AppError("INTERNAL_ERROR", "Something went wrong on our side. Please try again.", 503)


def field_error(field: str, message: str, code: str = "VALIDATION_FAILED") -> AppError:
    return AppError(
        code, "Some fields are invalid.", 422, extra={"field_errors": [{"field": field, "message": message}]}
    )


# ------------------------------------------------------------------ store profile
async def _level(session: AsyncSession, company_id: str) -> int:
    return int((await session.execute(select(Company.verification_level).where(Company.id == company_id))).scalar_one())


async def _profile(session: AsyncSession, company_id: str) -> StoreProfile | None:
    return (
        await session.execute(select(StoreProfile).where(StoreProfile.company_id == company_id))
    ).scalar_one_or_none()


def _missing_for_store(profile: StoreProfile, level: int) -> list[str]:
    missing = [name for name in ("about", "city", "main_products") if not getattr(profile, name)]
    if level < 1:
        missing.append("verification_level")
    return missing


async def _store_out(session: AsyncSession, svc: Svc, company_id: str) -> SelfStoreOut:
    profile = await _profile(session, company_id)
    level = await _level(session, company_id)
    if profile is None:
        return SelfStoreOut(exists=False, level=level, product_limit=PRODUCT_LIMITS[level])
    return SelfStoreOut(
        exists=True,
        slug=profile.slug,
        display_name=profile.display_name,
        status=profile.status,
        country=profile.country,
        city=profile.city,
        about=profile.about,
        main_products=profile.main_products,
        export_markets=list(profile.export_markets),
        year_established=profile.year_established,
        employees_band=profile.employees_band,
        logo=svc.storage.public_url(profile.logo_path) if profile.logo_path else None,
        cover=svc.storage.public_url(profile.cover_path) if profile.cover_path else None,
        level=level,
        product_limit=PRODUCT_LIMITS[level],
        missing_to_publish=_missing_for_store(profile, level),
        published_at=profile.published_at,
    )


@router.get("", response_model=SelfStoreOut)
async def my_store(member: StoreAny, svc: Svc, session: DbSession) -> SelfStoreOut:
    return await _store_out(session, svc, member.company_id)


@router.post("", response_model=SelfStoreOut, status_code=201)
async def create_store(
    body: StoreCreateIn, request: Request, member: StoreAdmin, svc: Svc, session: DbSession
) -> SelfStoreOut:
    if await _profile(session, member.company_id) is not None:
        raise AppError("CONFLICT", "Your company already has a store.", 409)

    async def taken(slug: str) -> bool:
        return (await session.execute(select(StoreProfile.slug).where(StoreProfile.slug == slug))).first() is not None

    if body.slug is not None:
        if await taken(body.slug):
            raise AppError("SLUG_TAKEN", "This store address is already taken.", 409)
        slug = body.slug
    else:
        slug = await unique_slug(body.display_name, taken)
    await session.execute(
        insert(StoreProfile).values(
            company_id=member.company_id,
            slug=slug,
            display_name=body.display_name,
            country=body.country,
            city=body.city,
            about=body.about,
            main_products=body.main_products,
        )
    )
    if body.business_type:
        await session.execute(
            update(Company).where(Company.id == member.company_id).values(business_type=body.business_type)
        )
    await write_audit(session, request, audit.STORE_CREATED, actor=member.user_id, company_id=member.company_id)
    return await _store_out(session, svc, member.company_id)


@router.patch("", response_model=SelfStoreOut)
async def patch_store(body: StorePatchIn, member: StoreAdmin, svc: Svc, session: DbSession) -> SelfStoreOut:
    profile = await _profile(session, member.company_id)
    if profile is None:
        raise not_found()
    values = body.model_dump(exclude_unset=True)
    business_type = values.pop("business_type", None)
    if values:
        await session.execute(
            update(StoreProfile)
            .where(StoreProfile.company_id == member.company_id)
            .values(**values, updated_at=func.now())
        )
    if business_type:
        await session.execute(
            update(Company).where(Company.id == member.company_id).values(business_type=business_type)
        )
    return await _store_out(session, svc, member.company_id)


@router.post("/publish", response_model=SelfStoreOut)
async def publish_store(request: Request, member: StoreAdmin, svc: Svc, session: DbSession) -> SelfStoreOut:
    await require_enrolled_if_required(session, svc, member.user_id)  # a store cannot go live without two-step
    profile = await _profile(session, member.company_id)
    if profile is None:
        raise not_found()
    missing = _missing_for_store(profile, await _level(session, member.company_id))
    if missing:
        raise AppError("STORE_NOT_READY", "Finish your store page first.", 422, extra={"missing": missing})
    if profile.status != "published":
        await session.execute(
            update(StoreProfile)
            .where(StoreProfile.company_id == member.company_id)
            .values(status="published", published_at=func.coalesce(StoreProfile.published_at, func.now()))
        )
        await write_audit(session, request, audit.STORE_PUBLISHED, actor=member.user_id, company_id=member.company_id)
    return await _store_out(session, svc, member.company_id)


@router.post("/unpublish", response_model=SelfStoreOut)
async def unpublish_store(member: StoreAdmin, svc: Svc, session: DbSession) -> SelfStoreOut:
    if await _profile(session, member.company_id) is None:
        raise not_found()
    await session.execute(
        update(StoreProfile).where(StoreProfile.company_id == member.company_id).values(status="draft")
    )
    return await _store_out(session, svc, member.company_id)


async def _upload_budget(svc: Svc, company_id: str) -> None:
    await throttle_subject(svc, ratelimit.UPLOADS_PER_STORE, company_id)


async def _put(svc: Svc, bucket: str, path: str, data: bytes, content_type: str) -> None:
    try:
        await svc.storage.put(bucket, path, data, content_type)
    except StorageUnavailable as exc:
        raise storage_down() from exc


async def _store_picture(
    column: Literal["logo_path", "cover_path"], upload: UploadFile, member: Any, svc: Svc, session: DbSession
) -> SelfStoreOut:
    if await _profile(session, member.company_id) is None:
        raise not_found()
    await _upload_budget(svc, member.company_id)
    limit, size = (media.LIMIT_LOGO, 240) if column == "logo_path" else (media.LIMIT_COVER, 1200)
    data = await media.read_limited(upload, limit)
    media.detect_type(data, media.IMAGE_TYPES)
    media.scan(data)
    processed = await run_in_threadpool(media.process_image, data, sizes=(size,))
    path = f"{member.company_id}/{uuid.uuid4()}-{size}.webp"
    await _put(svc, PUBLIC_BUCKET, path, processed.variants[size], "image/webp")
    await session.execute(
        update(StoreProfile).where(StoreProfile.company_id == member.company_id).values({column: path})
    )
    return await _store_out(session, svc, member.company_id)


@router.post("/logo", response_model=SelfStoreOut)
async def upload_logo(
    file: Annotated[UploadFile, File()], member: StoreAdmin, svc: Svc, session: DbSession
) -> SelfStoreOut:
    return await _store_picture("logo_path", file, member, svc, session)


@router.post("/cover", response_model=SelfStoreOut)
async def upload_cover(
    file: Annotated[UploadFile, File()], member: StoreAdmin, svc: Svc, session: DbSession
) -> SelfStoreOut:
    return await _store_picture("cover_path", file, member, svc, session)


# ------------------------------------------------------------------ products
async def _own_product(session: AsyncSession, company_id: str, product_id: str) -> Product:
    if not _is_uuid(product_id):
        raise not_found()
    row = (
        await session.execute(
            select(Product).where(
                Product.id == product_id, Product.company_id == company_id, Product.status != "removed"
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise not_found()  # another company's product looks exactly like a missing one
    return row


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


async def _category_id(session: AsyncSession, slug: str) -> str:
    found = (
        await session.execute(select(Category.id).where(Category.slug == slug, Category.is_active.is_(True)))
    ).scalar_one_or_none()
    if found is None:
        raise field_error("category_slug", "Choose a category from the list.")
    return str(found)


async def _set_certifications(session: AsyncSession, product_id: str, codes: list[str]) -> None:
    await session.execute(delete(ProductCertification).where(ProductCertification.product_id == product_id))
    if not codes:
        return
    ids = (
        (await session.execute(select(CertificationType.id).where(CertificationType.code.in_(set(codes)))))
        .scalars()
        .all()
    )
    for cert_id in ids:
        await session.execute(insert(ProductCertification).values(product_id=product_id, certification_type_id=cert_id))


def check_tiers(tiers: list[TierIn]) -> list[TierIn]:
    """Sorted by quantity, no gaps in meaning: each tier starts after the last ends, and a bigger order is never dearer."""
    ordered = sorted(tiers, key=lambda t: t.min_qty)
    problem: str | None = None
    for i, tier in enumerate(ordered):
        if tier.max_qty is not None and tier.max_qty < tier.min_qty:
            problem = "A tier's highest quantity cannot be below its lowest."
        elif tier.max_qty is None and i != len(ordered) - 1:
            problem = "Only the last tier can be open-ended."
        elif i > 0:
            before = ordered[i - 1]
            if before.max_qty is not None and tier.min_qty <= before.max_qty:
                problem = "Tiers must not overlap."
            elif tier.unit_price > before.unit_price:
                problem = "A larger order cannot cost more per unit."
        if problem:
            raise AppError(
                "TIERS_INVALID", "The price tiers are not valid.", 422,
                extra={"field_errors": [{"field": "tiers", "message": problem}]},
            )  # fmt: skip
    return ordered


async def _replace_tiers(session: AsyncSession, product_id: str, tiers: list[TierIn]) -> None:
    ordered = check_tiers(tiers)
    await session.execute(delete(PriceTier).where(PriceTier.product_id == product_id))
    for tier in ordered:
        await session.execute(
            insert(PriceTier).values(
                product_id=product_id, min_qty=tier.min_qty, max_qty=tier.max_qty, unit_price=tier.unit_price
            )
        )


async def _replace_specs(session: AsyncSession, product_id: str, specs: list[SpecIn]) -> None:
    await session.execute(delete(ProductSpec).where(ProductSpec.product_id == product_id))
    for i, spec in enumerate(specs):
        await session.execute(
            insert(ProductSpec).values(product_id=product_id, label=spec.label, value=spec.value, sort_order=i)
        )


_PLAIN = [
    "title",
    "summary",
    "description",
    "moq_qty",
    "moq_unit",
    "incoterms",
    "loading_port",
    "hs_code",
    "lead_time_min_days",
    "lead_time_max_days",
    "packing_text",
    "price_currency",
    "price_min",
    "price_max",
    "price_negotiable",
    "price_on_request",
    "samples_available",
    "accepts_lc",
    "origin_country",
]


async def _record_history(session: AsyncSession, product: Product, changes: dict[str, Any], actor: str) -> None:
    for name in TRACKED:
        if name in changes and str(getattr(product, name)) != str(changes[name]):
            await session.execute(
                insert(ProductHistory).values(
                    product_id=product.id,
                    changed_by=actor,
                    field=name,
                    old_value=None if getattr(product, name) is None else str(getattr(product, name)),
                    new_value=None if changes[name] is None else str(changes[name]),
                )
            )


async def _product_out(session: AsyncSession, svc: Svc, product_id: str) -> SelfProductOut:
    p = (await session.execute(select(Product).where(Product.id == product_id))).scalar_one()
    category = (
        (await session.execute(select(Category.slug).where(Category.id == p.category_id))).scalar_one_or_none()
        if p.category_id
        else None
    )
    codes = (
        (
            await session.execute(
                select(CertificationType.code)
                .join(ProductCertification, ProductCertification.certification_type_id == CertificationType.id)
                .where(ProductCertification.product_id == product_id)
                .order_by(CertificationType.code)
            )
        )
        .scalars()
        .all()
    )
    tiers = (
        (await session.execute(select(PriceTier).where(PriceTier.product_id == product_id).order_by(PriceTier.min_qty)))
        .scalars()
        .all()
    )
    specs = (
        (
            await session.execute(
                select(ProductSpec).where(ProductSpec.product_id == product_id).order_by(ProductSpec.sort_order)
            )
        )
        .scalars()
        .all()
    )
    images = (
        (
            await session.execute(
                select(ProductImage)
                .where(ProductImage.product_id == product_id)
                .order_by(ProductImage.sort_order, ProductImage.created_at)
            )
        )
        .scalars()
        .all()
    )
    docs = (
        (
            await session.execute(
                select(ProductDocument)
                .where(ProductDocument.product_id == product_id)
                .order_by(ProductDocument.created_at)
            )
        )
        .scalars()
        .all()
    )
    return SelfProductOut(
        id=p.id,
        slug=p.slug,
        title=p.title,
        status=p.status,
        category_slug=category,
        summary=p.summary,
        description=p.description,
        moq=Moq(qty=p.moq_qty, unit=p.moq_unit) if p.moq_qty is not None and p.moq_unit else None,
        incoterms=list(p.incoterms),
        loading_port=p.loading_port,
        hs_code=p.hs_code,
        lead_time_days=lead_days(p.lead_time_min_days, p.lead_time_max_days),
        packing=p.packing_text,
        price=PriceOut(
            currency=p.price_currency,
            min=p.price_min,
            max=p.price_max,
            negotiable=p.price_negotiable,
            on_request=p.price_on_request,
            unit=p.moq_unit,
        ),
        samples_available=p.samples_available,
        accepts_lc=p.accepts_lc,
        origin_country=p.origin_country,
        certification_codes=list(codes),
        tiers=[TierOut(min_qty=t.min_qty, max_qty=t.max_qty, unit_price=t.unit_price) for t in tiers],
        specs=[SpecOut(label=s.label, value=s.value) for s in specs],
        images=[
            SelfImageOut(
                id=i.id,
                urls=image_urls(svc.storage, i.storage_path),
                width=i.width,
                height=i.height,
                sort_order=i.sort_order,
                alt_text=i.alt_text,
            )
            for i in images
        ],
        documents=[
            SelfDocumentOut(
                id=d.id,
                kind=d.kind,
                access=d.access,
                valid_to=d.valid_to,
                original_name=d.original_name,
                checked_by_staff=d.checked_by_staff,
                status="checked" if d.checked_by_staff else "pending",
            )
            for d in docs
        ],
        published_at=p.published_at,
        view_count=p.view_count,
        updated_at=p.updated_at,
    )


@router.get("/products", response_model=SelfProductPage)
async def my_products(
    member: StoreAny,
    svc: Svc,
    session: DbSession,
    status: Annotated[Literal["draft", "published", "hidden"] | None, Query()] = None,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> SelfProductPage:
    stmt = select(Product).where(Product.company_id == member.company_id, Product.status != "removed")
    if status:
        stmt = stmt.where(Product.status == status)
    rows = (
        (await session.execute(stmt.order_by(Product.updated_at.desc(), Product.id).offset(offset).limit(limit + 1)))
        .scalars()
        .all()
    )
    more = len(rows) > limit
    rows = rows[:limit]
    first_images = dict(
        (
            await session.execute(
                select(ProductImage.product_id, func.min(ProductImage.storage_path).label("p"))
                .where(ProductImage.product_id.in_([r.id for r in rows]))
                .group_by(ProductImage.product_id)
            )
        ).all()
    )
    items = [
        SelfProductRow(
            id=r.id,
            slug=r.slug,
            title=r.title,
            status=r.status,
            image=image_urls(svc.storage, first_images[r.id]) if r.id in first_images else None,
            updated_at=r.updated_at,
            view_count=r.view_count,
        )
        for r in rows
    ]
    return SelfProductPage(items=items, next_cursor=str(offset + limit) if more else None)


@router.post("/products", response_model=SelfProductOut, status_code=201)
async def create_product(body: ProductCreateIn, member: StoreEditor, svc: Svc, session: DbSession) -> SelfProductOut:
    profile = await _profile(session, member.company_id)
    if profile is None:
        raise AppError("STORE_NOT_READY", "Create your store first.", 422, extra={"missing": ["store"]})
    level = await _level(session, member.company_id)
    count = (
        await session.execute(
            select(func.count()).where(Product.company_id == member.company_id, Product.status != "removed")
        )
    ).scalar_one()
    if count >= PRODUCT_LIMITS[level]:
        raise AppError("PRODUCT_LIMIT_REACHED", "You have reached the product limit for your verification level.", 409)

    async def taken(slug: str) -> bool:
        return (
            await session.execute(
                select(Product.id).where(Product.company_id == member.company_id, Product.slug == slug)
            )
        ).first() is not None

    values = {k: v for k, v in body.model_dump(exclude_unset=True).items() if k in _PLAIN}
    if body.category_slug:
        values["category_id"] = await _category_id(session, body.category_slug)
    slug = await unique_slug(body.title, taken, max_length=100)
    product_id = (
        await session.execute(
            insert(Product).values(company_id=member.company_id, slug=slug, **values).returning(Product.id)
        )
    ).scalar_one()
    if body.certification_codes:
        await _set_certifications(session, product_id, list(body.certification_codes))
    if body.tiers:
        await _replace_tiers(session, product_id, body.tiers)
    if body.specs:
        await _replace_specs(session, product_id, body.specs)
    return await _product_out(session, svc, product_id)


@router.get("/products/{product_id}", response_model=SelfProductOut)
async def my_product(product_id: str, member: StoreAny, svc: Svc, session: DbSession) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    return await _product_out(session, svc, product.id)


@router.patch("/products/{product_id}", response_model=SelfProductOut)
async def patch_product(
    product_id: str, body: ProductPatchIn, member: StoreEditor, svc: Svc, session: DbSession
) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    given = body.model_dump(exclude_unset=True)
    values = {k: v for k, v in given.items() if k in _PLAIN}
    if "category_slug" in given and body.category_slug:
        values["category_id"] = await _category_id(session, body.category_slug)
    low = values.get("price_min", product.price_min)
    high = values.get("price_max", product.price_max)
    if low is not None and high is not None and low > high:
        raise field_error("price_min", "The lowest price cannot be above the highest price.")
    if values:
        await _record_history(session, product, values, member.user_id)
        await session.execute(update(Product).where(Product.id == product.id).values(**values, updated_at=func.now()))
    if body.certification_codes is not None:
        await _set_certifications(session, product.id, list(body.certification_codes))
    return await _product_out(session, svc, product.id)


@router.put("/products/{product_id}/tiers", response_model=SelfProductOut)
async def put_tiers(
    product_id: str, body: TiersIn, member: StoreEditor, svc: Svc, session: DbSession
) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    await _replace_tiers(session, product.id, body.tiers)
    return await _product_out(session, svc, product.id)


@router.put("/products/{product_id}/specs", response_model=SelfProductOut)
async def put_specs(
    product_id: str, body: SpecsIn, member: StoreEditor, svc: Svc, session: DbSession
) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    await _replace_specs(session, product.id, body.specs)
    return await _product_out(session, svc, product.id)


async def _missing_for_product(session: AsyncSession, p: Product) -> list[str]:
    missing: list[str] = []
    if not p.category_id:
        missing.append("category")
    if p.moq_qty is None or not p.moq_unit:
        missing.append("moq")
    if not p.incoterms:
        missing.append("incoterms")
    tiers = (await session.execute(select(func.count()).where(PriceTier.product_id == p.id))).scalar_one()
    if not (p.price_on_request or p.price_min is not None or tiers):
        missing.append("price")
    pictures = (await session.execute(select(func.count()).where(ProductImage.product_id == p.id))).scalar_one()
    if not pictures:
        missing.append("images")
    return missing


@router.post("/products/{product_id}/publish", response_model=SelfProductOut)
async def publish_product(
    product_id: str, request: Request, member: StoreEditor, svc: Svc, session: DbSession
) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    profile = await _profile(session, member.company_id)
    if profile is None or profile.status != "published":
        raise AppError("STORE_NOT_PUBLISHED", "Publish your store before you publish products.", 409)
    missing = await _missing_for_product(session, product)
    if missing:
        raise AppError("PRODUCT_NOT_READY", "Finish the product first.", 422, extra={"missing": missing})
    if product.status != "published":
        await entitlements.check_listings(session, member.company_id)
        await _record_history(session, product, {"status": "published"}, member.user_id)
        await session.execute(
            update(Product)
            .where(Product.id == product.id)
            .values(
                status="published", published_at=func.coalesce(Product.published_at, func.now()), updated_at=func.now()
            )
        )
        await write_audit(session, request, audit.PRODUCT_PUBLISHED, actor=member.user_id, company_id=member.company_id)
    return await _product_out(session, svc, product.id)


@router.post("/products/{product_id}/unpublish", response_model=SelfProductOut)
async def unpublish_product(product_id: str, member: StoreEditor, svc: Svc, session: DbSession) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    await _record_history(session, product, {"status": "draft"}, member.user_id)
    await session.execute(update(Product).where(Product.id == product.id).values(status="draft", updated_at=func.now()))
    return await _product_out(session, svc, product.id)


@router.delete("/products/{product_id}", status_code=204)
async def remove_product(product_id: str, request: Request, member: StoreAdmin, session: DbSession) -> None:
    """A soft delete: the row stays for 90 days (the cleanup job removes it for good)."""
    product = await _own_product(session, member.company_id, product_id)
    await _record_history(session, product, {"status": "removed"}, member.user_id)
    await session.execute(
        update(Product).where(Product.id == product.id).values(status="removed", removed_at=func.now())
    )
    await write_audit(session, request, audit.PRODUCT_REMOVED, actor=member.user_id, company_id=member.company_id)


# ------------------------------------------------------------------ the store's own numbers
@router.get("/stats")
async def my_stats(
    member: StoreAny,
    session: DbSession,
    days: Annotated[int, Query(ge=1, le=90)] = 30,
) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(StoreDailyStat.day, StoreDailyStat.views, StoreDailyStat.saves, StoreDailyStat.compare_adds)
            .where(StoreDailyStat.company_id == member.company_id, StoreDailyStat.day >= func.current_date() - days)
            .order_by(StoreDailyStat.day)
        )
    ).all()
    return {
        "days": [{"day": r.day, "views": r.views, "saves": r.saves, "compare_adds": r.compare_adds} for r in rows],
        "totals": {
            "views": sum(r.views for r in rows),
            "saves": sum(r.saves for r in rows),
            "compare_adds": sum(r.compare_adds for r in rows),
        },
    }
