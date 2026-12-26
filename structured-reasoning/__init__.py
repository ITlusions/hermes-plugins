"""Structured reasoning plugin.

Runs a fixed five-step procedure (restate, breakdown, draft, check, answer) as separate
model calls and returns the answer as JSON. Each run is appended to a JSON Lines log so the
question, the steps, and the final answer can be reviewed later.

The Anthropic API key is read from ANTHROPIC_API_KEY. The log directory defaults to
%LOCALAPPDATA%\\hermes\\reasoning-log and can be changed with HERMES_REASONING_LOG_DIR.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import anthropic

MODEL = os.environ.get("HERMES_REASONING_MODEL", "claude-sonnet-5-6")
MAX_TOKENS = 1024
TIMEOUT_SECONDS = 120.0
MAX_QUESTION_CHARS = 4000

STEPS = [
    ("restate", "Restate the question in one sentence. List known facts and unknowns. "
                "If a missing fact changes the answer, say so."),
    ("breakdown", "Split the problem into at most five steps. Write each step in short lines."),
    ("draft", "Write a candidate answer based on the steps below."),
    ("check", "Check the draft against the question. Mark assumptions. Name one "
              "counter-argument or failure case and say whether it changes the answer."),
    ("answer", "Give the final answer in two or three sentences, then the key steps briefly. "
               "End with a confidence line: high, medium or low, and the one thing that would change it."),
]

# Patterns that look like credentials. Matches are replaced before anything is written to the log.
SECRET_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{10,}"),
    re.compile(r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*\S+"),
]

SCHEMA = {
    "name": "structured_reasoning",
    "description": (
        "Answer a hard analytical or technical question with a fixed five-step reasoning "
        "procedure. Returns JSON with run_id, answer and confidence. Use for diagnoses, "
        "comparisons and plans, not for simple lookups."
    ),
    "parameters": {
        "type": "object",
        "properties": {
            "question": {"type": "string", "description": "The question to reason about."},
        },
        "required": ["question"],
        "additionalProperties": False,
    },
}


def _log_dir() -> Path:
    configured = os.environ.get("HERMES_REASONING_LOG_DIR")
    if configured:
        return Path(configured)
    base = os.environ.get("LOCALAPPDATA", str(Path.home()))
    return Path(base) / "hermes" / "reasoning-log"


def redact(text: str) -> str:
    for pattern in SECRET_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


def _append_log(record: dict) -> None:
    directory = _log_dir()
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "runs.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


async def _run_steps(question: str) -> tuple[dict, list[dict]]:
    client = anthropic.AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=TIMEOUT_SECONDS)
    context = f"Question: {question}"
    steps: list[dict] = []
    output = ""
    for name, instruction in STEPS:
        response = await client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=f"You are one step in a structured reasoning procedure. Step: {name}. {instruction}",
            messages=[{"role": "user", "content": context}],
        )
        output = response.content[0].text
        steps.append({"step": name, "output": output})
        context += f"\n\n## {name}\n{output}"
    return {"answer": output}, steps


async def _handler(args, **kwargs):
    question = str(args.get("question", "")).strip()
    if not question:
        return json.dumps({"status": "failed", "error": "question is empty"})
    if len(question) > MAX_QUESTION_CHARS:
        return json.dumps({"status": "failed", "error": f"question is longer than {MAX_QUESTION_CHARS} characters"})

    run_id = uuid.uuid4().hex
    started = datetime.now(timezone.utc).isoformat()
    try:
        final, steps = await _run_steps(question)
    except Exception as error:  # the model call failed; keep the reason, not the key
        message = redact(str(error))
        await asyncio.to_thread(_append_log, {
            "run_id": run_id, "started": started, "model": MODEL,
            "question": redact(question), "status": "failed", "error": message,
        })
        return json.dumps({"status": "failed", "run_id": run_id, "error": "Reasoning failed; see the log."})

    record = {
        "run_id": run_id,
        "started": started,
        "model": MODEL,
        "question": redact(question),
        "steps": [{"step": s["step"], "output": redact(s["output"])} for s in steps],
        "answer": redact(final["answer"]),
        "status": "ok",
    }
    await asyncio.to_thread(_append_log, record)
    return json.dumps({"status": "ok", "run_id": run_id, "answer": record["answer"]}, ensure_ascii=False)


def register(ctx):
    ctx.register_tool(
        name="structured_reasoning",
        toolset="structured_reasoning",
        is_async=True,
        schema=SCHEMA,
        handler=_handler,
    )
