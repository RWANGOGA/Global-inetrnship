"""Turn an uploaded resume file into plain text — with the standard library only.

Why no dependency: the backend image is small on purpose and the parsing needs
are narrow. A resume is a text document; we need its words in reading order,
not its layout. Everything here is ``zlib``, ``zipfile`` and ``xml.etree``.

Supported:

* **PDF** — classic and compressed object streams (PDF 1.5+), FlateDecode /
  ASCIIHex / ASCII85 filters, ``ToUnicode`` CMaps for CID fonts (what Word,
  Google Docs and Canva emit), Form XObjects, and a line-break heuristic from
  the text matrix. Scanned (image-only) PDFs carry no text; we say so instead
  of returning an empty parse that looks like a bug.
* **DOCX** — headers first (names and contact lines often live there), then
  the body, paragraphs and table cells in document order.
* **TXT** — UTF-8 / UTF-16 (BOM-detected), with a cp1252 fallback.

Legacy binary ``.doc`` is detected and refused with an actionable message.
"""
from __future__ import annotations

import base64
import io
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

MAX_BYTES = 5 * 1024 * 1024
# Guard rails so a hostile file cannot make us spin: content streams beyond
# this are truncated, and Form XObjects nest at most this deep.
_MAX_STREAM_BYTES = 8 * 1024 * 1024
_MAX_FORM_DEPTH = 4
_MAX_TEXT_CHARS = 60_000


class UnsupportedDocument(ValueError):
    """The bytes are not a format we can read. The message is user-facing."""


@dataclass
class ExtractedText:
    kind: str  # "pdf" | "docx" | "txt"
    text: str
    page_count: int = 0
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def detect_kind(content: bytes, filename: str = "") -> str:
    name = (filename or "").lower()
    head = content[:8]
    if content.lstrip()[:5] == b"%PDF-":
        return "pdf"
    if head[:2] == b"PK":
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                if "word/document.xml" in zf.namelist():
                    return "docx"
        except zipfile.BadZipFile:
            pass
        raise UnsupportedDocument(
            "This archive is not a Word document. Upload a PDF, DOCX or TXT resume."
        )
    if head == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise UnsupportedDocument(
            "Older Word (.doc) files cannot be read. Open it in Word or Google Docs "
            "and save it as .docx or PDF, then upload again."
        )
    if name.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic")):
        raise UnsupportedDocument(
            "Images cannot be read as text. Upload your resume as a PDF, DOCX or TXT."
        )
    if _looks_like_text(content):
        return "txt"
    raise UnsupportedDocument("Unrecognised file. Upload a PDF, DOCX or TXT resume.")


def extract_text(content: bytes, filename: str = "") -> ExtractedText:
    if not content:
        raise UnsupportedDocument("The file is empty.")
    if len(content) > MAX_BYTES:
        raise UnsupportedDocument("Resume must be 5 MB or smaller.")
    kind = detect_kind(content, filename)
    if kind == "pdf":
        result = _extract_pdf(content)
    elif kind == "docx":
        result = _extract_docx(content)
    else:
        result = ExtractedText(kind="txt", text=_decode_text(content))
    result.text = _clean(result.text)[:_MAX_TEXT_CHARS]
    if not result.text.strip():
        if kind == "pdf":
            raise UnsupportedDocument(
                "This PDF has no selectable text — it is probably a scan or a photo. "
                "Export the resume from Word or Google Docs as PDF, or upload the DOCX."
            )
        raise UnsupportedDocument("No readable text was found in this file.")
    return result


# ---------------------------------------------------------------------------
# Plain text
# ---------------------------------------------------------------------------

def _looks_like_text(content: bytes) -> bool:
    sample = content[:4096]
    if sample.startswith((b"\xef\xbb\xbf", b"\xff\xfe", b"\xfe\xff")):
        return True
    if b"\x00" in sample:
        return False
    printable = sum(1 for b in sample if b in (9, 10, 13) or 32 <= b < 127 or b >= 128)
    return printable / max(len(sample), 1) > 0.95


