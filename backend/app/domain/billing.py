"""Billing bounded context: subscriptions, invoices, transactions, usage."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


def _as_datetime(value) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


@dataclass(frozen=True)
class Subscription:
    """A host organisation's live billing state (placement-fee plan).

    ``plan == "Free"`` means no paid plan; the free posting allowance then
    applies. Premium lives with employers/institutions, never students.
    """

    org_id: str
    plan: str = "Free"
    billing: str = ""
    seats: int = 1
    since: str = ""
    status: str = "active"
    current_period_start: Optional[str] = None
    current_period_end: Optional[str] = None
    cancel_at_period_end: bool = False
    trial_end: Optional[str] = None
    payment_gateway: Optional[str] = None
    gateway_customer_id: Optional[str] = None
    gateway_subscription_id: Optional[str] = None

    @property
    def period_end(self) -> Optional[datetime]:
        return _as_datetime(self.current_period_end)

    @property
    def is_expired(self) -> bool:
        """A paid plan whose paid period has run out (nothing renews it)."""
        end = self.period_end
        return self.plan != "Free" and end is not None and end <= datetime.utcnow()

    @property
    def is_premium(self) -> bool:
        # Paid access lasts exactly as long as the paid period. Before this,
        # one payment kept Pro forever and "cancel at period end" never ended.
        return self.plan != "Free" and self.status in ("active", "trialing") and not self.is_expired

    @property
    def effective_status(self) -> str:
        """Status to show and enforce: an ended paid period reads as expired."""
        if self.is_expired and self.status in ("active", "trialing", "past_due"):
            return "expired"
        return self.status


@dataclass(frozen=True)
class Invoice:
    """An invoice for billing an organisation."""

    id: str
    org_id: Optional[str]
    user_id: Optional[str] = None
    subscription_id: Optional[str] = None
    amount_cents: int = 0
    currency: str = "USD"
    status: str = "draft"  # draft, open, paid, void, uncollectible
    invoice_number: str = ""
    description: Optional[str] = None
    line_items: list = field(default_factory=list)
    invoice_metadata: dict = field(default_factory=dict)
    due_date: Optional[str] = None
    paid_at: Optional[str] = None
    payment_gateway: Optional[str] = None
    gateway_invoice_id: Optional[str] = None
    gateway_payment_intent_id: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


@dataclass(frozen=True)
class Transaction:
    """A payment transaction (immutable ledger)."""

    id: str
    org_id: Optional[str]
    user_id: Optional[str] = None
    invoice_id: Optional[str] = None
    subscription_id: Optional[str] = None
    amount_cents: int = 0
    currency: str = "USD"
    type: str = ""  # payment, refund, chargeback, credit, fee
    status: str = "pending"  # pending, succeeded, failed, cancelled
    payment_gateway: str = ""
    gateway_transaction_id: Optional[str] = None
    gateway_response: dict = field(default_factory=dict)
    description: Optional[str] = None
    transaction_metadata: dict = field(default_factory=dict)
    idempotency_key: Optional[str] = None
    created_at: Optional[str] = None
    processed_at: Optional[str] = None


@dataclass(frozen=True)
class StudentUsage:
    """Student application usage tracking for billing."""

    id: str
    user_id: str
    month: str  # YYYY-MM
    application_count: int = 0
    billed_count: int = 0
    last_billed_at: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""
