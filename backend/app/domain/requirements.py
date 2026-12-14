"""Placement requirement rules shared by the employer form, the admin editor,
eligibility on apply, matching and the startup clean-up.

One vocabulary for grades and documents means a requirement an employer can
save is always one the server can actually check — nothing is silently skipped.
"""
from __future__ import annotations

import re
from typing import Iterable, Optional

from app.domain.values import GRADE_RANK

# Document key -> label shown in the UI. Keys are the student upload types.
DOCUMENT_TYPES: dict[str, str] = {
    "transcript": "Transcript",
    "student_id": "Student ID",
    "national_id": "National ID",
    "recommendation": "Recommendation letter",
    "portfolio": "Portfolio",
    "testimonial": "Testimonial",
    "cv": "CV",
    "writing_sample": "Writing sample",
}

_DOC_ALIASES = {
    "recommendation_letter": "recommendation",
    "reference_letter": "recommendation",
    "letter_of_recommendation": "recommendation",
    "resume": "cv",
    "curriculum_vitae": "cv",
    "cv_resume": "cv",
    "academic_transcript": "transcript",
    "transcripts": "transcript",
    "student_id_card": "student_id",
    "national_id_card": "national_id",
    "nin": "national_id",
}

MAX_COURSES = 20
MAX_COURSE_LEN = 80
MAX_REQUIREMENTS = 20
MAX_REQUIREMENT_LEN = 200


class RequirementError(ValueError):
    """A requirement value the platform cannot check."""


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (value or "").strip().lower()).strip("_")


def doc_key(label: str) -> Optional[str]:
    """Map a stored or typed document label to its upload type (None if unknown)."""
    slug = _slug(label)
    if slug in DOCUMENT_TYPES:
        return slug
    return _DOC_ALIASES.get(slug)


def canonical_grade(label: str) -> Optional[str]:
    """The GRADE_RANK key a typed grade refers to; '' for none; None if unknown."""
    text = (label or "").strip()
    if not text:
        return ""
    lowered = text.lower()
    for key in GRADE_RANK:
        if key.lower() == lowered:
            return key
    # "3.0", "3.0+", "cgpa 3", "GPA 3.0+" -> the band with that exact threshold.
    m = re.fullmatch(r"(?:c?gpa\s*)?(\d(?:\.\d{1,2})?)\s*\+?", lowered)
    if m:
        value = float(m.group(1))
        for key, threshold in GRADE_RANK.items():
            if abs(threshold - value) < 1e-9:
                return key
    return None


def grade_threshold(label: str) -> float:
    """Minimum CGPA for a stored grade; 0.0 when there is no grade requirement."""
    key = canonical_grade(label)
    return GRADE_RANK.get(key, 0.0) if key else 0.0


_DEGREE_PREFIX = re.compile(
    r"^(?:(?:bachelor|bachelors|master|masters|diploma|certificate|degree)s?"
    r"(?:\s+of\s+(?:science|arts))?(?:\s+(?:in|of))?\s+"
    r"|(?:bsc|bs|ba|bed|bcom|bba|bit|bse|msc|ma|mba)\s+(?:in\s+)?)"
)


def clean_course_name(value: str) -> str:
    """A course name as a person would write it: drops notes such as
    "(third year)", "| expected graduation 2028" or "- Year 3" that resume
    text often carries."""
    text = str(value or "")
    text = re.split(r"\s*[|•·;]\s*|\s+[-–—]\s+", text)[0]
    text = re.sub(r"\(.*?(\)|$)", " ", text)
    text = re.sub(r"\b(?:year\s*\d|\d(?:st|nd|rd|th)\s*year|(?:first|second|third|fourth|final)\s+year|expected.*|graduat.*|\d{4})\b", " ", text, flags=re.I)
    return re.sub(r"\s+", " ", text).strip(" ,.-()")


def normalize_course(value: str) -> str:
    """Course name reduced for comparison: case, punctuation, '&', degree prefix."""
    text = clean_course_name(value).lower().replace("&", " and ")
    text = re.sub(r"[.\-,/()]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^([bm])\s(sc|a|com|ed)\b", r"\1\2", text)
    previous = None
    while previous != text:
        previous = text
        text = _DEGREE_PREFIX.sub("", text).strip()
    return text


def course_matches(student_course: str, accepted: Iterable[str]) -> bool:
    mine = normalize_course(student_course)
    if not mine:
        return False
    return any(mine == normalize_course(c) for c in accepted if c and c.strip())


def _clean_text_list(values: Iterable[str], *, limit: int, max_len: int, what: str) -> list[str]:
    seen: dict[str, str] = {}
    for raw in values or []:
        value = re.sub(r"\s+", " ", str(raw or "")).strip()
        if not value:
            continue
        if len(value) > max_len:
            raise RequirementError(f"Each {what} must be at most {max_len} characters")
        seen.setdefault(value.lower(), value)
    if len(seen) > limit:
        raise RequirementError(f"At most {limit} {what}s are allowed")
    return list(seen.values())


def clean_courses(values: Iterable[str]) -> list[str]:
    return _clean_text_list(values, limit=MAX_COURSES, max_len=MAX_COURSE_LEN, what="course")


def clean_requirements(values: Iterable[str]) -> list[str]:
    return _clean_text_list(values, limit=MAX_REQUIREMENTS, max_len=MAX_REQUIREMENT_LEN, what="requirement")


def clean_grade(value: str) -> str:
    key = canonical_grade(value)
    if key is None:
        raise RequirementError(
            f"Unknown minimum grade '{value}'. Choose one of: {', '.join(GRADE_RANK)}"
        )
    return key


def clean_docs(values: Iterable[str]) -> list[str]:
    keys: list[str] = []
    for raw in values or []:
        if not str(raw or "").strip():
            continue
        key = doc_key(str(raw))
        if key is None:
            raise RequirementError(
                f"Unknown document '{raw}'. Choose from: {', '.join(DOCUMENT_TYPES.values())}"
            )
        if key not in keys:
            keys.append(key)
    return [DOCUMENT_TYPES[k] for k in keys]


def required_doc_keys(docs: Iterable[str], testimonial: bool) -> set[str]:
    keys = {k for k in (doc_key(d) for d in docs or []) if k}
    if testimonial:
        keys.add("testimonial")
    return keys
