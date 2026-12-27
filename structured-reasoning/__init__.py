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
from datetime import UTC, datetime
from pathlib import Path

import anthropic

from .redaction import redact

MODEL = os.environ.get("HERMES_REASONING_MODEL", "claude-sonnet-5-6")
MAX_TOKENS = 4096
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
               "End with one line in the form 'Confidence: high, medium or low - the one thing that would change it'."),
]

CONFIDENCE_PATTERN = re.compile(r"(?im)^\W*confidence\W+(high|medium|low)\b")

SCHEMA = {
    "name": "structured_reasoning",
    "description": (
        "Answer a hard analytical or technical question with a fixed five-step reasoning "
        "procedure. Returns JSON with status, run_id, answer and confidence (high, medium, low or "
        "unknown). Use for diagnoses, comparisons and plans, not for simple lookups."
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


class ReasoningError(Exception):
    """A failure whose message is safe to return to the caller."""


def _append_log(record: dict) -> None:
    directory = _log_dir()
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "runs.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def _step_text(name: str, response) -> str:
    if response.stop_reason != "end_turn":
        raise ReasoningError(f"step '{name}' did not finish (stop_reason: {response.stop_reason})")
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    if not text:
        raise ReasoningError(f"step '{name}' returned no text")
    return text


def _confidence(answer: str) -> str:
    matches = CONFIDENCE_PATTERN.findall(answer)
    return matches[-1].lower() if matches else "unknown"


async def _run_steps(question: str) -> list[dict]:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ReasoningError("ANTHROPIC_API_KEY is not set")
    client = anthropic.AsyncAnthropic(api_key=api_key, timeout=TIMEOUT_SECONDS)
    context = f"Question: {question}"
    steps: list[dict] = []
    for name, instruction in STEPS:
        response = await client.messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            system=f"You are one step in a structured reasoning procedure. Step: {name}. {instruction}",
            messages=[{"role": "user", "content": context}],
        )
        output = _step_text(name, response)
        steps.append({"step": name, "output": output})
        context += f"\n\n## {name}\n{output}"
    return steps


async def _handler(args, **kwargs):
    question = str(args.get("question", "")).strip()
    if not question:
        return json.dumps({"status": "failed", "error": "question is empty"})
    if len(question) > MAX_QUESTION_CHARS:
        return json.dumps({"status": "failed", "error": f"question is longer than {MAX_QUESTION_CHARS} characters"})

    run_id = uuid.uuid4().hex
    started = datetime.now(UTC).isoformat()
    try:
        steps = await _run_steps(question)
    except Exception as error:
        message = redact(str(error))
        await asyncio.to_thread(_append_log, {
            "run_id": run_id, "started": started, "model": MODEL,
            "question": redact(question), "status": "failed", "error": message,
        })
        reason = message if isinstance(error, ReasoningError) else "Reasoning failed; see the log."
        return json.dumps({"status": "failed", "run_id": run_id, "error": reason})

    answer = steps[-1]["output"]
    record = {
        "run_id": run_id,
        "started": started,
        "model": MODEL,
        "question": redact(question),
        "steps": [{"step": s["step"], "output": redact(s["output"])} for s in steps],
        "answer": redact(answer),
        "confidence": _confidence(answer),
        "status": "ok",
    }
    await asyncio.to_thread(_append_log, record)
    result = {key: record[key] for key in ("status", "run_id", "answer", "confidence")}
    return json.dumps(result, ensure_ascii=False)


def register(ctx):
    ctx.register_tool(
        name="structured_reasoning",
        toolset="structured_reasoning",
        is_async=True,
        schema=SCHEMA,
        handler=_handler,
    )
