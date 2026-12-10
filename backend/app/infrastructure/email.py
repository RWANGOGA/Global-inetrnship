"""Transactional email adapters.

One tiny port so the application layer never imports ``smtplib``. With no
SMTP host configured the console sender logs the message and returns success,
which keeps development and the automated test suite offline. Production
supplies SMTP credentials through the environment.
"""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage
from typing import Protocol

from app.core.config import Settings, get_settings

logger = logging.getLogger("brighterworks.email")


class EmailSender(Protocol):
    def send(
        self, *, to: str, subject: str, text: str, html: str | None = None
    ) -> bool: ...


class ConsoleEmailSender:
    """Development sender: records the message in the log, never the network."""

    def send(
        self, *, to: str, subject: str, text: str, html: str | None = None
    ) -> bool:
        logger.info("email to=%s subject=%s body=%s", to, subject, text)
        return True


class SmtpEmailSender:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def send(
        self, *, to: str, subject: str, text: str, html: str | None = None
    ) -> bool:
        message = EmailMessage()
        message["From"] = self._settings.email_from
        message["To"] = to
        message["Subject"] = subject
        message.set_content(text)
        if html:
            message.add_alternative(html, subtype="html")

        try:
            with smtplib.SMTP(
                self._settings.smtp_host, self._settings.smtp_port, timeout=10
            ) as client:
                if self._settings.smtp_use_tls:
                    client.starttls()
                if self._settings.smtp_username:
                    client.login(
                        self._settings.smtp_username, self._settings.smtp_password
                    )
                client.send_message(message)
            return True
        except Exception:  # a failed email must never fail the business action
            logger.exception("email delivery failed to=%s subject=%s", to, subject)
            return False


def build_email_sender(settings: Settings | None = None) -> EmailSender:
    settings = settings or get_settings()
    if settings.is_email_configured:
        return SmtpEmailSender(settings)
    return ConsoleEmailSender()
