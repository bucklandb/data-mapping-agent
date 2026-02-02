# Contributing

Thanks for helping improve `data-mapping-agent`!

## Development Setup

```bash
python -m venv .venv
source .venv/bin/activate
# Windows: .venv\\Scripts\\activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

## Quality Checks

```bash
ruff check .
ruff format .
mypy src
pytest
```

## Pull Requests

- Keep changes focused and well-tested.
- Add/update tests for new behavior.
- Update docs if CLI behavior changes.