# Contributing

Thanks for considering a contribution to `md-note-index`.

## Development setup

- Python 3.12 or newer
- uv

```bash
uv sync
```

## Checks

Run the tests and quality checks before opening a pull request:

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run pre-commit run --all-files
```

## Guidelines

- Add or update tests for behavior changes.
- Keep public functions and methods type-annotated.
- Keep lines at 88 characters and follow the Ruff configuration.
- Update the README and CHANGELOG for user-visible changes.
- Do not commit `.venv`, generated databases, caches, or secrets.

## Reporting issues

Please include the command you ran, what you expected, what actually happened,
and your Python version.

## Commit messages

Use a short imperative summary, for example:

```text
feat: add tag filtering
fix: handle encoded local links
docs: clarify anchor checking
```
