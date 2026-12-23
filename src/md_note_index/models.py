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
