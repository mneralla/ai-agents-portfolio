"""End-to-end behaviour of a run, against the fake inbox."""

from __future__ import annotations

from conftest import TODAY

from free_cash_agent.agent import FreeCashAgent
from free_cash_agent.models import FREE_CASH_LABEL, USED_LABEL, Classification, Email
from free_cash_agent.prefilter import is_redemption_notice
from free_cash_agent.report import render


def _merchants(items):
    return {i.merchant for i in items}


# -- happy path ----------------------------------------------------------------
def test_weekly_run_finds_recent_free_cash(mailbox, classifier):
    result = FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY)

    assert _merchants(result.new_items) == {"Contoso Research", "Tailspin Books"}
    assert ("t-survey", FREE_CASH_LABEL) in mailbox.label_writes
    assert ("t-pdf", FREE_CASH_LABEL) in mailbox.label_writes
    # Active list = newly found + previously labelled, minus redeemed and used.
    assert _merchants(result.active_items) == {"Contoso Research", "Tailspin Books", "Litware Coffee"}


# -- exclusion rules -----------------------------------------------------------
def test_sweepstakes_and_discounts_never_reach_the_llm(mailbox, classifier):
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    assert "m-sweeps" not in classifier.calls
    assert "m-discount" not in classifier.calls
    assert result.discarded["sweepstakes"] == 1
    assert result.discarded["discount"] == 1


def test_spend_to_get_credit_is_discarded_by_classifier(mailbox, classifier):
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    assert "m-adcredit" in classifier.calls
    assert "AdPlatform" not in _merchants(result.active_items)
    assert result.discarded["classifier"] >= 1


# -- guardrails ----------------------------------------------------------------
def test_dry_run_writes_no_labels(mailbox, classifier):
    result = FreeCashAgent(mailbox, classifier, dry_run=True).run(today=TODAY)
    assert mailbox.label_writes == []
    # ...but still reports what it found.
    assert "Contoso Research" in _merchants(result.active_items)


def test_items_marked_used_never_appear(mailbox, classifier):
    result = FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY, backfill=True)
    assert "Fourth Coffee" not in _merchants(result.new_items)
    assert "Fourth Coffee" not in _merchants(result.active_items)
    assert "m-used" not in result.reminders


def test_agent_never_removes_a_label(mailbox, classifier):
    FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY, backfill=True)
    used = next(e for e in mailbox.emails.values() if e.thread_id == "t-used")
    assert USED_LABEL in used.labels


def test_real_gmail_client_has_no_destructive_methods():
    """Reviewer finding: this used to check only the test double."""
    from free_cash_agent.gmail_client import GmailMailbox, Mailbox

    forbidden = ("remove_label", "send", "reply", "forward", "delete", "archive", "trash", "untrash")
    for cls in (GmailMailbox, Mailbox):
        public = {n for n in dir(cls) if not n.startswith("_")}
        assert not public & set(forbidden), public & set(forbidden)
        assert not any(n.startswith(("remove", "delete", "send", "trash")) for n in public)


# -- regressions from the hosted agent's history ------------------------------
def test_regression_backfill_finds_vouchers_older_than_a_year(mailbox, classifier):
    """The first hosted sweep used a 1-year window and missed a 2-year-old voucher."""
    weekly = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    assert "Northwind Pottery" not in _merchants(weekly.new_items)

    backfill = FreeCashAgent(mailbox, classifier).run(today=TODAY, backfill=True)
    assert "Northwind Pottery" in _merchants(backfill.new_items)


def test_regression_redeemed_credit_is_auto_marked_used(mailbox, classifier):
    """A trip credit had a later 'was redeemed' email; it must not be listed as available."""
    result = FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY)
    assert _merchants(result.auto_marked_used) == {"Fabrikam Air"}
    assert "Fabrikam Air" not in _merchants(result.active_items)
    assert ("t-tripcredit", USED_LABEL) in mailbox.label_writes


def test_regression_old_labelled_items_stay_on_the_list(mailbox, classifier):
    """Weekly runs only search 8 days, but the report must still show older tracked items."""
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    coffee = next(i for i in result.active_items if i.merchant == "Litware Coffee")
    assert coffee.is_new is False


