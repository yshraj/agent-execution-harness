import time

import pytest

from agent_harness import Harness, Policy, Stage, Status, Tool
from agent_harness.tools import build_mock_tools
from conftest import OPERATOR


def test_tool_exception_is_structured_and_harness_survives(harness):
    r = harness.execute(OPERATOR, "external_api", {"service": "flaky-service"})
    assert r.status is Status.ERROR and r.stage is Stage.EXECUTION and r.allowed
    assert "ConnectionError" in r.reason and "reset" not in r.reason  # no internal detail leaked
    assert harness.execute(OPERATOR, "external_api", {"service": "weather"}).success


def test_missing_document_is_graceful_error(harness):
    r = harness.execute(OPERATOR, "read_document", {"collection": "public", "doc_id": "nope"})
    assert r.status is Status.ERROR and r.stage is Stage.EXECUTION


def test_timeout_returns_quickly_and_next_call_works(harness):
    t0 = time.perf_counter()
    r = harness.execute(OPERATOR, "external_api", {"service": "slow-service"})
    assert r.status is Status.TIMEOUT and r.output is None
    assert time.perf_counter() - t0 < 3
    assert harness.execute(OPERATOR, "external_api", {"service": "weather"}).success


def test_timeout_limit_comes_from_policy(policy_dict):
    policy_dict["settings"]["timeout_seconds"] = 0.2
    h = Harness(Policy.from_dict(policy_dict))
    t0 = time.perf_counter()
    assert h.execute(OPERATOR, "external_api", {"service": "slow-service"}).status is Status.TIMEOUT
    assert time.perf_counter() - t0 < 0.9


def test_failures_and_timeouts_are_audited(harness):
    harness.execute(OPERATOR, "external_api", {"service": "flaky-service"})
    harness.execute(OPERATOR, "external_api", {"service": "slow-service"})
    assert [e.status for e in harness.audit_log] == [Status.ERROR, Status.TIMEOUT]


def test_unexpected_internal_error_never_raises(policy_dict, monkeypatch):
    h = Harness(Policy.from_dict(policy_dict))
    import agent_harness.harness as hm
    monkeypatch.setattr(hm, "check_arguments", lambda *a, **k: 1 / 0)
    r = h.execute(OPERATOR, "read_document", {"collection": "public", "doc_id": "handbook"})
    assert r.status is Status.ERROR and r.stage is Stage.INTERNAL
    assert h.tools["read_document"].call_count == 0  # fail closed
    assert len(h.audit_log) == 1


def test_tool_returning_unserializable_object_is_rejected(policy_dict):
    tools = build_mock_tools()
    tools["external_api"] = Tool("external_api", "x", tools["external_api"].args_model, lambda a: object(), "json")
    h = Harness(Policy.from_dict(policy_dict), tools=tools)
    r = h.execute(OPERATOR, "external_api", {"service": "weather"})
    assert r.status is Status.ERROR and r.stage is Stage.OUTPUT


def test_long_text_output_truncated(policy_dict):
    tools = build_mock_tools()
    tools["read_document"] = Tool("read_document", "x", tools["read_document"].args_model, lambda a: "x" * 50_000)
    h = Harness(Policy.from_dict(policy_dict), tools=tools)
    r = h.execute(OPERATOR, "read_document", {"collection": "public", "doc_id": "handbook"})
    assert r.success and "truncated" in r.flags and len(r.output) <= 4096


def test_concurrent_denials_are_counted_exactly(policy_dict):
    import threading
    policy_dict["settings"]["lockout_threshold"] = 1000
    h = Harness(Policy.from_dict(policy_dict))
    ts = [threading.Thread(target=lambda: [h.execute("agent-analyst-1", "execute_command", {"command": "date"})
                                           for _ in range(20)]) for _ in range(10)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert h.denial_count("agent-analyst-1") == 200 and len(h.audit_log) == 200
    assert h.tools["execute_command"].call_count == 0


def test_tool_raising_system_exit_does_not_escape(policy_dict):
    def boom(a):
        raise SystemExit(1)

    tools = build_mock_tools()
    tools["read_document"] = Tool("read_document", "x", tools["read_document"].args_model, boom)
    h = Harness(Policy.from_dict(policy_dict), tools=tools)
    r = h.execute(OPERATOR, "read_document", {"collection": "public", "doc_id": "handbook"})
    assert r.status is Status.ERROR and r.stage is Stage.EXECUTION
