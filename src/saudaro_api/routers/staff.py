"""Staff tools: review queue, papers, decisions, takedowns and reports (doc section 8).

Every route reads the staff flag from the database on each call and answers 404 on any other host.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Query, Request, Response
from itsdangerous import BadSignature, URLSafeTimedSerializer
from sqlalchemy import and_, func, insert, or_, select, text, update
from sqlalchemy.exc import IntegrityError

from saudaro_api import audit, growth_core, media, passport_core
from saudaro_api.access import StaffOnly
from saudaro_api.accounts import write_audit
from saudaro_api.deps import DbSession, Svc
from saudaro_api.errors import AppError
from saudaro_api.models import Company
from saudaro_api.models_chat import Message
from saudaro_api.models_m2 import (
    CertificationType,
    Product,
    Report,
    StoreCertificate,
    StoreProfile,
    VerificationApplication,
    VerificationDocument,
    VerificationEvent,
)
from saudaro_api.schemas_m2 import ApplicationDecisionIn, CertDecisionIn, DecisionIn, ReasonIn, ResolveIn
from saudaro_api.security import sha256_hex
from saudaro_api.storage import KYC_BUCKET, PRIVATE_BUCKET, StorageUnavailable
from saudaro_api.verification_rules import required_kinds, store_type

router = APIRouter(prefix="/v1/staff", tags=["staff"])
FILE_LINK_SECONDS = 60
OPEN_REVIEW = ("submitted", "in_review")


def _not_found() -> AppError:
    return AppError("NOT_FOUND", "Not found.", 404)


def _uuid(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise _not_found() from None


def _signer(svc: Svc) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(svc.settings.field_enc_keys.get_secret_value(), salt="staff-file-link")


def _normalise_registration(value: str) -> str:
    return "".join(ch for ch in value.upper() if ch.isalnum())


# ------------------------------------------------------------------ review queue
@router.get("/applications")
async def queue(
    staff: StaffOnly,
    session: DbSession,
    status: Annotated[str, Query(pattern="^(submitted|in_review|all)$")] = "submitted",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, Any]:
    stmt = (
        select(VerificationApplication, Company.legal_name, Company.country, Company.kind)
        .join(Company, Company.id == VerificationApplication.company_id)
        .where(VerificationApplication.status.in_(OPEN_REVIEW if status == "all" else (status,)))
        .order_by(VerificationApplication.submitted_at)
        .limit(limit)
    )
    rows = (await session.execute(stmt)).all()
    return {
        "items": [
            {
                "id": a.id,
                "company": name,
                "country": country,
                "target_level": a.target_level,
                "status": a.status,
                "high_risk": a.high_risk,
                "submitted_at": a.submitted_at,
                "awaiting_second_reviewer": a.first_approved_by is not None,
            }
            for a, name, country, _kind in rows
        ]
    }


async def _application(session: DbSession, application_id: str) -> Any:
    row = (
        await session.execute(
            select(VerificationApplication).where(VerificationApplication.id == _uuid(application_id))
        )
    ).scalar_one_or_none()
    if row is None:
        raise _not_found()
    return row


@router.get("/applications/{application_id}")
async def application_detail(application_id: str, staff: StaffOnly, svc: Svc, session: DbSession) -> dict[str, Any]:
    app_row = await _application(session, application_id)
    company = (await session.execute(select(Company).where(Company.id == app_row.company_id))).scalar_one()
    papers = (
        (
            await session.execute(
                select(VerificationDocument)
                .where(VerificationDocument.application_id == app_row.id)
                .order_by(VerificationDocument.created_at)
            )
        )
        .scalars()
        .all()
    )
    registration = (
        svc.crypto.decrypt(company.registration_no_enc, context=f"company:{company.id}:registration_no")
        if company.registration_no_enc
        else None
    )
    return {
        "id": app_row.id,
        "status": app_row.status,
        "target_level": app_row.target_level,
        "high_risk": app_row.high_risk,
        "needs_second_reviewer": app_row.high_risk or app_row.target_level == 3,
        "first_approved_by": app_row.first_approved_by,
        "company": {
            "id": company.id,
            "legal_name": company.legal_name,
            "kind": company.kind,
            "country": company.country,
            "level": company.verification_level,
            "registration_no": registration,
        },
        "required": required_kinds(store_type(company.kind, company.business_type), app_row.target_level),
        "papers": [
            {
                "id": p.id,
                "kind": p.kind,
                "status": p.status,
                "mime": p.mime,
                "size_bytes": p.size_bytes,
                "original_name": p.original_name,
                "reject_reason": p.reject_reason,
            }
            for p in papers
        ],
    }


# ------------------------------------------------------------------ papers
@router.post("/applications/{application_id}/documents/{document_id}/link")
async def paper_link(
    application_id: str, document_id: str, request: Request, staff: StaffOnly, svc: Svc, session: DbSession
) -> dict[str, Any]:
    """Opening a paper is itself written to the audit log. The link works once for 60 seconds."""
    app_row = await _application(session, application_id)
    paper = (
        await session.execute(
            select(VerificationDocument).where(
                VerificationDocument.id == _uuid(document_id), VerificationDocument.application_id == app_row.id
            )
        )
    ).scalar_one_or_none()
    if paper is None:
        raise _not_found()
    await write_audit(
        session, request, audit.VERIFICATION_PAPER_OPENED, actor=staff.user_id, company_id=paper.company_id,
        metadata={"document_id": paper.id, "kind": paper.kind},
    )  # fmt: skip
    token = _signer(svc).dumps({"d": paper.id, "u": staff.user_id})
    return {"url": f"/v1/staff/files/{token}", "expires_in": FILE_LINK_SECONDS}


@router.get("/files/{token}")
async def open_file(token: str, staff: StaffOnly, svc: Svc, session: DbSession) -> Response:
    try:
        claim = _signer(svc).loads(token, max_age=FILE_LINK_SECONDS)
    except BadSignature:
        raise _not_found() from None
    if claim.get("u") != staff.user_id:
        raise _not_found()
    paper = (
        await session.execute(select(VerificationDocument).where(VerificationDocument.id == claim["d"]))
    ).scalar_one_or_none()
    if paper is None:
        raise _not_found()
    try:
        sealed = await svc.storage.get(KYC_BUCKET, paper.file_path)
    except StorageUnavailable as exc:
        raise AppError("INTERNAL_ERROR", "Something went wrong on our side. Please try again.", 503) from exc
    data = media.decrypt_file(svc.crypto, sealed, paper.wrapped_key, context=f"kyc:{paper.company_id}:{paper.id}")
    return Response(
        data,
        media_type=paper.mime,
        headers={"content-disposition": "inline", "x-content-type-options": "nosniff", "cache-control": "no-store"},
    )


@router.post("/applications/{application_id}/documents/{document_id}/decision")
async def paper_decision(
    application_id: str, document_id: str, body: DecisionIn, request: Request, staff: StaffOnly, session: DbSession
) -> dict[str, str]:
    app_row = await _application(session, application_id)
    if app_row.status not in OPEN_REVIEW:
        raise AppError("APPLICATION_LOCKED", "This application is not in review.", 409)
    if body.decision == "reject" and not body.reason_code:
        raise AppError(
            "VALIDATION_FAILED", "Some fields are invalid.", 422,
            extra={"field_errors": [{"field": "reason_code", "message": "Give a reason for rejecting this paper."}]},
        )  # fmt: skip
    paper = (
        await session.execute(
            select(VerificationDocument).where(
                VerificationDocument.id == _uuid(document_id), VerificationDocument.application_id == app_row.id
            )
        )
    ).scalar_one_or_none()
    if paper is None:
        raise _not_found()
    accepted = body.decision == "accept"
    await session.execute(
        update(VerificationDocument)
        .where(VerificationDocument.id == paper.id)
        .values(
            status="accepted" if accepted else "rejected",
            reject_reason=None if accepted else body.reason_code,
            reject_note=None if accepted else body.note,
            decided_by=staff.user_id,
            decided_at=func.now(),
        )
    )
    await session.execute(
        update(VerificationApplication).where(VerificationApplication.id == app_row.id).values(status="in_review")
    )
    await write_audit(
        session, request, audit.VERIFICATION_PAPER_DECIDED, actor=staff.user_id, company_id=paper.company_id,
        metadata={"document_id": paper.id, "decision": body.decision, "reason": body.reason_code},
    )  # fmt: skip
    return {"status": "accepted" if accepted else "rejected"}


# ------------------------------------------------------------------ the decision
async def _finalise(
    session: DbSession, request: Request, svc: Svc, app_row: Any, staff: Any, note: str
) -> dict[str, Any]:
    company = (await session.execute(select(Company).where(Company.id == app_row.company_id))).scalar_one()
    if company.registration_no_enc:
        plain = svc.crypto.decrypt(company.registration_no_enc, context=f"company:{company.id}:registration_no")
        digest = sha256_hex(_normalise_registration(plain))
        try:
            async with session.begin_nested():
                await session.execute(
                    update(Company).where(Company.id == company.id).values(registration_no_hash=digest)
                )
        except IntegrityError:
            raise AppError(
                "CONFLICT",
                "This registration number is already used by another company. Send it to a senior reviewer.",
                409,
            ) from None
    until = datetime.now(UTC).date() + timedelta(days=365)
    previous = int(company.verification_level)
    await session.execute(
        text("SELECT app.set_company_level(:c, :l, :u)"), {"c": company.id, "l": app_row.target_level, "u": until}
    )
    await session.execute(
        insert(VerificationEvent).values(
            company_id=company.id,
            application_id=app_row.id,
            level_from=previous,
            level_to=app_row.target_level,
            reason=note[:500],
            actor_id=staff.user_id,
        )
    )
    await session.execute(
        update(VerificationApplication)
        .where(VerificationApplication.id == app_row.id)
        .values(
            status="approved",
            reviewed_by=staff.user_id,
            reviewed_at=func.now(),
            decision_note=note,
            next_check_at=until,
        )
    )
    await write_audit(
        session, request, audit.VERIFICATION_LEVEL_CHANGED, actor=staff.user_id, company_id=company.id,
        metadata={"from": previous, "to": app_row.target_level},
    )  # fmt: skip
    if app_row.target_level >= 2:
        await growth_core.on_verified(session, svc, company.id)
    return {"status": "approved", "level": app_row.target_level, "verified_until": until}


@router.post("/applications/{application_id}/decision")
async def decide(
    application_id: str, body: ApplicationDecisionIn, request: Request, staff: StaffOnly, svc: Svc, session: DbSession
) -> dict[str, Any]:
    app_row = await _application(session, application_id)
    if app_row.status not in OPEN_REVIEW:
        raise AppError("APPLICATION_LOCKED", "This application is not in review.", 409)
    if body.high_risk and not app_row.high_risk:
        await session.execute(
            update(VerificationApplication).where(VerificationApplication.id == app_row.id).values(high_risk=True)
        )
        app_row.high_risk = True
    if body.decision in ("needs_changes", "reject"):
        status = "needs_changes" if body.decision == "needs_changes" else "rejected"
        await session.execute(
            update(VerificationApplication)
            .where(VerificationApplication.id == app_row.id)
            .values(
                status=status,
                reviewed_by=staff.user_id,
                reviewed_at=func.now(),
                decision_note=body.note,
                first_approved_by=None,
            )
        )
        return {"status": status}
    papers = (
        (await session.execute(select(VerificationDocument).where(VerificationDocument.application_id == app_row.id)))
        .scalars()
        .all()
    )
    latest: dict[str, Any] = {}
    for p in sorted(papers, key=lambda x: x.created_at):
        latest[p.kind] = p
    company = (await session.execute(select(Company).where(Company.id == app_row.company_id))).scalar_one()
    wanted = [k for k in required_kinds(store_type(company.kind, company.business_type), app_row.target_level)]
    if any(k not in latest or latest[k].status != "accepted" for k in wanted):
        raise AppError("PAPERS_PENDING", "Every paper must be accepted before approval.", 409)
    if app_row.high_risk or app_row.target_level == 3:
        if app_row.first_approved_by is None:
            await session.execute(
                update(VerificationApplication)
                .where(VerificationApplication.id == app_row.id)
                .values(first_approved_by=staff.user_id, status="in_review", decision_note=body.note)
            )
            return {"status": "awaiting_second_reviewer"}
        if app_row.first_approved_by == staff.user_id:
            raise AppError("SECOND_REVIEWER_REQUIRED", "A second reviewer must approve this application.", 409)
    return await _finalise(session, request, svc, app_row, staff, body.note)


# ------------------------------------------------------------------ certificates
@router.get("/certificates")
async def pending_certificates(staff: StaffOnly, session: DbSession) -> dict[str, Any]:
    rows = (
        await session.execute(
            select(StoreCertificate, CertificationType.code, Company.legal_name)
            .join(CertificationType, CertificationType.id == StoreCertificate.certification_type_id)
            .join(Company, Company.id == StoreCertificate.company_id)
            .where(StoreCertificate.status == "pending")
            .order_by(StoreCertificate.created_at)
            .limit(100)
        )
    ).all()
    return {
        "items": [
            {"id": c.id, "company": name, "type": code, "number": c.number, "issuer": c.issuer, "valid_to": c.valid_to}
            for c, code, name in rows
        ]
    }


@router.post("/certificates/{certificate_id}/decision")
async def certificate_decision(
    certificate_id: str, body: CertDecisionIn, request: Request, staff: StaffOnly, session: DbSession
) -> dict[str, str]:
    cert = (
        await session.execute(select(StoreCertificate).where(StoreCertificate.id == _uuid(certificate_id)))
    ).scalar_one_or_none()
    if cert is None:
        raise _not_found()
    status = "checked" if body.decision == "accept" else "rejected"
    await session.execute(
        update(StoreCertificate).where(StoreCertificate.id == cert.id).values(status=status, checked_at=func.now())
    )
    await write_audit(
        session, request, audit.CERTIFICATE_DECIDED, actor=staff.user_id, company_id=cert.company_id,
        metadata={"certificate_id": cert.id, "decision": status},
    )  # fmt: skip
    return {"status": status}


@router.get("/certificates/{certificate_id}/link")
async def certificate_link(
    certificate_id: str, request: Request, staff: StaffOnly, svc: Svc, session: DbSession
) -> dict[str, Any]:
    cert = (
        await session.execute(select(StoreCertificate).where(StoreCertificate.id == _uuid(certificate_id)))
    ).scalar_one_or_none()
    if cert is None:
        raise _not_found()
    try:
        url = await svc.storage.signed_url(PRIVATE_BUCKET, cert.file_path, FILE_LINK_SECONDS)
    except StorageUnavailable as exc:
        raise AppError("INTERNAL_ERROR", "Something went wrong on our side. Please try again.", 503) from exc
    return {"url": url, "expires_in": FILE_LINK_SECONDS}


# ------------------------------------------------------------------ takedowns
@router.post("/stores/{slug}/suspend")
async def suspend_store(
    slug: str, body: ReasonIn, request: Request, staff: StaffOnly, session: DbSession
) -> dict[str, str]:
    row = (await session.execute(select(StoreProfile.company_id).where(StoreProfile.slug == slug))).first()
    if row is None:
        raise _not_found()
    await session.execute(
        update(StoreProfile).where(StoreProfile.company_id == row.company_id).values(status="suspended")
    )
    await growth_core.on_suspended(session, row.company_id)
    await write_audit(
        session,
        request,
        audit.STORE_SUSPENDED,
        actor=staff.user_id,
        company_id=row.company_id,
        metadata={"reason": body.reason},
    )
    return {"status": "suspended"}


@router.post("/stores/{slug}/restore")
async def restore_store(
    slug: str, body: ReasonIn, request: Request, staff: StaffOnly, session: DbSession
) -> dict[str, str]:
    row = (await session.execute(select(StoreProfile.company_id).where(StoreProfile.slug == slug))).first()
    if row is None:
        raise _not_found()
    await session.execute(
        update(StoreProfile).where(StoreProfile.company_id == row.company_id).values(status="published")
    )
    await write_audit(
        session,
        request,
        audit.STORE_PUBLISHED,
        actor=staff.user_id,
        company_id=row.company_id,
        metadata={"reason": body.reason},
    )
    return {"status": "published"}


@router.post("/products/{product_id}/takedown")
async def takedown_product(
    product_id: str, body: ReasonIn, request: Request, staff: StaffOnly, session: DbSession
) -> dict[str, str]:
    row = (await session.execute(select(Product.company_id).where(Product.id == _uuid(product_id)))).first()
    if row is None:
        raise _not_found()
    await session.execute(update(Product).where(Product.id == product_id).values(status="hidden"))
    await write_audit(
        session, request, audit.PRODUCT_TAKEDOWN, actor=staff.user_id, company_id=row.company_id,
        metadata={"product_id": product_id, "reason": body.reason},
    )  # fmt: skip
    return {"status": "hidden"}


@router.post("/reviews/{review_id}/hide")
async def hide_review(
    review_id: str, body: ReasonIn, request: Request, staff: StaffOnly, session: DbSession
) -> dict[str, str]:
    await passport_core.hide_public(session, _uuid(review_id), body.reason)
    await write_audit(
        session,
        request,
        audit.REVIEW_HIDDEN,
        actor=staff.user_id,
        metadata={"review_id": review_id, "reason": body.reason},
    )
    return {"status": "hidden"}


# ------------------------------------------------------------------ reports
@router.get("/reports")
async def open_reports(staff: StaffOnly, session: DbSession) -> dict[str, Any]:
    rows = (
        (await session.execute(select(Report).where(Report.status == "open").order_by(Report.created_at).limit(100)))
        .scalars()
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "reason": r.reason,
                "note": r.note,
                "created_at": r.created_at,
            }
            for r in rows
        ]
    }


@router.post("/reports/{report_id}/resolve")
async def resolve_report(
    report_id: str, body: ResolveIn, request: Request, staff: StaffOnly, session: DbSession
) -> dict[str, str]:
    row = (await session.execute(select(Report).where(Report.id == _uuid(report_id)))).scalar_one_or_none()
    if row is None:
        raise _not_found()
    await session.execute(
        update(Report)
        .where(Report.id == row.id)
        .values(status=body.action, resolved_by=staff.user_id, resolved_note=body.note, resolved_at=func.now())
    )
    await write_audit(
        session, request, audit.REPORT_RESOLVED, actor=staff.user_id,
        metadata={"report_id": row.id, "action": body.action},
    )  # fmt: skip
    return {"status": body.action}


@router.get("/threads/{thread_id}/messages")
async def reported_thread(
    thread_id: str,
    request: Request,
    staff: StaffOnly,
    session: DbSession,
    reason: Annotated[str, Query(min_length=5, max_length=200)],
) -> dict[str, Any]:
    """Staff read a thread only while a report is open on it (or on one of its messages); every read is audit logged."""
    tid = _uuid(thread_id)
    open_report = (
        await session.execute(
            select(Report.id)
            .where(Report.status == "open")
            .where(
                or_(
                    and_(Report.target_type == "thread", Report.target_id == tid),
                    and_(
                        Report.target_type == "message",
                        Report.target_id.in_(select(Message.ref).where(Message.thread_id == tid)),
                    ),
                )
            )
            .limit(1)
        )
    ).first()
    if open_report is None:
        raise _not_found()
    rows = (
        (await session.execute(select(Message).where(Message.thread_id == tid).order_by(Message.id).limit(500)))
        .scalars()
        .all()
    )
    await write_audit(
        session, request, "staff.thread_read", actor=staff.user_id, metadata={"thread_id": tid, "reason": reason[:200]}
    )
    return {
        "items": [
            {
                "id": m.id,
                "ref": m.ref,
                "type": m.type,
                "body": m.original_body or m.body,
                "masked": m.masked,
                "sender_company_id": m.sender_company_id,
                "created_at": m.created_at,
            }
            for m in rows
        ]
    }
