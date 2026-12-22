from __future__ import annotations

from datetime import date, datetime

from free_cash_agent.expiry import expiring_within, is_urgent, reminder_dates
from free_cash_agent.models import Category, FreeCashItem

TODAY = date(2026, 12, 20)


def _item(expires_on, merchant="Contoso"):
    return FreeCashItem(
        thread_id=merchant,
        merchant=merchant,
        category=Category.GIFT_CARD,
        expires_on=expires_on,
        received_at=datetime(2026, 1, 1),
    )


def test_reminders_at_14_and_3_days_before():
    assert reminder_dates(_item(date(2027, 1, 30)), TODAY) == [date(2027, 1, 16), date(2027, 1, 27)]


def test_reminders_in_the_past_are_skipped():
    assert reminder_dates(_item(date(2026, 12, 30)), TODAY) == [date(2026, 12, 27)]


def test_no_reminders_beyond_60_days_or_without_expiry():
    assert reminder_dates(_item(date(2027, 6, 1)), TODAY) == []
    assert reminder_dates(_item(None), TODAY) == []


def test_under_three_days_is_urgent():
    assert is_urgent(_item(date(2026, 12, 22)), TODAY)
    assert not is_urgent(_item(date(2026, 12, 23)), TODAY)
    assert not is_urgent(_item(date(2026, 12, 19)), TODAY)  # already expired


def test_expiring_within_sorts_soonest_first():
    items = [_item(date(2027, 1, 10), "b"), _item(date(2026, 12, 25), "a"), _item(None, "c")]
    assert [i.merchant for i in expiring_within(items, TODAY, 30)] == ["a", "b"]
