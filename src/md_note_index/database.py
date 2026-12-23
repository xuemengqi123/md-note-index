from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .errors import (
    AmbiguousNoteError,
    IndexNotFoundError,
    NoteNotFoundError,
)
from .models import (
    Backlink,
    LinkRow,
    Note,
    NoteRecord,
    NoteSummary,
    SearchResult,
    Stats,
    TagCount,
)

TAG_SEPARATOR = "\x1f"
SORT_EXPRESSIONS = {
    "path": "n.path",
    "title": "LOWER(n.title), n.path",
    "words": "n.word_count DESC, n.path",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    word_count INTEGER NOT NULL,
    content TEXT NOT NULL,
    mtime REAL NOT NULL,
    size INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS tags (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS note_tags (
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    tag_id INTEGER NOT NULL REFERENCES tags(id) ON DELETE CASCADE,
    PRIMARY KEY (note_id, tag_id)
);

CREATE TABLE IF NOT EXISTS headings (
    id INTEGER PRIMARY KEY,
    note_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    level INTEGER NOT NULL,
    text TEXT NOT NULL,
    slug TEXT NOT NULL,
    line INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS links (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    raw TEXT NOT NULL,
    target_path TEXT,
    fragment TEXT,
    is_external INTEGER NOT NULL,
    kind TEXT NOT NULL,
    line INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_links_target_path ON links(target_path);
CREATE INDEX IF NOT EXISTS idx_links_source_id ON links(source_id);
CREATE INDEX IF NOT EXISTS idx_headings_note_id ON headings(note_id);
CREATE INDEX IF NOT EXISTS idx_note_tags_tag_id ON note_tags(tag_id);
"""


def escape_like(value: str) -> str:
    """Escape LIKE wildcards using '!' as the escape character."""
    return value.replace("!", "!!").replace("%", "!%").replace("_", "!_")


def make_snippet(text: str, query: str, radius: int = 60) -> str:
    """Return a whitespace-normalized snippet around the first match."""
    normalized = " ".join(text.split())
    if not normalized:
        return ""

    position = normalized.lower().find(query.lower())
    if position == -1:
        return normalized[: radius * 2].strip()

    start = max(0, position - radius)
    end = min(len(normalized), position + len(query) + radius)
    prefix = "..." if start > 0 else ""
    suffix = "..." if end < len(normalized) else ""
    return prefix + normalized[start:end].strip() + suffix


class NoteIndex:
    """SQLite-backed index of Markdown notes."""

    def __init__(self, db_path: Path, *, create: bool = False) -> None:
        self.db_path = db_path
        if not create and not db_path.exists():
            raise IndexNotFoundError(f"Index database not found: {db_path}")
        if create:
            db_path.parent.mkdir(parents=True, exist_ok=True)

        self._conn = sqlite3.connect(str(db_path))
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

        if create:
            self._initialize_schema()
        else:
            try:
                has_schema = (
                    self._conn.execute(
                        "SELECT 1 FROM sqlite_master "
                        "WHERE type = 'table' AND name = 'meta'"
                    ).fetchone()
                    is not None
                )
            except sqlite3.DatabaseError as exc:
                self._conn.close()
                raise IndexNotFoundError(
                    f"Not a valid md-note-index database: {db_path}"
                ) from exc
            if not has_schema:
                self._conn.close()
                raise IndexNotFoundError(
                    f"Not a valid md-note-index database: {db_path}"
                )

    def __enter__(self) -> NoteIndex:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        self._conn.close()

    def _initialize_schema(self) -> None:
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    def rebuild(self, notes: list[Note], root: Path) -> None:
        """Replace the current index contents with a fresh scan."""
        with self._conn:
            self._conn.execute("DELETE FROM links")
            self._conn.execute("DELETE FROM headings")
            self._conn.execute("DELETE FROM note_tags")
            self._conn.execute("DELETE FROM notes")
            self._conn.execute("DELETE FROM tags")
            self._conn.execute("DELETE FROM meta")

            tag_ids: dict[str, int] = {}
            for note in notes:
                cursor = self._conn.execute(
                    "INSERT INTO notes "
                    "(path, title, word_count, content, mtime, size) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        note.path,
                        note.title,
                        note.word_count,
                        note.content,
                        note.mtime,
                        note.size,
                    ),
                )
                if cursor.lastrowid is None:
                    raise RuntimeError("Failed to insert note")
                note_id = cursor.lastrowid

                for tag in note.tags:
                    tag_id = tag_ids.get(tag)
                    if tag_id is None:
                        self._conn.execute(
                            "INSERT OR IGNORE INTO tags(name) VALUES (?)",
                            (tag,),
                        )
                        row = self._conn.execute(
                            "SELECT id FROM tags WHERE name = ?",
                            (tag,),
                        ).fetchone()
                        tag_id = int(row["id"])
                        tag_ids[tag] = tag_id
                    self._conn.execute(
                        "INSERT OR IGNORE INTO note_tags(note_id, tag_id) "
                        "VALUES (?, ?)",
                        (note_id, tag_id),
                    )

                for heading in note.headings:
                    self._conn.execute(
                        "INSERT INTO headings "
                        "(note_id, level, text, slug, line) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            note_id,
                            heading.level,
                            heading.text,
                            heading.slug,
                            heading.line,
                        ),
                    )

                for link in note.links:
                    self._conn.execute(
                        "INSERT INTO links "
                        "(source_id, raw, target_path, fragment, "
                        "is_external, kind, line) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (
                            note_id,
                            link.raw,
                            link.target_path,
                            link.fragment,
                            int(link.is_external),
                            link.kind,
                            link.line,
                        ),
                    )

            indexed_at = datetime.now(timezone.utc).isoformat()
            self._conn.execute(
                "INSERT INTO meta(key, value) VALUES (?, ?)",
                ("root", str(root.resolve())),
            )
            self._conn.execute(
                "INSERT INTO meta(key, value) VALUES (?, ?)",
                ("indexed_at", indexed_at),
            )
            self._conn.execute(
                "INSERT INTO meta(key, value) VALUES (?, ?)",
                ("schema_version", "1"),
            )

    def get_root(self) -> Path | None:
        row = self._conn.execute(
            "SELECT value FROM meta WHERE key = 'root'"
        ).fetchone()
        if row is None:
            return None
        return Path(row["value"])

    @staticmethod
    def _split_tags(value: str | None) -> tuple[str, ...]:
        if not value:
            return ()
        return tuple(sorted(tag for tag in value.split(TAG_SEPARATOR) if tag))

    @classmethod
    def _note_summary_from_row(cls, row: sqlite3.Row) -> NoteSummary:
        return NoteSummary(
            id=int(row["id"]),
            path=row["path"],
            title=row["title"],
            tags=cls._split_tags(row["tag_names"]),
            word_count=int(row["word_count"]),
        )

    @classmethod
    def _note_record_from_row(cls, row: sqlite3.Row) -> NoteRecord:
        return NoteRecord(
            id=int(row["id"]),
            path=row["path"],
            title=row["title"],
            tags=cls._split_tags(row["tag_names"]),
            word_count=int(row["word_count"]),
            content=row["content"],
            mtime=float(row["mtime"]),
            size=int(row["size"]),
        )

    def list_notes(
        self,
        *,
        tag: str | None = None,
        sort: str = "path",
        limit: int | None = None,
    ) -> list[NoteSummary]:
        order_by = SORT_EXPRESSIONS.get(sort)
        if order_by is None:
            raise ValueError(f"Unsupported sort value: {sort}")
        if limit is not None and limit < 0:
            raise ValueError("limit must be non-negative")

        where = ""
        params: list[object] = []
        if tag is not None:
            where = (
                "WHERE EXISTS ("
                "SELECT 1 FROM note_tags nt2 "
                "JOIN tags t2 ON t2.id = nt2.tag_id "
                "WHERE nt2.note_id = n.id AND t2.name = ?"
                ")"
            )
            params.append(tag)
        params.append(-1 if limit is None else limit)

        rows = self._conn.execute(
            "SELECT n.id, n.path, n.title, n.word_count, "
            "GROUP_CONCAT(t.name, char(31)) AS tag_names "
            "FROM notes n "
            "LEFT JOIN note_tags nt ON nt.note_id = n.id "
            "LEFT JOIN tags t ON t.id = nt.tag_id "
            f"{where} "
            "GROUP BY n.id "
            f"ORDER BY {order_by} "
            "LIMIT ?",
            params,
        ).fetchall()
        return [self._note_summary_from_row(row) for row in rows]

    def search_notes(
        self,
        query: str,
        *,
        limit: int | None = None,
    ) -> list[SearchResult]:
        if limit is not None and limit < 0:
            raise ValueError("limit must be non-negative")
        pattern = f"%{escape_like(query)}%"
        rows = self._conn.execute(
            "SELECT n.path, n.title, n.content, "
            "GROUP_CONCAT(t.name, char(31)) AS tag_names "
            "FROM notes n "
            "LEFT JOIN note_tags nt ON nt.note_id = n.id "
            "LEFT JOIN tags t ON t.id = nt.tag_id "
            "WHERE LOWER(n.title) LIKE LOWER(?) ESCAPE '!' "
            "OR LOWER(n.content) LIKE LOWER(?) ESCAPE '!' "
            "OR EXISTS ("
            "SELECT 1 FROM note_tags nt2 "
            "JOIN tags t2 ON t2.id = nt2.tag_id "
            "WHERE nt2.note_id = n.id "
            "AND LOWER(t2.name) LIKE LOWER(?) ESCAPE '!'"
            ") "
            "GROUP BY n.id "
            "ORDER BY n.path "
            "LIMIT ?",
            (pattern, pattern, pattern, -1 if limit is None else limit),
        ).fetchall()
        return [
            SearchResult(
                path=row["path"],
                title=row["title"],
                tags=self._split_tags(row["tag_names"]),
                snippet=make_snippet(row["content"], query),
            )
            for row in rows
        ]

    def _select_notes(
        self,
        where: str,
        params: tuple[object, ...],
    ) -> list[NoteRecord]:
        rows = self._conn.execute(
            "SELECT n.id, n.path, n.title, n.word_count, n.content, "
            "n.mtime, n.size, "
            "GROUP_CONCAT(t.name, char(31)) AS tag_names "
            "FROM notes n "
            "LEFT JOIN note_tags nt ON nt.note_id = n.id "
            "LEFT JOIN tags t ON t.id = nt.tag_id "
            f"WHERE {where} "
            "GROUP BY n.id "
            "ORDER BY n.path",
            params,
        ).fetchall()
        return [self._note_record_from_row(row) for row in rows]

    def resolve_note(self, identifier: str) -> NoteRecord:
        text = identifier.strip()
        if not text:
            raise NoteNotFoundError("Note identifier is empty")

        path_identifier = text.replace("\\", "/")
        if path_identifier.startswith("./"):
            path_identifier = path_identifier[2:]

        rows = self._select_notes("n.path = ?", (path_identifier,))
        if not rows:
            rows = self._select_notes("n.title = ? COLLATE NOCASE", (text,))
        if not rows:
            raise NoteNotFoundError(f"Note not found: {identifier}")
        if len(rows) > 1:
            raise AmbiguousNoteError(
                identifier,
                [row.path for row in rows],
            )
        return rows[0]

    def backlinks(self, identifier: str) -> list[Backlink]:
        target = self.resolve_note(identifier)
        rows = self._conn.execute(
            "SELECT n.path AS source_path, n.title AS source_title, "
            "l.line, l.raw "
            "FROM links l "
            "JOIN notes n ON n.id = l.source_id "
            "WHERE l.target_path = ? "
            "AND l.is_external = 0 "
            "AND l.kind = 'link' "
            "AND n.id != ? "
            "ORDER BY n.path, l.line",
            (target.path, target.id),
        ).fetchall()
        return [
            Backlink(
                source_path=row["source_path"],
                source_title=row["source_title"],
                line=int(row["line"]),
                raw_target=row["raw"],
            )
            for row in rows
        ]

    def heading_slugs(self, note_path: str) -> set[str] | None:
        row = self._conn.execute(
            "SELECT id FROM notes WHERE path = ?",
            (note_path,),
        ).fetchone()
        if row is None:
            return None
        slugs = self._conn.execute(
            "SELECT slug FROM headings WHERE note_id = ?",
            (int(row["id"]),),
        ).fetchall()
        return {slug["slug"] for slug in slugs}

    def all_links(self) -> list[LinkRow]:
        rows = self._conn.execute(
            "SELECT n.path AS source_path, l.raw, l.target_path, "
            "l.fragment, l.is_external, l.kind, l.line "
            "FROM links l "
            "JOIN notes n ON n.id = l.source_id "
            "ORDER BY n.path, l.line"
        ).fetchall()
        return [
            LinkRow(
                source_path=row["source_path"],
                raw=row["raw"],
                target_path=row["target_path"],
                fragment=row["fragment"],
                is_external=bool(row["is_external"]),
                kind=row["kind"] if row["kind"] == "image" else "link",
                line=int(row["line"]),
            )
            for row in rows
        ]

    def stats(self) -> Stats:
        notes_row = self._conn.execute(
            "SELECT COUNT(*) AS note_count, "
            "COALESCE(SUM(word_count), 0) AS word_count "
            "FROM notes"
        ).fetchone()
        link_count = int(
            self._conn.execute("SELECT COUNT(*) FROM links").fetchone()[0]
        )
        external_link_count = int(
            self._conn.execute(
                "SELECT COUNT(*) FROM links WHERE is_external = 1"
            ).fetchone()[0]
        )
        tag_count = int(
            self._conn.execute("SELECT COUNT(*) FROM tags").fetchone()[0]
        )
        tag_rows = self._conn.execute(
            "SELECT t.name, COUNT(nt.note_id) AS count "
            "FROM tags t "
            "JOIN note_tags nt ON nt.tag_id = t.id "
            "GROUP BY t.id "
            "ORDER BY count DESC, t.name"
        ).fetchall()
        tags = tuple(
            TagCount(name=row["name"], count=int(row["count"]))
            for row in tag_rows
        )
        return Stats(
            note_count=int(notes_row["note_count"]),
            word_count=int(notes_row["word_count"]),
            link_count=link_count,
            external_link_count=external_link_count,
            tag_count=tag_count,
            tags=tags,
        )