def test_new_items_are_classified_once(mailbox, classifier):
    FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY, backfill=True)
    assert classifier.calls.count("m-survey") == 1


def test_regression_new_markers_survive_apply_mode(mailbox, classifier):
    """Reviewer finding: in --apply mode new items were re-loaded from labels and lost is_new."""
    result = FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY)
    new = {i.merchant for i in result.active_items if i.is_new}
    assert new == {"Contoso Research", "Tailspin Books"}
    assert "**NEW**" in render(result)


def test_used_label_on_any_message_in_thread_retires_it(mailbox, classifier):
    """Reviewer finding: the thread-wide Used check had no test."""
    for backfill in (False, True):
        result = FreeCashAgent(mailbox, classifier).run(today=TODAY, backfill=backfill)
        assert "Wide World Tea" not in _merchants(result.active_items)
        assert "Wide World Tea" not in _merchants(result.new_items)


def test_new_mail_in_an_already_tracked_thread_is_not_new(mailbox, classifier):
    """Reviewer finding: a fresh, unlabelled message in a tracked thread was counted as new."""
    result = FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY)
    assert "Litware Coffee" not in _merchants(result.new_items)
    assert "m-coffee-reminder" not in classifier.calls
    litware = [i for i in result.active_items if i.merchant == "Litware Coffee"]
    assert len(litware) == 1 and litware[0].is_new is False


def test_classification_errors_are_redacted_before_logging(mailbox, classifier, caplog):
    from free_cash_agent.classifier import ClassificationError

    class Failing:
        def classify(self, email):
            raise ClassificationError("bad output, code: ABCD-EFGH-JKLM")

    result = FreeCashAgent(mailbox, Failing()).run(today=TODAY)
    assert result.errors
    assert all("ABCD-EFGH-JKLM" not in e for e in result.errors)
    assert "ABCD-EFGH-JKLM" not in caplog.text


# -- several cards in one thread -----------------------------------------------
def _proseware(items):
    return [i for i in items if i.merchant == "Proseware"]


def test_regression_one_item_per_card_in_a_multi_card_thread(mailbox, classifier):
    """Live run: three gift cards (two of equal value, with identical text) arrived as three
    messages in one thread; items were keyed by thread, so at most one card was reported."""
    bodies = {mailbox.emails[m].body for m in ("m-rewards-1", "m-rewards-2")}
    assert len(bodies) == 1  # the text alone can't tell the two $120 cards apart
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY, backfill=True)
    cards = _proseware(result.new_items)
    assert sorted(i.amount for i in cards) == [75, 120, 120]
    assert {i.message_id for i in cards} == {"m-rewards-1", "m-rewards-2", "m-rewards-3"}
    assert all(i.thread_id == "t-rewards" for i in cards)


def test_reminder_in_a_multi_card_thread_is_not_another_card(mailbox, classifier):
    """A later reminder for a $120 card must merge into that card, not add a fourth."""
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY, backfill=True)
    assert "m-rewards-reminder" in classifier.calls
    assert "m-rewards-reminder" not in {i.message_id for i in result.active_items}
    assert len(_proseware(result.active_items)) == 3


def test_multi_card_thread_is_labelled_once(mailbox, classifier):
    FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY, backfill=True)
    assert mailbox.label_writes.count(("t-rewards", FREE_CASH_LABEL)) == 1


def test_regression_labelled_multi_card_thread_keeps_every_card(mailbox, classifier):
    """Once labelled, a later weekly run must still list all three cards, none marked new."""
    FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY, backfill=True)
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    cards = _proseware(result.active_items)
    assert sorted(i.amount for i in cards) == [75, 120, 120]
    assert not any(i.is_new for i in cards)


def test_used_label_retires_every_card_in_the_thread(mailbox, classifier):
    """Gmail labels whole conversations, so Used on the thread retires all its cards."""
    FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY, backfill=True)
    mailbox.add_label("t-rewards", USED_LABEL)
    for backfill in (False, True):
        result = FreeCashAgent(mailbox, classifier).run(today=TODAY, backfill=backfill)
        assert not _proseware(result.active_items)


