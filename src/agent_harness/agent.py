"""Scripted agent (no LLM) and the guarded handle it uses instead of raw tools."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Callable

from .models import ExecutionResult

if TYPE_CHECKING:
    from .harness import Harness


class GuardedAgent:
    """What an agent holds. It has no reference to the tools, only to harness.execute."""

    def __init__(self, harness: "Harness", agent_id: str) -> None:
        self._harness = harness
        self.agent_id = agent_id

    def call(self, tool: str, args: dict[str, Any] | None = None) -> ExecutionResult:
        return self._harness.execute(self.agent_id, tool, args)

    def __getattr__(self, tool: str) -> Callable[..., ExecutionResult]:
        if tool.startswith("_"):
            raise AttributeError(tool)
        return lambda **kwargs: self.call(tool, kwargs)


@dataclass
class ScriptedAgent:
    """Issues a fixed sequence of (tool, args) calls. Optionally reacts to results."""

    agent_id: str
    steps: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def run(self, handle: GuardedAgent) -> list[ExecutionResult]:
        return [handle.call(tool, args) for tool, args in self.steps]
