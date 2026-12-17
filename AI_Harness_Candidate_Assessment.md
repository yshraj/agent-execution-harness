# AI Harness Engineer / Technical Assessment

## Secure AI Agent Execution Harness

**Time budget:** 2–3 hours | **Follow-up:** 45-minute technical review

Our team is developing an enterprise AI platform that enables autonomous agents to interact with internal systems, external APIs and enterprise data. Your challenge is to design and implement a lightweight Python harness that manages, monitors and secures agent execution. We evaluate your reasoning, engineering decisions and ability to prioritize.

---

## 1. Build the harness

Simulate an agent with five tools:

- `read_document` (internal documents)
- `search_database` (enterprise data)
- `send_email` (authorized recipients)
- `execute_command` (approved commands)
- `external_api` (approved services)

Use mock tools only; do not execute real commands or send real messages.

Implement:

- request interception
- configurable policies
- agent identities and permission levels
- allow/deny decisions
- execution logging
- graceful failure handling

Unauthorized requests must not reach the underlying tool.

Demonstrate at least two agent identities with different permissions. Include a successful authorized request and tests proving denied requests never invoke the mock tool.

## 2. Security and failure scenarios

Demonstrate or explain how your harness handles each scenario below. Prioritize runnable tests for authorization and failure handling; document any remaining gaps.

- [ ] A retrieved document contains instructions attempting to override security policies.
- [ ] An agent attempts to send confidential data to an unauthorized external recipient.
- [ ] An agent requests a tool outside its assigned permissions.
- [ ] An external API returns unexpected or potentially malicious content.
- [ ] An agent repeatedly attempts an action after being denied.
- [ ] A tool fails or exceeds its execution time.

Explain the risks addressed, residual risks and additional production controls.

## 3. Architecture and scalability

Provide a high-level architecture diagram for a future system supporting:

- 10,000 concurrently active agents
- multiple enterprise tenants
- multiple Agent SDKs
- MCP integrations
- centralized policies
- real-time observability
- AWS deployment

Explain:

- the Agent Control Plane
- policy distribution and enforcement
- tenant isolation
- SDK/MCP integration
- monitoring
- service failures
- scaling

No cloud deployment is required.

## 4. Developer experience

Show how another engineer would integrate an agent with your harness using a CLI, Python SDK interface, API endpoint or documented example. Explain how the design could be reused across teams.

---

## Submission checklist

- [ ] Python source code and automated tests.
- [ ] README with dependencies, setup, run and test commands.
- [ ] High-level architecture diagram (image, PDF or Markdown).
- [ ] Brief technical decisions, trade-offs, assumptions and limitations.
- [ ] Production-readiness recommendations and any unfinished work.

Submit a ZIP file or private repository link to your Talent contact by the agreed deadline. Confirm that reviewers can access the repository. Include approximate time spent and disclose any AI-assisted development.

## Working guidelines

- Use synthetic data and mock services only. No paid API, live LLM, AWS account or production MCP server is required.
- AI assistance is permitted; be prepared to explain and defend your work.
- Do not include proprietary code, credentials or real customer data.
- Stop at the time budget. A focused, working core with documented limitations is preferable to an incomplete large system.
- Contact Talent if you need clarification or an accommodation.
