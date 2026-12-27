import asyncio
import json

import pytest

RUN = "a" * 32
FAILED_RUN = "b" * 32


@pytest.fixture(autouse=True)
def runs(log_dir):
    path = log_dir / "runs.jsonl"
    path.write_text(
        json.dumps({"run_id": FAILED_RUN, "status": "failed"}) + "\n"
        + "{broken\n"
        + "[]\n"
        + json.dumps({"run_id": RUN, "status": "ok"}) + "\n",
        encoding="utf-8",
    )
    return path


def record(plugin, **args):
    return json.loads(asyncio.run(plugin._handler({"run_id": RUN, "decision": "Go", **args})))


def test_decision_is_linked_to_the_run_despite_corrupt_lines(decisions, read_log):
    assert record(decisions, rationale="Cheapest")["status"] == "ok"
    (entry,) = read_log("decisions.jsonl")
    assert (entry["run_id"], entry["decision"], entry["rationale"]) == (RUN, "Go", "Cheapest")


def test_secrets_are_not_logged(decisions, log_dir):
    record(decisions, decision="Use password=hunter2", rationale="token: hunter2")
    assert "hunter2" not in (log_dir / "decisions.jsonl").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("args", "message"),
    [
        ({"run_id": FAILED_RUN}, "failed"),
        ({"run_id": "c" * 32}, "no structured_reasoning run"),
        ({"run_id": "../runs"}, "32-character"),
        ({"decision": " "}, "empty"),
        ({"decision": "x" * 2001}, "2000"),
        ({"rationale": "x" * 2001}, "2000"),
    ],
)
def test_invalid_decision_is_rejected_and_not_logged(decisions, read_log, args, message):
    result = record(decisions, **args)
    assert result["status"] == "failed"
    assert message in result["error"]
    assert read_log("decisions.jsonl") == []


def test_missing_run_log_is_reported(decisions, runs):
    runs.unlink()
    assert "no structured_reasoning run" in record(decisions)["error"]
