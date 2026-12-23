# AGENTS.md

## Project

`md-note-index` is a command-line tool for people who keep a folder of Markdown
notes. It scans the notes, stores searchable metadata in SQLite, supports
searching and backlinks, and checks local Markdown links.

## Main features

- Recursively scan Markdown files, skipping hidden directories.
- Parse YAML front matter (`title`, `tags`), headings, inline links, images,
  and word counts.
- Store notes, tags, headings, and links in a local SQLite database.
- List notes, filter by tag, search note content, and show backlinks.
- Check local links and heading anchors; report broken targets.
- Provide summary statistics and tag counts.

## Development tools

- Python 3.12
- uv for Python, environment, and dependency management
- pytest and pytest-cov
- Ruff and pre-commit
- Git and GitHub

## Code organization

- `src/md_note_index/parser.py`: Markdown and front matter parsing.
- `src/md_note_index/scanner.py`: recursive note discovery.
- `src/md_note_index/database.py`: SQLite schema and queries.
- `src/md_note_index/linkcheck.py`: local link and anchor checking.
- `src/md_note_index/cli.py`: command-line interface.
- `tests/`: unit and CLI tests using temporary note trees.

## Coding standards

- Use type hints for public functions and methods.
- Keep modules focused and functions small.
- Tests must not depend on the network or on files outside temporary test
  directories.
- Keep line length at 88 characters and follow the Ruff rules.
- Do not commit `.venv`, generated databases, caches, or build artifacts.

## Agent behavior

- Read the relevant files before editing.
- Make focused changes and keep the existing structure consistent.
- Run tests and quality checks after changes.
- Do not fabricate command output or test results.
- Use `uv` for running Python commands.
