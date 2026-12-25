"""Sign up, verify, sign in, refresh, sign out and the password flows (doc sections 4 and 6)."""

from fastapi import APIRouter, Request, Response
from sqlalchemy import insert, update

from saudaro_api import audit, growth_core, mfa_core, ratelimit
from saudaro_api.accounts import (
    check_new_password,
    email_fingerprint,
    grant_level_one,
    hit_or_refuse,
    mail_link,
    session_out,
    upstream_error,
    write_audit,
)
from saudaro_api.auth.provider import (
    AuthSession,
    AuthUnavailable,
    EmailAlreadyExists,
    EmailNotConfirmed,
    InvalidCredentials,
    LinkInvalid,
    SessionEnded,
)
from saudaro_api.deps import DbSession, SignedIn, Svc, client_ip
from saudaro_api.email import password_changed_email, send_quietly
from saudaro_api.errors import AppError
from saudaro_api.logging import get_logger
from saudaro_api.models import Company, CompanyMember, Profile
from saudaro_api.schemas import (
    ChangePasswordIn,
    EmailOnlyIn,
    LoginIn,
    LogoutIn,
    Message,
    PasswordCheckIn,
    PasswordCheckOut,
    RefreshIn,
    ResetPasswordIn,
    SessionOut,
    SignupIn,
    VerifyEmailIn,
)
from saudaro_api.security import last4

router = APIRouter(prefix="/v1/auth", tags=["auth"])
log = get_logger(__name__)

# The same words every time, so an answer never tells whether an address has an account.
FIXED_MESSAGE = "If this is possible, an email is on its way. Please check your inbox."


def _bad_credentials() -> AppError:
    return AppError("AUTH_INVALID_CREDENTIALS", "Wrong email or password.", 401)


def _link_invalid() -> AppError:
    return AppError("AUTH_LINK_INVALID", "This link has expired or was already used.", 400)


@router.post("/password-check", response_model=PasswordCheckOut)
async def password_check(body: PasswordCheckIn, request: Request, svc: Svc, session: DbSession) -> PasswordCheckOut:
    """Lets the sign-up form warn before the last step. Only a 5 character hash prefix leaves the server."""
    await hit_or_refuse(session, ratelimit.PASSWORD_CHECK_PER_IP, client_ip(request) or "unknown")
    return PasswordCheckOut(breached=await svc.breaches.is_breached(body.password))


@router.post("/signup", status_code=202, response_model=Message)
async def signup(body: SignupIn, request: Request, svc: Svc, session: DbSession) -> Message:
    await hit_or_refuse(session, ratelimit.SIGNUP_PER_IP, client_ip(request) or "unknown")
    if not body.allow_weak_password:  # the person saw the warning and kept the password
        await check_new_password(svc.breaches, body.password)
    try:
        user_id = await svc.auth.create_user(body.email, body.password, confirmed=False)
    except EmailAlreadyExists:
        return Message(message=FIXED_MESSAGE)
    except AuthUnavailable as exc:
        raise upstream_error() from exc

    try:
        await session.execute(
            insert(Profile).values(
                id=user_id, full_name=body.full_name, email=body.email, job_title=body.job_title, phone=body.phone
            )
        )
        company_id = (
            await session.execute(
                insert(Company)
                .values(
                    legal_name=body.company_name,
                    kind=body.role,
                    country=body.country,
                    city=body.city,
                    website=body.website,
                )
                .returning(Company.id)
            )
        ).scalar_one()
        if body.registration_no:
            await session.execute(
                update(Company)
                .where(Company.id == company_id)
                .values(
                    registration_no_enc=svc.crypto.encrypt(
                        body.registration_no, context=f"company:{company_id}:registration_no"
                    ),
                    registration_no_last4=last4(body.registration_no),
                )
            )
        await session.execute(insert(CompanyMember).values(company_id=company_id, user_id=user_id, role="owner"))
        try:
            async with session.begin_nested():
                await growth_core.attach_referral(session, svc, company_id, body.email, body.ref)
        except Exception:  # a referral problem must never undo a sign-up
            log.warning("referral_not_attached")
        await write_audit(session, request, audit.SIGNUP, actor=user_id, company_id=company_id)
        await session.commit()
    except Exception:
        await session.rollback()
        await svc.auth.delete_user(user_id)  # no half-made account is left behind
        raise

    try:
        await mail_link(svc, session, body.email, "email")
    except AuthUnavailable:
        log.warning("verification_email_not_sent")  # the person can ask again with resend-verification
    return Message(message=FIXED_MESSAGE)


