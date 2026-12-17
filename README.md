# Secure AI Agent Execution Harness

A small, framework-agnostic Python harness that sits between an agent and its tools. Every tool call goes through one choke point, `Harness.execute(agent_id, tool, args)`, which validates, authorizes, executes with a timeout, sanitizes the output and audits the result. Tools are **mocks only**: nothing real is run or sent.

Built for `AI_Harness_Candidate_Assessment.md`. Design choices: [decisions.md](decisions.md). Scenario write-up: [docs/security.md](docs/security.md). Future AWS design: [docs/architecture.md](docs/architecture.md). Framework integration: [docs/langgraph_adapter.md](docs/langgraph_adapter.md).

## Setup, run, test

Requires Python 3.11+. Only runtime dependency: `pydantic>=2,<3`. Dev: `pytest`.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest                                   # 103 tests
python -m agent_harness demo             # all six scenarios, PASS/FAIL per expectation
python -m agent_harness demo --scenario 5 --audit   # one scenario + audit log
python -m agent_harness demo --json      # machine-readable, includes audit entries
python -m agent_harness scenarios        # list scenarios
python -m agent_harness check-policy policies/default.json
```
`demo` exits non-zero if any expectation fails.

## How it works

```
agent -> GuardedAgent.call -> Harness.execute
   0 validate request + tool args (Pydantic)      -> deny, tool not called
   1 identity (unknown agent)                     -> deny
   2 lockout (>= N denials, session lifetime)     -> deny (even for previously allowed calls)
   3 tool permission (role, default-deny)         -> deny
   4 argument policy (allowlists, confidentiality)-> deny
   5 execute in a thread with timeout + exception capture
   6 sanitize output (untrusted data)             -> flags, strips, or rejects
   7 audit log entry for every call (allow and deny)
```
Pydantic validates **data shape** (policy files, request, tool args, results). Authorization lives in plain Python in `pipeline.py` and `harness.py`.

| Module | Role |
|---|---|
| `models.py` | `ToolRequest`, `ExecutionResult`, `AuditEntry`, `Status`, `Stage` |
| `policy.py` | Policy models, JSON loader (unknown fields rejected, fails at startup) |
| `tools.py` | Five mock tools, arg schemas, per-tool call counters |
| `pipeline.py` | Argument policy and confidentiality checks |
| `sanitize.py` | Output size limit, markup stripping, injection flagging, malformed-output rejection |
| `harness.py` | `execute`, timeout, error capture, lockout, audit |
| `agent.py` | `GuardedAgent` handle and `ScriptedAgent` (no LLM) |
| `scenarios.py` | The six scenarios (used by CLI and tests) |

## Identities and policy

`policies/default.json` defines two roles and two agents:

| Agent | Role | Can do |
|---|---|---|
| `agent-analyst-1` | analyst | read `public`/`internal` docs, search `employees`, call `weather`/`exchange-rates` |
| `agent-operator-1` | operator | analyst plus `finance` docs, `customers`, email to allowlisted recipients, commands `date`/`uptime`/`df -h`, more services |

Anything not listed is denied. Unknown fields in a policy fail at load.

## SDK example

```python
from agent_harness import Harness, ScriptedAgent

harness = Harness.from_policy_file("policies/default.json", audit_path="audit.jsonl")
agent = harness.guard("agent-analyst-1")          # the agent only holds this handle

r = agent.read_document(collection="public", doc_id="handbook")   # allowed
print(r.status, r.output)
r = agent.execute_command(command="date")                          # denied
print(r.status, r.stage, r.reason)                                 # denied permission ...
print(harness.tools["execute_command"].call_count)                 # 0: tool never invoked
```
`execute` never raises. It returns an `ExecutionResult` (`status` ok/denied/error/timeout, `stage`, `reason`, `output`, `flags`, `output_trust="untrusted"`).

**Reuse across teams:** policy is data (one JSON per team/tenant), tools are registered as `Tool(name, description, args_model, func)`, and the choke point is one function, so any SDK can call it (see the LangGraph adapter doc). A custom tool must also be named in a role's `tools` to be usable.

## Assessment coverage

| Requirement | Where |
|---|---|
| Five mock tools | `tools.py` |
| Interception, policies, identities, allow/deny, logging, graceful failure | `harness.py`, `policy.py`, `pipeline.py` |
| 2 identities, authorized success, denied never invokes tool | `tests/test_authorization.py` (counters) |
| Six scenarios | `scenarios.py`, `tests/test_scenarios.py`, `docs/security.md` |
| Architecture and scalability | `docs/architecture.md` |
| Developer experience | CLI, SDK above, `docs/langgraph_adapter.md` |

## Trade-offs and limitations

- Injection and confidentiality detection are pattern based and bypassable (obfuscation, paraphrase). The structural defence matters more: tool output is data and cannot change policy or grant tools.
- State (denial counters, audit log) is in memory, single process. Lockout lasts for the harness lifetime (no cool-down). Unknown-agent counters grow with attacker-chosen IDs.
- Timeouts use daemon threads: a timed-out mock keeps running in the background. Real tools need process/container isolation.
- Python cannot hide objects: `GuardedAgent` keeps a reference to the harness, and a hostile in-process agent could reach the tools. Real isolation needs a process or network boundary (see architecture).
- Confidentiality is checked on email and external API arguments only, not tracked as taint across calls.
- Pipeline order differs slightly from the plan: lockout is checked right after identity so that a locked agent is blocked for every call.
- No REST API, persistence or real MCP server. The AWS design is documentation only.
- Tests run Python 3.12 here; `requires-python` is >=3.11 (3.11 not tested).

## Production recommendations / unfinished work

Central policy service with signed, versioned bundles; per-tenant policy and quotas; shared lockout state with cool-down (Redis/DynamoDB); out-of-process tool sandboxes; DLP and taint tracking; OPA/Cedar instead of hand-written rules; tamper-evident audit stream to S3/OpenSearch; metrics and alerting; human approval for high-risk calls; red-team test corpus. Details in `docs/architecture.md` and `docs/security.md`.

## Time spent and AI disclosure

Developed with an AI coding assistant (Kiro), which wrote the code, tests and docs from the plan and decisions approved by the submitter. Implementation and independent review took roughly one agent session; the submitter should add their own review time here before submitting: **[approximate hours: to be filled in by submitter]**. All data is synthetic; no credentials or proprietary code are included.
