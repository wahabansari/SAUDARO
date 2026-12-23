"""The signed-in person: profile and notification settings."""

from fastapi import APIRouter, Request
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api import audit
from saudaro_api.accounts import user_summary, write_audit
from saudaro_api.deps import DbSession, SignedIn
from saudaro_api.errors import AppError
from saudaro_api.models import NotificationPreference, Profile
from saudaro_api.schemas import MeOut, PreferenceItem, PreferencesIn, PreferencesOut, ProfileOut, ProfilePatch

router = APIRouter(prefix="/v1/me", tags=["me"])

# Email events a person can switch on or off. Anything else is rejected.
EVENT_KEYS = ("team_invitations", "team_changes", "company_verification", "product_updates")
# Security notices (password changed, new sign-in) are always sent and are not listed here.


def _invalid(field: str, message: str) -> AppError:
    return AppError(
        "VALIDATION_FAILED",
        "Some fields are not valid.",
        422,
        extra={"field_errors": [{"field": field, "message": message}]},
    )


async def _profile(session: AsyncSession, user_id: str) -> ProfileOut:
    profile = await session.get(Profile, user_id)
    if profile is None:
        raise AppError("NOT_FOUND", "Not found.", 404)
    return ProfileOut(
        id=profile.id,
        email=profile.email,
        full_name=profile.full_name,
        job_title=profile.job_title,
        phone=profile.phone,
        avatar_path=profile.avatar_path,
        display_currency=profile.display_currency,
        language=profile.language,
        time_zone=profile.time_zone,
    )


async def _me(session: AsyncSession, user_id: str, email: str | None) -> MeOut:
    summary = await user_summary(session, user_id, email)
    return MeOut(profile=await _profile(session, user_id), company=summary.company, role=summary.role)


@router.get("", response_model=MeOut)
async def get_me(user: SignedIn, session: DbSession) -> MeOut:
    return await _me(session, user.id, user.email)


@router.patch("", response_model=MeOut)
async def patch_me(body: ProfilePatch, request: Request, user: SignedIn, session: DbSession) -> MeOut:
    changes = body.model_dump(exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise _invalid("body", "Send at least one field with a value.")
    # `changes` only holds fields of ProfilePatch, which are all real Profile columns.
    await session.execute(update(Profile).where(Profile.id == user.id).values(**changes, updated_at=func.now()))
    await write_audit(session, request, audit.PROFILE_UPDATED, actor=user.id, metadata={"fields": sorted(changes)})
    session.expire_all()  # the update bypassed the identity map
    return await _me(session, user.id, user.email)


async def _preferences(session: AsyncSession, user_id: str) -> PreferencesOut:
    rows = await session.execute(
        select(NotificationPreference.event_key, NotificationPreference.email_enabled).where(
            NotificationPreference.user_id == user_id
        )
    )
    saved = {key: enabled for key, enabled in rows.all()}
    return PreferencesOut(
        preferences=[PreferenceItem(event_key=k, email_enabled=saved.get(k, True)) for k in EVENT_KEYS]
    )


@router.get("/notification-preferences", response_model=PreferencesOut)
async def get_preferences(user: SignedIn, session: DbSession) -> PreferencesOut:
    return await _preferences(session, user.id)


@router.put("/notification-preferences", response_model=PreferencesOut)
async def put_preferences(body: PreferencesIn, user: SignedIn, session: DbSession) -> PreferencesOut:
    keys = [item.event_key for item in body.preferences]
    if set(keys) - set(EVENT_KEYS) or len(set(keys)) != len(keys):
        raise _invalid("preferences", "Use each known event once.")
    for item in body.preferences:
        upsert = pg_insert(NotificationPreference).values(
            user_id=user.id, event_key=item.event_key, email_enabled=item.email_enabled
        )
        await session.execute(
            upsert.on_conflict_do_update(
                index_elements=[NotificationPreference.user_id, NotificationPreference.event_key],
                set_={"email_enabled": upsert.excluded.email_enabled},
            )
        )
    return await _preferences(session, user.id)