def _decode_text(content: bytes) -> str:
    if content.startswith(b"\xef\xbb\xbf"):
        return content[3:].decode("utf-8", errors="replace")
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16", errors="replace")
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


_LIGATURES = {
    "ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl",
    "‐": "-", "‑": "-", " ": " ", "​": "", "﻿": "",
}


def _clean(text: str) -> str:
    for src, dst in _LIGATURES.items():
        text = text.replace(src, dst)
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    lines = [re.sub(r"[ \t\f\v]+", " ", line).strip() for line in text.split("\n")]
    out: list[str] = []
    for line in lines:
        if not line and (not out or not out[-1]):
            continue
        out.append(line)
    return "\n".join(out).strip()


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _docx_part_text(xml_bytes: bytes) -> list[str]:
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return []
    lines: list[str] = []
    for para in root.iter(f"{_W}p"):
        buf: list[str] = []
        for node in para.iter():
            tag = node.tag
            if tag == f"{_W}t" and node.text:
                buf.append(node.text)
            elif tag == f"{_W}tab":
                buf.append("\t")
            elif tag in (f"{_W}br", f"{_W}cr"):
                buf.append("\n")
        # A numbered/bulleted paragraph carries w:numPr; keep a bullet so the
        # parser can tell a highlight from a heading.
        is_list = para.find(f"{_W}pPr/{_W}numPr") is not None
        text = "".join(buf)
        if text.strip():
            lines.append(("• " if is_list else "") + text)
    return lines


def _extract_docx(content: bytes) -> ExtractedText:
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise UnsupportedDocument("This Word file is damaged and cannot be opened.") from exc
    with zf:
        names = zf.namelist()
        lines: list[str] = []
        for name in sorted(n for n in names if re.match(r"word/header\d*\.xml$", n)):
            lines.extend(_docx_part_text(zf.read(name)))
        lines.extend(_docx_part_text(zf.read("word/document.xml")))
    # Headers repeat on every page in the source but appear once here; still,
    # drop exact duplicate lines that sit next to each other.
    deduped = [line for i, line in enumerate(lines) if i == 0 or line != lines[i - 1]]
    return ExtractedText(kind="docx", text="\n".join(deduped))


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------

_OBJ_RE = re.compile(rb"(\d+)\s+(\d+)\s+obj\b")
_REF_RE = re.compile(rb"(\d+)\s+\d+\s+R")


@dataclass
class _PdfObject:
    body: bytes  # dictionary / value text, stream excluded
    stream: bytes | None = None  # raw (still encoded) stream bytes


