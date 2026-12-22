"""Data model shared by every stage of the agent."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, Field

FREE_CASH_LABEL = "Free cash"
USED_LABEL = "Free cash/Used"


class Category(StrEnum):
    GIFT_CARD = "gift_card"
    SURVEY_PAYOUT = "survey_payout"
    STORE_CREDIT = "store_credit"
    TRAVEL_CREDIT = "travel_credit"
    PEER_PAYMENT = "peer_payment"
    EMPLOYER_REWARD = "employer_reward"
    SETTLEMENT = "settlement"
    ACCOUNT_BALANCE = "account_balance"
    POINTS = "points"
    CASH_BACK = "cash_back"


class Email(BaseModel):
    """One email message, as the agent sees it. Provider-neutral."""

    message_id: str
    thread_id: str
    sender: str
    subject: str
    received_at: datetime
    body: str
    attachment_text: str = ""
    labels: list[str] = Field(default_factory=list)
    url: str = ""


class Classification(BaseModel):
    """What the LLM decided about one email. Validated before use."""

    is_free_cash: bool
    reason: str = Field(description="One short sentence explaining the decision.")
    category: Category | None = None
    merchant: str | None = None
    amount: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    points: int | None = Field(default=None, ge=0)
    expires_on: date | None = None
    fully_used: bool = Field(
        default=False,
        description="True only if the email itself says the credit was redeemed or its balance is zero.",
    )
    is_reminder: bool = Field(
        default=False,
        description="True if the email only reminds about credit delivered in an earlier email.",
    )
    is_gift_purchase: bool = Field(
        default=False,
        description="True if the user paid for this gift card (receipt, or 'your gift has been sent').",
    )


class FreeCashItem(BaseModel):
    """A confirmed piece of free money, tied back to its email thread."""

    thread_id: str
    message_id: str = ""
    merchant: str
    sender_domain: str = ""
    category: Category
    amount: Decimal | None = None
    currency: str | None = None
    points: int | None = None
    expires_on: date | None = None
    received_at: datetime
    url: str = ""
    is_new: bool = False
    is_reminder: bool = False

    @property
    def key(self) -> str:
        """One item per card: a thread can hold several cards, one per message."""
        return self.message_id or self.thread_id
