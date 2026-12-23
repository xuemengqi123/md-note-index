from pathlib import Path

import pytest

from md_note_index.scanner import iter_markdown_files, scan_notes


def test_iter_markdown_files_skips_hidden_and_non_markdown(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("# A\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("not markdown\n", encoding="utf-8")
    (tmp_path / "UPPER.MD").write_text("# Upper\n", encoding="utf-8")

    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "b.md").write_text("# B\n", encoding="utf-8")

    hidden = tmp_path / ".hidden"
    hidden.mkdir()
    (hidden / "c.md").write_text("# C\n", encoding="utf-8")

    node_modules = tmp_path / "node_modules"
    node_modules.mkdir()
    (node_modules / "d.md").write_text("# D\n", encoding="utf-8")

    names = sorted(
        path.relative_to(tmp_path).as_posix()
        for path in iter_markdown_files(tmp_path)
    )

    assert names == ["UPPER.MD", "a.md", "sub/b.md"]


def test_scan_notes_collects_valid_notes_and_errors(tmp_path: Path) -> None:
    (tmp_path / "b.md").write_text("# B\n", encoding="utf-8")
    (tmp_path / "a.md").write_text("# A\n", encoding="utf-8")
    (tmp_path / "bad.md").write_text(
        "---\ntitle: [\n---\n# Bad\n",
        encoding="utf-8",
    )
    (tmp_path / "binary.md").write_bytes(b"\xff\xfe")

    notes, errors = scan_notes(tmp_path)

    assert [note.path for note in notes] == ["a.md", "b.md"]
    assert [error.path for error in errors] == ["bad.md", "binary.md"]
    assert "Invalid YAML" in errors[0].message
    assert "utf-8" in errors[1].message.lower()


def test_scan_notes_with_empty_directory(tmp_path: Path) -> None:
    notes, errors = scan_notes(tmp_path)

    assert notes == []
    assert errors == []


def test_scan_notes_requires_existing_directory(tmp_path: Path) -> None:
    missing = tmp_path / "missing"
    with pytest.raises(FileNotFoundError):
        scan_notes(missing)

    file_path = tmp_path / "file.md"
    file_path.write_text("# File\n", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        scan_notes(file_path)
