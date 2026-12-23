"""The one way Module 3 tells people about things (doc section 7).

`notify` checks preferences, writes the in-app row, sends a live event and queues an email when the kind and the
person's choice call for one. Nothing sends email directly from a route. Events, emails and logs carry ids and the
other company's name only: never message text, prices, files or contact details.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.logging import get_logger
from saudaro_api.models import Company, CompanyMember, NotificationPreference, Profile
from saudaro_api.models_chat import EmailOutbox, Notification, ThreadMember
from saudaro_api.models_m2 import StoreProfile
from saudaro_api.models_m3 import Rfq
from saudaro_api.realtime import notify_event

log = get_logger(__name__)

RECIPIENT_ROLES = ("owner", "admin", "sales")
DAILY_RFQ_EMAIL_CAP = 20


@dataclass(frozen=True)
class Kind:
    pref_key: str
    email: bool  # email by default
    title: Callable[[dict[str, Any]], str]
    link: Callable[[dict[str, Any]], str]


def _who(d: dict[str, Any]) -> str:
    return str(d.get("name") or "a company")


def _rfq_buyer(d: dict[str, Any]) -> str:
    return f"/rfqs/{d['rfq_id']}"


def _rfq_seller(d: dict[str, Any]) -> str:
    return f"/board/{d['number']}" if d.get("number") else "/seller/rfqs"


def _chat(d: dict[str, Any]) -> str:
    return f"/chats/{d['thread_id']}" if d.get("thread_id") else "/chats"


KINDS: dict[str, Kind] = {
    "rfq.matched": Kind(
        "rfq_updates",
        True,
        lambda d: f"New RFQ: {d['product']}" if d.get("product") else "New RFQ for your store",
        _rfq_seller,
    ),
    "rfq.invited": Kind("rfq_updates", True, lambda d: "You were invited to quote", _rfq_seller),
    "rfq.quote_received": Kind("rfq_updates", True, lambda d: f"New quotation from {_who(d)}", _rfq_buyer),
    "rfq.quote_revised": Kind("rfq_updates", False, lambda d: f"{_who(d)} revised a quotation", _rfq_buyer),
    "rfq.edited": Kind("rfq_updates", False, lambda d: "The buyer changed the request", _rfq_seller),
    "rfq.extended": Kind("rfq_updates", False, lambda d: "The buyer changed the deadline", _rfq_seller),
    "rfq.closed": Kind("rfq_updates", False, lambda d: "The buyer closed the RFQ", _rfq_seller),
    "rfq.expiring": Kind("rfq_updates", True, lambda d: "Your RFQ closes tomorrow", _rfq_buyer),
    "rfq.expired": Kind("rfq_updates", True, lambda d: "Your RFQ closed", _rfq_buyer),
    "rfq.question": Kind(
        "rfq_updates", False, lambda d: "A store asked a question", lambda d: _rfq_buyer(d) + "?tab=qa"
    ),
    "rfq.answer": Kind("rfq_updates", False, lambda d: "The buyer answered your question", _rfq_seller),
    "thread.message": Kind("messages", True, lambda d: f"New message from {_who(d)}", _chat),
    "offer.received": Kind("offers", True, lambda d: f"New offer from {_who(d)}", _chat),
    "offer.expiring": Kind("offers", True, lambda d: "The offer ends soon", _chat),
    "offer.accepted": Kind("offers", True, lambda d: "Offer accepted, deal created", _chat),
    "sample.requested": Kind("samples", True, lambda d: f"Sample requested by {_who(d)}", lambda d: "/samples"),
    "sample.accepted": Kind("samples", True, lambda d: "Sample request accepted", lambda d: "/samples"),
    "sample.declined": Kind("samples", True, lambda d: "Sample request declined", lambda d: "/samples"),
    "sample.shipped": Kind("samples", True, lambda d: "Sample shipped, tracking added", lambda d: "/samples"),
    "sample.delivered": Kind("samples", True, lambda d: "Sample delivered", lambda d: "/samples"),
}


def _order(d: dict[str, Any]) -> str:
    return f"/orders/{d['order_id']}" if d.get("order_id") else "/orders"


def _pay(d: dict[str, Any]) -> str:
    return _order(d) + "/payments" if d.get("order_id") else "/orders"


def _dispute(d: dict[str, Any]) -> str:
    return f"/disputes/{d['dispute_id']}" if d.get("dispute_id") else "/disputes"


def _num(d: dict[str, Any]) -> str:
    return str(d.get("number") or "your order")


def _step(d: dict[str, Any]) -> str:
    return f"{_num(d)}, payment {d['step']}" if d.get("step") else _num(d)


# Module 4: orders, payments, disputes (doc sections 5, 7 and 8). Titles carry numbers and names only.
KINDS.update(
    {
        "order.created": Kind("orders", True, lambda d: f"Order {_num(d)} created from your deal", _order),
        "order.production_done": Kind("orders", True, lambda d: f"{_num(d)}: production is finished", _order),
        "order.inspection_done": Kind("orders", True, lambda d: f"{_num(d)}: inspection passed", _order),
        "order.shipped": Kind("orders", True, lambda d: f"{_num(d)} has shipped", _order),
        "order.delivered": Kind("orders", True, lambda d: f"{_num(d)} was marked delivered", _order),
        "order.completed": Kind("orders", True, lambda d: f"{_num(d)} is complete", _order),
        "order.cancelled": Kind("orders", True, lambda d: f"{_num(d)} was cancelled", _order),
        "order.document": Kind("orders", False, lambda d: f"{_num(d)}: a document was added", _order),
        "order.issue": Kind("orders", False, lambda d: f"{_num(d)}: a document needs a check", _order),
        "order.task_reminder": Kind("orders", False, lambda d: f"{_num(d)}: something is waiting for you", _order),
        "order.document_due": Kind("orders", False, lambda d: f"{_num(d)}: a document is due soon", _order),
        "order.auto_complete_soon": Kind("orders", True, lambda d: f"{_num(d)} completes soon", _order),
        "payment.due": Kind("payments", True, lambda d: f"{_step(d)} is due", _pay),
        "payment.due_soon": Kind("payments", True, lambda d: f"{_step(d)} is due soon", _pay),
        "payment.overdue": Kind("payments", True, lambda d: f"{_step(d)} is overdue", _pay),
        "payment.proof_sent": Kind("payments", True, lambda d: f"{_step(d)}: proof of payment sent", _pay),
        "payment.confirmed": Kind("payments", True, lambda d: f"{_step(d)}: payment confirmed", _pay),
        "payment.partial": Kind("payments", True, lambda d: f"{_step(d)}: part of the payment arrived", _pay),
        "payment.not_received": Kind("payments", True, lambda d: f"{_step(d)}: payment not received", _pay),
        "payment.lc_opened": Kind("payments", True, lambda d: f"{_step(d)}: the L/C is confirmed", _pay),
        "payment.details_shared": Kind("payments", True, lambda d: f"{_num(d)}: payment details are ready", _pay),
        "payment.details_changed": Kind(
            "payments",
            True,
            lambda d: (
                f"{_num(d)}: the seller's bank details changed. Saudaro never changes bank details by message. "
                "Confirm by phone before you pay"
            ),
            _pay,
        ),
        "refund.owed": Kind("payments", True, lambda d: f"{_num(d)}: a refund is owed", _pay),
        "refund.sent": Kind("payments", True, lambda d: f"{_num(d)}: the refund was sent", _pay),
        "refund.confirmed": Kind("payments", True, lambda d: f"{_num(d)}: the refund was confirmed", _pay),
        "refund.disputed": Kind(
            "payments", True, lambda d: f"{_num(d)}: the buyer says the refund did not arrive", _pay
        ),
        "refund.reminder": Kind("payments", True, lambda d: f"{_num(d)}: a refund is waiting", _pay),
        "dispute.opened": Kind("disputes", True, lambda d: f"A dispute was opened on {_num(d)}", _dispute),
        "dispute.reply_due": Kind("disputes", True, lambda d: f"{_num(d)}: your dispute reply is due soon", _dispute),
        "dispute.replied": Kind("disputes", True, lambda d: f"{_num(d)}: the seller replied to the dispute", _dispute),
        "dispute.evidence": Kind("disputes", False, lambda d: f"{_num(d)}: new dispute evidence", _dispute),
        "dispute.review": Kind(
            "disputes", True, lambda d: f"{_num(d)}: Saudaro staff are reviewing the dispute", _dispute
        ),
        "dispute.proposal": Kind(
            "disputes", True, lambda d: f"{_num(d)}: a proposal is waiting for your answer", _dispute
        ),
        "dispute.evidence_requested": Kind(
            "disputes", True, lambda d: f"{_num(d)}: staff asked for more evidence", _dispute
        ),
        "dispute.resolved": Kind("disputes", True, lambda d: f"{_num(d)}: the dispute is resolved", _dispute),
        "dispute.withdrawn": Kind("disputes", True, lambda d: f"{_num(d)}: the dispute was withdrawn", _dispute),
        "dispute.deadline": Kind("disputes", True, lambda d: f"{_num(d)}: a dispute deadline is near", _dispute),
        "review.received": Kind("orders", True, lambda d: f"{_num(d)}: a buyer reviewed your store", _order),
        "review.reply": Kind("orders", False, lambda d: f"{_num(d)}: the store replied to your review", _order),
    }
)


def _invoice(d: dict[str, Any]) -> str:
    return f"/invoices/{d['invoice_id']}" if d.get("invoice_id") else "/invoices"


def _inv(d: dict[str, Any]) -> str:
    return str(d.get("invoice_number") or "an invoice")


# Module 5: invoices, plans, referral. Titles carry numbers and names only.
KINDS.update(
    {
        "invoice.sent": Kind("invoices", True, lambda d: f"{_who(d)} sent you invoice {_inv(d)}", _invoice),
        "invoice.resent": Kind("invoices", False, lambda d: f"{_who(d)} sent invoice {_inv(d)} again", _invoice),
        "invoice.viewed": Kind("invoices", False, lambda d: f"{_who(d)} opened invoice {_inv(d)}", _invoice),
        "invoice.accepted": Kind("invoices", True, lambda d: f"{_who(d)} accepted proforma {_inv(d)}", _invoice),
        "invoice.paid": Kind("invoices", True, lambda d: f"Invoice {_inv(d)} is paid", _invoice),
        "invoice.overdue": Kind("invoices", True, lambda d: f"Invoice {_inv(d)} is overdue", _invoice),
        "invoice.expired": Kind("invoices", False, lambda d: f"Proforma {_inv(d)} expired", _invoice),
        "invoice.reminder": Kind("invoices", True, lambda d: f"Invoice {_inv(d)} is due soon", _invoice),
        "invoice.void": Kind("invoices", True, lambda d: f"Invoice {_inv(d)} was cancelled", _invoice),
        "plan.activated": Kind("plans", True, lambda d: "Your plan was updated", lambda d: "/account/plan"),
        "plan.expiring": Kind("plans", True, lambda d: "Your plan ends soon", lambda d: "/account/plan"),
        "plan.ended": Kind("plans", True, lambda d: "Your plan ended", lambda d: "/account/plan"),
        "plan.request_update": Kind("plans", True, lambda d: "Update on your plan request", lambda d: "/account/plan"),
        "referral.joined": Kind("referral", False, lambda d: "A company you invited signed up", lambda d: "/referral"),
        "referral.verified": Kind(
            "referral", True, lambda d: "A company you invited is verified", lambda d: "/referral"
        ),
        "referral.reward": Kind("referral", True, lambda d: "You earned a referral reward", lambda d: "/referral"),
        "claim.update": Kind(
            "referral", True, lambda d: "Update on your past-trade claim", lambda d: "/account/history"
        ),
    }
)

DATA_KEYS = {
    "rfq_id", "thread_id", "offer_id", "quotation_id", "sample_id", "deal_id", "order_id", "dispute_id", "number", "step",
    "invoice_id", "invoice_number",
}  # fmt: skip
PREF_KEYS = tuple(dict.fromkeys(k.pref_key for k in KINDS.values()))
# Email for these waits for the unread check (10 minutes) instead of going out at once.
DEFERRED_EMAIL = {"thread.message"}


async def company_name(session: AsyncSession, company_id: str) -> str:
    """The store name if the company has one, else its legal name."""
    store = (
        await session.execute(select(StoreProfile.display_name).where(StoreProfile.company_id == company_id))
    ).scalar_one_or_none()
    if store:
        return store
    return (
        await session.execute(select(Company.legal_name).where(Company.id == company_id))
    ).scalar_one_or_none() or ""


async def recipients(
    session: AsyncSession, company_ids: Sequence[str], users: Sequence[str], exclude_user: str | None
) -> list[tuple[str, str | None]]:
    """(user id, company id) for every active owner, admin or sales member of the companies, plus named users."""
    found: dict[str, str | None] = {}
    if company_ids:
        rows = await session.execute(
            select(CompanyMember.user_id, CompanyMember.company_id).where(
                CompanyMember.company_id.in_(list(company_ids)),
                CompanyMember.status == "active",
                CompanyMember.role.in_(RECIPIENT_ROLES),
            )
        )
        found.update({u: c for u, c in rows.all()})
    for u in users:
        found.setdefault(u, None)
    found.pop(exclude_user or "", None)
    return list(found.items())


async def _enrich(session: AsyncSession, data: dict[str, Any], actor: str | None) -> dict[str, Any]:
    out = dict(data)
    if actor and "name" not in out:
        out["name"] = await company_name(session, actor)
    rfq_id = out.get("rfq_id")
    if rfq_id and ("number" not in out or "product" not in out):
        row = (await session.execute(select(Rfq.number, Rfq.product_name).where(Rfq.id == rfq_id))).first()
        if row:
            out.setdefault("number", row.number)
            out.setdefault("product", row.product_name)
    return out


async def _wants_email(session: AsyncSession, user_id: str, kind: Kind) -> bool:
    saved = (
        await session.execute(
            select(NotificationPreference.email_enabled).where(
                NotificationPreference.user_id == user_id, NotificationPreference.event_key == kind.pref_key
            )
        )
    ).scalar_one_or_none()
    return kind.email if saved is None else bool(saved)


async def notify(
    session: AsyncSession,
    company_ids: Sequence[str],
    kind: str,
    data: dict[str, Any],
    *,
    users: Sequence[str] = (),
    exclude_user: str | None = None,
    actor: str | None = None,
) -> int:
    """Tells every owner, admin and sales member of `company_ids` (and `users`). Returns how many were told."""
    spec = KINDS[kind]
    people = await recipients(session, company_ids, users, exclude_user)
    if not people:
        return 0
    info = await _enrich(session, data, actor)
    thread_id = info.get("thread_id")
    muted: set[str] = set()
    if thread_id:
        muted = set(
            (
                await session.execute(
                    select(ThreadMember.user_id).where(ThreadMember.thread_id == thread_id, ThreadMember.muted)
                )
            ).scalars()
        )
    told = 0
    for user_id, company_id in people:
        if user_id in muted:
            continue
        if kind == "thread.message" and thread_id:
            # One unread notification per thread: more messages only change the thread's own unread count.
            already = (
                await session.execute(
                    select(Notification.id)
                    .where(
                        Notification.user_id == user_id,
                        Notification.kind == kind,
                        Notification.read_at.is_(None),
                        Notification.data["thread_id"].astext == str(thread_id),
                    )
                    .limit(1)
                )
            ).first()
            if already is not None:
                continue
        row = Notification(
            user_id=user_id,
            company_id=company_id,
            kind=kind,
            title=spec.title(info)[:200],
            link=spec.link(info)[:200],
            data={k: v for k, v in info.items() if k in DATA_KEYS},
        )
        session.add(row)
        await session.flush()
        await notify_event(session, "notification.new", users=[user_id], data={"id": row.id})
        told += 1
        if kind not in DEFERRED_EMAIL and await _wants_email(session, user_id, spec):
            await queue_email(session, user_id, kind, {"name": info.get("name"), "link": spec.link(info)})
    log.info("notify_done", kind=kind, told=told)
    return told


async def queue_email(session: AsyncSession, user_id: str, template: str, data: dict[str, Any]) -> None:
    """One row for the worker. RFQ matches beyond the daily cap wait for the digest instead."""
    status = "queued"
    if template == "rfq.matched":
        sent_today = (
            await session.execute(
                select(func.count())
                .select_from(EmailOutbox)
                .where(
                    EmailOutbox.user_id == user_id,
                    EmailOutbox.template == "rfq.matched",
                    EmailOutbox.status.in_(("queued", "sending", "sent")),
                    EmailOutbox.created_at > func.now() - func.make_interval(0, 0, 0, 0, 24),
                )
            )
        ).scalar_one()
        if sent_today >= DAILY_RFQ_EMAIL_CAP:
            status = "digest"
    has_address = (await session.execute(select(Profile.email).where(Profile.id == user_id))).scalar_one_or_none()
    if has_address:
        session.add(EmailOutbox(user_id=user_id, template=template, data=data, status=status))