class _Pdf:
    def __init__(self, content: bytes) -> None:
        self.content = content
        self.objects: dict[int, _PdfObject] = {}
        self.warnings: list[str] = []
        self._decoded: dict[int, bytes] = {}
        self._cmaps: dict[int, "_CMap | None"] = {}
        self._parse_objects()
        self._expand_object_streams()

    # -- object table -------------------------------------------------------

    def _parse_objects(self) -> None:
        data = self.content
        for match in _OBJ_RE.finditer(data):
            num = int(match.group(1))
            start = match.end()
            end = data.find(b"endobj", start)
            if end == -1:
                end = len(data)
            chunk = data[start:end]
            stream = None
            body = chunk
            s_idx = _find_stream_keyword(chunk)
            if s_idx != -1:
                body = chunk[:s_idx]
                raw_start = s_idx + len(b"stream")
                if chunk[raw_start:raw_start + 2] == b"\r\n":
                    raw_start += 2
                elif chunk[raw_start:raw_start + 1] in (b"\n", b"\r"):
                    raw_start += 1
                length = _direct_int(body, b"/Length")
                if length is not None and raw_start + length <= len(chunk):
                    stream = chunk[raw_start:raw_start + length]
                else:
                    e_idx = chunk.rfind(b"endstream")
                    stream = chunk[raw_start:e_idx if e_idx != -1 else len(chunk)]
                    stream = stream.rstrip(b"\r\n")
            # Later definitions win (incremental updates append new versions).
            self.objects[num] = _PdfObject(body=body, stream=stream)

    def _expand_object_streams(self) -> None:
        for num, obj in list(self.objects.items()):
            if obj.stream is None or not re.search(rb"/Type\s*/ObjStm", obj.body):
                continue
            data = self.decoded(num)
            first = _direct_int(obj.body, b"/First")
            count = _direct_int(obj.body, b"/N")
            if not data or first is None or count is None:
                continue
            header = data[:first].split()
            pairs = [(int(header[i]), int(header[i + 1])) for i in range(0, min(len(header) - 1, count * 2), 2)]
            for idx, (obj_num, offset) in enumerate(pairs):
                start = first + offset
                end = first + pairs[idx + 1][1] if idx + 1 < len(pairs) else len(data)
                # Objects in a stream never carry streams themselves; only
                # fill gaps so a newer classic definition is not overwritten.
                self.objects.setdefault(obj_num, _PdfObject(body=data[start:end]))

    # -- helpers ------------------------------------------------------------

    def resolve(self, value: bytes) -> bytes:
        """If ``value`` is ``n 0 R`` return that object's body, else ``value``."""
        ref = re.fullmatch(rb"\s*(\d+)\s+\d+\s+R\s*", value)
        if ref:
            obj = self.objects.get(int(ref.group(1)))
            return obj.body if obj else b""
        return value

    def decoded(self, num: int) -> bytes:
        if num in self._decoded:
            return self._decoded[num]
        obj = self.objects.get(num)
        out = b""
        if obj is not None and obj.stream is not None:
            out = _decode_stream(obj.body, obj.stream[:_MAX_STREAM_BYTES], self.warnings)
        self._decoded[num] = out
        return out

    def dict_entry(self, body: bytes, key: bytes) -> bytes | None:
        """Raw value of ``key`` in a dictionary body (dict, array, ref or atom)."""
        idx = _find_key(body, key)
        if idx == -1:
            return None
        return _read_value(body, idx + len(key))

    def cmap_for_font(self, font_ref: bytes) -> "_CMap | None":
        ref = re.fullmatch(rb"\s*(\d+)\s+\d+\s+R\s*", font_ref or b"")
        if not ref:
            return None
        num = int(ref.group(1))
        if num in self._cmaps:
            return self._cmaps[num]
        cmap = None
        font = self.objects.get(num)
        if font is not None:
            tu = self.dict_entry(font.body, b"/ToUnicode")
            tu_ref = re.fullmatch(rb"\s*(\d+)\s+\d+\s+R\s*", tu or b"")
            if tu_ref:
                cmap = _CMap.parse(self.decoded(int(tu_ref.group(1))))
            if cmap is None:
                # Simple fonts with a Differences array still read fine as
                # WinAnsi for ASCII text, so fall through to None.
                pass
        self._cmaps[num] = cmap
        return cmap

    # -- page tree ------------------------------------------------------------

    def pages(self) -> list[int]:
        root_num = None
        trailer = re.findall(rb"/Root\s+(\d+)\s+\d+\s+R", self.content)
        if trailer:
            root_num = int(trailer[-1])
        ordered: list[int] = []
        if root_num is not None and root_num in self.objects:
            pages_ref = self.dict_entry(self.objects[root_num].body, b"/Pages")
            ref = re.match(rb"\s*(\d+)", pages_ref or b"")
            if ref:
                self._walk(int(ref.group(1)), ordered, set())
        if not ordered:
            ordered = sorted(
                n for n, o in self.objects.items()
                if re.search(rb"/Type\s*/Page(?![a-zA-Z])", o.body)
            )
        return ordered

    def _walk(self, num: int, out: list[int], seen: set[int]) -> None:
        if num in seen or num not in self.objects:
            return
        seen.add(num)
        body = self.objects[num].body
        if re.search(rb"/Type\s*/Pages", body):
            kids = self.dict_entry(body, b"/Kids") or b""
            for kid in _REF_RE.findall(self.resolve(kids)):
                self._walk(int(kid), out, seen)
        elif re.search(rb"/Type\s*/Page(?![a-zA-Z])", body):
            out.append(num)

    def page_resources(self, num: int) -> bytes:
        seen: set[int] = set()
        while num in self.objects and num not in seen:
            seen.add(num)
            body = self.objects[num].body
            res = self.dict_entry(body, b"/Resources")
            if res is not None:
                return self.resolve(res)
            parent = self.dict_entry(body, b"/Parent")
            ref = re.match(rb"\s*(\d+)", parent or b"")
            if not ref:
                break
            num = int(ref.group(1))
        return b""

    def page_contents(self, num: int) -> bytes:
        body = self.objects[num].body
        contents = self.dict_entry(body, b"/Contents")
        if contents is None:
            return b""
        contents = contents.strip()
        refs: list[bytes]
        if contents.startswith(b"["):
            refs = _REF_RE.findall(contents)
        else:
            resolved = self.resolve(contents).strip()
            # An indirect reference to an *array* of streams.
            refs = _REF_RE.findall(resolved) if resolved.startswith(b"[") else _REF_RE.findall(contents)
        return b"\n".join(self.decoded(int(r)) for r in refs)

    def named_refs(self, resources: bytes, kind: bytes) -> dict[bytes, bytes]:
        """``/Font`` or ``/XObject`` sub-dictionary as ``{name: "n 0 R"}``."""
        sub = self.dict_entry(resources, kind)
        if sub is None:
            return {}
        sub = self.resolve(sub)
        return {
            m.group(1): m.group(2)
            for m in re.finditer(rb"/([^\s/<>\[\]()]+)\s+(\d+\s+\d+\s+R)", sub)
        }


