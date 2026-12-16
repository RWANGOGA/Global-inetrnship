"""Database engine and session.

One engine is built from settings at import time (connection creation is lazy,
so importing this module does not open a socket). SQLite in-memory uses a
StaticPool so the single connection — and its data — survives across sessions,
which is what lets the test harness reuse an in-memory database.
"""
import os

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import NullPool, StaticPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


def _build_engine(url: str):
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url:
            kwargs["poolclass"] = StaticPool
        return create_engine(url, **kwargs)
    if _serverless(url):
        # Neon (and other scale-to-zero Postgres) bills compute while any
        # connection is open. A normal pool keeps a few connections open
        # forever, so the database never sleeps. NullPool closes each
        # connection when the request ends; with Neon's pooled endpoint
        # ("-pooler" in the host) reconnecting costs a few milliseconds.
        return create_engine(url, poolclass=NullPool)
    return create_engine(url, pool_pre_ping=True, pool_recycle=300)


def _serverless(url: str) -> bool:
    mode = os.getenv("DB_POOL", "").lower()
    if mode in ("null", "none", "off"):
        return True
    if mode in ("queue", "pool", "on"):
        return False
    return "neon.tech" in url or "neon.build" in url


engine = _build_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session():
    """FastAPI dependency yielding a per-request session."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def ensure_schema() -> None:
    """Idempotent, additive column migrations for already-created tables.

    ``Base.metadata.create_all`` only creates missing tables — it never alters
    an existing one, so a column added to the ORM after a database already
    exists (here: ``users.org_id`` for the R1d token-derived identity) would
    otherwise be absent and every users query would fail. We check the actual
    schema and add just the missing column. Fresh SQLite test databases get the
    column from create_all, so this is a no-op there; only long-lived Postgres
    (Neon) is patched.
    """
    inspector = inspect(engine)
    if "users" not in inspector.get_table_names():
        return
    existing = {c["name"] for c in inspector.get_columns("users")}
    statements = []
    if "org_id" not in existing:
        statements.append("ALTER TABLE users ADD COLUMN org_id VARCHAR")
    if "placements" in inspector.get_table_names():
        placement_columns = {
            c["name"] for c in inspector.get_columns("placements")
        }
        additions = {
            "review_status": "VARCHAR DEFAULT 'approved'",
            "published_at": "VARCHAR DEFAULT ''",
            "closes_at": "VARCHAR DEFAULT ''",
            "starts_at": "VARCHAR DEFAULT ''",
            "requirements": "JSON",
            "review_reason": "TEXT DEFAULT ''",
            "opportunity_type": "VARCHAR DEFAULT 'internship'",
            "duration_hours": "INTEGER",
            "budget_range": "VARCHAR",
            "milestones": "JSON",
            "remote_ok": "BOOLEAN",
            "salary_range": "VARCHAR",
            "probation_period": "VARCHAR",
            "training_included": "BOOLEAN",
            "career_path": "TEXT",
            "skills_required": "JSON",
        }
        statements.extend(
            f"ALTER TABLE placements ADD COLUMN {name} {definition}"
            for name, definition in additions.items()
            if name not in placement_columns
        )
    if "jobs" in inspector.get_table_names():
        job_columns = {c["name"] for c in inspector.get_columns("jobs")}
        job_additions = {
            "review_status": "VARCHAR DEFAULT 'approved'",
            "published_at": "VARCHAR DEFAULT ''",
            "review_reason": "TEXT DEFAULT ''",
        }
        statements.extend(
            f"ALTER TABLE jobs ADD COLUMN {name} {definition}"
            for name, definition in job_additions.items()
            if name not in job_columns
        )
    if "users" in inspector.get_table_names():
        user_columns = {c["name"] for c in inspector.get_columns("users")}
        user_additions = {
            "personal_email": "VARCHAR",
            "graduated": "BOOLEAN DEFAULT FALSE",
            "graduated_at": "VARCHAR",
        }
        statements.extend(
            f"ALTER TABLE users ADD COLUMN {name} {definition}"
            for name, definition in user_additions.items()
            if name not in user_columns
        )

    if "direct_chats" in inspector.get_table_names():
        dc_columns = {c["name"] for c in inspector.get_columns("direct_chats")}
        dc_additions = {
            "user1_last_read_at": "VARCHAR",
            "user2_last_read_at": "VARCHAR",
            "user1_delivered_at": "VARCHAR",
            "user2_delivered_at": "VARCHAR",
            "status": "VARCHAR DEFAULT 'active'",
            "requested_by": "VARCHAR",
        }
        statements.extend(
            f"ALTER TABLE direct_chats ADD COLUMN {name} {definition}"
            for name, definition in dc_additions.items()
            if name not in dc_columns
        )

    # Chat: delivery cursors, attachments, mentions, presence & privacy.
    for table, additions in (
        ("group_participants", {"last_delivered_at": "VARCHAR"}),
        ("chat_messages", {"attachment_id": "VARCHAR", "mentions": "JSON DEFAULT '[]'", "deleted_by": "VARCHAR DEFAULT ''"}),
        ("user_chat_settings", {"last_seen_at": "VARCHAR", "show_last_seen": "BOOLEAN DEFAULT TRUE", "read_receipts": "BOOLEAN DEFAULT TRUE"}),
    ):
        if table in inspector.get_table_names():
            have = {c["name"] for c in inspector.get_columns(table)}
            statements.extend(
                f"ALTER TABLE {table} ADD COLUMN {name} {definition}"
                for name, definition in additions.items()
                if name not in have
            )

    if "organisations" in inspector.get_table_names():
        org_columns = {c["name"] for c in inspector.get_columns("organisations")}
        org_additions = {
            "billing_email": "VARCHAR",
            "tax_id": "VARCHAR",
            "billing_address": "JSON DEFAULT '{}'",
            "owner_id": "VARCHAR",
            "created_at": "VARCHAR DEFAULT ''",
            "is_active": "BOOLEAN DEFAULT TRUE",
        }
        statements.extend(
            f"ALTER TABLE organisations ADD COLUMN {name} {definition}"
            for name, definition in org_additions.items()
            if name not in org_columns
        )
    if "subscriptions" in inspector.get_table_names():
        sub_columns = {c["name"] for c in inspector.get_columns("subscriptions")}
        sub_additions = {
            "status": "VARCHAR DEFAULT 'active'",
            "current_period_start": "TIMESTAMP",
            "current_period_end": "TIMESTAMP",
            "cancel_at_period_end": "BOOLEAN DEFAULT FALSE",
            "trial_end": "TIMESTAMP",
            "payment_gateway": "VARCHAR",
            "gateway_customer_id": "VARCHAR",
            "gateway_subscription_id": "VARCHAR",
        }
        statements.extend(
            f"ALTER TABLE subscriptions ADD COLUMN {name} {definition}"
            for name, definition in sub_additions.items()
            if name not in sub_columns
        )
    for table in ("invoices", "transactions"):
        if table in inspector.get_table_names():
            columns = {c["name"]: c for c in inspector.get_columns(table)}
            if "user_id" not in columns:
                statements.append(f"ALTER TABLE {table} ADD COLUMN user_id VARCHAR")
            if engine.dialect.name == "postgresql" and "org_id" in columns and not columns["org_id"]["nullable"]:
                statements.append(f"ALTER TABLE {table} ALTER COLUMN org_id DROP NOT NULL")
    if "student_documents" in inspector.get_table_names():
        doc_columns = {c["name"] for c in inspector.get_columns("student_documents")}
        if "is_public" not in doc_columns:
            statements.append("ALTER TABLE student_documents ADD COLUMN is_public BOOLEAN DEFAULT FALSE")
        if "author_role" not in doc_columns:
            statements.append("ALTER TABLE student_documents ADD COLUMN author_role VARCHAR DEFAULT 'student'")
        if "author_id" not in doc_columns:
            statements.append("ALTER TABLE student_documents ADD COLUMN author_id VARCHAR")
    for table in ("applications", "job_applications"):
        if table in inspector.get_table_names():
            columns = {c["name"] for c in inspector.get_columns(table)}
            if "stage" not in columns:
                statements.append(
                    f"ALTER TABLE {table} ADD COLUMN stage VARCHAR DEFAULT 'applied'"
                )
            if table == "applications" and "requirements_flag" not in columns:
                statements.append("ALTER TABLE applications ADD COLUMN requirements_flag TEXT DEFAULT ''")
    if "interviews" in inspector.get_table_names():
        interview_columns = {c["name"] for c in inspector.get_columns("interviews")}
        if "application_id" not in interview_columns:
            statements.append("ALTER TABLE interviews ADD COLUMN application_id VARCHAR")
        # AI interviews
        for column, ddl in (
            ("kind", "VARCHAR DEFAULT 'human'"),
            ("deadline", "VARCHAR"),
            ("questions", "JSON DEFAULT '[]'"),
            ("criteria", "JSON DEFAULT '[]'"),
            ("answer_seconds", "INTEGER DEFAULT 120"),
            ("report", "JSON DEFAULT '{}'"),
            ("started_at", "VARCHAR"),
            ("completed_at", "VARCHAR"),
            # Human final decision + live conversation state
            ("decision", "VARCHAR DEFAULT ''"),
            ("decision_note", "TEXT DEFAULT ''"),
            ("decided_by", "VARCHAR"),
            ("decided_at", "VARCHAR"),
            ("live", "JSON DEFAULT '{}'"),
        ):
            if column not in interview_columns:
                statements.append(f"ALTER TABLE interviews ADD COLUMN {column} {ddl}")
    if "interview_answers" in inspector.get_table_names():
        answer_columns = {c["name"] for c in inspector.get_columns("interview_answers")}
        if "reaction" not in answer_columns:
            statements.append("ALTER TABLE interview_answers ADD COLUMN reaction TEXT DEFAULT ''")
    if "student_profiles" in inspector.get_table_names():
        profile_columns = {c["name"] for c in inspector.get_columns("student_profiles")}
        if "skills_confidence" not in profile_columns:
            statements.append("ALTER TABLE student_profiles ADD COLUMN skills_confidence JSON DEFAULT '{}'")
        if "skills_source" not in profile_columns:
            statements.append("ALTER TABLE student_profiles ADD COLUMN skills_source JSON DEFAULT '{}'")
    # New tables - create if not exists (handled by create_all, but we check here for completeness)
    new_tables = ["invoices", "transactions", "student_usage", "payment_gateways"]
    for table in new_tables:
        if table not in inspector.get_table_names():
            # Table will be created by create_all
            pass
    
    if statements:
        with engine.begin() as conn:
            for statement in statements:
                conn.execute(text(statement))
