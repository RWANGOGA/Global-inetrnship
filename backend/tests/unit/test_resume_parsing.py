"""Resume text extraction and parsing — dependency-free by design."""
import io
import zipfile

from app.application.resume_parsing import extract_text, parse_resume, parse_resume_text


CV_TEXT = """AMINA NAKATO
Product Design Intern
amina@example.com | +256 700 123 456
github.com/aminan | linkedin.com/in/aminan | https://amina.design

EDUCATION
Makerere University — BSc Computer Science, 2023 - 2026

EXPERIENCE
Design Intern, Lumen Labs, 2025 - Present
Built a component library in Figma and ran usability tests.

SKILLS
Figma, UI Design, Prototyping, React, JavaScript, SQL
"""


def test_pasted_text_yields_contact_links_and_taxonomy_skills():
    parsed = parse_resume_text(CV_TEXT)

    assert parsed["email"] == "amina@example.com"
    assert "github.com/aminan" in parsed["github_url"]
    assert "linkedin.com/in/aminan" in parsed["linkedin_url"]
    assert parsed["portfolio_url"] == "https://amina.design"
    assert parsed["name"].upper() == "AMINA NAKATO"
    assert parsed["headline"] == "Product Design Intern"
    for skill in ("Figma", "UI Design", "Prototyping", "React", "JavaScript", "SQL"):
        assert skill in parsed["skills"]
    assert any("Makerere" in line for line in parsed["education"])
    assert any("2025" in line for line in parsed["experience"])
    assert parsed["readable"] is True


def test_plain_text_upload_is_read():
    text, source = extract_text("cv.txt", "text/plain", CV_TEXT.encode())
    assert source == "text"
    assert "Makerere University" in text


def test_docx_paragraphs_become_separate_lines():
    document = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        "<w:body><w:p><w:r><w:t>AMINA NAKATO</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Figma and SQL</w:t></w:r></w:p></w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", document)

    text, source = extract_text(
        "cv.docx",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        buffer.getvalue(),
    )
    assert source == "docx"
    assert text.splitlines()[0] == "AMINA NAKATO"
    assert "Figma and SQL" in text


def test_uncompressed_pdf_text_operators_are_read():
    pdf = (
        b"%PDF-1.4\n"
        b"stream\n"
        b"BT (AMINA NAKATO) Tj T* (Figma and SQL) Tj ET\n"
        b"endstream\n"
        b"%%EOF"
    )
    text, source = extract_text("cv.pdf", "application/pdf", pdf)
    assert source == "pdf"
    assert "AMINA NAKATO" in text
    assert "Figma and SQL" in text


def test_legacy_doc_reports_a_useful_warning():
    parsed = parse_resume("cv.doc", "application/msword", b"\xd0\xcf\x11\xe0binary")
    assert parsed["readable"] is False
    assert parsed["source"] == "unsupported"
    assert "PDF or DOCX" in parsed["warning"]


def test_unreadable_pdf_suggests_pasting_the_cv():
    parsed = parse_resume("scan.pdf", "application/pdf", b"%PDF-1.4\nno text here")
    assert parsed["readable"] is False
    assert "paste" in parsed["warning"].lower()
