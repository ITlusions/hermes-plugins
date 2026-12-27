"""Removes text that looks like a credential before it is written to a log.

This is a safety net based on known formats, not a guarantee: a secret in free text without a
recognisable prefix or label is not detected. decision-log and structured-reasoning are installed
separately, so both ship an identical copy of this file.
"""

import re

REPLACEMENT = "[REDACTED]"

_LABELS = (
    r"api[_-]?key|access[_-]?key|private[_-]?key|secret[_-]?key|client[_-]?secret"
    r"|authorization|password|passwd|credentials?|secret|token"
)

_WHOLE_MATCH = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.DOTALL),
    re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}"),
    re.compile(r"\bxox[a-z]-[A-Za-z0-9-]{10,}"),
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+"),
    re.compile(r"(?<=://)[^\s/:@]*:[^\s/@]+(?=@)"),
    # A digit is required so that prose such as "bearer authentication" is kept.
    re.compile(r"(?i)(?<=\bbearer )(?=\S*\d)[A-Za-z0-9._~+/=-]{8,}"),
]

_LABELLED_VALUE = re.compile(
    rf"(?i)((?:{_LABELS})\\*[\"']?\s*[:=]\s*)"
    r"(?:\"[^\"\n]*\"|'[^'\n]*'|(?:(?:bearer|basic|token)\s+)?\S+?(?=[`.,;)]*(?:\s|\Z)))"
)


def redact(text: str) -> str:
    """Return *text* with credentials replaced; labels such as ``password=`` are kept."""
    for pattern in _WHOLE_MATCH:
        text = pattern.sub(REPLACEMENT, text)
    return _LABELLED_VALUE.sub(rf"\1{REPLACEMENT}", text)
