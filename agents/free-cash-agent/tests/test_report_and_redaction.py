from __future__ import annotations

from conftest import TODAY

from free_cash_agent.agent import FreeCashAgent
from free_cash_agent.prefilter import discard_reason
from free_cash_agent.redact import MASK, redact
from free_cash_agent.report import render


def test_report_never_contains_codes_or_card_numbers(mailbox, classifier):
    # Force a code into a merchant name to prove the final redact() pass catches it.
    classifier.answers["m-survey"].merchant = "Contoso code: ABCD-EFGH-JKLM"
    report = render(FreeCashAgent(mailbox, classifier).run(today=TODAY))
    assert "ABCD-EFGH-JKLM" not in report
    assert MASK in report


def test_report_lists_every_active_item_with_a_link(mailbox, classifier):
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    report = render(result)
    for item in result.active_items:
        assert item.merchant in report
        assert item.url in report
    assert "**NEW**" in report
    assert "Approximate total: **$110.00**" in report  # 30 + 40 + 40


def test_report_flags_items_expiring_soon(mailbox, classifier):
    report = render(FreeCashAgent(mailbox, classifier).run(today=TODAY))
    assert "## Expiring in the next 30 days" in report
    assert "Contoso Research" in report.split("## All active")[0]


def test_empty_run_still_renders(mailbox, classifier):
    mailbox.emails.clear()
    report = render(FreeCashAgent(mailbox, classifier).run(today=TODAY))
    assert "No active free cash." in report


def test_redact_patterns():
    assert MASK in redact("PIN: 4821")
    assert MASK in redact("Card number 4111111111111111")
    assert MASK in redact("ABCD EFGH JKLM NPQR")
    assert redact("Balance: $40.00, expires Feb 3") == "Balance: $40.00, expires Feb 3"


def test_prefilter_checks_subject_only():
    from conftest import load_inbox

    email = load_inbox()[0][1].model_copy(update={"body": "Plus 20% off your next order!"})
    assert discard_reason(email) is None
