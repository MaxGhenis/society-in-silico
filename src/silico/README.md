# Silico Package

Tools and infrastructure for "Society in Silico" book project.

## Overview

The `silico` package provides:
- **TTS audiobook generation** from manuscript markdown
- **Concept tracking validation** to prevent duplication errors
- **Shared utilities** for working with manuscript and research notes

## Installation

```bash
pip install -e .  # From repository root
```

## Tools

Run these commands from the repository root. The audiobook tools and
`silico-check` still use the old manuscript directory layout. On the current
tree they discover only the preface and introduction. Use `make check` for the
book's registry-based checks.

### 1. Audiobook Generation

Convert manuscript to audiobook using OpenAI TTS. Generating audio requires an
OpenAI API key. Both audiobook commands can estimate costs with `--dry-run`
without an API key or writing output files.

```bash
# Basic usage
silico-tts --dry-run  # Estimate cost first
silico-tts            # Generate audiobook

# Options
silico-tts --voice nova --output ./my-audiobook
```

**Enhanced version** with concept tracking integration:

```bash
# With concept-based chapter introductions and validation
silico-tts-enhanced --introductions --dry-run
silico-tts-enhanced --introductions

# Skip validation
silico-tts-enhanced --no-validate
```

**Features:**
- Removes bracketed citations, backtick-fenced code blocks, and pipe-table rows
  from narration
- Splits text into chunks of at most 4,096 characters, preferring paragraph and
  sentence breaks
- Estimates cost at $15 per million cleaned manuscript characters, before any
  generated introductions
- Optional chapter introductions from tracked concepts
- The enhanced command writes `chapters_metadata.json` during audio generation
  when the research directory is available

### 2. Concept Tracking

Check the discovered files for selected model names and wiki-links:

```bash
# Check for tracking issues
silico-check

# Full tracking report
silico-check --report
```

**What it checks:**
- For repeated references, the checker looks for a matching note with YAML
  frontmatter under `research/`, including `concepts/` and `people/`.
- It checks for `primary_chapter`, then compares the note's `chapters` list
  with the numeric filename prefixes where the references were detected.
- `--report` groups the loaded notes by `primary_chapter`.

The package reads Markdown note frontmatter. `make check` reads
`research/concepts/registry.yml` for the concept-order check. The two tools
use independent inputs.

## Integration

### Concept Tracking → TTS Pipeline

The enhanced TTS pipeline uses concept tracking to:

1. **Validate before generation.** The command prints warnings for the first
   five issues and reports how many additional issues it found.
2. **Generate optional introductions.** It matches `primary_chapter` against
   the numeric prefix of the manuscript filename. A single matching note
   with a `narrative_role` supplies the concept title and role.
3. **Export metadata** for each track in the `chapters` array:
   ```json
   {
     "track": 1,
     "title": "Preface",
     "part": "Front Matter",
     "file_number": 0,
     "tracked_concepts": [
       {
         "name": "PolicyEngine",
         "role": "Open-source tax-benefit microsimulation platform; the book's central case study",
         "is_primary": false
       }
     ]
   }
   ```

### Shared Utilities

The concept checker and the enhanced command's validation use `silico.utils`.
The audiobook track list comes from `tts_pipeline.py`.

```python
from silico.utils import (
    parse_frontmatter,      # Extract YAML from markdown
    extract_title,          # Get H1 title
    get_manuscript_chapters, # Discover chapters in the old directory layout
    get_research_notes,     # Load research notes
)
```

## Architecture

```
silico/
├── tts_pipeline.py      # Basic TTS (OpenAI speech API)
├── tts_enhanced.py      # TTS + concept tracking
├── concept_tracker.py   # Validation system
└── utils.py            # Shared utilities

Modeled on:
- Robert Caro's filing system (canonical sources, labeled tracking)
- Obsidian Dataview (frontmatter queries)
- Modern build validation (CI-ready consistency checks)
```

## Development

```bash
# Run tests
pytest

# Install dev dependencies
pip install -e ".[dev]"
```

## Tracking Discipline

**Why tracking matters:**

The book integrates personal narrative with technical history. Concepts like "Tax-Calculator" appear in multiple chapters:
- Chapter 2, *The tax model wars*, describes the tool's origins.
- Chapter 4, *A wall of frustration*, describes the author's discovery of it.

Without tracking, it's easy to:
1. Duplicate detailed introductions
2. Provide inconsistent details
3. Miss primary vs secondary mentions

**Solution:**

Tracking frontmatter records intended appearances and a primary chapter for
the package tools. The book linter uses the registry to check introduction
order against the current manuscript.

## Future Extensions

Potential additions:
- Pre-commit hooks running `silico-check`
- Generate Obsidian graph from tracking data
- TTS voice customization per character/narrator
- Chapter-specific pacing/pauses
- Integration with Quarto build process
