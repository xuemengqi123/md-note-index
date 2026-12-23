from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from md_note_index.database import NoteIndex
from md_note_index.linkcheck import check_links
from md_note_index.models import LinkRow


def test_check_links_reports_all_issue_types(
    make_note: Callable[[str, str], Path],
    build_index: Callable[[Path, Path], NoteIndex],
    tmp_path: Path,
) -> None:
    make_note("notes/note.md", "# Note\n\n## Section\n")
    make_note("notes/my note.md", "# My Note\n")
    make_note(
        "notes/index.md",
        "# Index\n"
        "\n"
        "[valid](note.md)\n"
        "[missing](missing.md)\n"
        "[valid anchor](note.md#section)\n"
        "[bad anchor](note.md#missing)\n"
        "[local anchor](#index)\n"
        "[bad local anchor](#nope)\n"
        "[external](https://example.com)\n"
        "![image](image.png)\n"
        "[dir](sub)\n"
        "[outside](../outside.md)\n"
        "[encoded](my%20note.md)\n"
        "[non-md with anchor](data.txt#frag)\n",
    )
    make_note("notes/image.png", "not a real image\n")
    make_note("notes/data.txt", "data\n")
    make_note("outside.md", "# Outside\n")
    (tmp_path / "notes" / "sub").mkdir()

    root = tmp_path / "notes"
    note_index = build_index(root, tmp_path / "notes.db")
    try:
        report = check_links(note_index, root)

        assert report.checked == 12
        assert report.local == 11
        assert report.external == 1
        assert len(report.issues) == 4

        reasons = {issue.raw_target: issue.reason for issue in report.issues}
        assert reasons == {
            "missing.md": "target does not exist",
            "note.md#missing": "heading anchor not found",
            "#nope": "heading anchor not found",
            "../outside.md": "target is outside notes root",
        }
    finally:
        note_index.close()


def test_check_links_normalizes_anchor_fragments(
    make_note: Callable[[str, str], Path],
    build_index: Callable[[Path, Path], NoteIndex],
    tmp_path: Path,
) -> None:
    make_note("root/a.md", "# A\n\n## My Section\n")
    make_note("root/b.md", "# B\n\n[x](a.md#My%20Section)\n")

    root = tmp_path / "root"
    note_index = build_index(root, tmp_path / "root.db")
    try:
        report = check_links(note_index, root)

        assert report.checked == 1
        assert report.local == 1
        assert report.external == 0
        assert report.issues == ()
    finally:
        note_index.close()


def test_check_links_skips_anchor_check_for_unindexed_markdown(
    make_note: Callable[[str, str], Path],
    build_index: Callable[[Path, Path], NoteIndex],
    tmp_path: Path,
) -> None:
    make_note("root/index.md", "# Index\n\n[x](.hidden/target.md#section)\n")
    make_note("root/.hidden/target.md", "# Target\n\n## Section\n")

    root = tmp_path / "root"
    note_index = build_index(root, tmp_path / "root.db")
    try:
        report = check_links(note_index, root)

        assert report.checked == 1
        assert report.local == 1
        assert report.issues == ()
    finally:
        note_index.close()


def test_check_links_handles_no_links(
    make_note: Callable[[str, str], Path],
    build_index: Callable[[Path, Path], NoteIndex],
    tmp_path: Path,
) -> None:
    make_note("empty/empty.md", "# Empty\n")

    root = tmp_path / "empty"
    note_index = build_index(root, tmp_path / "empty.db")
    try:
        report = check_links(note_index, root)

        assert report.checked == 0
        assert report.local == 0
        assert report.external == 0
        assert report.issues == ()
    finally:
        note_index.close()


def test_check_links_requires_directory(
    index: NoteIndex,
    tmp_path: Path,
) -> None:
    with pytest.raises(FileNotFoundError):
        check_links(index, tmp_path / "missing")

    file_path = tmp_path / "file.md"
    file_path.write_text("# File\n", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        check_links(index, file_path)


def test_check_links_handles_local_link_without_target(tmp_path: Path) -> None:
    class FakeIndex:
        def all_links(self) -> list[LinkRow]:
            return [
                LinkRow(
                    source_path="a.md",
                    raw="",
                    target_path=None,
                    fragment=None,
                    is_external=False,
                    kind="link",
                    line=1,
                )
            ]

        def heading_slugs(self, note_path: str) -> set[str] | None:
            return None

    report = check_links(FakeIndex(), tmp_path)  # type: ignore[arg-type]

    assert report.checked == 1
    assert report.local == 1
    assert report.external == 0
    assert len(report.issues) == 1
    assert report.issues[0].reason == "local link has no target"