@router.post("/verify-email", response_model=SessionOut)
async def verify_email(body: VerifyEmailIn, request: Request, svc: Svc, session: DbSession) -> SessionOut:
    try:
        issued = await svc.auth.verify_link(body.token_hash, kind="email")
    except LinkInvalid as exc:
        raise _link_invalid() from exc
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await write_audit(session, request, audit.EMAIL_VERIFIED, actor=issued.user_id)
    await grant_level_one(session, issued.user_id)
    return await session_out(session, issued)


@router.post("/resend-verification", status_code=202, response_model=Message)
async def resend_verification(body: EmailOnlyIn, svc: Svc, session: DbSession) -> Message:
    await hit_or_refuse(session, ratelimit.EMAIL_ACTION_PER_ADDRESS, body.email)
    try:
        await mail_link(svc, session, body.email, "email")
    except AuthUnavailable:
        log.warning("verification_email_not_sent")
    return Message(message=FIXED_MESSAGE)


@router.post("/login", response_model=SessionOut)
async def login(body: LoginIn, request: Request, svc: Svc, session: DbSession) -> SessionOut:
    key = svc.settings.field_enc_keys.get_secret_value()
    fingerprint = {"email": email_fingerprint(body.email, key)}
    await hit_or_refuse(session, ratelimit.LOGIN_ATTEMPTS_PER_IP, client_ip(request) or "unknown")
    # The try is counted before Supabase is asked (and forgiven on success), so parallel guesses cannot outrun the lock.
    if (locked := await ratelimit.hit(session, ratelimit.LOGIN_FAILS_PER_EMAIL, body.email)) is not None:
        await write_audit(session, request, audit.LOGIN_LOCKED, metadata=fingerprint)
        await session.commit()
        raise ratelimit.rate_limited(locked)
    try:
        issued = await svc.auth.login(body.email, body.password)
    except InvalidCredentials as exc:
        await write_audit(session, request, audit.LOGIN_FAILURE, metadata={**fingerprint, "reason": "bad_credentials"})
        await session.commit()
        raise _bad_credentials() from exc
    except EmailNotConfirmed as exc:
        # Said only now, after the password was right, so it cannot be used to find out who has an account.
        await write_audit(
            session, request, audit.LOGIN_FAILURE, metadata={**fingerprint, "reason": "email_not_verified"}
        )
        await session.commit()
        raise AppError("AUTH_EMAIL_NOT_VERIFIED", "Please verify your email first.", 403) from exc
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await ratelimit.clear(session, ratelimit.LOGIN_FAILS_PER_EMAIL, body.email)
    await write_audit(session, request, audit.LOGIN_SUCCESS, actor=issued.user_id)
    out = await session_out(session, issued)
    return await _after_password(session, svc, request, issued, out)


async def _after_password(
    session: DbSession, svc: Svc, request: Request, issued: AuthSession, out: SessionOut
) -> SessionOut:
    """Records the device, sends the new-sign-in notice, and says whether a second step is next."""
    ip, agent = mfa_core.request_meta(request)
    digest = mfa_core.device_hash(agent, ip)
    if await mfa_core.is_new_device(session, issued.user_id, digest):
        await mfa_core.log_event(session, request, issued.user_id, "login_new_device", {"device_hash": digest})
        if await mfa_core.signin_alert_on(session, issued.user_id):
            await mfa_core.notify(svc, request, issued.email, "New sign-in from a device we have not seen before.")
    await mfa_core.touch_session(session, request, issued.user_id, issued.session_id)
    if await mfa_core.verified_factor(session, issued.user_id) is not None:
        return out.model_copy(update={"mfa": "required"})
    if (await mfa_core.policy_for(session, svc, issued.user_id)).level == "required":
        return out.model_copy(update={"mfa": "setup"})
    return out


