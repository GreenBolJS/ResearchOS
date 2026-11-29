from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from researchos.config import TEXT_DIR


def extract_text(pdf_path: Path) -> str:
    """Return the text of a PDF. Raises ValueError if it can't be read or is empty."""
    try:
        reader = PdfReader(pdf_path)
        pages = [page.extract_text() or "" for page in reader.pages]
    except PyPdfError as error:
        raise ValueError(f"could not read PDF {pdf_path.name}: {error}") from error

    text = "\n\n".join(page.strip() for page in pages).strip()
    if not text:
        raise ValueError(
            f"no extractable text in {pdf_path.name} (it may be a scanned document)"
        )
    return text


def extract_text_to_file(pdf_path: Path, text_dir: Path = TEXT_DIR) -> Path:
    """Extract a PDF's text into text_dir/<same-name>.txt and return that path."""
    text = extract_text(pdf_path)
    text_dir.mkdir(parents=True, exist_ok=True)
    text_path = text_dir / f"{pdf_path.stem}.txt"
    text_path.write_text(text, encoding="utf-8")
    return text_path
