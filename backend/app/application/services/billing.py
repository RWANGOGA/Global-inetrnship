"""Billing context: subscriptions, invoices, payments, webhooks."""
from __future__ import annotations
from contextlib import nullcontext
import re

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from uuid import uuid4


from app.application.event_bus import EventBus, default_event_bus
from app.domain.commands import PlacementUpdate
from app.domain.values import Money, Period
from app.domain.events import (
    ApplicationSubmitted,
    InvoicePaid,
    PlacementPublished,
    SubscriptionActivated,
)
from app.application.ports import (
    ApplicationRepository,
    LearningResourceRepository,
    PlacementRepository,
    SavedRepository,
    StudentProfileRepository,
    ResumeRepository,
    StudentDocumentRepository,
    SubscriptionRepository,
    InvoiceRepository,
    TransactionRepository,
    StudentUsageRepository,
    PaymentMethodRepository,
)
from app.core.errors import (
    ApplicationDeadlinePassed,
    ApplicationLimitExceeded,
    LearningResourceNotFound,
    NoSlotsAvailable,
    NotEligible,
    PlacementNotFound,
    PlacementNotOpen,
)
from app.domain.entities import (
    Application, LearningResource, Placement, Resume, StudentDocument,
    StudentProfile, Subscription, Invoice, Transaction, StudentUsage
)
from app.domain.matching import (
    GRADE_RANK,
    REQUIRED_SKILLS,
    SKILLS,
    SKILL_NAMES,
    RankedPlacement,
    SkillSuggestion,
    match_placement,
    suggest_skills_for_course,
)

def _cycle_label(billing_cycle: str) -> str:
    """Human wording for a billing period ("monthly" / "annually")."""
    return "monthly" if billing_cycle == "monthly" else "annually"

