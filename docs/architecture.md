# Architecture for a future production system

Target: 10,000 concurrently active agents, multiple tenants, multiple Agent SDKs, MCP integrations, centralized policies, real-time observability, AWS. This is a design only; the repository implements the in-process enforcement core (the "Policy Enforcement Point").

```mermaid
flowchart LR
  subgraph Tenants["Tenant workloads (many SDKs)"]
    A1["Agent: LangGraph SDK"]
    A2["Agent: CrewAI / OpenAI SDK"]
    A3["Agent: custom SDK"]
  end
  A1 & A2 & A3 -->|"tool call + tenant token (mTLS/JWT)"| ALB["WAF + ALB"]

  subgraph DP["Data plane (ECS Fargate / EKS, autoscaled, multi-AZ)"]
    PEP["Harness Gateway (policy enforcement point)<br/>validate, authorize, argument policy, quotas,<br/>timeout, output sanitizing, audit"]
    MCPGW["MCP Gateway / adapters"]
    SBX["Tool sandboxes<br/>(Fargate tasks / Lambda, egress allowlist)"]
  end
  ALB --> PEP
  TEN["Per-tenant isolation:<br/>token claims, policy, KMS key,<br/>IAM role, Redis prefix, quotas"] -.-> PEP
  PEP --> MCPGW --> MCPS["MCP servers (internal / partner)"]
  PEP --> SBX --> EXT["Enterprise data, email, external APIs"]
  PEP <-->|"lockout, rate limits, quotas"| REDIS[("ElastiCache Redis (per-tenant keys)")]
  PEP <-->|"policy cache (local, TTL)"| PDP["Policy Decision Service (OPA/Cedar sidecar)"]

  subgraph CP["Agent Control Plane"]
    API["Control API + Console"]
    REG["Agent / tenant registry (DynamoDB)"]
    PS["Policy store + versioning (S3 + KMS signed bundles)"]
    IDP["Identity (Cognito/OIDC, IAM roles per tenant)"]
    API --> REG & PS
    API --> IDP
  end
  PS -->|"signed bundles, pub/sub invalidation (SNS/SQS)"| PDP
  IDP -.-> ALB

  subgraph OBS["Observability"]
    KDS["Kinesis Data Streams"]
    S3A[("S3 audit lake, object lock")]
    OS["OpenSearch / CloudWatch dashboards"]
    ALR["Alerts (SNS, PagerDuty)"]
  end
  PEP -->|"audit + metrics + traces (OTel)"| KDS --> S3A & OS --> ALR
```

## Agent Control Plane
Manages everything that is not on the request path: tenant and agent registry, role definitions, policy authoring and versioning, approvals, kill switches (disable an agent or tool), quotas, and the audit console. It has its own availability target and is **not** called per tool request. Changes go through review and are published as versioned, signed bundles.

## Policy distribution and enforcement
- Control plane writes a signed policy bundle (per tenant, versioned) to S3 and publishes an invalidation on SNS/SQS.
- Each gateway instance (and its OPA/Cedar decision component) pulls the bundle, verifies the signature, and caches it in memory with a TTL. Decisions are local, so there is no network hop per call.
- Enforcement is at the **Policy Enforcement Point**: every SDK and MCP call must pass the gateway. Backends accept traffic only from the gateway (security groups, IAM, private endpoints), so bypassing it is not possible.
- This repo's pipeline (validate, identity, lockout, permission, argument policy, execute, sanitize, audit) is that PEP, with JSON policy replaced by distributed bundles.

## Tenant isolation
- Tenant ID comes from the verified token, never from the request body. Policies, quotas, Redis keys, audit partitions and encryption keys (KMS per tenant) are all tenant-scoped.
- Tool execution runs in sandboxes with tenant-specific IAM roles and egress allowlists. Highly regulated tenants can get a dedicated cell (own cluster, tables, keys).
- Noisy-neighbour control via per-tenant rate limits and concurrency caps.

## SDK and MCP integration
- Thin SDK adapters (Python, TypeScript, Java) wrap tool calls into one gateway API (`execute(agent, tool, args)`), as in `docs/langgraph_adapter.md`. The contract is language-neutral JSON, so a new SDK only needs an adapter.
- MCP: the gateway acts as an MCP proxy. Agents connect to the gateway as if it were an MCP server. It applies the same policy to `tools/call`, filters `tools/list` to what the role may use, pins server versions, and treats MCP responses as untrusted output.

## Monitoring
OpenTelemetry traces per call; metrics (allow/deny rate by stage, lockouts, timeouts, p99 latency, sanitizer flags) in CloudWatch/Prometheus; audit events stream through Kinesis to S3 (object lock for tamper evidence) and OpenSearch for real-time search. Alerts on lockout spikes, injection-flag spikes, denied-then-allowed probing patterns and policy-distribution lag.

## Service failures
| Failure | Behaviour |
|---|---|
| Control plane down | Data plane keeps enforcing cached signed policy. No policy changes until it returns. |
| Policy bundle invalid or stale beyond max age | Keep last good bundle. Past max age, fail closed for high-risk tools and alert. |
| Redis down | Fall back to per-instance counters and conservative local limits. Fail closed for sensitive tools. |
| Audit stream down | Buffer locally (bounded) and retry. If the buffer fills, deny high-risk tools: no unaudited actions. |
| Tool or MCP server slow or down | Timeout, circuit breaker, structured error to the agent, retry with jitter only for idempotent tools. |
| AZ failure | Multi-AZ gateways and stores, health-checked ALB. |

## Scaling to 10,000 concurrent agents
Gateways are stateless, so they scale horizontally on in-flight requests and CPU (ECS/EKS autoscaling). At roughly 1 call/s per agent that is about 10k requests/s, spread over a few dozen tasks. Agent connections are short HTTP calls (or streaming MCP sessions pinned via ALB). Hot state (lockouts, rate limits) lives in Redis with sharding by tenant. Policy evaluation is in-memory. Slow tools run in separate sandbox pools with queue-based back-pressure (SQS) so they cannot starve the gateway. Audit uses sharded Kinesis with batching. Load-test and set concurrency limits per tenant before launch.

## What this repository does not implement
Everything above is design. The code implements only the single-process enforcement core, an in-memory audit log and a JSON policy file.
