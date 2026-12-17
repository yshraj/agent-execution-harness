# Steps Followed

A running log of what has been done on this project. Add a new entry for each step.

## 1. Converted the assessment PDF to Markdown
Converted the PDF to `AI_Harness_Candidate_Assessment.md` and deleted the original PDF.

## 2. Found and installed skills
Used `find-skills` (`npx skills find`) to search for skills matching the project. Installed these four globally for later tasks:

- `python-testing-patterns`: pytest, mocks and fixtures. Used to prove denied requests never reach a tool.
- `aws-architecture-diagram`: used for the 10,000-agent AWS architecture diagram.
- `python-mcp-server-generator`: used for the MCP integration design.
- `llm-prompt-injection`: used for the prompt-injection scenario and its tests.

## 3. Made design decisions
Wrote `decisions.md` and had it reviewed. Main choices:

- Scripted agent, no live LLM.
- Framework-agnostic pure-Python core.
- Proxy with a single `harness.execute(agent_id, tool, args)` entry point and an ordered pipeline.
- JSON policies, default-deny, agents mapped to roles.
- Positive and negative tests for all six scenarios.
- Python SDK plus a small CLI.
- LangGraph shown only as a documentation example.
- Python 3.11+, `src` layout, `pytest`.
- Package `agent_harness`, session-lifetime lockout, Mermaid diagram.
- Pydantic v2 for validation and typed data only. It does not make security decisions.

## 4. Prepared the implementation plan
Wrote `plan.md` with module layout, build order and acceptance checks. Implementation is waiting for review.

## Implementation (done)
- Built `src/agent_harness` (models, policy, tools, pipeline, sanitize, harness, agent, scenarios, CLI), `policies/default.json`, 103 tests, README and docs (architecture with Mermaid, security scenarios, LangGraph adapter).
- Verified: `pytest` 103 passed; `python -m agent_harness demo` 34/34 expectations met.
