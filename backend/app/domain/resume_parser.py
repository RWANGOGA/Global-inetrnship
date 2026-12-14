"""Read structure out of resume text — deterministic, explainable, offline.

The output is what a student reviews before anything touches their profile:
contact details, education, experience, projects and — the part that matters
for matching — skills resolved to the platform taxonomy
(``app.domain.matching.SKILLS``). A skill that does not resolve to a taxonomy
name is still shown (``other_skills``) but never applied, because the matcher
could not score it.

Each recognised skill carries the evidence that produced it (which sections,
one quoted line) and a confidence. Confidence is about *where* the skill was
seen, not how often: a skill listed under "Skills" and used in a job is
stronger than one that only appears in a course title. Low-confidence skills
are returned unselected so the one-click apply never adds a guess.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date

from app.domain.matching import SKILLS, canonical_skill_name, extract_skills

# ---------------------------------------------------------------------------
# Section headings
# ---------------------------------------------------------------------------

SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "summary": (
        "summary", "profile", "professional summary", "about me", "about",
        "objective", "career objective", "personal statement", "personal profile",
        "career summary", "professional profile",
    ),
    "experience": (
        "experience", "work experience", "professional experience", "employment",
        "employment history", "work history", "internships", "internship",
        "internship experience", "relevant experience", "volunteer experience",
        "volunteering", "leadership experience", "leadership", "work",
    ),
    "education": (
        "education", "academic background", "academic qualifications",
        "education and training", "qualifications", "academic history",
        "educational background",
    ),
    "skills": (
        "skills", "technical skills", "key skills", "core skills", "competencies",
        "core competencies", "skills and abilities", "tools", "tools and technologies",
        "technologies", "soft skills", "computer skills", "skills & tools",
        "skills and tools", "technical proficiencies", "skill set", "skillset",
    ),
    "projects": (
        "projects", "personal projects", "academic projects", "selected projects",
        "key projects", "portfolio", "project experience",
    ),
    "certifications": (
        "certifications", "certificates", "certification", "licenses",
        "licenses and certifications", "courses", "training",
        "certifications and training", "professional development", "online courses",
    ),
    "awards": ("awards", "honours", "honors", "achievements", "awards and achievements"),
    "languages": ("languages", "language skills"),
    "interests": ("interests", "hobbies", "hobbies and interests"),
    "references": ("references", "referees"),
}
_HEADING_LOOKUP = {alias: key for key, aliases in SECTION_ALIASES.items() for alias in aliases}

# Where a skill was seen → how much that sighting is worth.
_SECTION_WEIGHT = {
    "experience": 2.0,
    "projects": 1.5,
    "skills": 1.0,
    "certifications": 1.0,
    "summary": 0.5,
    "education": 0.5,
    "awards": 0.5,
    "header": 0.0,
    "other": 0.5,
}

_CATEGORY_BY_NAME = {s.name: s.category for s in SKILLS}
_KEYWORDS_BY_NAME = {s.name: s.keywords for s in SKILLS}

# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<![\w/])(\+?\d[\d\s().-]{7,}\d)(?![\w/])")
_URL = re.compile(
    r"(?:https?://)?(?:www\.)?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.(?:com|org|net|io|dev|app|me|co|ug|ke|tz|uk|ai|xyz|site|tech|page|link)(?:/[^\s|,;)]*)?",
    re.I,
)
_BULLET = re.compile(r"^\s*(?:[•●▪‣◦○■□➢➤►\-–—*·]|\d{1,2}[.)])\s+")
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
_DATE = rf"(?:{_MONTH}\s*,?\s*(?:19|20)\d{{2}}|\d{{1,2}}/(?:19|20)\d{{2}}|(?:19|20)\d{{2}})"
_RANGE = re.compile(
    rf"(?P<start>{_DATE})\s*(?:-|–|—|to|until|till)\s*(?P<end>{_DATE}|present|current|now|date|ongoing|today)",
    re.I,
)
_SINGLE_YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
_GPA = re.compile(
    r"\b(?:c\.?g\.?p\.?a|g\.?p\.?a|cumulative grade point average|grade point average)\b\s*(?:of|:|-|=)?\s*(\d(?:\.\d{1,2})?)\s*(?:/\s*|out of\s*)?(\d(?:\.\d{1,2})?)?",
    re.I,
)
_YEAR_OF_STUDY = re.compile(
    r"\b(?:year\s*([1-6])|([1-6])(?:st|nd|rd|th)\s*year|(first|second|third|fourth|fifth|final)\s*[- ]?year)\b",
    re.I,
)
_ORDINAL = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5}
_DEGREE = re.compile(
    r"\b(bachelor(?:'?s)?|b\.?\s?sc\.?|bsc|b\.?\s?a\.?(?=\s)|b\.?eng|b\.?tech|b\.?com|bba|master(?:'?s)?|m\.?\s?sc\.?|msc|mba|m\.?a\.?(?=\s)|ph\.?d|doctorate|diploma|higher diploma|certificate|associate(?:'?s)?|uace|uce|a[- ]level|o[- ]level|high school|secondary school)\b",
    re.I,
)
_INSTITUTION = re.compile(
    r"\b(university|universit[eé]|college|institute|polytechnic|academy|school|campus)\b",
    re.I,
)
_MONTHS_INDEX = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1
)}


# ---------------------------------------------------------------------------
# Output shapes
# ---------------------------------------------------------------------------

@dataclass
class ParsedSkill:
    name: str
    category: str
    level: int  # 1 Beginner, 2 Intermediate, 3 Advanced
    confidence: str  # "high" | "medium" | "low"
    sections: list[str]
    evidence: str
    selected: bool


@dataclass
class ParsedEducation:
    institution: str = ""
    qualification: str = ""
    course: str = ""
    period: str = ""
    grade: str = ""


@dataclass
class ParsedExperience:
    title: str = ""
    organisation: str = ""
    period: str = ""
    months: int = 0
    current: bool = False
    highlights: list[str] = field(default_factory=list)


@dataclass
class ParsedProject:
    name: str
    description: str = ""
    skills: list[str] = field(default_factory=list)


@dataclass
class ResumeParse:
    contact: dict
    summary: str
    education: list[ParsedEducation]
    experience: list[ParsedExperience]
    projects: list[ParsedProject]
    certifications: list[str]
    languages: list[str]
    skills: list[ParsedSkill]
    other_skills: list[str]
    profile_suggestion: dict
    total_experience_months: int
    sections_found: list[str]
    quality: dict

    def to_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Sectioning
# ---------------------------------------------------------------------------

def _normalise_heading(line: str) -> str:
    text = line.strip().strip(":").strip()
    # "E D U C A T I O N" → "EDUCATION"
    if re.fullmatch(r"(?:[A-Za-z]\s){2,}[A-Za-z]", text):
        text = text.replace(" ", "")
    text = re.sub(r"[^a-zA-Z& ]+", " ", text).lower()
    return " ".join(text.split())


def heading_for(line: str) -> str | None:
    if not line or len(line) > 48 or _BULLET.match(line):
        return None
    key = _normalise_heading(line)
    if not key or len(key.split()) > 5:
        return None
    return _HEADING_LOOKUP.get(key)


def split_sections(lines: list[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for line in lines:
        key = heading_for(line)
        if key:
            current = key
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(line)
    return sections


# ---------------------------------------------------------------------------
# Field extractors
# ---------------------------------------------------------------------------

def _strip_bullet(line: str) -> str:
    return _BULLET.sub("", line).strip()


def _looks_like_name(line: str) -> bool:
    if _EMAIL.search(line) or _URL.search(line) or any(ch.isdigit() for ch in line):
        return False
    words = [w for w in re.split(r"\s+", line.strip()) if w]
    if not 2 <= len(words) <= 5:
        return False
    if heading_for(line):
        return False
    return all(w[0].isupper() or w.isupper() for w in words if w[0].isalpha())


def _contact(lines: list[str], text: str) -> dict:
    email_m = _EMAIL.search(text)
    phone = ""
    for m in _PHONE.finditer(text):
        candidate = m.group(1).strip()
        digits = re.sub(r"\D", "", candidate)
        # Years and date ranges are digit runs too; a phone has 9–15 digits.
        if 9 <= len(digits) <= 15 and not _RANGE.search(candidate):
            phone = re.sub(r"\s{2,}", " ", candidate)
            break
    name = ""
    for line in lines[:6]:
        piece = re.split(r"\s[|•·]\s", line)[0].strip()
        if _looks_like_name(piece):
            name = piece.title() if piece.isupper() else piece
            break
    links: dict = {"linkedin": "", "github": "", "portfolio": "", "other": []}
    emails = {e.lower() for e in _EMAIL.findall(text)}
    for m in _URL.finditer(text):
        url = m.group(0).rstrip(".")
        low = url.lower()
        if any(low in e or e.endswith(low) for e in emails) or "@" in text[max(0, m.start() - 1):m.start()]:
            continue
        if "linkedin.com" in low and not links["linkedin"]:
            links["linkedin"] = url
        elif "github.com" in low and not links["github"]:
            links["github"] = url
        elif not any(k in low for k in ("linkedin.com", "github.com")):
            if not links["portfolio"] and "/" not in low.split(".", 1)[0]:
                links["portfolio"] = url
            elif url not in links["other"] and len(links["other"]) < 4:
                links["other"].append(url)
    location = ""
    for line in lines[:8]:
        for part in re.split(r"\s*[|•·]\s*", line):
            if re.search(r"\b(uganda|kenya|tanzania|rwanda|kampala|nairobi|entebbe|jinja|gulu|mbarara|kigali|dar es salaam)\b", part, re.I) and not _EMAIL.search(part):
                location = re.sub(r"^(?:address|location)\s*:\s*", "", part, flags=re.I).strip()
                break
        if location:
            break
    return {
        "name": name,
        "email": email_m.group(0) if email_m else "",
        "phone": phone,
        "location": location,
        "links": links,
    }


def _month_index(token: str) -> tuple[int, int] | None:
    token = token.strip().lower()
    if token in ("present", "current", "now", "date", "ongoing", "today"):
        today = date.today()
        return today.year, today.month
    year_m = re.search(r"(19|20)\d{2}", token)
    if not year_m:
        return None
    year = int(year_m.group(0))
    month = 1
    slash = re.match(r"(\d{1,2})/", token)
    if slash:
        month = max(1, min(12, int(slash.group(1))))
    else:
        for key, idx in _MONTHS_INDEX.items():
            if token.startswith(key):
                month = idx
                break
    return year, month


def _range_months(m: re.Match) -> tuple[int, bool]:
    start = _month_index(m.group("start"))
    end = _month_index(m.group("end"))
    current = m.group("end").strip().lower() in ("present", "current", "now", "date", "ongoing", "today")
    if not start or not end:
        return 0, current
    months = (end[0] - start[0]) * 12 + (end[1] - start[1]) + 1
    return max(0, min(months, 600)), current


def _split_title_org(header: str) -> tuple[str, str]:
    header = header.strip(" ,|-–—")
    for sep in (" at ", " @ ", " | ", " — ", " – ", " - ", ", "):
        if sep in header:
            left, right = header.split(sep, 1)
            return left.strip(" ,|-–—"), right.strip(" ,|-–—")
    return header, ""


def _experience(lines: list[str]) -> list[ParsedExperience]:
    entries: list[ParsedExperience] = []
    current: ParsedExperience | None = None
    headers: list[str] = []
    in_bullets = False

    def flush_headers() -> None:
        nonlocal headers
        if current is None or not headers:
            headers = []
            return
        if not current.title:
            current.title, org = _split_title_org(headers[0])
            if org and not current.organisation:
                current.organisation = org
            if len(headers) > 1 and not current.organisation:
                current.organisation = _split_title_org(headers[1])[0]
        headers = []

    for raw in lines:
        if not raw.strip():
            continue
        is_bullet = bool(_BULLET.match(raw))
        line = _strip_bullet(raw)
        date_m = _RANGE.search(line)
        header_text = (line[:date_m.start()] + line[date_m.end():]).strip(" ,|()-–—") if date_m else line

        starts_new = False
        if not is_bullet and current is None:
            starts_new = True
        elif not is_bullet and in_bullets:
            starts_new = True
        elif date_m and current is not None and current.period and not is_bullet:
            starts_new = True

        if starts_new:
            flush_headers()
            current = ParsedExperience()
            entries.append(current)
            in_bullets = False

        if current is None:
            current = ParsedExperience()
            entries.append(current)

        if is_bullet:
            flush_headers()
            in_bullets = True
            if len(current.highlights) < 8:
                current.highlights.append(line)
            continue

        if date_m and not current.period:
            current.period = date_m.group(0)
            current.months, current.current = _range_months(date_m)
        if header_text:
            if len(headers) < 2 and len(header_text) <= 90:
                headers.append(header_text)
            elif len(current.highlights) < 8:
                current.highlights.append(header_text)
    flush_headers()
    return [e for e in entries if e.title or e.highlights][:10]


def _education(lines: list[str]) -> list[ParsedEducation]:
    entries: list[ParsedEducation] = []
    current: ParsedEducation | None = None
    for raw in lines:
        line = _strip_bullet(raw)
        if not line:
            continue
        inst = _INSTITUTION.search(line)
        degree = _DEGREE.search(line)
        if inst and (current is None or current.institution):
            if not (degree and current is not None and not current.qualification):
                current = ParsedEducation()
                entries.append(current)
        if current is None:
            current = ParsedEducation()
            entries.append(current)
        date_m = _RANGE.search(line)
        if date_m and not current.period:
            current.period = date_m.group(0)
        elif not current.period:
            years = _SINGLE_YEAR.findall(line)
            if years:
                current.period = "–".join(sorted(set(years)))
        gpa = _GPA.search(line)
        if gpa and not current.grade:
            current.grade = gpa.group(0).strip()
        clean = _RANGE.sub("", line)
        clean = _GPA.sub("", clean).strip(" ,|-–—")
        if inst and not current.institution:
            parts = re.split(r"\s*[|,–—]\s*|\s-\s", clean)
            inst_part = next((p for p in parts if _INSTITUTION.search(p)), clean)
            current.institution = inst_part.strip()
        if degree and not current.qualification:
            current.qualification = clean
            current.course = _course_from(clean)
    return [e for e in entries if e.institution or e.qualification][:6]


def _course_from(qualification: str) -> str:
    from app.domain.requirements import clean_course_name

    return clean_course_name(_course_from_raw(qualification))


def _course_from_raw(qualification: str) -> str:
    qualification = re.split(r"\s*[|•]\s*", qualification)[0]
    text = re.sub(r"\byear\s*\d\b|\b\d(?:st|nd|rd|th)\s*year\b", "", qualification, flags=re.I)
    m = re.search(r"\b(?:in|of)\s+([A-Z][A-Za-z&/ ]{2,60})$", text.strip(" ,"))
    if m:
        course = m.group(1)
        # "Bachelor of Science in Computer Science" → keep the last "in" part.
        if " in " in course:
            course = course.rsplit(" in ", 1)[1]
        return course.strip(" ,")
    m = _DEGREE.search(text)
    if m:
        rest = text[m.end():].strip(" .,:-–—()")
        rest = re.sub(r"^(?:of|in)\s+(?:science|arts)\s+(?:in\s+)?", "", rest, flags=re.I)
        rest = re.sub(r"^(?:in|of)\s+", "", rest, flags=re.I)
        rest = rest.split(",")[0].strip()
        if 2 < len(rest) <= 60:
            return rest
    return ""


def _projects(lines: list[str]) -> list[ParsedProject]:
    projects: list[ParsedProject] = []
    for raw in lines:
        line = _strip_bullet(raw)
        if not line:
            continue
        is_bullet = bool(_BULLET.match(raw))
        if projects and is_bullet:
            projects[-1].description = (projects[-1].description + " " + line).strip()
            continue
        name, desc = line, ""
        for sep in (" — ", " – ", " - ", ": ", " | "):
            if sep in line:
                name, desc = line.split(sep, 1)
                break
        if len(name) > 70:
            name, desc = name[:70].rsplit(" ", 1)[0], line
        projects.append(ParsedProject(name=name.strip(), description=desc.strip()))
    for project in projects:
        project.skills = extract_skills(f"{project.name} {project.description}")
    return projects[:8]


def _list_items(lines: list[str]) -> list[str]:
    items: list[str] = []
    for raw in lines:
        for part in re.split(r"\s*[,;|•·]\s*", _strip_bullet(raw)):
            part = part.strip(" .")
            if part and len(part) <= 80 and part not in items:
                items.append(part)
    return items[:12]


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------

def _evidence_line(lines: list[str], skill: str) -> str:
    keywords = [skill.lower(), *(_KEYWORDS_BY_NAME.get(skill, ()))]
    for raw in lines:
        hay = " " + raw.lower() + " "
        for kw in keywords:
            idx = hay.find(kw.lower())
            if idx != -1:
                before = hay[idx - 1] if idx > 0 else " "
                after_idx = idx + len(kw)
                after = hay[after_idx] if after_idx < len(hay) else " "
                if not before.isalnum() and (not after.isalnum() or kw.endswith(" ")):
                    line = _strip_bullet(raw)
                    return line if len(line) <= 140 else line[:137].rsplit(" ", 1)[0] + "…"
    return ""


def _skills(sections: dict[str, list[str]], owned: set[str]) -> tuple[list[ParsedSkill], list[str]]:
    found: dict[str, set[str]] = {}
    for section, lines in sections.items():
        bucket = section if section in _SECTION_WEIGHT else "other"
        if section in ("references", "interests", "languages"):
            continue
        for name in extract_skills("\n".join(lines)):
            found.setdefault(name, set()).add(bucket)

    other: list[str] = []
    for item in _list_items(sections.get("skills", [])) + [
        p for raw in sections.get("skills", []) for p in re.split(r"\s*[,;|•·]\s*", _strip_bullet(raw))
    ]:
        token = re.sub(r"^[A-Za-z ]{2,30}:\s*", "", item.strip(" .")).strip()
        if not token or len(token) > 40:
            continue
        name = canonical_skill_name(token)
        if name:
            found.setdefault(name, set()).add("skills")
        elif re.fullmatch(r"[A-Za-z][A-Za-z0-9+#.&/ -]{1,38}", token) and token not in other:
            other.append(token)

    all_lines = [line for lines in sections.values() for line in lines]
    result: list[ParsedSkill] = []
    for name, where in found.items():
        if len(where) > 1:
            # A GitHub link in the contact line is not evidence of using Git.
            where.discard("header")
        weight = sum(_SECTION_WEIGHT.get(s, 0.5) for s in where)
        if weight >= 3:
            confidence, level = "high", 3 if "experience" in where and len(where) >= 3 else 2
        elif weight >= 1.5 or "skills" in where:
            confidence, level = "medium", 2 if weight >= 2 else 1
        else:
            confidence, level = "low", 1
        ordered = sorted(where, key=lambda s: -_SECTION_WEIGHT.get(s, 0))
        evidence_lines = [l for s in ordered for l in sections.get(s, [])]
        result.append(
            ParsedSkill(
                name=name,
                category=_CATEGORY_BY_NAME.get(name, ""),
                level=level,
                confidence=confidence,
                sections=ordered,
                evidence=_evidence_line(evidence_lines or all_lines, name),
                selected=confidence != "low" and name not in owned,
            )
        )
    rank = {"high": 0, "medium": 1, "low": 2}
    result.sort(key=lambda s: (rank[s.confidence], s.category, s.name))
    resolved_lower = {s.name.lower() for s in result}
    other = [o for o in other if o.lower() not in resolved_lower][:15]
    return result, other


# ---------------------------------------------------------------------------
# Profile suggestion + quality
# ---------------------------------------------------------------------------

def _profile_suggestion(text: str, education: list[ParsedEducation]) -> dict:
    suggestion = {"course": "", "university": "", "year": "", "cgpa": None, "cgpa_scale": None}
    for entry in education:
        if entry.course and not suggestion["course"]:
            suggestion["course"] = entry.course
        if entry.institution and re.search(r"universit|college|institute|polytechnic", entry.institution, re.I) and not suggestion["university"]:
            suggestion["university"] = entry.institution
    gpa = _GPA.search(text)
    if gpa:
        value = float(gpa.group(1))
        scale = float(gpa.group(2)) if gpa.group(2) else None
        if 0 < value <= (scale or 5.0):
            suggestion["cgpa"] = round(value, 2)
            suggestion["cgpa_scale"] = scale
    yos = _YEAR_OF_STUDY.search(text)
    if yos:
        n = yos.group(1) or yos.group(2)
        if not n and yos.group(3):
            word = yos.group(3).lower()
            n = str(_ORDINAL.get(word, 0)) if word != "final" else ""
        if n and n != "0":
            suggestion["year"] = f"Year {n}"
    return suggestion


def _quality(contact: dict, sections: dict[str, list[str]], experience: list[ParsedExperience], skills: list[ParsedSkill], text: str) -> dict:
    checks = [
        ("contact", bool(contact["email"] and contact["phone"]), "Add both an email address and a phone number at the top."),
        ("summary", bool(sections.get("summary")), "Open with a two-line profile saying what you do and what you want next."),
        ("skills", bool(sections.get("skills")), "Add a Skills section so employers and the matcher can find you."),
        ("experience", bool(experience), "List internships, volunteering or class projects under Experience."),
        ("impact", any(re.search(r"\d", h) for e in experience for h in e.highlights), "Quantify at least one achievement — numbers, users, time saved."),
        ("links", bool(contact["links"]["linkedin"] or contact["links"]["github"] or contact["links"]["portfolio"]), "Link a LinkedIn, GitHub or portfolio so work can be checked."),
        ("length", 1200 <= len(text) <= 9000, "Aim for one to two pages — enough detail to judge, short enough to read."),
        ("taxonomy", len([s for s in skills if s.confidence != "low"]) >= 4, "Name the tools you used in each role, e.g. 'built in Excel', 'queried with SQL'."),
    ]
    passed = [key for key, ok, _ in checks if ok]
    return {
        "score": round(100 * len(passed) / len(checks)),
        "passed": passed,
        "tips": [tip for _key, ok, tip in checks if not ok],
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def parse_resume(text: str, owned_skills: list[str] | None = None) -> ResumeParse:
    owned = set(owned_skills or [])
    lines = [line.strip() for line in (text or "").split("\n")]
    content_lines = [line for line in lines if line]
    sections = split_sections(content_lines)

    contact = _contact(content_lines, text)
    education = _education(sections.get("education", []))
    experience = _experience(sections.get("experience", []))
    projects = _projects(sections.get("projects", []))
    skills, other_skills = _skills(sections, owned)

    summary_lines = sections.get("summary", [])
    if not summary_lines:
        # Many resumes put the profile paragraph right under the contact block.
        summary_lines = [
            l for l in sections.get("header", [])[1:]
            if len(l) > 60 and not _EMAIL.search(l) and not _URL.search(l)
        ][:2]
    summary = " ".join(summary_lines)[:600]

    return ResumeParse(
        contact=contact,
        summary=summary,
        education=education,
        experience=experience,
        projects=projects,
        certifications=_list_items(sections.get("certifications", []))[:10],
        languages=_list_items(sections.get("languages", [])),
        skills=skills,
        other_skills=other_skills,
        profile_suggestion=_profile_suggestion(text, education),
        total_experience_months=sum(e.months for e in experience),
        sections_found=[k for k in sections if k != "header" and sections[k]],
        quality=_quality(contact, sections, experience, skills, text),
    )