@router.post("/refresh", response_model=SessionOut)
async def refresh(body: RefreshIn, request: Request, svc: Svc, session: DbSession) -> SessionOut:
    try:
        issued = await svc.auth.refresh(body.refresh_token)
    except SessionEnded as exc:
        if exc.reused:
            await write_audit(session, request, audit.REFRESH_REUSE)
            await session.commit()
        raise AppError("AUTH_SESSION_ENDED", "Sign in again.", 401) from exc
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    return await session_out(session, issued)


@router.post("/logout", status_code=204, response_class=Response)
async def logout(
    request: Request, svc: Svc, session: DbSession, user: SignedIn, body: LogoutIn | None = None
) -> Response:
    scope = (body or LogoutIn()).scope
    try:
        await svc.auth.logout(user.token, scope=scope)
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await write_audit(session, request, audit.LOGOUT, actor=user.id, metadata={"scope": scope})
    return Response(status_code=204)


@router.post("/forgot-password", status_code=202, response_model=Message)
async def forgot_password(body: EmailOnlyIn, request: Request, svc: Svc, session: DbSession) -> Message:
    await hit_or_refuse(session, ratelimit.EMAIL_ACTION_PER_ADDRESS, body.email)
    try:
        await mail_link(svc, session, body.email, "recovery")
    except AuthUnavailable:
        log.warning("recovery_email_not_sent")
    key = svc.settings.field_enc_keys.get_secret_value()
    await write_audit(
        session, request, audit.PASSWORD_RESET_REQUESTED, metadata={"email": email_fingerprint(body.email, key)}
    )
    return Message(message=FIXED_MESSAGE)


@router.post("/reset-password", response_model=SessionOut)
async def reset_password(body: ResetPasswordIn, request: Request, svc: Svc, session: DbSession) -> SessionOut:
    await check_new_password(svc.breaches, body.new_password, "new_password")  # before the link is used up
    try:
        issued = await svc.auth.verify_link(body.token_hash, kind="recovery")
    except LinkInvalid as exc:
        raise _link_invalid() from exc
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    try:
        await svc.auth.set_password(issued.access_token, body.new_password)
        await svc.auth.logout(issued.access_token, scope="others")
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await write_audit(session, request, audit.PASSWORD_RESET_COMPLETED, actor=issued.user_id)
    await send_quietly(svc.mailer, password_changed_email(to=issued.email))
    return await session_out(session, issued)


@router.post("/change-password", status_code=204, response_class=Response)
async def change_password(
    body: ChangePasswordIn, request: Request, svc: Svc, session: DbSession, user: SignedIn
) -> Response:
    if not user.email:
        raise AppError("AUTH_SESSION_ENDED", "Sign in again.", 401)
    await check_new_password(svc.breaches, body.new_password, "new_password")
    if (locked := await ratelimit.hit(session, ratelimit.LOGIN_FAILS_PER_EMAIL, user.email)) is not None:
        await session.commit()
        raise ratelimit.rate_limited(locked)
    try:
        check = await svc.auth.login(user.email, body.current_password)
    except (InvalidCredentials, EmailNotConfirmed) as exc:
        await write_audit(session, request, audit.LOGIN_FAILURE, actor=user.id, metadata={"reason": "change_password"})
        await session.commit()
        raise _bad_credentials() from exc
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await ratelimit.clear(session, ratelimit.LOGIN_FAILS_PER_EMAIL, user.email)
    try:
        await svc.auth.logout(check.access_token, scope="local")  # the session made just to check the password
        await svc.auth.set_password(user.token, body.new_password)
        await svc.auth.logout(user.token, scope="others")
    except AuthUnavailable as exc:
        raise upstream_error() from exc
    await write_audit(session, request, audit.PASSWORD_CHANGED, actor=user.id)
    await mfa_core.log_event(session, request, user.id, "password_changed")
    await send_quietly(svc.mailer, password_changed_email(to=user.email))
    return Response(status_code=204)
