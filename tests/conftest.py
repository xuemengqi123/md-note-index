from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from md_note_index.database import NoteIndex
from md_note_index.scanner import scan_notes


@pytest.fixture
def make_note(tmp_path: Path) -> Callable[[str, str], Path]:
    def _make(relative_path: str, content: str) -> Path:
        path = tmp_path / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    return _make


@pytest.fixture
def notes_root(
    tmp_path: Path,
    make_note: Callable[[str, str], Path],
) -> Path:
    make_note(
        "alpha.md",
        "---\n"
        "title: Alpha Note\n"
        "tags: [python, project]\n"
        "---\n"
        "# Alpha Note\n"
        "\n"
        "Python and SQLite notes.\n"
        "\n"
        "See [Beta](beta.md) and [External](https://example.com).\n",
    )
    make_note(
        "beta.md",
        "---\n"
        "title: Beta Note\n"
        "tags: python\n"
        "---\n"
        "# Beta Note\n"
        "\n"
        "Back to [Alpha](alpha.md).\n"
        "\n"
        "## Details\n",
    )
    make_note(
        "sub/gamma.md",
        "---\n"
        "title: Gamma Note\n"
        "tags: [cli]\n"
        "---\n"
        "# Gamma Note\n"
        "\n"
        "Search keyword needle.\n",
    )
    return tmp_path


@pytest.fixture
def index(notes_root: Path, tmp_path: Path) -> Iterator[NoteIndex]:
    notes, errors = scan_notes(notes_root)
    assert not errors
    db_path = tmp_path / "index.db"
    note_index = NoteIndex(db_path, create=True)
    note_index.rebuild(notes, notes_root)
    yield note_index
    note_index.close()


@pytest.fixture
def build_index() -> Callable[[Path, Path], NoteIndex]:
    def _build(root: Path, db_path: Path) -> NoteIndex:
        notes, errors = scan_notes(root)
        assert not errors
        note_index = NoteIndex(db_path, create=True)
        note_index.rebuild(notes, root)
        return note_index

    return _build
