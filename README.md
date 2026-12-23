# md-note-index

A command-line tool that indexes Markdown notes into SQLite, searches them,
shows backlinks, and checks local links.

## Overview

`md-note-index` is designed for people who keep a folder of Markdown notes. It
scans the notes, reads optional YAML front matter, extracts headings and links,
and stores the result in a local SQLite index. The index can then be queried
with several commands:

- `index`: scan a folder and build the index database;
- `list`: list indexed notes, optionally filtered by tag;
- `search`: search titles, note content, and tags;
- `backlinks`: show notes that link to a particular note;
- `check`: check local links and heading anchors;
- `stats`: show note, link, and tag statistics.

## Requirements

- Python 3.12 or newer
- uv

## Setup

```bash
uv sync
```

## Development

Run tests:

```bash
uv run pytest
```

The project is still under active development. Usage examples and release
instructions will be added as the implementation is completed.
