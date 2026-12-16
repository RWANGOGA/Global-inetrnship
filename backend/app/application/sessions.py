"""Server-side session control: sign out one session or every session.

Tokens are stateless JWTs, so signing out used to only forget the token in the
browser — a copied token kept working for a week. Revoked token ids and a
per-user cutoff make sign-out real.
"""
from __future__ import annotations

import time

from sqlalchemy.orm import Session

from app.infrastructure.orm import RevokedTokenORM, SessionCutoffORM


def is_revoked(session: Session, payload: dict) -> bool:
    jti = payload.get("jti")
    if jti and session.get(RevokedTokenORM, jti) is not None:
        return True
    cutoff = session.get(SessionCutoffORM, payload.get("sub"))
    if cutoff is None:
        return False
    issued_ms = int(payload.get("iatm") or int(payload.get("iat", 0)) * 1000)
    return issued_ms <= cutoff.not_before


def revoke(session: Session, payload: dict) -> None:
    jti = payload.get("jti")
    if not jti:
        return
    now = int(time.time())
    # Housekeeping: forget revocations whose tokens have expired anyway.
    session.query(RevokedTokenORM).filter(RevokedTokenORM.expires_at < now).delete()
    if session.get(RevokedTokenORM, jti) is None:
        exp = payload.get("exp")
        session.add(RevokedTokenORM(jti=jti, user_id=str(payload.get("sub")), expires_at=int(exp) if exp else now + 86400))
    session.commit()


def revoke_all(session: Session, user_id: str) -> None:
    now = int(time.time() * 1000)
    row = session.get(SessionCutoffORM, user_id)
    if row is None:
        session.add(SessionCutoffORM(user_id=user_id, not_before=now))
    else:
        row.not_before = now
    session.commit()
    # Tokens issued at or before the cutoff millisecond count as signed out.
    # Callers often mint a fresh token for the current device right after this
    # (change password, "sign out other devices"); on a fast machine that can
    # land in the same millisecond and be signed out too. Let the clock pass.
    while int(time.time() * 1000) <= now:
        time.sleep(0.0005)