def _find_stream_keyword(chunk: bytes) -> int:
    for match in re.finditer(rb"stream(?:\r\n|\n|\r)", chunk):
        start = match.start()
        if chunk[start - 3:start] != b"end":
            return start
    return -1


def _find_key(body: bytes, key: bytes) -> int:
    for match in re.finditer(re.escape(key) + rb"(?![A-Za-z0-9])", body):
        return match.start()
    return -1


def _direct_int(body: bytes, key: bytes) -> int | None:
    m = re.search(re.escape(key) + rb"\s+(\d+)(?!\s+\d+\s+R)", body)
    return int(m.group(1)) if m else None


def _read_value(body: bytes, pos: int) -> bytes:
    n = len(body)
    while pos < n and body[pos:pos + 1].isspace():
        pos += 1
    if pos >= n:
        return b""
    ch = body[pos:pos + 1]
    if body[pos:pos + 2] == b"<<":
        depth, i = 0, pos
        while i < n:
            if body[i:i + 2] == b"<<":
                depth += 1
                i += 2
                continue
            if body[i:i + 2] == b">>":
                depth -= 1
                i += 2
                if depth == 0:
                    return body[pos:i]
                continue
            i += 1
        return body[pos:]
    if ch == b"[":
        depth, i = 0, pos
        while i < n:
            c = body[i:i + 1]
            if c == b"[":
                depth += 1
            elif c == b"]":
                depth -= 1
                if depth == 0:
                    return body[pos:i + 1]
            i += 1
        return body[pos:]
    if ch == b"<":  # hex string
        end = body.find(b">", pos)
        return body[pos:end + 1] if end != -1 else body[pos:]
    if ch == b"(":  # literal string with balanced parentheses and escapes
        depth, i = 0, pos
        while i < n:
            c = body[i:i + 1]
            if c == b"\\":
                i += 2
                continue
            if c == b"(":
                depth += 1
            elif c == b")":
                depth -= 1
                if depth == 0:
                    return body[pos:i + 1]
            i += 1
        return body[pos:]
    ref = re.match(rb"\d+\s+\d+\s+R", body[pos:])
    if ref:
        return ref.group(0)
    atom = re.match(rb"/?[^\s/<>\[\]()]+", body[pos:])
    return atom.group(0) if atom else b""


