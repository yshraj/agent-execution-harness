import json

import pytest

from agent_harness import Harness, Policy, PolicyError
from agent_harness.policy import ToolConstraints


def test_default_policy_loads(policy_dict):
    p = Policy.from_dict(policy_dict)
    assert {"analyst", "operator"} <= set(p.roles)
    assert p.roles["analyst"].tools.keys() != p.roles["operator"].tools.keys()


def test_unknown_top_level_field_rejected(policy_dict):
    policy_dict["rolez"] = {}
    with pytest.raises(PolicyError):
        Policy.from_dict(policy_dict)


def test_typo_in_constraint_rejected(policy_dict):
    policy_dict["roles"]["analyst"]["tools"]["read_document"] = {"allowed_collection": ["public"]}
    with pytest.raises(PolicyError):
        Policy.from_dict(policy_dict)


def test_agent_with_unknown_role_rejected(policy_dict):
    policy_dict["agents"]["x"] = {"role": "ghost"}
    with pytest.raises(PolicyError, match="unknown role"):
        Policy.from_dict(policy_dict)


def test_bad_settings_rejected(policy_dict):
    policy_dict["settings"]["lockout_threshold"] = 0
    with pytest.raises(PolicyError):
        Policy.from_dict(policy_dict)


def test_malformed_json_file(tmp_path):
    f = tmp_path / "p.json"
    f.write_text("{not json")
    with pytest.raises(PolicyError):
        Policy.from_file(f)
    with pytest.raises(PolicyError):
        Policy.from_file(tmp_path / "missing.json")
    f.write_text("[]")
    with pytest.raises(PolicyError):
        Policy.from_file(f)


def test_harness_refuses_policy_granting_unknown_tool(policy_dict):
    policy_dict["roles"]["analyst"]["tools"]["launch_missiles"] = {}
    with pytest.raises(PolicyError, match="unknown tool"):
        Harness(Policy.from_dict(policy_dict))


def test_default_deny_when_constraint_list_empty(policy_dict):
    policy_dict["roles"]["analyst"]["tools"]["read_document"] = ToolConstraints().model_dump()
    h = Harness(Policy.from_dict(policy_dict))
    r = h.execute("agent-analyst-1", "read_document", {"collection": "public", "doc_id": "handbook"})
    assert not r.allowed and h.tools["read_document"].call_count == 0


def test_from_policy_file(tmp_path, policy_dict):
    f = tmp_path / "p.json"
    f.write_text(json.dumps(policy_dict))
    assert Harness.from_policy_file(f).execute(
        "agent-analyst-1", "read_document", {"collection": "public", "doc_id": "handbook"}).success
