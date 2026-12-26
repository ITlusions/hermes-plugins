# hermes-plugins

Hermes Agent plugins from ITlusions.

| Plugin | Tool | What it does |
| --- | --- | --- |
| `structured-reasoning` | `structured_reasoning` | Answers a question with a fixed five-step procedure (restate, breakdown, draft, check, answer) and logs each run to `runs.jsonl`. |
| `decision-log` | `record_decision` | Records the decision taken after a run, linked by `run_id`, in `decisions.jsonl`. |

## Install

```powershell
hermes plugins install ITlusions/hermes-plugins
```

The plugins live in subfolders, so install each one from its folder with
`hermes plugins install` pointed at a local clone, or copy the folder into `%LOCALAPPDATA%\hermes\plugins\`.

`structured-reasoning` needs `ANTHROPIC_API_KEY` in the environment. Logs go to
`%LOCALAPPDATA%\hermes\reasoning-log\` unless `HERMES_REASONING_LOG_DIR` is set.

## Status

- `hermes plugins validate` passes for both plugins.
- Redaction and the decision log are tested offline.
- The live model calls are not tested yet.
