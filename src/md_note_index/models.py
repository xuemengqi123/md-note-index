from dataclasses import dataclass
from typing import Literal

LinkKind = Literal["link", "image"]


@dataclass(frozen=True)
class Heading:
    level: int
    text: str
    slug: str
    line: int


@dataclass(frozen=True)
class Link:
    raw: str
    target_path: str | None
    fragment: str | None
    is_external: bool
    kind: LinkKind
    line: int


@dataclass(frozen=True)
class Note:
    path: str
    title: str
    tags: tuple[str, ...]
    headings: tuple[Heading, ...]
    links: tuple[Link, ...]
    word_count: int
    content: str
    mtime: float
    size: int


@dataclass(frozen=True)
class NoteSummary:
    id: int
    path: str
    title: str
    tags: tuple[str, ...]
    word_count: int


@dataclass(frozen=True)
class NoteRecord:
    id: int
    path: str
    title: str
    tags: tuple[str, ...]
    word_count: int
    content: str
    mtime: float
    size: int


@dataclass(frozen=True)
class SearchResult:
    path: str
    title: str
    tags: tuple[str, ...]
    snippet: str


@dataclass(frozen=True)
class Backlink:
    source_path: str
    source_title: str
    line: int
    raw_target: str


@dataclass(frozen=True)
class LinkRow:
    source_path: str
    raw: str
    target_path: str | None
    fragment: str | None
    is_external: bool
    kind: LinkKind
    line: int


@dataclass(frozen=True)
class TagCount:
    name: str
    count: int


@dataclass(frozen=True)
class Stats:
    note_count: int
    word_count: int
    link_count: int
    external_link_count: int
    tag_count: int
    tags: tuple[TagCount, ...]
