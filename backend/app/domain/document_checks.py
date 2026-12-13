"""Automatic first-pass review of an uploaded verification document.

The output is advice for the placement office, never a decision: every
check says what it looked at and what it found, so an administrator can read
the report in seconds and make the final call. Checks are deterministic and
offline; external registries (NIRA, university records) plug in later as
providers in ``app.application.document_verification``.

What is checked
---------------
* **Integrity** — the bytes are what the file claims to be, it opens, it is not
  password-protected, and (for PDFs) whether it has a text layer at all.
* **Editing traces** — producer/creator tools such as image editors or online
  PDF editors, and saves made after the original was produced.
* **Document type** — the words in the file match the declared type (a course
  certificate uploaded as a national ID is caught here).
* **Identity** — the account holder's name appears; the university matches.
* **Consistency** — a transcript's CGPA matches the CGPA on the profile.
* **Identifiers and dates** — NIN, student and registration numbers are
  extracted; expiry dates in the past are flagged.
* **Duplicates** — the same file uploaded by another account.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import date, datetime

from app.domain.resume_text import UnsupportedDocument, extract_text, pdf_info

# ---- Result shapes ------------------------------------------------------------


@dataclass
class Check:
    key: str
    label: str
    status: str  # pass | warn | fail | info
    detail: str
    critical: bool = False
    source: str = "built-in"


@dataclass
class Expectations:
    full_name: str = ""
    email: str = ""
    university: str = ""
    course: str = ""
    cgpa: float | None = None


@dataclass
class DuplicateHit:
    document_id: str
    user_id: str
    owner_name: str
    document_type: str
    same_owner: bool
    # True when the other copy was uploaded after this one: this account is
    # probably the original holder, and the later copy carries the hard flag.
    uploaded_later: bool = False


@dataclass
class Report:
    recommendation: str  # likely_valid | needs_review | likely_invalid
    score: int
    summary: str
    checks: list[Check]
    text_available: bool
    detected_type: str
    extracted: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


# ---- Vocabulary -----------------------------------------------------------------

TYPE_LABEL = {
    "transcript": "academic transcript",
    "student_id": "student ID card",
    "national_id": "national ID",
    "recommendation": "recommendation letter",
    "portfolio": "portfolio",
    "testimonial": "testimonial",
    "certificate": "course certificate",
    "cv": "CV",
    "writing_sample": "writing sample",
}

TYPE_SIGNALS: dict[str, tuple[str, ...]] = {
    "transcript": (
        "transcript", "academic record", "statement of results", "results slip", "cumulative grade point",
        "cgpa", "gpa", "semester", "course unit", "credit unit", "grade point", "academic year",
    ),
    "student_id": (
        "student identity", "student id", "identity card", "student no", "student number", "reg no",
        "registration no", "registration number", "valid until", "date of expiry", "expiry date", "card holder",
    ),
    "national_id": (
        "national identification", "national id", "republic of uganda", "nin", "nira", "card no",
        "date of birth", "nationality", "surname", "given name", "sex",
    ),
    "recommendation": (
        "recommend", "recommendation", "to whom it may concern", "reference letter", "referee",
        "i have known", "supervisor", "yours faithfully", "yours sincerely", "without reservation",
    ),
    "cv": (
        "curriculum vitae", "resume", "work experience", "education", "skills", "references",
        "objective", "profile", "employment history", "referees",
    ),
    "writing_sample": ("abstract", "introduction", "conclusion", "references", "essay", "article", "report"),
    "portfolio": ("portfolio", "case study", "behance", "dribbble", "github.com", "figma", "project", "prototype"),
    "certificate": (
        "certificate", "certify", "certifies", "awarded", "completion", "completed", "has successfully",
        "credential", "course", "issued to", "in recognition",
    ),
}

# Tools that can produce official-looking documents from scratch or alter text.
_EDITORS = (
    "photoshop", "illustrator", "gimp", "paint.net", "pixelmator", "affinity", "canva", "inkscape",
    "pdfescape", "sejda", "smallpdf", "ilovepdf", "pdffiller", "dochub", "pdf candy", "foxit phantom",
    "nitro pro", "pdf-xchange editor", "acrobat pro dc",
)
_OFFICIAL = {"transcript", "student_id", "national_id"}

_NIN = re.compile(r"\bC[MF][A-Z0-9]{12}\b")
_STUDENT_NO = re.compile(r"(?<![\d/])\b\d{10}\b(?![\d/])")
_REG_NO = re.compile(r"\b\d{2}/[A-Z]{1,3}/\d{3,6}/[A-Z]{1,6}\b")
_GPA = re.compile(r"\b(?:c\.?g\.?p\.?a|g\.?p\.?a)\b\s*(?:of|:|-|=)?\s*(\d(?:\.\d{1,2})?)", re.I)
_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_DATE = re.compile(
    r"(\d{4})-(\d{1,2})-(\d{1,2})"
    r"|(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})"
    r"|(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})"
    r"|([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})"
)
_EXPIRY = re.compile(r"(expir\w*|valid\s+(?:until|thru|through|till)|date\s+of\s+expiry)", re.I)


def _a(noun: str) -> str:
    return ("an " if noun[:1].lower() in "aeiou" else "a ") + noun


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "")
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", text.lower())


def _parse_date(m: re.Match) -> date | None:
    try:
        g = m.groups()
        if g[0]:
            return date(int(g[0]), int(g[1]), int(g[2]))
        if g[3]:
            # East African documents are day-first.
            return date(int(g[5]), int(g[4]), int(g[3]))
        if g[6]:
            mon = _MONTHS.get(g[7][:3].lower())
            return date(int(g[8]), mon, int(g[6])) if mon else None
        if g[9]:
            mon = _MONTHS.get(g[9][:3].lower())
            return date(int(g[11]), mon, int(g[10])) if mon else None
    except ValueError:
        return None
    return None


def _signature_ok(content: bytes, content_type: str) -> bool:
    ct = (content_type or "").split(";")[0].strip().lower()
    if ct == "application/pdf":
        return content[:1024].find(b"%PDF-") != -1
    if ct == "image/jpeg":
        return content.startswith(b"\xff\xd8\xff")
    if ct == "image/png":
        return content.startswith(b"\x89PNG\r\n\x1a\n")
    if ct.endswith("wordprocessingml.document"):
        return content.startswith(b"PK\x03\x04")
    if ct == "application/msword":
        return content.startswith(b"\xd0\xcf\x11\xe0")
    if ct.startswith("text/"):
        return b"\x00" not in content[:4096]
    return False


def _image_software(content: bytes) -> str:
    head = content[:131072].lower()
    for tool in ("photoshop", "gimp", "pixelmator", "affinity", "canva", "paint.net", "snapseed", "picsart"):
        if tool.encode() in head:
            return tool
    return ""


def classify(text: str) -> tuple[str, dict[str, int]]:
    hay = " " + _norm(text) + " "
    scores = {
        kind: sum(1 for kw in words if re.search(r"(?<![a-z])" + re.escape(kw) + r"(?![a-z])", hay))
        for kind, words in TYPE_SIGNALS.items()
    }
    best = max(scores, key=lambda k: scores[k])
    return (best if scores[best] >= 2 else ""), scores


# ---- The analysis -------------------------------------------------------------------


def analyse(
    *,
    content: bytes,
    content_type: str,
    document_type: str,
    filename: str,
    expect: Expectations,
    duplicates: list[DuplicateHit] | None = None,
    today: date | None = None,
) -> Report:
    today = today or date.today()
    checks: list[Check] = []
    extracted: dict = {"identifiers": {}, "dates": {}, "metadata": {}, "text_excerpt": ""}
    ct = (content_type or "").split(";")[0].strip().lower()
    declared = TYPE_LABEL.get(document_type, document_type.replace("_", " "))

    # 1. Integrity ------------------------------------------------------------------
    if not _signature_ok(content, ct):
        checks.append(Check("integrity", "File integrity", "fail",
                            f"The file's content is not a valid {ct or 'file'} — it may be renamed or corrupted.", True))
    else:
        checks.append(Check("integrity", "File integrity", "pass", f"Valid {ct.split('/')[-1].upper()} file, {len(content) / 1024:.0f} KB."))
    if len(content) < 2048 and not ct.startswith("text/"):
        checks.append(Check("size", "File size", "info", "Very small for a scanned document — fine for a text-only export."))

    # 2. Text ------------------------------------------------------------------------
    text = ""
    if ct.startswith("image/"):
        checks.append(Check("text", "Readable text", "info",
                            "Photo or scan: text checks need an OCR provider (not connected). Read the image yourself."))
    else:
        try:
            text = extract_text(content, filename).text
        except UnsupportedDocument as exc:
            checks.append(Check("text", "Readable text", "warn", str(exc)))
        except Exception:  # pragma: no cover - defensive: never fail the upload
            checks.append(Check("text", "Readable text", "warn", "Text could not be read from this file."))
    text_available = len(re.sub(r"\s", "", text)) >= 40
    if text and not text_available:
        checks.append(Check("text", "Readable text", "warn", "Almost no text — probably a scan. Read the page yourself."))
    elif text_available:
        checks.append(Check("text", "Readable text", "pass", f"{len(text.split())} words extracted."))
        extracted["text_excerpt"] = text[:1500]

    # 3. Metadata and editing traces ----------------------------------------------------
    if ct == "application/pdf" and _signature_ok(content, ct):
        meta = pdf_info(content)
        extracted["metadata"] = {k: v for k, v in meta.items() if k in ("Producer", "Creator", "CreationDate", "ModDate", "pages", "revisions", "encrypted")}
        if meta.get("encrypted"):
            checks.append(Check("encrypted", "Protection", "warn", "PDF is encrypted; content checks are limited."))
        tools = " ".join(str(meta.get(k, "")) for k in ("Producer", "Creator")).lower()
        editor = next((e for e in _EDITORS if e in tools), "")
        if editor:
            official = document_type in _OFFICIAL
            checks.append(Check("editor", "Editing software", "warn",
                                f"Produced with {editor.title()}" + (" — unusual for an officially issued document." if official else "."),
                                ))
        elif tools.strip():
            checks.append(Check("editor", "Editing software", "pass", f"Produced by {meta.get('Producer') or meta.get('Creator')}."))
        created, modified = meta.get("CreationDate", ""), meta.get("ModDate", "")
        if created and modified and modified[:10] > created[:10]:
            checks.append(Check("modified", "Changed after creation", "warn",
                                f"Created {created[:10]}, modified {modified[:10]}."))
        if (meta.get("revisions") or 1) > 1:
            checks.append(Check("revisions", "Saved edits", "warn",
                                f"The file was saved {meta['revisions']} times (incremental edits)."))
        if created and created[:10] > today.isoformat():
            checks.append(Check("future", "Creation date", "fail", f"Created in the future ({created[:10]}).", True))
    elif ct.startswith("image/"):
        tool = _image_software(content)
        if tool:
            checks.append(Check("editor", "Editing software", "warn", f"Image metadata mentions {tool.title()}."))

    # 4. Document type ---------------------------------------------------------------------
    detected = ""
    if text_available:
        detected, scores = classify(text)
        extracted["type_scores"] = scores
        if document_type in TYPE_SIGNALS:
            own = scores.get(document_type, 0)
            if detected and detected != document_type and scores[detected] >= own + 2:
                critical = document_type in _OFFICIAL
                checks.append(Check("type", "Document type", "fail" if critical else "warn",
                                    f"Reads like {_a(TYPE_LABEL.get(detected, detected))}, not {_a(declared)}.", critical))
            elif own >= 2:
                checks.append(Check("type", "Document type", "pass", f"Contains wording expected in {_a(declared)}."))
            else:
                checks.append(Check("type", "Document type", "warn", f"Little wording typical of {_a(declared)}."))

    # 5. Identity --------------------------------------------------------------------------
    hay = _norm(text)
    if text_available and expect.full_name:
        tokens = [t for t in re.split(r"[^a-z]+", _norm(expect.full_name)) if len(t) >= 2]
        found = [t for t in tokens if re.search(r"(?<![a-z])" + re.escape(t) + r"(?![a-z])", hay)]
        extracted["name_tokens_found"] = found
        if tokens and (len(found) >= min(2, len(tokens))):
            checks.append(Check("name", "Account holder's name", "pass", f"Found “{expect.full_name}” in the document."))
        elif found:
            checks.append(Check("name", "Account holder's name", "warn",
                                f"Only part of “{expect.full_name}” appears ({', '.join(found)})."))
        else:
            critical = document_type in _OFFICIAL
            checks.append(Check("name", "Account holder's name", "fail" if critical else "warn",
                                f"“{expect.full_name}” does not appear in the document.", critical))
    if text_available and expect.university and document_type in ("transcript", "student_id"):
        key = [t for t in re.split(r"[^a-z]+", _norm(expect.university)) if len(t) > 3 and t not in ("university", "college", "institute")]
        if key and all(t in hay for t in key):
            checks.append(Check("university", "University", "pass", f"Matches {expect.university}."))
        elif key:
            checks.append(Check("university", "University", "warn", f"{expect.university} is not named in the document."))

    # 6. Consistency: CGPA --------------------------------------------------------------------
    if text_available and document_type == "transcript":
        values = [float(m.group(1)) for m in _GPA.finditer(text) if 0 < float(m.group(1)) <= 5]
        if values:
            final = values[-1]
            extracted["cgpa_in_document"] = final
            if expect.cgpa:
                if abs(final - expect.cgpa) <= 0.05:
                    checks.append(Check("cgpa", "CGPA matches profile", "pass", f"Transcript and profile both show {final}."))
                else:
                    checks.append(Check("cgpa", "CGPA matches profile", "fail",
                                        f"Transcript shows {final}, profile claims {expect.cgpa}.", True))
        else:
            checks.append(Check("cgpa", "CGPA", "warn", "No CGPA found in the transcript text."))

    # 7. Identifiers and dates -------------------------------------------------------------------
    upper = text.upper()
    nins = sorted(set(_NIN.findall(upper)))
    if nins:
        extracted["identifiers"]["nin"] = nins
    stud = sorted(set(_STUDENT_NO.findall(text)))
    if stud:
        extracted["identifiers"]["student_number"] = stud[:3]
    regs = sorted(set(_REG_NO.findall(upper)))
    if regs:
        extracted["identifiers"]["registration_number"] = regs[:3]
    if text_available and document_type == "national_id":
        checks.append(Check("nin", "National ID number", "pass" if nins else "warn",
                            f"NIN {nins[0]} found." if nins else "No NIN (CM/CF + 12 characters) found in the text."))
    if text_available and document_type == "student_id":
        checks.append(Check("student_no", "Student / registration number", "pass" if (stud or regs) else "warn",
                            f"Found {', '.join((regs or stud)[:2])}." if (stud or regs) else "No student or registration number found."))
    if text_available:
        for m in _EXPIRY.finditer(text):
            window = text[m.end():m.end() + 40]
            dm = _DATE.search(window)
            when = _parse_date(dm) if dm else None
            if when:
                extracted["dates"]["expiry"] = when.isoformat()
                if when < today:
                    checks.append(Check("expiry", "Expiry date", "fail", f"Expired on {when.isoformat()}.", True))
                else:
                    checks.append(Check("expiry", "Expiry date", "pass", f"Valid until {when.isoformat()}."))
                break

    # 8. Duplicates ----------------------------------------------------------------------------------
    for dup in duplicates or []:
        if dup.same_owner:
            checks.append(Check("duplicate", "Duplicate file", "warn",
                                f"The same file is also uploaded as this student's {dup.document_type.replace('_', ' ')}."))
        elif dup.uploaded_later:
            checks.append(Check("duplicate", "Duplicate file", "warn",
                                f"{dup.owner_name or 'Another account'} later uploaded this exact file; their copy is flagged. "
                                "Confirm this student is the real holder."))
        else:
            checks.append(Check("duplicate", "Duplicate file", "fail",
                                f"Identical file was uploaded by another account ({dup.owner_name or dup.user_id}).", True))

    return _conclude(checks, text_available, detected, extracted, declared)


def _conclude(checks: list[Check], text_available: bool, detected: str, extracted: dict, declared: str) -> Report:
    score = 100
    for c in checks:
        if c.status == "fail":
            score -= 40 if c.critical else 25
        elif c.status == "warn":
            score -= 10
    if not text_available:
        score = min(score, 60)
    score = max(0, min(100, score))

    critical = [c for c in checks if c.status == "fail" and c.critical]
    fails = [c for c in checks if c.status == "fail"]
    # Most telling findings first, so the one-line summary names the real issue.
    weight = {"duplicate": 0, "type": 1, "name": 2, "cgpa": 3, "expiry": 4, "editor": 5, "modified": 6, "revisions": 7}
    warns = sorted((c for c in checks if c.status == "warn"), key=lambda c: weight.get(c.key, 50))
    fails = sorted(fails, key=lambda c: weight.get(c.key, 50))
    name_ok = any(c.key == "name" and c.status == "pass" for c in checks)

    if critical:
        rec = "likely_invalid"
        critical.sort(key=lambda c: weight.get(c.key, 50))
        summary = critical[0].detail
    elif fails or len(warns) >= 2 or not text_available or any(w.key == "duplicate" for w in warns):
        rec = "needs_review"
        if not text_available:
            summary = f"Couldn't read text from this {declared}; check it visually."
        else:
            summary = (fails or warns)[0].detail
    elif name_ok:
        rec = "likely_valid"
        summary = f"Looks like a genuine {declared} for this student" + (f" ({warns[0].detail.rstrip('.')})." if warns else ".")
    else:
        rec = "needs_review"
        summary = (warns[0].detail if warns else f"Nothing ties this {declared} to the student yet; check the name.")
    return Report(rec, score, summary, checks, text_available, detected, extracted)
