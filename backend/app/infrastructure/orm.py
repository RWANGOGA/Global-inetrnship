"""SQLAlchemy ORM models (the persistence schema).

These live only in infrastructure and never leak into the domain. List-valued
fields (courses, docs, duties) are stored as JSON so the schema stays portable
across Postgres and SQLite without association tables — keeping the project
minimal for now.
"""
from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text, DateTime, DECIMAL, UniqueConstraint
from sqlalchemy import LargeBinary
from sqlalchemy.orm import Mapped, mapped_column
from datetime import datetime

from app.infrastructure.db import Base


class OrganisationORM(Base):
    __tablename__ = "organisations"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    type: Mapped[str] = mapped_column(String, nullable=False)
    sector: Mapped[str] = mapped_column(String, default="")
    loc: Mapped[str] = mapped_column(String, default="")
    seal: Mapped[str] = mapped_column(String, default="")
    about: Mapped[str] = mapped_column(Text, default="")
    # The user account that owns this organisation (nullable: orgs created
    # before ownership was tracked, or orgs without a designated owner).
    owner_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    created_at: Mapped[str] = mapped_column(String, default="")
    billing_email: Mapped[str | None] = mapped_column(String, nullable=True)
    tax_id: Mapped[str | None] = mapped_column(String, nullable=True)
    billing_address: Mapped[dict] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Public employer brand page. Kept on the organisation so every existing
    # read (public profile, applicant detail, exports) can surface it without a
    # second table.
    tagline: Mapped[str] = mapped_column(String, default="")
    website: Mapped[str] = mapped_column(String, default="")
    brand_color: Mapped[str] = mapped_column(String, default="")
    cover_url: Mapped[str] = mapped_column(String, default="")
    culture: Mapped[str] = mapped_column(Text, default="")
    benefits: Mapped[list] = mapped_column(JSON, default=list)


class PlacementORM(Base):
    __tablename__ = "placements"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id"), index=True)
    courses: Mapped[list] = mapped_column(JSON, default=list)
    grade: Mapped[str] = mapped_column(String, default="")
    loc: Mapped[str] = mapped_column(String, default="")
    mode: Mapped[str] = mapped_column(String, default="")
    duration: Mapped[str] = mapped_column(String, default="")
    stipend: Mapped[str] = mapped_column(String, default="")
    deadline: Mapped[str] = mapped_column(String, default="")
    slots: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String, default="Open")
    applicants: Mapped[int] = mapped_column(Integer, default=0)
    docs: Mapped[list] = mapped_column(JSON, default=list)
    testimonial: Mapped[bool] = mapped_column(Boolean, default=False)
    about: Mapped[str] = mapped_column(Text, default="")
    duties: Mapped[list] = mapped_column(JSON, default=list)
    review_status: Mapped[str] = mapped_column(String, default="approved")
    published_at: Mapped[str] = mapped_column(String, default="")
    closes_at: Mapped[str] = mapped_column(String, default="")
    starts_at: Mapped[str] = mapped_column(String, default="")
    requirements: Mapped[list] = mapped_column(JSON, default=list)
    review_reason: Mapped[str] = mapped_column(Text, default="")
    # Opportunity type: internship | gig | entry_level
    opportunity_type: Mapped[str] = mapped_column(String, default="internship")
    # Gig-specific fields
    duration_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    budget_range: Mapped[str | None] = mapped_column(String, nullable=True)
    milestones: Mapped[list | None] = mapped_column(JSON, nullable=True)
    remote_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    # Entry-level specific fields
    salary_range: Mapped[str | None] = mapped_column(String, nullable=True)
    probation_period: Mapped[str | None] = mapped_column(String, nullable=True)
    training_included: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    career_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Skill requirements (for matching)
    skills_required: Mapped[list | None] = mapped_column(JSON, nullable=True)


