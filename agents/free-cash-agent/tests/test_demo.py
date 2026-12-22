"""The browser demo shows fixture emails and the agent's decisions about them. Keep it true."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import load_inbox

from free_cash_agent.prefilter import discard_reason
from free_cash_agent.redact import redact

DEMO = json.loads((Path(__file__).parents[1] / "demo" / "emails.json").read_text(encoding="utf-8"))


def test_demo_matches_the_fixtures_and_the_rules() -> None:
    emails, answers = load_inbox()
    by_id = {e.message_id: e for e in emails}
    for shown in DEMO:
        email, answer = by_id[shown["id"]], answers[shown["id"]]
        dropped_by_rule = discard_reason(email) is not None
        assert shown["subject"] == email.subject
        assert shown["from"] == email.sender.split(" <")[0]
        assert shown["preview"] == redact(email.body)
        assert (shown["by"] == "rule") == dropped_by_rule
        assert shown["keep"] == (not dropped_by_rule and answer.is_free_cash)
        if shown["keep"]:
            assert shown["amount"] == answer.amount


def test_demo_shows_no_codes() -> None:
    for shown in DEMO:
        assert redact(shown["preview"]) == shown["preview"]
