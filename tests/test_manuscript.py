from dataclasses import asdict
from pathlib import Path

import pytest
import yaml

from silico.citations import find_missing_citations, find_unused_citations
from silico.manuscript import (
    calculate_manuscript_stats,
    get_chapter_by_number,
    get_chapters,
)
from silico.tts_pipeline import get_chapters_in_order
from silico.utils import get_manuscript_chapters


def test_repository_chapters_follow_quarto_order():
    root = Path(__file__).resolve().parents[1]
    manuscript = root / "manuscript"
    config = yaml.safe_load((root / "_quarto.yml").read_text(encoding="utf-8"))
    index, preface, introduction, *parts = config["book"]["chapters"]
    assert index == "index.md"
    assert preface == "manuscript/front-matter/00-preface.md"
    assert introduction == "manuscript/front-matter/01-introduction.md"

    expected_files = [preface, introduction]
    expected_parts = ["Front Matter", "Front Matter"]
    assert len(parts) == 5
    for part in parts:
        expected_files.extend(part["chapters"])
        expected_parts.extend([part["part"]] * len(part["chapters"]))

    chapters = get_chapters(manuscript)
    assert len(chapters) == 19
    assert [str(ch.path.relative_to(root)) for ch in chapters] == expected_files
    assert [ch.part for ch in chapters] == expected_parts
    assert [ch.number for ch in chapters] == list(range(1, 20))
    assert [ch.file_number for ch in chapters] == [0, 1, *range(1, 18)]
    assert [track.path for track in get_chapters_in_order(manuscript)] == [
        ch.path for ch in chapters
    ]


@pytest.fixture
def synthetic_book(tmp_path):
    files = {
        "index.md": "# Landing page\n[@index-only]\n",
        "manuscript/00-outline.md": "# Outline\n[@outline-only]\n",
        "manuscript/front-matter/00-preface.md": "# Preface\n[@used]\n",
        "manuscript/front-matter/01-intro.md": "# Intro\n",
        "manuscript/renamed-part/09-outline-of-the-field.md": "# Field\n[@missing]\n",
        "manuscript/renamed-part/01-first.md": "Text without a heading.\n",
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (tmp_path / "_quarto.yml").write_text(
        """
book:
  chapters:
    - index.md
    - manuscript/front-matter/00-preface.md
    - manuscript/front-matter/01-intro.md
    - part: "Part Z: A renamed part"
      chapters:
        - manuscript/renamed-part/09-outline-of-the-field.md
        - manuscript/renamed-part/01-first.md
""",
        encoding="utf-8",
    )
    return tmp_path / "manuscript"


def test_synthetic_book_discovery_and_callers(synthetic_book, monkeypatch):
    monkeypatch.chdir(synthetic_book.parent)
    manuscript = Path("manuscript")
    chapters = get_chapters(manuscript)
    assert [ch.path for ch in chapters] == [
        manuscript / "front-matter/00-preface.md",
        manuscript / "front-matter/01-intro.md",
        manuscript / "renamed-part/09-outline-of-the-field.md",
        manuscript / "renamed-part/01-first.md",
    ]
    assert [ch.part for ch in chapters] == ["Front Matter"] * 2 + ["Part Z: A renamed part"] * 2
    assert [ch.part_dir for ch in chapters] == ["front-matter"] * 2 + ["renamed-part"] * 2
    assert [ch.number for ch in chapters] == [1, 2, 3, 4]
    assert [ch.file_number for ch in chapters] == [0, 1, 9, 1]
    assert get_chapter_by_number(manuscript, 2) == chapters[1]
    assert get_chapter_by_number(manuscript, 4) == chapters[3]
    assert get_chapter_by_number(manuscript, 0) is None
    assert get_chapter_by_number(manuscript, 5) is None
    assert get_manuscript_chapters(manuscript) == [asdict(ch) for ch in chapters]
    assert chapters[-1].title == "Untitled"
    assert get_chapters_in_order(manuscript)[-1].title == "First"

    stats = calculate_manuscript_stats(manuscript)
    assert stats["total_chapters"] == 4
    assert [part["chapters"] for part in stats["by_part"].values()] == [2, 2]

    bib = Path("references.bib")
    bib.write_text("@book{used,}\n@book{unused,}\n", encoding="utf-8")
    assert find_missing_citations(manuscript, bib) == {str(chapters[2].path): ["missing"]}
    assert find_unused_citations(manuscript, bib) == ["unused"]


@pytest.mark.parametrize("name", ["index.md", "manuscript/renamed-part/01-first.md"])
def test_missing_listed_file_is_an_error(synthetic_book, name):
    (synthetic_book.parent / name).unlink()
    with pytest.raises(FileNotFoundError, match=name):
        get_chapters(synthetic_book)


def test_unlisted_manuscript_file_is_an_error(synthetic_book):
    unlisted = synthetic_book / "renamed-part" / "nested" / "00-extra.md"
    unlisted.parent.mkdir()
    unlisted.write_text("# Extra", encoding="utf-8")
    with pytest.raises(ValueError, match=r"manuscript/renamed-part/nested/00-extra\.md"):
        get_chapters(synthetic_book)


def test_duplicate_chapter_is_an_error(synthetic_book):
    config = synthetic_book.parent / "_quarto.yml"
    with config.open("a", encoding="utf-8") as stream:
        stream.write("        - manuscript/renamed-part/01-first.md\n")
    with pytest.raises(ValueError, match="lists a chapter more than once"):
        get_chapters(synthetic_book)
