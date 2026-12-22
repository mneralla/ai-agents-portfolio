"""Gmail search queries, one per category of free money.

Several narrow queries beat one giant OR-query: each stays readable, and a
miss in one category is easy to debug.

Phrases are matched in the SUBJECT, not anywhere in the email. A full-text
"gift card" search over years of mail matches thousands of newsletters and
promotions; on a real inbox that hit Gmail's per-user rate limit and would
have sent every one of them to the classifier. Senders that only send payouts
(survey-reward platforms, payment apps) are matched by domain instead.
"""

from __future__ import annotations

from .models import FREE_CASH_LABEL, USED_LABEL

CATEGORY_QUERIES: dict[str, str] = {
    "gift_cards": (
        'subject:("gift card" OR egift OR "e-gift" OR "gift voucher" OR "gift certificate" '
        'OR "sent you a gift")'
    ),
    "survey_payouts": (
        "from:(tangocard.com OR rewardlink.io OR tremendous.com OR rybbon.net OR giftbit.com "
        "OR prolific.com OR userinterviews.com OR respondent.io) "
        "OR subject:((survey OR study OR research) (compensation OR honorarium OR incentive OR reward))"
    ),
    "credits_and_refunds": (
        'subject:("store credit" OR "account credit" OR "trip credit" OR "travel credit" '
        'OR "flight credit" OR "refunded as credit")'
    ),
    "peer_payments": ('from:(venmo.com OR paypal.com OR cash.app) ("sent you" OR pending OR claim)'),
    "rewards_and_points": (
        'subject:("reward is ready" OR "redeem your reward" OR "points expire" OR "points will expire" '
        'OR "miles expire" OR "credit expires" OR "cash back is ready")'
    ),
    "settlements": 'subject:("settlement payment" OR "settlement claim" OR "class action")',
}


def _label_query(name: str) -> str:
    return "label:" + name.lower().replace(" ", "-").replace("/", "-")


def incremental_queries(days: int) -> list[str]:
    """Searches for new mail. `days` slightly exceeds the run interval so nothing slips between runs."""
    return [f"({q}) newer_than:{days}d" for q in CATEGORY_QUERIES.values()]


def backfill_queries() -> list[str]:
    """Same searches with no date limit, for the one-time first run."""
    return [f"({q})" for q in CATEGORY_QUERIES.values()]


def active_list_query() -> str:
    """Everything still tracked: labelled free cash, minus what the user marked used."""
    return f"{_label_query(FREE_CASH_LABEL)} -{_label_query(USED_LABEL)}"


def tracked_threads_query() -> str:
    """Every thread the agent or the user has already labelled, active or used."""
    return f"{_label_query(FREE_CASH_LABEL)} OR {_label_query(USED_LABEL)}"


def redemption_query(sender_domain: str) -> str:
    """Later mail from the same sender that may say the credit was used."""
    return (
        f'from:{sender_domain} ("was redeemed" OR "has been redeemed" OR "fully redeemed" '
        'OR "remaining balance" OR "balance is $0")'
    )