class JobORM(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id"), index=True)
    loc: Mapped[str] = mapped_column(String, default="")
    mode: Mapped[str] = mapped_column(String, default="")
    employment_type: Mapped[str] = mapped_column(String, default="Full time")
    salary: Mapped[str] = mapped_column(String, default="")
    closes_at: Mapped[str] = mapped_column(String, default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    requirements: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String, default="Open")
    review_status: Mapped[str] = mapped_column(String, default="approved")
    published_at: Mapped[str] = mapped_column(String, default="")
    review_reason: Mapped[str] = mapped_column(Text, default="")
    applicants: Mapped[int] = mapped_column(Integer, default=0)


class InterviewORM(Base):
    __tablename__ = "interviews"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    placement_id: Mapped[str | None] = mapped_column(String, nullable=True)
    job_id: Mapped[str | None] = mapped_column(String, nullable=True)
    application_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    scheduled_at: Mapped[str] = mapped_column(String, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=30)
    mode: Mapped[str] = mapped_column(String, default="online")
    location: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="scheduled")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String, default="")


class SavedORM(Base):
    __tablename__ = "saved_placements"

    user_id: Mapped[str] = mapped_column(String, primary_key=True)
    placement_id: Mapped[str] = mapped_column(String, primary_key=True)


class SavedJobORM(Base):
    __tablename__ = "saved_jobs"

    user_id: Mapped[str] = mapped_column(String, primary_key=True)
    job_id: Mapped[str] = mapped_column(String, primary_key=True)


class ApplicationORM(Base):
    __tablename__ = "applications"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    placement_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    status: Mapped[str] = mapped_column(String, default="Submitted")
    statement: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str] = mapped_column(String, default="")
    # Rich application data
    cv_url: Mapped[str | None] = mapped_column(String, nullable=True)
    cover_letter: Mapped[str] = mapped_column(Text, default="")
    github_url: Mapped[str | None] = mapped_column(String, nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String, nullable=True)
    portfolio_url: Mapped[str | None] = mapped_column(String, nullable=True)
    academic_papers: Mapped[list] = mapped_column(JSON, default=list)
    # References
    reference_1_name: Mapped[str] = mapped_column(String, default="")
    reference_1_email: Mapped[str] = mapped_column(String, default="")
    reference_1_phone: Mapped[str] = mapped_column(String, default="")
    reference_1_relationship: Mapped[str] = mapped_column(String, default="")
    reference_2_name: Mapped[str] = mapped_column(String, default="")
    reference_2_email: Mapped[str] = mapped_column(String, default="")
    reference_2_phone: Mapped[str] = mapped_column(String, default="")
    reference_2_relationship: Mapped[str] = mapped_column(String, default="")
    # Document IDs
    document_ids: Mapped[list] = mapped_column(JSON, default=list)
    # Shortlist flag
    shortlisted: Mapped[bool] = mapped_column(Boolean, default=False)
    # Pipeline stage (applied, screening, shortlist, interview, offer, hired,
    # rejected, withdrawn). ``status`` stays the human-readable label so older
    # clients and reports keep working; stage is the machine state.
    stage: Mapped[str] = mapped_column(String, default="applied", index=True)


class JobApplicationORM(Base):
    __tablename__ = "job_applications"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String, default="Submitted")
    statement: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str] = mapped_column(String, default="")
    # Rich application data
    cv_url: Mapped[str | None] = mapped_column(String, nullable=True)
    cover_letter: Mapped[str] = mapped_column(Text, default="")
    github_url: Mapped[str | None] = mapped_column(String, nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String, nullable=True)
    portfolio_url: Mapped[str | None] = mapped_column(String, nullable=True)
    academic_papers: Mapped[list] = mapped_column(JSON, default=list)
    # References
    reference_1_name: Mapped[str] = mapped_column(String, default="")
    reference_1_email: Mapped[str] = mapped_column(String, default="")
    reference_1_phone: Mapped[str] = mapped_column(String, default="")
    reference_1_relationship: Mapped[str] = mapped_column(String, default="")
    reference_2_name: Mapped[str] = mapped_column(String, default="")
    reference_2_email: Mapped[str] = mapped_column(String, default="")
    reference_2_phone: Mapped[str] = mapped_column(String, default="")
    reference_2_relationship: Mapped[str] = mapped_column(String, default="")
    # Document IDs
    document_ids: Mapped[list] = mapped_column(JSON, default=list)
    # Shortlist flag
    shortlisted: Mapped[bool] = mapped_column(Boolean, default=False)
    # Pipeline stage — see ApplicationORM.stage.
    stage: Mapped[str] = mapped_column(String, default="applied", index=True)


