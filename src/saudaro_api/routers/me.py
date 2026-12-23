"""The signed-in person: profile and notification settings."""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Request, UploadFile
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from saudaro_api import audit, media, ratelimit
from saudaro_api.access import throttle_subject
from saudaro_api.accounts import user_summary, write_audit
from saudaro_api.deps import DbSession, SignedIn, Svc
from saudaro_api.errors import AppError
from saudaro_api.models import NotificationPreference, Profile
from saudaro_api.schemas import MeOut, PreferenceItem, PreferencesIn, PreferencesOut, ProfileOut, ProfilePatch
from saudaro_api.storage import PUBLIC_BUCKET, StorageUnavailable

router = APIRouter(prefix="/v1/me", tags=["me"])

# Email events a person can switch on or off. Anything else is rejected.
EVENT_KEYS = (
    "team_invitations",
    "team_changes",
    "company_verification",
    "product_updates",
    "rfq_updates",
    "messages",
    "offers",
    "samples",
    "orders",
    "payments",
    "disputes",
    "new_signin",
)
# Security notices (password changed, new sign-in) are always sent and are not listed here.


def _invalid(field: str, message: str) -> AppError:
    return AppError(
        "VALIDATION_FAILED",
        "Some fields are not valid.",
        422,
        extra={"field_errors": [{"field": field, "message": message}]},
    )


async def _profile(session: AsyncSession, user_id: str, svc: Svc) -> ProfileOut:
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
        avatar_url=svc.storage.public_url(profile.avatar_path) if profile.avatar_path else None,
        display_currency=profile.display_currency,
        language=profile.language,
        time_zone=profile.time_zone,
    )


async def _me(session: AsyncSession, svc: Svc, user_id: str, email: str | None) -> MeOut:
    summary = await user_summary(session, user_id, email)
    return MeOut(profile=await _profile(session, user_id, svc), company=summary.company, role=summary.role)


@router.get("", response_model=MeOut)
async def get_me(user: SignedIn, svc: Svc, session: DbSession) -> MeOut:
    return await _me(session, svc, user.id, user.email)


@router.patch("", response_model=MeOut)
async def patch_me(body: ProfilePatch, request: Request, user: SignedIn, svc: Svc, session: DbSession) -> MeOut:
    changes = body.model_dump(exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise _invalid("body", "Send at least one field with a value.")
    # `changes` only holds fields of ProfilePatch, which are all real Profile columns.
    await session.execute(update(Profile).where(Profile.id == user.id).values(**changes, updated_at=func.now()))
    await write_audit(session, request, audit.PROFILE_UPDATED, actor=user.id, metadata={"fields": sorted(changes)})
    session.expire_all()  # the update bypassed the identity map
    return await _me(session, svc, user.id, user.email)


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


@router.post("/avatar", response_model=MeOut)
async def upload_avatar(file: Annotated[UploadFile, File()], user: SignedIn, svc: Svc, session: DbSession) -> MeOut:
    """A profile picture up to 2 MB. It is re-encoded to a 256 px WebP, so metadata and odd formats never get stored."""
    await throttle_subject(svc, ratelimit.FILE_UPLOADS, user.id)
    data = await media.read_limited(file, media.LIMIT_LOGO)
    media.detect_type(data, media.IMAGE_TYPES)
    media.scan(data)
    processed = await run_in_threadpool(media.process_image, data, sizes=(256,))
    path = f"avatars/{user.id}/{uuid.uuid4()}-256.webp"
    try:
        await svc.storage.put(PUBLIC_BUCKET, path, processed.variants[256], "image/webp")
    except StorageUnavailable:
        raise AppError("INTERNAL_ERROR", "Something went wrong on our side. Please try again.", 503) from None
    await session.execute(update(Profile).where(Profile.id == user.id).values(avatar_path=path))
    return await _me(session, svc, user.id, user.email)
