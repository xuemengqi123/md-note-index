from __future__ import annotations

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .errors import FrontMatterError
from .models import Note
from .parser import parse_note

SKIPPED_DIRS = {".git", ".venv", ".mdnote", "node_modules"}


@dataclass(frozen=True)
class ScanError:
    path: str
    message: str


def iter_markdown_files(root: Path) -> Iterator[Path]:
    """Yield Markdown files under root, skipping hidden and tool directories."""
    if not root.exists():
        raise FileNotFoundError(f"Notes root does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Notes root is not a directory: {root}")

    for current_dir, dir_names, file_names in os.walk(root, followlinks=False):
        dir_names[:] = sorted(
            name
            for name in dir_names
            if not name.startswith(".") and name not in SKIPPED_DIRS
        )
        for file_name in sorted(file_names):
            if Path(file_name).suffix.lower() == ".md":
                yield Path(current_dir) / file_name


def scan_notes(root: Path) -> tuple[list[Note], list[ScanError]]:
    """Scan all Markdown notes under root and return notes and per-file errors."""
    resolved_root = root.resolve()
    notes: list[Note] = []
    errors: list[ScanError] = []

    for path in iter_markdown_files(resolved_root):
        relative_path = path.relative_to(resolved_root).as_posix()
        try:
            notes.append(parse_note(path, resolved_root))
        except (OSError, UnicodeDecodeError, FrontMatterError) as exc:
            errors.append(ScanError(path=relative_path, message=str(exc)))

    notes.sort(key=lambda note: note.path)
    errors.sort(key=lambda error: error.path)
    return notes, errors