class StudentProfileORM(Base):
    __tablename__ = "student_profiles"

    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id"), primary_key=True
    )
    course: Mapped[str] = mapped_column(String, default="")
    year: Mapped[str] = mapped_column(String, default="")
    cgpa: Mapped[float] = mapped_column(default=0.0)
    university: Mapped[str] = mapped_column(String, default="")
    skills: Mapped[list] = mapped_column(JSON, default=list)
    talent_search_opt_in: Mapped[bool] = mapped_column(Boolean, default=False)
    skills_confidence: Mapped[dict] = mapped_column(JSON, default=dict)
    skills_source: Mapped[dict] = mapped_column(JSON, default=dict)
    # Populated by resume import and editable on the skills profile. Optional
    # because profiles created before this feature keep working unchanged.
    headline: Mapped[str] = mapped_column(String, default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    github_url: Mapped[str] = mapped_column(String, default="")
    linkedin_url: Mapped[str] = mapped_column(String, default="")
    portfolio_url: Mapped[str] = mapped_column(String, default="")
    # Skills with a passed assessment, as [{skill, score, awarded_at}]. Kept
    # denormalised so talent search and applicant detail can show evidence
    # without joining the attempt table on every render.
    verified_skills: Mapped[list] = mapped_column(JSON, default=list)


class ApplicationPackORM(Base):
    __tablename__ = "application_packs"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    statement: Mapped[str] = mapped_column(Text, default="")
    targets: Mapped[list] = mapped_column(JSON, default=list)


class ResumeORM(Base):
    __tablename__ = "resumes"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    filename: Mapped[str] = mapped_column(String, nullable=False)
    content_type: Mapped[str] = mapped_column(String, default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    uploaded_at: Mapped[str] = mapped_column(String, default="")


class StudentDocumentORM(Base):
    __tablename__ = "student_documents"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    document_type: Mapped[str] = mapped_column(String, index=True)
    filename: Mapped[str] = mapped_column(String, nullable=False)
    content_type: Mapped[str] = mapped_column(String, default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    status: Mapped[str] = mapped_column(String, default="pending")
    rejection_reason: Mapped[str] = mapped_column(Text, default="")
    uploaded_at: Mapped[str] = mapped_column(String, default="")
    is_public: Mapped[bool] = mapped_column(default=False)
    author_role: Mapped[str] = mapped_column(String, default="student")  # student, employer, employee, admin
    author_id: Mapped[str] = mapped_column(String, index=True)  # references user.id or org.id


class SubscriptionORM(Base):
    __tablename__ = "subscriptions"

    org_id: Mapped[str] = mapped_column(String, primary_key=True)
    plan: Mapped[str] = mapped_column(String, default="Free")
    billing: Mapped[str] = mapped_column(String, default="")
    seats: Mapped[int] = mapped_column(Integer, default=1)
    since: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="active")  # active, past_due, cancelled, trialing
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    trial_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    payment_gateway: Mapped[str | None] = mapped_column(String, nullable=True)
    gateway_customer_id: Mapped[str | None] = mapped_column(String, nullable=True)
    gateway_subscription_id: Mapped[str | None] = mapped_column(String, nullable=True)


class PaymentMethodORM(Base):
    """A saved payment method for an organisation (gateway-hosted in production)."""

    __tablename__ = "payment_methods"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str] = mapped_column(String, ForeignKey("organisations.id"), index=True, nullable=False)
    type: Mapped[str] = mapped_column(String, nullable=False)  # card, paypal, flutterwave, mpesa, bank_transfer, crypto
    details: Mapped[dict] = mapped_column(JSON, default=dict)  # non-sensitive descriptor (last4, brand, email, ...)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    gateway_payment_method_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class InvoiceORM(Base):
    __tablename__ = "invoices"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str | None] = mapped_column(ForeignKey("organisations.id"), index=True, nullable=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)
    subscription_id: Mapped[str | None] = mapped_column(ForeignKey("subscriptions.org_id"), nullable=True)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    status: Mapped[str] = mapped_column(String, default="draft")  # draft, open, paid, void, uncollectible
    invoice_number: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    line_items: Mapped[list] = mapped_column(JSON, default=list)
    invoice_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    due_date: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    payment_gateway: Mapped[str | None] = mapped_column(String, nullable=True)
    gateway_invoice_id: Mapped[str | None] = mapped_column(String, nullable=True)
    gateway_payment_intent_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class TransactionORM(Base):
    __tablename__ = "transactions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str | None] = mapped_column(ForeignKey("organisations.id"), index=True, nullable=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)
    invoice_id: Mapped[str | None] = mapped_column(ForeignKey("invoices.id"), nullable=True)
    subscription_id: Mapped[str | None] = mapped_column(ForeignKey("subscriptions.org_id"), nullable=True)
    amount_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    type: Mapped[str] = mapped_column(String, nullable=False)  # payment, refund, chargeback, credit, fee
    status: Mapped[str] = mapped_column(String, default="pending")  # pending, succeeded, failed, cancelled
    payment_gateway: Mapped[str] = mapped_column(String, nullable=False)
    gateway_transaction_id: Mapped[str | None] = mapped_column(String, nullable=True)
    gateway_response: Mapped[dict] = mapped_column(JSON, default=dict)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    transaction_metadata: Mapped[dict] = mapped_column(JSON, default=dict)
    idempotency_key: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class StudentUsageORM(Base):
    __tablename__ = "student_usage"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)  # YYYY-MM
    application_count: Mapped[int] = mapped_column(Integer, default=0)
    billed_count: Mapped[int] = mapped_column(Integer, default=0)
    last_billed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (UniqueConstraint('user_id', 'month', name='uq_student_usage_user_month'),)


