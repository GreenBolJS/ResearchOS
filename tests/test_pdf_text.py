import pytest

from researchos.processing.pdf_text import extract_text, extract_text_to_file


def make_pdf(text: str) -> bytes:
    """Build a minimal one-page PDF containing `text` (avoid parentheses in text)."""
    content = f"BT /F1 18 Tf 20 70 Td ({text}) Tj ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] "
        "/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    body = "%PDF-1.4\n"
    offsets = []
    for number, obj in enumerate(objects, start=1):
        offsets.append(len(body))
        body += f"{number} 0 obj\n{obj}\nendobj\n"
    xref_position = len(body)
    body += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    for offset in offsets:
        body += f"{offset:010d} 00000 n \n"
    body += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref_position}\n%%EOF\n"
    )
    return body.encode("latin-1")


def test_extract_text_reads_pdf_content(tmp_path):
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(make_pdf("Hello ResearchOS"))
    assert "Hello ResearchOS" in extract_text(pdf)


def test_extract_text_to_file_writes_txt_next_to_name(tmp_path):
    pdf = tmp_path / "2506.22084v1.pdf"
    pdf.write_bytes(make_pdf("Hello ResearchOS"))
    out_dir = tmp_path / "text"
    text_path = extract_text_to_file(pdf, text_dir=out_dir)
    assert text_path == out_dir / "2506.22084v1.txt"
    assert "Hello ResearchOS" in text_path.read_text(encoding="utf-8")


def test_extract_text_rejects_invalid_pdf(tmp_path):
    pdf = tmp_path / "broken.pdf"
    pdf.write_bytes(b"this is not a pdf")
    with pytest.raises(ValueError):
        extract_text(pdf)


def test_extract_text_rejects_pdf_without_text(tmp_path):
    pdf = tmp_path / "blank.pdf"
    pdf.write_bytes(make_pdf(""))
    with pytest.raises(ValueError):
        extract_text(pdf)
