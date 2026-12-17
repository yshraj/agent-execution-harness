# Secure AI Agent Execution Harness

A small Python harness that sits between an agent and its tools. Every tool call goes through one function, `Harness.execute(agent_id, tool, args)`. It validates the request, checks permissions, runs the tool with a timeout, cleans the output and writes an audit entry. All five tools are mocks: nothing real is run or sent.

More detail: [decisions.md](decisions.md) (design choices), [docs/security.md](docs/security.md) (the six scenarios), [docs/architecture.md](docs/architecture.md) (future AWS design), [docs/langgraph_adapter.md](docs/langgraph_adapter.md) (framework example).

## Setup and run

Needs Python 3.11+. The only runtime dependency is `pydantic>=2,<3`; `pytest` is for development.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

pytest                                              # run the tests
python -m agent_harness demo                        # run all six scenarios
python -m agent_harness demo --scenario 5 --audit   # one scenario, with the audit log
python -m agent_harness demo --json                 # machine-readable output
python -m agent_harness check-policy policies/default.json
```

`demo` exits non-zero if any expectation fails.

## How a call is handled

1. Validate the request and the tool arguments (Pydantic). Invalid input is denied.
2. Look up the agent identity. Unknown agents are denied.
3. Check the lockout. After N denials an agent is blocked for every tool until the harness restarts.
4. Check the role's tool permission (default-deny).
5. Check the arguments against the role's rules: allowed collections, tables, recipients, commands and services, plus confidential content going to external recipients.
6. Run the tool in a thread with a timeout and catch any exception.
7. Treat the output as untrusted: strip markup, redact injected instructions, reject malformed or oversized output.
8. Log the call, whether it was allowed or denied.

The first stage that fails stops the call, so a denied request never reaches the tool. Pydantic only checks the shape of data. The permission and security decisions are plain Python in `pipeline.py` and `harness.py`.

Code layout is in `src/agent_harness/`: `models.py`, `policy.py`, `tools.py`, `pipeline.py`, `sanitize.py`, `harness.py`, `agent.py`, `scenarios.py` and the CLI in `__main__.py`.

## Identities and policy

`policies/default.json` defines two roles and two agents. Anything not listed is denied, and unknown fields in the file make loading fail.

| Agent | Role | Allowed |
|---|---|---|
| `agent-analyst-1` | analyst | `public` and `internal` documents, the `employees` table, the `weather` and `exchange-rates` APIs |
| `agent-operator-1` | operator | everything the analyst can do, plus `finance` documents, the `customers` table, email to allowlisted recipients, the commands `date`, `uptime` and `df -h`, and more APIs |

## Using it from Python

```python
from agent_harness import Harness

harness = Harness.from_policy_file("policies/default.json", audit_path="audit.jsonl")
agent = harness.guard("agent-analyst-1")      # the agent only holds this handle

r = agent.read_document(collection="public", doc_id="handbook")
print(r.status, r.output)                     # ok, the document text

r = agent.execute_command(command="date")
print(r.status, r.stage, r.reason)            # denied at the permission stage
print(harness.tools["execute_command"].call_count)   # 0, the tool was never called
```

`execute` never raises. It returns an `ExecutionResult` with `status` (ok, denied, error or timeout), `stage`, `reason`, `output` and `flags`.

To reuse it across teams, keep one policy JSON per team or tenant, register tools as `Tool(name, description, args_model, func)`, and name them in a role's `tools`. Any agent SDK can call `harness.execute`; see the LangGraph example.

## Tests and scenarios

Tests are in `tests/`. Denied requests are checked against per-tool call counters, which must stay at zero. Each of the six scenarios has a passing case and a blocked case, both in the tests and in the demo.

## Limitations

- Injection and confidentiality detection use patterns, so paraphrasing or obfuscation can get past them. The stronger protection is structural: tool output is data and cannot change policy or add permissions.
- Denial counters and the audit log live in memory in a single process. Lockout has no cool-down, and counters for unknown agent IDs are not bounded.
- A timed-out tool keeps running in its thread. Real tools need process or container isolation.
- Python cannot truly hide objects, so a hostile in-process agent could reach the tools. A real deployment needs a process or network boundary.
- Confidentiality is checked on email and external API arguments only. Data is not tracked across calls.
- There is no REST API, persistence or real MCP server. The AWS design is documentation only.
- Tests ran on Python 3.12. Python 3.11 was not tried.

## Production recommendations

A central policy service with signed, versioned bundles, per-tenant quotas, shared lockout state with a cool-down (Redis or DynamoDB), sandboxed tool execution, DLP and taint tracking, a policy engine such as OPA or Cedar, a tamper-evident audit stream, alerting, and human approval for risky actions. See `docs/architecture.md` and `docs/security.md`.

## Time spent and AI disclosure

Approximate time spent: 2 hours.

This was built with AI assistance (Claude Code), which helped write the code, tests and docs from design decisions I made and reviewed. All data is synthetic, and there are no credentials or proprietary code.
