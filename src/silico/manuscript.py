"""Manuscript processing utilities for Society in Silico.

Handles chapter discovery, content extraction, and manuscript structure.
"""

import re
from dataclasses import dataclass
from os.path import abspath
from pathlib import Path
from typing import List, Optional

import yaml


@dataclass
class Chapter:
    """A chapter in the manuscript.

    number is its one-based position in Quarto order, including front matter.
    file_number is the leading filename integer (0 if absent) and can repeat.
    """

    path: Path
    title: str
    number: int
    file_number: int
    part: str
    part_dir: str

    def read_content(self) -> str:
        """Read raw markdown content."""
        return self.path.read_text(encoding="utf-8")

    def extract_clean_text(self) -> str:
        """Extract text with markdown stripped."""
        from .formatting import strip_markdown
        return strip_markdown(self.read_content())

    def character_count(self) -> int:
        """Count characters in clean text."""
        return len(self.extract_clean_text())

    def word_count(self) -> int:
        """Count words in clean text."""
        return len(self.extract_clean_text().split())


def extract_title(content: str, default: str = "Untitled") -> str:
    """Extract the first H1 title from markdown.

    Args:
        content: Markdown file content
        default: Title to use when no H1 is present

    Returns:
        Title text, or the given default
    """
    match = re.search(r'^#\s+(.+)$', content, re.MULTILINE)
    return match.group(1) if match else default


def quarto_chapter_order(manuscript_dir: Path) -> list[tuple[Path, str]]:
    """Read the full Quarto chapter list with part labels and validate its files.

    The project configuration is beside the manuscript directory. The returned
    paths are absolute and include the book's landing page when it is listed.
    """
    root = Path(abspath(manuscript_dir))
    if not root.is_dir():
        raise NotADirectoryError(f"Manuscript directory does not exist: {root}")
    config = root.parent / "_quarto.yml"
    with config.open(encoding="utf-8") as stream:
        data = next((doc for doc in yaml.safe_load_all(stream) if doc is not None), {})
    book = data.get("book", data) if isinstance(data, dict) else None
    if not isinstance(book, dict) or not isinstance(book.get("chapters"), list):
        raise ValueError(f"Missing or invalid book.chapters in {config}")
    entries: list[tuple[Path, str]] = []
    listed: set[Path] = set()

    def walk(node, part: str) -> None:
        if isinstance(node, str):
            path = Path(abspath(config.parent / node))
            if not path.is_file():
                raise FileNotFoundError(f"{config} lists a missing file: {node}")
            if path in listed:
                raise ValueError(f"{config} lists a chapter more than once: {node}")
            entries.append((path, part))
            listed.add(path)
        elif isinstance(node, list):
            for item in node:
                walk(item, part)
        elif isinstance(node, dict) and isinstance(node.get("part"), str):
            label = node["part"]
            if label.endswith((".md", ".qmd")):
                walk(label, label)
            if "chapters" in node:
                walk(node["chapters"], label)
        else:
            raise ValueError(f"Invalid chapter entry in {config}: {node!r}")

    walk(book["chapters"], "Front Matter")
    outline = root / "00-outline.md"
    unlisted = sorted(
        path.relative_to(config.parent)
        for path in root.rglob("*.md")
        if path.is_file() and path != outline and path not in listed
    )
    if unlisted:
        names = ", ".join(str(path) for path in unlisted)
        raise ValueError(f"Manuscript files missing from {config}: {names}")
    return entries


def manuscript_chapter_order(manuscript_dir: Path) -> list[tuple[Path, str]]:
    """Return the listed manuscript chapters preserving the input path style."""
    root = Path(abspath(manuscript_dir))
    return [
        (manuscript_dir / path.relative_to(root), part)
        for path, part in quarto_chapter_order(manuscript_dir)
        if path.is_relative_to(root) and path != root / "00-outline.md"
    ]


def get_chapters(manuscript_dir: Path) -> List[Chapter]:
    """Get chapters in _quarto.yml order, including front matter."""
    chapters = []
    for number, (path, part) in enumerate(manuscript_chapter_order(manuscript_dir), 1):
        prefix = re.match(r"(\d+)", path.name)
        chapters.append(Chapter(
            path=path,
            title=extract_title(path.read_text(encoding="utf-8")),
            number=number,
            file_number=int(prefix.group(1)) if prefix else 0,
            part=part,
            part_dir=path.parent.name,
        ))
    return chapters


def get_chapter_by_number(manuscript_dir: Path, chapter_num: int) -> Optional[Chapter]:
    """Look up a unique one-based reading position, including front matter.

    For example, positions 1, 2, and 3 in this book are the preface, the
    introduction, and the first chapter of Part I. Return None for an
    out-of-range position.
    """
    for chapter in get_chapters(manuscript_dir):
        if chapter.number == chapter_num:
            return chapter
    return None


def calculate_manuscript_stats(manuscript_dir: Path) -> dict:
    """Calculate statistics for the entire manuscript.

    Args:
        manuscript_dir: Path to manuscript directory

    Returns:
        Dict with word counts, character counts, chapter counts
    """
    chapters = get_chapters(manuscript_dir)

    stats = {
        'total_chapters': len(chapters),
        'total_words': sum(ch.word_count() for ch in chapters),
        'total_characters': sum(ch.character_count() for ch in chapters),
        'by_part': {}
    }

    # Group by part
    for ch in chapters:
        if ch.part not in stats['by_part']:
            stats['by_part'][ch.part] = {
                'chapters': 0,
                'words': 0,
                'characters': 0
            }
        stats['by_part'][ch.part]['chapters'] += 1
        stats['by_part'][ch.part]['words'] += ch.word_count()
        stats['by_part'][ch.part]['characters'] += ch.character_count()

    return stats
