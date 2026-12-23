from pathlib import Path

import pytest

from md_note_index.errors import FrontMatterError
from md_note_index.parser import (
    count_words,
    normalize_tags,
    parse_note,
    resolve_link,
    slugify_heading,
    split_front_matter,
)


def test_split_front_matter_extracts_metadata() -> None:
    text = "---\ntitle: My Note\ntags: [python, cli]\n---\n# Body\n"

    metadata, body = split_front_matter(text)

    assert metadata == {"title": "My Note", "tags": ["python", "cli"]}
    assert body == "# Body\n"


def test_split_front_matter_without_front_matter() -> None:
    text = "# Title\n\nBody\n"

    metadata, body = split_front_matter(text)

    assert metadata == {}
    assert body == text


def test_split_front_matter_handles_empty_block() -> None:
    metadata, body = split_front_matter("---\n---\nBody\n")

    assert metadata == {}
    assert body == "Body\n"


def test_split_front_matter_strips_bom() -> None:
    metadata, body = split_front_matter("\ufeff---\ntitle: Note\n---\nBody\n")

    assert metadata == {"title": "Note"}
    assert body == "Body\n"


def test_split_front_matter_rejects_invalid_yaml() -> None:
    with pytest.raises(FrontMatterError, match="Invalid YAML"):
        split_front_matter("---\ntitle: [\n---\nBody\n")


def test_split_front_matter_rejects_unclosed_block() -> None:
    with pytest.raises(FrontMatterError, match="Unclosed"):
        split_front_matter("---\ntitle: Note\nBody\n")


def test_split_front_matter_requires_mapping() -> None:
    with pytest.raises(FrontMatterError, match="mapping"):
        split_front_matter("---\n- one\n- two\n---\nBody\n")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, ()),
        ("python, cli", ("python", "cli")),
        (["#python", "cli", "python"], ("python", "cli")),
        (123, ()),
    ],
)
def test_normalize_tags(value: object, expected: tuple[str, ...]) -> None:
    assert normalize_tags(value) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hello World!", "hello-world"),
        ("A -- B", "a-b"),
        ("Python 与 SQLite", "python-与-sqlite"),
        ("", "section"),
        ("!!!", "section"),
    ],
)
def test_slugify_heading(text: str, expected: str) -> None:
    assert slugify_heading(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Hello world", 2),
        ("你好 world", 3),
        ("foo_bar 123", 2),
        ("", 0),
    ],
)
def test_count_words(text: str, expected: int) -> None:
    assert count_words(text) == expected


@pytest.mark.parametrize(
    ("source", "raw", "expected"),
    [
        ("notes/current.md", "other.md", ("notes/other.md", None, False)),
        ("notes/current.md", "/docs/index.md", ("docs/index.md", None, False)),
        ("notes/current.md", "../other.md", ("other.md", None, False)),
        ("notes/current.md", "#section", ("notes/current.md", "section", False)),
        ("notes/current.md", "https://example.com", (None, None, True)),
        ("notes/current.md", "mailto:a@example.com", (None, None, True)),
        ("notes/current.md", "my%20note.md", ("notes/my note.md", None, False)),
        ("notes/current.md", "sub\\note.md", ("notes/sub/note.md", None, False)),
        ("notes/current.md", "../../outside.md", ("../outside.md", None, False)),
    ],
)
def test_resolve_link(
    source: str,
    raw: str,
    expected: tuple[str | None, str | None, bool],
) -> None:
    assert resolve_link(source, raw) == expected


