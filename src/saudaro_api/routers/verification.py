"""The company's side of verification: open an application, upload papers, send it for review (doc section 5).

Papers are encrypted with a key of their own before they are stored. Nothing here ever returns a link to a paper.
"""

import contextlib
import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, Request, UploadFile
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from saudaro_api import audit, media, ratelimit
from saudaro_api.access import throttle_subject
from saudaro_api.accounts import write_audit
from saudaro_api.deps import DbSession, OwnerOrAdmin, Svc
from saudaro_api.errors import AppError
from saudaro_api.mfa_core import StepUp
from saudaro_api.models import Company
from saudaro_api.models_m2 import StoreCertificate, VerificationApplication, VerificationDocument
from saudaro_api.schemas_m2 import ApplicationCreateIn, Out
from saudaro_api.storage import KYC_BUCKET, StorageUnavailable
from saudaro_api.verification_rules import allowed_kinds, required_kinds, store_type

router = APIRouter(prefix="/v1/store/verification", tags=["verification"])

OPEN_STATES = ("draft", "submitted", "in_review", "needs_changes")
EDITABLE = ("draft", "needs_changes")
PaperKind = Literal[
    "registration", "tax", "bank_letter", "export_licence", "factory_audit",
    "supplier_contract", "warehouse_proof", "import_licence",
]  # fmt: skip


class PaperOut(Out):
    id: str
    kind: str
    status: str
    reject_reason: str | None
    reject_note: str | None
    original_name: str | None
    created_at: datetime


class ApplicationOut(Out):
    id: str
    target_level: int
    status: str
    submitted_at: datetime | None
    decision_note: str | None
    next_check_at: date | None
    papers: list[PaperOut]
    required: list[str]
    missing: list[str]


class VerificationOut(Out):
    level: int
    verified_until: date | None
    store_type: str
    application: ApplicationOut | None


def _not_found() -> AppError:
    return AppError("NOT_FOUND", "Not found.", 404)


async def _company(session: DbSession, company_id: str) -> Any:
    return (
        await session.execute(
            select(Company.kind, Company.business_type, Company.verification_level, Company.verified_until).where(
                Company.id == company_id
            )
        )
    ).one()


def _latest_by_kind(papers: list[Any]) -> dict[str, Any]:
    latest: dict[str, Any] = {}
    for paper in sorted(papers, key=lambda p: p.created_at):
        latest[paper.kind] = paper
    return latest


async def _papers(session: DbSession, application_id: str) -> list[Any]:
    return list(
        (
            await session.execute(
                select(VerificationDocument).where(VerificationDocument.application_id == application_id)
            )
        ).scalars()
    )


async def _missing(session: DbSession, company: Any, application: Any, papers: list[Any]) -> list[str]:
    kind = store_type(company.kind, company.business_type)
    latest = _latest_by_kind(papers)
    missing = [
        k for k in required_kinds(kind, application.target_level) if k not in latest or latest[k].status == "rejected"
    ]
    if kind == "manufacturer":
        has_cert = (
            await session.execute(select(func.count()).where(StoreCertificate.company_id == application.company_id))
        ).scalar_one()
        if not has_cert:
            missing.append("certificate")
    return missing


async def _application_out(session: DbSession, company: Any, application: Any) -> ApplicationOut:
    papers = await _papers(session, application.id)
    kind = store_type(company.kind, company.business_type)
    return ApplicationOut(
        id=application.id,
        target_level=application.target_level,
        status=application.status,
        submitted_at=application.submitted_at,
        decision_note=application.decision_note,
        next_check_at=application.next_check_at,
        papers=[
            PaperOut(
                id=p.id,
                kind=p.kind,
                status=p.status,
                reject_reason=p.reject_reason,
                reject_note=p.reject_note,
                original_name=p.original_name,
                created_at=p.created_at,
            )
            for p in sorted(papers, key=lambda p: p.created_at)
        ],
        required=required_kinds(kind, application.target_level),
        missing=await _missing(session, company, application, papers),
    )


