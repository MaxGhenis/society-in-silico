"""Manuscript processing utilities for Society in Silico.

Handles chapter discovery, content extraction, and manuscript structure.
"""

import re
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional

import yaml


@dataclass
class Chapter:
    """Represents a book chapter with metadata."""

    path: Path
    title: str
    number: int  # Sequential chapter number (1, 2, 3...)
    file_number: int  # Number from filename (01, 02, 03...)
    part: str  # "Front Matter", "Part I: Origins", etc.
    part_dir: str  # Directory name: "front-matter", "part-1-origins"

    def read_content(self) -> str:
        """Read raw markdown content."""
        return self.path.read_text()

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


def extract_title(content: str) -> str:
    """Extract the first H1 title from markdown.

    Args:
        content: Markdown file content

    Returns:
        Title text, or "Untitled" if none found
    """
    match = re.search(r'^#\s+(.+)$', content, re.MULTILINE)
    return match.group(1) if match else "Untitled"


def _read_chapter(path: Path, number: int, part: str) -> Chapter:
    number_match = re.match(r"(\d+)", path.name)
    return Chapter(
        path=path,
        title=extract_title(path.read_text()),
        number=number,
        file_number=int(number_match.group(1)) if number_match else 0,
        part=part,
        part_dir=path.parent.name,
    )


def get_quarto_chapters(manuscript_dir: Path) -> list[Chapter]:
    """Read the manuscript files listed in a neighboring Quarto book config."""
    root = manuscript_dir.parent
    config_path = root / "_quarto.yml"
    if not config_path.is_file():
        return []

    config = yaml.safe_load(config_path.read_text()) or {}
    manuscript_root = manuscript_dir.resolve()
    chapters = []
    for entry in config.get("book", {}).get("chapters", []):
        if isinstance(entry, str):
            part, files = "Front Matter", [entry]
        else:
            part, files = entry.get("part", ""), entry.get("chapters", [])
        for file in files:
            path = root / file
            if path.resolve().is_relative_to(manuscript_root):
                chapters.append(_read_chapter(path, len(chapters) + 1, part))
    return chapters


def get_chapters(manuscript_dir: Path) -> List[Chapter]:
    """Read chapters in Quarto order, falling back to the legacy layout."""
    chapters = get_quarto_chapters(manuscript_dir)
    if chapters:
        return chapters

    parts = [
        ("Front Matter", "front-matter"),
        ("Part I: Origins", "part-1-origins"),
        ("Part II: Building", "part-2-building"),
        ("Part III: Future", "part-3-future"),
    ]

    for part_name, part_dir in parts:
        part_path = manuscript_dir / part_dir
        if not part_path.exists():
            continue

        md_files = sorted(part_path.glob("*.md"))

        for md_file in md_files:
            # Skip outline files
            if "outline" in md_file.name.lower() or md_file.name.startswith("00-"):
                continue

            chapters.append(_read_chapter(md_file, len(chapters) + 1, part_name))

    return chapters


def get_chapter_by_number(manuscript_dir: Path, chapter_num: int) -> Optional[Chapter]:
    """Get a specific chapter by its file number.

    Args:
        manuscript_dir: Path to manuscript directory
        chapter_num: Chapter file number (from filename)

    Returns:
        Chapter object or None if not found
    """
    chapters = get_chapters(manuscript_dir)
    for ch in chapters:
        if ch.file_number == chapter_num:
            return ch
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
