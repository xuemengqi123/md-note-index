from __future__ import annotations

import posixpath
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

import yaml
from markdown_it import MarkdownIt
from markdown_it.token import Token

from .errors import FrontMatterError
from .models import Heading, Link, Note

_MARKDOWN = MarkdownIt("commonmark")
_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_WORD_RE = re.compile(r"[A-Za-z0-9_]+")


def split_front_matter_with_offset(text: str) -> tuple[dict[str, Any], str, int]:
    """Split front matter and return the number of removed lines."""
    if text.startswith("\ufeff"):
        text = text[1:]

    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return {}, text, 0

    for index in range(1, len(lines)):
        if lines[index].strip() in {"---", "..."}:
            raw_yaml = "".join(lines[1:index])
            body = "".join(lines[index + 1 :])

            if not raw_yaml.strip():
                data: Any = {}
            else:
                try:
                    data = yaml.safe_load(raw_yaml)
                except yaml.YAMLError as exc:
                    raise FrontMatterError(f"Invalid YAML front matter: {exc}") from exc

            if data is None:
                data = {}
            if not isinstance(data, dict):
                raise FrontMatterError("Front matter must be a mapping")
            return data, body, index + 1

    raise FrontMatterError("Unclosed YAML front matter")


def split_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """Split optional YAML front matter from Markdown text."""
    metadata, body, _ = split_front_matter_with_offset(text)
    return metadata, body


def normalize_tags(value: Any) -> tuple[str, ...]:
    """Normalize a front matter tags value into a tuple of unique tags."""
    if value is None:
        return ()
    if isinstance(value, str):
        raw_items = [value]
    elif isinstance(value, (list, tuple)):
        raw_items = [str(item) for item in value]
    else:
        return ()

    tags: list[str] = []
    for raw in raw_items:
        for part in raw.split(","):
            tag = part.strip().lstrip("#").strip()
            if tag and tag not in tags:
                tags.append(tag)
    return tuple(tags)


def slugify_heading(text: str) -> str:
    """Create a simplified GitHub-style anchor for a heading."""
    slug = text.strip().lower()
    slug = re.sub(r"[^\w\s-]", "", slug, flags=re.UNICODE)
    slug = re.sub(r"\s+", "-", slug)
    slug = re.sub(r"-+", "-", slug).strip("-")
    return slug or "section"


def count_words(text: str) -> int:
    """Count CJK characters and Latin/number word tokens."""
    return len(_CJK_RE.findall(text)) + len(_WORD_RE.findall(text))


def _inline_text(token: Token) -> str:
    parts: list[str] = []
    for child in token.children or []:
        if child.type in {"text", "code_inline"}:
            parts.append(child.content)
        elif child.type in {"softbreak", "hardbreak"}:
            parts.append(" ")
        elif child.type == "image":
            parts.append(child.content)
    return "".join(parts).strip()


def resolve_link(source_path: str, raw_target: str) -> tuple[str | None, str | None, bool]:
    raw = raw_target.strip()
    parts = urlsplit(raw)
    if parts.scheme or raw.startswith("//"):
        return None, None, True

    path_part = unquote(parts.path).replace("\\", "/")
    fragment = unquote(parts.fragment) if parts.fragment else None

    if not path_part:
        target_path = source_path
    elif path_part.startswith("/"):
        target_path = posixpath.normpath(path_part.lstrip("/"))
    else:
        base_dir = posixpath.dirname(source_path)
        target_path = posixpath.normpath(posixpath.join(base_dir, path_part))

    return target_path, fragment, False


def _extract_links(
    tokens: list[Token],
    source_path: str,
    line_offset: int = 0,
) -> tuple[list[Heading], list[Link], int]:
    headings: list[Heading] = []
    links: list[Link] = []
    word_count = 0
    seen_slugs: dict[str, int] = {}
    current_line = 1 + line_offset

    for index, token in enumerate(tokens):
        if token.map is not None:
            current_line = token.map[0] + 1 + line_offset

        if token.type == "heading_open":
            level = int(token.tag[1])
            line = (
                token.map[0] + 1 + line_offset
                if token.map
                else current_line
            )
            inline = tokens[index + 1] if index + 1 < len(tokens) else None
            if inline is not None and inline.type == "inline":
                text = _inline_text(inline)
                base_slug = slugify_heading(text)
                count = seen_slugs.get(base_slug, 0)
                slug = base_slug if count == 0 else f"{base_slug}-{count}"
                seen_slugs[base_slug] = count + 1
                headings.append(Heading(level=level, text=text, slug=slug, line=line))

        if token.type != "inline":
            continue

        line = (
            token.map[0] + 1 + line_offset
            if token.map
            else current_line
        )
        for child in token.children or []:
            if child.type == "text":
                word_count += count_words(child.content)
            elif child.type == "link_open":
                raw_target = child.attrGet("href")
                if raw_target:
                    target_path, fragment, is_external = resolve_link(
                        source_path, raw_target
                    )
                    links.append(
                        Link(
                            raw=raw_target,
                            target_path=target_path,
                            fragment=fragment,
                            is_external=is_external,
                            kind="link",
                            line=line,
                        )
                    )
            elif child.type == "image":
                raw_target = child.attrGet("src")
                if raw_target:
                    target_path, fragment, is_external = resolve_link(
                        source_path, raw_target
                    )
                    links.append(
                        Link(
                            raw=raw_target,
                            target_path=target_path,
                            fragment=fragment,
                            is_external=is_external,
                            kind="image",
                            line=line,
                        )
                    )

    return headings, links, word_count


def _extract_title(
    metadata: dict[str, Any],
    headings: list[Heading],
    fallback: str,
) -> str:
    title_value = metadata.get("title")
    if title_value is not None:
        title_text = str(title_value).strip()
        if title_text:
            return title_text

    for heading in headings:
        if heading.level == 1 and heading.text:
            return heading.text

    return fallback


def parse_note(path: Path, root: Path) -> Note:
    """Parse a Markdown note from disk."""
    text = path.read_text(encoding="utf-8-sig")
    metadata, body, line_offset = split_front_matter_with_offset(text)
    tokens = _MARKDOWN.parse(body)
    relative_path = path.relative_to(root).as_posix()

    headings, links, word_count = _extract_links(
        tokens,
        relative_path,
        line_offset,
    )
    title = _extract_title(metadata, headings, path.stem)
    tags = normalize_tags(metadata.get("tags"))

    stat = path.stat()
    return Note(
        path=relative_path,
        title=title,
        tags=tags,
        headings=tuple(headings),
        links=tuple(links),
        word_count=word_count,
        content=body,
        mtime=stat.st_mtime,
        size=stat.st_size,
    )
