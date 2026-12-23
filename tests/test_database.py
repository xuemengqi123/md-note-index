from __future__ import annotations

import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from md_note_index.database import (
    NoteIndex,
    escape_like,
    make_snippet,
)
from md_note_index.errors import (
    AmbiguousNoteError,
    IndexNotFoundError,
    NoteNotFoundError,
)
from md_note_index.models import TagCount
from md_note_index.scanner import scan_notes


def build_index(root: Path, db_path: Path) -> NoteIndex:
    notes, errors = scan_notes(root)
    assert not errors
    note_index = NoteIndex(db_path, create=True)
    note_index.rebuild(notes, root)
    return note_index


def test_escape_like() -> None:
    assert escape_like("100%_!") == "100!%!_!!"


def test_make_snippet() -> None:
    assert make_snippet("hello world", "world") == "hello world"
    snippet = make_snippet("x" * 100 + "needle" + "y" * 100, "needle", radius=10)
    assert snippet.startswith("...")
    assert "needle" in snippet
    assert snippet.endswith("...")
    assert make_snippet("", "x") == ""
    assert make_snippet("no match", "zzz") == "no match"


def test_list_notes_default_order(index: NoteIndex) -> None:
    notes = index.list_notes()

    assert [note.path for note in notes] == ["alpha.md", "beta.md", "sub/gamma.md"]
    assert notes[0].title == "Alpha Note"
    assert notes[0].tags == ("project", "python")
    assert notes[0].word_count == 10


def test_list_notes_tag_filter_and_sorting(index: NoteIndex) -> None:
    python_notes = index.list_notes(tag="python")
    assert [note.path for note in python_notes] == ["alpha.md", "beta.md"]

    assert [note.path for note in index.list_notes(tag="cli")] == ["sub/gamma.md"]
    assert index.list_notes(tag="missing") == []

    title_sorted = index.list_notes(sort="title")
    assert [note.title for note in title_sorted] == [
        "Alpha Note",
        "Beta Note",
        "Gamma Note",
    ]

    words_sorted = index.list_notes(sort="words")
    assert [note.path for note in words_sorted] == [
        "alpha.md",
        "beta.md",
        "sub/gamma.md",
    ]
    assert [note.word_count for note in words_sorted] == [10, 6, 5]


def test_list_notes_limits_and_invalid_arguments(index: NoteIndex) -> None:
    assert [note.path for note in index.list_notes(limit=1)] == ["alpha.md"]
    assert index.list_notes(limit=0) == []

    with pytest.raises(ValueError, match="limit"):
        index.list_notes(limit=-1)
    with pytest.raises(ValueError, match="sort"):
        index.list_notes(sort="unknown")


def test_search_notes(index: NoteIndex) -> None:
    sqlite_results = index.search_notes("SQLite")
    assert [result.path for result in sqlite_results] == ["alpha.md"]
    assert "SQLite" in sqlite_results[0].snippet
    assert sqlite_results[0].tags == ("project", "python")

    assert [result.path for result in index.search_notes("needle")] == [
        "sub/gamma.md"
    ]
    assert [result.path for result in index.search_notes("Gamma Note")] == [
        "sub/gamma.md"
    ]
    assert [result.path for result in index.search_notes("python")] == [
        "alpha.md",
        "beta.md",
    ]
    assert index.search_notes("missing") == []


def test_search_notes_limits_and_invalid_arguments(index: NoteIndex) -> None:
    assert [result.path for result in index.search_notes("python", limit=1)] == [
        "alpha.md"
    ]
    assert index.search_notes("python", limit=0) == []

    with pytest.raises(ValueError, match="limit"):
        index.search_notes("python", limit=-1)


def test_search_escapes_like_wildcards(
    make_note: Callable[[str, str], Path],
    tmp_path: Path,
) -> None:
    make_note("wild/percent.md", "100% done\n")
    make_note("wild/under.md", "100_ done\n")

    note_index = build_index(tmp_path / "wild", tmp_path / "wild.db")
    try:
        assert [result.path for result in note_index.search_notes("100%")] == [
            "percent.md"
        ]
        assert [result.path for result in note_index.search_notes("100_")] == [
            "under.md"
        ]
    finally:
        note_index.close()


def test_resolve_note(index: NoteIndex) -> None:
    assert index.resolve_note("beta.md").path == "beta.md"
    assert index.resolve_note("Beta Note").path == "beta.md"
    assert index.resolve_note("beta note").path == "beta.md"
    assert index.resolve_note("sub\\gamma.md").path == "sub/gamma.md"
    assert index.resolve_note("./alpha.md").path == "alpha.md"

    with pytest.raises(NoteNotFoundError):
        index.resolve_note("missing.md")
    with pytest.raises(NoteNotFoundError):
        index.resolve_note("   ")