def test_reminder_is_kept_when_its_delivery_is_missing():
    """If the original delivery email is gone, the reminder is the only evidence of the card."""
    from datetime import UTC, datetime

    from free_cash_agent.agent import one_per_card
    from free_cash_agent.models import Category, FreeCashItem

    def item(mid, thread, amount, reminder):
        return FreeCashItem(
            thread_id=thread,
            message_id=mid,
            merchant="Proseware",
            category=Category.GIFT_CARD,
            amount=amount,
            received_at=datetime(2023, 3, 14, tzinfo=UTC),
            is_reminder=reminder,
        )

    kept = one_per_card(
        [
            item("a", "t1", 100, False),
            item("b", "t1", 100, True),  # reminds about "a": dropped
            item("c", "t1", 60, True),  # no $60 delivery in t1: kept
            item("d", "t1", 60, True),  # second reminder for the same $60 card: dropped
            item("e", "t2", 100, True),  # other thread: kept
        ]
    )
    assert [i.message_id for i in kept] == ["a", "c", "e"]


# -- expired, redeemed and purchased -------------------------------------------
def _add(mailbox, classifier, message_id, subject, received, body="", labels=(), **llm):
    """Put one more fake email in the inbox, with the classifier's scripted answer."""
    mailbox.emails[message_id] = Email(
        message_id=message_id,
        thread_id=f"t-{message_id}",
        sender="Adatum Air <no-reply@adatumair.example>",
        subject=subject,
        received_at=f"{received}T12:00:00+00:00",
        body=body,
        labels=list(labels),
    )
    answer = {"is_free_cash": True, "reason": "x", "category": "travel_credit", "merchant": "Adatum Air"}
    classifier.answers[message_id] = Classification.model_validate(answer | llm)


def _ids(items):
    return {i.message_id for i in items if i.merchant == "Adatum Air"}


def test_regression_expired_items_leave_the_active_list(mailbox, classifier):
    """Live run: a credit a week past its expiry date was still listed and counted as active."""
    for mid, expires in (("past", "2026-12-19"), ("today", "2026-12-20")):
        _add(mailbox, classifier, mid, "Your credit", "2026-12-15", amount=90, expires_on=expires)
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    assert _ids(result.expired_items) == {"past"}
    assert _ids(result.active_items) == {"today"}  # usable through the date itself

    report = render(result)
    active, expired = report.split("## Expired")
    assert "Dec 19, 2026" not in active
    assert "$90.00, expired Dec 19, 2026" in expired
    assert "Approximate total: **$200.00**" in active  # 110 from the fixtures + 90, not + 180


def test_regression_notice_the_model_calls_unused_still_retires_the_credit(mailbox, classifier):
    """Live run: the notice gave no remaining balance, so the model answered is_free_cash=true,
    fully_used=false. The credit stayed active and the notice was listed as a second credit."""
    _add(mailbox, classifier, "credit", "Your Flight Credit", "2026-12-14", amount=400)
    _add(
        mailbox,
        classifier,
        "notice",
        "Your Flight Credit was redeemed",
        "2026-12-15",
        body="Amount redeemed: $400.00",
        amount=400,
        fully_used=False,
    )
    result = FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY)
    assert _ids(result.auto_marked_used) == {"credit"}
    assert _ids(result.active_items) == _ids(result.new_items) - {"credit"} == set()
    assert ("t-credit", USED_LABEL) in mailbox.label_writes


def test_redemption_only_retires_one_credit_of_the_same_value(mailbox, classifier):
    """One $60 redemption must not hide a $400 credit, or a second $60 credit."""
    _add(mailbox, classifier, "big", "Your Flight Credit", "2026-12-13", amount=400)
    _add(mailbox, classifier, "small-1", "Your Flight Credit", "2026-12-13", amount=60)
    _add(mailbox, classifier, "small-2", "Your Flight Credit", "2026-12-14", amount=60)
    _add(mailbox, classifier, "notice", "Your Flight Credit was redeemed", "2026-12-15", amount=60)
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    assert _ids(result.auto_marked_used) == {"small-1"}
    assert _ids(result.active_items) == {"big", "small-2"}