class StudentSubscriptionORM(Base):
    __tablename__ = "student_subscriptions"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    plan: Mapped[str] = mapped_column(String, default="Student Plus")
    billing_cycle: Mapped[str] = mapped_column(String, default="monthly")
    status: Mapped[str] = mapped_column(String, default="active")
    current_period_start: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    payment_gateway: Mapped[str | None] = mapped_column(String, nullable=True)
    gateway_customer_id: Mapped[str | None] = mapped_column(String, nullable=True)
    gateway_subscription_id: Mapped[str | None] = mapped_column(String, nullable=True)
    checkout_key: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    invoice_id: Mapped[str | None] = mapped_column(String, nullable=True)
    transaction_id: Mapped[str | None] = mapped_column(String, nullable=True)


class PaymentGatewayORM(Base):
    __tablename__ = "payment_gateways"

    id: Mapped[str] = mapped_column(String, primary_key=True)  # stripe, paypal, flutterwave, mpesa, bank_transfer, crypto
    name: Mapped[str] = mapped_column(String, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    supported_currencies: Mapped[list] = mapped_column(JSON, default=list)
    supported_countries: Mapped[list] = mapped_column(JSON, default=list)
    fee_percentage: Mapped[float | None] = mapped_column(DECIMAL(5,4), nullable=True)
    fee_fixed_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    min_amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_amount_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class UserORM(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String, default="")
    role: Mapped[str] = mapped_column(String, nullable=False)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, default="")
    # Employer accounts act on their organisation; derived from the token in
    # the user-state endpoints. Nullable: students/jobseekers/admins have none.
    org_id: Mapped[str | None] = mapped_column(String, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # Soft delete
    deleted: Mapped[bool] = mapped_column(Boolean, default=False)
    deleted_at: Mapped[str | None] = mapped_column(String, nullable=True)
    # Graduation support
    personal_email: Mapped[str | None] = mapped_column(String, nullable=True)
    graduated: Mapped[bool] = mapped_column(Boolean, default=False)
    graduated_at: Mapped[str | None] = mapped_column(String, nullable=True)


class OrganizationMemberORM(Base):
    __tablename__ = "organization_members"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String, nullable=False, default="member")  # owner, admin, recruiter, member
    invited_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    invited_at: Mapped[str] = mapped_column(String, nullable=False)
    joined_at: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")  # pending, active, revoked
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str | None] = mapped_column(String, nullable=True)


class AdminActionLogORM(Base):
    __tablename__ = "admin_action_logs"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    admin_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    admin_email: Mapped[str] = mapped_column(String, nullable=False)
    target_user_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    target_user_email: Mapped[str | None] = mapped_column(String, nullable=True)
    action: Mapped[str] = mapped_column(String, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String, default="")


