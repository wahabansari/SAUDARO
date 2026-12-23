"""The one way Module 3 tells people about things. Part 1 only records the call; delivery lands with the
notifications change (`add-samples-notifications-realtime`) without any route having to change."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from saudaro_api.logging import get_logger

log = get_logger(__name__)


async def notify(session: AsyncSession, company_ids: Sequence[str], kind: str, data: dict[str, Any]) -> None:
    """`data` carries ids only (never text, prices or contact details)."""
    log.info("notify_queued", kind=kind, companies=len(company_ids))
