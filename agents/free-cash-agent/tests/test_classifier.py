"""The LLM boundary: structured output in, validated model out."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest
from conftest import load_inbox

from free_cash_agent.classifier import CLASSIFY_TOOL, ClassificationError, Classifier
from free_cash_agent.gmail_client import html_to_text
from free_cash_agent.redact import MASK


class FakeMessages:
    def __init__(self, tool_input=None, no_tool=False):
        self.tool_input = tool_input
        self.no_tool = no_tool
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.no_tool:
            return SimpleNamespace(content=[SimpleNamespace(type="text", text="hmm")])
        return SimpleNamespace(content=[SimpleNamespace(type="tool_use", input=self.tool_input)])


def _email(message_id):
    return next(e for e in load_inbox()[0] if e.message_id == message_id)


def test_valid_tool_output_becomes_a_classification():
    fake = FakeMessages(
        {
            "is_free_cash": True,
            "reason": "ok",
            "category": "gift_card",
            "merchant": "Tailspin Books",
            "amount": 40,
            "currency": "USD",
            "expires_on": "2027-02-28",
            "fully_used": False,
        }
    )
    c = Classifier(fake, model="test-model").classify(_email("m-pdf"))
    assert c.expires_on == date(2027, 2, 28)
    assert fake.kwargs["tool_choice"] == {"type": "auto"}
    assert fake.kwargs["model"] == "test-model"


def test_model_comes_from_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_MODEL", "env-model")
    fake = FakeMessages({"is_free_cash": False, "reason": "no", "fully_used": False})
    Classifier(fake).classify(_email("m-adcredit"))
    assert fake.kwargs["model"] == "env-model"


def test_regression_attachment_text_is_sent_to_the_model():
    """A voucher's expiry was only in its PDF; the classifier must see attachment text."""
    fake = FakeMessages({"is_free_cash": False, "reason": "x", "fully_used": False})
    Classifier(fake, model="m").classify(_email("m-pdf"))
    prompt = fake.kwargs["messages"][0]["content"]
    assert "Valid until 2027-02-28" in prompt


def test_codes_are_redacted_before_reaching_the_model():
    fake = FakeMessages({"is_free_cash": False, "reason": "x", "fully_used": False})
    Classifier(fake, model="m").classify(_email("m-survey"))
    prompt = fake.kwargs["messages"][0]["content"]
    assert "ABCD-EFGH-JKLM" not in prompt
    assert "4111 1111 1111 1111" not in prompt


def test_invalid_output_raises_instead_of_guessing():
    fake = FakeMessages({"is_free_cash": True, "reason": "x", "amount": -5, "fully_used": False})
    with pytest.raises(ClassificationError):
        Classifier(fake, model="m").classify(_email("m-pdf"))


def test_missing_tool_call_raises():
    with pytest.raises(ClassificationError):
        Classifier(FakeMessages(no_tool=True), model="m").classify(_email("m-pdf"))


def test_request_avoids_forced_tool_use_and_uses_strict_schema():
    """Live run: current models return 400 for tool_choice type "tool"/"any"."""
    fake = FakeMessages({"is_free_cash": False, "reason": "x", "fully_used": False})
    Classifier(fake, model="m").classify(_email("m-pdf"))
    assert fake.kwargs["tool_choice"]["type"] == "auto"
    (tool,) = fake.kwargs["tools"]
    assert tool["strict"] is True
    assert "record_classification" in fake.kwargs["system"]


def test_strict_schema_follows_documented_subset():
    """Documented subset: additionalProperties false on every object; no unsupported keywords;
    anyOf used only on its own (we write nullable fields as anyOf with null)."""
    unsupported = {
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "minLength",
        "maxLength",
        "pattern",
        "oneOf",
        "not",
        "if",
        "then",
        "else",
    }

    def walk(node):
        if isinstance(node, dict):
            if node.get("type") == "object":
                assert node.get("additionalProperties") is False
            assert not unsupported & node.keys(), node
            if "anyOf" in node:
                assert set(node) <= {"anyOf", "description"}, node
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(CLASSIFY_TOOL["input_schema"])


