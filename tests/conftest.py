"""Loads the plugin folders the way Hermes does: as packages whose folder name may contain a dash."""

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load_plugin(folder: str):
    name = "plugin_" + folder.replace("-", "_")
    path = ROOT / folder
    spec = importlib.util.spec_from_file_location(
        name, path / "__init__.py", submodule_search_locations=[str(path)]
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def log_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_REASONING_LOG_DIR", str(tmp_path))
    return tmp_path


@pytest.fixture
def reasoning(log_dir, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    return load_plugin("structured-reasoning")


@pytest.fixture
def decisions(log_dir):
    return load_plugin("decision-log")


@pytest.fixture
def read_log(log_dir):
    def read(name):
        path = log_dir / name
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    return read


class FakeAnthropic:
    """Returns the queued (text, stop_reason) replies and keeps the requests it received."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, **kwargs):
        return SimpleNamespace(messages=SimpleNamespace(create=self._create))

    async def _create(self, **kwargs):
        self.requests.append(kwargs)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        text, stop_reason = reply
        return SimpleNamespace(
            content=[
                SimpleNamespace(type="thinking", thinking="hidden"),
                SimpleNamespace(type="text", text=text),
            ],
            stop_reason=stop_reason,
        )


@pytest.fixture
def fake_model(reasoning, monkeypatch):
    def install(*replies):
        fake = FakeAnthropic(replies)
        monkeypatch.setattr(reasoning.anthropic, "AsyncAnthropic", fake)
        return fake

    return install
