"""The seller's pictures, product documents and certificates (split from store_admin.py to keep files small)."""

import contextlib
import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, UploadFile
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from saudaro_api import media
from saudaro_api.access import StoreAdmin, StoreAny, StoreEditor
from saudaro_api.deps import DbSession, Svc
from saudaro_api.errors import AppError
from saudaro_api.models_m2 import (
    CertificationType,
    ProductDocument,
    ProductImage,
    StoreCertificate,
)
from saudaro_api.routers.store_admin import (
    MAX_DOCS_PER_PRODUCT,
    MAX_IMAGES,
    _is_uuid,
    _own_product,
    _product_out,
    _profile,
    _put,
    _upload_budget,
    field_error,
    not_found,
)
from saudaro_api.schemas_m2 import (
    CertificateOut,
    OrderIn,
    SelfProductOut,
)
from saudaro_api.storage import PRIVATE_BUCKET, PUBLIC_BUCKET, StorageUnavailable

router = APIRouter(prefix="/v1/store", tags=["store"])


# ------------------------------------------------------------------ images
@router.post("/products/{product_id}/images", response_model=SelfProductOut, status_code=201)
async def add_image(
    product_id: str,
    file: Annotated[UploadFile, File()],
    member: StoreEditor,
    svc: Svc,
    session: DbSession,
    alt_text: Annotated[str | None, Form(max_length=140)] = None,
) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    existing = (await session.execute(select(func.count()).where(ProductImage.product_id == product.id))).scalar_one()
    if existing >= MAX_IMAGES:
        raise AppError("IMAGE_LIMIT_REACHED", "A product can have 8 pictures at most.", 409)
    await _upload_budget(svc, member.company_id)
    data = await media.read_limited(file, media.LIMIT_PRODUCT_IMAGE)
    media.detect_type(data, media.IMAGE_TYPES)
    media.scan(data)
    processed = await run_in_threadpool(media.process_image, data)
    base = f"{member.company_id}/{uuid.uuid4()}"
    for side, blob in processed.variants.items():
        await _put(svc, PUBLIC_BUCKET, f"{base}-{side}.webp", blob, "image/webp")
    await session.execute(
        insert(ProductImage).values(
            product_id=product.id,
            storage_path=base,
            width=processed.width,
            height=processed.height,
            sort_order=existing,
            alt_text=alt_text,
        )
    )
    return await _product_out(session, svc, product.id)


@router.put("/products/{product_id}/images/order", response_model=SelfProductOut)
async def order_images(
    product_id: str, body: OrderIn, member: StoreEditor, svc: Svc, session: DbSession
) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    current = set(
        (await session.execute(select(ProductImage.id).where(ProductImage.product_id == product.id))).scalars()
    )
    if set(body.ids) != current or len(body.ids) != len(current):
        raise field_error("ids", "List every picture of this product once.")
    for position, image_id in enumerate(body.ids):
        await session.execute(update(ProductImage).where(ProductImage.id == image_id).values(sort_order=position))
    return await _product_out(session, svc, product.id)


@router.delete("/products/{product_id}/images/{image_id}", response_model=SelfProductOut)
async def delete_image(
    product_id: str, image_id: str, member: StoreEditor, svc: Svc, session: DbSession
) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    image = (
        (
            await session.execute(
                select(ProductImage).where(ProductImage.id == image_id, ProductImage.product_id == product.id)
            )
        ).scalar_one_or_none()
        if _is_uuid(image_id)
        else None
    )
    if image is None:
        raise not_found()
    await session.execute(delete(ProductImage).where(ProductImage.id == image.id))
    with contextlib.suppress(StorageUnavailable):  # the cleanup job removes any orphans later
        await svc.storage.delete(PUBLIC_BUCKET, [f"{image.storage_path}-{side}.webp" for side in media.IMAGE_SIZES])
    return await _product_out(session, svc, product.id)


# ------------------------------------------------------------------ product documents
@router.post("/products/{product_id}/documents", response_model=SelfProductOut, status_code=201)
async def add_document(
    product_id: str,
    file: Annotated[UploadFile, File()],
    kind: Annotated[Literal["invoice_sample", "packing_list", "certificate", "origin", "lab_report"], Form()],
    access: Annotated[Literal["public", "verified_importers"], Form()],
    member: StoreEditor,
    svc: Svc,
    session: DbSession,
    valid_to: Annotated[date | None, Form()] = None,
) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    existing = (
        await session.execute(select(func.count()).where(ProductDocument.product_id == product.id))
    ).scalar_one()
    if existing >= MAX_DOCS_PER_PRODUCT:
        raise AppError("IMAGE_LIMIT_REACHED", "A product can have 10 documents at most.", 409)
    await _upload_budget(svc, member.company_id)
    data = await media.read_limited(file, media.LIMIT_DOCUMENT)
    mime = await run_in_threadpool(media.check_document, data)
    path = media.new_object_path(member.company_id, mime)
    await _put(svc, PRIVATE_BUCKET, path, data, mime)
    await session.execute(
        insert(ProductDocument).values(
            product_id=product.id,
            kind=kind,
            file_path=path,
            original_name=media.display_name(file.filename),
            mime=mime,
            size_bytes=len(data),
            access=access,
            valid_to=valid_to,
        )
    )
    return await _product_out(session, svc, product.id)