def _decode_stream(body: bytes, data: bytes, warnings: list[str]) -> bytes:
    filters = re.findall(rb"/(FlateDecode|Fl|ASCIIHexDecode|AHx|ASCII85Decode|A85|DCTDecode|JPXDecode|CCITTFaxDecode|JBIG2Decode|LZWDecode|RunLengthDecode)", body.split(b"/DecodeParms")[0])
    for name in filters:
        if name in (b"FlateDecode", b"Fl"):
            try:
                data = zlib.decompress(data)
            except zlib.error:
                try:
                    data = zlib.decompressobj().decompress(data)
                except zlib.error:
                    return b""
        elif name in (b"ASCIIHexDecode", b"AHx"):
            hexdata = re.sub(rb"[^0-9A-Fa-f]", b"", data.split(b">")[0])
            if len(hexdata) % 2:
                hexdata += b"0"
            data = bytes.fromhex(hexdata.decode())
        elif name in (b"ASCII85Decode", b"A85"):
            try:
                payload = data.strip()
                if payload.startswith(b"<~"):
                    payload = payload[2:]
                if not payload.endswith(b"~>"):
                    payload += b"~>"
                data = base64.a85decode(b"<~" + payload, adobe=True)
            except ValueError:
                return b""
        else:
            # Image or unsupported codec — not text.
            return b""
    return data


