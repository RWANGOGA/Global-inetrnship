"""Sign-in throttling, password rules and one-time reset links.

* Sign-in: 5 wrong passwords for an account within 15 minutes locks that
  account's sign-in for 15 minutes (doubling on repeat, up to 2 hours);
  30 failures from one network address within 15 minutes locks that address.
  Unknown emails are counted the same way, so the limit reveals nothing.
* Passwords: at least 8 characters, not all digits, not a common password,
  not the email.
* Reset links: random 32-byte secret, only its SHA-256 stored, valid 24 hours,
  single use. Using one signs out every session of the account.
"""
from __future__ import annotations

import hashlib
import math
import secrets
import time
from uuid import uuid4

from sqlalchemy.orm import Session

from app.infrastructure.orm import LoginThrottleORM, PasswordResetORM

WINDOW = 15 * 60
ACCOUNT_LIMIT = 5
IP_LIMIT = 30
BASE_LOCK = 15 * 60
MAX_LOCK = 2 * 60 * 60
RESET_TTL = 24 * 60 * 60

COMMON = {
    "password", "password1", "password123", "12345678", "123456789", "1234567890", "qwerty123",
    "qwertyuiop", "iloveyou", "11111111", "00000000", "abc12345", "letmein1", "welcome1",
    "admin123", "uganda123", "makerere", "brighterworks",
}


class TooManyAttempts(Exception):
    def __init__(self, seconds: int):
        self.seconds = max(1, seconds)
        minutes = math.ceil(self.seconds / 60)
        super().__init__(
            f"Too many failed sign-in attempts. Try again in {minutes} minute{'s' if minutes != 1 else ''}."
        )


def password_problem(password: str, email: str = "") -> str | None:
    """Why a new password is not acceptable, or None."""
    if len(password) < 8:
        return "Use at least 8 characters."
    if len(password) > 128:
        return "Use at most 128 characters."
    if password.isdigit():
        return "Don't use only numbers."
    if password.lower() in COMMON:
        return "That password is too common. Choose another."
    local = email.split("@")[0].lower() if email else ""
    if local and len(local) >= 4 and local in password.lower():
        return "Don't include your email name in the password."
    return None


# ---- sign-in throttling ----------------------------------------------------------


def _row(session: Session, key: str, now: int) -> LoginThrottleORM:
    row = session.get(LoginThrottleORM, key)
    if row is None:
        row = LoginThrottleORM(key=key, failures=0, window_start=now, locked_until=0, lockouts=0)
        session.add(row)
    return row


def check_allowed(session: Session, email: str, ip: str) -> None:
    now = int(time.time())
    for key in (f"acct:{email}", f"ip:{ip}"):
        row = session.get(LoginThrottleORM, key)
        if row is not None and row.locked_until > now:
            raise TooManyAttempts(row.locked_until - now)


def record_failure(session: Session, email: str, ip: str) -> None:
    now = int(time.time())
    for key, limit in ((f"acct:{email}", ACCOUNT_LIMIT), (f"ip:{ip}", IP_LIMIT)):
        row = _row(session, key, now)
        if now - row.window_start > WINDOW:
            row.failures, row.window_start = 0, now
        row.failures += 1
        if row.failures >= limit:
            lock = min(BASE_LOCK * (2 ** row.lockouts), MAX_LOCK)
            row.locked_until = now + lock
            row.lockouts += 1
            row.failures = 0
            row.window_start = now
    session.commit()


def record_success(session: Session, email: str) -> None:
    row = session.get(LoginThrottleORM, f"acct:{email}")
    if row is not None:
        session.delete(row)
        session.commit()


def clear_account_lock(session: Session, email: str) -> None:
    row = session.get(LoginThrottleORM, f"acct:{email}")
    if row is not None:
        session.delete(row)
        session.commit()


# ---- reset links --------------------------------------------------------------------


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def create_reset(session: Session, user_id: str, created_by: str) -> str:
    """Create a reset link secret (returned once, never stored in clear)."""
    now = int(time.time())
    # One live link per account: older unused links stop working.
    for old in session.query(PasswordResetORM).filter_by(user_id=user_id, used_at=None).all():
        old.used_at = now
    secret = secrets.token_urlsafe(32)
    session.add(PasswordResetORM(
        id=uuid4().hex, token_hash=_hash(secret), user_id=user_id, created_by=created_by,
        created_at=now, expires_at=now + RESET_TTL,
    ))
    session.commit()
    return secret


def find_reset(session: Session, secret: str) -> PasswordResetORM | None:
    if not secret or len(secret) > 200:
        return None
    row = session.query(PasswordResetORM).filter_by(token_hash=_hash(secret)).first()
    if row is None or row.used_at is not None or row.expires_at <= int(time.time()):
        return None
    return row


def mark_used(session: Session, row: PasswordResetORM) -> None:
    row.used_at = int(time.time())
    session.commit()
