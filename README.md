# hermes-plugins

Hermes Agent plugins from ITlusions.

| Plugin | Tool | What it does |
| --- | --- | --- |
| `structured-reasoning` | `structured_reasoning` | Answers a question with a fixed five-step procedure (restate, breakdown, draft, check, answer) and logs each run to `runs.jsonl`. |
| `decision-log` | `record_decision` | Records the decision taken after a successful run, linked by `run_id`, in `decisions.jsonl`. |

## Install

```bash
hermes plugins install ITlusions/hermes-plugins/structured-reasoning --enable
hermes plugins install ITlusions/hermes-plugins/decision-log --enable
```

`decision-log` only accepts a `run_id` that `structured-reasoning` has logged, so install both.

## Configuration

| Variable | Used by | Default |
| --- | --- | --- |
| `ANTHROPIC_API_KEY` | `structured-reasoning` | Required |
| `HERMES_REASONING_MODEL` | `structured-reasoning` | `claude-sonnet-5-6` |
| `HERMES_REASONING_LOG_DIR` | both | `%LOCALAPPDATA%\hermes\reasoning-log`, or `~/hermes/reasoning-log` if `LOCALAPPDATA` is not set |

Each run makes five model calls, billed to the API key.

## Results

`structured_reasoning` returns `status`, `run_id`, `answer` and `confidence` (`high`, `medium`, `low`, or
`unknown` if the model gave none). A step that is cut off, refused or empty fails the whole run, and the run is
logged with status `failed`. `record_decision` rejects failed and unknown runs.

## Secrets

Known credential formats (API keys, GitHub, GitLab, Slack and AWS tokens, JWTs, private keys, URL credentials) and
labelled values such as `password=...` are replaced with `[REDACTED]` in both logs and in the returned answer.
This is a safety net, not a guarantee: a secret in free text without a known prefix or label is not detected.
The question itself is sent to the Anthropic API unredacted.

## Development

```bash
uvx ruff check .
uv run --no-project --with pytest --with "anthropic>=0.125,<3" pytest
hermes plugins validate ./structured-reasoning
hermes plugins validate ./decision-log
```

The tests use a fake model client and need no API key. `redaction.py` exists in both plugins because they are
installed separately; a test fails if the copies differ.