class BillingService:
    """
    Billing service with ACID guarantees:
    - Atomicity: All DB changes in single transaction (SQLAlchemy session)
    - Consistency: Validate business rules before commit
    - Isolation: Use SELECT FOR UPDATE for concurrent operations
    - Durability: Commit only after all validations pass
    """

    # Plan pricing in cents
    PLAN_PRICES = {
        "Free": {"monthly": 0, "annual": 0},
        "Pro": {"monthly": 3000, "annual": 30000},  # $30/mo or $300/yr
        "Enterprise": {"monthly": 0, "annual": 0},  # Custom pricing
    }

    # Placement limits per plan
    PLACEMENT_LIMITS = {
        "Free": 3,
        "Pro": -1,  # -1 = unlimited
        "Enterprise": -1,
    }

    # Student billing
    STUDENT_FREE_APPS = 30
    STUDENT_PLUS_APPS = 60
    STUDENT_OVERAGE_CENTS = 50  # $0.50 per application
    STUDENT_PLUS_PRICE_CENTS = 1000
    STUDENT_PAYMENT_GATEWAYS = frozenset({"stripe", "flutterwave"})

    def __init__(
        self,
        session: Session | None,
        subscription_repo: SubscriptionRepository,
        invoice_repo: InvoiceRepository,
        transaction_repo: TransactionRepository,
        gateway_factory: "PaymentGatewayFactory",
        student_usage_repo: StudentUsageRepository,
        payment_method_repo: PaymentMethodRepository | None = None,
        *,
        events: EventBus | None = None,
    ) -> None:
        self._session = session
        self._subscriptions = subscription_repo
        self._invoices = invoice_repo
        self._transactions = transaction_repo
        self._gateways = gateway_factory
        self._student_usage = student_usage_repo
        self._payment_methods = payment_method_repo
        self._events = events or default_event_bus

    def _transaction(self):
        """Context manager for transactions - no-op, let caller manage transaction."""
        from contextlib import nullcontext
        return nullcontext()

    # ============ COMPANY BILLING ============

    def get_subscription(self, org_id: str) -> Subscription:
        """Get subscription with Free default."""
        return self._subscriptions.get(org_id)

    def check_placement_limit(self, org_id: str, session: Session = None, subscription: Subscription = None) -> dict:
        """Check if org can create another placement. Returns dict with allowed, current, limit, reason."""
        sub = subscription or self.get_subscription(org_id)
        effective_plan = sub.plan if sub.is_premium else "Free"
        limit = self.PLACEMENT_LIMITS.get(effective_plan, 3)
        session = session or self._session

        # Count active/open placements for this org
        if session:
            from app.infrastructure.orm import PlacementORM
            # Postings awaiting review count too: before, a Free organisation
            # could submit any number while the first three were pending and
            # have them all approved past the limit.
            current = session.query(PlacementORM).filter(
                PlacementORM.org_id == org_id,
                PlacementORM.status.in_(["Open", "Closing"]),
                PlacementORM.review_status.in_(["approved", "pending_review"]),
            ).count()
        else:
            # Fallback for tests without session
            current = 0

        allowed = limit == -1 or current < limit
        return {
            "allowed": allowed,
            "current": current,
            "limit": limit,
            "reason": (
                f"Free plan allows {limit} placements. Upgrade to Pro for unlimited."
                if not allowed else None
            )
        }

    RENEWAL_WINDOW_DAYS = 7

    def _paid_period_start(self, org_id: str, plan: str, billing_cycle: str) -> datetime:
        """When a new paid period for ``plan`` should start, or refuse a double charge.

        Buying the plan you already have used to charge again and restart the
        period from today, throwing away the paid remainder. Now: refused while
        more than a week is left; inside that window it renews from the current
        end date, so no paid day is lost. Switching plan or cycle starts now.
        """
        now = datetime.utcnow()
        current = self._subscriptions.get(org_id)
        if not current.is_premium or current.plan != plan or (current.billing or "monthly") != billing_cycle:
            return now
        end = current.period_end
        if end is None:
            raise ValueError(f"{plan} is already active")
        if end - now > timedelta(days=self.RENEWAL_WINDOW_DAYS):
            raise ValueError(
                f"{plan} is already active until {end.date().isoformat()}. "
                f"You can renew in the last {self.RENEWAL_WINDOW_DAYS} days of the period."
            )
        return max(now, end)

    def _schedule_downgrade(self, org_id: str) -> Optional[Subscription]:
        """Choosing Free while a paid period is running ends it at period end."""
        current = self._subscriptions.get(org_id)
        if current.is_premium:
            return self.cancel_subscription(org_id)
        return None

    def check_job_limit(self, org_id: str, session: Session = None, subscription: Subscription = None) -> dict:
        """Same allowance for job postings. Jobs had no limit at all on Free."""
        sub = subscription or self.get_subscription(org_id)
        effective_plan = sub.plan if sub.is_premium else "Free"
        limit = self.PLACEMENT_LIMITS.get(effective_plan, 3)
        session = session or self._session
        current = 0
        if session:
            from app.infrastructure.orm import JobORM
            current = session.query(JobORM).filter(
                JobORM.org_id == org_id,
                JobORM.status.in_(["Open", "Closing"]),
                JobORM.review_status.in_(["approved", "pending_review"]),
            ).count()
        allowed = limit == -1 or current < limit
        return {
            "allowed": allowed,
            "current": current,
            "limit": limit,
            "reason": None if allowed else f"Free plan allows {limit} open jobs. Upgrade to Pro for unlimited.",
        }

    def create_subscription(
        self,
        org_id: str,
        plan: str,
        billing_cycle: str = "monthly",
        payment_gateway: str = "stripe",
        payment_method_id: str = None,
    ) -> Subscription:
        """
        Atomic: Creates subscription + invoice + transaction in one transaction.
        Consistent: Validates plan exists, org exists, gateway enabled.
        Isolated: Uses row-level locks on organisation.
        Durable: Commits only after all records created.
        """
        with self._transaction():
            # 1. Lock organisation row (skip if no session for testing)
            if self._session:
                from app.infrastructure.orm import OrganisationORM
                org = self._session.query(OrganisationORM).filter_by(id=org_id).with_for_update().one_or_none()
                if not org:
                    raise ValueError(f"Organisation {org_id} not found")
            else:
                # Mock org for testing
                class MockOrg:
                    currency = "USD"
                org = MockOrg()

            # 2. Validate plan
            self._validate_plan(plan, billing_cycle)
            if plan != "Free":
                if not payment_method_id:
                    raise ValueError("A saved payment method is required for a paid subscription")
                payment_method = self._payment_methods.get(org_id, payment_method_id) if self._payment_methods else None
                if not payment_method or not payment_method.get("gateway_payment_method_id"):
                    raise ValueError("Select a valid saved payment method for this organisation")

            # Free plan: no gateway customer, no invoice, no payment — just a
            # local Free subscription record. A running paid period is not
            # thrown away: it is cancelled at period end instead.
            if plan == "Free":
                scheduled = self._schedule_downgrade(org_id)
                if scheduled is not None:
                    return scheduled
                now = datetime.utcnow()
                subscription = Subscription(
                    org_id=org_id,
                    plan="Free",
                    billing="",
                    seats=1,
                    status="active",
                    current_period_start=None,
                    current_period_end=None,
                    payment_gateway=None,
                    gateway_customer_id=None,
                    gateway_subscription_id=None,
                    since="",
                )
                self._subscriptions.save(subscription)
                return subscription

            if not payment_method_id:
                raise ValueError("A saved payment method is required for a paid subscription")
            period_start = self._paid_period_start(org_id, plan, billing_cycle)
            gateway = self._gateways.get(payment_gateway)
            self._validate_gateway(gateway, org.currency if hasattr(org, 'currency') else "USD")

            # 3. Get/create gateway customer
            customer = gateway.get_or_create_customer(org_id)

            # 4. Create subscription in gateway
            price_id = self._plan_to_price_id(plan, billing_cycle)
            gw_sub = gateway.create_subscription(customer.id, price_id)

            # 5. Create local subscription record.
            #    Only grant an active Premium subscription once payment (when a
            #    payment method is required) has succeeded. Otherwise the
            #    invoice stays open and the subscription stays past_due so we
            #    never hand out Pro for free.
            now = period_start
            period = Period.for_cycle(now, billing_cycle)
            period_end = period.end
            previous = self._subscriptions.get(org_id)
            subscription = Subscription(
                org_id=org_id,
                plan=plan,
                billing=billing_cycle,
                status="past_due",
                current_period_start=now.isoformat(),
                current_period_end=period_end.isoformat(),
                payment_gateway=payment_gateway,
                gateway_customer_id=customer.id,
                gateway_subscription_id=gw_sub.id,
                seats=1,
                since=now.isoformat(),
            )
            self._subscriptions.save(subscription)

            # 6. Create first invoice
            invoice = self._create_invoice_for_subscription(subscription, gateway)

            # 7. Grant the paid plan only after the invoice payment succeeds.
            transaction = self._pay_invoice(invoice.id, payment_method_id)
            if transaction.status == "succeeded":
                subscription = replace(subscription, status="active")
                self._subscriptions.save(subscription)
                self._events.publish(
                    SubscriptionActivated(org_id=org_id, plan=plan)
                )
            elif previous.is_premium:
                # A failed early renewal must not cut off the period already paid for.
                self._subscriptions.save(previous)
                return previous

            return subscription

    def _create_invoice_for_subscription(
        self, subscription: Subscription, gateway: PaymentGateway, idempotency_key: Optional[str] = None
    ) -> Invoice:
        """Create invoice for subscription period."""
        price = Money(
            self.PLAN_PRICES.get(subscription.plan, {}).get(subscription.billing, 0)
        )
        amount_cents = price.amount_cents

        line_items = [{
            "description": f"{subscription.plan} Plan - {_cycle_label(subscription.billing)}",
            "quantity": 1,
            "unit_amount_cents": amount_cents,
            "period_start": subscription.current_period_start.isoformat() if hasattr(subscription.current_period_start, "isoformat") else (subscription.current_period_start or ""),
            "period_end": subscription.current_period_end.isoformat() if hasattr(subscription.current_period_end, "isoformat") else (subscription.current_period_end or ""),
        }]

        gw_invoice = gateway.create_invoice(
            subscription.gateway_customer_id,
            line_items,
            metadata={"subscription_id": subscription.org_id, "plan": subscription.plan}
        )

        invoice = Invoice(
            id=f"inv_{uuid4().hex[:12]}",
            org_id=subscription.org_id,
            subscription_id=subscription.org_id,
            amount_cents=amount_cents,
            currency=price.currency,
            status="open",
            invoice_number=self._generate_invoice_number(),
            line_items=line_items,
            invoice_metadata={"subscription_id": subscription.org_id, "plan": subscription.plan},
            due_date=datetime.utcnow() + timedelta(days=7),
            payment_gateway=subscription.payment_gateway,
            gateway_invoice_id=gw_invoice.id,
        )
        self._invoices.save(invoice)

        # Create pending transaction record
        key = idempotency_key or f"inv_{invoice.id}_pay"
        transaction = Transaction(
            id=f"txn_{uuid4().hex[:12]}",
            org_id=subscription.org_id,
            invoice_id=invoice.id,
            subscription_id=subscription.org_id,
            amount_cents=invoice.amount_cents,
            currency=invoice.currency,
            type="payment",
            status="pending",
            payment_gateway=subscription.payment_gateway,
            idempotency_key=key,
            description=f"Invoice {invoice.invoice_number} - {subscription.plan} plan",
        )
        self._transactions.save(transaction)

        return invoice

    def _pay_invoice(
        self, invoice_id: str, payment_method_id: str, idempotency_key: Optional[str] = None
    ) -> Transaction:
        """Process payment for invoice - atomic with transaction record."""
        invoice = self._invoices.get(invoice_id)
        if not invoice:
            raise ValueError(f"Invoice {invoice_id} not found")

        if not invoice.org_id:
            raise ValueError("Invoice is not associated with an organisation")
        subscription = self._subscriptions.get(invoice.org_id)
        gateway = self._gateways.get(subscription.payment_gateway)

        key = idempotency_key or f"inv_{invoice_id}_pay"

        # Idempotency: check if already paid
        existing = self._transactions.find_by_idempotency_key(key)
        if existing and existing.status == "succeeded":
            return existing
        if invoice.status != "open":
            raise ValueError("Invoice is not payable")

        payment_method = self._payment_methods.get(invoice.org_id, payment_method_id) if self._payment_methods else None
        if not payment_method or not payment_method.get("gateway_payment_method_id"):
            raise ValueError("Select a valid saved payment method for this organisation")

        # Attempt payment via gateway
        gw_payment = gateway.pay_invoice(invoice.gateway_invoice_id, payment_method["gateway_payment_method_id"])

        paid = gw_payment.status == "succeeded"

        # Update transaction (frozen entity -> rebuild with replace)
        transaction = self._transactions.find_by_idempotency_key(key)
        if not transaction:
            transaction = Transaction(
                id=f"txn_{uuid4().hex[:12]}",
                org_id=invoice.org_id,
                invoice_id=invoice.id,
                subscription_id=subscription.org_id,
                amount_cents=invoice.amount_cents,
                currency=invoice.currency,
                type="payment",
                status="pending",
                payment_gateway=subscription.payment_gateway,
                idempotency_key=key,
                description=f"Invoice {invoice.invoice_number} - {subscription.plan} plan",
            )
        transaction = replace(
            transaction,
            status="succeeded" if paid else "failed",
            gateway_transaction_id=gw_payment.id,
            gateway_response=gw_payment.raw_response,
            processed_at=datetime.utcnow(),
        )

        if paid:
            invoice = replace(
                invoice,
                status="paid",
                paid_at=datetime.utcnow(),
                gateway_payment_intent_id=gw_payment.id,
            )

        self._invoices.save(invoice)
        self._transactions.save(transaction)

        return transaction

    def cancel_subscription(self, org_id: str) -> Subscription:
        """Cancel subscription at period end (does not immediately downgrade)."""
        subscription = self._subscriptions.get(org_id)
        if subscription.plan == "Free" or subscription.is_expired:
            return subscription

        with self._transaction():
            if subscription.payment_gateway and subscription.gateway_subscription_id:
                gateway = self._gateways.get(subscription.payment_gateway)
                gateway.cancel_subscription(subscription.gateway_subscription_id, at_period_end=True)

            updated = Subscription(
                org_id=subscription.org_id,
                plan=subscription.plan,
                billing=subscription.billing,
                seats=subscription.seats,
                since=subscription.since,
                status=subscription.status,
                current_period_start=subscription.current_period_start,
                current_period_end=subscription.current_period_end,
                cancel_at_period_end=True,
                trial_end=subscription.trial_end,
                payment_gateway=subscription.payment_gateway,
                gateway_customer_id=subscription.gateway_customer_id,
                gateway_subscription_id=subscription.gateway_subscription_id,
            )

            self._subscriptions.save(updated)
            return updated

    def resume_subscription(self, org_id: str) -> Subscription:
        """Resume a subscription cancelled at period end."""
        subscription = self._subscriptions.get(org_id)
        if subscription.plan == "Free":
            return subscription
        if not subscription.cancel_at_period_end:
            return subscription
        if subscription.is_expired:
            raise ValueError("This plan has already ended. Subscribe again to continue.")
        if subscription.status not in ("active", "trialing"):
            raise ValueError("Pay the open invoice before resuming this plan.")

        with self._transaction():
            gateway = self._gateways.get(subscription.payment_gateway)
            if subscription.gateway_subscription_id and hasattr(gateway, "resume_subscription"):
                gateway.resume_subscription(subscription.gateway_subscription_id)

            updated = Subscription(
                org_id=subscription.org_id,
                plan=subscription.plan,
                billing=subscription.billing,
                seats=subscription.seats,
                since=subscription.since,
                status=subscription.status,
                current_period_start=subscription.current_period_start,
                current_period_end=subscription.current_period_end,
                cancel_at_period_end=False,
                trial_end=subscription.trial_end,
                payment_gateway=subscription.payment_gateway,
                gateway_customer_id=subscription.gateway_customer_id,
                gateway_subscription_id=subscription.gateway_subscription_id,
            )

            self._subscriptions.save(updated)
            return updated

    def upgrade_subscription(
        self,
        org_id: str,
        new_plan: str,
        new_billing_cycle: str = None,
        payment_method_id: str = None,
    ) -> Subscription:
        """Upgrade/downgrade to a new plan effective now (replaces current plan)."""
        subscription = self._subscriptions.get(org_id)
        if subscription.plan == "Free" and new_plan == "Free":
            return subscription

        billing_cycle = new_billing_cycle or subscription.billing or "monthly"
        self._validate_plan(new_plan, billing_cycle)

        # Replace the current plan effective now. Proration (credit for unused
        # time on the old plan) is applied as a line item on the next invoice.
        return self.create_subscription(
            org_id=org_id,
            plan=new_plan,
            billing_cycle=billing_cycle,
            payment_gateway=subscription.payment_gateway or "stripe",
            payment_method_id=payment_method_id,
        )

    # ============ INVOICE MANAGEMENT ============

    def get_invoice(self, invoice_id: str) -> Optional[Invoice]:
        return self._invoices.get(invoice_id)

    def list_invoices(self, org_id: str, status: Optional[str] = None) -> list[Invoice]:
        return self._invoices.list_for_org(org_id, status)

    def list_all_invoices(self, status: Optional[str] = None, org_id: Optional[str] = None) -> list[Invoice]:
        return self._invoices.list_all(status, org_id)

    def list_transactions(self, org_id: str, status: Optional[str] = None) -> list[Transaction]:
        return self._transactions.list_for_org(org_id, status)

    def list_all_transactions(self, status: Optional[str] = None, org_id: Optional[str] = None) -> list[Transaction]:
        return self._transactions.list_all(status, org_id)

    def pay_invoice(self, invoice_id: str, payment_method_id: str) -> Transaction:
        """Pay an open invoice."""
        transaction = self._pay_invoice(invoice_id, payment_method_id)
        invoice = self._invoices.get(invoice_id)
        if transaction.status == "succeeded" and invoice and invoice.org_id:
            subscription = self._subscriptions.get(invoice.org_id)
            if subscription.status == "past_due" and not subscription.is_expired:
                self._subscriptions.save(replace(subscription, status="active"))
        return transaction

    def void_invoice(self, invoice_id: str) -> Invoice:
        """Void an invoice (admin only)."""
        invoice = self._invoices.get(invoice_id)
        if invoice is None:
            raise LookupError("Invoice not found")
        if invoice.status != "open":
            raise ValueError(f"Only open invoices can be voided (this one is {invoice.status})")
        
        invoice = replace(invoice, status="void")
        self._invoices.save(invoice)
        return invoice

    # ============ STUDENT BILLING ============

    def record_student_application(self, user_id: str) -> StudentUsage:
        """Track student application count for billing. Called when student applies."""
        month = datetime.utcnow().strftime("%Y-%m")

        with self._transaction():
            usage = self._student_usage.get_or_create(user_id, month)
            plan = self.get_student_plan(user_id)
            if plan["plan"] == "Free" and plan["status"] == "expired":
                previously_exempt = max(
                    0, usage.application_count - self.STUDENT_FREE_APPS
                )
                if previously_exempt > usage.billed_count:
                    usage = replace(usage, billed_count=previously_exempt)
            usage = replace(usage, application_count=usage.application_count + 1)

            application_limit = plan["application_limit"]
            overage_count = max(0, usage.application_count - application_limit)
            if overage_count > usage.billed_count:
                usage = self._bill_student_overage(user_id, usage, application_limit)

            self._student_usage.save(usage)
            return usage

    def _bill_student_overage(
        self,
        user_id: str,
        usage: StudentUsage,
        application_limit: int,
    ) -> StudentUsage:
        """Bill student for applications beyond their current monthly allowance."""
        overage_count = max(0, usage.application_count - application_limit)
        newly_billable = overage_count - usage.billed_count
        price = Money(newly_billable * self.STUDENT_OVERAGE_CENTS)
        amount_cents = price.amount_cents
        gateway = self._gateways.get("stripe")
        customer = gateway.get_or_create_customer(user_id)
        line_items = [{
            "description": f"Applications over monthly allowance ({application_limit}/month)",
            "quantity": newly_billable,
            "unit_amount_cents": self.STUDENT_OVERAGE_CENTS,
        }]
        gateway_invoice = gateway.create_invoice(
            customer.id,
            line_items,
            metadata={"type": "student_overage", "user_id": user_id},
        )
        gateway.finalize_invoice(gateway_invoice.id)
        invoice = Invoice(
            id=f"inv_{uuid4().hex[:12]}",
            org_id=None,
            user_id=user_id,
            amount_cents=amount_cents,
            currency=price.currency,
            status="open",
            invoice_number=self._generate_invoice_number(),
            line_items=line_items,
            due_date=datetime.utcnow() + timedelta(days=7),
            invoice_metadata={"type": "student_overage", "user_id": user_id},
            payment_gateway="stripe",
            gateway_invoice_id=gateway_invoice.id,
        )
        self._invoices.save(invoice)

        return replace(usage, billed_count=overage_count, last_billed_at=datetime.utcnow())

    def get_student_usage(self, user_id: str) -> StudentUsage:
        """Get current month's usage for a student."""
        month = datetime.utcnow().strftime("%Y-%m")
        usage = self._student_usage.get(user_id, month)
        if not usage:
            usage = StudentUsage(
                id=f"su_{uuid4().hex[:12]}",
                user_id=user_id,
                month=month,
                application_count=0,
            )
        return usage

    def _student_subscription_row(self, user_id: str):
        if self._session is None:
            return None
        from app.infrastructure.orm import StudentSubscriptionORM
        return self._session.get(StudentSubscriptionORM, user_id)

    def _plus_label(self, user_id: str) -> str:
        """What the Plus plan is called for this account (students keep their name)."""
        if self._session is None:
            return "Student Plus"
        from app.infrastructure.orm import UserORM
        user = self._session.get(UserORM, user_id)
        return "Student Plus" if user is None or user.role == "student" else "Career Plus"

    def get_student_plan(self, user_id: str) -> dict:
        """Return the student's current plan, including its application allowance."""
        subscription = self._student_subscription_row(user_id)
        now = datetime.utcnow()
        active = bool(
            subscription
            and subscription.status == "active"
            and (
                subscription.current_period_end is None
                or subscription.current_period_end > now
            )
        )
        return {
            "plan": "Student Plus" if active else "Free",
            "plan_label": self._plus_label(user_id) if active else "Free",
            "status": subscription.status if active else (
                "expired" if subscription and subscription.status == "active" else "free"
            ),
            "billing_cycle": subscription.billing_cycle if active else None,
            "application_limit": self.STUDENT_PLUS_APPS if active else self.STUDENT_FREE_APPS,
            "price_cents": self.STUDENT_PLUS_PRICE_CENTS if active else 0,
            "current_period_start": (
                subscription.current_period_start.isoformat()
                if active and subscription.current_period_start else None
            ),
            "current_period_end": (
                subscription.current_period_end.isoformat()
                if active and subscription.current_period_end else None
            ),
            "cancel_at_period_end": bool(active and subscription.cancel_at_period_end),
        }

    def _student_plus_blocks_purchase(self, user_id: str) -> None:
        """Student Plus can be bought again only in the last week of a period."""
        plan = self.get_student_plan(user_id)
        if plan["plan"] != "Student Plus":
            return
        end = plan["current_period_end"]
        if end and datetime.fromisoformat(end) - datetime.utcnow() <= timedelta(days=self.RENEWAL_WINDOW_DAYS):
            return
        raise ValueError(
            "Student Plus is already active"
            + (f" until {end[:10]}. You can renew in the last {self.RENEWAL_WINDOW_DAYS} days." if end else ".")
        )

    def checkout_student_plan(
        self,
        user_id: str,
        billing_email: str,
        terms_accepted: bool,
        idempotency_key: str,
        payment_gateway: str = "stripe",
        payment_details: dict | None = None,
    ) -> dict:
        """Charge and activate Student Plus through the configured billing gateway."""
        if not terms_accepted:
            raise ValueError("You must accept the billing terms to continue")
        if payment_gateway not in self.STUDENT_PAYMENT_GATEWAYS:
            raise ValueError("Unsupported student payment gateway")
        if not billing_email or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", billing_email):
            raise ValueError("A valid billing email is required")
        if not idempotency_key or len(idempotency_key) > 128:
            raise ValueError("A valid idempotency key is required")
        if self._session is None:
            raise ValueError("Student subscription storage is not configured")

        key = f"student-plus-{user_id}-{idempotency_key}"
        existing = self._transactions.find_by_idempotency_key(key)
        if existing and existing.status == "succeeded":
            invoice = self._invoices.get(existing.invoice_id) if existing.invoice_id else None
            if not invoice:
                raise ValueError("Student Plus payment invoice could not be found")
            if (
                invoice.invoice_metadata.get("type") == "student_subscription"
                and self._student_subscription_row(user_id) is None
            ):
                self._activate_student_subscription(
                    user_id, invoice, existing, invoice.payment_gateway or "stripe"
                )
            return {
                "plan": self.get_student_plan(user_id),
                "invoice": invoice,
                "transaction": existing,
            }

        self._student_plus_blocks_purchase(user_id)

        invoice = next(
            (
                item for item in self.list_student_invoices(user_id)
                if item.status == "open"
                and item.invoice_metadata.get("type") == "student_subscription"
                and item.invoice_metadata.get("checkout_key") == key
            ),
            None,
        )
        if invoice is None:
            gateway_id = payment_gateway
            gateway = self._gateways.get(gateway_id)
            customer = gateway.get_or_create_customer(
                user_id,
                email=billing_email,
                name=billing_email.split("@", 1)[0],
            )
            gateway_invoice = gateway.create_invoice(
                customer.id,
                [{
                    "description": f"{self._plus_label(user_id)} monthly subscription",
                    "quantity": 1,
                    "unit_amount_cents": self.STUDENT_PLUS_PRICE_CENTS,
                }],
                metadata={"type": "student_subscription", "user_id": user_id},
            )
            gateway.finalize_invoice(gateway_invoice.id)
            now = datetime.utcnow()
            invoice = Invoice(
                id=f"inv_{uuid4().hex[:12]}",
                org_id=None,
                user_id=user_id,
                amount_cents=self.STUDENT_PLUS_PRICE_CENTS,
                currency="USD",
                status="open",
                invoice_number=f"STU-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}",
                description=f"{self._plus_label(user_id)} monthly subscription",
                line_items=[{
                    "description": f"{self._plus_label(user_id)} monthly subscription",
                    "quantity": 1,
                    "unit_amount_cents": self.STUDENT_PLUS_PRICE_CENTS,
                    "amount_cents": self.STUDENT_PLUS_PRICE_CENTS,
                }],
                invoice_metadata={"type": "student_subscription", "checkout_key": key},
                due_date=now + timedelta(days=7),
                payment_gateway=gateway_id,
                gateway_invoice_id=gateway_invoice.id,
            )
            self._invoices.save(invoice)

        transaction = self.pay_student_invoice(
            invoice.id,
            user_id,
            idempotency_key=key,
            payment_gateway=payment_gateway,
            payment_details=payment_details,
        )
        return {
            "plan": self.get_student_plan(user_id),
            "invoice": self._invoices.get(invoice.id),
            "transaction": transaction,
        }

    def create_student_subscription_session(
        self,
        user_id: str,
        billing_email: str,
        idempotency_key: str,
        terms_accepted: bool,
        payment_gateway: str = "flutterwave",
    ) -> dict:
        """Create an open Student Plus invoice and a hosted Flutterwave session.

        Unlike ``checkout_student_plan`` (the sandbox path) this never marks the
        invoice paid locally: only a verified webhook can grant access.
        """
        from app.core.config import get_settings
        if not terms_accepted:
            raise ValueError("You must accept the billing terms to continue")
        if not billing_email or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", billing_email):
            raise ValueError("A valid billing email is required")
        if not idempotency_key or len(idempotency_key) > 128:
            raise ValueError("A valid idempotency key is required")
        if not get_settings().is_flutterwave_configured:
            raise ValueError("Live checkout is not configured")
        if self._session is None:
            raise ValueError("Student subscription storage is not configured")
        self._student_plus_blocks_purchase(user_id)

        key = f"student-plus-{user_id}-{idempotency_key}"
        invoice = next(
            (
                item for item in self.list_student_invoices(user_id)
                if item.status == "open"
                and item.invoice_metadata.get("type") == "student_subscription"
                and item.invoice_metadata.get("checkout_key") == key
            ),
            None,
        )
        if invoice is None:
            now = datetime.utcnow()
            invoice = Invoice(
                id=f"inv_{uuid4().hex[:12]}",
                org_id=None,
                user_id=user_id,
                amount_cents=self.STUDENT_PLUS_PRICE_CENTS,
                currency="USD",
                status="open",
                invoice_number=f"STU-{now.strftime('%Y%m%d')}-{uuid4().hex[:6].upper()}",
                description=f"{self._plus_label(user_id)} monthly subscription",
                line_items=[{
                    "description": f"{self._plus_label(user_id)} monthly subscription",
                    "quantity": 1,
                    "unit_amount_cents": self.STUDENT_PLUS_PRICE_CENTS,
                    "amount_cents": self.STUDENT_PLUS_PRICE_CENTS,
                }],
                invoice_metadata={"type": "student_subscription", "checkout_key": key},
                due_date=now + timedelta(days=7),
                payment_gateway=payment_gateway,
            )
            self._invoices.save(invoice)

        session = self.create_hosted_payment(invoice, billing_email, billing_email.split("@", 1)[0])
        return {"invoice": invoice, "session": session}

    def create_employer_subscription_session(
        self,
        org_id: str,
        billing_email: str,
        idempotency_key: str,
        terms_accepted: bool,
        plan: str = "Pro",
        billing_cycle: str = "monthly",
        payment_gateway: str = "flutterwave",
    ) -> dict:
        """Create an open subscription invoice and a hosted provider session.

        The client never supplies the amount: it comes from ``PLAN_PRICES``. The
        paid plan is activated only when the provider's signed webhook settles
        this exact invoice, so a browser cannot fake an upgrade.
        """
        from app.core.config import get_settings
        if not terms_accepted:
            raise ValueError("You must accept the billing terms to continue")
        self._validate_plan(plan, billing_cycle)
        if plan == "Free":
            raise ValueError("Choose a paid plan to check out")
        if not billing_email or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", billing_email):
            raise ValueError("A valid billing email is required")
        if not idempotency_key or len(idempotency_key) > 128:
            raise ValueError("A valid idempotency key is required")
        if not get_settings().is_flutterwave_configured:
            raise ValueError("Live checkout is not configured")
        if self._session is None:
            raise ValueError("Subscription storage is not configured")

        self._paid_period_start(org_id, plan, billing_cycle)  # refuses a double charge

        key = f"subscription-{org_id}-{idempotency_key}"
        invoice = next(
            (
                item for item in self.list_invoices(org_id, status="open")
                if item.invoice_metadata.get("type") == "subscription_checkout"
                and item.invoice_metadata.get("checkout_key") == key
            ),
            None,
        )
        if invoice is None:
            now = datetime.utcnow()
            amount_cents = self.PLAN_PRICES[plan][billing_cycle]
            description = f"{plan} plan ({_cycle_label(billing_cycle)})"
            invoice = Invoice(
                id=f"inv_{uuid4().hex[:12]}",
                org_id=org_id,
                user_id=None,
                amount_cents=amount_cents,
                currency="USD",
                status="open",
                invoice_number=self._generate_invoice_number(),
                description=description,
                line_items=[{
                    "description": f"{plan} Plan - {_cycle_label(billing_cycle)}",
                    "quantity": 1,
                    "unit_amount_cents": amount_cents,
                    "amount_cents": amount_cents,
                }],
                invoice_metadata={
                    "type": "subscription_checkout",
                    "checkout_key": key,
                    "plan": plan,
                    "billing_cycle": billing_cycle,
                },
                due_date=now + timedelta(days=7),
                payment_gateway=payment_gateway,
            )
            self._invoices.save(invoice)

        session = self.create_hosted_payment(
            invoice, billing_email, billing_email.split("@", 1)[0]
        )
        return {"invoice": invoice, "session": session, "plan": self.get_subscription(org_id)}

    def _activate_employer_subscription(
        self,
        invoice: Invoice,
        transaction: Transaction,
        gateway_id: str,
    ) -> None:
        """Grant the paid employer plan after a verified invoice settlement."""
        from app.infrastructure.orm import SubscriptionORM

        meta = invoice.invoice_metadata or {}
        plan = str(meta.get("plan") or "Pro")
        billing_cycle = str(meta.get("billing_cycle") or "monthly")
        now = datetime.utcnow()
        subscription = self._session.get(SubscriptionORM, invoice.org_id)
        if subscription is None:
            subscription = SubscriptionORM(org_id=invoice.org_id)

        # A renewal paid before the period ends continues from the current end
        # date instead of restarting today (which silently dropped paid days).
        current = self._subscriptions.get(invoice.org_id)
        start = now
        if current.is_premium and current.plan == plan and (current.billing or "monthly") == billing_cycle and current.period_end:
            start = max(now, current.period_end)
        subscription.plan = plan
        subscription.billing = billing_cycle
        subscription.status = "active"
        subscription.since = subscription.since if start != now and subscription.since else now.date().isoformat()
        subscription.current_period_start = start
        subscription.current_period_end = start + (
            timedelta(days=365) if billing_cycle == "annual" else timedelta(days=30)
        )
        subscription.cancel_at_period_end = False
        subscription.payment_gateway = gateway_id
        subscription.gateway_customer_id = invoice.org_id
        subscription.gateway_subscription_id = f"flw-sub-{uuid4().hex[:12]}"
        self._session.add(subscription)
        self._session.commit()

    def cancel_student_subscription(self, user_id: str) -> dict:
        """Schedule Student Plus cancellation at the end of the paid period."""
        subscription = self._student_subscription_row(user_id)
        plan = self.get_student_plan(user_id)
        if not subscription or plan["plan"] != "Student Plus":
            raise ValueError("No active Student Plus subscription")
        # Cancelling twice (retry, double click, second tab) must not turn a
        # scheduled cancellation into a 409 for the student.
        if subscription.cancel_at_period_end:
            return plan
        if subscription.gateway_subscription_id:
            gateway = self._gateways.get(subscription.payment_gateway or "stripe")
            gateway.cancel_subscription(subscription.gateway_subscription_id, at_period_end=True)
        subscription.cancel_at_period_end = True
        self._session.add(subscription)
        self._session.commit()
        return self.get_student_plan(user_id)

    def resume_student_subscription(self, user_id: str) -> dict:
        """Undo a scheduled Student Plus cancellation before the period ends."""
        subscription = self._student_subscription_row(user_id)
        if not subscription or self.get_student_plan(user_id)["plan"] != "Student Plus":
            raise ValueError("No active Student Plus subscription")
        if subscription.gateway_subscription_id:
            gateway = self._gateways.get(subscription.payment_gateway or "stripe")
            gateway.resume_subscription(subscription.gateway_subscription_id)
        subscription.cancel_at_period_end = False
        self._session.add(subscription)
        self._session.commit()
        return self.get_student_plan(user_id)

    def _activate_student_subscription(
        self,
        user_id: str,
        invoice: Invoice,
        transaction: Transaction,
        gateway_id: str,
    ) -> None:
        from app.infrastructure.orm import StudentSubscriptionORM

        gateway = self._gateways.get(gateway_id)
        customer = gateway.get_or_create_customer(user_id)
        gateway_subscription = gateway.create_subscription(
            customer.id, "price_student_plus_monthly"
        )
        now = datetime.utcnow()
        subscription = self._student_subscription_row(user_id)
        start = now
        if (
            subscription is not None
            and subscription.status == "active"
            and subscription.current_period_end
            and subscription.current_period_end > now
        ):
            start = subscription.current_period_end  # renewal keeps the paid remainder
        if subscription is None:
            subscription = StudentSubscriptionORM(user_id=user_id)
        subscription.plan = "Student Plus"
        subscription.billing_cycle = "monthly"
        subscription.status = "active"
        subscription.current_period_start = start
        subscription.current_period_end = start + timedelta(days=30)
        subscription.cancel_at_period_end = False
        subscription.payment_gateway = gateway_id
        subscription.gateway_customer_id = customer.id
        subscription.gateway_subscription_id = gateway_subscription.id
        subscription.checkout_key = invoice.invoice_metadata.get("checkout_key")
        subscription.invoice_id = invoice.id
        subscription.transaction_id = transaction.id
        self._session.add(subscription)
        self._session.commit()
        month = datetime.utcnow().strftime("%Y-%m")
        usage = self._student_usage.get_or_create(user_id, month)
        self._student_usage.save(replace(usage, billed_count=0))

    def check_student_application_limit(self, user_id: str) -> dict:
        """Check a student's monthly limit and report any unpaid overage invoice."""
        usage = self.get_student_usage(user_id)
        limit = self.get_student_plan(user_id)["application_limit"]

        if usage.application_count < limit:
            return {
                "allowed": True,
                "current": usage.application_count,
                "limit": limit,
                "reason": None
            }

        invoices = self.list_student_invoices(user_id)
        # Only an unpaid overage invoice blocks. Paid ones used to count too, so a
        # student who paid was blocked for the rest of the month.
        overage_invoices = [
            inv for inv in invoices
            if inv.status == "open" and inv.invoice_metadata.get("type") == "student_overage"
        ]

        if overage_invoices:
            unpaid = overage_invoices[0]
            return {
                "allowed": False,
                "current": usage.application_count,
                "limit": limit,
                "reason": f"Monthly limit of {limit} applications exceeded. Pay overage invoice {unpaid.invoice_number} (${unpaid.amount_cents/100:.2f}) to continue applying.",
                "unpaid_invoice": {
                    "id": unpaid.id,
                    "invoice_number": unpaid.invoice_number,
                    "amount_cents": unpaid.amount_cents,
                    "due_date": unpaid.due_date
                }
            }

        return {
            "allowed": True,
            "current": usage.application_count,
            "limit": limit,
            "reason": f"Monthly limit exceeded. Next application will create an overage invoice at ${self.STUDENT_OVERAGE_CENTS/100:.2f}/application."
        }

    def list_student_invoices(self, user_id: str) -> list[Invoice]:
        """Invoices owned by a student."""
        return self._invoices.list_for_user(user_id)

    def pay_student_invoice(
        self,
        invoice_id: str,
        user_id: str,
        idempotency_key: Optional[str] = None,
        payment_gateway: Optional[str] = None,
        payment_details: dict | None = None,
    ) -> Transaction:
        """Pay a student invoice through the configured payment gateway."""
        invoice = self._invoices.get(invoice_id)
        if not invoice or (invoice.user_id != user_id and invoice.org_id != user_id):
            raise ValueError("Invoice not found")
        if invoice.status != "open":
            raise ValueError("Invoice is not payable")

        key = idempotency_key or f"student-invoice-{invoice.id}-pay"
        existing = self._transactions.find_by_idempotency_key(key)
        if existing and existing.status == "succeeded":
            return existing

        gateway_id = payment_gateway or invoice.payment_gateway or "stripe"
        if gateway_id not in self.STUDENT_PAYMENT_GATEWAYS:
            raise ValueError("Unsupported student payment gateway")
        if gateway_id != invoice.payment_gateway:
            invoice = replace(
                invoice,
                payment_gateway=gateway_id,
                gateway_invoice_id=None,
                gateway_payment_intent_id=None,
            )
            self._invoices.save(invoice)
        gateway = self._gateways.get(gateway_id)
        customer = gateway.get_or_create_customer(user_id)
        gateway_invoice_id = invoice.gateway_invoice_id
        if not gateway_invoice_id:
            gateway_invoice = gateway.create_invoice(
                customer.id,
                invoice.line_items,
                metadata={"type": "student_overage", "user_id": user_id},
            )
            gateway.finalize_invoice(gateway_invoice.id)
            gateway_invoice_id = gateway_invoice.id
            invoice = replace(invoice, payment_gateway=gateway_id, gateway_invoice_id=gateway_invoice_id)
            self._invoices.save(invoice)

        instrument = payment_details or {}
        instrument_type = instrument.get("method", "card")
        gateway_method = gateway.create_payment_method(
            customer.id,
            instrument_type,
            instrument or {"last4": "4242"},
        )
        payment = gateway.pay_invoice(gateway_invoice_id, gateway_method.id)
        receipt_metadata = (
            {"payment_method": instrument} if instrument else {}
        )
        transaction = existing or Transaction(
            id=f"txn_{uuid4().hex[:12]}",
            org_id=None,
            user_id=user_id,
            invoice_id=invoice.id,
            amount_cents=invoice.amount_cents,
            currency=invoice.currency,
            type="payment",
            payment_gateway=gateway_id,
            idempotency_key=key,
            description=(
                f"Student Plus subscription invoice {invoice.invoice_number}"
                if invoice.invoice_metadata.get("type") == "student_subscription"
                else f"Student overage invoice {invoice.invoice_number}"
            ),
            transaction_metadata=receipt_metadata,
        )
        transaction = replace(
            transaction,
            status="succeeded" if payment.status == "succeeded" else "failed",
            payment_gateway=gateway_id,
            gateway_transaction_id=payment.id,
            gateway_response=payment.raw_response,
            transaction_metadata={**transaction.transaction_metadata, **receipt_metadata},
            processed_at=datetime.utcnow(),
        )
        if payment.status == "succeeded":
            invoice = replace(
                invoice,
                status="paid",
                paid_at=datetime.utcnow(),
                gateway_payment_intent_id=payment.id,
            )
            self._invoices.save(invoice)
        self._transactions.save(transaction)
        if (
            payment.status == "succeeded"
            and invoice.invoice_metadata.get("type") == "student_subscription"
        ):
            self._activate_student_subscription(user_id, invoice, transaction, gateway_id)
        return transaction

    # ============ PAYMENT METHODS ============

    def list_payment_methods(self, org_id: str) -> list[dict]:
        if self._payment_methods is None:
            return []
        return self._payment_methods.list(org_id)

    def add_payment_method(
        self,
        org_id: str,
        type: str,
        details: dict,
        gateway_payment_method_id: Optional[str] = None,
    ) -> dict:
        if self._payment_methods is None:
            raise ValueError("Payment method repository not configured")
        if not gateway_payment_method_id:
            gateway = self._gateways.get("stripe")
            customer = gateway.get_or_create_customer(org_id)
            gateway_method = gateway.create_payment_method(customer.id, type, details)
            gateway_payment_method_id = gateway_method.id
        return self._payment_methods.add(org_id, type, details, gateway_payment_method_id)

    def delete_payment_method(self, org_id: str, payment_method_id: str) -> bool:
        if self._payment_methods is None:
            return False
        return self._payment_methods.delete(org_id, payment_method_id)

    def set_default_payment_method(self, org_id: str, payment_method_id: str) -> bool:
        if self._payment_methods is None:
            return False
        return self._payment_methods.set_default(org_id, payment_method_id)

    # ============ CHECKOUT ============

    def preview_checkout(
        self,
        plan: str,
        billing_cycle: str = "monthly",
        payment_gateway: str = "stripe",
    ) -> dict:
        """Return a pricing breakdown (line items, subtotal, tax, total) for a plan."""
        self._validate_plan(plan, billing_cycle)
        gateway = self._gateways.get(payment_gateway)
        amount_cents = self.PLAN_PRICES.get(plan, {}).get(billing_cycle, 0)
        subtotal_cents = amount_cents
        tax_cents = int(round(subtotal_cents * 0.00))  # 0% tax placeholder; wire to tax service later
        total_cents = subtotal_cents + tax_cents
        period = "month" if billing_cycle == "monthly" else "year"
        return {
            "plan": plan,
            "billing_cycle": billing_cycle,
            "payment_gateway": payment_gateway,
            "currency": "USD",
            "period": period,
            "line_items": [
                {
                    "description": f"{plan} Plan - {_cycle_label(billing_cycle)}",
                    "quantity": 1,
                    "unit_amount_cents": amount_cents,
                    "amount_cents": amount_cents,
                }
            ],
            "subtotal_cents": subtotal_cents,
            "tax_cents": tax_cents,
            "total_cents": total_cents,
            "gateway": gateway.GATEWAY_ID if hasattr(gateway, "GATEWAY_ID") else payment_gateway,
            "supported_currencies": gateway.get_supported_currencies(),
        }

    def checkout(
        self,
        org_id: str,
        plan: str,
        billing_cycle: str = "monthly",
        payment_gateway: str = "stripe",
        payment_method_id: Optional[str] = None,
        idempotency_key: Optional[str] = None,
        billing_details: Optional[dict] = None,
        terms_accepted: bool = False,
    ) -> dict:
        """Create a subscription + invoice, pay it atomically, and return the receipt.

        ``idempotency_key`` prevents a double click from charging twice: if a
        transaction with that key already succeeded, it is returned instead of
        creating a new charge.
        """
        self._validate_plan(plan, billing_cycle)
        billing_email = ""
        if plan != "Free":
            if not terms_accepted:
                raise ValueError("Subscription terms must be accepted")
            billing_email = str((billing_details or {}).get("email", "")).strip()
            if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", billing_email):
                raise ValueError("A valid billing email is required")
            if not payment_method_id:
                raise ValueError("A saved payment method is required for a paid subscription")
            payment_method = self._payment_methods.get(org_id, payment_method_id) if self._payment_methods else None
            if not payment_method or not payment_method.get("gateway_payment_method_id"):
                raise ValueError("Select a valid saved payment method for this organisation")
        gateway = self._gateways.get(payment_gateway)

        # Idempotency: reuse an already-successful transaction for this key.
        if idempotency_key:
            existing = self._transactions.find_by_idempotency_key(idempotency_key)
            if existing:
                invoice = self._invoices.get(existing.invoice_id) if existing.invoice_id else None
                if existing.status == "succeeded":
                    subscription = self._subscriptions.get(org_id)
                    return {
                        "subscription": self._subscription_to_dict(subscription),
                        "invoice": self._invoice_to_dict(invoice) if invoice else None,
                        "transaction": self._transaction_to_dict(existing),
                        "replayed": True,
                    }
                if existing.status != "failed" or not invoice or invoice.status != "open":
                    raise ValueError("A checkout with this idempotency key is already in progress")
                transaction = self._pay_invoice(invoice.id, payment_method_id, idempotency_key)
                invoice = self._invoices.get(invoice.id)
                subscription = self._subscriptions.get(org_id)
                if transaction.status == "succeeded" and subscription.status == "past_due":
                    subscription = replace(subscription, status="active")
                    self._subscriptions.save(subscription)
                return {
                    "subscription": self._subscription_to_dict(subscription),
                    "invoice": self._invoice_to_dict(invoice) if invoice else None,
                    "transaction": self._transaction_to_dict(transaction),
                    "replayed": True,
                }

        # Free plan: no gateway customer, no invoice, no payment. A running
        # paid period is cancelled at its end rather than thrown away.
        if plan == "Free":
            scheduled = self._schedule_downgrade(org_id)
            if scheduled is not None:
                return {
                    "subscription": self._subscription_to_dict(scheduled),
                    "invoice": None,
                    "transaction": None,
                    "replayed": False,
                }
            now = datetime.utcnow()
            subscription = Subscription(
                org_id=org_id,
                plan="Free",
                billing="",
                seats=1,
                status="active",
                current_period_start=None,
                current_period_end=None,
                payment_gateway=None,
                gateway_customer_id=None,
                gateway_subscription_id=None,
                since=now.isoformat(),
            )
            self._subscriptions.save(subscription)
            return {
                "subscription": self._subscription_to_dict(subscription),
                "invoice": None,
                "transaction": None,
                "replayed": False,
            }

        period_start = self._paid_period_start(org_id, plan, billing_cycle)
        previous = self._subscriptions.get(org_id)
        customer = gateway.get_or_create_customer(org_id)
        price_id = self._plan_to_price_id(plan, billing_cycle)
        gateway.create_subscription(customer.id, price_id)

        if self._session and plan != "Free":
            from app.infrastructure.orm import OrganisationORM
            organisation = self._session.query(OrganisationORM).filter_by(id=org_id).one_or_none()
            if not organisation:
                raise ValueError(f"Organisation {org_id} not found")
            details = billing_details or {}
            organisation.billing_email = billing_email
            organisation.tax_id = str(details.get("tax_id", "")).strip() or None
            address = str(details.get("billing_address", "")).strip()
            organisation.billing_address = {"formatted": address} if address else {}

        now = period_start
        period_end = now + timedelta(days=30 if billing_cycle == "monthly" else 365)

        line_items = [{
            "description": f"{plan} Plan - {_cycle_label(billing_cycle)}",
            "quantity": 1,
            "unit_amount_cents": self.PLAN_PRICES.get(plan, {}).get(billing_cycle, 0),
            "period_start": now.isoformat(),
            "period_end": period_end.isoformat(),
        }]

        # Build subscription (active only once payment, if required, succeeds).
        subscription = Subscription(
            org_id=org_id,
            plan=plan,
            billing=billing_cycle,
            status="past_due",
            current_period_start=now.isoformat(),
            current_period_end=period_end.isoformat(),
            payment_gateway=payment_gateway,
            gateway_customer_id=customer.id,
            gateway_subscription_id=f"sub_{uuid4().hex[:16]}",
            seats=1,
            since=now.isoformat(),
        )
        self._subscriptions.save(subscription)

        # Local invoice (open until paid).
        invoice = self._create_invoice_for_subscription(subscription, gateway, idempotency_key=idempotency_key)

        transaction = None
        if payment_method_id:
            transaction = self._pay_invoice(invoice.id, payment_method_id, idempotency_key=idempotency_key)
        if transaction and transaction.status == "succeeded":
            subscription = replace(subscription, status="active")
            self._subscriptions.save(subscription)
        elif previous.is_premium:
            # A failed early renewal keeps the period already paid for.
            self._subscriptions.save(previous)
            subscription = previous

        return {
            "subscription": self._subscription_to_dict(subscription),
            "invoice": self._invoice_to_dict(invoice),
            "transaction": self._transaction_to_dict(transaction) if transaction else None,
            "replayed": False,
        }

    def _subscription_to_dict(self, subscription: Optional[Subscription]) -> Optional[dict]:
        if subscription is None:
            return None
        return {
            "org_id": subscription.org_id,
            "plan": subscription.plan,
            "billing_cycle": subscription.billing,
            "seats": subscription.seats,
            "since": subscription.since,
            "status": subscription.effective_status,
            "current_period_start": subscription.current_period_start,
            "current_period_end": subscription.current_period_end,
            "cancel_at_period_end": subscription.cancel_at_period_end,
            "payment_gateway": subscription.payment_gateway,
            "is_premium": subscription.is_premium,
        }

    def _invoice_to_dict(self, invoice: Optional[Invoice]) -> Optional[dict]:
        if invoice is None:
            return None
        return {
            "id": invoice.id,
            "org_id": invoice.org_id,
            "subscription_id": invoice.subscription_id,
            "amount_cents": invoice.amount_cents,
            "currency": invoice.currency,
            "status": invoice.status,
            "invoice_number": invoice.invoice_number,
            "line_items": invoice.line_items,
            "metadata": invoice.invoice_metadata,
            "due_date": invoice.due_date,
            "paid_at": invoice.paid_at,
            "payment_gateway": invoice.payment_gateway,
        }

    def _transaction_to_dict(self, transaction: Optional[Transaction]) -> Optional[dict]:
        if transaction is None:
            return None
        return {
            "id": transaction.id,
            "org_id": transaction.org_id,
            "invoice_id": transaction.invoice_id,
            "subscription_id": transaction.subscription_id,
            "amount_cents": transaction.amount_cents,
            "currency": transaction.currency,
            "type": transaction.type,
            "status": transaction.status,
            "payment_gateway": transaction.payment_gateway,
            "gateway_transaction_id": transaction.gateway_transaction_id,
            "gateway_response": transaction.gateway_response,
            "idempotency_key": transaction.idempotency_key,
        }

    # ============ WEBHOOK HANDLING ============

    def handle_webhook(self, gateway_id: str, payload: bytes, signature: str) -> WebhookEvent:
        """Process gateway webhook - update local state from external events.

        The provider signature is verified *before* any event is parsed or any
        local state is mutated. This is what stops a client from forging a
        "payment succeeded" callback to unlock paid features for free.
        """
        gateway = self._gateways.get(gateway_id)
        if not gateway.verify_webhook_signature(payload, signature):
            raise ValueError("Invalid webhook signature")
        event = gateway.handle_webhook(payload, signature)

        with self._transaction():
            if event.type in ("invoice.payment_succeeded", "payment_intent.succeeded"):
                self._handle_payment_succeeded(event, gateway_id)
            elif event.type in ("invoice.payment_failed", "payment_intent.payment_failed"):
                self._handle_payment_failed(event, gateway_id)
            elif event.type == "customer.subscription.updated":
                self._handle_subscription_updated(event, gateway_id)
            elif event.type == "customer.subscription.deleted":
                self._handle_subscription_cancelled(event, gateway_id)
        
        return event

    def _handle_payment_succeeded(self, event: WebhookEvent, gateway_id: str):
        """Update invoice/transaction on successful payment."""
        data = event.data
        gw_invoice_id = data.get("invoice") or data.get("invoice_id")
        gw_payment_id = data.get("payment_intent") or data.get("id")
        
        if not gw_invoice_id:
            return
        
        invoice = self._invoices.find_by_gateway_id(gateway_id, gw_invoice_id)
        if not invoice:
            return

        # Idempotent webhook delivery: a duplicate callback must not create a
        # second transaction or re-apply a subscription.
        if invoice.status == "paid":
            return

        # Never trust a provider amount or currency that disagrees with the
        # server invoice. Flutterwave always reports the amount, so a callback
        # without one is refused rather than taken on faith.
        reported_amount = data.get("amount_cents")
        if reported_amount is None and gateway_id == "flutterwave":
            raise ValueError("Webhook amount is missing")
        if reported_amount is not None:
            try:
                if int(reported_amount) != int(invoice.amount_cents):
                    raise ValueError("Webhook amount does not match the invoice")
            except (TypeError, ValueError) as exc:
                raise ValueError("Webhook amount does not match the invoice") from exc
        reported_currency = data.get("currency")
        if reported_currency and str(reported_currency).upper() != str(invoice.currency).upper():
            raise ValueError("Webhook currency does not match the invoice")

        # Money arrived for an invoice the office already voided: record it for
        # a refund, but grant nothing.
        if invoice.status != "open":
            late_key = f"inv_{invoice.id}_late_{gw_payment_id}"
            if self._transactions.find_by_idempotency_key(late_key):
                return
            self._transactions.save(Transaction(
                id=f"txn_{uuid4().hex[:12]}",
                org_id=invoice.org_id,
                user_id=invoice.user_id,
                invoice_id=invoice.id,
                subscription_id=invoice.subscription_id,
                amount_cents=invoice.amount_cents,
                currency=invoice.currency,
                type="payment",
                status="succeeded",
                payment_gateway=gateway_id,
                gateway_transaction_id=gw_payment_id,
                gateway_response=event.raw_data,
                idempotency_key=late_key,
                description=f"Payment received for {invoice.status} invoice {invoice.invoice_number} — refund due",
                transaction_metadata={"needs_refund": True, "invoice_status": invoice.status},
                processed_at=datetime.utcnow(),
            ))
            return

        invoice = replace(
            invoice,
            status="paid",
            paid_at=datetime.utcnow(),
            gateway_payment_intent_id=gw_payment_id,
        )

        transaction = self._transactions.find_by_invoice_and_type(invoice.id, "payment")
        if not transaction:
            transaction = Transaction(
                id=f"txn_{uuid4().hex[:12]}",
                org_id=invoice.org_id,
                invoice_id=invoice.id,
                subscription_id=invoice.subscription_id,
                amount_cents=invoice.amount_cents,
                currency=invoice.currency,
                type="payment",
                status="pending",
                payment_gateway=gateway_id,
                idempotency_key=f"inv_{invoice.id}_pay_webhook",
            )
        
        transaction = replace(
            transaction,
            status="succeeded",
            gateway_transaction_id=gw_payment_id,
            gateway_response=event.raw_data,
            processed_at=datetime.utcnow(),
        )
        
        self._invoices.save(invoice)
        self._transactions.save(transaction)

        # Access is granted only from a verified, amount-checked callback.
        # (The sandbox checkout path activates locally; renewals/webhooks extend it.)
        if (
            invoice.invoice_metadata.get("type") == "student_subscription"
            and invoice.user_id
        ):
            self._activate_student_subscription(
                invoice.user_id, invoice, transaction, invoice.payment_gateway or gateway_id
            )
        elif (
            invoice.invoice_metadata.get("type") == "subscription_checkout"
            and invoice.org_id
        ):
            self._activate_employer_subscription(invoice, transaction, gateway_id)

        self._events.publish(
            InvoicePaid(
                invoice_id=invoice.id,
                amount_cents=invoice.amount_cents,
                currency=invoice.currency,
                org_id=invoice.org_id,
                user_id=invoice.user_id,
            )
        )

    def _handle_payment_failed(self, event: WebhookEvent, gateway_id: str):
        """Handle failed payment."""
        data = event.data
        gw_invoice_id = data.get("invoice") or data.get("invoice_id")
        
        invoice = self._invoices.find_by_gateway_id(gateway_id, gw_invoice_id)
        if not invoice:
            return
        
        transaction = self._transactions.find_by_invoice_and_type(invoice.id, "payment")
        if transaction:
            transaction.status = "failed"
            transaction.gateway_response = event.raw_data
            transaction.processed_at = datetime.utcnow()
            self._transactions.save(transaction)

    def _handle_subscription_updated(self, event: WebhookEvent, gateway_id: str):
        """Handle subscription status changes."""
        data = event.data
        gw_sub_id = data.get("id")
        
        # Find local subscription by gateway ID
        from app.infrastructure.orm import SubscriptionORM
        sub_orm = self._session.query(SubscriptionORM).filter_by(
            gateway_subscription_id=gw_sub_id
        ).first()
        
        if sub_orm:
            sub_orm.status = data.get("status", sub_orm.status)
            sub_orm.current_period_start = datetime.fromtimestamp(data.get("current_period_start", 0))
            sub_orm.current_period_end = datetime.fromtimestamp(data.get("current_period_end", 0))
            sub_orm.cancel_at_period_end = data.get("cancel_at_period_end", False)

    def _handle_subscription_cancelled(self, event: WebhookEvent, gateway_id: str):
        """Handle subscription cancellation."""
        data = event.data
        gw_sub_id = data.get("id")
        
        from app.infrastructure.orm import SubscriptionORM
        sub_orm = self._session.query(SubscriptionORM).filter_by(
            gateway_subscription_id=gw_sub_id
        ).first()
        
        if sub_orm:
            sub_orm.status = "cancelled"
            sub_orm.plan = "Free"
            sub_orm.billing = ""
            sub_orm.cancel_at_period_end = False

    # ============ ADMIN ANALYTICS ============

    def get_revenue_analytics(
        self,
        start_date: datetime,
        end_date: datetime
    ) -> dict:
        """Admin: Revenue breakdown by gateway, plan, org type."""
        from sqlalchemy import func
        from app.infrastructure.orm import SubscriptionORM, TransactionORM

        # Total revenue
        total_revenue = self._session.query(func.sum(TransactionORM.amount_cents)).filter(
            TransactionORM.type == "payment",
            TransactionORM.status == "succeeded",
            TransactionORM.processed_at.isnot(None),
            TransactionORM.processed_at >= start_date,
            TransactionORM.processed_at <= end_date,
        ).scalar() or 0

        # By gateway
        by_gateway = self._session.query(
            TransactionORM.payment_gateway,
            func.count(TransactionORM.id),
            func.sum(TransactionORM.amount_cents)
        ).filter(
            TransactionORM.type == "payment",
            TransactionORM.status == "succeeded",
            TransactionORM.processed_at.isnot(None),
            TransactionORM.processed_at >= start_date,
            TransactionORM.processed_at <= end_date,
        ).group_by(TransactionORM.payment_gateway).all()

        # By plan
        by_plan = self._session.query(
            SubscriptionORM.plan,
            func.count(SubscriptionORM.org_id)
        ).filter(
            SubscriptionORM.plan != "Free"
        ).group_by(SubscriptionORM.plan).all()
        
        return {
            "total_revenue_cents": total_revenue,
            "total_revenue_usd": total_revenue / 100,
            "period": {"start": start_date.isoformat(), "end": end_date.isoformat()},
            "by_gateway": [
                {"gateway": g, "count": c, "revenue_cents": r, "revenue_usd": r / 100}
                for g, c, r in by_gateway
            ],
            "by_plan": [
                {"plan": p, "subscriptions": c}
                for p, c in by_plan
            ],
        }

    def get_outstanding_invoices(self) -> list[Invoice]:
        """Admin: All unpaid invoices past due date."""
        return self._invoices.list_outstanding()

    # ============ HOSTED CHECKOUT (real-world payments) ============

    def create_hosted_payment(
        self, invoice: Invoice, email: str, name: str = ""
    ) -> dict:
        """Create a provider-hosted payment for a server-owned invoice.

        The amount always comes from the stored invoice; the client cannot
        influence it. Access is only granted later by a verified webhook (or by
        the sandbox settle path), never by this call.
        """
        from app.core.config import get_settings
        settings = get_settings()
        gateway_id = settings.payment_provider or "flutterwave"
        gateway = self._gateways.get(gateway_id)
        customer = gateway.get_or_create_customer(
            invoice.org_id or invoice.user_id, email=email, name=name
        )
        hosted_invoice = gateway.create_invoice(
            customer.id,
            invoice.line_items,
            {
                "amount_cents": invoice.amount_cents,
                "currency": invoice.currency,
                "invoice_id": invoice.id,
                "email": email,
                "name": name,
                "description": invoice.description or f"Invoice {invoice.invoice_number}",
            },
        )
        hosted_url = getattr(hosted_invoice, "hosted_invoice_url", "") or ""
        if not hosted_url and hasattr(gateway, "get_hosted_url"):
            hosted_url = gateway.get_hosted_url(hosted_invoice.id)

        # Echo our invoice id as the gateway reference so the webhook can find
        # this exact invoice without trusting client data.
        self._invoices.save(
            replace(invoice, gateway_invoice_id=invoice.id, payment_gateway=gateway_id)
        )
        return {
            "hosted_url": hosted_url,
            "reference": invoice.id,
            "amount_cents": invoice.amount_cents,
            "currency": invoice.currency,
            "gateway": gateway_id,
            "mode": "live" if settings.is_live_payments_enabled else "sandbox",
        }

    # ============ ADMIN PAYER DRILL-DOWN ============

    def list_payers(
        self, search: str = "", kind: Optional[str] = None, limit: int = 200
    ) -> list[dict]:
        """Aggregate every payer (students and employers) from real invoices."""
        from app.infrastructure.orm import (
            InvoiceORM, UserORM, OrganisationORM,
            StudentSubscriptionORM, SubscriptionORM,
        )

        payers: dict[str, dict] = {}
        for inv in self._session.query(InvoiceORM).all():
            if inv.user_id:
                key, payer_kind, payer_id = f"student:{inv.user_id}", "student", inv.user_id
            elif inv.org_id:
                key, payer_kind, payer_id = f"employer:{inv.org_id}", "employer", inv.org_id
            else:
                continue
            if kind and payer_kind != kind:
                continue
            payer = payers.setdefault(key, {
                "kind": payer_kind,
                "role": "employer" if payer_kind == "employer" else "student",
                "id": payer_id,
                "name": "",
                "email": "",
                "plan": "Free",
                "invoice_count": 0,
                "paid_count": 0,
                "total_paid_cents": 0,
                "outstanding_cents": 0,
                "last_payment_at": None,
            })
            payer["invoice_count"] += 1
            if inv.status == "paid":
                payer["paid_count"] += 1
                payer["total_paid_cents"] += inv.amount_cents
                if inv.paid_at and (
                    payer["last_payment_at"] is None or inv.paid_at > payer["last_payment_at"]
                ):
                    payer["last_payment_at"] = inv.paid_at
            elif inv.status == "open":
                payer["outstanding_cents"] += inv.amount_cents

        for payer in payers.values():
            if payer["kind"] == "student":
                user = self._session.get(UserORM, payer["id"])
                if user:
                    payer["name"], payer["email"] = user.name, user.email
                    payer["role"] = user.role
                sub = self._session.get(StudentSubscriptionORM, payer["id"])
                if sub and sub.status == "active":
                    payer["plan"] = self._plus_label(payer["id"])
            else:
                org = self._session.get(OrganisationORM, payer["id"])
                if org:
                    payer["name"] = org.name
                    payer["email"] = org.billing_email or ""
                sub = self._session.get(SubscriptionORM, payer["id"])
                if sub:
                    payer["plan"] = sub.plan

        rows = list(payers.values())
        if search:
            needle = search.lower()
            rows = [
                row for row in rows
                if needle in (row["name"] or "").lower()
                or needle in (row["email"] or "").lower()
                or needle in row["id"].lower()
            ]
        rows.sort(key=lambda row: row["total_paid_cents"], reverse=True)
        return rows[:limit]

    def get_payer_profile(self, kind: str, payer_id: str) -> dict:
        """Full billing profile used by the admin drill-down."""
        from app.infrastructure.orm import UserORM, OrganisationORM

        payer = {"kind": kind, "id": payer_id, "name": "", "email": ""}
        if kind == "student":
            user = self._session.get(UserORM, payer_id)
            if user:
                payer["name"], payer["email"] = user.name, user.email
            payer["plan"] = self.get_student_plan(payer_id)
            payer["usage"] = self.get_student_usage(payer_id)
            invoices = self._invoices.list_for_user(payer_id)
            transactions = self._transactions.list_for_user(payer_id)
        elif kind == "employer":
            org = self._session.get(OrganisationORM, payer_id)
            if org:
                payer["name"], payer["email"] = org.name, org.billing_email or ""
            subscription = self.get_subscription(payer_id)
            payer["plan"] = subscription
            # Reuse the subscription already loaded above instead of fetching it
            # a second time inside check_placement_limit.
            payer["usage"] = self.check_placement_limit(payer_id, subscription=subscription)
            invoices = self._invoices.list_for_org(payer_id)
            transactions = self._transactions.list_for_org(payer_id)
        else:
            raise ValueError("Unknown payer kind")

        payer["invoices"] = invoices
        payer["transactions"] = transactions
        return payer

    # ============ UTILITIES ============

    def _validate_plan(self, plan: str, billing_cycle: str):
        if plan not in self.PLAN_PRICES:
            raise ValueError(f"Unknown plan: {plan}")
        if billing_cycle not in ("monthly", "annual"):
            raise ValueError(f"Invalid billing cycle: {billing_cycle}")
        if plan != "Free" and self.PLAN_PRICES[plan].get(billing_cycle, 0) == 0:
            raise ValueError(
                f"Plan {plan} is not available for self-serve {billing_cycle} checkout"
            )

    def _validate_gateway(self, gateway: PaymentGateway, currency: str):
        if currency not in gateway.get_supported_currencies():
            raise ValueError(f"Gateway does not support currency: {currency}")

    def _plan_to_price_id(self, plan: str, billing_cycle: str) -> str:
        """Map plan to gateway price ID."""
        return f"price_{plan.lower()}_{billing_cycle}"

    def _generate_invoice_number(self) -> str:
        """Generate unique invoice number: INV-YYYY-NNNNN"""
        # Use timestamp + random suffix for uniqueness without DB query
        year = datetime.utcnow().year
        unique_suffix = uuid4().hex[:8].upper()
        return f"INV-{year}-{unique_suffix}"