def test_resolve_note_ambiguous_title(
    make_note: Callable[[str, str], Path],
    tmp_path: Path,
) -> None:
    make_note("ambiguous/one.md", "---\ntitle: Shared\n---\n# One\n")
    make_note("ambiguous/two.md", "---\ntitle: Shared\n---\n# Two\n")

    note_index = build_index(
        tmp_path / "ambiguous",
        tmp_path / "ambiguous.db",
    )
    try:
        with pytest.raises(AmbiguousNoteError) as exc_info:
            note_index.resolve_note("Shared")
        assert exc_info.value.candidates == ["one.md", "two.md"]
    finally:
        note_index.close()


def test_backlinks(index: NoteIndex) -> None:
    alpha_backlinks = index.backlinks("alpha.md")
    assert len(alpha_backlinks) == 1
    assert alpha_backlinks[0].source_path == "beta.md"
    assert alpha_backlinks[0].source_title == "Beta Note"
    assert alpha_backlinks[0].line == 7
    assert alpha_backlinks[0].raw_target == "alpha.md"

    beta_backlinks = index.backlinks("Beta Note")
    assert [(item.source_path, item.line) for item in beta_backlinks] == [
        ("alpha.md", 9)
    ]

    assert index.backlinks("sub/gamma.md") == []


def test_backlinks_excludes_self_links(
    make_note: Callable[[str, str], Path],
    tmp_path: Path,
) -> None:
    make_note("self/self.md", "# Self\n\n[self](self.md)\n")

    note_index = build_index(tmp_path / "self", tmp_path / "self.db")
    try:
        assert note_index.backlinks("self.md") == []
        assert len(note_index.all_links()) == 1
    finally:
        note_index.close()


def test_heading_slugs(index: NoteIndex) -> None:
    assert index.heading_slugs("alpha.md") == {"alpha-note"}
    assert index.heading_slugs("beta.md") == {"beta-note", "details"}
    assert index.heading_slugs("missing.md") is None


def test_heading_slugs_for_note_without_headings(
    make_note: Callable[[str, str], Path],
    tmp_path: Path,
) -> None:
    make_note("plain/plain.md", "Just body text.\n")

    note_index = build_index(tmp_path / "plain", tmp_path / "plain.db")
    try:
        assert note_index.heading_slugs("plain.md") == set()
    finally:
        note_index.close()


def test_all_links(index: NoteIndex) -> None:
    rows = index.all_links()

    assert [
        (row.source_path, row.raw, row.is_external, row.kind)
        for row in rows
    ] == [
        ("alpha.md", "beta.md", False, "link"),
        ("alpha.md", "https://example.com", True, "link"),
        ("beta.md", "alpha.md", False, "link"),
    ]


def test_stats(index: NoteIndex) -> None:
    stats = index.stats()

    assert stats.note_count == 3
    assert stats.word_count == 21
    assert stats.link_count == 3
    assert stats.external_link_count == 1
    assert stats.tag_count == 3
    assert stats.tags == (
        TagCount(name="python", count=2),
        TagCount(name="cli", count=1),
        TagCount(name="project", count=1),
    )


def test_get_root(index: NoteIndex, notes_root: Path) -> None:
    assert index.get_root() == notes_root.resolve()


def test_rebuild_replaces_existing_data(index: NoteIndex) -> None:
    root = index.get_root()
    assert root is not None

    index.rebuild([], root)

    assert index.list_notes() == []
    assert index.stats().note_count == 0
    assert index.all_links() == []


def test_missing_or_invalid_index_raises(tmp_path: Path) -> None:
    with pytest.raises(IndexNotFoundError):
        NoteIndex(tmp_path / "missing.db")

    text_file = tmp_path / "text.db"
    text_file.write_text("not a database\n", encoding="utf-8")
    with pytest.raises(IndexNotFoundError):
        NoteIndex(text_file)

    empty_sqlite = tmp_path / "empty.db"
    sqlite3.connect(empty_sqlite).close()
    with pytest.raises(IndexNotFoundError):
        NoteIndex(empty_sqlite)


def test_create_initializes_schema(tmp_path: Path) -> None:
    with NoteIndex(tmp_path / "new.db", create=True) as note_index:
        assert note_index.list_notes() == []
        assert note_index.stats().note_count == 0
