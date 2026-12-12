"""Automatic document verification: run checks, store the report, plug in registries.

Providers
---------
Every source of evidence is a provider with the same small interface, so the
APIs of other bodies (NIRA for national IDs, university registries for
transcripts and student IDs) can be added later without touching the review
screen:

* ``BuiltInChecks`` — the offline checks in ``app.domain.document_checks``.
* ``RegistryProvider`` — calls an external verification API when its URL is
  configured (``VERIFY_NIRA_URL`` / ``VERIFY_UNIVERSITY_URL`` with matching
  ``*_KEY``). Until then it reports "not connected" so reviewers know the
  check exists but did not run.

Contract for an external registry (JSON over HTTPS, bearer key)::

    POST {url}
    {"document_type": "national_id", "identifiers": {"nin": ["CF0..."]},
     "full_name": "Amina Nakato", "university": "Makerere University"}
    → {"status": "match" | "mismatch" | "not_found", "detail": "…"}

The report is advice. Only an administrator can verify or reject.
"""
from __future__ import annotations

import hashlib
import os
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Protocol

from sqlalchemy.orm import Session

from app.domain.document_checks import TYPE_LABEL, Check, DuplicateHit, Expectations, Report, _conclude, analyse
from app.infrastructure.orm import DocumentCheckORM, StudentDocumentORM, StudentProfileORM, UserORM


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class VerificationContext:
    def __init__(self, document: StudentDocumentORM, expect: Expectations, report: Report):
        self.document = document
        self.expect = expect
        self.report = report


class VerificationProvider(Protocol):
    name: str

    def applies(self, document_type: str) -> bool: ...

    def run(self, ctx: VerificationContext) -> list[Check]: ...


class RegistryProvider:
    """External registry adapter. Disabled until its URL is configured."""

    def __init__(self, name: str, label: str, types: tuple[str, ...], env_prefix: str):
        self.name = name
        self.label = label
        self.types = types
        self.url = os.environ.get(f"{env_prefix}_URL", "").strip()
        self.key = os.environ.get(f"{env_prefix}_KEY", "").strip()

    def applies(self, document_type: str) -> bool:
        return document_type in self.types

    def run(self, ctx: VerificationContext) -> list[Check]:
        if not self.url:
            return [Check(self.name, self.label, "info", "Not connected yet — this registry check will run automatically once the API is configured.", source=self.name)]
        identifiers = ctx.report.extracted.get("identifiers", {})
        if not identifiers:
            return [Check(self.name, self.label, "info", "No identifier was found to look up.", source=self.name)]
        try:
            import httpx

            response = httpx.post(
                self.url,
                json={
                    "document_type": ctx.document.document_type,
                    "identifiers": identifiers,
                    "full_name": ctx.expect.full_name,
                    "university": ctx.expect.university,
                },
                headers={"Authorization": f"Bearer {self.key}"} if self.key else {},
                timeout=5.0,
            )
            response.raise_for_status()
            data = response.json()
        except Exception as exc:  # network or contract error: never block review
            return [Check(self.name, self.label, "info", f"Registry unreachable ({type(exc).__name__}); check manually.", source=self.name)]
        status = str(data.get("status", "")).lower()
        detail = str(data.get("detail", ""))[:300]
        if status == "match":
            return [Check(self.name, self.label, "pass", detail or "The registry confirms these details.", source=self.name)]
        if status == "mismatch":
            return [Check(self.name, self.label, "fail", detail or "The registry's record does not match.", True, source=self.name)]
        return [Check(self.name, self.label, "warn", detail or "No record found in the registry.", source=self.name)]


def default_providers() -> list[VerificationProvider]:
    return [
        RegistryProvider("nira", "NIRA national ID registry", ("national_id",), "VERIFY_NIRA"),
        RegistryProvider("university_registry", "University records", ("transcript", "student_id"), "VERIFY_UNIVERSITY"),
    ]


class DocumentVerificationService:
    def __init__(self, session: Session, providers: list[VerificationProvider] | None = None):
        self.session = session
        self.providers = default_providers() if providers is None else providers

    # -- inputs --------------------------------------------------------------

    def _expectations(self, user_id: str) -> Expectations:
        user = self.session.get(UserORM, user_id)
        profile = self.session.get(StudentProfileORM, user_id)
        return Expectations(
            full_name=(user.name if user else "") or "",
            email=(user.email if user else "") or "",
            university=(profile.university if profile else "") or "",
            course=(profile.course if profile else "") or "",
            cgpa=(profile.cgpa if profile and profile.cgpa else None),
        )

    def _duplicates(self, document: StudentDocumentORM, digest: str) -> list[DuplicateHit]:
        hits = []
        others = (
            self.session.query(DocumentCheckORM)
            .filter(DocumentCheckORM.sha256 == digest, DocumentCheckORM.document_id != document.id)
            .all()
        )
        for other in others:
            owner = self.session.get(UserORM, other.user_id)
            hits.append(DuplicateHit(other.document_id, other.user_id, owner.name if owner else "", other.document_type,
                                     same_owner=other.user_id == document.user_id,
                                     uploaded_later=(other.document_uploaded_at or "") > (document.uploaded_at or "")))
        return hits

    # -- running -------------------------------------------------------------------

    def run(self, document: StudentDocumentORM) -> DocumentCheckORM:
        content = document.content or b""
        digest = hashlib.sha256(content).hexdigest()
        expect = self._expectations(document.user_id)
        report = analyse(
            content=content,
            content_type=document.content_type,
            document_type=document.document_type,
            filename=document.filename,
            expect=expect,
            duplicates=self._duplicates(document, digest),
        )
        used = ["built-in"]
        ctx = VerificationContext(document, expect, report)
        extra: list[Check] = []
        for provider in self.providers:
            if provider.applies(document.document_type):
                extra.extend(provider.run(ctx))
                used.append(provider.name)
        if extra:
            report = _conclude(report.checks + extra, report.text_available, report.detected_type, report.extracted,
                               TYPE_LABEL.get(document.document_type, document.document_type.replace("_", " ")))

        row = self.session.get(DocumentCheckORM, document.id)
        if row is None:
            row = DocumentCheckORM(document_id=document.id, user_id=document.user_id)
            self.session.add(row)
        row.user_id = document.user_id
        row.document_type = document.document_type
        row.sha256 = digest
        row.document_uploaded_at = document.uploaded_at or ""
        row.recommendation = report.recommendation
        row.score = report.score
        row.summary = report.summary
        row.checks = [asdict(c) for c in report.checks]
        row.extracted = report.extracted
        row.providers = used
        row.run_at = _now()
        self.session.commit()
        return row

    def latest(self, document: StudentDocumentORM, *, refresh: bool = False) -> DocumentCheckORM:
        row = self.session.get(DocumentCheckORM, document.id)
        stale = row is None or row.document_uploaded_at != (document.uploaded_at or "")
        return self.run(document) if (refresh or stale) else row

    def ensure_reports(self, documents: list[StudentDocumentORM], limit: int = 50) -> int:
        """Create missing or stale reports (bounded so one request stays fast)."""
        done = 0
        for document in documents:
            if done >= limit:
                break
            row = self.session.get(DocumentCheckORM, document.id)
            if row is None or row.document_uploaded_at != (document.uploaded_at or ""):
                self.run(document)
                done += 1
        return done
