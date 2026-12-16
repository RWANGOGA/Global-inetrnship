"""SQLAlchemy ORM models (the persistence schema).

These live only in infrastructure and never leak into the domain. List-valued
fields (courses, docs, duties) are stored as JSON so the schema stays portable
across Postgres and SQLite without association tables — keeping the project
minimal for now.
"""
from sqlalchemy import JSON, BigInteger, Boolean, ForeignKey, Integer, String, Text, DateTime, DECIMAL, UniqueConstraint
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
    # AI interviews (kind="ai"): the candidate answers in their dashboard.
    # status: invited | in_progress | completed | cancelled | expired
    kind: Mapped[str] = mapped_column(String, default="human")
    deadline: Mapped[str | None] = mapped_column(String, nullable=True)
    questions: Mapped[list] = mapped_column(JSON, default=list)
    criteria: Mapped[list] = mapped_column(JSON, default=list)
    answer_seconds: Mapped[int] = mapped_column(Integer, default=120)
    report: Mapped[dict] = mapped_column(JSON, default=dict)
    started_at: Mapped[str | None] = mapped_column(String, nullable=True)
    completed_at: Mapped[str | None] = mapped_column(String, nullable=True)
    # The employer's final call — the AI only suggests.
    decision: Mapped[str] = mapped_column(String, default="")  # advance | hold | reject
    decision_note: Mapped[str] = mapped_column(Text, default="")
    decided_by: Mapped[str | None] = mapped_column(String, nullable=True)
    decided_at: Mapped[str | None] = mapped_column(String, nullable=True)
    # Live conversation state (a pending clarification, clarifications used).
    live: Mapped[dict] = mapped_column(JSON, default=dict)


