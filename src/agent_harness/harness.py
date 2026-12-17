"""The single choke point: Harness.execute(agent_id, tool, args).

Pipeline (first failing stage denies; later stages never run):
  0 validate request + tool args (Pydantic) -> 1 identity -> 2 lockout -> 3 tool permission
  -> 4 argument policy -> 5 execute (timeout, exception capture) -> 6 sanitize output
  -> 7 audit log (every call, including denials).
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .models import AuditEntry, ExecutionResult, Stage, Status, ToolRequest
from .pipeline import check_arguments
from .policy import Policy, PolicyError
from .sanitize import sanitize_output
from .tools import Tool, build_mock_tools

_MASKED_ARGS = {"body", "content"}


class ToolTimeout(Exception):
    pass


def _run_with_timeout(fn, timeout: float) -> Any:
    """Run fn in a daemon thread. A timed-out thread cannot be killed (documented limitation)."""
    box: dict[str, Any] = {}

    def target() -> None:
        try:
            box["value"] = fn()
        except BaseException as exc:  # noqa: BLE001 - captured and reported as a structured error
            box["error"] = exc

    t = threading.Thread(target=target, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        raise ToolTimeout()
    if "error" in box:
        err = box["error"]
        if not isinstance(err, Exception):  # e.g. SystemExit from a tool must not escape the harness
            raise RuntimeError(type(err).__name__) from err
        raise err
    return box["value"]


def _redact_args(args: Any) -> dict[str, Any]:
    if not isinstance(args, dict):
        return {"_raw": str(args)[:100]}
    out: dict[str, Any] = {}
    for k, v in list(args.items())[:20]:
        k = str(k)[:50]
        out[k] = f"<{len(str(v))} chars>" if k in _MASKED_ARGS else str(v)[:120]
    return out


class Harness:
    def __init__(
        self,
        policy: Policy,
        tools: dict[str, Tool] | None = None,
        audit_path: str | Path | None = None,
    ) -> None:
        self.policy = policy
        self.tools = tools if tools is not None else build_mock_tools()
        self.audit_log: list[AuditEntry] = []
        self._audit_path = Path(audit_path) if audit_path else None
        self._denials: dict[str, int] = {}
        self._lock = threading.Lock()
        # Fail at startup (not at request time) if the policy names tools that do not exist.
        for role, cfg in policy.roles.items():
            for t in cfg.tools:
                if t not in self.tools:
                    raise PolicyError(f"role '{role}' grants unknown tool '{t}'")

    @classmethod
    def from_policy_file(cls, path: str | Path, **kwargs: Any) -> "Harness":
        return cls(Policy.from_file(path), **kwargs)

    # ---- public API -------------------------------------------------------------------
    def execute(self, agent_id: str, tool: str, args: dict[str, Any] | None = None) -> ExecutionResult:
        start = time.perf_counter()
        request_id = uuid.uuid4().hex[:12]
        raw_args = {} if args is None else args
        try:
            result, role = self._pipeline(request_id, agent_id, tool, raw_args)
        except Exception as exc:  # noqa: BLE001 - graceful failure: never raise to the agent
            result, role = self._result(request_id, str(agent_id)[:128], str(tool)[:64], Status.ERROR,
                                        Stage.INTERNAL, f"internal harness error: {type(exc).__name__}"), None
        result.duration_ms = round((time.perf_counter() - start) * 1000, 2)
        self._audit(result, role, raw_args)
        return result

    def guard(self, agent_id: str) -> "GuardedAgent":
        from .agent import GuardedAgent

        return GuardedAgent(self, agent_id)

    def is_locked_out(self, agent_id: str) -> bool:
        with self._lock:
            return self._denials.get(agent_id, 0) >= self.policy.settings.lockout_threshold

    def denial_count(self, agent_id: str) -> int:
        with self._lock:
            return self._denials.get(agent_id, 0)

    # ---- internals --------------------------------------------------------------------
    @staticmethod
    def _result(rid: str, agent: str, tool: str, status: Status, stage: Stage | None, reason: str,
                **kw: Any) -> ExecutionResult:
        return ExecutionResult(request_id=rid, agent_id=agent, tool=tool, status=status,
                               allowed=status is not Status.DENIED, stage=stage, reason=reason, **kw)

    def _deny(self, rid: str, agent: str, tool: str, stage: Stage, reason: str, count: bool = True) -> ExecutionResult:
        if count:
            with self._lock:
                self._denials[agent] = self._denials.get(agent, 0) + 1
        return self._result(rid, agent, tool, Status.DENIED, stage, reason)

    def _pipeline(self, rid: str, agent_id: Any, tool_name: Any, args: Any) -> tuple[ExecutionResult, str | None]:
        agent = str(agent_id)[:128]
        tname = str(tool_name)[:64]
        # 0a. request boundary
        try:
            req = ToolRequest(agent_id=agent_id, tool=tool_name, args=args)
        except ValidationError as exc:
            return self._deny(rid, agent, tname, Stage.VALIDATION, f"malformed request: {_errs(exc)}"), None
        agent, tname = req.agent_id, req.tool

        # 1. identity (unknown agents are denied; their denials are still counted by claimed id)
        cfg = self.policy.agents.get(agent)
        if cfg is None:
            return self._deny(rid, agent, tname, Stage.IDENTITY, "unknown agent identity"), None
        role = cfg.role

        # 2. lockout: checked before everything else, so a locked agent is blocked for ALL calls
        if self.is_locked_out(agent):
            return self._deny(rid, agent, tname, Stage.LOCKOUT,
                              "agent is locked out after repeated denied requests", count=False), role

        # 3. tool permission (default-deny). Checked before arg validation so that a role
        #    learns nothing about schemas of tools it may not use.
        tool = self.tools.get(tname)
        constraints = self.policy.roles[role].tools.get(tname)
        if tool is None or constraints is None:
            return self._deny(rid, agent, tname, Stage.PERMISSION,
                              f"tool '{tname}' is not permitted for role '{role}'"), role

        # 0b. tool argument schema
        try:
            parsed = tool.args_model.model_validate(req.args)
        except ValidationError as exc:
            return self._deny(rid, agent, tname, Stage.VALIDATION, f"invalid arguments: {_errs(exc)}"), role

        # 4. argument policy
        reason = check_arguments(tname, parsed, constraints, self.policy)
        if reason:
            return self._deny(rid, agent, tname, Stage.ARGUMENT_POLICY, reason), role

        # 5. execute with timeout + exception capture
        s = self.policy.settings
        try:
            raw = _run_with_timeout(lambda: tool.invoke(parsed), s.timeout_seconds)
        except ToolTimeout:
            return self._result(rid, agent, tname, Status.TIMEOUT, Stage.EXECUTION,
                                f"tool exceeded {s.timeout_seconds}s time limit"), role
        except Exception as exc:  # noqa: BLE001
            return self._result(rid, agent, tname, Status.ERROR, Stage.EXECUTION,
                                f"tool failed: {type(exc).__name__}"), role

        # 6. sanitize output (untrusted data)
        clean = sanitize_output(raw, max_bytes=s.max_output_bytes, kind=tool.output_kind)
        if clean.rejected:
            return self._result(rid, agent, tname, Status.ERROR, Stage.OUTPUT, clean.rejected,
                                flags=clean.flags), role
        return self._result(rid, agent, tname, Status.OK, None, "allowed", output=clean.value,
                            flags=clean.flags), role

    def _audit(self, r: ExecutionResult, role: str | None, args: Any) -> None:
        cfg = self.policy.agents.get(r.agent_id)
        entry = AuditEntry(
            request_id=r.request_id, agent_id=r.agent_id, tenant=cfg.tenant if cfg else None, role=role,
            tool=r.tool, decision="allow" if r.allowed else "deny", status=r.status, stage=r.stage,
            reason=r.reason, args=_redact_args(args), flags=r.flags, duration_ms=r.duration_ms,
        )
        with self._lock:
            self.audit_log.append(entry)
            if self._audit_path:
                with self._audit_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(entry.model_dump(mode="json")) + "\n")


def _errs(exc: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, e['loc'])) or 'request'}: {e['msg']}" for e in exc.errors()[:5])
