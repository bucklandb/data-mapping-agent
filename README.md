# data-mapping-agent

`data-mapping-agent` is a defensive, reproducible CLI for mapping source CSV columns to a target schema/ontology term list. It combines deterministic candidate ranking with a constrained LLM decision step, then validates and reports results with strict error handling.

## Quickstart

```bash
python -m pip install -e .
dma profile --source examples/source.csv --out profile.json
dma candidates --source examples/source.csv --targets examples/target_terms.csv --out candidates.json
dma map --source examples/source.csv --targets examples/target_terms.csv --out mapping.json --report report.md --llm off
```

## LLM Configuration

OpenAI-compatible environment variables:

- `OPENAI_API_KEY` (required unless `--llm off`)
- `OPENAI_BASE_URL` (optional, default `https://api.openai.com/v1`)
- `OPENAI_MODEL` (optional, default `gpt-4o-mini`)

## Development Setup

```bash
python -m venv .venv
source .venv/bin/activate
# Windows: .venv\\Scripts\\activate
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

## CLI Overview

- `dma profile --source <csv> --out <profile.json>`
  - Infer type, null %, unique %, sample values.
- `dma candidates --source <csv> --targets <target_terms.csv> --out <candidates.json> [--max-candidates N]`
  - Deterministic top-N candidates per column (label+synonyms + type boost).
- `dma map --source <csv> --targets <target_terms.csv> --out <mapping.json> --report <report.md>`
  - For each column, choose best candidate (LLM or deterministic), validate, and emit report.

## Approach

1. **Deterministic candidates**: string similarity on label/synonyms + optional type-aware boost.
2. **Constrained LLM selection**: prompt provides column name, inferred type, samples, and candidate list.
3. **Strict validation**: Pydantic schema ensures mapping correctness, no silent errors.

## Debug Artifacts

Use `--debug-dir <path>` to persist:

- `profile.json`
- `candidates.json`
- `raw_llm_response.txt` (with status codes if LLM fails)
- `mapping.json`

## Troubleshooting

- **Exit code 2**: input/config error (bad CSV, missing headers, invalid target terms, unwritable output).
- **Exit code 3**: LLM failure (missing API key, invalid response twice, non-200).
- **Exit code 4**: internal error.

Tips:
- Run with `--verbose` to show stack traces.
- Use `--debug-dir` to capture intermediate artifacts.

## License

Apache-2.0. See [LICENSE](LICENSE).