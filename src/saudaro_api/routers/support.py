"""Contact support and page feedback (docs/backend-module6.md sections 4.4 and 6). Open to visitors; a valid sign in
token is optional and only lets the server link an order or RFQ number the person really belongs to."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, File, Header, Request, Response, UploadFile

from saudaro_api import ratelimit, support_core
from saudaro_api.access import _token_user, throttle_subject
from saudaro_api.deps import DbSession, Svc, client_ip
from saudaro_api.httpcache import private_json
from saudaro_api.media import read_limited
from saudaro_api.routers.public_ref import limited
from saudaro_api.schemas_m6 import FeedbackIn, TicketIn

router = APIRouter(prefix="/v1/public", tags=["support"])
IdemKey = Annotated[
    str | None, Header(alias="Idempotency-Key", min_length=8, max_length=80, pattern=r"^[A-Za-z0-9_.:-]+$")
]


async def _caller(request: Request, svc: Svc) -> support_core.Caller:
    user = await _token_user(request)  # a bad token is a 401, no token is an anonymous visitor
    return support_core.caller_for(svc.settings.hash_secret, client_ip(request), user.id if user else None)


@router.post("/support/attachments", dependencies=[limited(ratelimit.SUPPORT_UPLOAD)], status_code=201)
async def upload(request: Request, session: DbSession, svc: Svc, file: Annotated[UploadFile, File()]) -> Response:
    data = await read_limited(file, support_core.MAX_FILE_BYTES)
    caller = await _caller(request, svc)
    return private_json(await support_core.save_attachment(session, svc.storage, caller, data, file.filename), 201)


@router.post("/support/tickets", status_code=201)
async def create_ticket(
    body: TicketIn, request: Request, session: DbSession, svc: Svc, idempotency_key: IdemKey = None
) -> Response:
    ip = client_ip(request) or "unknown"
    await throttle_subject(svc, ratelimit.TICKET_IP, ip)
    secret = svc.settings.hash_secret
    await throttle_subject(svc, ratelimit.TICKET_EMAIL, support_core.hashed(secret, "email", body.email).hex())
    now = datetime.now(UTC)
    if support_core.too_fast(body, now):
        return private_json(
            {"ref": support_core.fake_ref(now), "message": "We received your message."}, 201
        )  # nothing is saved
    caller = await _caller(request, svc)
    answer, created = await support_core.create_ticket(session, svc.crypto, secret, body, caller, idempotency_key, now)
    return private_json(answer, 201 if created else 200)


@router.post("/feedback", dependencies=[limited(ratelimit.FEEDBACK_VOTE)], status_code=204)
async def feedback(body: FeedbackIn, request: Request, session: DbSession, svc: Svc) -> Response:
    caller = await _caller(request, svc)
    await support_core.save_feedback(session, svc.settings.hash_secret, body, caller, datetime.now(UTC).date())
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
