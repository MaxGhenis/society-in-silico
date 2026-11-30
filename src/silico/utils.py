"""Shared utilities for Society in Silico tooling."""

import re
from dataclasses import asdict
from pathlib import Path

from .manuscript import extract_title, get_chapters


def parse_frontmatter(content: str) -> dict:
    """Extract YAML frontmatter from markdown file.

    Args:
        content: Markdown file content

    Returns:
        Dictionary of frontmatter fields, or empty dict if none found
    """
    match = re.match(r'^---\n(.*?)\n---\n', content, re.DOTALL)
    if not match:
        return {}

    try:
        import yaml
        return yaml.safe_load(match.group(1)) or {}
    except (ImportError, Exception):
        # Fallback to simple parsing if yaml not available
        frontmatter = {}
        for line in match.group(1).split('\n'):
            if ':' in line:
                key, value = line.split(':', 1)
                key = key.strip()
                value = value.strip()

                # Parse lists [1, 2, 3]
                if value.startswith('[') and value.endswith(']'):
                    value = [int(x.strip()) for x in value[1:-1].split(',') if x.strip()]
                # Parse quoted strings
                elif value.startswith('"') and value.endswith('"'):
                    value = value[1:-1]
                # Parse numbers
                elif value.isdigit():
                    value = int(value)

                frontmatter[key] = value
        return frontmatter


def get_manuscript_chapters(manuscript_dir: Path) -> list[dict]:
    """Return manuscript chapters in Quarto order as metadata dictionaries."""
    return [asdict(chapter) for chapter in get_chapters(manuscript_dir)]


def get_research_notes(research_dir: Path, with_frontmatter: bool = False) -> list[dict]:
    """Get all research notes, optionally filtered by those with frontmatter.

    Args:
        research_dir: Path to research directory
        with_frontmatter: If True, only return notes with tracking frontmatter

    Returns:
        List of note info dicts with keys: path, stem, title, frontmatter
    """
    notes = []

    for md_file in research_dir.rglob("*.md"):
        if md_file.name == 'chapter-mapping.md':
            continue

        content = md_file.read_text()
        frontmatter = parse_frontmatter(content)

        if with_frontmatter and not frontmatter:
            continue

        notes.append({
            'path': md_file,
            'stem': md_file.stem,
            'title': extract_title(content),
            'frontmatter': frontmatter,
        })

    return notes