class InterviewAnswerORM(Base):
    """One answer in an AI interview (a main question or its follow-up)."""

    __tablename__ = "interview_answers"
    __table_args__ = (UniqueConstraint("interview_id", "q_index", "is_follow_up", name="uq_interview_answer"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    interview_id: Mapped[str] = mapped_column(ForeignKey("interviews.id"), index=True, nullable=False)
    q_index: Mapped[int] = mapped_column(Integer, nullable=False)
    is_follow_up: Mapped[bool] = mapped_column(Boolean, default=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, default="")
    mode: Mapped[str] = mapped_column(String, default="typed")  # voice | typed
    audio: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    audio_type: Mapped[str] = mapped_column(String, default="")
    seconds: Mapped[int] = mapped_column(Integer, default=0)
    signals: Mapped[dict] = mapped_column(JSON, default=dict)
    # Follow-up the AI asked after this (main) answer; "" when none.
    follow_up_question: Mapped[str] = mapped_column(Text, default="")
    # What the interviewer said back after this answer (acknowledgement / bridge).
    reaction: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class SpeechCacheORM(Base):
    """Spoken audio for interview questions, so each text is voiced once."""

    __tablename__ = "speech_cache"

    key: Mapped[str] = mapped_column(String, primary_key=True)  # sha256(voice + text)
    audio: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    content_type: Mapped[str] = mapped_column(String, default="audio/wav")
    created_at: Mapped[str] = mapped_column(String, nullable=False)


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
    # Why the applicant no longer meets the placement's bar after the
    # requirements changed ('' when they do). Shown to the employer.
    requirements_flag: Mapped[str] = mapped_column(Text, default="")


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
    # Newest message time this member's devices have received (✓✓ delivered).
    last_delivered_at: Mapped[str | None] = mapped_column(String, nullable=True)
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
    # Encrypted attachment (bytes live in object storage, never in the DB)
    attachment_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    # People @mentioned in a channel message: [user_id, ...]
    mentions: Mapped[list] = mapped_column(JSON, default=list)
    # Who removed it: "" | "sender" | "admin"
    deleted_by: Mapped[str] = mapped_column(String, default="")


class DirectChatORM(Base):
    __tablename__ = "direct_chats"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user1_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    user2_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    created_at: Mapped[str] = mapped_column(String, default="")
    last_message_at: Mapped[str | None] = mapped_column(String, nullable=True)
    user1_last_read_at: Mapped[str | None] = mapped_column(String, nullable=True)
    user2_last_read_at: Mapped[str | None] = mapped_column(String, nullable=True)
    user1_delivered_at: Mapped[str | None] = mapped_column(String, nullable=True)
    user2_delivered_at: Mapped[str | None] = mapped_column(String, nullable=True)
    # "active" | "request" (a stranger wrote first, waiting to be accepted) | "declined"
    status: Mapped[str] = mapped_column(String, default="active")
    requested_by: Mapped[str | None] = mapped_column(String, nullable=True)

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
    # Presence + privacy (WhatsApp-style)
    last_seen_at: Mapped[str | None] = mapped_column(String, nullable=True)
    show_last_seen: Mapped[bool] = mapped_column(Boolean, default=True)
    read_receipts: Mapped[bool] = mapped_column(Boolean, default=True)


class ChatAttachmentORM(Base):
    """An encrypted chat file. The ciphertext lives in object storage; this row
    holds only what is needed to find and decrypt it, and who may open it."""
    __tablename__ = "chat_attachments"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    storage_key: Mapped[str] = mapped_column(String, nullable=False)
    kind: Mapped[str] = mapped_column(String, default="file")  # image | voice | file
    file_name: Mapped[str] = mapped_column(String, default="")
    content_type: Mapped[str] = mapped_column(String, default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String, default="")
    wrapped_key: Mapped[str] = mapped_column(Text, default="")  # per-file key, encrypted with the server key
    # Set when sent: the group id, or "dm:<direct chat id>"
    conversation: Mapped[str | None] = mapped_column(String, nullable=True, index=True)
    created_at: Mapped[str] = mapped_column(String, default="")
    deleted_at: Mapped[str | None] = mapped_column(String, nullable=True)


class ChatReactionORM(Base):
    __tablename__ = "chat_reactions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    message_id: Mapped[str] = mapped_column(ForeignKey("chat_messages.id"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    emoji: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, default="")

    __table_args__ = (UniqueConstraint("message_id", "user_id", name="uq_chat_reaction"),)


class ChatBlockORM(Base):
    __tablename__ = "chat_blocks"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    blocker_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    blocked_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    created_at: Mapped[str] = mapped_column(String, default="")

    __table_args__ = (UniqueConstraint("blocker_id", "blocked_id", name="uq_chat_block"),)


class ChatReportORM(Base):
    """A message reported to the placement office."""
    __tablename__ = "chat_reports"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    message_id: Mapped[str] = mapped_column(ForeignKey("chat_messages.id"), index=True, nullable=False)
    reporter_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    reported_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    reason: Mapped[str] = mapped_column(String, default="other")  # spam | harassment | scam | inappropriate | other
    note: Mapped[str] = mapped_column(Text, default="")
    snapshot: Mapped[str] = mapped_column(Text, default="")  # message text at report time
    status: Mapped[str] = mapped_column(String, default="open")  # open | removed | dismissed
    reviewed_by: Mapped[str | None] = mapped_column(String, nullable=True)
    reviewed_at: Mapped[str | None] = mapped_column(String, nullable=True)
    resolution_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String, default="")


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


# ---------------------------------------------------------------------------
# Talent suite: resume parsing, skill assessments, employer hiring tools.
# All tables are new, so ``create_all`` creates them on an existing database
# without an ``ensure_schema`` migration.
# ---------------------------------------------------------------------------


class ResumeParseORM(Base):
    """The latest structured parse of a student's resume (one per student)."""

    __tablename__ = "resume_parses"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    filename: Mapped[str] = mapped_column(String, default="")
    kind: Mapped[str] = mapped_column(String, default="")  # pdf | docx | txt
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    char_count: Mapped[int] = mapped_column(Integer, default=0)
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    parsed_at: Mapped[str] = mapped_column(String, default="")
    applied_at: Mapped[str | None] = mapped_column(String, nullable=True)
    applied: Mapped[dict] = mapped_column(JSON, default=dict)


class AssessmentAttemptORM(Base):
    """One sitting of a skill assessment. Questions are fixed at start."""

    __tablename__ = "assessment_attempts"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    skill: Mapped[str] = mapped_column(String, index=True, nullable=False)
    question_ids: Mapped[list] = mapped_column(JSON, default=list)
    # Per-question option order shown to the candidate: {question_id: [option_index, ...]}
    option_order: Mapped[dict] = mapped_column(JSON, default=dict)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String, default="in_progress")  # in_progress | passed | failed | expired
    score: Mapped[int] = mapped_column(Integer, default=0)  # percent
    correct: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[str] = mapped_column(String, default="")
    expires_at: Mapped[str] = mapped_column(String, default="")
    submitted_at: Mapped[str | None] = mapped_column(String, nullable=True)