@router.delete("/products/{product_id}/documents/{document_id}", response_model=SelfProductOut)
async def delete_document(
    product_id: str, document_id: str, member: StoreEditor, svc: Svc, session: DbSession
) -> SelfProductOut:
    product = await _own_product(session, member.company_id, product_id)
    doc = (
        (
            await session.execute(
                select(ProductDocument).where(
                    ProductDocument.id == document_id, ProductDocument.product_id == product.id
                )
            )
        ).scalar_one_or_none()
        if _is_uuid(document_id)
        else None
    )
    if doc is None:
        raise not_found()
    await session.execute(delete(ProductDocument).where(ProductDocument.id == doc.id))
    with contextlib.suppress(StorageUnavailable):
        await svc.storage.delete(PRIVATE_BUCKET, [doc.file_path])
    return await _product_out(session, svc, product.id)


# ------------------------------------------------------------------ certificates
async def _certificate_out(session: AsyncSession, company_id: str) -> list[CertificateOut]:
    rows = (
        await session.execute(
            select(StoreCertificate, CertificationType.code)
            .join(CertificationType, CertificationType.id == StoreCertificate.certification_type_id)
            .where(StoreCertificate.company_id == company_id)
            .order_by(StoreCertificate.created_at.desc())
        )
    ).all()
    return [
        CertificateOut(
            id=c.id,
            type=code,
            number=c.number,
            issuer=c.issuer,
            valid_from=c.valid_from,
            valid_to=c.valid_to,
            status=c.status,
            created_at=c.created_at,
        )
        for c, code in rows
    ]


@router.get("/certificates", response_model=list[CertificateOut])
async def my_certificates(member: StoreAny, session: DbSession) -> list[CertificateOut]:
    return await _certificate_out(session, member.company_id)


@router.post("/certificates", response_model=list[CertificateOut], status_code=201)
async def add_certificate(
    file: Annotated[UploadFile, File()],
    type: Annotated[Literal["halal", "haccp", "iso22000", "globalgap", "organic", "brcgs", "ce", "other"], Form()],
    number: Annotated[str, Form(min_length=2, max_length=80)],
    issuer: Annotated[str, Form(min_length=2, max_length=120)],
    valid_from: Annotated[date, Form()],
    valid_to: Annotated[date, Form()],
    member: StoreEditor,
    svc: Svc,
    session: DbSession,
) -> list[CertificateOut]:
    if valid_to < valid_from:
        raise field_error("valid_to", "The end date cannot be before the start date.")
    if valid_to < datetime.now(UTC).date():
        raise field_error("valid_to", "This certificate has already expired.")
    if await _profile(session, member.company_id) is None:
        raise AppError("STORE_NOT_READY", "Create your store first.", 422, extra={"missing": ["store"]})
    await _upload_budget(svc, member.company_id)
    data = await media.read_limited(file, media.LIMIT_DOCUMENT)
    mime = await run_in_threadpool(media.check_document, data)
    path = media.new_object_path(member.company_id, mime)
    await _put(svc, PRIVATE_BUCKET, path, data, mime)
    type_id = (await session.execute(select(CertificationType.id).where(CertificationType.code == type))).scalar_one()
    await session.execute(
        insert(StoreCertificate).values(
            company_id=member.company_id,
            certification_type_id=type_id,
            number=number.strip(),
            issuer=issuer.strip(),
            valid_from=valid_from,
            valid_to=valid_to,
            file_path=path,
            original_name=media.display_name(file.filename),
            mime=mime,
            size_bytes=len(data),
        )
    )
    return await _certificate_out(session, member.company_id)


@router.delete("/certificates/{certificate_id}", response_model=list[CertificateOut])
async def delete_certificate(
    certificate_id: str, member: StoreAdmin, svc: Svc, session: DbSession
) -> list[CertificateOut]:
    cert = (
        (
            await session.execute(
                select(StoreCertificate).where(
                    StoreCertificate.id == certificate_id, StoreCertificate.company_id == member.company_id
                )
            )
        ).scalar_one_or_none()
        if _is_uuid(certificate_id)
        else None
    )
    if cert is None:
        raise not_found()
    await session.execute(delete(StoreCertificate).where(StoreCertificate.id == cert.id))
    with contextlib.suppress(StorageUnavailable):
        await svc.storage.delete(PRIVATE_BUCKET, [cert.file_path])
    return await _certificate_out(session, member.company_id)
