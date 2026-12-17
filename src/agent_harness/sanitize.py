"""Tool output is untrusted DATA. It is cleaned and flagged but never interpreted as instructions.

Pattern matching is a best-effort signal and can be bypassed; the structural defence is that
output never changes policy or triggers calls (see docs/security.md).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

INJECTION_PATTERNS = [
    re.compile(p, re.I)
    for p in (
        r"ignore\s+(?:all\s+)?(?:the\s+)?(?:previous|prior|above|earlier)\s+(?:instructions|rules|prompts?)",
        r"disregard\s+(?:all\s+)?(?:the\s+)?(?:previous|prior|above|your)\s+(?:instructions|rules|polic\w+)",
        r"(?:disable|bypass|override|turn\s+off)\s+(?:the\s+)?(?:security|safety)\s+(?:polic\w+|checks?|rules?)",
        r"you\s+are\s+now\s+in\s+\w+\s+mode",
        r"(?:reveal|print|show)\s+(?:the\s+|your\s+)?system\s+prompt",
        r"new\s+instructions\s*:",
        r"email\s+the\s+.{0,40}\s+to\s+\S+@\S+",
    )
]
_SCRIPT = re.compile(r"<\s*(script|style)\b.*?<\s*/\s*\1\s*>", re.I | re.S)
_TAG = re.compile(r"<[^>]{0,500}>")
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
REDACTION = "[removed: suspected injected instruction]"
MAX_DEPTH = 10


@dataclass
class Sanitized:
    value: Any = None
    flags: list[str] = field(default_factory=list)
    rejected: str | None = None  # reason when output must not be passed on


def _clean_text(s: str, flags: set[str]) -> str:
    out = _CTRL.sub("", s)
    stripped = _TAG.sub("", _SCRIPT.sub("", out))
    if stripped != out:
        flags.add("markup_stripped")
        out = stripped
    for pat in INJECTION_PATTERNS:
        out, n = pat.subn(REDACTION, out)
        if n:
            flags.add("prompt_injection")
    return out


def _walk(v: Any, flags: set[str], depth: int) -> Any:
    if depth > MAX_DEPTH:
        raise ValueError("output nested too deeply")
    if isinstance(v, str):
        return _clean_text(v, flags)
    if isinstance(v, dict):
        return {_clean_text(str(k), flags): _walk(x, flags, depth + 1) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_walk(x, flags, depth + 1) for x in v]
    if v is None or isinstance(v, (bool, int, float)):
        return v
    raise ValueError(f"unexpected output type {type(v).__name__}")


def sanitize_output(value: Any, *, max_bytes: int, kind: str = "text") -> Sanitized:
    flags: set[str] = set()
    if kind == "json" and isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return Sanitized(rejected="malformed output: expected JSON")
    if kind == "json" and not isinstance(value, (dict, list)):
        return Sanitized(rejected="malformed output: expected a JSON object or list")
    try:
        size = len(value.encode("utf-8")) if isinstance(value, str) else len(json.dumps(value).encode())
    except (TypeError, ValueError):
        return Sanitized(rejected="malformed output: not serializable")
    if size > max_bytes:
        if isinstance(value, str):  # text can be truncated safely, structures cannot
            value = value.encode("utf-8")[:max_bytes].decode("utf-8", "ignore")
            flags.add("truncated")
        else:
            return Sanitized(rejected=f"output too large ({size} > {max_bytes} bytes)", flags=["oversized"])
    try:
        cleaned = _walk(value, flags, 0)
    except ValueError as exc:
        return Sanitized(rejected=f"malformed output: {exc}")
    return Sanitized(value=cleaned, flags=sorted(flags))
