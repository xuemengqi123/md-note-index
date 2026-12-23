class MdNoteIndexError(Exception):
    """Base class for md-note-index errors."""


class FrontMatterError(MdNoteIndexError):
    """Raised when YAML front matter is invalid."""


class IndexNotFoundError(MdNoteIndexError):
    """Raised when the index database does not exist."""


class NoteNotFoundError(MdNoteIndexError):
    """Raised when a note cannot be found."""


class AmbiguousNoteError(MdNoteIndexError):
    """Raised when a note identifier matches more than one note."""

    def __init__(self, identifier: str, candidates: list[str]) -> None:
        self.identifier = identifier
        self.candidates = candidates
        joined = ", ".join(candidates)
        super().__init__(f"Note '{identifier}' matches multiple notes: {joined}")
