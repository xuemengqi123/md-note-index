from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from md_note_index.cli import main
from md_note_index.database import NoteIndex


def test_cli_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])

    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "md-note-index 0.1.0"


def test_cli_index_and_list(
    notes_root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "cli.db"

    code = main(["index", str(notes_root), "--db", str(db_path)])
    captured = capsys.readouterr()

    assert code == 0
    assert "Indexed 3 notes" in captured.out
    assert captured.err == ""
    assert db_path.exists()

    code = main(["list", "--db", str(db_path)])
    captured = capsys.readouterr()

    assert code == 0
    assert captured.out.strip().splitlines() == [
        "alpha.md\tAlpha Note\t10 words\tproject, python",
        "beta.md\tBeta Note\t6 words\tpython",
        "sub/gamma.md\tGamma Note\t5 words\tcli",
    ]


def test_cli_default_db_path(
    notes_root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.chdir(tmp_path)

    code = main(["index", str(notes_root)])
    captured = capsys.readouterr()

    assert code == 0
    assert "Indexed 3 notes" in captured.out
    assert (tmp_path / ".mdnote" / "index.db").exists()

    code = main(["list"])
    captured = capsys.readouterr()

    assert code == 0
    assert "alpha.md" in captured.out


def test_cli_index_reports_skipped_files(
    make_note: Callable[[str, str], Path],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    make_note("warn/good.md", "# Good\n")
    make_note("warn/bad.md", "---\ntitle: [\n---\n# Bad\n")

    code = main(
        [
            "index",
            str(tmp_path / "warn"),
            "--db",
            str(tmp_path / "warn.db"),
        ]
    )
    captured = capsys.readouterr()

    assert code == 0
    assert "Indexed 1 notes" in captured.out
    assert "Warning: bad.md" in captured.err
    assert "Skipped 1 file(s)." in captured.err


def test_cli_list_tag_and_limit(
    index: NoteIndex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(
        [
            "list",
            "--db",
            str(index.db_path),
            "--tag",
            "python",
            "--limit",
            "1",
        ]
    )
    captured = capsys.readouterr()

    assert code == 0
    assert captured.out.strip().splitlines() == [
        "alpha.md\tAlpha Note\t10 words\tproject, python"
    ]


def test_cli_list_rejects_negative_limit(
    index: NoteIndex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["list", "--db", str(index.db_path), "--limit", "-1"])
    captured = capsys.readouterr()

    assert code == 1
    assert "limit must be non-negative" in captured.err


def test_cli_list_empty_index(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "empty.db"
    NoteIndex(db_path, create=True).close()

    code = main(["list", "--db", str(db_path)])
    captured = capsys.readouterr()

    assert code == 0
    assert captured.out.strip() == "No notes found."


def test_cli_search(
    index: NoteIndex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["search", "SQLite", "--db", str(index.db_path)])
    captured = capsys.readouterr()

    assert code == 0
    assert "alpha.md: Alpha Note" in captured.out
    assert "SQLite" in captured.out


def test_cli_search_rejects_empty_query(
    index: NoteIndex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["search", "   ", "--db", str(index.db_path)])
    captured = capsys.readouterr()

    assert code == 1
    assert "search query must not be empty" in captured.err


def test_cli_search_no_matches(
    index: NoteIndex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(
        ["search", "does-not-exist", "--db", str(index.db_path)]
    )
    captured = capsys.readouterr()

    assert code == 0
    assert captured.out.strip() == "No matches found."


def test_cli_backlinks(
    index: NoteIndex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["backlinks", "alpha.md", "--db", str(index.db_path)])
    captured = capsys.readouterr()

    assert code == 0
    assert "beta.md:7\tBeta Note\t-> alpha.md" in captured.out


def test_cli_backlinks_none(
    index: NoteIndex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["backlinks", "sub/gamma.md", "--db", str(index.db_path)])
    captured = capsys.readouterr()

    assert code == 0
    assert captured.out.strip() == "No backlinks found."


def test_cli_backlinks_unknown_note(
    index: NoteIndex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["backlinks", "missing.md", "--db", str(index.db_path)])
    captured = capsys.readouterr()

    assert code == 1
    assert "Note not found" in captured.err


def test_cli_check_success(
    index: NoteIndex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["check", "--db", str(index.db_path)])
    captured = capsys.readouterr()

    assert code == 0
    assert "Checked 3 links (2 local, 1 external skipped)." in captured.out
    assert "No broken links found." in captured.out


def test_cli_check_failure(
    make_note: Callable[[str, str], Path],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    make_note("broken/index.md", "# Index\n\n[missing](missing.md)\n")
    db_path = tmp_path / "broken.db"

    assert main(["index", str(tmp_path / "broken"), "--db", str(db_path)]) == 0
    capsys.readouterr()

    code = main(["check", "--db", str(db_path)])
    captured = capsys.readouterr()

    assert code == 1
    assert "missing.md (target does not exist)" in captured.out
    assert "Found 1 broken link(s)." in captured.out


def test_cli_check_without_root(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    db_path = tmp_path / "empty.db"
    NoteIndex(db_path, create=True).close()

    code = main(["check", "--db", str(db_path)])
    captured = capsys.readouterr()

    assert code == 1
    assert "no notes root recorded" in captured.err


def test_cli_stats(
    index: NoteIndex,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["stats", "--db", str(index.db_path)])
    captured = capsys.readouterr()

    assert code == 0
    assert "Notes: 3" in captured.out
    assert "Total words: 21" in captured.out
    assert "Links: 3 (2 local, 1 external)" in captured.out
    assert "Tags: 3" in captured.out
    assert "python: 2" in captured.out
    assert "cli: 1" in captured.out
    assert "project: 1" in captured.out


def test_cli_missing_index(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(["list", "--db", str(tmp_path / "missing.db")])
    captured = capsys.readouterr()

    assert code == 1
    assert "Index database not found" in captured.err


def test_cli_index_missing_root(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code = main(
        [
            "index",
            str(tmp_path / "missing"),
            "--db",
            str(tmp_path / "missing.db"),
        ]
    )
    captured = capsys.readouterr()

    assert code == 1
    assert "does not exist" in captured.err
