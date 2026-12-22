"""Expiry windows and reminder dates. Pure date arithmetic, no I/O."""

from __future__ import annotations

from datetime import date, timedelta

from .models import FreeCashItem

REMINDER_OFFSETS_DAYS = (14, 3)
REMIND_WITHIN_DAYS = 60
REPORT_WITHIN_DAYS = 30
URGENT_WITHIN_DAYS = 3


def days_left(item: FreeCashItem, today: date) -> int | None:
    if item.expires_on is None:
        return None
    return (item.expires_on - today).days


def is_expired(item: FreeCashItem, today: date) -> bool:
    """Past its stated expiry date. An item is still usable on the date itself."""
    left = days_left(item, today)
    return left is not None and left < 0


def expiring_within(items: list[FreeCashItem], today: date, days: int) -> list[FreeCashItem]:
    hits = [i for i in items if (d := days_left(i, today)) is not None and 0 <= d <= days]
    return sorted(hits, key=lambda i: i.expires_on or today)


def reminder_dates(item: FreeCashItem, today: date) -> list[date]:
    """Dates to send a reminder: 14 and 3 days before expiry, skipping any in the past.

    Only items expiring within REMIND_WITHIN_DAYS get reminders; anything
    further out is picked up by a later weekly run.
    """
    left = days_left(item, today)
    if left is None or left < 0 or left > REMIND_WITHIN_DAYS:
        return []
    assert item.expires_on is not None
    dates = [item.expires_on - timedelta(days=n) for n in REMINDER_OFFSETS_DAYS]
    return [d for d in dates if d > today]


def is_urgent(item: FreeCashItem, today: date) -> bool:
    left = days_left(item, today)
    return left is not None and 0 <= left < URGENT_WITHIN_DAYS
