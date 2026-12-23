from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .database import NoteIndex
from .models import LinkKind, LinkRow
from .parser import slugify_heading


@dataclass(frozen=True)
class LinkIssue:
    source_path: str
    line: int
    raw_target: str
    reason: str
    kind: LinkKind


@dataclass(frozen=True)
class CheckReport:
    checked: int
    local: int
    external: int
    issues: tuple[LinkIssue, ...]


def _issue(link: LinkRow, reason: str) -> LinkIssue:
    return LinkIssue(
        source_path=link.source_path,
        line=link.line,
        raw_target=link.raw,
        reason=reason,
        kind=link.kind,
    )


def check_links(index: NoteIndex, root: Path) -> CheckReport:
    """Check all local links and Markdown heading anchors."""
    if not root.exists():
        raise FileNotFoundError(f"Notes root does not exist: {root}")
    if not root.is_dir():
        raise NotADirectoryError(f"Notes root is not a directory: {root}")

    resolved_root = root.resolve()
    local_count = 0
    external_count = 0
    issues: list[LinkIssue] = []

    for link in index.all_links():
        if link.is_external:
            external_count += 1
            continue

        local_count += 1
        if link.target_path is None:
            issues.append(_issue(link, "local link has no target"))
            continue

        candidate = resolved_root / link.target_path
        try:
            candidate_resolved = candidate.resolve()
        except OSError as exc:
            issues.append(_issue(link, f"invalid target path: {exc}"))
            continue

        if not candidate_resolved.is_relative_to(resolved_root):
            issues.append(_issue(link, "target is outside notes root"))
            continue

        if not candidate.exists():
            issues.append(_issue(link, "target does not exist"))
            continue

        if candidate.is_dir():
            continue

        if link.fragment and candidate.suffix.lower() == ".md":
            slugs = index.heading_slugs(link.target_path)
            if slugs is None:
                continue

            normalized_fragment = slugify_heading(link.fragment)
            if normalized_fragment not in {slug.lower() for slug in slugs}:
                issues.append(_issue(link, "heading anchor not found"))

    issues.sort(key=lambda issue: (issue.source_path, issue.line, issue.raw_target))
    return CheckReport(
        checked=local_count + external_count,
        local=local_count,
        external=external_count,
        issues=tuple(issues),
    )
