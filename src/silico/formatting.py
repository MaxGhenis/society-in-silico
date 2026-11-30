"""Text formatting and markdown processing for Society in Silico.

Handles markdown stripping, text cleaning, and format conversions.
"""

import re

from markdown_it import MarkdownIt
from markdown_it.rules_inline import StateInline


_PANDOC_CITATION = re.compile(
    r"(?<![\w.@])@(?:\{([^{}\s]+)\}|(\w+(?:[:.#$%&+?<>~/-]\w+)*))"
)
_LEGACY_CITATION = re.compile(r"\{cite\}`([^`\n]+)`")
_EMAIL_LOCAL = re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]+$")
_EMAIL_DOMAIN = re.compile(r"(?:[a-z0-9-]+\.)+[a-z0-9-]+", re.IGNORECASE)
_COMMENT_OR_LITERAL = re.compile(
    r"\\[\\`<]|(?<!`)(?P<ticks>`+)(?!`)(?:(?!\n[ \t]*\n).)*?"
    r"(?<!`)(?P=ticks)(?!`)|(?P<comment><!--.*?-->)",
    re.DOTALL,
)


def _citation_rule(state: StateInline, silent: bool) -> bool:
    start = state.pos
    marker = state.src[start]
    if marker == "@":
        match = _PANDOC_CITATION.match(state.src, start, state.posMax)
        if match is None:
            return False
        key = match[1] or match[2]
        # An email local part can end in punctuation, for example me+@example.org.
        if match[2] and _EMAIL_DOMAIN.fullmatch(key):
            local = _EMAIL_LOCAL.search(state.src, 0, start)
            if local and re.search(r"\w", local[0]):
                return False
        kind = "pandoc_citation"
    elif marker == "{":
        match = _LEGACY_CITATION.match(state.src, start, state.posMax)
        if match is None:
            return False
        key = match[1]
        kind = "legacy_citation"
    else:
        return False

    if not silent:
        state.push(kind, "", 0).content = key
    state.pos = match.end()
    return True


_CITATION_MARKDOWN = MarkdownIt("commonmark").enable("table")
_CITATION_MARKDOWN.inline.ruler.before("backticks", "citation", _citation_rule)


def _without_citation_comments(text: str) -> str:
    if "<!--" not in text:
        return text

    # Pandoc permits comments across paragraph breaks and prose on the closing line.
    # Protect code before removing comments from the Markdown source.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    tokens = []
    _CITATION_MARKDOWN.block.parse(text, _CITATION_MARKDOWN, {}, tokens)
    offsets = [0, *(newline.end() for newline in re.finditer("\n", text)), len(text)]
    code_blocks = (
        (offsets[token.map[0]], offsets[token.map[1]])
        for token in tokens
        if token.type in {"fence", "code_block"}
    )
    end_of_text = (len(text), len(text))
    code_start, code_end = next(code_blocks, end_of_text)
    chunks = []
    cursor = copied = 0
    while match := _COMMENT_OR_LITERAL.search(text, cursor):
        while code_end <= match.start():
            code_start, code_end = next(code_blocks, end_of_text)
        if match.start() >= code_start:
            cursor = code_end
            continue
        cursor = match.end()
        if match["comment"]:
            chunks.append(text[copied:match.start()])
            chunks.append("\n" * match[0].count("\n") or " ")
            copied = cursor
    chunks.append(text[copied:])
    return "".join(chunks)


def strip_markdown(text: str) -> str:
    """Strip markdown formatting for clean text output (TTS, word count, etc.).

    Removes:
    - Code blocks (```...```)
    - HTML comments (<!-- ... -->)
    - Citations ({cite}`...`, [@...])
    - Footnote references ([^...])
    - Wiki-style links ([[...]])
    - Horizontal rules (---)
    - Tables
    - Header markers (#)
    - Bibliography blocks

    Preserves:
    - Plain text content
    - Blockquotes (as plain text)

    Args:
        text: Raw markdown content

    Returns:
        Cleaned plain text
    """
    if not text:
        return ""

    result = text

    # Remove HTML comments (multiline)
    result = re.sub(r"<!--.*?-->", "", result, flags=re.DOTALL)

    # Remove code blocks (including bibliography blocks)
    result = re.sub(r"```.*?```", "", result, flags=re.DOTALL)

    # Remove citations (and trailing space before punctuation)
    result = re.sub(r"\s*\{cite\}`[^`]*`", "", result)
    result = re.sub(r"\s*\{cite:[a-z]+\}`[^`]*`", "", result)
    result = re.sub(r"\s*\[@[^\]]+\]", "", result)

    # Remove footnote references
    result = re.sub(r"\[\^[^\]]*\]", "", result)

    # Convert wiki links with aliases [[target|display]] -> display
    result = re.sub(r"\[\[([^\]|]*)\|([^\]]*)\]\]", r"\2", result)

    # Convert wiki links without aliases [[target]] -> target
    result = re.sub(r"\[\[([^\]]*)\]\]", r"\1", result)

    # Remove horizontal rules
    result = re.sub(r"^\s*---\s*$", "", result, flags=re.MULTILINE)

    # Remove table rows (lines that start and end with |)
    result = re.sub(r"^\s*\|.*\|\s*$", "", result, flags=re.MULTILINE)

    # Remove header markers but keep the text
    result = re.sub(r"^#+\s*", "", result, flags=re.MULTILINE)

    # Clean up blockquote markers but keep text
    result = re.sub(r"^>\s*", "", result, flags=re.MULTILINE)

    # Normalize multiple newlines (max 2)
    result = re.sub(r"\n{3,}", "\n\n", result)

    # Clean up extra spaces
    result = re.sub(r"  +", " ", result)

    return result.strip()


def extract_citations(text: str) -> list[str]:
    """Extract citation keys from markdown text.

    Args:
        text: Markdown content

    Returns:
        List of citation keys
    """
    legacy_keys = []
    pandoc_keys = []
    for block in _CITATION_MARKDOWN.parse(_without_citation_comments(text)):
        for token in block.children or ():
            if token.type == "legacy_citation":
                legacy_keys.append(token.content)
            elif token.type == "pandoc_citation":
                pandoc_keys.append(token.content)
    return legacy_keys + pandoc_keys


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
    """Count words in text, excluding code blocks and YAML frontmatter.

    Args:
        text: Markdown content

    Returns:
        Word count
    """
    # Remove YAML frontmatter
    text = re.sub(r"^---\n.*?\n---\n", "", text, flags=re.DOTALL)
    # Remove code blocks
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    # Remove inline code
    text = re.sub(r"`[^`]+`", "", text)
    # Remove citations
    text = re.sub(r"\{cite\}`[^`]+`", "", text)
    text = re.sub(r"\[@[^\]]+\]", "", text)
    # Count words
    return len(text.split())