class VerifiedSkillORM(Base):
    """A badge: the candidate passed this skill's assessment."""

    __tablename__ = "verified_skills"
    __table_args__ = (UniqueConstraint("user_id", "skill", name="uq_verified_skill"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True, nullable=False)
    skill: Mapped[str] = mapped_column(String, index=True, nullable=False)
    score: Mapped[int] = mapped_column(Integer, default=0)
    level: Mapped[str] = mapped_column(String, default="")  # Verified | Advanced
    attempt_id: Mapped[str] = mapped_column(String, default="")
    verified_at: Mapped[str] = mapped_column(String, default="")
    expires_at: Mapped[str] = mapped_column(String, default="")


class ScorecardORM(Base):
    """One reviewer's structured evaluation of one application."""

    __tablename__ = "scorecards"
    __table_args__ = (UniqueConstraint("application_id", "reviewer_id", name="uq_scorecard_reviewer"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    application_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    application_type: Mapped[str] = mapped_column(String, default="internship")  # internship | job
    candidate_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    reviewer_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    reviewer_name: Mapped[str] = mapped_column(String, default="")
    stage: Mapped[str] = mapped_column(String, default="screening")
    ratings: Mapped[list] = mapped_column(JSON, default=list)  # [{criterion, rating, note}]
    overall: Mapped[float] = mapped_column(default=0.0)
    recommendation: Mapped[str] = mapped_column(String, default="")  # strong_yes | yes | no | strong_no
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str] = mapped_column(String, default="")


class OfferORM(Base):
    __tablename__ = "offers"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    application_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    application_type: Mapped[str] = mapped_column(String, default="internship")
    candidate_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    role_title: Mapped[str] = mapped_column(String, default="")
    compensation: Mapped[str] = mapped_column(String, default="")
    start_date: Mapped[str] = mapped_column(String, default="")
    expires_at: Mapped[str] = mapped_column(String, default="")
    location: Mapped[str] = mapped_column(String, default="")
    message: Mapped[str] = mapped_column(Text, default="")
    terms: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String, default="sent")  # sent | accepted | declined | withdrawn | expired
    response_note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[str] = mapped_column(String, default="")
    responded_at: Mapped[str | None] = mapped_column(String, nullable=True)
    updated_at: Mapped[str] = mapped_column(String, default="")


class TalentPoolORM(Base):
    __tablename__ = "talent_pools"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str] = mapped_column(String, default="")


class TalentPoolMemberORM(Base):
    __tablename__ = "talent_pool_members"
    __table_args__ = (UniqueConstraint("pool_id", "candidate_id", name="uq_pool_candidate"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    pool_id: Mapped[str] = mapped_column(ForeignKey("talent_pools.id"), index=True, nullable=False)
    candidate_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    note: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String, default="manual")  # applicant | talent_search | referral | manual
    added_by: Mapped[str] = mapped_column(String, default="")
    added_at: Mapped[str] = mapped_column(String, default="")


class ReferralORM(Base):
    __tablename__ = "referrals"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    org_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    referrer_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    referrer_name: Mapped[str] = mapped_column(String, default="")
    candidate_name: Mapped[str] = mapped_column(String, nullable=False)
    candidate_email: Mapped[str] = mapped_column(String, index=True, nullable=False)
    candidate_id: Mapped[str | None] = mapped_column(String, nullable=True)
    posting_type: Mapped[str] = mapped_column(String, default="")  # internship | job | ""
    posting_id: Mapped[str] = mapped_column(String, default="")
    posting_title: Mapped[str] = mapped_column(String, default="")
    relationship: Mapped[str] = mapped_column(String, default="")
    note: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String, default="submitted")  # submitted | reviewing | interviewing | hired | declined
    created_at: Mapped[str] = mapped_column(String, default="")
    updated_at: Mapped[str] = mapped_column(String, default="")