class _CMap:
    """A ToUnicode CMap: character code (bytes) → unicode text."""

    def __init__(self, mapping: dict[bytes, str], code_lengths: set[int]) -> None:
        self.mapping = mapping
        self.code_lengths = sorted(code_lengths or {1}, reverse=True)

    @staticmethod
    def _unhex(h: bytes) -> str:
        raw = bytes.fromhex(h.decode() if len(h) % 2 == 0 else (h + b"0").decode())
        try:
            return raw.decode("utf-16-be")
        except UnicodeDecodeError:
            return raw.decode("latin-1")

    @classmethod
    def parse(cls, data: bytes) -> "_CMap | None":
        if not data:
            return None
        mapping: dict[bytes, str] = {}
        lengths: set[int] = set()
        for cs in re.finditer(rb"begincodespacerange(.*?)endcodespacerange", data, re.S):
            for lo, _hi in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", cs.group(1)):
                lengths.add(len(lo) // 2)
        for block in re.finditer(rb"beginbfchar(.*?)endbfchar", data, re.S):
            for src, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", block.group(1)):
                mapping[bytes.fromhex(src.decode())] = cls._unhex(dst) if dst else ""
                lengths.add(len(src) // 2)
        for block in re.finditer(rb"beginbfrange(.*?)endbfrange", data, re.S):
            body = block.group(1)
            for m in re.finditer(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]*>)", body):
                lo_h, hi_h, dst = m.groups()
                lo, hi = int(lo_h, 16), int(hi_h, 16)
                width = len(lo_h) // 2
                lengths.add(width)
                if hi - lo > 65535:
                    continue
                if dst.startswith(b"["):
                    items = re.findall(rb"<([0-9A-Fa-f]*)>", dst)
                    for offset, item in enumerate(items):
                        mapping[(lo + offset).to_bytes(width, "big")] = cls._unhex(item) if item else ""
                else:
                    base_hex = dst[1:-1]
                    if not base_hex:
                        continue
                    base = int(base_hex, 16)
                    blen = len(base_hex) // 2
                    for offset in range(hi - lo + 1):
                        try:
                            text = (base + offset).to_bytes(blen, "big").decode("utf-16-be")
                        except (UnicodeDecodeError, OverflowError):
                            continue
                        mapping[(lo + offset).to_bytes(width, "big")] = text
        if not mapping:
            return None
        return cls(mapping, lengths)

    def decode(self, raw: bytes) -> str:
        out: list[str] = []
        i, n = 0, len(raw)
        while i < n:
            for width in self.code_lengths:
                code = raw[i:i + width]
                if len(code) == width and code in self.mapping:
                    out.append(self.mapping[code])
                    i += width
                    break
            else:
                # Unmapped code: skip one code unit of the dominant width.
                i += self.code_lengths[-1] if self.code_lengths else 1
        return "".join(out)


# --- content-stream lexer ----------------------------------------------------

_DELIMS = b"()<>[]{}/%"
_WS = b" \t\r\n\f\x00"


def _lex(data: bytes):
    """Yield (kind, value) tokens: num, str, hex, name, op, '[', ']', dict."""
    i, n = 0, len(data)
    while i < n:
        c = data[i]
        if c in _WS:
            i += 1
            continue
        if c == 0x25:  # % comment
            j = data.find(b"\n", i)
            i = n if j == -1 else j + 1
            continue
        if c == 0x28:  # ( literal string
            depth, j, buf = 1, i + 1, bytearray()
            while j < n and depth:
                ch = data[j]
                if ch == 0x5C:  # backslash
                    j += 1
                    if j >= n:
                        break
                    e = data[j]
                    simple = {0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12, 0x28: 0x28, 0x29: 0x29, 0x5C: 0x5C}
                    if e in simple:
                        buf.append(simple[e])
                    elif 0x30 <= e <= 0x37:
                        octal = bytes([e])
                        while len(octal) < 3 and j + 1 < n and 0x30 <= data[j + 1] <= 0x37:
                            j += 1
                            octal += bytes([data[j]])
                        buf.append(int(octal, 8) & 0xFF)
                    elif e in (10, 13):
                        if e == 13 and j + 1 < n and data[j + 1] == 10:
                            j += 1
                    else:
                        buf.append(e)
                    j += 1
                    continue
                if ch == 0x28:
                    depth += 1
                elif ch == 0x29:
                    depth -= 1
                    if depth == 0:
                        break
                buf.append(ch)
                j += 1
            yield ("str", bytes(buf))
            i = j + 1
            continue
        if c == 0x3C:  # < hex string or << dict
            if i + 1 < n and data[i + 1] == 0x3C:
                depth, j = 0, i
                while j < n:
                    if data[j:j + 2] == b"<<":
                        depth += 1
                        j += 2
                        continue
                    if data[j:j + 2] == b">>":
                        depth -= 1
                        j += 2
                        if depth == 0:
                            break
                        continue
                    j += 1
                yield ("dict", data[i:j])
                i = j
                continue
            j = data.find(b">", i)
            j = n if j == -1 else j
            hexdata = re.sub(rb"[^0-9A-Fa-f]", b"", data[i + 1:j])
            if len(hexdata) % 2:
                hexdata += b"0"
            yield ("hex", bytes.fromhex(hexdata.decode()))
            i = j + 1
            continue
        if c == 0x5B:
            yield ("[", None)
            i += 1
            continue
        if c == 0x5D:
            yield ("]", None)
            i += 1
            continue
        if c == 0x2F:  # /Name
            j = i + 1
            while j < n and data[j] not in _WS and data[j] not in _DELIMS:
                j += 1
            yield ("name", data[i + 1:j])
            i = j
            continue
        j = i
        while j < n and data[j] not in _WS and data[j] not in _DELIMS:
            j += 1
        if j == i:
            i += 1
            continue
        word = data[i:j]
        i = j
        if re.fullmatch(rb"[+-]?(\d+\.?\d*|\.\d+)", word):
            yield ("num", float(word))
            continue
        if word == b"ID":
            # Inline image data: skip to the EI delimiter.
            k = data.find(b"EI", i)
            while k != -1 and not (k + 2 >= n or data[k + 2] in _WS):
                k = data.find(b"EI", k + 2)
            i = n if k == -1 else k + 2
            continue
        yield ("op", word)


def _winansi(raw: bytes) -> str:
    return raw.decode("cp1252", errors="replace").replace("�", "")


class _TextCollector:
    def __init__(self) -> None:
        self.parts: list[str] = []
        self.last_y: float | None = None
        self.last_x_end: float | None = None

    def newline(self) -> None:
        if self.parts and not self.parts[-1].endswith("\n"):
            self.parts.append("\n")

    def space(self) -> None:
        if self.parts and not self.parts[-1].endswith((" ", "\n")):
            self.parts.append(" ")

    def emit(self, text: str) -> None:
        if text:
            self.parts.append(text)


def _interpret(pdf: _Pdf, content: bytes, resources: bytes, out: _TextCollector, depth: int = 0) -> None:
    fonts = pdf.named_refs(resources, b"/Font")
    xobjects = pdf.named_refs(resources, b"/XObject")
    cmap: _CMap | None = None
    operands: list = []
    array: list | None = None
    leading = 0.0
    line_x = line_y = 0.0

    def show(raw: bytes) -> None:
        out.emit(cmap.decode(raw) if cmap else _winansi(raw))

    def move_to(x: float, y: float, absolute: bool) -> None:
        nonlocal line_x, line_y
        new_x, new_y = (x, y) if absolute else (line_x + x, line_y + y)
        if out.last_y is not None and abs(new_y - out.last_y) > 0.5:
            out.newline()
        elif new_x > line_x and out.parts:
            out.space()
        line_x, line_y = new_x, new_y
        out.last_y = new_y

    for kind, value in _lex(content):
        if kind == "[":
            array = []
            continue
        if kind == "]":
            operands.append(("array", array or []))
            array = None
            continue
        if array is not None:
            array.append((kind, value))
            continue
        if kind != "op":
            operands.append((kind, value))
            continue
        op = value
        try:
            if op == b"BT":
                line_x = line_y = 0.0
            elif op == b"Tf" and len(operands) >= 2 and operands[-2][0] == "name":
                cmap = pdf.cmap_for_font(fonts.get(operands[-2][1], b""))
            elif op == b"TL" and operands:
                leading = operands[-1][1]
            elif op in (b"Td", b"TD") and len(operands) >= 2:
                tx, ty = operands[-2][1], operands[-1][1]
                if op == b"TD":
                    leading = -ty
                move_to(tx, ty, absolute=False)
            elif op == b"Tm" and len(operands) >= 6:
                move_to(operands[-2][1], operands[-1][1], absolute=True)
            elif op == b"T*":
                move_to(0.0, -leading if leading else -1.0, absolute=False)
            elif op == b"Tj" and operands and operands[-1][0] in ("str", "hex"):
                show(operands[-1][1])
            elif op in (b"'", b'"') and operands and operands[-1][0] in ("str", "hex"):
                out.newline()
                show(operands[-1][1])
            elif op == b"TJ" and operands and operands[-1][0] == "array":
                for item_kind, item in operands[-1][1]:
                    if item_kind in ("str", "hex"):
                        show(item)
                    elif item_kind == "num" and item < -180:
                        out.space()
            elif op == b"ET":
                out.space()
            elif op == b"Do" and operands and operands[-1][0] == "name" and depth < _MAX_FORM_DEPTH:
                ref = xobjects.get(operands[-1][1])
                m = re.fullmatch(rb"\s*(\d+)\s+\d+\s+R\s*", ref or b"")
                if m:
                    num = int(m.group(1))
                    obj = pdf.objects.get(num)
                    if obj is not None and re.search(rb"/Subtype\s*/Form", obj.body):
                        sub_res = pdf.dict_entry(obj.body, b"/Resources")
                        _interpret(
                            pdf,
                            pdf.decoded(num),
                            pdf.resolve(sub_res) if sub_res is not None else resources,
                            out,
                            depth + 1,
                        )
        except (IndexError, TypeError, ValueError):
            pass
        operands = []


def _extract_pdf(content: bytes) -> ExtractedText:
    if b"/Encrypt" in content[-4096:] or re.search(rb"/Encrypt\s+\d+\s+\d+\s+R", content):
        raise UnsupportedDocument(
            "This PDF is password-protected. Remove the password (Print → Save as PDF) "
            "and upload it again."
        )
    pdf = _Pdf(content)
    pages = pdf.pages()
    texts: list[str] = []
    for num in pages:
        collector = _TextCollector()
        _interpret(pdf, pdf.page_contents(num), pdf.page_resources(num), collector)
        page_text = "".join(collector.parts)
        if page_text.strip():
            texts.append(page_text)
    return ExtractedText(
        kind="pdf",
        text="\n".join(texts),
        page_count=len(pages),
        warnings=pdf.warnings,
    )


# ---------------------------------------------------------------------------
# PDF metadata (used by document verification)
# ---------------------------------------------------------------------------

_INFO_KEYS = (b"Producer", b"Creator", b"CreationDate", b"ModDate", b"Title", b"Author")
_XMP_KEYS = {
    "Producer": rb"<pdf:Producer>(.*?)</pdf:Producer>",
    "Creator": rb"<xmp:CreatorTool>(.*?)</xmp:CreatorTool>",
    "CreationDate": rb"<xmp:CreateDate>(.*?)</xmp:CreateDate>",
    "ModDate": rb"<xmp:ModifyDate>(.*?)</xmp:ModifyDate>",
}


def _pdf_string(raw: bytes) -> str:
    raw = raw.strip()
    if raw.startswith(b"(") and raw.endswith(b")"):
        value = next((v for k, v in _lex(raw) if k == "str"), b"")
    elif raw.startswith(b"<") and raw.endswith(b">"):
        hexdata = re.sub(rb"[^0-9A-Fa-f]", b"", raw[1:-1])
        value = bytes.fromhex((hexdata + b"0" * (len(hexdata) % 2)).decode()) if hexdata else b""
    else:
        return ""
    if value.startswith(b"\xfe\xff"):
        return value[2:].decode("utf-16-be", errors="replace").strip()
    return value.decode("cp1252", errors="replace").strip()


def pdf_date(value: str) -> str:
    """``D:20240115093000+03'00'`` or XMP ``2024-01-15T09:30:00`` → ``2024-01-15T09:30:00``."""
    m = re.search(r"(\d{4})-?(\d{2})-?(\d{2})(?:T?(\d{2}):?(\d{2}):?(\d{2})?)?", value or "")
    if not m:
        return ""
    y, mo, d, h, mi, s = m.groups()
    if h:
        return f"{y}-{mo}-{d}T{h}:{mi}:{s or '00'}"
    return f"{y}-{mo}-{d}"


def pdf_info(content: bytes) -> dict:
    """Document information for a PDF: producer/creator tools, dates,
    page count, revision count and encryption — the signals a reviewer uses
    to spot a file that was edited after it was issued."""
    info: dict = {"encrypted": bool(re.search(rb"/Encrypt\s+\d+\s+\d+\s+R", content)),
                  "revisions": max(1, len(re.findall(rb"%%EOF", content)))}
    try:
        pdf = _Pdf(content)
    except Exception:  # pragma: no cover - malformed files
        return info
    info["pages"] = len(pdf.pages())
    bodies = [o.body for o in pdf.objects.values()]
    for key in _INFO_KEYS:
        for body in bodies:
            idx = _find_key(body, b"/" + key)
            if idx == -1:
                continue
            raw = _read_value(body, idx + len(key) + 1)
            if raw.strip().endswith(b"R"):
                raw = pdf.resolve(raw)
            text = _pdf_string(raw)
            if text:
                info[key.decode()] = text
                break
    # XMP metadata stream (newer tools write only this).
    for num, obj in pdf.objects.items():
        if obj.stream is None or not re.search(rb"/Type\s*/Metadata", obj.body):
            continue
        xmp = pdf.decoded(num) or obj.stream
        for key, pattern in _XMP_KEYS.items():
            m = re.search(pattern, xmp, re.S)
            if m and key not in info:
                info[key] = m.group(1).decode("utf-8", errors="replace").strip()
    for key in ("CreationDate", "ModDate"):
        if key in info:
            info[key] = pdf_date(info[key]) or info[key]
    return info
