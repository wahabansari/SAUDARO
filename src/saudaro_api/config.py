"""Settings come only from environment variables; the app refuses to start if a required one is missing."""

import hashlib
from functools import lru_cache
from typing import Literal, Self

from pydantic import AnyHttpUrl, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", frozen=True)

    # No default: a forgotten variable must stop the start, never quietly mean "development".
    environment: Literal["development", "test", "production"]
    # The only origin CORS allows (the web app).
    app_base_url: AnyHttpUrl
    # Supabase project address; the JWT issuer and key set are derived from it.
    supabase_url: AnyHttpUrl
    # Service-role key (admin calls) and anon key (public auth calls). Never logged, never sent to a client.
    supabase_service_key: SecretStr
    supabase_anon_key: SecretStr
    # Runtime database user (saudaro_app): reads and writes app tables, may only add to audit_log.
    database_url: SecretStr
    # Versioned AES-256 keys for tax/registration numbers: "1:<base64 of 32 bytes>,2:<...>". Newest version encrypts.
    field_enc_keys: SecretStr
    # Secret for hashes that must be comparable but never reversible (invited e-mail addresses, daily visit hashes).
    # Unset = derived from the field encryption keys, so a missing variable never means "no secret".
    hash_key: SecretStr | None = None
    # Where emails go: "console" logs them (development and tests), "mailtrap" calls the Mailtrap REST API.
    email_provider: Literal["console", "mailtrap"] = "console"
    # Mailtrap API token. With an inbox id the mail goes to that Email Sandbox inbox (testing, nothing is delivered);
    # without one it goes through Mailtrap Email Sending (needs a verified sending domain, for production).
    email_api_key: SecretStr | None = None
    email_sandbox_inbox_id: str | None = None
    email_from: str = "SAUDARO <no-reply@saudaro.example>"
    # Password breach list (range query, only a 5 character hash prefix is sent) and the daily rates source.
    breach_check_enabled: bool = True
    breach_check_url: str = "https://api.pwnedpasswords.com/range"
    fx_source_url: str = "https://open.er-api.com/v6/latest/USD"
    support_inbox_email: str = "support@saudaro.example"  # where new support tickets are sent
    content_dir: str = "."  # folder that holds content/ and data/ (the repo root)

    # JSON bodies are capped at 256 KB; uploads (multipart to the upload URLs only) may be a little over the 10 MB file cap.
    max_body_bytes: int = 262_144
    upload_max_bytes: int = 21_000_000
    # Live events: LISTEN needs a direct or session-mode connection (not the transaction pooler). Unset = database_url.
    realtime_database_url: SecretStr | None = None
    # A stream is closed with a `reauth` event after this long, so it never outlives the 15 minute access token.
    stream_max_seconds: int = 840
    # False lets a deployment run without forcing two-step on the roles that need it (tests, early local work).
    mfa_enforcement: bool = True
    # A step-up proves the second factor within this many minutes (doc: MFA prompt, "Sensitive actions").
    mfa_stepup_minutes: int = 15
    # A team member whose company turns on "Require two-step" has this many days before setup is forced.
    mfa_team_grace_days: int = 7
    # Staff routes answer only on this Host (the protected internal address). Unset in production = staff routes off.
    staff_host: str | None = None

    @model_validator(mode="after")
    def _production_needs_real_email(self) -> Self:
        if self.environment == "production" and (
            self.email_provider != "mailtrap"
            or not (self.email_api_key and self.email_api_key.get_secret_value())
            or self.email_sandbox_inbox_id
        ):
            raise ValueError(
                "production needs EMAIL_PROVIDER=mailtrap and EMAIL_API_KEY, and no EMAIL_SANDBOX_INBOX_ID"
            )
        return self

    @property
    def hash_secret(self) -> bytes:
        raw = (self.hash_key or self.field_enc_keys).get_secret_value()
        return hashlib.sha256(f"saudaro-hash-key:{raw}".encode()).digest()

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def jwt_issuer(self) -> str:
        return f"{str(self.supabase_url).rstrip('/')}/auth/v1"

    @property
    def jwks_url(self) -> str:
        return f"{self.jwt_issuer}/.well-known/jwks.json"


@lru_cache
def get_settings() -> Settings:
    return Settings()