class LearningResourceORM(Base):
    __tablename__ = "learning_resources"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    url: Mapped[str] = mapped_column(String, nullable=False)
    provider: Mapped[str] = mapped_column(String, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    skill: Mapped[str] = mapped_column(String, default="", index=True)
    placement_id: Mapped[str] = mapped_column(String, default="", index=True)
    level: Mapped[str] = mapped_column(String, default="")
    resource_type: Mapped[str] = mapped_column(String, default="Course")
    duration: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[str] = mapped_column(String, default="")


# =============================================================================
# CHAT / MESSAGING ORM MODELS
# =============================================================================

class ChatGroupORM(Base):
    __tablename__ = "chat_groups"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    type: Mapped[str] = mapped_column(String, nullable=False)  # student, employer, admin, mixed, placement, organization
    description: Mapped[str] = mapped_column(Text, default="")
    avatar_url: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str] = mapped_column(String, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    placement_id: Mapped[str | None] = mapped_column(ForeignKey("placements.id"), nullable=True, index=True)
    org_id: Mapped[str | None] = mapped_column(ForeignKey("organisations.id"), nullable=True, index=True)


class GroupParticipantORM(Base):
    __tablename__ = "group_participants"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    group_id: Mapped[str] = mapped_column(ForeignKey("chat_groups.id"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    role: Mapped[str] = mapped_column(String, default="member")  # member, admin, owner
    joined_at: Mapped[str] = mapped_column(String, default="")
    last_read_at: Mapped[str | None] = mapped_column(String, nullable=True)
    is_muted: Mapped[bool] = mapped_column(Boolean, default=False)
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True)

    __table_args__ = (UniqueConstraint('group_id', 'user_id', name='uq_group_participant'),)


class ChatMessageORM(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    group_id: Mapped[str | None] = mapped_column(ForeignKey("chat_groups.id"), index=True, nullable=True)
    sender_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    recipient_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)
    type: Mapped[str] = mapped_column(String, default="text")  # text, voice, image, file, system
    content: Mapped[str] = mapped_column(Text, default="")
    original_language: Mapped[str] = mapped_column(String(2), default="en")
    # For voice messages
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    waveform_data: Mapped[str | None] = mapped_column(Text, nullable=True)
    # For files/images
    file_name: Mapped[str | None] = mapped_column(String, nullable=True)
    file_size: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String, nullable=True)
    # Metadata
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str | None] = mapped_column(String, nullable=True)
    deleted_at: Mapped[str | None] = mapped_column(String, nullable=True)
    is_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    reply_to_id: Mapped[str | None] = mapped_column(ForeignKey("chat_messages.id"), nullable=True)
    # Translation cache
    translations: Mapped[dict] = mapped_column(JSON, default=dict)


class DirectChatORM(Base):
    __tablename__ = "direct_chats"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user1_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    user2_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    created_at: Mapped[str] = mapped_column(String, default="")
    last_message_at: Mapped[str | None] = mapped_column(String, nullable=True)
    user1_last_read_at: Mapped[str | None] = mapped_column(String, nullable=True)
    user2_last_read_at: Mapped[str | None] = mapped_column(String, nullable=True)

    __table_args__ = (UniqueConstraint('user1_id', 'user2_id', name='uq_direct_chat'),)


class UserChatSettingsORM(Base):
    __tablename__ = "user_chat_settings"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    preferred_language: Mapped[str] = mapped_column(String(2), default="en")
    auto_translate: Mapped[bool] = mapped_column(Boolean, default=True)
    show_original: Mapped[bool] = mapped_column(Boolean, default=True)
    notification_sound: Mapped[bool] = mapped_column(Boolean, default=True)
    desktop_notifications: Mapped[bool] = mapped_column(Boolean, default=True)
    theme: Mapped[str] = mapped_column(String, default="light")
    font_size: Mapped[int] = mapped_column(Integer, default=14)
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str] = mapped_column(String, default="")


# =============================================================================
# MARKETPLACE: NOTIFICATIONS, SAVED SEARCHES, PIPELINE TIMELINE
# =============================================================================

