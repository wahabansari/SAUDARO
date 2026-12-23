"""Sample requests (doc sections 5 and 6). The buyer's delivery details are encrypted and shown to the seller only
after the seller accepts, and are hidden again 90 days after delivery."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from sqlalchemy import and_, or_, select

from saudaro_api import ratelimit
from saudaro_api.access import throttle_subject
from saudaro_api.chat_core import (
    SENDER_ROLES,
    add_message,
    company_mini,
    ensure_member,
    refuse_if_blocked,
    system_message,
)
from saudaro_api.deps import AnyMember, DbSession, Member, Svc, require_role
from saudaro_api.errors import AppError
from saudaro_api.models_chat import SampleDelivery, SampleRequest, Thread
from saudaro_api.models_m2 import Product, StoreProfile
from saudaro_api.notify import notify
from saudaro_api.offer_core import get_or_create_thread, parse_key, remember_answer, stored_answer
from saudaro_api.paging import CursorSigner, query_hash
from saudaro_api.realtime import thread_event
from saudaro_api.rfq_core import audit_as, not_found, uuid_or_404
from saudaro_api.schemas_chat import (
    SampleDeliveryOut,
    SampleIn,
    SampleOut,
    SamplePage,
    SampleReasonIn,
    ShipIn,
)

router = APIRouter(prefix="/v1/samples", tags=["samples"])
Sender = Annotated[Member, Depends(require_role(*SENDER_ROLES))]
IdemKey = Annotated[str | None, Header(alias="Idempotency-Key", max_length=64)]
PAGE = 20
DELIVERY_HIDE_DAYS = 90
STATUS_FILTER = Annotated[str | None, Query(pattern="^(requested|accepted|declined|shipped|delivered|cancelled)$")]


def _ctx(request_id: str, field: str) -> str:
    return f"sample:{request_id}:{field}"


async def _out(session: DbSession, svc: Svc, member: Member, s: SampleRequest) -> SampleOut:
    me = member.company_id
    mine_is_buyer = s.buyer_company_id == me
    title = (
        (await session.execute(select(Product.title).where(Product.id == s.product_id))).scalar_one_or_none()
        if s.product_id
        else None
    )
    delivery: SampleDeliveryOut | None = None
    hidden_after = s.delivered_at and datetime.now(UTC) - s.delivered_at > timedelta(days=DELIVERY_HIDE_DAYS)
    visible = (mine_is_buyer or s.status in ("accepted", "shipped", "delivered")) and not (
        hidden_after and not mine_is_buyer
    )
    if visible:
        d = await session.get(SampleDelivery, s.id)
        if d is not None:
            delivery = SampleDeliveryOut(
                company=d.company_name,
                contact=d.contact_name,
                phone=svc.crypto.decrypt(d.phone_enc, context=_ctx(s.id, "phone")) if d.phone_enc else None,
                address=svc.crypto.decrypt(d.address_enc, context=_ctx(s.id, "address")) if d.address_enc else None,
                city=d.city,
                country=d.country,
            )
    other = s.seller_company_id if mine_is_buyer else s.buyer_company_id
    return SampleOut(
        id=s.id,
        thread_id=s.thread_id,
        product_id=s.product_id,
        product_title=title,
        other=await company_mini(session, other),
        i_am="buyer" if mine_is_buyer else "seller",
        type=s.type,
        qty=s.qty,
        unit=s.unit,
        test_purpose=s.test_purpose,
        courier_mode=s.courier_mode,
        fee_amount=s.fee_amount,
        fee_currency=s.fee_currency,
        note=s.note,
        status=s.status,
        decline_reason=s.decline_reason,
        courier=s.courier,
        tracking_no=s.tracking_no,
        shipped_at=s.shipped_at,
        delivered_at=s.delivered_at,
        created_at=s.created_at,
        delivery=delivery,
    )


async def _announce(session: DbSession, s: SampleRequest, text: str, kind: str, actor: Member) -> None:
    thread = (await session.execute(select(Thread).where(Thread.id == s.thread_id))).scalar_one()
    await system_message(session, thread, text)
    await thread_event(
        session,
        thread.id,
        "sample",
        "sample.updated",
        [s.buyer_company_id, s.seller_company_id],
        {"sample_id": s.id, "status": s.status},
    )
    target = s.seller_company_id if actor.company_id == s.buyer_company_id else s.buyer_company_id
    await notify(session, [target], kind, {"thread_id": thread.id, "sample_id": s.id}, actor=actor.company_id)


@router.post("", response_model=SampleOut, status_code=201)
async def create_sample(
    body: SampleIn,
    request: Request,
    response: Response,
    member: Sender,
    svc: Svc,
    session: DbSession,
    key: IdemKey = None,
) -> SampleOut:
    idem = parse_key(key, required=False)
    if idem and (hit := await stored_answer(session, member.user_id, idem, "sample.create")) is not None:
        response.status_code = 200
        return SampleOut.model_validate(hit)
    product = (
        await session.execute(
            select(Product.id, Product.company_id, Product.samples_available, Product.title).where(
                Product.id == str(body.product_id), Product.status == "published"
            )
        )
    ).first()
    store_ok = (
        (
            await session.execute(
                select(StoreProfile.company_id).where(
                    StoreProfile.company_id == product.company_id, StoreProfile.status == "published"
                )
            )
        ).first()
        if product
        else None
    )
    if product is None or store_ok is None or product.company_id == member.company_id:
        raise not_found()
    if not product.samples_available:
        raise AppError("SAMPLE_NOT_OFFERED", "This product does not offer samples.", 409)
    await refuse_if_blocked(session, member.company_id, product.company_id)
    await throttle_subject(svc, ratelimit.SAMPLE_REQUEST, member.company_id)
    thread, _ = await get_or_create_thread(
        session, buyer=member.company_id, seller=product.company_id, kind="product", product_id=product.id
    )
    if thread.status == "closed":
        raise AppError("THREAD_CLOSED", "This conversation is closed.", 409)
    row = SampleRequest(
        thread_id=thread.id,
        product_id=product.id,
        buyer_company_id=member.company_id,
        seller_company_id=product.company_id,
        created_by=member.user_id,
        type=body.type,
        qty=body.qty,
        unit=body.unit,
        test_purpose=body.test_purpose,
        courier_mode=body.courier_mode,
        fee_amount=body.fee_amount if body.type == "paid" else None,
        fee_currency=body.fee_currency if body.type == "paid" else None,
        note=body.note,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    d = body.delivery
    session.add(
        SampleDelivery(
            sample_request_id=row.id,
            company_name=d.company,
            contact_name=d.contact,
            phone_enc=svc.crypto.encrypt(d.phone, context=_ctx(row.id, "phone")),
            address_enc=svc.crypto.encrypt(d.address, context=_ctx(row.id, "address")),
            city=d.city,
            country=d.country,
        )
    )
    await session.flush()
    await ensure_member(session, thread.id, member.user_id, member.company_id)
    await add_message(
        session,
        thread,
        type="sample",
        sender_user_id=member.user_id,
        sender_company_id=member.company_id,
        sample_id=row.id,
    )
    await notify(
        session,
        [product.company_id],
        "sample.requested",
        {"thread_id": thread.id, "sample_id": row.id},
        actor=member.company_id,
    )
    await audit_as(session, request, member, "sample.requested", {"sample_id": row.id, "thread_id": thread.id})
    out = await _out(session, svc, member, row)
    if idem:
        await remember_answer(session, member.user_id, idem, "sample.create", 201, out.model_dump(mode="json"))
    return out


@router.get("", response_model=SamplePage)
async def list_samples(
    member: AnyMember,
    svc: Svc,
    session: DbSession,
    status: STATUS_FILTER = None,
    cursor: Annotated[str | None, Query(max_length=400)] = None,
) -> SamplePage:
    me = member.company_id
    query = select(SampleRequest).where(
        or_(SampleRequest.buyer_company_id == me, SampleRequest.seller_company_id == me)
    )
    if status:
        query = query.where(SampleRequest.status == status)
    signer = CursorSigner(svc.settings.field_enc_keys.get_secret_value())
    qh = query_hash({"s": status, "c": me})
    if cursor:
        c = signer.read(cursor, query=qh)
        at = datetime.fromisoformat(c["t"])
        query = query.where(
            or_(SampleRequest.created_at < at, and_(SampleRequest.created_at == at, SampleRequest.id < c["i"]))
        )
    rows = (
        (
            await session.execute(
                query.order_by(SampleRequest.created_at.desc(), SampleRequest.id.desc()).limit(PAGE + 1)
            )
        )
        .scalars()
        .all()
    )
    page = list(rows[:PAGE])
    nxt = signer.make({"t": page[-1].created_at.isoformat(), "i": page[-1].id}, query=qh) if len(rows) > PAGE else None
    return SamplePage(items=[await _out(session, svc, member, s) for s in page], next_cursor=nxt)


async def _mine(session: DbSession, member: Member, sample_id: str, *, lock: bool = False) -> SampleRequest:
    query = select(SampleRequest).where(
        SampleRequest.id == uuid_or_404(sample_id),
        or_(SampleRequest.buyer_company_id == member.company_id, SampleRequest.seller_company_id == member.company_id),
    )
    row = (await session.execute(query.with_for_update() if lock else query)).scalar_one_or_none()
    if row is None:
        raise not_found()
    return row


@router.get("/{sample_id}", response_model=SampleOut)
async def get_sample(sample_id: str, member: AnyMember, svc: Svc, session: DbSession) -> SampleOut:
    return await _out(session, svc, member, await _mine(session, member, sample_id))


def _need(member: Member, s: SampleRequest, side: str, allowed: tuple[str, ...]) -> None:
    owner = s.seller_company_id if side == "seller" else s.buyer_company_id
    if member.company_id != owner:
        raise AppError("FORBIDDEN", "Only the other company can do this.", 403)
    if s.status not in allowed:
        raise AppError("CONFLICT", "This sample request is not in a state that allows this.", 409)


async def _move(
    session: DbSession,
    svc: Svc,
    member: Member,
    request: Request,
    s: SampleRequest,
    status: str,
    text: str,
    kind: str,
    **fields: Any,
) -> SampleOut:
    s.status = status
    for k, v in fields.items():
        setattr(s, k, v)
    s.updated_at = datetime.now(UTC)
    await session.flush()
    await _announce(session, s, text, kind, member)
    await audit_as(session, request, member, f"sample.{status}", {"sample_id": s.id})
    return await _out(session, svc, member, s)


@router.post("/{sample_id}/accept", response_model=SampleOut)
async def accept(sample_id: str, request: Request, member: Sender, svc: Svc, session: DbSession) -> SampleOut:
    s = await _mine(session, member, sample_id, lock=True)
    _need(member, s, "seller", ("requested",))
    return await _move(session, svc, member, request, s, "accepted", "Sample request accepted", "sample.accepted")


@router.post("/{sample_id}/decline", response_model=SampleOut)
async def decline(
    sample_id: str, body: SampleReasonIn, request: Request, member: Sender, svc: Svc, session: DbSession
) -> SampleOut:
    s = await _mine(session, member, sample_id, lock=True)
    _need(member, s, "seller", ("requested",))
    return await _move(
        session,
        svc,
        member,
        request,
        s,
        "declined",
        "Sample request declined",
        "sample.declined",
        decline_reason=body.reason,
    )


@router.post("/{sample_id}/ship", response_model=SampleOut)
async def ship(
    sample_id: str, body: ShipIn, request: Request, member: Sender, svc: Svc, session: DbSession
) -> SampleOut:
    s = await _mine(session, member, sample_id, lock=True)
    _need(member, s, "seller", ("accepted",))
    return await _move(
        session,
        svc,
        member,
        request,
        s,
        "shipped",
        "Sample shipped, tracking added",
        "sample.shipped",
        courier=body.courier,
        tracking_no=body.tracking_no,
        shipped_at=datetime.now(UTC),
    )


@router.post("/{sample_id}/delivered", response_model=SampleOut)
async def delivered(sample_id: str, request: Request, member: Sender, svc: Svc, session: DbSession) -> SampleOut:
    s = await _mine(session, member, sample_id, lock=True)
    _need(member, s, "buyer", ("shipped",))
    return await _move(
        session,
        svc,
        member,
        request,
        s,
        "delivered",
        "Sample delivered",
        "sample.delivered",
        delivered_at=datetime.now(UTC),
    )


@router.post("/{sample_id}/cancel", response_model=SampleOut)
async def cancel(sample_id: str, request: Request, member: Sender, svc: Svc, session: DbSession) -> SampleOut:
    s = await _mine(session, member, sample_id, lock=True)
    _need(member, s, "buyer", ("requested", "accepted"))
    return await _move(session, svc, member, request, s, "cancelled", "Sample request cancelled", "sample.declined")
