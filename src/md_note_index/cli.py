from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

from .database import NoteIndex
from .errors import MdNoteIndexError
from .linkcheck import check_links
from .scanner import scan_notes
from .version import __version__

DEFAULT_DB = Path(".mdnote/index.db")


def _add_db_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--db",
        type=Path,
        default=DEFAULT_DB,
        help="Path to the SQLite index database (default: .mdnote/index.db).",
    )


def _handle_index(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    notes, errors = scan_notes(root)

    with NoteIndex(args.db, create=True) as index:
        index.rebuild(notes, root)

    print(f"Indexed {len(notes)} notes from {root} into {args.db}")
    for error in errors:
        print(f"Warning: {error.path}: {error.message}", file=sys.stderr)
    if errors:
        print(f"Skipped {len(errors)} file(s).", file=sys.stderr)
    return 0


def _handle_list(args: argparse.Namespace) -> int:
    with NoteIndex(args.db) as index:
        notes = index.list_notes(
            tag=args.tag,
            sort=args.sort,
            limit=args.limit,
        )

    if not notes:
        print("No notes found.")
        return 0

    for note in notes:
        tags = ", ".join(note.tags) if note.tags else "-"
        print(f"{note.path}\t{note.title}\t{note.word_count} words\t{tags}")
    return 0


def _handle_search(args: argparse.Namespace) -> int:
    query = args.query.strip()
    if not query:
        print("Error: search query must not be empty", file=sys.stderr)
        return 1

    with NoteIndex(args.db) as index:
        results = index.search_notes(query, limit=args.limit)

    if not results:
        print("No matches found.")
        return 0

    for result in results:
        print(f"{result.path}: {result.title}")
        if result.snippet:
            print(f"  {result.snippet}")
    return 0


def _handle_backlinks(args: argparse.Namespace) -> int:
    with NoteIndex(args.db) as index:
        backlinks = index.backlinks(args.note)

    if not backlinks:
        print("No backlinks found.")
        return 0

    for backlink in backlinks:
        print(
            f"{backlink.source_path}:{backlink.line}\t"
            f"{backlink.source_title}\t-> {backlink.raw_target}"
        )
    return 0


def _handle_check(args: argparse.Namespace) -> int:
    with NoteIndex(args.db) as index:
        root = args.root if args.root is not None else index.get_root()
        if root is None:
            print(
                "Error: no notes root recorded in the index; pass --root.",
                file=sys.stderr,
            )
            return 1
        report = check_links(index, root)

    print(
        f"Checked {report.checked} links "
        f"({report.local} local, {report.external} external skipped)."
    )
    if not report.issues:
        print("No broken links found.")
        return 0

    for issue in report.issues:
        print(
            f"{issue.source_path}:{issue.line}: "
            f"{issue.raw_target} ({issue.reason})"
        )
    print(f"Found {len(report.issues)} broken link(s).")
    return 1


def _handle_stats(args: argparse.Namespace) -> int:
    with NoteIndex(args.db) as index:
        stats = index.stats()

    local_links = stats.link_count - stats.external_link_count
    print(f"Notes: {stats.note_count}")
    print(f"Total words: {stats.word_count}")
    print(
        f"Links: {stats.link_count} "
        f"({local_links} local, {stats.external_link_count} external)"
    )
    print(f"Tags: {stats.tag_count}")
    if stats.tags:
        print("Tag counts:")
        for tag in stats.tags:
            print(f"  {tag.name}: {tag.count}")
    else:
        print("No tags.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md-note-index",
        description="Index and search Markdown notes, and check local links.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    index_parser = subparsers.add_parser(
        "index",
        help="Scan a notes directory and build the SQLite index.",
    )
    index_parser.add_argument(
        "root",
        nargs="?",
        default=".",
        help="Notes directory (default: current directory).",
    )
    _add_db_argument(index_parser)
    index_parser.set_defaults(handler=_handle_index)

    list_parser = subparsers.add_parser("list", help="List indexed notes.")
    list_parser.add_argument(
        "--tag",
        help="Only show notes with this tag.",
    )
    list_parser.add_argument(
        "--sort",
        choices=["path", "title", "words"],
        default="path",
        help="Sort order.",
    )
    list_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of notes to show.",
    )
    _add_db_argument(list_parser)
    list_parser.set_defaults(handler=_handle_list)

    search_parser = subparsers.add_parser(
        "search",
        help="Search note titles, content, and tags.",
    )
    search_parser.add_argument("query", help="Text to search for.")
    search_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Maximum number of results.",
    )
    _add_db_argument(search_parser)
    search_parser.set_defaults(handler=_handle_search)

    backlinks_parser = subparsers.add_parser(
        "backlinks",
        help="Show notes that link to a note.",
    )
    backlinks_parser.add_argument("note", help="Note path or title.")
    _add_db_argument(backlinks_parser)
    backlinks_parser.set_defaults(handler=_handle_backlinks)

    check_parser = subparsers.add_parser(
        "check",
        help="Check local links and heading anchors.",
    )
    check_parser.add_argument(
        "--root",
        type=Path,
        default=None,
        help="Override the notes root stored in the index.",
    )
    _add_db_argument(check_parser)
    check_parser.set_defaults(handler=_handle_check)

    stats_parser = subparsers.add_parser(
        "stats",
        help="Show index statistics.",
    )
    _add_db_argument(stats_parser)
    stats_parser.set_defaults(handler=_handle_stats)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        return args.handler(args)
    except (MdNoteIndexError, OSError, ValueError, sqlite3.DatabaseError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