class OrgBrandingORM(Base):
    """Public employer brand shown on company and posting pages."""

    __tablename__ = "org_branding"

    org_id: Mapped[str] = mapped_column(ForeignKey("organisations.id"), primary_key=True)
    tagline: Mapped[str] = mapped_column(String, default="")
    accent_color: Mapped[str] = mapped_column(String, default="")
    logo_url: Mapped[str] = mapped_column(String, default="")
    cover_url: Mapped[str] = mapped_column(String, default="")
    website: Mapped[str] = mapped_column(String, default="")
    headcount: Mapped[str] = mapped_column(String, default="")
    founded: Mapped[str] = mapped_column(String, default="")
    mission: Mapped[str] = mapped_column(Text, default="")
    values: Mapped[list] = mapped_column(JSON, default=list)
    perks: Mapped[list] = mapped_column(JSON, default=list)
    social: Mapped[dict] = mapped_column(JSON, default=dict)
    hiring_process: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[str] = mapped_column(String, default="")


class DocumentCheckORM(Base):
    """Latest automatic verification report for one uploaded document."""

    __tablename__ = "document_checks"

    document_id: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    document_type: Mapped[str] = mapped_column(String, default="")
    sha256: Mapped[str] = mapped_column(String, index=True, default="")
    document_uploaded_at: Mapped[str] = mapped_column(String, default="")  # detects re-uploads
    recommendation: Mapped[str] = mapped_column(String, index=True, default="needs_review")
    score: Mapped[int] = mapped_column(Integer, default=0)
    summary: Mapped[str] = mapped_column(Text, default="")
    checks: Mapped[list] = mapped_column(JSON, default=list)
    extracted: Mapped[dict] = mapped_column(JSON, default=dict)
    providers: Mapped[list] = mapped_column(JSON, default=list)
    run_at: Mapped[str] = mapped_column(String, default="")


class PartnerORM(Base):
    """University and organisation partners shown on the public site.

    Managed by admins from the dashboard, so the partner strip never needs a
    code change. Removal is a soft delete (``removed_at``) so the default
    partner is only seeded once, on a brand-new database.
    """

    __tablename__ = "partners"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False, default="university")  # university | organization
    website: Mapped[str | None] = mapped_column(String, nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str | None] = mapped_column(String, nullable=True)
    removed_at: Mapped[str | None] = mapped_column(String, nullable=True)


class RevokedTokenORM(Base):
    """A signed-out session. Its token is refused until it would have expired."""

    __tablename__ = "revoked_tokens"

    jti: Mapped[str] = mapped_column(String, primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    expires_at: Mapped[int] = mapped_column(Integer, nullable=False)  # unix seconds


class SessionCutoffORM(Base):
    """'Sign out everywhere': tokens issued before ``not_before`` are refused."""

    __tablename__ = "session_cutoffs"

    user_id: Mapped[str] = mapped_column(String, primary_key=True)
    not_before: Mapped[int] = mapped_column(BigInteger, nullable=False)  # unix milliseconds


class LoginThrottleORM(Base):
    """Failed sign-in counter per account and per network address.

    Stored in the database (not memory) so limits survive restarts and apply
    across workers.
    """

    __tablename__ = "login_throttles"

    key: Mapped[str] = mapped_column(String, primary_key=True)  # "acct:<email>" | "ip:<address>"
    failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    window_start: Mapped[int] = mapped_column(BigInteger, nullable=False)  # unix seconds
    locked_until: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    lockouts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class PasswordResetORM(Base):
    """One-time password reset link. Only a hash of the secret is stored."""

    __tablename__ = "password_resets"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    token_hash: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    created_by: Mapped[str] = mapped_column(String, nullable=False)  # admin id or "self"
    created_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    expires_at: Mapped[int] = mapped_column(BigInteger, nullable=False)
    used_at: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class TracerStudyORM(Base):
    """A graduate tracer survey run by the placement office.

    Targets graduates by graduation year and course (empty list = all). The
    question set is fixed so results compare across studies and years.
    """

    __tablename__ = "tracer_studies"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    graduation_years: Mapped[list] = mapped_column(JSON, default=list)
    courses: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String, default="draft")  # draft | open | closed
    closes_at: Mapped[str | None] = mapped_column(String, nullable=True)
    created_by: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    opened_at: Mapped[str | None] = mapped_column(String, nullable=True)


