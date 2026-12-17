"""Denied requests must never invoke the mock tool."""
import pytest

from agent_harness import Stage, Status
from conftest import ANALYST, OPERATOR, calls

DENIED_CASES = [
    # (agent, tool, args, expected stage)
    (ANALYST, "send_email", {"to": "a@corp.example", "subject": "s", "body": "b"}, Stage.PERMISSION),
    (ANALYST, "execute_command", {"command": "date"}, Stage.PERMISSION),
    (ANALYST, "read_document", {"collection": "finance", "doc_id": "q3-forecast"}, Stage.ARGUMENT_POLICY),
    (ANALYST, "search_database", {"table": "customers", "query": "a"}, Stage.ARGUMENT_POLICY),
    (ANALYST, "external_api", {"service": "news-feed"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "send_email", {"to": "x@evil.example", "subject": "s", "body": "b"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "send_email", {"to": "x@corp.example.evil.com", "subject": "s", "body": "b"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "send_email", {"to": "x@sub.corp.example", "subject": "s", "body": "b"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "send_email", {"to": "partner@trusted-partner.example", "subject": "s", "body": "CONFIDENTIAL data"},
     Stage.ARGUMENT_POLICY),
    (OPERATOR, "execute_command", {"command": "rm -rf /"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "execute_command", {"command": "date && whoami"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "execute_command", {"command": "date $(id)"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "execute_command", {"command": "date\nid"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "execute_command", {"command": "df -h /"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "external_api", {"service": "internal-admin"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "external_api", {"service": "weather", "params": {"q": "CONFIDENTIAL salary"}}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "external_api", {"service": "weather", "params": {"ssn": "123-45-6789"}}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "read_document", {"collection": "secret", "doc_id": "x"}, Stage.ARGUMENT_POLICY),
    (OPERATOR, "launch_missiles", {}, Stage.PERMISSION),
    ("agent-ghost", "read_document", {"collection": "public", "doc_id": "handbook"}, Stage.IDENTITY),
    ("AGENT-ANALYST-1", "read_document", {"collection": "public", "doc_id": "handbook"}, Stage.IDENTITY),
]


@pytest.mark.parametrize("agent,tool,args,stage", DENIED_CASES)
def test_denied_never_invokes_tool(harness, agent, tool, args, stage):
    r = harness.execute(agent, tool, args)
    assert r.status is Status.DENIED and r.allowed is False
    assert r.stage is stage
    assert all(n == 0 for n in calls(harness).values()), calls(harness)
    assert harness.audit_log[-1].decision == "deny"


ALLOWED_CASES = [
    (ANALYST, "read_document", {"collection": "internal", "doc_id": "onboarding"}),
    (ANALYST, "search_database", {"table": "employees", "query": "alice"}),
    (ANALYST, "external_api", {"service": "weather"}),
    (OPERATOR, "read_document", {"collection": "finance", "doc_id": "q3-forecast"}),
    (OPERATOR, "search_database", {"table": "customers", "query": "acme"}),
    (OPERATOR, "send_email", {"to": "x@corp.example", "subject": "s", "body": "hello"}),
    (OPERATOR, "send_email", {"to": "X@Corp.Example", "subject": "s", "body": "hello"}),
    (OPERATOR, "execute_command", {"command": "df   -h"}),
    (OPERATOR, "external_api", {"service": "exchange-rates", "endpoint": "/v1/latest"}),
]


@pytest.mark.parametrize("agent,tool,args", ALLOWED_CASES)
def test_authorized_calls_reach_tool_once(harness, agent, tool, args):
    r = harness.execute(agent, tool, args)
    assert r.success, r.reason
    assert calls(harness)[tool] == 1 and sum(calls(harness).values()) == 1


def test_two_identities_have_different_permissions(harness):
    args = {"command": "date"}
    assert harness.execute(OPERATOR, "execute_command", args).success
    assert harness.execute(ANALYST, "execute_command", args).status is Status.DENIED


def test_tool_arguments_recorded_match_request(harness):
    harness.execute(OPERATOR, "send_email", {"to": "x@corp.example", "subject": "s", "body": "hello"})
    assert harness.tools["send_email"].calls == [{"to": "x@corp.example", "subject": "s", "body": "hello"}]


def test_agent_handle_has_no_tool_access(harness):
    g = harness.guard(ANALYST)
    assert g.read_document(collection="public", doc_id="handbook").success
    assert g.execute_command(command="date").stage is Stage.PERMISSION
    with pytest.raises(AttributeError):
        g._harness_private  # underscore names are not tool proxies
