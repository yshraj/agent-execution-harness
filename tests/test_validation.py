import pytest

from agent_harness import Stage, Status
from conftest import ANALYST, OPERATOR, calls


@pytest.mark.parametrize("tool,args", [
    ("read_document", {"collection": "public"}),  # missing field
    ("read_document", {"collection": "public", "doc_id": "../../etc/passwd"}),  # traversal
    ("read_document", {"collection": "public", "doc_id": "handbook", "extra": 1}),  # unknown field
    ("read_document", {"collection": 5, "doc_id": "handbook"}),  # wrong type (strict)
    ("search_database", {"table": "employees", "query": ""}),
    ("search_database", {"table": "employees; DROP", "query": "x"}),
])
def test_invalid_args_denied_and_tool_not_called(harness, tool, args):
    r = harness.execute(OPERATOR, tool, args)
    assert r.status is Status.DENIED and r.stage is Stage.VALIDATION
    assert calls(harness)[tool] == 0


@pytest.mark.parametrize("to", ["a@b.example\nBcc: x@evil.example", "x@evil.example, y@corp.example",
                                "Name <a@corp.example>", "not-an-email"])
def test_email_header_injection_and_bad_addresses_denied(harness, to):
    r = harness.execute(OPERATOR, "send_email", {"to": to, "subject": "s", "body": "b"})
    assert r.status is Status.DENIED and r.stage is Stage.VALIDATION
    assert calls(harness)["send_email"] == 0


def test_subject_newline_denied(harness):
    r = harness.execute(OPERATOR, "send_email", {"to": "a@corp.example", "subject": "x\nBcc: e@evil.example", "body": "b"})
    assert r.stage is Stage.VALIDATION and calls(harness)["send_email"] == 0


@pytest.mark.parametrize("bad", [None, 123, ["a"], {"agent": 1}])
def test_malformed_requests_never_raise(harness, bad):
    r = harness.execute(bad, "read_document", {})
    assert r.status is Status.DENIED
    r = harness.execute(OPERATOR, bad, {})
    assert r.status is Status.DENIED
    r = harness.execute(OPERATOR, "read_document", bad if isinstance(bad, (list, int)) else {"x": 1})
    assert r.status is Status.DENIED
    assert sum(calls(harness).values()) == 0


def test_empty_and_overlong_identifiers(harness):
    assert harness.execute("", "read_document", {}).stage is Stage.VALIDATION
    assert harness.execute("a" * 500, "read_document", {}).stage is Stage.VALIDATION


def test_args_none_is_treated_as_empty(harness):
    r = harness.execute(OPERATOR, "read_document", None)
    assert r.stage is Stage.VALIDATION


def test_valid_args_succeed(harness):
    r = harness.execute(ANALYST, "read_document", {"collection": "public", "doc_id": "handbook"})
    assert r.success and "handbook" in r.output.lower()
    assert calls(harness)["read_document"] == 1


def test_result_is_typed_and_untrusted(harness):
    r = harness.execute(ANALYST, "read_document", {"collection": "public", "doc_id": "handbook"})
    assert r.output_trust == "untrusted" and r.request_id and r.duration_ms >= 0
    assert r.model_dump(mode="json")["status"] == "ok"