class TracerResponseORM(Base):
    """One graduate's answers to one tracer study (editable while it is open)."""

    __tablename__ = "tracer_responses"
    __table_args__ = (UniqueConstraint("study_id", "user_id", name="uq_tracer_response"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    study_id: Mapped[str] = mapped_column(ForeignKey("tracer_studies.id"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    # Snapshot at answer time so results stay stable if the profile changes
    course: Mapped[str] = mapped_column(String, default="")
    graduation_year: Mapped[str] = mapped_column(String, default="")
    employment_status: Mapped[str] = mapped_column(String, nullable=False)
    employer_name: Mapped[str] = mapped_column(String, default="")
    sector: Mapped[str] = mapped_column(String, default="")
    job_title: Mapped[str] = mapped_column(String, default="")
    salary_band: Mapped[str] = mapped_column(String, default="")
    months_to_first_job: Mapped[int | None] = mapped_column(Integer, nullable=True)
    related_to_course: Mapped[str] = mapped_column(String, default="")
    internship_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    skills_gaps: Mapped[str] = mapped_column(Text, default="")
    comments: Mapped[str] = mapped_column(Text, default="")
    submitted_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class NoteORM(Base):
    """A private note about a person or an application.

    Office notes (org_id NULL) are seen only by the placement office;
    employer notes only by members of that organisation. The person the
    note is about never sees it.
    """

    __tablename__ = "notes"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    subject_type: Mapped[str] = mapped_column(String, nullable=False)  # user | application | job_application
    subject_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    org_id: Mapped[str | None] = mapped_column(String, index=True, nullable=True)
    author_id: Mapped[str] = mapped_column(String, nullable=False)
    author_name: Mapped[str] = mapped_column(String, default="")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)


class PollORM(Base):
    """A quick one-question poll from the placement office to chosen groups."""

    __tablename__ = "polls"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    question: Mapped[str] = mapped_column(String, nullable=False)
    options: Mapped[list] = mapped_column(JSON, default=list)  # [{"id": "a", "text": "..."}]
    audience_roles: Mapped[list] = mapped_column(JSON, default=list)  # student | jobseeker | employer
    courses: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String, default="open")  # open | closed
    closes_at: Mapped[str | None] = mapped_column(String, nullable=True)
    results_to_voters: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class PollVoteORM(Base):
    """One vote per person per poll."""

    __tablename__ = "poll_votes"
    __table_args__ = (UniqueConstraint("poll_id", "user_id", name="uq_poll_vote"),)

    id: Mapped[str] = mapped_column(String, primary_key=True)
    poll_id: Mapped[str] = mapped_column(ForeignKey("polls.id"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    option_id: Mapped[str] = mapped_column(String, nullable=False)
    role: Mapped[str] = mapped_column(String, default="")
    course: Mapped[str] = mapped_column(String, default="")
    created_at: Mapped[str] = mapped_column(String, nullable=False)


class CareerPathORM(Base):
    """A career guide: where a course can lead and how to get there.

    Managed by the placement office; starter guides are added once when the
    table is empty.
    """

    __tablename__ = "career_paths"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="")
    courses: Mapped[list] = mapped_column(JSON, default=list)
    skills: Mapped[list] = mapped_column(JSON, default=list)
    roles: Mapped[list] = mapped_column(JSON, default=list)
    sectors: Mapped[list] = mapped_column(JSON, default=list)
    steps: Mapped[list] = mapped_column(JSON, default=list)
    published: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[str] = mapped_column(String, default="system")
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str] = mapped_column(String, nullable=False)
