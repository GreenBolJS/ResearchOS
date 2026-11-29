import pytest
import requests

from researchos.ingestion import pdf_downloader
from researchos.ingestion.pdf_downloader import download_pdf, paper_id, pdf_url
from researchos.models import Paper


def make_paper(url="http://arxiv.org/abs/2506.22084v1") -> Paper:
    return Paper("Some Title", ["Author A"], "Some abstract.", url)


def fake_pdf_server(monkeypatch, content=b"%PDF-fake", error=None) -> list:
    """Replace requests.get; return a list recording each URL requested."""
    requested = []

    class FakeResponse:
        def __init__(self):
            self.content = content

        def raise_for_status(self):
            if error:
                raise error

    def fake_get(url, timeout):
        requested.append(url)
        return FakeResponse()

    monkeypatch.setattr(pdf_downloader.requests, "get", fake_get)
    return requested


def test_pdf_url_converts_abstract_link():
    assert pdf_url(make_paper()) == "https://arxiv.org/pdf/2506.22084v1"


def test_paper_id_handles_old_style_ids():
    paper = make_paper("http://arxiv.org/abs/hep-th/9901001v1")
    assert paper_id(paper) == "hep-th_9901001v1"


def test_download_pdf_saves_file(monkeypatch, tmp_path):
    requested = fake_pdf_server(monkeypatch)
    path = download_pdf(make_paper(), directory=tmp_path, delay=0)
    assert path == tmp_path / "2506.22084v1.pdf"
    assert path.read_bytes() == b"%PDF-fake"
    assert requested == ["https://arxiv.org/pdf/2506.22084v1"]


def test_download_pdf_skips_existing_file(monkeypatch, tmp_path):
    requested = fake_pdf_server(monkeypatch)
    (tmp_path / "2506.22084v1.pdf").write_bytes(b"already here")
    path = download_pdf(make_paper(), directory=tmp_path, delay=0)
    assert path.read_bytes() == b"already here"
    assert requested == []


def test_download_failure_leaves_no_files(monkeypatch, tmp_path):
    fake_pdf_server(monkeypatch, error=requests.HTTPError("404"))
    with pytest.raises(requests.HTTPError):
        download_pdf(make_paper(), directory=tmp_path, delay=0)
    assert list(tmp_path.iterdir()) == []
