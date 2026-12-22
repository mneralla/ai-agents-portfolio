"""The one judgment call the agent makes with an LLM.

Given an email, decide whether it is money the user already owns and, if so,
extract merchant, amount, expiry. The model answers through a strict tool
(schema-validated by the API) and the answer is validated again by pydantic.
Nothing is parsed out of free text.

Claude Sonnet 5.5 and Opus 5.5 reject forced tool use (tool_choice "tool"/"any"), so
the request uses tool_choice "auto" with `strict: true` and tells the model in
the prompt to always call the tool. If it answers in text instead, that email
is skipped and counted as an error rather than guessed at.
"""

from __future__ import annotations

import os
from typing import Any, Protocol

from pydantic import ValidationError

from .models import Category, Classification, Email
from .redact import redact

DEFAULT_MODEL = "claude-sonnet-5-5"
MAX_BODY_CHARS = 6000

SYSTEM_PROMPT = """You decide whether an email gives the recipient money they already own.

KEEP (is_free_cash=true) only if the email shows a specific amount or number of points that
already belongs to the recipient and needs no purchase beyond using the credit itself:
gift cards and vouchers received, survey/research payouts, store/account/travel credit,
peer payments waiting to be accepted, employer reward points, settlement payments,
account balances, loyalty points or miles, cash back or rebates ready to redeem.

DISCARD (is_free_cash=false): sweepstakes or "chance to win", reviews entered into a draw,
percent-off or discount codes, sign-up bonuses or ad credits that require spending money,
newsletters, receipts, and anything that is plainly a scam or phishing.

For any gift card, ask: did the recipient of this email PAY for it? If yes, DISCARD it and set
is_gift_purchase=true. Only signs that the recipient paid count: "thank you for your purchase",
a payment method or an amount charged, "your gift has been sent", or a gift delivered to someone
else. These count even if the email also says "you've received a gift card", because some
merchants reuse that wording on the buyer's receipt.
If there is no such sign, set is_gift_purchase=false. An order number alone is not a purchase: an
email saying that someone sent the recipient a gift card is a gift, even if it shows an order
number. A gift card the recipient got by redeeming points is not a purchase either.

Set fully_used=true only if this email itself says the credit was redeemed or its balance
is zero. A notice that a credit was redeemed counts even if it states no remaining balance: set
is_free_cash=false and still fill in merchant, and amount with the amount redeemed. If a balance
above zero remains, set fully_used=false.

Set is_reminder=true only if this email reminds the recipient about credit that was delivered in
an earlier email (e.g. "your gift card is still waiting") instead of delivering it; a gift
card bought with points and delivered in this email is not a reminder.
Use expires_on only if a date is stated in the email or its attachment; never guess.
Never copy codes, PINs or card numbers into any field.

Always answer by calling the record_classification tool exactly once. Do not reply in text."""


def _nullable(schema: dict[str, Any]) -> dict[str, Any]:
    return {"anyOf": [schema, {"type": "null"}]}


_PROPERTIES: dict[str, Any] = {
    "is_free_cash": {"type": "boolean"},
    "reason": {"type": "string"},
    "category": _nullable({"type": "string", "enum": [c.value for c in Category]}),
    "merchant": _nullable({"type": "string"}),
    "amount": _nullable({"type": "number"}),
    "currency": _nullable({"type": "string", "description": "ISO 4217, e.g. USD"}),
    "points": _nullable({"type": "integer"}),
    "expires_on": _nullable({"type": "string", "description": "YYYY-MM-DD"}),
    "fully_used": {"type": "boolean"},
    "is_reminder": {"type": "boolean"},
    "is_gift_purchase": {"type": "boolean"},
}

CLASSIFY_TOOL: dict[str, Any] = {
    "name": "record_classification",
    "description": "Record the decision about this email. Call this exactly once for every email.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": _PROPERTIES,
        # Every field is required; "unknown" is an explicit null. Strict mode
        # lets the model omit optional fields, and on a live run it did: it
        # named merchant and amount in `reason` but left the fields out, so
        # items showed up as "<domain> (Gift card) ?".
        "required": list(_PROPERTIES),
        "additionalProperties": False,
    },
}


class MessagesClient(Protocol):
    """The slice of `anthropic.Anthropic().messages` this module uses."""

    def create(self, **kwargs: Any) -> Any: ...


class ClassificationError(Exception):
    pass


def _email_prompt(email: Email) -> str:
    # Redact before sending: the model never needs the code itself.
    body = redact(email.body)[:MAX_BODY_CHARS]
    attachment = redact(email.attachment_text)[:MAX_BODY_CHARS]
    parts = [
        f"From: {redact(email.sender)}",
        f"Subject: {redact(email.subject)}",
        f"Received: {email.received_at.date().isoformat()}",
        "",
        body,
    ]
    if attachment:
        parts += ["", "--- Attachment text ---", attachment]
    return "\n".join(parts)


class Classifier:
    def __init__(self, messages: MessagesClient, model: str | None = None) -> None:
        self._messages = messages
        self._model = model or os.environ.get("ANTHROPIC_MODEL", DEFAULT_MODEL)

    def classify(self, email: Email) -> Classification:
        response = self._messages.create(
            model=self._model,
            max_tokens=512,
            system=SYSTEM_PROMPT,
            tools=[CLASSIFY_TOOL],
            tool_choice={"type": "auto"},
            messages=[{"role": "user", "content": _email_prompt(email)}],
        )
        tool_input = next(
            (b.input for b in response.content if getattr(b, "type", None) == "tool_use"),
            None,
        )
        if tool_input is None:
            raise ClassificationError(f"no tool call for message {email.message_id}")
        try:
            return Classification.model_validate(tool_input)
        except ValidationError as exc:
            raise ClassificationError(f"invalid classification for {email.message_id}: {exc}") from exc


def default_classifier() -> Classifier:
    import anthropic

    return Classifier(anthropic.Anthropic().messages)