async def _latest_application(session: DbSession, company_id: str) -> Any:
    return (
        await session.execute(
            select(VerificationApplication)
            .where(VerificationApplication.company_id == company_id)
            .order_by(VerificationApplication.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def _view(session: DbSession, company_id: str) -> VerificationOut:
    company = await _company(session, company_id)
    application = await _latest_application(session, company_id)
    return VerificationOut(
        level=int(company.verification_level),
        verified_until=company.verified_until,
        store_type=store_type(company.kind, company.business_type),
        application=await _application_out(session, company, application) if application else None,
    )


async def _own_application(session: DbSession, company_id: str, application_id: str) -> Any:
    try:
        uuid.UUID(application_id)
    except ValueError:
        raise _not_found() from None
    row = (
        await session.execute(
            select(VerificationApplication).where(
                VerificationApplication.id == application_id, VerificationApplication.company_id == company_id
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise _not_found()
    return row


@router.get("", response_model=VerificationOut)
async def my_verification(member: OwnerOrAdmin, session: DbSession) -> VerificationOut:
    return await _view(session, member.company_id)


@router.post("/applications", response_model=VerificationOut, status_code=201)
async def open_application(body: ApplicationCreateIn, member: OwnerOrAdmin, session: DbSession) -> VerificationOut:
    company = await _company(session, member.company_id)
    if company.verification_level >= body.target_level:
        raise AppError("LEVEL_ALREADY_HELD", "Your company already holds this level.", 409)
    if body.target_level == 3 and company.verification_level < 2:
        raise AppError(
            "VALIDATION_FAILED", "Some fields are invalid.", 422,
            extra={"field_errors": [{"field": "target_level", "message": "Get Level 2 first."}]},
        )  # fmt: skip
    if company.verification_level < 1:
        raise AppError("STORE_NOT_READY", "Confirm your email first.", 422, extra={"missing": ["email"]})
    try:
        async with session.begin_nested():
            await session.execute(
                insert(VerificationApplication).values(
                    company_id=member.company_id, target_level=body.target_level, prepared_by=member.user_id
                )
            )
    except IntegrityError:
        raise AppError("APPLICATION_OPEN", "You already have an application in progress.", 409) from None
    return await _view(session, member.company_id)


@router.post("/applications/{application_id}/documents", response_model=VerificationOut, status_code=201)
async def upload_paper(
    application_id: str,
    kind: Annotated[PaperKind, Form()],
    file: Annotated[UploadFile, File()],
    member: OwnerOrAdmin,
    svc: Svc,
    session: DbSession,
    _step_up: StepUp,
) -> VerificationOut:
    application = await _own_application(session, member.company_id, application_id)
    if application.status not in EDITABLE:
        raise AppError("APPLICATION_LOCKED", "This application is with our team and cannot be changed now.", 409)
    company = await _company(session, member.company_id)
    if kind not in allowed_kinds(store_type(company.kind, company.business_type)):
        raise AppError(
            "VALIDATION_FAILED", "Some fields are invalid.", 422,
            extra={"field_errors": [{"field": "kind", "message": "This paper is not needed for your company type."}]},
        )  # fmt: skip
    await throttle_subject(svc, ratelimit.UPLOADS_PER_STORE, member.company_id)
    data = await media.read_limited(file, media.LIMIT_DOCUMENT)
    mime = await run_in_threadpool(media.check_document, data)
    digest = media.sha256(data)
    twin = (
        await session.execute(
            select(VerificationDocument.id).where(
                VerificationDocument.application_id == application.id, VerificationDocument.sha256 == digest
            )
        )
    ).first()
    if twin is not None:
        raise AppError("DUPLICATE_FILE", "You already uploaded this exact file.", 409)
    document_id = str(uuid.uuid4())
    sealed, wrapped = media.encrypt_file(svc.crypto, data, context=f"kyc:{member.company_id}:{document_id}")
    path = media.new_object_path(member.company_id, mime).rsplit(".", 1)[0] + ".bin"
    try:
        await svc.storage.put(KYC_BUCKET, path, sealed, "application/octet-stream")
    except StorageUnavailable as exc:
        raise AppError("INTERNAL_ERROR", "Something went wrong on our side. Please try again.", 503) from exc
    await session.execute(
        insert(VerificationDocument).values(
            id=document_id,
            application_id=application.id,
            company_id=member.company_id,
            kind=kind,
            file_path=path,
            wrapped_key=wrapped,
            sha256=digest,
            original_name=media.display_name(file.filename),
            mime=mime,
            size_bytes=len(data),
        )
    )
    return await _view(session, member.company_id)


@router.delete("/applications/{application_id}/documents/{document_id}", response_model=VerificationOut)
async def delete_paper(
    application_id: str, document_id: str, member: OwnerOrAdmin, svc: Svc, session: DbSession, _step_up: StepUp
) -> VerificationOut:
    application = await _own_application(session, member.company_id, application_id)
    if application.status not in EDITABLE:
        raise AppError("APPLICATION_LOCKED", "This application is with our team and cannot be changed now.", 409)
    try:
        uuid.UUID(document_id)
    except ValueError:
        raise _not_found() from None
    paper = (
        await session.execute(
            select(VerificationDocument).where(
                VerificationDocument.id == document_id, VerificationDocument.application_id == application.id
            )
        )
    ).scalar_one_or_none()
    if paper is None:
        raise _not_found()
    await session.execute(delete(VerificationDocument).where(VerificationDocument.id == paper.id))
    with contextlib.suppress(StorageUnavailable):  # the cleanup job finds the orphan
        await svc.storage.delete(KYC_BUCKET, [paper.file_path])
    return await _view(session, member.company_id)


@router.post("/applications/{application_id}/submit", response_model=VerificationOut)
async def submit(application_id: str, request: Request, member: OwnerOrAdmin, session: DbSession) -> VerificationOut:
    application = await _own_application(session, member.company_id, application_id)
    if application.status not in EDITABLE:
        raise AppError("APPLICATION_LOCKED", "This application is with our team and cannot be changed now.", 409)
    company = await _company(session, member.company_id)
    missing = await _missing(session, company, application, await _papers(session, application.id))
    if missing:
        raise AppError("PAPERS_MISSING", "Some papers are missing.", 422, extra={"missing": missing})
    await session.execute(
        update(VerificationApplication)
        .where(VerificationApplication.id == application.id)
        .values(status="submitted", submitted_at=func.now(), updated_at=func.now())
    )
    await write_audit(
        session, request, audit.VERIFICATION_SUBMITTED, actor=member.user_id, company_id=member.company_id,
        metadata={"application_id": application.id, "target_level": application.target_level},
    )  # fmt: skip
    return await _view(session, member.company_id)


@router.post("/applications/{application_id}/withdraw", response_model=VerificationOut)
async def withdraw(application_id: str, request: Request, member: OwnerOrAdmin, session: DbSession) -> VerificationOut:
    """The company takes an application back before a decision. Papers stay on file for 180 days, then the cleanup job removes them."""
    application = await _own_application(session, member.company_id, application_id)
    if application.status not in ("draft", "submitted", "needs_changes"):
        raise AppError("CONFLICT", "This application can no longer be withdrawn.", 409)
    await session.execute(
        update(VerificationApplication)
        .where(VerificationApplication.id == application.id)
        .values(status="withdrawn", updated_at=func.now())
    )
    await write_audit(
        session, request, audit.VERIFICATION_WITHDRAWN, actor=member.user_id, company_id=member.company_id,
        metadata={"application_id": application.id},
    )  # fmt: skip
    return await _view(session, member.company_id)
