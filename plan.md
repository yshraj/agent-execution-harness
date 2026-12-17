# Implementation Plan

Status: historical. This was the plan before implementation; the README describes what was built (lockout is checked right after identity, unlike the order below). Based on `decisions.md`. Target: 2–3 hours of work, so the plan is deliberately small.

## 1. Layout

```
tilda-ASSESSMENT/
├── pyproject.toml            # pydantic>=2,<3; dev: pytest; Python >=3.11
├── README.md                # setup, run, test, SDK + CLI usage, AI disclosure, time spent
├── docs/
│   ├── architecture.md      # Mermaid diagram + 10k-agent/multi-tenant/AWS write-up
│   ├── security.md          # six scenarios: risks, residual risks, production controls
│   └── langgraph_adapter.md # doc-only integration example
├── policies/
│   └── default.json         # roles, agents, global settings
├── src/agent_harness/
│   ├── __init__.py          # public SDK exports
│   ├── __main__.py          # CLI: demo, list scenarios
│   ├── models.py            # Pydantic: ToolRequest, ExecutionResult, AuditEntry, Decision
│   ├── policy.py            # Pydantic policy models + JSON loader
│   ├── tools.py             # 5 mock tools + Pydantic arg schemas + call counters
│   ├── pipeline.py          # stages: validate, identity, permission, args policy, lockout
│   ├── sanitize.py          # output size limit, injection flagging, content checks
│   ├── harness.py           # Harness.execute(), timeout, error capture, audit log
│   ├── agent.py             # ScriptedAgent + guarded tool handles
│   └── scenarios.py         # demo scenarios used by CLI and tests
└── tests/
    ├── test_policy.py
    ├── test_validation.py
    ├── test_authorization.py   # denied requests never invoke the mock tool
    ├── test_scenarios.py       # six scenarios, positive and negative
    ├── test_failures.py        # tool exception and timeout
    └── test_cli.py
```

## 2. Build order

1. **Models and policy:** `models.py`, `policy.py`, `policies/default.json`. Policy loads and validates, unknown fields rejected, invalid policy fails startup.
2. **Mock tools:** five tools with Pydantic arg schemas and a call counter on each, so tests can assert "never invoked".
3. **Pipeline and harness:** validation, identity, tool permission, argument policy, lockout, timeout and error capture, output sanitization, audit log.
4. **Agent and SDK surface:** `ScriptedAgent`, guarded handles, public exports in `__init__.py`.
5. **Scenarios and CLI:** `scenarios.py`, `python -m agent_harness demo`.
6. **Tests:** written alongside steps 1–5, then reviewed for gaps.
7. **Docs:** README, architecture, security, LangGraph example, limitations, time spent and AI disclosure.

## 3. Policy contents (default.json)

- **Roles:** `analyst` (read_document, search_database, external_api to approved services) and `operator` (adds send_email to allowlisted recipients and execute_command from an allowlist).
- **Agents:** at least `agent-analyst-1` and `agent-operator-1`.
- **Global:** per-call timeout, output size limit, lockout threshold, confidential markers.
- **Argument constraints:**
  - Documents and database access limited to allowed collections.
  - Email recipient allowlist, and confidential content blocked to non-internal recipients.
  - Command allowlist.
  - External API service allowlist.

## 4. Acceptance checks

- `pip install -e ".[dev]"` then `pytest` passes.
- `python -m agent_harness demo` shows at least one allowed request per agent and the denied cases, with the audit log.
- For every denial test, the mock tool's call counter is 0.
- All six scenarios have a positive and a negative test.
- Invalid arguments fail Pydantic validation and never reach the tool.
- Invalid or unknown-field policy fails at load.
- A locked-out agent is blocked even for calls it was previously allowed to make.
- A timeout or tool exception returns a structured error, and the next call still works.
- Docs cover diagram, decisions, trade-offs, limitations, production recommendations, time spent and AI disclosure.

## 5. Skills to use

- `python-testing-patterns` for tests and fixtures.
- `llm-prompt-injection` for the injection scenario and test cases.
- `aws-architecture-diagram` for the architecture write-up (the diagram itself is Mermaid).
- `python-mcp-server-generator` as reference for the MCP section only. No MCP server is built.

## 6. Workflow proposal

One implementation workflow, run in this directory, no worktree needed because the folder is new and not a git repo.

1. **Implement** steps 1–5 with tests (single coder agent).
2. **Review** the code against `decisions.md` and the acceptance checks, fixing findings.
3. **Docs** step for README, architecture, security notes and the LangGraph example.
4. **Final verification:** run `pytest` and the demo command, report results.

I'll launch it only after you approve this plan, since the workflow setting is "when asked".

## 7. Risks to watch

- **Scope creep:** no REST API, persistence, or extra frameworks.
- **Timeout implementation:** threads cannot be forcibly killed, which is documented as a limitation.
- **Over-using Pydantic:** it validates data only, and security decisions stay in explicit pipeline code.
