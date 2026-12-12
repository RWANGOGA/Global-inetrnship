"""Dependency-free resume text extraction and structured parsing."""
import io
import random
import zipfile
import zlib

import pytest

from app.domain import assessments as bank
from app.domain.resume_parser import heading_for, parse_resume
from app.domain.resume_text import UnsupportedDocument, extract_text

# ---- builders -----------------------------------------------------------------


def build_pdf(content: bytes, *, compress: bool = False, to_unicode: bytes | None = None, objstm: bool = False) -> bytes:
    """A minimal but well-formed PDF: catalog → pages → page → content + font."""
    stream = zlib.compress(content) if compress else content
    filt = b" /Filter /FlateDecode" if compress else b""
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        4: b"<< /Length %d%s >>\nstream\n" % (len(stream), filt) + stream + b"\nendstream",
    }
    font = b"<< /Type /Font /Subtype /Type0 /BaseFont /ABC /Encoding /Identity-H /ToUnicode 6 0 R >>" if to_unicode else b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"
    if to_unicode:
        cmap = zlib.compress(to_unicode)
        objects[6] = b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(cmap) + cmap + b"\nendstream"
    if objstm:
        # Put the font dictionary inside a compressed object stream (PDF 1.5+).
        header = b"5 0 "
        body = header + font
        packed = zlib.compress(body)
        objects[7] = b"<< /Type /ObjStm /N 1 /First %d /Length %d /Filter /FlateDecode >>\nstream\n" % (len(header), len(packed)) + packed + b"\nendstream"
    else:
        objects[5] = font
    out = io.BytesIO()
    out.write(b"%PDF-1.5\n%\xe2\xe3\xcf\xd3\n")
    for num in sorted(objects):
        out.write(b"%d 0 obj\n" % num + objects[num] + b"\nendobj\n")
    out.write(b"trailer\n<< /Root 1 0 R /Size %d >>\n%%%%EOF\n" % (max(objects) + 1))
    return out.getvalue()


def build_docx(paragraphs: list[str], header: list[str] | None = None, bullets: set[int] | None = None) -> bytes:
    ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'

    def para(text: str, bullet: bool) -> str:
        num = "<w:pPr><w:numPr><w:ilvl w:val=\"0\"/><w:numId w:val=\"1\"/></w:numPr></w:pPr>" if bullet else ""
        return f"<w:p>{num}<w:r><w:t xml:space=\"preserve\">{text}</w:t></w:r></w:p>"

    body = "".join(para(t, i in (bullets or set())) for i, t in enumerate(paragraphs))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", f"<w:document {ns}><w:body>{body}</w:body></w:document>")
        if header:
            zf.writestr("word/header1.xml", f"<w:hdr {ns}>{''.join(para(t, False) for t in header)}</w:hdr>")
    return buf.getvalue()


# ---- PDF ------------------------------------------------------------------------


def test_pdf_plain_text_operators_and_line_breaks():
    content = (
        b"BT /F1 12 Tf 72 720 Td (Jane Doe) Tj 0 -14 Td (Skills) Tj "
        b"0 -14 Td [(Python, S) 20 (QL)] TJ T* (Excel) ' ET"
    )
    result = extract_text(build_pdf(content), "cv.pdf")
    assert result.kind == "pdf"
    assert result.page_count == 1
    assert result.text.splitlines()[:3] == ["Jane Doe", "Skills", "Python, SQL"]
    assert "Excel" in result.text


def test_pdf_compressed_cid_font_uses_to_unicode_cmap():
    cmap = (
        b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        b"1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
        b"2 beginbfchar <0001> <0053> <0002> <0051> endbfchar\n"
        b"1 beginbfrange <0003> <0003> <004C> endbfrange\n"
        b"endcmap CMapName currentdict /CMap defineresource pop end end"
    )
    content = b"BT /F1 11 Tf 1 0 0 1 72 700 Tm <000100020003> Tj ET"
    for objstm in (False, True):
        result = extract_text(build_pdf(content, compress=True, to_unicode=cmap, objstm=objstm), "cv.pdf")
        assert result.text == "SQL"


def test_pdf_kerning_gap_becomes_a_space():
    content = b"BT /F1 12 Tf 72 700 Td [(Data) -400 (Analyst)] TJ ET"
    assert extract_text(build_pdf(content)).text == "Data Analyst"


def test_scanned_pdf_with_no_text_is_explained():
    with pytest.raises(UnsupportedDocument, match="scan"):
        extract_text(build_pdf(b"q 100 0 0 100 0 0 cm Q"), "scan.pdf")


# ---- DOCX / TXT / rejections ------------------------------------------------------


def test_docx_reads_header_then_body_and_marks_list_items():
    data = build_docx(["Experience", "Built dashboards in Excel"], header=["Amina Nakato"], bullets={1})
    result = extract_text(data, "cv.docx")
    assert result.kind == "docx"
    assert result.text.splitlines() == ["Amina Nakato", "Experience", "• Built dashboards in Excel"]


