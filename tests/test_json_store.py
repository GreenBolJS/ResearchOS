from researchos.models import Paper
from researchos.storage.json_store import default_save_path, load_papers, save_papers


def make_papers() -> list[Paper]:
    return [
        Paper("Title One", ["Author A", "Author B"], "Abstract one.", "http://x/1"),
        Paper("Título Dos", ["Author C"], "Abstract two.", "http://x/2"),
    ]


def test_save_then_load_round_trips(tmp_path):
    path = tmp_path / "papers.json"
    save_papers(make_papers(), path)
    assert load_papers(path) == make_papers()


def test_save_creates_missing_folders(tmp_path):
    path = tmp_path / "a" / "b" / "papers.json"
    save_papers(make_papers(), path)
    assert path.exists()


def test_default_save_path_uses_slug_and_json_extension(tmp_path):
    path = default_save_path("Graph Neural Networks!", directory=tmp_path)
    assert path.parent == tmp_path
    assert path.name.startswith("graph-neural-networks-")
    assert path.suffix == ".json"
