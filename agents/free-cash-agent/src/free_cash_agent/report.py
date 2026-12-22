"""Render a run as Markdown. Every string goes through redact() on the way out."""

from __future__ import annotations

from decimal import Decimal

from .agent import RunResult
from .expiry import REPORT_WITHIN_DAYS, expiring_within
from .models import FreeCashItem
from .redact import redact

_CATEGORY_NAMES = {
    "gift_card": "Gift card",
    "survey_payout": "Survey payout",
    "store_credit": "Store credit",
    "travel_credit": "Travel credit",
    "peer_payment": "Payment to accept",
    "employer_reward": "Employer reward",
    "settlement": "Settlement",
    "account_balance": "Account balance",
    "points": "Points",
    "cash_back": "Cash back",
}

FOOTER = 'Used one? Add the gray "Free cash/Used" label to its email in Gmail and it won\'t come up again.'


def _value(item: FreeCashItem) -> str:
    if item.amount is not None:
        symbol = "$" if (item.currency or "USD") == "USD" else f"{item.currency} "
        return f"{symbol}{item.amount:,.2f}"
    if item.points is not None:
        return f"{item.points:,} pts"
    return "?"


def _expiry(item: FreeCashItem) -> str:
    return item.expires_on.strftime("%b %d, %Y") if item.expires_on else "No expiry shown"


def _name(item: FreeCashItem) -> str:
    label = f"{item.merchant} ({_CATEGORY_NAMES.get(item.category, item.category)})"
    return f"**NEW** {label}" if item.is_new else label


def _link(item: FreeCashItem) -> str:
    return f"[Open email]({item.url})" if item.url else ""


def total_usd(items: list[FreeCashItem]) -> Decimal:
    return sum(
        (i.amount for i in items if i.amount is not None and (i.currency or "USD") == "USD"),
        Decimal("0"),
    )


def render(result: RunResult) -> str:
    lines: list[str] = [f"# Free cash report — {result.today:%b %d, %Y}", ""]

    if result.urgent:
        lines += ["## ⚠️ Expires in under 3 days", ""]
        lines += [f"- {_name(i)} — {_value(i)}, expires {_expiry(i)} {_link(i)}" for i in result.urgent]
        lines.append("")

    soon = expiring_within(result.active_items, result.today, REPORT_WITHIN_DAYS)
    if soon:
        lines += ["## Expiring in the next 30 days", ""]
        lines += [f"- {_name(i)} — {_value(i)}, expires {_expiry(i)} {_link(i)}" for i in soon]
        lines.append("")

    lines += ["## All active free cash", ""]
    if result.active_items:
        lines += ["| Item | Amount | Expiry | Email |", "|---|---|---|---|"]
        lines += [f"| {_name(i)} | {_value(i)} | {_expiry(i)} | {_link(i)} |" for i in result.active_items]
        lines += [
            "",
            f"Approximate total: **${total_usd(result.active_items):,.2f}** "
            "(face value, not checked balances).",
        ]
    else:
        lines.append("No active free cash.")
    lines.append("")

    if result.expired_items:
        lines += ["## Expired", "", "Past the expiry date in the email; not counted in the total.", ""]
        lines += [
            f"- {_name(i)} — {_value(i)}, expired {_expiry(i)} {_link(i)}" for i in result.expired_items
        ]
        lines.append("")

    if result.auto_marked_used:
        lines += ["## Auto-marked used", ""]
        lines += [
            f"- {i.merchant} — {_value(i)} (a later email shows it was redeemed)"
            for i in result.auto_marked_used
        ]
        lines.append("")

    if result.reminders:
        by_key = {i.key: i for i in result.active_items}
        lines += ["## Reminder dates", ""]
        for key, dates in result.reminders.items():
            item = by_key[key]
            when = ", ".join(f"{d:%b %d}" for d in dates)
            lines.append(f"- {item.merchant} — {_value(item)}: remind on {when}")
        lines.append("")

    if result.errors:
        lines += [f"_{len(result.errors)} email(s) could not be classified and were skipped._", ""]

    lines.append(FOOTER)
    return redact("\n".join(lines))
