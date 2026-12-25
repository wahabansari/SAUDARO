"""Outgoing email: verify and reset links, invitations and security notices. Supabase sends none of them."""

from dataclasses import dataclass, field
from email.utils import parseaddr
from typing import Protocol

import httpx
from jinja2 import Environment

from saudaro_api.config import Settings
from saudaro_api.logging import get_logger

log = get_logger(__name__)

_env = Environment(autoescape=True)  # HTML escaping is on

_INVITE = _env.from_string(
    "<p>{{ inviter }} invited you to join <strong>{{ company }}</strong> on SAUDARO as {{ role }}.</p>"
    '<p><a href="{{ link }}">Accept the invitation</a></p><p>The link works for 7 days.</p>'
)
_VERIFY = _env.from_string(
    "<p>Welcome to SAUDARO. Confirm your email address to finish creating your account.</p>"
    '<p><a href="{{ link }}">Confirm my email</a></p>'
    "<p>The link works once and for 1 hour. If you did not sign up, ignore this email.</p>"
)
_RECOVERY = _env.from_string(
    "<p>We received a request to reset the password for your SAUDARO account.</p>"
    '<p><a href="{{ link }}">Choose a new password</a></p>'
    "<p>The link works once and for 1 hour. If you did not ask for this, ignore this email.</p>"
)
_PASSWORD_CHANGED = _env.from_string(
    "<p>The password for your SAUDARO account was just changed.</p>"
    "<p>If this was not you, reset your password now and tell your team.</p>"
)


@dataclass(frozen=True)
class Email:
    to: str
    subject: str
    text: str
    html: str
    headers: dict[str, str] = field(default_factory=dict)


class Mailer(Protocol):
    async def send(self, message: Email) -> None: ...


class ConsoleMailer:
    """Development and tests only: the message goes to the log instead of the internet."""

    def __init__(self) -> None:
        self.sent: list[Email] = []

    async def send(self, message: Email) -> None:
        self.sent.append(message)
        log.info("email_console", to_domain=message.to.rpartition("@")[2], subject=message.subject, body=message.text)


class MailtrapMailer:
    """Mailtrap REST API. With `sandbox_inbox_id` the message lands in that Email Sandbox inbox (testing, nobody
    receives it); without it the message is sent for real, which needs a verified sending domain."""

    def __init__(
        self, client: httpx.AsyncClient, api_key: str, sender: str, sandbox_inbox_id: str | None = None
    ) -> None:
        self._client = client
        self._api_key = api_key
        self._sender = sender
        self._url = (
            f"https://sandbox.api.mailtrap.io/api/send/{sandbox_inbox_id}"
            if sandbox_inbox_id
            else "https://send.api.mailtrap.io/api/send"
        )

    async def send(self, message: Email) -> None:
        name, address = parseaddr(self._sender)
        response = await self._client.post(
            self._url,
            headers={"Authorization": f"Bearer {self._api_key}"},
            json={
                "from": {"email": address, **({"name": name} if name else {})},
                "to": [{"email": message.to}],
                "subject": message.subject,
                "text": message.text,
                "html": message.html,
                **({"headers": message.headers} if message.headers else {}),
            },
            timeout=10.0,
        )
        response.raise_for_status()


def build_mailer(settings: Settings, client: httpx.AsyncClient) -> Mailer:
    """The one place that turns settings into a mailer. No token means the log, never a silent half setup."""
    token = settings.email_api_key.get_secret_value() if settings.email_api_key else ""
    if settings.email_provider == "mailtrap" and token:
        return MailtrapMailer(client, token, settings.email_from, settings.email_sandbox_inbox_id or None)
    return ConsoleMailer()


def invitation_email(*, to: str, inviter: str, company: str, role: str, link: str) -> Email:
    text = (
        f"{inviter} invited you to join {company} on SAUDARO as {role}.\n\nAccept: {link}\n\nThe link works for 7 days."
    )
    html = _INVITE.render(inviter=inviter, company=company, role=role, link=link)
    return Email(to, f"{inviter} invited you to {company} on SAUDARO", text, html)


def verification_email(*, to: str, link: str) -> Email:
    text = f"Confirm your email address to finish creating your SAUDARO account:\n\n{link}\n\nThe link works once and for 1 hour."
    return Email(to, "Confirm your SAUDARO email", text, _VERIFY.render(link=link))


def recovery_email(*, to: str, link: str) -> Email:
    text = f"Choose a new password for your SAUDARO account:\n\n{link}\n\nThe link works once and for 1 hour. If you did not ask for this, ignore this email."
    return Email(to, "Reset your SAUDARO password", text, _RECOVERY.render(link=link))


def password_changed_email(*, to: str) -> Email:
    text = "The password for your SAUDARO account was just changed. If this was not you, reset it now."
    return Email(to, "Your SAUDARO password was changed", text, _PASSWORD_CHANGED.render())


async def send_quietly(mailer: Mailer, message: Email) -> None:
    """A failed notice must never fail the request that triggered it."""
    try:
        await mailer.send(message)
    except Exception:
        log.exception("email_send_failed", subject=message.subject)


_NOTICE = _env.from_string(
    "<p>{{ title }}</p>"
    '<p><a href="{{ link }}">Open on SAUDARO</a></p>'
    '<p style="color:#666;font-size:12px"><a href="{{ manage }}">Manage notifications</a></p>'
)


def notification_email(*, to: str, title: str, link: str, manage: str) -> Email:
    """A short notice with one button. It never holds message text, prices of anyone, files or contact details."""
    text = f"{title}\n\nOpen: {link}\n\nManage notifications: {manage}"
    return Email(
        to,
        title,
        text,
        _NOTICE.render(title=title, link=link, manage=manage),
        headers={"List-Unsubscribe": f"<{manage}>"},
    )


_SECURITY = _env.from_string(
    "<p><strong>{{ what }}</strong></p>"
    "<p>When: {{ when }}<br>Device: {{ device }}<br>Approximate location: {{ place }}</p>"
    '<p><a href="{{ link }}">This was not me, secure my account</a></p>'
    '<p style="color:#666;font-size:12px">The link opens your security settings, where you can sign out every device '
    "and change your password. SAUDARO never asks for a code or password by email.</p>"
)


def security_email(*, to: str, what: str, when: str, device: str, place: str, link: str) -> Email:
    """A notice about a change to the account's sign-in protection. It never holds a code, a key or a password."""
    text = (
        f"{what}\n\nWhen: {when}\nDevice: {device}\nApproximate location: {place}\n\n"
        f"This was not me, secure my account: {link}"
    )
    return Email(
        to,
        f"SAUDARO security: {what}",
        text,
        _SECURITY.render(what=what, when=when, device=device, place=place, link=link),
    )
