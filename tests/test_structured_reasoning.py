import asyncio
import json

import pytest

OK = [("step", "end_turn")] * 4


def ask(plugin, question="Why is the pod restarting?"):
    return json.loads(asyncio.run(plugin._handler({"question": question})))


def test_run_returns_the_documented_fields_and_is_logged(reasoning, fake_model, read_log):
    fake = fake_model(*OK, ("It is out of memory.\nConfidence: high - a heap dump", "end_turn"))
    result = ask(reasoning)
    assert result["status"] == "ok"
    assert result["confidence"] == "high"
    assert result["answer"].startswith("It is out of memory.")
    assert len(fake.requests) == 5
    (record,) = read_log("runs.jsonl")
    assert record["run_id"] == result["run_id"]
    assert record["confidence"] == "high"
    assert [step["step"] for step in record["steps"]] == [
        "restate", "breakdown", "draft", "check", "answer",
    ]


def test_each_step_sees_the_earlier_steps(reasoning, fake_model):
    fake = fake_model(("first-output", "end_turn"), *OK)
    ask(reasoning)
    assert "first-output" in fake.requests[1]["messages"][0]["content"]


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("Confidence: high", "high"),
        ("**Confidence:** Medium, new metrics would change it", "medium"),
        ("**Confidence: low**", "low"),
        ("Confidence: high in theory\nConfidence: low", "low"),
        ("I am sure.", "unknown"),
    ],
)
def test_confidence_comes_from_the_last_confidence_line(reasoning, fake_model, line, expected):
    fake_model(*OK, (f"Answer.\n{line}", "end_turn"))
    assert ask(reasoning)["confidence"] == expected


@pytest.mark.parametrize("stop_reason", ["max_tokens", "refusal"])
def test_unfinished_step_fails_the_run(reasoning, fake_model, read_log, stop_reason):
    fake = fake_model(("half an ans", stop_reason), *OK)
    result = ask(reasoning)
    assert result["status"] == "failed"
    assert "restate" in result["error"] and stop_reason in result["error"]
    assert len(fake.requests) == 1
    assert read_log("runs.jsonl")[0]["status"] == "failed"


def test_empty_step_fails_the_run(reasoning, fake_model):
    fake_model(("  ", "end_turn"), *OK)
    assert ask(reasoning)["status"] == "failed"


def test_missing_key_is_named_in_the_error(reasoning, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    result = ask(reasoning)
    assert result["status"] == "failed"
    assert "ANTHROPIC_API_KEY" in result["error"]


def test_api_error_is_logged_redacted_and_not_returned(reasoning, fake_model, read_log):
    fake_model(RuntimeError("rejected key sk-ant-" + "a1" * 12))
    result = ask(reasoning)
    assert "rejected" not in result["error"]
    assert read_log("runs.jsonl")[0]["error"] == "rejected key [REDACTED]"


def test_secrets_in_question_and_output_are_not_logged(reasoning, fake_model, log_dir):
    fake_model(*[("password=hunter2", "end_turn")] * 5)
    ask(reasoning, "Why does password=hunter2 fail?")
    assert "hunter2" not in (log_dir / "runs.jsonl").read_text(encoding="utf-8")


@pytest.mark.parametrize("question", ["", "   ", "x" * 4001])
def test_invalid_question_makes_no_model_call(reasoning, fake_model, question):
    fake = fake_model()
    assert ask(reasoning, question)["status"] == "failed"
    assert fake.requests == []