def test_parse_note_extracts_metadata_headings_and_links(tmp_path: Path) -> None:
    note_path = tmp_path / "notes" / "current.md"
    note_path.parent.mkdir(parents=True)
    note_path.write_text(
        "---\n"
        "title: Front Matter Title\n"
        "tags: python, cli\n"
        "---\n"
        "# Heading One\n"
        "\n"
        "## Section\n"
        "## Section\n"
        "\n"
        "A [relative](other.md) link, a [root](/docs/index.md) link, "
        "an [external](https://example.com) link, "
        "a [mail](mailto:a@example.com) link, "
        "a [space](my%20note.md) link, and an [anchor](#section).\n"
        "\n"
        "![image](images/pic.png)\n"
        "\n"
        "[reference][ref]\n"
        "\n"
        "[ref]: ref-target.md\n"
        "\n"
        "```\n"
        "[not a link](ignored.md)\n"
        "```\n",
        encoding="utf-8",
    )

    note = parse_note(note_path, tmp_path)

    assert note.path == "notes/current.md"
    assert note.title == "Front Matter Title"
    assert note.tags == ("python", "cli")
    assert [heading.text for heading in note.headings] == [
        "Heading One",
        "Section",
        "Section",
    ]
    assert [heading.slug for heading in note.headings] == [
        "heading-one",
        "section",
        "section-1",
    ]
    assert [heading.level for heading in note.headings] == [1, 2, 2]

    by_raw = {link.raw: link for link in note.links}
    assert by_raw["other.md"].target_path == "notes/other.md"
    assert by_raw["/docs/index.md"].target_path == "docs/index.md"
    assert by_raw["https://example.com"].is_external is True
    assert by_raw["https://example.com"].target_path is None
    assert by_raw["mailto:a@example.com"].is_external is True
    assert by_raw["my%20note.md"].target_path == "notes/my note.md"
    assert by_raw["#section"].target_path == "notes/current.md"
    assert by_raw["#section"].fragment == "section"
    assert by_raw["images/pic.png"].target_path == "notes/images/pic.png"
    assert by_raw["images/pic.png"].kind == "image"
    assert by_raw["ref-target.md"].target_path == "notes/ref-target.md"
    assert "ignored.md" not in by_raw
    assert note.content.startswith("# Heading One")
    assert "title: Front Matter Title" not in note.content


def test_parse_note_counts_prose_words_and_skips_code_blocks(tmp_path: Path) -> None:
    note_path = tmp_path / "note.md"
    note_path.write_text(
        "---\ntitle: Test\n---\n# Title\n\nHello world 你好.\n\n"
        "```\nignored words here\n```\n",
        encoding="utf-8",
    )

    note = parse_note(note_path, tmp_path)

    assert note.title == "Test"
    assert note.word_count == 5


def test_parse_note_records_link_and_heading_lines(tmp_path: Path) -> None:
    note_path = tmp_path / "note.md"
    note_path.write_text("# Title\n\n[link](other.md)\n", encoding="utf-8")

    note = parse_note(note_path, tmp_path)

    assert note.headings[0].line == 1
    assert note.links[0].line == 3


def test_parse_note_line_numbers_include_front_matter(tmp_path: Path) -> None:
    note_path = tmp_path / "note.md"
    note_path.write_text(
        "---\ntitle: Test\n---\n# Heading\n\n[link](other.md)\n",
        encoding="utf-8",
    )

    note = parse_note(note_path, tmp_path)

    assert note.headings[0].line == 4
    assert note.links[0].line == 6


def test_parse_note_heading_text_strips_inline_markup(tmp_path: Path) -> None:
    note_path = tmp_path / "note.md"
    note_path.write_text("# **Bold** and `code` heading\n", encoding="utf-8")

    note = parse_note(note_path, tmp_path)

    assert note.headings[0].text == "Bold and code heading"
    assert note.headings[0].slug == "bold-and-code-heading"


def test_parse_note_title_falls_back_to_first_h1(tmp_path: Path) -> None:
    note_path = tmp_path / "note.md"
    note_path.write_text("## Not H1\n\n# Main Heading\n", encoding="utf-8")

    note = parse_note(note_path, tmp_path)

    assert note.title == "Main Heading"


def test_parse_note_title_falls_back_to_filename(tmp_path: Path) -> None:
    note_path = tmp_path / "my-note.md"
    note_path.write_text("No heading here.\n", encoding="utf-8")

    note = parse_note(note_path, tmp_path)

    assert note.title == "my-note"


def test_parse_note_empty_front_matter_title_uses_h1(tmp_path: Path) -> None:
    note_path = tmp_path / "note.md"
    note_path.write_text("---\ntitle:\n---\n# Heading\n", encoding="utf-8")

    note = parse_note(note_path, tmp_path)

    assert note.title == "Heading"


def test_parse_note_invalid_front_matter_raises(tmp_path: Path) -> None:
    note_path = tmp_path / "bad.md"
    note_path.write_text("---\ntitle: [\n---\n# Bad\n", encoding="utf-8")

    with pytest.raises(FrontMatterError):
        parse_note(note_path, tmp_path)


def test_parse_note_invalid_utf8_raises(tmp_path: Path) -> None:
    note_path = tmp_path / "bad.md"
    note_path.write_bytes(b"\xff\xfe")

    with pytest.raises(UnicodeDecodeError):
        parse_note(note_path, tmp_path)
