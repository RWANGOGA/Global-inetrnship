"""Startup clean-up: bring stored placement requirements onto the shared rules.

Older rows were saved as free text ("CGPA 3.2+", "Immunisation card",
"Recommendation letter") that eligibility silently skipped. Each start this
rewrites any such row to the canonical values once and writes one action-log
entry listing what changed, so the placement office can review it. Rows that
are already clean are left untouched, so it is a no-op after the first run.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy.orm import Session

from app.domain.requirements import DOCUMENT_TYPES, canonical_grade, doc_key
from app.domain.values import GRADE_RANK
from app.infrastructure.orm import AdminActionLogORM, PlacementORM


def _fix_grade(value: str) -> str:
    key = canonical_grade(value)
    if key is not None:
        return key
    # "CGPA 3.2+" -> the closest band that is at least as strict.
    m = re.search(r"(\d(?:\.\d{1,2})?)", value or "")
    if m:
        wanted = float(m.group(1))
        stricter = sorted((t, k) for k, t in GRADE_RANK.items() if t >= wanted)
        if stricter:
            return stricter[0][1]
    return ""


def normalize_placement_requirements(session: Session) -> int:
    changes: list[dict] = []
    for row in session.query(PlacementORM).all():
        before = {"grade": row.grade or "", "docs": list(row.docs or []), "courses": list(row.courses or [])}
        grade = _fix_grade(row.grade or "")
        docs: list[str] = []
        dropped: list[str] = []
        for label in row.docs or []:
            key = doc_key(label)
            if key is None:
                if str(label).strip():
                    dropped.append(str(label))
                continue
            if DOCUMENT_TYPES[key] not in docs:
                docs.append(DOCUMENT_TYPES[key])
        seen: dict[str, str] = {}
        for course in row.courses or []:
            text = re.sub(r"\s+", " ", str(course or "")).strip()
            if text:
                seen.setdefault(text.lower(), text)
        courses = list(seen.values())
        after = {"grade": grade, "docs": docs, "courses": courses}
        if after != before:
            row.grade, row.docs, row.courses = grade, docs, courses
            changes.append({"placement_id": row.id, "title": row.title, "before": before,
                            "after": after, "dropped_documents": dropped})
    if changes:
        session.add(
            AdminActionLogORM(
                id=uuid4().hex,
                admin_id="system",
                admin_email="system",
                action="requirements_cleanup",
                reason=f"Requirements on {len(changes)} placement(s) were converted to the standard grades and documents",
                details=json.dumps(changes),
                created_at=datetime.now(timezone.utc).isoformat(),
            )
        )
        session.commit()
    return len(changes)


def clean_profile_courses(session: Session) -> int:
    """Fix course names saved with resume notes ("Computer Science (third year) | ...")."""
    from app.domain.requirements import clean_course_name
    from app.infrastructure.orm import StudentProfileORM

    fixed = 0
    for prof in session.query(StudentProfileORM).all():
        cleaned = clean_course_name(prof.course or "")
        if prof.course and cleaned != prof.course:
            prof.course = cleaned
            fixed += 1
    if fixed:
        session.commit()
    return fixed
