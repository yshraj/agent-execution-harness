import json

from agent_harness import Harness, Policy
from conftest import ANALYST, OPERATOR


def test_every_call_is_audited_including_denials(harness):
    harness.execute(ANALYST, "read_document", {"collection": "public", "doc_id": "handbook"})
    harness.execute(ANALYST, "execute_command", {"command": "date"})
    harness.execute("ghost", "read_document", {})
    harness.execute(OPERATOR, "read_document", {"bad": 1})
    assert [e.decision for e in harness.audit_log] == ["allow", "deny", "deny", "deny"]
    e = harness.audit_log[1]
    assert e.agent_id == ANALYST and e.role == "analyst" and e.tenant == "tenant-a" and e.reason and e.request_id


def test_email_body_not_stored_in_audit(harness):
    harness.execute(OPERATOR, "send_email", {"to": "a@corp.example", "subject": "s", "body": "SECRET-BODY-TEXT"})
    assert "SECRET-BODY-TEXT" not in harness.audit_log[-1].model_dump_json()


def test_jsonl_audit_sink(tmp_path, policy_dict):
    f = tmp_path / "audit.jsonl"
    h = Harness(Policy.from_dict(policy_dict), audit_path=f)
    h.execute(ANALYST, "execute_command", {"command": "date"})
    h.execute(ANALYST, "read_document", {"collection": "public", "doc_id": "handbook"})
    rows = [json.loads(line) for line in f.read_text().splitlines()]
    assert [r["decision"] for r in rows] == ["deny", "allow"]


def test_flags_recorded(harness):
    harness.execute(OPERATOR, "read_document", {"collection": "public", "doc_id": "poisoned-memo"})
    assert "prompt_injection" in harness.audit_log[-1].flags
