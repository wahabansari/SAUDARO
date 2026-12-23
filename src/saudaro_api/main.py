from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from cachetools import TTLCache
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from saudaro_api.auth.jwt import TokenVerifier
from saudaro_api.auth.provider import AuthProvider, SupabaseAuth
from saudaro_api.config import Settings, get_settings
from saudaro_api.db.session import Database
from saudaro_api.email import ConsoleMailer, Mailer, ResendMailer
from saudaro_api.errors import install_error_handlers
from saudaro_api.logging import configure_logging
from saudaro_api.middleware import BodyLimitMiddleware, RequestContextMiddleware
from saudaro_api.realtime import Hub, asyncpg_dsn
from saudaro_api.routers import (
    auth,
    board,
    browse,
    company,
    disputes,
    engage,
    exports,
    fx,
    growth,
    health,
    invitations,
    invoices,
    me,
    notifications,
    offers,
    order_documents,
    orders,
    payments,
    plans,
    product_imports,
    public_ref,
    reviews,
    rfq,
    samples,
    security,
    staff,
    staff_orders,
    store_admin,
    store_media,
    store_share,
    stores_public,
    stream,
    support,
    threads,
    tools,
    verification,
)
from saudaro_api.security import BreachChecker, FieldCrypto, HibpBreachChecker, NoBreachChecker
from saudaro_api.services import Services
from saudaro_api.storage import Storage, SupabaseStorage


def build_services(
    settings: Settings,
    client: httpx.AsyncClient,
    *,
    database: Database | None = None,
    auth_provider: AuthProvider | None = None,
    mailer: Mailer | None = None,
    breaches: BreachChecker | None = None,
    storage: Storage | None = None,
) -> Services:
    if mailer is None:
        if settings.email_provider == "resend" and settings.email_api_key:
            mailer = ResendMailer(client, settings.email_api_key.get_secret_value(), settings.email_from)
        else:
            mailer = ConsoleMailer()
    if breaches is None:
        breaches = (
            HibpBreachChecker(client, settings.breach_check_url) if settings.breach_check_enabled else NoBreachChecker()
        )
    return Services(
        settings=settings,
        db=database or Database(settings.database_url.get_secret_value()),
        auth=auth_provider or SupabaseAuth(client, settings),
        mailer=mailer,
        breaches=breaches,
        crypto=FieldCrypto(settings.field_enc_keys.get_secret_value()),
        storage=storage or SupabaseStorage(client, settings),
    )


def create_app(
    settings: Settings | None = None,
    verifier: TokenVerifier | None = None,
    *,
    auth_provider: AuthProvider | None = None,
    mailer: Mailer | None = None,
    breaches: BreachChecker | None = None,
    storage: Storage | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with httpx.AsyncClient() as client:
            services = build_services(
                settings, client, auth_provider=auth_provider, mailer=mailer, breaches=breaches, storage=storage
            )
            app.state.services = services
            hub = Hub()
            app.state.hub = hub
            realtime_url = settings.realtime_database_url or settings.database_url
            hub.start(asyncpg_dsn(realtime_url.get_secret_value()))
            try:
                yield
            finally:
                await hub.stop()
                await services.db.close()

    # The interactive docs are off in production so the API shape is not advertised.
    docs = None if settings.is_production else "/docs"
    app = FastAPI(
        title="SAUDARO API",
        version="0.1.0",
        docs_url=docs,
        redoc_url=None,
        redirect_slashes=False,  # a redirect behind a proxy can point back to http://
        openapi_url=None if settings.is_production else "/openapi.json",
        lifespan=lifespan,
    )
    app.state.settings = settings
    # Small in-process caches (one instance at first, so nothing shared is needed): categories 10 min, home 1 min.
    app.state.cache_long = TTLCache(maxsize=64, ttl=600)
    app.state.cache_short = TTLCache(maxsize=64, ttl=60)
    app.state.verifier = verifier or TokenVerifier(settings)

    install_error_handlers(app)
    # Added last = runs first: request id, then body cap, then CORS.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[str(settings.app_base_url).rstrip("/")],
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["authorization", "content-type"],
        max_age=600,
    )
    app.add_middleware(
        BodyLimitMiddleware, max_bytes=settings.max_body_bytes, upload_max_bytes=settings.upload_max_bytes
    )
    app.add_middleware(RequestContextMiddleware)

    for router in (
        health.router,
        auth.router,
        me.router,
        security.router,  # before company: /v1/company/security is not a company id
        company.router,
        invitations.router,
        fx.router,
        browse.router,
        board.router,  # before rfq: /v1/rfqs/for-me must not be read as an RFQ id
        rfq.router,
        threads.router,
        offers.router,
        samples.router,
        notifications.router,
        stream.router,
        engage.router,
        stores_public.router,
        store_admin.router,
        store_media.router,
        verification.router,
        staff.router,
        orders.router,
        payments.router,
        order_documents.router,
        disputes.router,
        reviews.router,
        staff_orders.router,
        invoices.router,
        invoices.public,
        plans.router,
        plans.staff,
        product_imports.router,
        store_share.router,
        growth.router,
        growth.staff,
        exports.router,
        public_ref.router,
        tools.public,
        tools.signed,
        support.router,
    ):
        app.include_router(router)
    return app
