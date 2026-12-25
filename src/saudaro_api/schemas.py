"""Request and response shapes. Unknown fields are rejected, lengths match the database checks."""

from datetime import datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints, field_validator

CURRENCIES = ("USD", "EUR", "GBP", "AED", "PKR", "INR", "CNY", "JPY")
Currency = Literal["USD", "EUR", "GBP", "AED", "PKR", "INR", "CNY", "JPY"]
CompanyKind = Literal["importer", "exporter", "both"]
InviteRole = Literal["admin", "sales", "viewer"]
MemberRole = Literal["owner", "admin", "sales", "viewer"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _lower(value: str) -> str:
    return value.lower()


Email = Annotated[EmailStr, Field(max_length=254), AfterValidator(_lower)]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
PersonName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
CompanyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
Country = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]
LinkToken = Annotated[str, StringConstraints(min_length=8, max_length=512)]
Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9+ ]{7,20}$")]
Website = Annotated[str, StringConstraints(strip_whitespace=True, max_length=300, pattern=r"^https?://\S+$")]
NumberText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=64)]


# ---- auth ----
class SignupIn(Strict):
    role: CompanyKind
    full_name: PersonName
    company_name: CompanyName
    country: Country
    email: Email
    password: Password
    accepted_terms: bool
    # The person was told the password is weak or has leaked and chose to keep it. Length still applies.
    allow_weak_password: bool = False
    # Typed before sign-in is possible, so they are accepted here. All optional.
    job_title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    phone: Phone | None = None
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None = None
    website: Website | None = None
    registration_no: NumberText | None = None
    # A referral code from an invitation link. An unknown code is ignored; it never blocks sign-up.
    ref: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=4, max_length=16, pattern=r"^[A-Za-z0-9]+$")]
        | None
    ) = None

    @field_validator("accepted_terms")
    @classmethod
    def _terms(cls, value: bool) -> bool:
        if not value:
            raise ValueError("You must accept the terms.")
        return value


class VerifyEmailIn(Strict):
    token_hash: LinkToken


class EmailOnlyIn(Strict):
    email: Email


class PasswordCheckIn(Strict):
    password: Password


class PasswordCheckOut(BaseModel):
    breached: bool


class LoginIn(Strict):
    email: Email
    # Not length-checked here: a wrong password must look the same whatever its length.
    password: Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class RefreshIn(Strict):
    refresh_token: Annotated[str, StringConstraints(min_length=8, max_length=2048)]


class ResetPasswordIn(Strict):
    token_hash: LinkToken
    new_password: Password


class ChangePasswordIn(Strict):
    current_password: Annotated[str, StringConstraints(min_length=1, max_length=1024)]
    new_password: Password


class LogoutIn(Strict):
    scope: Literal["local", "global"] = "local"


class Message(BaseModel):
    message: str


class CompanySummary(BaseModel):
    id: str
    legal_name: str
    kind: CompanyKind
    status: str


class UserSummary(BaseModel):
    id: str
    email: str | None
    full_name: str
    role: MemberRole | None
    company: CompanySummary | None


class SessionOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserSummary
    # After the password: "required" = ask for the authenticator code before using the app, "setup" = the person's
    # role needs two-step verification and none is set up yet, "none" = nothing more to do.
    mfa: Literal["none", "required", "setup"] = "none"


# ---- profile ----
class ProfileOut(BaseModel):
    id: str
    email: str | None
    full_name: str
    job_title: str | None
    phone: str | None
    avatar_path: str | None
    avatar_url: str | None = None
    display_currency: Currency
    language: str
    time_zone: str


class MeOut(BaseModel):
    profile: ProfileOut
    company: CompanySummary | None
    role: MemberRole | None


class ProfilePatch(Strict):
    full_name: PersonName | None = None
    job_title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None
    phone: Phone | None = None
    display_currency: Currency | None = None
    language: Annotated[str, StringConstraints(pattern=r"^[a-z]{2}(-[A-Z]{2})?$")] | None = None
    time_zone: Annotated[str, StringConstraints(min_length=1, max_length=64)] | None = None

    @field_validator("time_zone")
    @classmethod
    def _zone(cls, value: str | None) -> str | None:
        if value is None:
            return value
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise ValueError("Unknown time zone.") from exc
        return value


class PreferenceItem(Strict):
    event_key: Annotated[str, StringConstraints(min_length=1, max_length=60)]
    email_enabled: bool


class PreferencesIn(Strict):
    preferences: Annotated[list[PreferenceItem], Field(max_length=50)]


class PreferencesOut(BaseModel):
    preferences: list[PreferenceItem]


# ---- company ----


class CompanyIn(Strict):
    legal_name: CompanyName
    kind: CompanyKind
    country: Country
    city: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None = None
    address: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)] | None = None
    website: Website | None = None
    registration_no: NumberText | None = None
    tax_no: NumberText | None = None


class CompanyOut(BaseModel):
    id: str
    legal_name: str
    kind: CompanyKind
    country: str
    city: str | None
    address: str | None
    website: str | None
    registration_no_masked: str | None
    tax_no_masked: str | None
    status: str


class NumbersOut(BaseModel):
    registration_no: str | None
    tax_no: str | None


class MemberOut(BaseModel):
    user_id: str
    full_name: str
    email: str | None
    role: MemberRole
    joined_at: datetime


class RolePatch(Strict):
    role: MemberRole


class InvitationIn(Strict):
    email: Email
    role: InviteRole


class InvitationOut(BaseModel):
    id: str
    email: str
    role: InviteRole
    expires_at: datetime
    created_at: datetime


class AcceptInvitationIn(Strict):
    token: Annotated[str, StringConstraints(min_length=16, max_length=256)]
    full_name: PersonName | None = None
    password: Password | None = None
    accepted_terms: bool = False


class InvitationPreviewOut(BaseModel):
    company_name: str
    email: str
    role: MemberRole
    account_exists: bool


class AcceptedOut(BaseModel):
    joined: bool
    new_account: bool


class FxOut(BaseModel):
    base: Literal["USD"] = "USD"
    as_of: datetime | None
    rates: dict[str, float]