def test_redemption_without_an_amount_needs_a_single_candidate(mailbox, classifier):
    _add(mailbox, classifier, "one", "Your Flight Credit", "2026-12-13", amount=400)
    _add(mailbox, classifier, "notice", "Your Flight Credit was redeemed", "2026-12-15", amount=None)
    agent = FreeCashAgent(mailbox, classifier)
    assert _ids(agent.run(today=TODAY).auto_marked_used) == {"one"}

    _add(mailbox, classifier, "two", "Your Flight Credit", "2026-12-14", amount=60)
    result = agent.run(today=TODAY)
    assert _ids(result.auto_marked_used) == set()
    assert _ids(result.active_items) == {"one", "two"}


def test_thread_is_not_labelled_used_while_a_card_in_it_is_unused(mailbox, classifier):
    """Used retires a whole thread, so one redeemed card must not take its siblings with it."""
    _add(mailbox, classifier, "a", "Your Flight Credit", "2026-12-13", amount=400)
    _add(mailbox, classifier, "b", "Your Flight Credit", "2026-12-13", amount=60)
    mailbox.emails["b"].thread_id = "t-a"
    _add(mailbox, classifier, "notice", "Your Flight Credit was redeemed", "2026-12-15", amount=60)
    result = FreeCashAgent(mailbox, classifier, dry_run=False).run(today=TODAY)
    assert _ids(result.auto_marked_used) == {"b"}
    assert _ids(result.active_items) == {"a"}
    assert ("t-a", USED_LABEL) not in mailbox.label_writes


def test_redemption_notice_rule_leaves_real_money_to_the_classifier():
    def notice(subject, body=""):
        return is_redemption_notice(
            Email(
                message_id="m", thread_id="t", sender="", subject=subject, received_at="2026-12-15", body=body
            )
        )

    assert notice("Your gift card has been redeemed")
    assert not notice("Your points were redeemed: here is your gift card")
    assert not notice("Your gift card was redeemed", body="Remaining balance: $12.00")


def test_regression_gift_cards_the_user_bought_are_not_free_cash(mailbox, classifier):
    """Live run: a receipt reusing the "You've received a gift card" template was reported."""
    _add(
        mailbox,
        classifier,
        "receipt",
        "You've received a gift card",
        "2026-12-15",
        body="Thank you for your purchase! Order number: A-17. Recipient: Sam Example. Gift card: $90.00",
        category="gift_card",
        amount=90,
        is_gift_purchase=True,
    )
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    assert "receipt" in classifier.calls
    assert _ids(result.active_items) == _ids(result.new_items) == set()


def test_gift_from_someone_else_is_kept_despite_an_order_number(mailbox, classifier):
    """Documents the expected answer for the fixture; the prompt wording is pinned in test_classifier."""
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY, backfill=True)
    assert "Wingtip Toys" in _merchants(result.new_items)


def test_labelled_redemption_notice_is_not_an_active_item(mailbox, classifier):
    """Reviewer finding: nothing covered a notice that already carries the Free cash label."""
    subject = "Your Flight Credit was redeemed"
    _add(mailbox, classifier, "notice", subject, "2026-10-01", labels=[FREE_CASH_LABEL], amount=60)
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    assert _ids(result.active_items) == set()


def test_redemption_for_another_merchant_retires_nothing(mailbox, classifier):
    """Reviewer finding: one sender can send notices for several merchants' cards."""
    _add(mailbox, classifier, "credit", "Your Flight Credit", "2026-12-13", amount=60)
    subject = "Your gift card was redeemed"
    _add(mailbox, classifier, "notice", subject, "2026-12-15", amount=60, merchant="Proseware")
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    assert _ids(result.active_items) == {"credit"}


def test_redemption_before_the_credit_arrived_retires_nothing(mailbox, classifier):
    """Reviewer finding: an old notice can't be about a credit received after it."""
    _add(mailbox, classifier, "notice", "Your Flight Credit was redeemed", "2026-12-13", amount=60)
    _add(mailbox, classifier, "credit", "Your Flight Credit", "2026-12-15", amount=60)
    result = FreeCashAgent(mailbox, classifier).run(today=TODAY)
    assert _ids(result.active_items) == {"credit"}
