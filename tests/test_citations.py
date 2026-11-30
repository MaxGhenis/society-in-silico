"""Properties for citation extraction and BibTeX key parsing."""

from pathlib import Path
from tempfile import TemporaryDirectory

from hypothesis import given, strategies as st
from pybtex.database import parse_string

from silico.citations import get_bibtex_keys
from silico.formatting import extract_citations


WORD = st.text(alphabet="abcxyz019", min_size=1, max_size=8)
PUNCTUATION = st.sampled_from(list("-:._/#$%&+?<>~"))


@given(WORD, WORD, PUNCTUATION, st.sampled_from([".", ",", ":", "?", "!", ";"]))
def test_pandoc_citation_forms(first, second, separator, trailing):
    key = f"{first}{separator}{second}"
    # The identifiers are chosen before rendering the forms in Pandoc's guide.
    forms = [
        (f"[@{key}]", [key]),
        (f"[@{key}; @{second}]", [key, second]),
        (f"[see @{key}, p. 3]", [key]),
        (f"[-@{key}]", [key]),
        (f"[@{key}{trailing}]", [key]),
        (f"@{key}{trailing} Next sentence.", [key]),
        (f"@{key} [p. 3] says this.", [key]),
        (f"[@{{{key}.}}]", [f"{key}."]),
        (f"@{key}--aside", [key]),
    ]
    for text, expected_keys in forms:
        assert extract_citations(text) == expected_keys, text


@given(WORD, WORD)
def test_citations_ignore_emails_code_and_comments(key, user):
    hidden = f"[@{key}; @{user}]"
    contexts = [
        f"{user}+tag@example.org",
        f"{user}+@example.org",
        "_+@example.org",
        f"<{user}@example.org>",
        f"`{hidden}`",
        f"``literal ` {hidden}``",
        f"````python\n{hidden}\n```\n{hidden}\n````",
        f"> ~~~\n> {hidden}\n> ~~~",
        f"<!-- hidden\n{hidden}\n-->",
        f"Prose <!-- hidden\n\n{hidden}\n\n-->",
    ]
    for context in contexts:
        assert extract_citations(f"[@visible]\n\n{context}\n\n@after.") == [
            "visible",
            "after",
        ], context
    assert extract_citations(f"<!-- {hidden} --> @after.") == ["after"]
    assert extract_citations("`<!--` @visible <!-- @hidden -->") == ["visible"]
    assert extract_citations("> ~~~\n> <!--\n> ~~~\n\n@visible <!-- @hidden -->") == [
        "visible"
    ]


def test_legacy_role_and_pandoc_citations():
    text = "[@pandoc] {cite}`legacy` <!-- {cite}`hidden` -->"
    assert extract_citations(text) == ["legacy", "pandoc"]


@given(
    st.lists(st.tuples(WORD, PUNCTUATION, WORD), min_size=1, max_size=5, unique=True),
    st.sampled_from(["", " ", "\t", "\n  "]),
    st.booleans(),
)
def test_bibtex_keys_match_pybtex(parts, whitespace, parentheses):
    keys = {f"{first}{separator}{second}" for first, separator, second in parts}
    opening, closing = ("(", ")") if parentheses else ("{", "}")
    content = '@string{journaltitle = "Example"}\n@comment{ignored, not an entry}\n'
    for key in sorted(keys):
        content += (
            f"@article {opening}{whitespace}{key}{whitespace},"
            f" title = {{A title with {{braces}}}}, journal = journaltitle{closing}\n"
        )
    reference_keys = set(parse_string(content, "bibtex").entries)
    with TemporaryDirectory() as directory:
        bib_file = Path(directory) / "references.bib"
        bib_file.write_text(content, encoding="utf-8")
        assert get_bibtex_keys(bib_file) == reference_keys == keys


def test_bibtex_does_not_return_keys_from_comments_or_fields(tmp_path):
    bib_file = tmp_path / "references.bib"
    bib_file.write_text(
        "@comment{ignored, @misc{hidden, title = {A comment}}}\n"
        "@misc{real, note = {Example: @misc{inside, title = {A field}}}}\n",
        encoding="utf-8",
    )
    assert get_bibtex_keys(bib_file) == {"real"}
