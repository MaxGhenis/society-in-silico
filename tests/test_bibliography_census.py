"""Check the bibliography and all chapters configured in Quarto."""

from collections import Counter, defaultdict
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

import bibtexparser
from bibtexparser.model import DuplicateBlockKeyBlock, Entry
import pytest
import yaml

from silico.citations import get_bibtex_keys
from silico.formatting import extract_citations


ROOT = Path(__file__).resolve().parents[1]


class KnownBibliographyDefect(AssertionError):
    """An exact, documented metadata violation in the checked-in bibliography."""


def chapter_paths(chapters):
    for chapter in chapters:
        if isinstance(chapter, str):
            yield chapter
        else:
            yield from chapter_paths(chapter["chapters"])


@pytest.fixture(scope="module")
def quarto():
    return yaml.safe_load((ROOT / "_quarto.yml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def bibliography(quarto):
    return bibtexparser.parse_file(ROOT / quarto["bibliography"])


@pytest.fixture(scope="module")
def entries(bibliography):
    duplicates = [
        block.ignore_error_block
        for block in bibliography.failed_blocks
        if isinstance(block, DuplicateBlockKeyBlock)
        and isinstance(block.ignore_error_block, Entry)
    ]
    return bibliography.entries + duplicates


def test_all_cited_keys_resolve_once(quarto, entries):
    counts = Counter(entry.key for entry in entries)
    unresolved = {}
    for chapter in chapter_paths(quarto["book"]["chapters"]):
        text = (ROOT / chapter).read_text(encoding="utf-8")
        invalid = sorted({key for key in extract_citations(text) if counts[key] != 1})
        if invalid:
            unresolved[chapter] = {key: counts[key] for key in invalid}
    assert not unresolved, unresolved


def test_bibliography_parses(quarto, bibliography):
    errors = [
        (block.start_line + 1, str(block.error))
        for block in bibliography.failed_blocks
        if not (
            isinstance(block, DuplicateBlockKeyBlock)
            and isinstance(block.ignore_error_block, Entry)
        )
    ]
    assert not errors, errors
    assert get_bibtex_keys(ROOT / quarto["bibliography"]) == set(bibliography.entries_dict)


def test_bibliography_keys_are_unique(entries):
    duplicates = defaultdict(list)
    for entry in entries:
        duplicates[entry.key].append(entry.start_line + 1)
    assert not {key: lines for key, lines in duplicates.items() if len(lines) > 1}


def normalized_title(title):
    title = unicodedata.normalize("NFKC", title).casefold()
    words = re.findall(r"[^\W_]+", title.replace("{", "").replace("}", ""))
    return " ".join(words)


@pytest.fixture(scope="module")
def entry_fields(entries):
    return [
        (entry.key, {field.key.lower(): field.value.strip() for field in entry.fields})
        for entry in entries
    ]


@pytest.mark.xfail(
    strict=True,
    raises=KnownBibliographyDefect,
    reason=(
        "Duplicate title/year: census2022childpoverty and census2022spm; "
        "kffhealthnews2024deloitte and liss2024deloittefix"
    ),
)
def test_bibliography_title_year_pairs_are_unique(entry_fields):
    by_title_year = defaultdict(list)
    for key, fields in entry_fields:
        if fields.get("title") and fields.get("year"):
            by_title_year[normalized_title(fields["title"]), fields["year"]].append(key)
    duplicates = {tuple(sorted(keys)) for keys in by_title_year.values() if len(keys) > 1}
    if duplicates:
        assert duplicates == {
            ("census2022childpoverty", "census2022spm"),
            ("kffhealthnews2024deloitte", "liss2024deloittefix"),
        }, duplicates
        raise KnownBibliographyDefect(duplicates)


@pytest.mark.xfail(
    strict=True,
    raises=KnownBibliographyDefect,
    reason="harding1996microsimulation has an editor but no author or organisation",
)
def test_bibliography_entries_have_required_fields(entry_fields):
    missing = {}
    for key, fields in entry_fields:
        absent = [field for field in ("title", "year") if not fields.get(field)]
        if not any(fields.get(field) for field in ("author", "organization", "organisation")):
            absent.append("author or organisation")
        if absent:
            missing[key] = absent
    if missing:
        assert missing == {"harding1996microsimulation": ["author or organisation"]}, missing
        raise KnownBibliographyDefect(missing)


def test_bibliography_dois_are_well_formed_and_unique(entry_fields):
    dois = defaultdict(list)
    for key, fields in entry_fields:
        if "doi" in fields:
            doi = fields["doi"]
            assert re.fullmatch(r"10\.[0-9]{4,9}/[^\s\x00-\x1f\x7f]+", doi), (key, doi)
            dois[doi.casefold()].append(key)
    assert not {doi: keys for doi, keys in dois.items() if len(keys) > 1}


def test_bibliography_urls_are_well_formed(entry_fields):
    for key, fields in entry_fields:
        if "url" in fields:
            url = fields["url"]
            parts = urlsplit(url)
            assert parts.scheme in {"http", "https"} and parts.hostname, (key, url)
            assert parts.port is None or 0 < parts.port <= 65535, (key, url)
            assert not re.search(r'%(?![0-9a-fA-F]{2})|[\s\x00-\x1f\x7f<>"{}\\]', url), (key, url)
