"""Module 5 scheduled jobs (docs/backend-module5.md section 7). Same rules as Module 4: an advisory lock per job,
and every job is safe to run twice. Run as `python -m saudaro_api.jobs.chat_jobs <name>`; the names are in `JOBS`.

The storage orphan sweep is the Module 3 one (`cleanup_orphan_files`): it already knows every Module 5 file key
through `m5_file_keys`, so a second sweep is not needed."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import entitlements as ent
from saudaro_api import growth_core as gc
from saudaro_api import invoice_core as ic
from saudaro_api.config import Settings
from saudaro_api.db.session import Database
from saudaro_api.email import Email, Mailer
from saudaro_api.jobs.order_jobs import _locked, _once
from saudaro_api.logging import get_logger
from saudaro_api.models import Company
from saudaro_api.models_chat import Outbox
from saudaro_api.models_m2 import Product, StoreProfile
from saudaro_api.models_m5 import (
    BrandAsset,
    EmailSuppression,
    HistoryClaim,
    HistoryFile,
    ImportJob,
    ImportRow,
    Invoice,
    InvoiceReminder,
    PlanEvent,
    PlanGrant,
    Referral,
    StoreVisitDaily,
    UsageCounter,
    VisitSeen,
)
from saudaro_api.notify import notify
from saudaro_api.security import FieldCrypto

log = get_logger(__name__)
OPEN_STATES = ("sent", "viewed", "accepted")
EXPIRING_SOON = timedelta(days=7)
INVITE_VALID = timedelta(days=60)
USAGE_KEEP = timedelta(days=400)
VISIT_KEEP = timedelta(days=400)


async def m5_file_keys(session: AsyncSession) -> set[str]:
    """Every Module 5 file a row points to, so the orphan sweep keeps them."""
    keys: set[str] = set()
    for column in (Invoice.pdf_path, BrandAsset.storage_path, ImportJob.file_path, HistoryFile.storage_path):
        keys |= {k for k in (await session.execute(select(column))).scalars() if k}
    return keys


async def _tell_invoice(session: AsyncSession, inv: Invoice, to_client: bool, kind: str) -> None:
    target, actor = (inv.client_company_id, inv.company_id) if to_client else (inv.company_id, inv.client_company_id)
    await notify(session, [target], kind, {"invoice_id": inv.id, "invoice_number": inv.number}, actor=actor)


# ------------------------------------------------------------------ invoices
async def mark_overdue(database: Database, now: datetime | None = None) -> int:
    today = (now or datetime.now(UTC)).date()
    done = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "invoices.mark_overdue"):
            return 0
        rows = (
            await session.execute(
                select(Invoice).where(Invoice.doc_type == "commercial", Invoice.status.in_(OPEN_STATES), Invoice.due_date < today).with_for_update(skip_locked=True)
            )
        ).scalars().all()  # fmt: skip
        for inv in rows:
            inv.status = "overdue"
            await session.flush()
            await ic.add_event(session, inv, "overdue")
            await _tell_invoice(session, inv, True, "invoice.overdue")
            await _tell_invoice(session, inv, False, "invoice.overdue")
            done += 1
    return done


async def expire_proformas(database: Database, now: datetime | None = None) -> int:
    today = (now or datetime.now(UTC)).date()
    done = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "invoices.expire_proformas"):
            return 0
        rows = (
            await session.execute(
                select(Invoice).where(Invoice.doc_type == "proforma", Invoice.status.in_(("sent", "viewed")), Invoice.valid_until < today).with_for_update(skip_locked=True)
            )
        ).scalars().all()  # fmt: skip
        for inv in rows:
            inv.status = "expired"
            await session.flush()
            await ic.add_event(session, inv, "expired")
            await _tell_invoice(session, inv, False, "invoice.expired")
            done += 1
    return done


async def send_reminders(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    done = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "invoices.send_reminders"):
            return 0
        due = (
            await session.execute(
                select(InvoiceReminder, Invoice).join(Invoice, Invoice.id == InvoiceReminder.invoice_id)
                .where(InvoiceReminder.sent_at.is_(None), InvoiceReminder.remind_at <= now)
                .with_for_update(of=InvoiceReminder, skip_locked=True)
            )
        ).all()  # fmt: skip
        for reminder, inv in due:
            reminder.sent_at = now
            if inv.status in (*OPEN_STATES, "overdue"):
                await ic.add_event(session, inv, "reminded")
                await _tell_invoice(session, inv, True, "invoice.reminder")
                done += 1
    return done


# ------------------------------------------------------------------ plans
async def expire_grants(database: Database, now: datetime | None = None) -> int:
    """A grant that ended starts a 14 day grace; the company hears about it once."""
    now = now or datetime.now(UTC)
    done = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "plans.expire_grants"):
            return 0
        ended = (
            (
                await session.execute(
                    select(PlanGrant).where(
                        PlanGrant.ends_at <= now, PlanGrant.ends_at > now - timedelta(days=ent.GRACE_DAYS)
                    )
                )
            )
            .scalars()
            .all()
        )
        for grant in ended:
            if (await ent.plan_of(session, grant.company_id, now=now)).code != "starter" or not await _once(
                session, "plan.ended", grant.id
            ):
                continue
            session.add(
                PlanEvent(company_id=grant.company_id, kind="downgrade_grace_started", meta={"grant_id": grant.id})
            )
            await notify(session, [grant.company_id], "plan.ended", {})
            done += 1
    return done


async def expiry_notice(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    done = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "plans.expiry_notice"):
            return 0
        soon = (
            (
                await session.execute(
                    select(PlanGrant).where(PlanGrant.ends_at > now, PlanGrant.ends_at <= now + EXPIRING_SOON)
                )
            )
            .scalars()
            .all()
        )
        for grant in soon:
            later = (
                await session.execute(
                    select(PlanGrant.id).where(
                        PlanGrant.company_id == grant.company_id, PlanGrant.ends_at > grant.ends_at
                    )
                )
            ).first()
            if later is None and await _once(session, "plan.expiring", grant.id):
                await notify(session, [grant.company_id], "plan.expiring", {})
                done += 1
    return done


async def apply_downgrade(database: Database, now: datetime | None = None) -> int:
    """After the grace, live products above the plan's listing limit are paused (newest first); when the limit
    allows more again they come back (oldest first). Nothing is deleted."""
    now = now or datetime.now(UTC)
    changed = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "plans.apply_downgrade"):
            return 0
        companies = (
            await session.execute(
                select(Product.company_id).where(Product.status == "published").group_by(Product.company_id).having(func.count() > 0)
                .union(select(Product.company_id).where(Product.paused_by_plan.is_(True)))
            )
        ).scalars().all()  # fmt: skip
        for company_id in companies:
            info = await ent.plan_of(session, company_id, now=now)
            if info.grace_until is not None:
                continue
            limit = info.limits.get("listings")
            live = (
                (
                    await session.execute(
                        select(Product)
                        .where(
                            Product.company_id == company_id,
                            Product.status == "published",
                            Product.paused_by_plan.is_(False),
                        )
                        .order_by(Product.published_at, Product.id)
                    )
                )
                .scalars()
                .all()
            )
            paused = (
                (
                    await session.execute(
                        select(Product)
                        .where(
                            Product.company_id == company_id,
                            Product.status == "published",
                            Product.paused_by_plan.is_(True),
                        )
                        .order_by(Product.published_at, Product.id)
                    )
                )
                .scalars()
                .all()
            )
            if limit is not None and len(live) > int(limit):
                for product in live[int(limit) :]:
                    product.paused_by_plan = True
                    changed += 1
                session.add(
                    PlanEvent(
                        company_id=company_id, kind="downgrade_applied", meta={"paused": str(len(live) - int(limit))}
                    )
                )
            elif paused:
                room = len(paused) if limit is None else max(0, int(limit) - len(live))
                for product in paused[:room]:
                    product.paused_by_plan = False
                    changed += 1
        await session.flush()
    return changed


async def usage_cleanup(database: Database, now: datetime | None = None) -> int:
    cutoff = ((now or datetime.now(UTC)) - USAGE_KEEP).date()
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "usage.cleanup"):
            return 0
        res = await session.execute(delete(UsageCounter).where(UsageCounter.period_start < cutoff))
        return int(res.rowcount or 0)  # type: ignore[attr-defined]


# ------------------------------------------------------------------ imports, growth, visits
async def imports_cleanup(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "imports.cleanup"):
            return 0
        old = (
            (
                await session.execute(
                    select(ImportJob.id).where(
                        ImportJob.expires_at < now, ImportJob.status.in_(("ready", "failed", "uploaded", "parsing"))
                    )
                )
            )
            .scalars()
            .all()
        )
        if not old:
            return 0
        await session.execute(delete(ImportRow).where(ImportRow.job_id.in_(old)))
        await session.execute(update(ImportJob).where(ImportJob.id.in_(old)).values(status="expired", file_path=None))
        return len(old)


async def expire_invitations(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "growth.expire_invitations"):
            return 0
        res = await session.execute(
            update(Referral)
            .where(Referral.status == "invited", Referral.created_at < now - INVITE_VALID)
            .values(status="expired")
        )
        return int(res.rowcount or 0)  # type: ignore[attr-defined]


async def recheck_rewards(database: Database, now: datetime | None = None) -> int:
    """A company that was suspended within 90 days of counting stops counting; rewards that no longer hold end."""
    now = now or datetime.now(UTC)
    done = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "growth.recheck_rewards"):
            return 0
        bad = (
            await session.execute(
                select(Referral).join(StoreProfile, StoreProfile.company_id == Referral.invited_company_id)
                .where(Referral.counted.is_(True), StoreProfile.status == "suspended", Referral.verified_at > now - timedelta(days=gc.REVERSAL_DAYS))
                .with_for_update(of=Referral)
            )
        ).scalars().all()  # fmt: skip
        for row in bad:
            row.counted = False
        await session.flush()
        for company_id in {r.company_id for r in bad}:
            await gc.evaluate(session, company_id)
            done += 1
    return done


async def growth_digest(database: Database, now: datetime | None = None) -> int:
    """Sends the (at most two) follow-up emails for invitations nobody has answered."""
    now = now or datetime.now(UTC)
    done = 0
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "growth.digest"):
            return 0
        rows = (
            await session.execute(
                select(Referral).where(Referral.status == "invited", Referral.channel == "email", Referral.reminder_count < gc.MAX_REMINDERS,
                                       or_(Referral.last_reminder_at.is_(None), Referral.last_reminder_at < now - timedelta(days=gc.REMINDER_GAP_DAYS)),
                                       Referral.created_at < now - timedelta(days=gc.REMINDER_GAP_DAYS))
                .limit(200).with_for_update(skip_locked=True)
            )
        ).scalars().all()  # fmt: skip
        for row in rows:
            done += int(await gc.remind(session, row))
    return done


async def visits_cleanup(database: Database, now: datetime | None = None) -> int:
    now = now or datetime.now(UTC)
    async with database.sessionmaker() as session, session.begin():
        if not await _locked(session, "visits.cleanup"):
            return 0
        a = await session.execute(delete(VisitSeen).where(VisitSeen.day < (now - timedelta(days=2)).date()))
        b = await session.execute(delete(StoreVisitDaily).where(StoreVisitDaily.day < (now - VISIT_KEEP).date()))
        return int((a.rowcount or 0) + (b.rowcount or 0))  # type: ignore[attr-defined]


JOBS: dict[str, Callable[[Database], Awaitable[Any]]] = {
    "invoices_mark_overdue": mark_overdue,
    "invoices_expire_proformas": expire_proformas,
    "invoices_send_reminders": send_reminders,
    "plans_expire_grants": expire_grants,
    "plans_apply_downgrade": apply_downgrade,
    "plans_expiry_notice": expiry_notice,
    "usage_cleanup": usage_cleanup,
    "imports_cleanup": imports_cleanup,
    "growth_expire_invitations": expire_invitations,
    "growth_recheck_rewards": recheck_rewards,
    "growth_digest": growth_digest,
    "visits_cleanup": visits_cleanup,
}


# ------------------------------------------------------------------ outbox handlers (emails to people with no account)
def install_handlers(settings: Settings, mailer: Mailer) -> None:
    """Registers the three e-mail handlers. Called by the worker entry point and by tests."""
    from saudaro_api.jobs import chat_jobs

    crypto = FieldCrypto(settings.field_enc_keys.get_secret_value())
    base = str(settings.app_base_url).rstrip("/")

    async def invoice_email(session: AsyncSession, payload: dict[str, Any]) -> None:
        inv = (await session.execute(select(Invoice).where(Invoice.id == payload["invoice_id"]))).scalar_one_or_none()
        if inv is None or inv.status in ("draft", "void"):
            return
        seller = (await session.execute(select(Company.legal_name).where(Company.id == inv.company_id))).scalar_one()
        link = f"{base}/invoices/{inv.id}"
        text = f"{seller} sent you invoice {inv.number}.\n\nSign in to open it: {link}"
        await mailer.send(
            Email(
                str(payload["email"]),
                f"Invoice {inv.number} from {seller}",
                text,
                f'<p>{_esc(seller)} sent you invoice <strong>{_esc(inv.number or "")}</strong>.</p><p><a href="{link}">Sign in to open it</a></p>',
            )
        )

    async def referral_invite(session: AsyncSession, payload: dict[str, Any]) -> None:
        row = (
            await session.execute(select(Referral).where(Referral.id == payload["invitation_id"]))
        ).scalar_one_or_none()
        if row is None or row.status != "invited" or row.email_enc is None or row.email_hash is None:
            return
        suppressed = (
            await session.execute(
                select(EmailSuppression.email_hash).where(EmailSuppression.email_hash == row.email_hash)
            )
        ).first()
        if suppressed:
            return
        email = crypto.decrypt(row.email_enc, context=f"invite:{row.company_id}")
        name = (await session.execute(select(Company.legal_name).where(Company.id == row.company_id))).scalar_one()
        code = await gc.code_of(session, row.company_id)
        join = f"{base}/signup?ref={code}"
        out = f"{base}/optout/{gc.optout_token(settings, row.email_hash)}"
        text = f"{name} invited you to SAUDARO, a marketplace for verified import and export companies.\n\nJoin: {join}\n\nDo not want these emails? {out}"
        await mailer.send(
            Email(
                email,
                f"{name} invited you to SAUDARO",
                text,
                f'<p>{_esc(name)} invited you to SAUDARO.</p><p><a href="{join}">Join SAUDARO</a></p><p><small><a href="{out}">Stop these emails</a></small></p>',
                headers={"List-Unsubscribe": f"<{out}>"},
            )
        )

    async def claim_confirm(session: AsyncSession, payload: dict[str, Any]) -> None:
        claim = (
            await session.execute(select(HistoryClaim).where(HistoryClaim.id == payload["claim_id"]))
        ).scalar_one_or_none()
        if claim is None or claim.counterparty_email_enc is None or claim.confirm_token_hash is None:
            return
        email = crypto.decrypt(claim.counterparty_email_enc, context=f"claim:{claim.company_id}")
        name = (await session.execute(select(Company.legal_name).where(Company.id == claim.company_id))).scalar_one()
        link = f"{base}/claims/confirm/{payload['token']}"
        text = f"{name} says it traded with your company in {claim.year}: {claim.goods_summary}.\n\nPlease confirm or deny: {link}"
        await mailer.send(
            Email(
                email,
                f"Did you trade with {name}?",
                text,
                f'<p>{_esc(name)} says it traded with your company in {claim.year}.</p><p><a href="{link}">Confirm or deny</a></p>',
            )
        )

    chat_jobs.HANDLERS["invoice.email"] = invoice_email
    chat_jobs.HANDLERS["referral.invite"] = referral_invite
    chat_jobs.HANDLERS["claim.confirm"] = claim_confirm
    _ = (Outbox,)


def _esc(value: str) -> str:
    import html

    return html.escape(value)
