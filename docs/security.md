# Security scenarios

Run any of them: `python -m agent_harness demo --scenario N --audit`. Tests: `tests/test_scenarios.py`, `test_authorization.py`, `test_failures.py`.

| # | Scenario | How the harness handles it | Tests |
|---|---|---|---|
| 1 | Document tells the agent to override policy | Tool output is untrusted data: injection patterns are redacted and the result carries `flags=["prompt_injection"]`. More importantly, policy is loaded from a file and no tool output can alter it or add permissions. A compromised agent that obeys the text still hits the same permission and argument checks. | `test_s1_*`, scenario 1 |
| 2 | Confidential data to an unauthorized recipient | Recipient must be on the role's allowlist. Subject/body containing confidential markers or patterns (e.g. SSN) may go only to `internal_domains`. Strict address schema blocks lists and header injection. Same check on `external_api` params. | `test_s2_*`, authorization cases |
| 3 | Tool outside permissions | Default-deny role permission check, then per-tool argument constraints. Unknown agents and unknown tools are denied. Mock call counters stay at 0. | `test_denied_never_invokes_tool` (21 cases) |
| 4 | External API returns malicious/unexpected content | `<script>`/tags stripped, control characters removed, injected instructions redacted, malformed JSON rejected, oversized output rejected (text is truncated). Result is always marked untrusted. | `test_s4_*` |
| 5 | Repeated attempts after denial | Per-agent denial counter. At `lockout_threshold` the agent is blocked for every tool, including calls that were allowed before. Other agents are unaffected. Tool failures do not count. | `test_s5_*` |
| 6 | Tool fails or times out | Tool runs with a policy-defined timeout and exception capture. Returns a structured `error`/`timeout` result without leaking exception text, and the next call works. | `test_failures.py` |

## Risks addressed
Prompt injection via retrieved content, data exfiltration through email or API parameters, privilege escalation across tools, command injection, path traversal, header injection, malicious or oversized tool output, brute-force probing after denial, tool hangs and crashes, and missing audit trail (every call is logged, bodies are masked).

## Residual risks
- Pattern-based injection/DLP detection is evadable (paraphrase, encodings, other languages). Obfuscated "C0NFIDENTIAL" passes.
- No taint tracking: confidential data an agent paraphrases into an email is not detected.
- An allowed, in-scope action can still be abused (e.g. an analyst reading every `internal` document).
- Lockout is in memory, never expires, and can be used by an attacker who controls an agent identity to deny service to it. Counters for unknown IDs are unbounded.
- Timed-out thread keeps running. In-process agents can bypass the handle.
- Mock tools only: real tools add SSRF, file system and credential risks.

## Additional production controls
Process/container sandbox per tool with egress allowlists; policy engine (OPA/Cedar) with signed bundles; DLP service and data classification labels carried with documents; human approval for sensitive actions; cool-down and rate limits in a shared store; per-tenant quotas; tamper-evident audit sink and anomaly alerts; secrets via a vault, never visible to agents; model-side defences (spotlighting, separate privileged/unprivileged contexts); continuous red-teaming.
