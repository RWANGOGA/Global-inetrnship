"""Resume → profile, without a parser dependency.

Most CVs arriving here are a PDF exported from Word or a DOCX. Pulling in
``pypdf`` + ``python-docx`` just to read text would add two runtime
dependencies and still leave the hard part — turning prose into the platform's
own skill names — to ``extract_skills``. This module instead:

1. extracts readable text from PDF (FlateDecode + text operators), DOCX
   (``zipfile`` + ``word/document.xml``) and plain text using only the standard
   library;
2. pulls out contact details, links, likely education/experience lines and
   taxonomy skills;
3. returns a single JSON-safe dict the router persists and the UI previews.

It is deliberately conservative. Anything it cannot read with confidence is
left blank rather than guessed, and the student always confirms before the
parse is applied to their profile.
"""
from __future__ import annotations

import re
import zipfile
from io import BytesIO
from xml.sax.saxutils import unescape

from app.domain.matching import extract_skills

MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_TEXT_CHARS = 40_000

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(
    r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)?\d{3}[\s.-]?\d{3,4}"
)
_URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.I)
_GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[A-Za-z0-9_.-]+", re.I)
_LINKEDIN_RE = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[A-Za-z0-9_%.-]+", re.I)

_EDU_WORDS = (
    "university",
    "college",
    "bachelor",
    "bsc",
    "b.a",
    "ba ",
    "master",
    "msc",
    "mba",
    "diploma",
    "degree",
    "faculty",
    "school of",
)
_EXP_WORDS = (
    "intern",
    "experience",
    "worked",
    "employment",
    "volunteer",
    "freelance",
    "assistant",
    "developer",
    "designer",
    "analyst",
    "coordinator",
    "officer",
)
_YEAR_RANGE_RE = re.compile(
    r"\b(?:19|20)\d{2}\s*(?:-|–|—|to)\s*(?:(?:19|20)\d{2}|present|current)\b", re.I
)


def _pdf_unescape(raw: str) -> str:
    """Decode the escape sequences PDF literal strings allow."""
    out: list[str] = []
    i = 0
    while i < len(raw):
        ch = raw[i]
        if ch != "\\" or i + 1 >= len(raw):
            out.append(ch)
            i += 1
            continue
        nxt = raw[i + 1]
        mapping = {"n": "\n", "r": "\r", "t": "\t", "b": "\b", "f": "\f"}
        if nxt in mapping:
            out.append(mapping[nxt])
            i += 2
        elif nxt in "()\\":
            out.append(nxt)
            i += 2
        elif nxt.isdigit():
            # Octal escape: up to three digits.
            digits = nxt
            j = i + 2
            while j < len(raw) and len(digits) < 3 and raw[j] in "01234567":
                digits += raw[j]
                j += 1
            try:
                out.append(chr(int(digits, 8)))
            except ValueError:
                pass
            i = j
        else:
            out.append(nxt)
            i += 2
    return "".join(out)


def _pdf_stream_text(stream: bytes) -> list[str]:
    """Extract text lines from one decoded PDF content stream."""
    try:
        import zlib

        decoded = zlib.decompress(stream)
    except Exception:
        decoded = stream

    text = decoded.decode("latin-1", errors="ignore")
    lines: list[str] = []
    current: list[str] = []

    token = re.compile(r"\((?:\\.|[^\\()])*\)|\[|\]|\bT[jJ]\b|\bT[dD]\b|\bT\*\b|\bBT\b|\bET\b")
    for match in token.finditer(text):
        piece = match.group(0)
        if piece.startswith("("):
            current.append(_pdf_unescape(piece[1:-1]))
        elif piece in ("Td", "TD", "T*", "ET"):
            joined = " ".join(current).strip()
            if joined:
                lines.append(joined)
            current = []
    joined = " ".join(current).strip()
    if joined:
        lines.append(joined)
    return lines


def extract_pdf_text(data: bytes) -> str:
    chunks: list[str] = []
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        raw = match.group(1)
        # Some writers prefix the stream with a newline or \r\n inside the
        # captured group; strip just those so zlib sees a valid header.
        raw = raw.lstrip(b"\r\n")
        chunks.extend(_pdf_stream_text(raw))
    return "\n".join(chunks)


def extract_docx_text(data: bytes) -> str:
    try:
        archive = zipfile.ZipFile(BytesIO(data))
    except zipfile.BadZipFile:
        return ""
    try:
        xml = archive.read("word/document.xml").decode("utf-8", errors="ignore")
    except KeyError:
        return ""
    # Paragraph and table-row boundaries become newlines before tags are
    # stripped, so the line-oriented heuristics below still work.
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"</w:tr>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    text = re.sub(r"<[^>]+>", "", xml)
    return unescape(text)


