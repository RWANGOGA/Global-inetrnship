"""Serve a stored document for preview or download (admins and employers).

Word files are turned into plain text for preview so they can be read in the
browser; everything else is sent as stored, never cached, never sniffed.
"""
from io import BytesIO
from urllib.parse import quote
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException, Response


def document_file_response(document, download: bool) -> Response:
    content = document.content
    content_type = document.content_type or "application/octet-stream"
    docx_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if not download and content_type == docx_type:
        try:
            with ZipFile(BytesIO(content)) as archive:
                document_xml = archive.getinfo("word/document.xml")
                if document_xml.file_size > 5 * 1024 * 1024:
                    raise HTTPException(status_code=413, detail="Word document is too large to preview")
                root = ElementTree.fromstring(archive.read(document_xml))
        except (BadZipFile, KeyError, ElementTree.ParseError) as exc:
            raise HTTPException(status_code=422, detail="Word document preview is unavailable") from exc

        word_namespace = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        paragraphs = []
        for paragraph in root.iter(f"{word_namespace}p"):
            pieces = []
            for element in paragraph.iter():
                if element.tag == f"{word_namespace}t":
                    pieces.append(element.text or "")
                elif element.tag == f"{word_namespace}tab":
                    pieces.append("\t")
                elif element.tag == f"{word_namespace}br":
                    pieces.append("\n")
            paragraphs.append("".join(pieces))
        content = "\n".join(paragraphs).encode("utf-8")
        content_type = "text/plain; charset=utf-8"

    disposition = "attachment" if download else "inline"
    filename = quote(document.filename, safe="")
    return Response(
        content=content,
        media_type=content_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "SAMEORIGIN",
        },
    )