def test_txt_utf8_and_utf16():
    assert extract_text("Résumé\nSQL".encode("utf-8"), "cv.txt").text == "Résumé\nSQL"
    assert extract_text("Résumé".encode("utf-16"), "cv.txt").text == "Résumé"


@pytest.mark.parametrize(
    "content,name,message",
    [
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 64, "old.doc", ".docx"),
        (b"", "empty.pdf", "empty"),
        (b"\x89PNG\r\n\x1a\n" + b"\x00" * 64, "photo.png", "Images"),
    ],
)
def test_unsupported_files_get_actionable_messages(content, name, message):
    with pytest.raises(UnsupportedDocument, match=message):
        extract_text(content, name)


# ---- Parser -------------------------------------------------------------------------

SAMPLE = """AMINA NAKATO
Kampala, Uganda | amina@example.com | +256 772 123 456
linkedin.com/in/amina | github.com/amina

PROFILE
Third-year student who builds dashboards.

EDUCATION
Makerere University
Bachelor of Science in Computer Science, Year 3
Aug 2023 – Present | CGPA: 4.2/5.0

WORK EXPERIENCE
Data Analyst Intern, Uganda Bureau of Statistics
Jun 2024 – Sep 2024
• Cleaned 120,000 survey records in Python and SQL
• Built a Power BI dashboard used by 3 offices

SKILLS
Python, SQL, Excel, Docker, Kubernetes
"""


def test_headings_are_recognised_in_common_spellings():
    assert heading_for("WORK EXPERIENCE") == "experience"
    assert heading_for("E D U C A T I O N") == "education"
    assert heading_for("Technical Skills:") == "skills"
    assert heading_for("Built a dashboard for the team") is None


def test_parse_extracts_contact_education_experience():
    parsed = parse_resume(SAMPLE)
    assert parsed.contact["name"] == "Amina Nakato"
    assert parsed.contact["email"] == "amina@example.com"
    assert parsed.contact["phone"] == "+256 772 123 456"
    assert parsed.contact["links"]["linkedin"] == "linkedin.com/in/amina"
    assert parsed.education[0].institution == "Makerere University"
    assert parsed.profile_suggestion == {
        "course": "Computer Science", "university": "Makerere University",
        "year": "Year 3", "cgpa": 4.2, "cgpa_scale": 5.0,
    }
    job = parsed.experience[0]
    assert (job.title, job.organisation, job.months) == ("Data Analyst Intern", "Uganda Bureau of Statistics", 4)
    assert len(job.highlights) == 2


def test_skills_are_taxonomy_resolved_with_evidence_and_confidence():
    parsed = parse_resume(SAMPLE, owned_skills=["Excel"])
    by_name = {s.name: s for s in parsed.skills}
    assert {"Python", "SQL", "Excel", "Dashboards"} <= set(by_name)
    assert by_name["Python"].confidence == "high"
    assert "experience" in by_name["Python"].sections and "skills" in by_name["Python"].sections
    assert "Python" in by_name["Python"].evidence
    # Already owned skills are shown but not pre-selected.
    assert by_name["Excel"].selected is False
    # Outside the taxonomy: listed, never resolved to a matcher skill.
    assert parsed.other_skills == ["Docker", "Kubernetes"]
    assert "Kubernetes" not in by_name


def test_quality_tips_point_at_missing_parts():
    parsed = parse_resume("Jane Doe\njane@example.com\nSKILLS\nExcel")
    assert parsed.quality["score"] < 50
    assert any("Experience" in tip for tip in parsed.quality["tips"])


# ---- Assessment bank -------------------------------------------------------------------


def test_every_assessed_skill_is_in_the_taxonomy_and_has_enough_questions():
    from app.domain.matching import SKILL_NAMES

    for skill in bank.assessed_skills():
        assert skill in SKILL_NAMES
        pool = [q for q in bank.QUESTION_BANK if q.skill == skill]
        assert len(pool) >= bank.QUESTIONS_PER_ATTEMPT
        assert all(0 <= q.answer < len(q.options) == 4 for q in pool)
    assert len({q.id for q in bank.QUESTION_BANK}) == len(bank.QUESTION_BANK)


def test_grading_follows_the_shuffled_order_not_the_bank_order():
    ids, order = bank.draw("SQL", random.Random(7))
    presented = bank.present(ids, order)
    assert all("answer" not in q for q in presented)
    answers = {qid: order[qid].index(bank.QUESTIONS_BY_ID[qid].answer) for qid in ids}
    perfect = bank.grade(ids, order, answers)
    assert (perfect.score, perfect.passed, perfect.level) == (100, True, "Advanced")

    one_wrong = dict(answers)
    first = ids[0]
    one_wrong[first] = (answers[first] + 1) % 4
    graded = bank.grade(ids, order, one_wrong)
    assert graded.correct == bank.QUESTIONS_PER_ATTEMPT - 1
    assert graded.passed is (graded.score >= bank.PASS_MARK)
    assert graded.review[0]["is_correct"] is False
    assert bank.grade(ids, order, {}).passed is False
