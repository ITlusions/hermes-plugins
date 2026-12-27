"""Decision log plugin.

Appends the decision a person took after a structured-reasoning run to decisions.jsonl.
Each decision must reference an existing run_id in runs.jsonl, which the structured-reasoning
plugin writes. The log directory matches that plugin's (HERMES_REASONING_LOG_DIR or
%LOCALAPPDATA%\\hermes\\reasoning-log). Credentials are redacted before anything is written.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path

from .redaction import redact

MAX_DECISION_CHARS = 2000
RUN_ID_PATTERN = re.compile(r"^[0-9a-f]{32}$")

SCHEMA = {
    "name": "record_decision",
    "description": (
        "Record the decision taken for a structured_reasoning run. Only call this when the user "
        "states the decision explicitly. Requires the run_id of a structured_reasoning run with "
        "status ok."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "run_id": {"type": "string", "description": "run_id from structured_reasoning."},
            "decision": {"type": "string", "description": "The decision, in the user's words."},
            "rationale": {"type": "string", "description": "Why it was decided, if the user said."},
        },
        "required": ["run_id", "decision"],
        "additionalProperties": False,
    },
}


def _log_dir() -> Path:
    configured = os.environ.get("HERMES_REASONING_LOG_DIR")
    if configured:
        return Path(configured)
    base = os.environ.get("LOCALAPPDATA", str(Path.home()))
    return Path(base) / "hermes" / "reasoning-log"


def _find_run_status(run_id: str) -> str | None:
    """Return the logged status of *run_id*, or None if it is not in the log. Unreadable lines are skipped."""
    runs = _log_dir() / "runs.jsonl"
    if not runs.exists():
        return None
    with runs.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                run = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(run, dict) and run.get("run_id") == run_id:
                return str(run.get("status"))
    return None


def _append_decision(record: dict) -> None:
    directory = _log_dir()
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "decisions.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _failed(error: str) -> str:
    return json.dumps({"status": "failed", "error": error})


async def _handler(args, **kwargs):
    run_id = str(args.get("run_id", "")).strip()
    decision = str(args.get("decision", "")).strip()
    rationale = str(args.get("rationale", "") or "").strip()

    if not RUN_ID_PATTERN.match(run_id):
        return _failed("run_id must be the 32-character hex value from structured_reasoning")
    if not decision:
        return _failed("decision is empty")
    if len(decision) > MAX_DECISION_CHARS or len(rationale) > MAX_DECISION_CHARS:
        return _failed(f"decision and rationale are limited to {MAX_DECISION_CHARS} characters")

    run_status = await asyncio.to_thread(_find_run_status, run_id)
    if run_status is None:
        return _failed("no structured_reasoning run has this run_id")
    if run_status != "ok":
        return _failed("this structured_reasoning run failed, so it has no answer to decide on")

    record = {
        "run_id": run_id,
        "recorded": datetime.now(UTC).isoformat(),
        "decision": redact(decision),
        "rationale": redact(rationale),
    }
    await asyncio.to_thread(_append_decision, record)
    return json.dumps({"status": "ok", "run_id": run_id})


def register(ctx):
    ctx.register_tool(
        name="record_decision",
        toolset="decision_log",
        is_async=True,
        schema=SCHEMA,
        handler=_handler,
    )
