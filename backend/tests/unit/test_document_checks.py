"""Automatic document checks: type mismatch, identity, CGPA, metadata, duplicates."""
from datetime import date

from app.domain.document_checks import DuplicateHit, Expectations, analyse, classify

EXPECT = Expectations(full_name="Amina Nakato", university="Makerere University", cgpa=4.2)
TODAY = date(2026, 12, 12)


def _pdf(lines: list[str], *, producer: str = "", mod: str = "", revisions: int = 1) -> bytes:
    ops = " ".join(f"({line}) Tj 0 -14 Td" for line in lines)
    stream = f"BT /F1 11 Tf 72 720 Td {ops} ET".encode()
    info = ""
    if producer or mod:
        info = f"<< /Producer ({producer}) /CreationDate (D:20240101090000) /ModDate ({mod or 'D:20240101090000'}) >>"
    objs = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        3: b"<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        4: b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        5: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    if info:
        objs[6] = info.encode()
    out = b"%PDF-1.4\n" + b"".join(b"%d 0 obj\n" % n + body + b"\nendobj\n" for n, body in objs.items())
    trailer = b"trailer\n<< /Root 1 0 R" + (b" /Info 6 0 R" if info else b"") + b" >>\n%%EOF\n"
    return out + trailer * revisions


NATIONAL_ID = ["THE REPUBLIC OF UGANDA", "NATIONAL IDENTITY CARD", "SURNAME NAKATO GIVEN NAME AMINA",
               "NATIONALITY UGA SEX F DATE OF BIRTH 12.04.2003", "NIN CF03012345678A",
               "DATE OF EXPIRY 11/04/2033"]


def _run(lines, doc_type, **kw):
    content = kw.pop("content", None) or _pdf(lines)
    return analyse(content=content, content_type="application/pdf", document_type=doc_type,
                   filename="f.pdf", expect=kw.pop("expect", EXPECT), today=TODAY, **kw)


def _status(report, key):
    return next((c.status for c in report.checks if c.key == key), None)


def test_genuine_national_id_is_likely_valid():
    r = _run(NATIONAL_ID, "national_id")
    assert r.recommendation == "likely_valid" and r.score >= 90
    assert r.extracted["identifiers"]["nin"] == ["CF03012345678A"]
    assert r.extracted["dates"]["expiry"] == "2033-04-11"


def test_certificate_uploaded_as_national_id_is_caught():
    lines = ["CYBRARY", "Certificate of Completion", "This certifies that Amina Nakato",
             "has successfully completed the course Careers in Cybersecurity", "Issued 14 March 2024"]
    r = _run(lines, "national_id")
    assert r.recommendation == "likely_invalid"
    assert "certificate" in r.summary and "not a national ID" in r.summary


def test_someone_elses_document_and_expired_id():
    other = [l.replace("NAKATO", "OKELLO").replace("AMINA", "PETER") for l in NATIONAL_ID]
    assert _run(other, "national_id").recommendation == "likely_invalid"
    expired = NATIONAL_ID[:-1] + ["DATE OF EXPIRY 11/04/2020"]
    r = _run(expired, "national_id")
    assert r.recommendation == "likely_invalid" and _status(r, "expiry") == "fail"


def test_transcript_cgpa_must_match_profile():
    lines = ["MAKERERE UNIVERSITY", "ACADEMIC TRANSCRIPT", "Name: Amina Nakato  Reg No: 23/U/12345/PS",
             "Semester I course units grade point", "CGPA: 3.41"]
    r = _run(lines, "transcript")
    assert _status(r, "cgpa") == "fail" and r.recommendation == "likely_invalid"
    ok = _run(lines, "transcript", expect=Expectations(full_name="Amina Nakato", university="Makerere University", cgpa=3.41))
    assert ok.recommendation == "likely_valid"
    assert ok.extracted["identifiers"]["registration_number"] == ["23/U/12345/PS"]


def test_editing_traces_are_flagged():
    edited = _pdf(NATIONAL_ID, producer="Adobe Photoshop 25.0", mod="D:20240305120000", revisions=2)
    r = _run(None, "national_id", content=edited)
    assert _status(r, "editor") == "warn" and _status(r, "modified") == "warn" and _status(r, "revisions") == "warn"
    assert r.recommendation == "needs_review"


def test_duplicate_from_another_account_is_critical():
    dup = DuplicateHit("d2", "u2", "Peter Okello", "national_id", same_owner=False)
    r = _run(NATIONAL_ID, "national_id", duplicates=[dup])
    assert r.recommendation == "likely_invalid" and "Peter Okello" in r.summary


def test_unreadable_files_need_a_human():
    img = analyse(content=b"\xff\xd8\xff" + b"\0" * 4000, content_type="image/jpeg", document_type="student_id",
                  filename="id.jpg", expect=EXPECT, today=TODAY)
    assert img.recommendation == "needs_review" and img.text_available is False and img.score <= 60
    fake = analyse(content=b"<html>not a pdf</html>" * 200, content_type="application/pdf", document_type="transcript",
                   filename="t.pdf", expect=EXPECT, today=TODAY)
    assert fake.recommendation == "likely_invalid" and _status(fake, "integrity") == "fail"


def test_classifier():
    assert classify("ACADEMIC TRANSCRIPT semester CGPA 3.4")[0] == "transcript"
    assert classify("hello world")[0] == ""


def test_original_holder_is_not_blamed_for_a_later_copy():
    dup = DuplicateHit("d2", "u2", "Peter Okello", "national_id", same_owner=False, uploaded_later=True)
    r = _run(NATIONAL_ID, "national_id", duplicates=[dup])
    assert _status(r, "duplicate") == "warn" and r.recommendation == "needs_review"
    assert "later uploaded" in r.summary
