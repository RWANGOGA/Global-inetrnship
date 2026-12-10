"""Notification use cases: in-app feed, email delivery, preferences.

Every producer (application submitted, status changed, document verified,
invoice paid, saved-search alert, interview scheduled) calls ``notify`` with
plain ids and text. The service owns de-duplication, preference checks and
the email side effect, so routers stay thin and never talk to SMTP.
"""
from __future__ import annotations

from datetime import datetime
from typing import Iterable
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.infrastructure.email import EmailSender, build_email_sender
from app.infrastructure.orm import (
    NotificationORM,
    NotificationPreferenceORM,
    UserORM,
)


def _now() -> str:
    return datetime.utcnow().isoformat()


class NotificationService:
    def __init__(
        self,
        session: Session,
        *,
        sender: EmailSender | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._session = session
        self._settings = settings or get_settings()
        self._sender = sender or build_email_sender(self._settings)

    # ---- preferences -----------------------------------------------------

    def preferences(self, user_id: str) -> NotificationPreferenceORM:
        row = self._session.get(NotificationPreferenceORM, user_id)
        if row is None:
            row = NotificationPreferenceORM(
                user_id=user_id,
                in_app_enabled=True,
                email_enabled=True,
                digest_frequency="instant",
                updated_at=_now(),
            )
            self._session.add(row)
            self._session.commit()
        return row

    def update_preferences(
        self,
        user_id: str,
        *,
        in_app_enabled: bool | None = None,
        email_enabled: bool | None = None,
        digest_frequency: str | None = None,
    ) -> NotificationPreferenceORM:
        row = self.preferences(user_id)
        if in_app_enabled is not None:
            row.in_app_enabled = in_app_enabled
        if email_enabled is not None:
            row.email_enabled = email_enabled
        if digest_frequency is not None:
            if digest_frequency not in ("instant", "daily", "weekly", "off"):
                raise ValueError("digest_frequency must be instant, daily, weekly or off")
            row.digest_frequency = digest_frequency
        row.updated_at = _now()
        self._session.commit()
        return row

    # ---- create ----------------------------------------------------------

    def notify(
        self,
        *,
        user_id: str,
        title: str,
        body: str = "",
        kind: str = "system",
        link: str = "",
        dedupe_key: str | None = None,
        email: bool = True,
    ) -> NotificationORM | None:
        prefs = self.preferences(user_id)

        if dedupe_key:
            existing = (
                self._session.query(NotificationORM)
                .filter_by(user_id=user_id, dedupe_key=dedupe_key)
                .first()
            )
            if existing is not None:
                return existing

        if not prefs.in_app_enabled and not prefs.email_enabled:
            return None

        row = NotificationORM(
            id=f"ntf_{uuid4().hex}",
            user_id=user_id,
            kind=kind,
            title=title,
            body=body,
            link=link,
            read_at=None if prefs.in_app_enabled else _now(),
            dedupe_key=dedupe_key,
            created_at=_now(),
        )
        self._session.add(row)
        self._session.commit()

        if email and prefs.email_enabled and prefs.digest_frequency == "instant":
            self._deliver_email(row)
        return row

    def notify_many(self, user_ids: Iterable[str], **kwargs) -> list[NotificationORM]:
        created = []
        for user_id in dict.fromkeys(uid for uid in user_ids if uid):
            row = self.notify(user_id=user_id, **kwargs)
            if row is not None:
                created.append(row)
        return created

    def _deliver_email(self, row: NotificationORM) -> None:
        user = self._session.get(UserORM, row.user_id)
        if user is None or not user.email:
            return
        link = row.link or ""
        if link.startswith("/"):
            link = f"{self._settings.frontend_base_url.rstrip('/')}{link}"
        text = row.body or row.title
        if link:
            text = f"{text}\n\nOpen BrighterWorks: {link}"
        ok = self._sender.send(
            to=user.email,
            subject=row.title,
            text=text,
            html=(
                f"<p>{row.body or row.title}</p>"
                + (f'<p><a href="{link}">Open BrighterWorks</a></p>' if link else "")
            ),
        )
        if ok:
            row.emailed_at = _now()
            self._session.commit()

    # ---- read ------------------------------------------------------------

    def list_for_user(
        self, user_id: str, *, unread_only: bool = False, limit: int = 50
    ) -> list[NotificationORM]:
        query = self._session.query(NotificationORM).filter_by(user_id=user_id)
        if unread_only:
            query = query.filter(NotificationORM.read_at.is_(None))
        return (
            query.order_by(NotificationORM.created_at.desc())
            .limit(max(1, min(limit, 200)))
            .all()
        )

    def unread_count(self, user_id: str) -> int:
        return (
            self._session.query(NotificationORM)
            .filter_by(user_id=user_id, read_at=None)
            .count()
        )

    def mark_read(self, user_id: str, notification_id: str) -> NotificationORM | None:
        row = (
            self._session.query(NotificationORM)
            .filter_by(id=notification_id, user_id=user_id)
            .first()
        )
        if row is None:
            return None
        if row.read_at is None:
            row.read_at = _now()
            self._session.commit()
        return row

    def mark_all_read(self, user_id: str) -> int:
        rows = (
            self._session.query(NotificationORM)
            .filter_by(user_id=user_id, read_at=None)
            .all()
        )
        now = _now()
        for row in rows:
            row.read_at = now
        if rows:
            self._session.commit()
        return len(rows)
