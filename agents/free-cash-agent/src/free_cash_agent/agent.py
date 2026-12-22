"""Orchestration: scan -> filter -> classify -> label -> detect used -> expiry.

Gmail labels are the only state. "Free cash" marks an item; "Free cash/Used"
retires it. The agent adds labels but has no code path that removes one, so a
user's "used" decision can never be undone by the agent.

Labels live on threads, but items are cards: one thread can hold several
separate gift cards (one per message), and each becomes its own item.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date

from .classifier import ClassificationError, Classifier
from .expiry import is_expired, is_urgent, reminder_dates
from .gmail_client import Mailbox
from .models import (
    FREE_CASH_LABEL,
    USED_LABEL,
    Category,
    Classification,
    Email,
    FreeCashItem,
)
from .prefilter import discard_reason, is_redemption_notice
from .queries import (
    active_list_query,
    backfill_queries,
    incremental_queries,
    redemption_query,
    tracked_threads_query,
)
from .redact import redact

log = logging.getLogger(__name__)

# Per-query result caps. Gmail returns newest first; the client pages until the
# cap and logs a warning if it is hit, so truncation is never silent.
INCREMENTAL_CAP = 200
BACKFILL_CAP = 5000
ACTIVE_LIST_CAP = 1000
TRACKED_CAP = 5000


@dataclass
class RunResult:
    today: date
    new_items: list[FreeCashItem] = field(default_factory=list)
    active_items: list[FreeCashItem] = field(default_factory=list)
    expired_items: list[FreeCashItem] = field(default_factory=list)
    auto_marked_used: list[FreeCashItem] = field(default_factory=list)
    reminders: dict[str, list[date]] = field(default_factory=dict)  # item.key -> dates
    urgent: list[FreeCashItem] = field(default_factory=list)
    discarded: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


def sender_domain(sender: str) -> str:
    match = re.search(r"@([\w.-]+)", sender)
    return match.group(1).lower() if match else ""


def _make_item(email: Email, c: Classification, is_new: bool) -> FreeCashItem:
    domain = sender_domain(email.sender)
    return FreeCashItem(
        thread_id=email.thread_id,
        message_id=email.message_id,
        merchant=c.merchant or domain or "Unknown",
        sender_domain=domain,
        category=c.category or Category.GIFT_CARD,
        amount=c.amount,
        currency=c.currency,
        points=c.points,
        expires_on=c.expires_on,
        received_at=email.received_at,
        url=email.url,
        is_new=is_new,
        is_reminder=c.is_reminder,
    )


def qualifies(c: Classification) -> bool:
    """The KEEP rule: real money, not used up or bought by the user, with a specific amount or points."""
    return (
        c.is_free_cash
        and not c.is_gift_purchase
        and not c.fully_used
        and c.category is not None
        and (c.amount is not None or c.points is not None)
    )


def same_merchant(a: str | None, b: str) -> bool:
    if not a:
        return False
    a, b = a.lower().strip(), b.lower().strip()
    return a in b or b in a


def same_value(a: FreeCashItem, b: FreeCashItem) -> bool:
    return (
        a.merchant.lower().strip() == b.merchant.lower().strip()
        and a.amount == b.amount
        and a.points == b.points
        and (a.currency or "USD") == (b.currency or "USD")
    )


def one_per_card(items: list[FreeCashItem]) -> list[FreeCashItem]:
    """One item per card: every delivery counts; reminders merge into what they remind about.

    Two deliveries of equal value in one thread are two cards, even if their
    text is identical (the code often sits behind a link, so the text can't
    tell them apart). A reminder is dropped when a delivery of the same value
    is in the same thread, and kept (once) when the delivery isn't found.
    Items in different threads are never merged.
    """
    deliveries = [i for i in items if not i.is_reminder]
    kept = list(deliveries)
    for r in sorted((i for i in items if i.is_reminder), key=lambda i: i.received_at):
        if not any(k.thread_id == r.thread_id and same_value(k, r) for k in kept):
            kept.append(r)
    return kept


class FreeCashAgent:
    def __init__(self, mailbox: Mailbox, classifier: Classifier, dry_run: bool = True) -> None:
        self.mailbox = mailbox
        self.classifier = classifier
        self.dry_run = dry_run

    def run(self, today: date, days: int = 8, backfill: bool = False) -> RunResult:
        result = RunResult(today=today)

        result.new_items = self._find_new(result, backfill=backfill, days=days)
        for thread_id in dict.fromkeys(i.thread_id for i in result.new_items):
            self._label(thread_id, FREE_CASH_LABEL)

        # New items are added directly (keeping is_new=True); the label search
        # skips them so they are not classified twice or re-marked as old.
        new_threads = {i.thread_id for i in result.new_items}
        active = self._load_active(result, skip_threads=new_threads) + result.new_items

        redeemed = self._find_redeemed(active, result)
        result.auto_marked_used = [i for i in active if i.key in redeemed]
        remaining = [i for i in active if i.key not in redeemed]
        # Labels cover a whole thread, so only retire a thread once every card in it is used.
        open_threads = {i.thread_id for i in remaining}
        for thread_id in dict.fromkeys(i.thread_id for i in result.auto_marked_used):
            if thread_id not in open_threads:
                self._label(thread_id, USED_LABEL)

        result.expired_items = sorted(
            (i for i in remaining if is_expired(i, today)), key=lambda i: i.expires_on or today, reverse=True
        )
        result.active_items = sorted(
            (i for i in remaining if not is_expired(i, today)),
            key=lambda i: (i.expires_on is None, i.expires_on or today, i.merchant.lower(), i.received_at),
        )

        for item in result.active_items:
            if is_urgent(item, today):
                result.urgent.append(item)
            elif dates := reminder_dates(item, today):
                result.reminders[item.key] = dates
        return result

    # -- steps -----------------------------------------------------------------
    def _find_new(self, result: RunResult, backfill: bool, days: int) -> list[FreeCashItem]:
        queries = backfill_queries() if backfill else incremental_queries(days)
        cap = BACKFILL_CAP if backfill else INCREMENTAL_CAP
        # One listing call up front instead of a thread lookup per message: any
        # thread already labelled (tracked or used) is never "new", even if a
        # fresh, unlabelled message has just arrived in it.
        tracked = self.mailbox.thread_ids(tracked_threads_query(), max_results=TRACKED_CAP)
        seen: set[str] = set()  # message IDs: one thread may hold several cards
        items: list[FreeCashItem] = []
        for query in queries:
            log.info("searching: %s", query)
            found = self.mailbox.search(query, max_results=cap, skip_threads=tracked, skip_messages=seen)
            for email in found:
                if email.message_id in seen:
                    continue
                seen.add(email.message_id)
                if email.thread_id in tracked:
                    continue
                if reason := discard_reason(email):
                    result.discarded[reason] = result.discarded.get(reason, 0) + 1
                    continue
                c = self._classify(email, result)
                if c is None:
                    continue
                if not qualifies(c):
                    result.discarded["classifier"] = result.discarded.get("classifier", 0) + 1
                    continue
                items.append(_make_item(email, c, is_new=True))
        return one_per_card(items)

    def _load_active(self, result: RunResult, skip_threads: set[str]) -> list[FreeCashItem]:
        by_thread: dict[str, list[tuple[Email, Classification]]] = {}
        retired: set[str] = set(skip_threads)
        for email in self.mailbox.search(active_list_query(), max_results=ACTIVE_LIST_CAP):
            if email.thread_id in retired:
                continue
            # The search excludes the Used label, but check thread-wide too:
            # the user may have labelled a different message in the thread.
            if email.thread_id not in by_thread and USED_LABEL in self.mailbox.thread_labels(email.thread_id):
                retired.add(email.thread_id)
                continue
            c = self._classify(email, result)
            if c is None or c.fully_used or is_redemption_notice(email):
                continue
            by_thread.setdefault(email.thread_id, []).append((email, c))

        items: list[FreeCashItem] = []
        for found in by_thread.values():
            cards = [_make_item(e, c, is_new=False) for e, c in found if qualifies(c)]
            if cards:
                items += one_per_card(cards)
            else:
                # Already labelled by an earlier run or by the user: keep it even
                # if the model is less sure this time. The label is the source of truth.
                e, c = found[0]
                items.append(_make_item(e, c, is_new=False))
        return items

    def _find_redeemed(self, items: list[FreeCashItem], result: RunResult) -> set[str]:
        """Keys of items that a later email from the same sender says were used.

        Each notice retires at most one item, and only one of the same value: a
        $10 redemption says nothing about a $100 credit. When the value is
        unknown on either side, it must be the only item the notice could mean.
        """
        redeemed: set[str] = set()
        for domain in dict.fromkeys(i.sender_domain for i in items if i.sender_domain):
            notices = self.mailbox.search(redemption_query(domain))
            for email in sorted(notices, key=lambda e: e.received_at):
                candidates = [
                    i
                    for i in items
                    if i.sender_domain == domain
                    and i.key not in redeemed
                    and i.thread_id != email.thread_id
                    and i.received_at < email.received_at
                ]
                if not candidates:
                    continue
                c = self._classify(email, result)
                if c is None or not (c.fully_used or is_redemption_notice(email)):
                    continue
                candidates = [i for i in candidates if same_merchant(c.merchant, i.merchant)]
                matches = [i for i in candidates if c.amount is not None and i.amount == c.amount]
                if not matches and len(candidates) == 1 and None in (c.amount, candidates[0].amount):
                    matches = candidates
                if matches:
                    redeemed.add(min(matches, key=lambda i: i.received_at).key)
        return redeemed

    # -- helpers ---------------------------------------------------------------
    def _classify(self, email: Email, result: RunResult) -> Classification | None:
        try:
            return self.classifier.classify(email)
        except ClassificationError as exc:
            message = redact(str(exc))
            log.warning("%s", message)
            result.errors.append(message)
            return None

    def _label(self, thread_id: str, label: str) -> None:
        if self.dry_run:
            log.info("dry-run: would add %r to thread %s", label, thread_id)
            return
        self.mailbox.add_label(thread_id, label)