def extract_text(filename: str, content_type: str, data: bytes) -> tuple[str, str]:
    """Return ``(text, source)``; source explains which reader answered."""
    if not data:
        return "", "empty"
    name = (filename or "").lower()
    ctype = (content_type or "").lower()
    if name.endswith(".pdf") or "pdf" in ctype:
        return extract_pdf_text(data), "pdf"
    if name.endswith(".docx") or "wordprocessingml" in ctype:
        return extract_docx_text(data), "docx"
    if name.endswith(".txt") or name.endswith(".md") or ctype.startswith("text/"):
        return data.decode("utf-8", errors="ignore"), "text"
    # Legacy .doc is a binary container; there is no reliable stdlib reader.
    return "", "unsupported"


def _clean_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw in text.replace("\r", "\n").split("\n"):
        line = " ".join(raw.split())
        if 2 <= len(line) <= 240:
            lines.append(line)
    return lines


def _guess_name(lines: list[str]) -> str:
    for line in lines[:6]:
        if "@" in line or "http" in line.lower() or any(ch.isdigit() for ch in line):
            continue
        words = line.split()
        if 1 < len(words) <= 5 and len(line) <= 64:
            return line
    return ""


def _guess_headline(lines: list[str], name: str) -> str:
    for line in lines[:8]:
        if line == name or "@" in line or "http" in line.lower():
            continue
        if 3 <= len(line) <= 90 and len(line.split()) <= 9:
            return line
    return ""


def _pick(lines: list[str], keywords: tuple[str, ...], limit: int = 6) -> list[str]:
    hits: list[str] = []
    seen: set[str] = set()
    for line in lines:
        low = f" {line.lower()} "
        if not any(word in low for word in keywords):
            continue
        if line in seen:
            continue
        hits.append(line)
        seen.add(line)
        if len(hits) >= limit:
            break
    return hits


def parse_resume_text(text: str) -> dict:
    """Turn extracted text into the structure the UI previews."""
    text = (text or "").strip()
    truncated = text[:MAX_TEXT_CHARS]
    lines = _clean_lines(truncated)

    email_match = _EMAIL_RE.search(truncated)
    phone_match = _PHONE_RE.search(truncated)
    github_match = _GITHUB_RE.search(truncated)
    linkedin_match = _LINKEDIN_RE.search(truncated)

    other_links: list[str] = []
    for url in _URL_RE.findall(truncated):
        if "github.com" in url.lower() or "linkedin.com" in url.lower():
            continue
        if url not in other_links:
            other_links.append(url)

    name = _guess_name(lines)
    headline = _guess_headline(lines, name)
    skills = extract_skills(truncated)
    education = _pick(lines, _EDU_WORDS)
    experience = [
        line
        for line in lines
        if _YEAR_RANGE_RE.search(line) or any(w in f" {line.lower()} " for w in _EXP_WORDS)
    ][:8]

    suggested_bio = ""
    if headline or skills:
        parts: list[str] = []
        if headline:
            parts.append(headline.rstrip("."))
        if skills:
            parts.append("Skills evidenced: " + ", ".join(skills[:6]))
        suggested_bio = ". ".join(parts) + "."

    return {
        "name": name,
        "headline": headline,
        "email": email_match.group(0) if email_match else "",
        "phone": phone_match.group(0).strip() if phone_match else "",
        "github_url": github_match.group(0) if github_match else "",
        "linkedin_url": linkedin_match.group(0) if linkedin_match else "",
        "portfolio_url": other_links[0] if other_links else "",
        "skills": skills,
        "education": education,
        "experience": experience,
        "suggested_bio": suggested_bio,
        "text_chars": len(truncated),
        "word_count": len(truncated.split()),
        "lines_read": len(lines),
        "readable": bool(truncated),
    }


def parse_resume(filename: str, content_type: str, data: bytes) -> dict:
    text, source = extract_text(filename, content_type, data)
    parsed = parse_resume_text(text)
    parsed["source"] = source
    parsed["readable"] = bool(text.strip())
    if source == "unsupported":
        parsed["warning"] = (
            "This older .doc format cannot be read in the browser. "
            "Save it as PDF or DOCX and upload again."
        )
    elif not parsed["readable"]:
        parsed["warning"] = (
            "No selectable text was found. If this is a scanned PDF, upload a "
            "text-based copy or paste your CV below."
        )
    return parsed
