"""Cheap deterministic rules that throw out obvious non-money before any LLM call.

These are phrases that never describe money the user already owns. Anything
not caught here goes to the classifier, which handles the subtler cases
(e.g. a "$300 credit" that only applies if you spend money first).
"""

from __future__ import annotations

import re

from .models import Email

_DISCARD_PATTERNS: dict[str, re.Pattern[str]] = {
    "sweepstakes": re.compile(r"\b(chance to win|enter to win|sweepstakes|giveaway|you could win)\b", re.I),
    "discount": re.compile(r"\b\d{1,2}\s?% off\b|\bpercent off\b", re.I),
}


# "Your trip credit was redeemed". Points are left out on purpose: "your points
# were redeemed" often announces the gift card they bought.
_REDEEMED = re.compile(
    r"\b(credits?|gift ?cards?|e-?gifts?|vouchers?|certificates?)\s+"
    r"(was|were|has been|have been)\s+(fully\s+)?redeemed\b",
    re.I,
)
_BALANCE_LEFT = re.compile(r"\b(remaining|new|current) balance\b|\bbalance (remaining|left)\b", re.I)


def is_redemption_notice(email: Email) -> bool:
    """The subject says a credit was spent, so the email is never new money.

    Decided in code because the model was inconsistent about notices that give
    no remaining balance. If a balance is mentioned, the credit may be only
    partly used, so the classifier decides.
    """
    text = f"{email.body}\n{email.attachment_text}"
    return bool(_REDEEMED.search(email.subject)) and not _BALANCE_LEFT.search(text)


def discard_reason(email: Email) -> str | None:
    """Return why the email is obviously not free cash, or None to send it to the classifier.

    The discard phrases are only looked for in the subject: bodies of real gift-card emails often carry
    unrelated marketing footers ("20% off your next order").
    """
    for reason, pattern in _DISCARD_PATTERNS.items():
        if pattern.search(email.subject):
            return reason
    if is_redemption_notice(email):
        return "redeemed"
    return None
