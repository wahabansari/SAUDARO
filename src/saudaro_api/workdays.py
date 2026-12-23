"""Working days are Monday to Friday. Public holidays are not modelled (doc section 2)."""

from datetime import UTC, datetime, timedelta


def is_workday(moment: datetime) -> bool:
    return moment.weekday() < 5


def add_working_days(start: datetime, days: int) -> datetime:
    current = start if start.tzinfo else start.replace(tzinfo=UTC)
    step = 1 if days >= 0 else -1
    left = abs(days)
    while left:
        current += timedelta(days=step)
        if is_workday(current):
            left -= 1
    return current


def working_days_between(start: datetime, end: datetime) -> int:
    """Working days after `start` up to and including `end` (0 when end is not later)."""
    count = 0
    current = start
    while current.date() < end.date():
        current += timedelta(days=1)
        if is_workday(current):
            count += 1
    return count
