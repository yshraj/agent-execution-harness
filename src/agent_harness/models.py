"""Typed request, result and audit models (Pydantic validates data only)."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Status(str, Enum):
    OK = "ok"  # allowed and the tool ran
    DENIED = "denied"  # blocked by the harness; the tool was NOT invoked
    ERROR = "error"  # allowed, but the tool failed or its output was rejected
    TIMEOUT = "timeout"  # allowed, but the tool exceeded the time limit


class Stage(str, Enum):
    VALIDATION = "validation"
    IDENTITY = "identity"
    LOCKOUT = "lockout"
    PERMISSION = "permission"
    ARGUMENT_POLICY = "argument_policy"
    EXECUTION = "execution"
    OUTPUT = "output"
    INTERNAL = "internal"


class ToolRequest(BaseModel):
    """Normalized request at the harness boundary."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    agent_id: str = Field(min_length=1, max_length=128)
    tool: str = Field(min_length=1, max_length=64)
    args: dict[str, Any] = Field(default_factory=dict)


class ExecutionResult(BaseModel):
    """What every `Harness.execute` call returns. The harness never raises."""

    request_id: str
    agent_id: str
    tool: str
    status: Status
    allowed: bool  # policy decision (True for ok/error/timeout)
    stage: Stage | None = None  # stage that denied or failed the call
    reason: str = ""
    output: Any = None
    flags: list[str] = Field(default_factory=list)  # e.g. prompt_injection
    output_trust: str = "untrusted"  # tool output is always data, never instructions
    duration_ms: float = 0.0

    @property
    def success(self) -> bool:
        return self.status is Status.OK


class AuditEntry(BaseModel):
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    request_id: str
    agent_id: str
    tenant: str | None = None
    role: str | None = None
    tool: str
    decision: str  # "allow" | "deny"
    status: Status
    stage: Stage | None = None
    reason: str = ""
    args: dict[str, Any] = Field(default_factory=dict)  # redacted / truncated
    flags: list[str] = Field(default_factory=list)
    duration_ms: float = 0.0
