"""Upload hygiene shared by every endpoint that accepts a file.

* ``matches_declared_type`` — the browser's Content-Type is a claim, not a
  fact. We check the file's own signature so a renamed executable or an HTML
  page labelled "application/pdf" is refused before it is stored and later
  served to an administrator.
* ``safe_filename`` — filenames end up in ``Content-Disposition`` headers and
  in CSV exports; path parts, quotes and control characters are stripped.
"""
from __future__ import annotations

import re
import unicodedata

_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (b"PK\x03\x04",),
    "application/msword": (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
}


def matches_declared_type(content: bytes, content_type: str | None) -> bool:
    kind = (content_type or "").split(";")[0].strip().lower()
    if kind == "text/plain":
        return b"\x00" not in content[:4096]
    signatures = _SIGNATURES.get(kind)
    if signatures is None:
        return False
    if kind == "application/pdf":
        # Some generators put a few bytes of junk before the header.
        return content[:1024].find(b"%PDF-") != -1
    return any(content.startswith(sig) for sig in signatures)


def safe_filename(name: str | None, fallback: str = "file") -> str:
    name = unicodedata.normalize("NFKC", name or "")
    name = name.replace("\\", "/").rsplit("/", 1)[-1]
    name = re.sub(r"[\x00-\x1f\x7f\"';<>|*?:]", "", name).strip(" .")
    return name[:150] or fallback
