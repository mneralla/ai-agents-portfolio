"""Offline test doubles: an in-memory mailbox and a scripted classifier."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from free_cash_agent.models import FREE_CASH_LABEL, USED_LABEL, Classification, Email

TODAY = date(2026, 12, 20)
FIXTURES = Path(__file__).parent / "fixtures" / "inbox.json"


def load_inbox() -> tuple[list[Email], dict[str, Classification]]:
    raw = json.loads(FIXTURES.read_text())["emails"]
    emails, answers = [], {}
    for r in raw:
        answers[r["message_id"]] = Classification.model_validate(r.pop("llm"))
        r["url"] = f"https://mail.example/thread/{r['thread_id']}"
        emails.append(Email.model_validate(r))
    return emails, answers


class FakeMailbox:
    """Interprets just enough Gmail query syntax for the agent's queries."""

    def __init__(self, emails: list[Email], today: date = TODAY) -> None:
        self.emails = {e.message_id: e for e in emails}
        self.today = today
        self.label_writes: list[tuple[str, str]] = []
        self.queries: list[str] = []

    def search(
        self,
        query: str,
        max_results: int = 100,
        skip_threads: set[str] | None = None,
        skip_messages: set[str] | None = None,
    ) -> list[Email]:
        self.queries.append(query)
        skip_t, skip_m = skip_threads or set(), skip_messages or set()
        emails = [e for e in self.emails.values() if e.thread_id not in skip_t and e.message_id not in skip_m]
        if query.startswith("label:free-cash"):
            return [e for e in emails if FREE_CASH_LABEL in e.labels and USED_LABEL not in e.labels]
        if m := re.match(r"from:([\w.-]+) \(", query):
            return [e for e in emails if m.group(1) in e.sender]
        if m := re.search(r"newer_than:(\d+)d", query):
            cutoff = datetime.combine(self.today - timedelta(days=int(m.group(1))), datetime.min.time())
            return [e for e in emails if e.received_at.replace(tzinfo=None) >= cutoff]
        return emails  # backfill: everything

    def thread_ids(self, query: str, max_results: int = 1000) -> set[str]:
        self.queries.append(query)
        wanted = {FREE_CASH_LABEL, USED_LABEL}
        return {e.thread_id for e in self.emails.values() if wanted & set(e.labels)}

    def thread_labels(self, thread_id: str) -> list[str]:
        return sorted({lb for e in self.emails.values() if e.thread_id == thread_id for lb in e.labels})

    def ensure_label(self, name: str) -> str:
        return name

    def add_label(self, thread_id: str, label_name: str) -> None:
        self.label_writes.append((thread_id, label_name))
        for e in self.emails.values():
            if e.thread_id == thread_id and label_name not in e.labels:
                e.labels.append(label_name)


class ScriptedClassifier:
    def __init__(self, answers: dict[str, Classification]) -> None:
        self.answers = answers
        self.calls: list[str] = []

    def classify(self, email: Email) -> Classification:
        self.calls.append(email.message_id)
        return self.answers[email.message_id]


@pytest.fixture
def inbox():
    return load_inbox()


@pytest.fixture
def mailbox(inbox):
    return FakeMailbox(inbox[0])


@pytest.fixture
def classifier(inbox):
    return ScriptedClassifier(inbox[1])
