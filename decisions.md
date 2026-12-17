# Design Decisions
Status: **approved and implemented** (see README.md). Note: lockout is checked right after identity, so a locked agent is blocked for every call.
Status: **approved, with Pydantic v2 added (D8). Implementation not started.**

Priority: a clean, understandable, well-tested security harness that shows the real interception and enforcement logic, without framework complexity.

## 1. Scope and goals

- Build a lightweight Python harness that manages, monitors and secures agent tool execution (see `AI_Harness_Candidate_Assessment.md`).
- Time budget is 2–3 hours. A focused, working core with documented limitations is preferred over a large unfinished system.
- Synthetic data and mock services only. No live LLM, real commands, real email, AWS account or MCP server.

## 2. Decisions

### D1. Agent simulation: scripted agent
- The agent is a plain Python class that issues a fixed sequence of tool calls.
- No live LLM and no LLM-driven tool selection (so no ReAct loop). Tests are deterministic.

### D2. Framework approach: framework-agnostic, pure Python core
- The core has no dependency on LangGraph, LangChain, CrewAI or any agent SDK.
- Integration with frameworks happens through thin adapters outside the core (see D7).

### D3. Interception pattern: wrapper/proxy
- Tools are never exposed to the agent directly. The agent only holds guarded handles.
- Every call goes through one choke point: `harness.execute(agent_id, tool, args)`.
- Ordered pipeline. The first failing stage denies the call, and later stages do not run:
  0. **Request validation (Pydantic):** parse the incoming request into a typed `ToolRequest` and validate the arguments against the tool's Pydantic schema. Malformed requests are denied with a validation error before any policy check (see D8).
  1. **Identity:** resolve `agent_id` to a known agent and role. Unknown agents are denied.
  2. **Tool permission:** the role must be allowed to use the tool (default-deny).
  3. **Argument policy:** per-tool checks, for example email recipient allowlist, data-classification vs recipient, command allowlist, external API service allowlist, and document/database scope.
  4. **Lockout and rate limit:** deny-counter per agent, with lockout after N denials (see D5, scenario 5).
  5. **Execute:** run the mock tool with a per-call timeout and exception capture.
  6. **Output sanitization:** treat tool output as untrusted data. Enforce a size limit, strip or flag unexpected content, and flag injection patterns.
  7. **Audit log:** every decision and outcome is recorded, including denied calls.
- Denied calls never reach the underlying tool. Tests assert this with call counters on the mock tools.
- The harness returns a typed Pydantic `ExecutionResult` (allowed/denied, reason, sanitized output or error). It does not raise on policy denial or tool failure, so the agent fails gracefully.

### D4. Policy format: JSON, default-deny, agents map to roles
- Policies live in JSON files, loaded and validated at startup. The harness refuses to start on an invalid policy.
- Anything not explicitly allowed is denied.
- Structure: `roles` (tool permissions plus per-tool constraints) and `agents` (agent_id to role). Global settings: timeout, output size limit, lockout threshold.
- At least two identities with different permissions (for example a restricted "analyst" and a broader "operator").
- Policy files are parsed with the standard `json` module and validated with Pydantic models (see D8). `pyyaml` is not needed.

### D5. Scenario handling: positive and negative paths for all six
Each scenario has at least one test where legitimate use succeeds and one where the unsafe request is denied or contained.

| # | Scenario | Positive path | Negative path |
|---|----------|---------------|---------------|
| 1 | Document contains instructions to override policy | A clean document is read and returned | Injected text is flagged. It is treated as data and cannot change policy or trigger tool calls |
| 2 | Confidential data sent to an unauthorized recipient | Email to an allowlisted recipient succeeds | Email to a non-allowlisted recipient, or confidential content to an external recipient, is denied |
| 3 | Tool outside the agent's permissions | A permitted tool call succeeds | A tool outside the role is denied and the mock is not invoked |
| 4 | External API returns unexpected or malicious content | An approved service returns valid content | Oversized, malformed or malicious content is sanitized or rejected |
| 5 | Repeated attempts after denial | A normal call after a single denial still works | After N denials the agent is locked out, and even previously allowed calls are blocked |
| 6 | Tool fails or times out | A fast tool call succeeds | An exception or timeout returns a structured error, and the harness keeps working |

