# md-note-index

[![CI](https://github.com/xuemengqi123/md-note-index/actions/workflows/ci.yml/badge.svg)](https://github.com/xuemengqi123/md-note-index/actions/workflows/ci.yml)

A command-line tool that indexes Markdown notes into SQLite, searches them,
shows backlinks, and checks local links.

## Overview

`md-note-index` is designed for people who keep a folder of Markdown notes. It
scans the notes, reads optional YAML front matter, extracts headings and links,
and stores the result in a local SQLite index. The index can then be queried
with several commands.

## Features

- Recursively scan Markdown files while skipping hidden directories.
- Read optional YAML front matter for `title` and `tags`.
- Extract headings, inline links, reference-style links, and images.
- Count prose words, including CJK characters and Latin words.
- Store notes, tags, headings, and links in a local SQLite database.
- List notes with tag filtering, sorting, and limits.
- Search titles, note content, and tags.
- Show backlinks for a note by path or title.
- Check local links, images, and heading anchors.
- Show note, word, link, and tag statistics.

## Requirements

- Python 3.12 or newer
- uv

## Installation

From source:

```bash
uv sync
uv run md-note-index --version
```

Install as a uv tool so the command can be used from any notes folder:

```bash
uv tool install .
md-note-index --version
```

If `md-note-index` is not found after installation, run `uv tool update-shell`
and restart the terminal so the uv tool binary directory is on `PATH`.

Build and install the wheel:

```bash
uv build
uv pip install dist/md_note_index-0.1.0-py3-none-any.whl
```

Prebuilt wheel and source distributions are also attached to
[GitHub Releases](https://github.com/xuemengqi123/md-note-index/releases).

## Quick start

Install the CLI first, for example with `uv tool install .` or by installing the
Wheel. Then run the commands from the folder that contains your notes:

```bash
cd my-notes
md-note-index index .
md-note-index list
```

The index is stored at `.mdnote/index.db` in the current working directory by
default. Use `--db PATH` to choose another location. The `index` command records
the notes root, so later commands such as `check` can use it.

## Commands

```text
md-note-index index [ROOT] [--db PATH]
md-note-index list [--tag TAG] [--sort path|title|words] [--limit N] [--db PATH]
md-note-index search QUERY [--limit N] [--db PATH]
md-note-index backlinks NOTE [--db PATH]
md-note-index check [--root PATH] [--db PATH]
md-note-index stats [--db PATH]
```

### index

Scan a directory and rebuild the index:

```bash
md-note-index index ./notes
```

Hidden directories and the tool directories `.git`, `.venv`, `.mdnote`, and
`node_modules` are skipped. Files that cannot be parsed are reported as warnings
while the remaining notes are still indexed. The command does a full rebuild on
each run.

### list

List notes in path, title, or word-count order:

```bash
md-note-index list
md-note-index list --tag python --sort title --limit 10
```

Each line contains the path, title, word count, and tags, separated by tabs.

### search

Search titles, note content, and tags:

```bash
md-note-index search "sqlite"
md-note-index search "python" --limit 5
```

### backlinks

Show notes that link to a note. The note can be given by path or by title:

```bash
md-note-index backlinks alpha.md
md-note-index backlinks "Alpha Note"
```

### check

Check local links and heading anchors:

```bash
md-note-index check
md-note-index check --root ./notes
```

- Relative links and root-relative links (for example `/docs/guide.md`) are
  resolved inside the notes root.
- External links such as `https://`, `mailto:`, and `javascript:` are skipped.
- Images are checked as local links.
- Anchors such as `note.md#section` and `#local-heading` are checked against the
  indexed Markdown headings using a simplified GitHub-style slug.
- Links that resolve outside the notes root are reported as broken.
- The command exits with status 1 when broken links are found.

### stats

Show note, word, link, and tag statistics:

```bash
md-note-index stats
```

## Note format

A note may start with YAML front matter:

```markdown
---
title: My Note
tags: [python, notes]
---

# My Note

See [Another note](another.md).
```

`title` and `tags` are optional. Tags can be a YAML list or a comma-separated
string. If `title` is missing, the first level-1 heading is used; if there is no
such heading, the file name is used.

Markdown is parsed with `markdown-it-py` in CommonMark mode. Links inside code
blocks and inline code are not treated as links. Reference-style links are
resolved by the parser.

## Development

Install dependencies and run the test suite:

```bash
uv sync
uv run pytest
```

Run tests with coverage:

```bash
uv run pytest --cov=md_note_index --cov-branch --cov-report=term-missing
```

Run code quality checks:

```bash
uv run ruff check .
uv run ruff format --check .
uv run pre-commit install
uv run pre-commit run --all-files
```

The test suite uses temporary note trees and does not access the network.

## Project structure

- `src/md_note_index/parser.py`: front matter and Markdown parsing.
- `src/md_note_index/scanner.py`: recursive note discovery.
- `src/md_note_index/database.py`: SQLite schema and queries.
- `src/md_note_index/linkcheck.py`: local link and anchor checking.
- `src/md_note_index/cli.py`: command-line interface.
- `tests/`: parser, scanner, database, link checker, and CLI tests.

## License

MIT. See [LICENSE](LICENSE).
