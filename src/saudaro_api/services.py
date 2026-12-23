"""Everything the request handlers share, built once at startup and swapped for fakes in tests."""

from dataclasses import dataclass

from fastapi import Request

from saudaro_api.auth.provider import AuthProvider
from saudaro_api.config import Settings
from saudaro_api.db.session import Database
from saudaro_api.email import Mailer
from saudaro_api.security import BreachChecker, FieldCrypto
from saudaro_api.storage import Storage


@dataclass(frozen=True)
class Services:
    settings: Settings
    db: Database
    auth: AuthProvider
    mailer: Mailer
    breaches: BreachChecker
    crypto: FieldCrypto
    storage: Storage


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services
