import json
import subprocess
import sys

from agent_harness import ScriptedAgent
from agent_harness.__main__ import main
from conftest import ANALYST


def test_scripted_agent_through_sdk(harness):
    agent = ScriptedAgent(ANALYST, [
        ("read_document", {"collection": "public", "doc_id": "handbook"}),
        ("execute_command", {"command": "date"}),
    ])
    results = agent.run(harness.guard(ANALYST))
    assert [r.status.value for r in results] == ["ok", "denied"]
    assert harness.tools["execute_command"].call_count == 0


def test_cli_demo_all_pass(capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "Scenario 1" in out and "Scenario 6" in out and "34/34" in out and "FAIL" not in out


def test_cli_single_scenario_with_audit(capsys):
    assert main(["demo", "--scenario", "3", "--audit"]) == 0
    assert "audit log" in capsys.readouterr().out


def test_cli_json_output(capsys):
    assert main(["demo", "--scenario", "5", "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data[0]["passed"] and any(e["stage"] == "lockout" for e in data[0]["audit"])


def test_cli_scenarios_and_check_policy(capsys, tmp_path):
    assert main(["scenarios"]) == 0 and "6:" in capsys.readouterr().out
    assert main(["check-policy", "policies/default.json"]) == 0
    bad = tmp_path / "bad.json"
    bad.write_text('{"roles": {}, "agents": {"a": {"role": "x"}}}')
    assert main(["check-policy", str(bad)]) == 2
    assert main(["demo", "--policy", str(bad)]) == 2


def test_python_dash_m_entrypoint():
    p = subprocess.run([sys.executable, "-m", "agent_harness", "demo", "--scenario", "2"],
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 0 and "Scenario 2" in p.stdout