class NotificationORM(Base):
    """One in-app notification for a user.

    ``dedupe_key`` lets a producer avoid duplicates (for example the same
    deadline reminder) without a second lookup table. Email delivery is
    tracked separately so a transient SMTP failure can be retried without
    re-creating the row.
    """

    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    kind: Mapped[str] = mapped_column(String, default="system", index=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    body: Mapped[str] = mapped_column(Text, default="")
    link: Mapped[str] = mapped_column(String, default="")
    read_at: Mapped[str | None] = mapped_column(String, nullable=True)
    emailed_at: Mapped[str | None] = mapped_column(String, nullable=True)
    dedupe_key: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    created_at: Mapped[str] = mapped_column(String, default="", index=True)


class NotificationPreferenceORM(Base):
    __tablename__ = "notification_preferences"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    in_app_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    email_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    digest_frequency: Mapped[str] = mapped_column(String, default="instant")  # instant | daily | weekly | off
    updated_at: Mapped[str] = mapped_column(String, default="")


class SavedSearchORM(Base):
    __tablename__ = "saved_searches"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    name: Mapped[str] = mapped_column(String, default="Saved search")
    scope: Mapped[str] = mapped_column(String, default="internship")  # internship | job
    filters: Mapped[dict] = mapped_column(JSON, default=dict)
    alerts_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_alert_at: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str] = mapped_column(String, default="")


class ApplicationEventORM(Base):
    """Append-only timeline for one internship or job application."""

    __tablename__ = "application_events"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    application_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    application_type: Mapped[str] = mapped_column(String, default="internship")  # internship | job
    from_status: Mapped[str] = mapped_column(String, default="")
    to_status: Mapped[str] = mapped_column(String, default="")
    from_stage: Mapped[str] = mapped_column(String, default="")
    to_stage: Mapped[str] = mapped_column(String, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    actor_id: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[str] = mapped_column(String, default="", index=True)


class ResumeParseORM(Base):
    """The last parsed version of a student's CV.

    The uploaded file itself still lives in ``resumes``. This row keeps the
    extracted structure so the import screen survives a reload without
    re-running the parser (or re-spending a model call if one is wired in).
    """

    __tablename__ = "resume_parses"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    filename: Mapped[str] = mapped_column(String, default="")
    content_type: Mapped[str] = mapped_column(String, default="")
    parsed: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[str] = mapped_column(String, default="")


class AssessmentAttemptORM(Base):
    __tablename__ = "assessment_attempts"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    skill: Mapped[str] = mapped_column(String, index=True, nullable=False)
    score: Mapped[int] = mapped_column(Integer, default=0)
    correct: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    passed: Mapped[bool] = mapped_column(Boolean, default=False)
    answers: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[str] = mapped_column(String, default="", index=True)


class ScorecardORM(Base):
    """Structured interview feedback, one row per reviewer per application."""

    __tablename__ = "scorecards"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    application_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    application_type: Mapped[str] = mapped_column(String, default="internship")
    reviewer_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    criteria: Mapped[list] = mapped_column(JSON, default=list)
    overall: Mapped[float] = mapped_column(Float, default=0.0)
    recommendation: Mapped[str] = mapped_column(String, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String, default="")


class OfferORM(Base):
    __tablename__ = "offers"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    application_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    application_type: Mapped[str] = mapped_column(String, default="internship")
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    role_title: Mapped[str] = mapped_column(String, default="")
    salary: Mapped[str] = mapped_column(String, default="")
    start_date: Mapped[str] = mapped_column(String, default="")
    expires_at: Mapped[str] = mapped_column(String, default="")
    status: Mapped[str] = mapped_column(String, default="sent", index=True)
    message: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str] = mapped_column(String, default="")


class TalentPoolORM(Base):
    __tablename__ = "talent_pools"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[str] = mapped_column(String, default="")


class TalentPoolMemberORM(Base):
    __tablename__ = "talent_pool_members"

    pool_id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, primary_key=True)
    added_at: Mapped[str] = mapped_column(String, default="")


class ReferralORM(Base):
    __tablename__ = "referrals"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    code: Mapped[str] = mapped_column(String, index=True, unique=True, default="")
    org_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    referrer_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    candidate_name: Mapped[str] = mapped_column(String, default="")
    candidate_email: Mapped[str] = mapped_column(String, default="")
    opportunity_title: Mapped[str] = mapped_column(String, default="")
    opportunity_type: Mapped[str] = mapped_column(String, default="internship")
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="invited", index=True)
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str] = mapped_column(String, default="")
