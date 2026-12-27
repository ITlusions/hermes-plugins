from pathlib import Path

import pytest
from conftest import ROOT

SECRETS = {
    "anthropic key": ("sk-ant-" + "a1" * 12, "a1a1"),
    "openai key": ("sk-proj-" + "b2" * 12, "b2b2"),
    "github token": ("ghp_" + "c3" * 18, "c3c3"),
    "github fine-grained token": ("github_pat_" + "d4" * 20, "d4d4"),
    "gitlab token": ("glpat-" + "e5" * 10, "e5e5"),
    "slack token": ("xoxb-" + "123456-" * 3 + "abc", "123456"),
    "aws key id": ("AKIA" + "Z" * 16, "ZZZZ"),
    "aws secret": ("AWS_SECRET_ACCESS_KEY=" + "f6/" * 10, "f6/"),
    "jwt": ("eyJhbGciOi.eyJzdWIiOi.c2lnbmF0dXJl", "c2lnbmF0dXJl"),
    "authorization header": ("Authorization: Bearer abc.def.ghi", "abc.def"),
    "basic auth header": ("authorization: Basic dXNlcjpwYXNz", "dXNlcjpwYXNz"),
    "bare bearer": ("curl with bearer abcdef123456", "abcdef123456"),
    "bearer as token value": ("token: Bearer abc.def", "abc.def"),
    "assignment": ("password=hunter2", "hunter2"),
    "json": ('{"password": "hunter2 with spaces"}', "hunter2"),
    "escaped json": (r'{\"api_key\": \"hunter2\"}', "hunter2"),
    "yaml": ("client_secret: 'hunter2'", "hunter2"),
    "url credentials": ("postgres://admin:hunter2@db/app", "hunter2"),
    "private key": (
        "-----BEGIN RSA PRIVATE KEY-----\nMIIabc\nxyz\n-----END RSA PRIVATE KEY-----",
        "MIIabc",
    ),
    "cut-off private key": ("-----BEGIN PRIVATE KEY-----\nMIIabc\nxyz", "MIIabc"),
}

HARMLESS = [
    "Set max_tokens: 1024 and retry.",
    "Use bearer authentication for the API.",
    "Rotate the password every quarter.",
    "See https://example.com:8443/path for details.",
    "The risk-assessment-for-production-workloads document",
]


@pytest.fixture(params=["reasoning", "decisions"])
def redact(request):
    return request.getfixturevalue(request.param).redact


@pytest.mark.parametrize("name", SECRETS)
def test_secret_is_removed_and_surrounding_text_is_kept(redact, name):
    text, secret = SECRETS[name]
    result = redact(f"before {text}\nafter" if "cut-off" not in name else f"before {text}")
    assert secret not in result
    assert "[REDACTED]" in result
    assert result.startswith("before ")
    if "cut-off" not in name:
        assert result.endswith("\nafter")


@pytest.mark.parametrize("text", HARMLESS)
def test_harmless_text_is_unchanged(redact, text):
    assert redact(text) == text


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Move `password=hunter2` out.", "Move `password=[REDACTED]` out."),
        ("It has password=hunter2. Why?", "It has password=[REDACTED]. Why?"),
        ("password=[REDACTED]", "password=[REDACTED]"),
    ],
)
def test_punctuation_after_a_value_is_kept(redact, text, expected):
    assert redact(text) == expected


def test_both_plugins_ship_the_same_redaction():
    first, second = (
        Path(ROOT, plugin, "redaction.py").read_text(encoding="utf-8")
        for plugin in ("structured-reasoning", "decision-log")
    )
    assert first == second