def test_regression_every_schema_field_is_required():
    """Live run: strict mode lets the model omit optional fields, and it did.

    It named merchant and amount in `reason` but left `merchant`, `amount` and
    `category` out, so active items rendered as "<domain> (Gift card) ?" and
    new items failed the amount check. Unknown values must be explicit nulls.
    """
    schema = CLASSIFY_TOOL["input_schema"]
    assert set(schema["required"]) == set(schema["properties"])


def test_model_is_asked_whether_the_user_bought_the_gift_card():
    """The answer is a required field, so the purchase check can't be skipped or left implicit."""
    assert "is_gift_purchase" in CLASSIFY_TOOL["input_schema"]["required"]
    fake = FakeMessages({"is_free_cash": True, "reason": "x", "fully_used": False, "is_gift_purchase": True})
    assert Classifier(fake, model="m").classify(_email("m-pdf")).is_gift_purchase is True
    system = " ".join(fake.kwargs["system"].split())
    assert "thank you for your purchase" in system and "your gift has been sent" in system


def test_regression_prompt_decides_gift_purchases_by_who_paid():
    """Reviewer finding: "an order number" was listed as a purchase sign that outweighs "you've
    received a gift card", so gifts other people sent could have been dropped."""
    fake = FakeMessages({"is_free_cash": True, "reason": "x", "fully_used": False})
    Classifier(fake, model="m").classify(_email("m-gift-with-order"))
    system = " ".join(fake.kwargs["system"].split())
    assert "did the recipient of this email PAY for it?" in system
    assert "An order number alone is not a purchase" in system
    assert "even if it shows an order number" in system
    signs = system.split("Only signs that the recipient paid count:")[1].split("If there is no such sign")[0]
    assert "order number" not in signs


def test_model_is_asked_whether_the_email_is_a_reminder():
    """Reviewer finding: dropping this field passed every test, and reminders would count as cards."""
    assert "is_reminder" in CLASSIFY_TOOL["input_schema"]["required"]


CODE = ["ABCD", "EFGH", "JKLM"]
CARD = ["4111", "2222", "3333", "4444"]


def _prompt(**fields):
    fake = FakeMessages({"is_free_cash": False, "reason": "x", "fully_used": False})
    Classifier(fake, model="m").classify(_email("m-pdf").model_copy(update=fields))
    return fake.kwargs["messages"][0]["content"]


@pytest.mark.parametrize("label", ["", "Your code: ", "Card number "])
@pytest.mark.parametrize("groups", [CODE, CARD], ids=["code", "card"])
@pytest.mark.parametrize(
    "sep",
    ["&nbsp;", "&nbsp; ", "&#8239;", "&thinsp;", "&#8203;", "&#8209;", "\n  ", "</span><span> ", "</td><td>"],
)
def test_regression_codes_in_html_never_reach_the_model(sep, groups, label):
    """Reviewer finding: &nbsp; decodes to U+00A0, which the redaction patterns didn't match."""
    html = f"<table><tr><td><span>{label}{sep.join(groups)}</span></td></tr></table><p>Value: $50.00</p>"
    prompt = _prompt(body=html_to_text(html))
    assert not [g for g in groups if g in prompt]
    assert "$50.00" in prompt


@pytest.mark.parametrize(
    "sep", ["\u00a0", "\u2009", "\u202f", "\u3000", "\t", "\u200b", "\u2011", " \u00a0 "]
)
@pytest.mark.parametrize("field", ["body", "attachment_text", "subject"])
def test_regression_unicode_separated_codes_are_redacted_everywhere(field, sep):
    """Plain text, PDFs and the subject line go to the model too, not only HTML."""
    for groups in (CODE, CARD):
        prompt = _prompt(**{field: f"Gift {sep.join(groups)} enjoy"})
        assert not [g for g in groups if g in prompt]


def test_invisible_characters_inside_a_code_do_not_hide_it():
    prompt = _prompt(body="AB\u00adCD-EF\u200dGH-JK\ufeffLM")
    assert MASK in prompt and "LM" not in prompt
