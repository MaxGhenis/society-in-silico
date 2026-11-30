"""Tests for the shared Markdown-to-text and word-count functions."""

import re

import pytest
from hypothesis import example, given, strategies as st

from silico.formatting import count_words, extract_wiki_links, strip_markdown


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param("", "", id="empty"),
        pytest.param("Before\n```python\nprint(1)\n```\nAfter", "Before\n\nAfter", id="code"),
        pytest.param("Before\n<!-- draft\nnote -->\nAfter", "Before\n\nAfter", id="comment"),
        pytest.param("A claim {cite}`a`.", "A claim.", id="cite-role"),
        pytest.param("A claim {cite:p}`a`.", "A claim.", id="qualified-cite-role"),
        pytest.param("A claim [@a].", "A claim.", id="citation"),
        pytest.param("A claim [@a; @b].", "A claim.", id="multiple-citation-keys"),
        pytest.param("Text[^1] with a note[^name].", "Text with a note.", id="footnote-ref"),
        pytest.param("See [[target]].", "See target.", id="wiki-target"),
        pytest.param("See [[target|label]].", "See label.", id="wiki-alias"),
        pytest.param("Before\n\n---\n\nAfter", "Before\n\nAfter", id="horizontal-rule"),
        pytest.param("Before\n| A | B |\n|---|---|\n| 1 | 2 |\nAfter", "Before\n\nAfter", id="table"),
        pytest.param("Before\n| A | B |\n|:---|---:|\n| 1 | 2 |\nAfter", "Before\n\nAfter", id="aligned-table"),
        pytest.param("| prose between pipes |", "| prose between pipes |", id="pipe-prose"),
        pytest.param("# Title\n\n### Section", "Title\n\nSection", id="headings"),
        pytest.param("#hashtag", "#hashtag", id="literal-hash"),
        pytest.param("> A quote.\n> > A nested quote.", "A quote.\nA nested quote.", id="blockquote"),
        pytest.param("> # Quoted heading", "Quoted heading", id="quoted-heading"),
        pytest.param("First\n```{bibliography}\n:filter: docname\n```\nLast", "First\n\nLast", id="bibliography"),
        pytest.param("  First  line\n\n\n\nSecond  line  \n", "First line\n\nSecond line", id="whitespace"),
        pytest.param("See [the source](https://example.org/a(b)).", "See the source.", id="link"),
        pytest.param("See the site https://example.org/page.", "See the site.", id="bare-url"),
        pytest.param("See the site <https://example.org/page>.", "See the site.", id="autolink"),
        pytest.param("![A household chart](chart.png)", "A household chart", id="image"),
        pytest.param("*Italic*, **bold**, and _more_.", "Italic, bold, and more.", id="emphasis"),
        pytest.param("**Two\nlines**.", "Two\nlines.", id="multiline-emphasis"),
        pytest.param("Use `model name` here.", "Use model name here.", id="inline-code"),
        pytest.param(
            "Prose[^a].\n\n[^a]: Back matter.\n    Continuation.\n\n    Second paragraph.\n\nAfter.",
            "Prose.\n\nAfter.",
            id="footnote-definition",
        ),
        pytest.param(
            "Text.^[A disclosure. [VERIFY wording] See this [@a].]",
            "Text. A disclosure. See this.",
            id="inline-footnote",
        ),
        pytest.param("---\r\ntitle: A draft\r\n---\r\n# Chapter", "Chapter", id="yaml-front-matter"),
        pytest.param("---\n\nA paragraph.\n\n---", "A paragraph.", id="leading-rule"),
        pytest.param("A claim [NEEDS CITATION: a source]. [VERIFY wording]", "A claim.", id="editorial-markers"),
        pytest.param("Retain [a bracketed aside].", "Retain [a bracketed aside].", id="ordinary-brackets"),
        pytest.param("Before\n\nSource: [@a; @b]\n\nAfter", "Before\n\nAfter", id="citation-only-source-line"),
        pytest.param("<span class=\"quote\">Words</span> here.", "Words here.", id="html-tags"),
        pytest.param("- **First.**\n- Second.", "First.\nSecond.", id="list-markers"),
        pytest.param("# Title {.unnumbered}", "Title", id="heading-attribute"),
        pytest.param("Before\n```python\nunfinished code", "Before", id="unclosed-fence"),
        pytest.param("Before\n<!-- unfinished comment", "Before", id="unclosed-comment-block"),
        pytest.param("Before <!-- unfinished inline text", "Before <!-- unfinished inline text", id="literal-comment-opener"),
        pytest.param(
            "Before\n````python\n<!--\n```\n````\nAfter <!-- -->",
            "Before\n\nAfter",
            id="fence-shields-comment-opener-and-shorter-fence",
        ),
    ],
)
def test_strip_markdown_examples(source, expected):
    assert strip_markdown(source) == expected


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("", 0),
        ("---\ntitle: Draft title\n---\n# Real title\n\nA paragraph.", 4),
        ("One [@a]. Two {cite:p}`b`. Three [@c; @d].", 3),
        ("Before `inline code` after.\n```\nblock code\n```", 2),
        ("# Title\n\nVisible [words here](example.org). <!-- hidden words -->", 4),
        ("[[target|Two words]] [[single]] [VERIFY editorial note]", 3),
    ],
)
def test_count_words_examples(source, expected):
    assert count_words(source) == expected


def test_extract_wiki_links_returns_unique_targets():
    targets = extract_wiki_links(
        "[[a|one]] [[b]] [[b|two]] [[a|another label]] [[c#section]]"
    )
    assert sorted(targets) == ["a", "b", "c#section"]


@pytest.mark.parametrize("source", ["", "plain text", "[ordinary](link) [[|label]] [[target|]] ["])
def test_extract_wiki_links_without_targets(source):
    assert extract_wiki_links(source) == []


markdown_tokens = st.sampled_from(
    ["`", "```", "~~~", "<!--", "-->", "[[", "]]", "|", ">", "# ", "---", "[^a]", "[VERIFY]", "*", "\n", "  "]
)
markdown_text = st.lists(st.one_of(st.text(max_size=20), markdown_tokens), max_size=25).map("".join)


@given(st.one_of(st.text(), markdown_text))
@example("> # Heading")
def test_strip_markdown_is_idempotent_for_text(source):
    cleaned = strip_markdown(source)
    assert isinstance(cleaned, str)
    assert strip_markdown(cleaned) == cleaned


@given(
    marker=st.sampled_from(("`", "~")),
    width=st.integers(min_value=3, max_value=8),
    body=st.text(),
)
def test_strip_markdown_removes_well_formed_code_and_comments(marker, width, body):
    fence = marker * width
    code = "\n".join("hidden " + line for line in body.splitlines())
    comment = body.replace("-->", "-- >")
    source = f"Before\n{fence}\n{code}\n{fence}\n<!-- hidden {comment} -->\nAfter"
    assert strip_markdown(source) == "Before\n\nAfter"


prose_word = st.text(st.characters(categories=("L", "M", "N")), min_size=1, max_size=15)
prose_line = st.lists(prose_word, min_size=1, max_size=8).map("  ".join)
prose = st.lists(prose_line, max_size=8).map("\n\n\n".join).map(lambda text: f"  {text}\n ")


@given(prose)
def test_strip_markdown_preserves_prose_except_whitespace(source):
    expected = re.sub(r"\n{3,}", "\n\n", source.strip()).replace("  ", " ")
    assert strip_markdown(source) == expected


@given(prose)
def test_count_words_agrees_with_plain_prose_split(source):
    assert count_words(source) == len(source.split())