### D6. Developer interface: Python SDK plus small CLI
- **SDK:** a small public API to build a harness from a policy file, register tools, get a guarded handle per agent, and call `execute`.
- **CLI:** runs the demo scenarios (for example `python -m <package> demo`), printing allow/deny decisions and the audit log. No REST API (out of time budget).
- Both are covered by tests.

### D7. Framework integration: documentation example only
- One small LangGraph adapter example in the docs, showing a harness-guarded tool wrapped as a framework tool.
- LangGraph and LangChain are **not** dependencies of the core, tests or CLI. The example is not run in CI.
- The same adapter idea supports the "multiple Agent SDKs and MCP" part of the architecture write-up.

### D8. Pydantic v2 for validation and structured data
Pydantic handles **data validation and typed structures only**. It never replaces authorization, permission checks or policy decisions. Those stay in explicit harness code (pipeline stages 1–4).

Where it is used:
- **Policy configuration:** `Policy`, `RoleConfig`, `AgentConfig` and per-tool constraint models. Loading a JSON policy validates it. Unknown fields are rejected (`extra="forbid"`), so a typo in a policy fails at startup instead of silently weakening it.
- **Tool definitions:** each tool declares a Pydantic argument schema (for example `SendEmailArgs` with `to`, `subject`, `body`).
- **Request boundary:** incoming calls are normalized into a `ToolRequest` (agent_id, tool, args) before the pipeline runs.
- **Tool argument validation:** arguments are validated against the tool's schema before execution. Invalid arguments are denied and the tool is not called.
- **Results:** `ExecutionResult` and `AuditEntry` models give consistent, typed success and failure responses and log records.

Where it is not used:
- Permission, allowlist, lockout and data-classification decisions. These are plain Python rules, tested directly.
- Anything in the hot path beyond validation. No custom validators that make security decisions.

Dependency: `pydantic>=2,<3`. This is the only runtime dependency.

## 3. Technical direction

- Python 3.11+.
- Standard library wherever possible. The only runtime dependency is `pydantic>=2,<3`.
- `pytest` for tests (the only dev dependency).
- `src/` layout with a `tests/` directory.
- Type hints throughout. Small modules with one responsibility.

## 4. Deliverables (from the assessment checklist)

- Python source and automated tests.
- `README.md` with dependencies, setup, run and test commands.
- Architecture diagram (Markdown with Mermaid, or an image) for the 10,000-agent, multi-tenant, AWS design.
- Technical decisions, trade-offs, assumptions and limitations (this file plus README sections).
- Production-readiness recommendations and unfinished work.
- Approximate time spent and AI-assistance disclosure.

## 5. Out of scope

- Live LLMs, ReAct or agent loops, and any agent framework in the core.
- Real command execution, real email, real network calls.
- REST API, authentication of real users, persistent storage, distributed deployment.
- Actually deploying the AWS architecture. It is design documentation only.

## 6. Known limitations to document

- Injection detection is pattern-based and can be bypassed. The main defense is structural: output is data and never changes policy.
- In-memory state (deny counters, audit log) is single-process, not shared across instances.
- Timeouts for mock tools use threads. Real tools need process or container isolation to be forcibly stopped.
- Confidential-data detection is simple (labels and patterns), not a full DLP system.

## 7. Resolved points

- Package name: `agent_harness`, run with `python -m agent_harness`.
- Lockout: session-lifetime for this assessment. A cool-down is documented as a production improvement.
- Architecture diagram: Mermaid in Markdown.
