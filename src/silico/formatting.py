"""Text formatting and markdown processing for Society in Silico.

Handles markdown stripping, text cleaning, and format conversions.
"""

import re


# Match comments and fences together so delimiters inside either block are ignored.
_HIDDEN_BLOCK = re.compile(
    r"^ {0,3}(?P<fence>(?P<marker>`|~)(?P=marker){2,})(?!(?P=marker))"
    r"(?:(?!(?P=marker))[^\r\n])*(?:\r?\n|\Z)"
    r".*?(?:^ {0,3}(?P=fence)(?P=marker)*[ \t]*(?=\r?$)|\Z)"
    r"|<!--.*?-->|^ {0,3}<!--.*\Z",
    re.MULTILINE | re.DOTALL,
)
_FRONT_MATTER = re.compile(
    r"\A---[ \t]*\r?\n"
    r"(?=(?:[ \t]*(?:#[^\r\n]*)?\r?\n)*[\w-]+:(?:[ \t]|\r?\n))"
    r".*?^---[ \t]*(?=\r?$)",
    re.MULTILINE | re.DOTALL,
)
_PIPE_TABLE = re.compile(
    r"^[ \t]*\|[^\r\n]*\|[ \t]*\r?\n"
    r"[ \t]*\|(?:[ \t]*:?-+:?[ \t]*\|)+[ \t]*"
    r"(?:\r?\n[ \t]*\|[^\r\n]*\|[ \t]*)*(?=\r?$)",
    re.MULTILINE,
)
_FOOTNOTE_DEFINITION = re.compile(
    r"^ {0,3}\[\^[^\]\r\n]+\]:[^\r\n]*"
    r"(?:\r?\n(?:[ \t]*\r?\n)*(?: {4}|\t)[^\r\n]*)*",
    re.MULTILINE,
)
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)([^`\r\n]+?)\1(?!`)")
_CITATION = r"(?:\{cite(?::[a-z]+)?\}`[^`\r\n]*`|\[@[^\]\r\n]+\])"
_BRACKET_CONTENT = r"(?:[^\[\]\r\n]|\[[^\[\]\r\n]*\])*"
_INLINE_LINK = re.compile(
    rf"!?\[({_BRACKET_CONTENT})\]\((?:[^()\r\n]|\([^()\r\n]*\))*\)"
)
_EDITORIAL_MARKER = re.compile(
    rf"[ \t]*\[(?:VERIFY|NEEDS CITATION)\b{_BRACKET_CONTENT}\]"
)
_SOURCE_LINE = re.compile(rf"^Source:(?:[ \t]*{_CITATION})+[ \t]*(?=\r?$)", re.MULTILINE)
_BARE_URL = re.compile(
    r"[ \t]*(?:<https?://[^<>\s]+>|https?://[^<>\s\[\]]+?"
    r"(?=[.,;:!?)]*(?:[<>\s\[\]]|\Z)))"
)


def strip_markdown(text: str) -> str:
    """Return plain text for narration, retaining visible labels and inline code.

    Omits fenced code (including bibliography blocks), HTML comments, YAML
    metadata, citations, editorial markers, footnote definitions and references,
    horizontal rules, and pipe tables. Keeps link and image labels, inline
    footnote prose, headings, and blockquote and list text without their markup.
    Collapses runs of spaces and blank lines and trims surrounding whitespace.
    """
    return _strip_markdown(text, keep_inline_code=True)


def _strip_markdown(text: str, *, keep_inline_code: bool) -> str:
    # Removing a wrapper can expose another one, e.g. a heading in a blockquote.
    while True:
        clean = _strip_markdown_once(text, keep_inline_code=keep_inline_code)
        if clean == text:
            return clean
        text = clean


def _strip_markdown_once(text: str, *, keep_inline_code: bool) -> str:
    text = _FRONT_MATTER.sub("", text)
    text = _HIDDEN_BLOCK.sub("", text)
    text = _FOOTNOTE_DEFINITION.sub("", text)
    text = _PIPE_TABLE.sub("", text)

    text = _SOURCE_LINE.sub("", text)
    text = re.sub(rf"[ \t]*{_CITATION}", "", text)
    text = _EDITORIAL_MARKER.sub("", text)
    text = re.sub(r"\[\^[^\]\r\n]*\]", "", text)
    text = re.sub(rf"\^\[({_BRACKET_CONTENT})\]", r" \1", text)

    text = re.sub(r"\[\[([^\]|\r\n]*)\|([^\]\r\n]*)\]\]", r"\2", text)
    text = re.sub(r"\[\[([^\]\r\n]*)\]\]", r"\1", text)
    text = _INLINE_LINK.sub(r"\1", text)
    text = _BARE_URL.sub("", text)
    text = re.sub(r"</?[A-Za-z][\w-]*(?:[ \t]+[^<>\r\n]*)?\s*/?>", "", text)
    text = _INLINE_CODE.sub(r"\2" if keep_inline_code else "", text)
    text = re.sub(
        r"(?<![\w*_])(\*{1,3}|_{1,3})(?![\s*_])"
        r"((?:[^\r\n]|\r?\n(?![ \t]*\r?\n))+?)(?<![\s*_])\1(?![\w*_])",
        r"\2",
        text,
    )

    text = re.sub(r"^[ \t]*---[ \t]*(?=\r?$)", "", text, flags=re.MULTILINE)
    text = re.sub(
        r"(^ {0,3}#{1,6}[ \t]+[^\r\n]*?)[ \t]+\{\.unnumbered\}(?=\r?$)",
        r"\1",
        text,
        flags=re.MULTILINE,
    )
    text = re.sub(r"^ {0,3}#{1,6}(?:[ \t]+|(?=\r?$))", "", text, flags=re.MULTILINE)
    text = re.sub(r"^ {0,3}(?:>[ \t]?)+", "", text, flags=re.MULTILINE)
    text = re.sub(r"^ {0,3}(?:[-+*]|\d+[.)])[ \t]+", "", text, flags=re.MULTILINE)

    text = re.sub(r"\n{3,}", "\n\n", text)
    return re.sub(r"  +", " ", text).strip()


def extract_citations(text: str) -> list[str]:
    """Extract citation keys from markdown text.

    Args:
        text: Markdown content

    Returns:
        List of citation keys
    """
    keys = re.findall(r"\{cite\}`([^`]+)`", text)
    keys.extend(re.findall(r"\[@([^\]\s;]+)\]", text))
    return keys


def extract_wiki_links(text: str) -> list[str]:
    """Extract [[wiki-links]] from markdown text.

    Args:
        text: Markdown content

    Returns:
        List of wiki-link targets
    """
    # Handle both [[target|display]] and [[target]] formats
    with_alias = re.findall(r"\[\[([^\]|]+)\|[^\]]+\]\]", text)
    without_alias = re.findall(r"\[\[([^\]|]+)\]\]", text)
    return list(set(with_alias + without_alias))


def count_words(text: str) -> int:
    """Count words after removing markup and inline code spans."""
    return len(_strip_markdown(text, keep_inline_code=False).split())
