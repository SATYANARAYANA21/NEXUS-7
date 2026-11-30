# NEXUS-7 security model

Phase 0 static assessment and proposed controls

Protect private context, credentials, local files, generated artifacts, accounts, and the authority to act. Trust the authenticated human for grants, validated configuration for policy, and backend guards for enforcement. Treat model output, imported plans, third-party tools, documents, web content, and retrieved memories as untrusted inputs. Preserve the distinction between a user's authority to read data and permission to transfer it.

## Observed enforcement and gaps

| Priority | Evidence and consequence | NEXUS-7 requirement |
| --- | --- | --- |
| High | `server/routes.py` can dispatch direct cloud streaming through `server/cloud_router.py` outside the wrapped inference engine. `GuardrailsEngine.stream` and `stream_full` deliver output before post-hoc scanning. | Require a destination-aware egress decision before transport. Route private data only to approved destinations. Enforce output inspection before sensitive content is released. Test direct chat, streaming, task, tool, and background extraction paths. |
| High | `server/approval_routes.py` checks whether a row exists and calls `ApprovalStore.update_status`. That update filters by ID, while pending expiry is managed separately. State/time checks are absent from the decision write. | Use an atomic pending-to-decision transition with expiry, authorized approver, principal, task, canonical action and parameter binding. Consume the decision at dispatch, recheck policy, and handle concurrent attempts and retries. |
| High | `ToolExecutor` enforces confirmation only when a tool declares it. The proactive queue is distinct. Capability checks and outbound guards are conditional on wiring. `CapabilitiesConfig` defaults disabled and `allowed_dirs` defaults empty for file tools. | Set default deny in the NEXUS-7 runtime. Require explicit task and connector grants, tight roots, a registry-backed allowlist, and a single audited dispatcher for privileged actions. Validate alternate entry points before enabling them. |
| High | Host subprocess helpers and the interpreter have environment, timeout, AST or resource controls on their respective paths. ContainerRunner disables networking and mounts approved paths read-only. Sandbox support is optional and initialization can fail. WasmRunner configures fuel and memory limits. | Require tested process/container/WASM isolation as appropriate to the workload, explicit mounts and output directories, no inherited secrets, network denial by default, resource limits, cleanup, and fail-closed behavior when the required sandbox is unavailable. |
| High | `WorkflowEngine`'s parallel deadline is applied after completion notification. The tool worker timeout cannot stop a function already executing. | Enforce deadlines at the actual I/O or worker boundary. Distinguish cancellation requested, execution stopped, and an outcome requiring reconciliation. Permit safe retries only with idempotency or verified absence of external effects. |
| Medium | `cli/serve.py` calls `check_bind_safety` and refuses keyless non-loopback bind. HTTP routes use conditional bearer middleware, and WebSockets authenticate at the handshake when configured. The app factory accepts an optional key. The browser and desktop have distinct API paths. | Keep early milestones local. Require authentication before remote access and verify every launcher, HTTP and WS path. Use explicit CORS origins and TLS on remote deployments. Test authentication separately from action authorization. |
| Medium | Tool-start events can carry argument data. Traces, memory stores, browser storage, and approvals have different retention and access paths. Scanners and recall filtering provide partial controls. | Define a safe event projection and retention per store. Keep prompts, raw tool I/O, secrets, and private artifacts out of default event payloads. Validate trace and API delivery. |
| Medium | Injection scanners, wrapped tool output, retrieval trust filters, and SSRF checks exist. Their effectiveness depends on configuration and the execution path. | Keep instructions and retrieved data structurally separate. Require independent schema, recipient, path and destination validation. Deliver minimal context and enforce policy outside the model. |

Priorities express architectural exposure based on source inspection. Runtime claims require regression and integration tests on the deployment path.

## Permission levels

| Level | Scope | Enforcement |
| --- | --- | --- |
| L0 Observe | Permitted nonsensitive status | Scoped read grant, ownership checks, safe response fields. |
| L1 Analyze | Process permitted inputs | Approved inputs and model destination, read-only context, rate limits. |
| L2 Create | Produce files or drafts | Approved workspace roots, artifact ownership, size limits, and safe file handling. |
| L3 Execute | Authorized reversible operations | Explicit scoped tool grant, deadline, isolation where needed, audit and replay protection. |
| L4 Sensitive | External communications, publishing, purchases, deletion, credential operations, sensitive data or actions | Explicit human decision for the bound action, short expiry, one-time consumption, audit and rejection on any mismatch. |

At intake authenticate the caller and bind the run to that principal. At planning validate requested scope and dependencies. At dispatch resolve canonical tool name, parameters, normalized paths, model and destination, and approval before calling any provider. At completion verify outputs, apply owner-scoped access, and record the minimum necessary audit metadata. Keep privilege changes and network egress auditable. Use existing capability, audit, rate limit, file and network primitives where they meet these requirements.

## Verification gates

- Phase 1 validates untrusted plan data and event redaction in process and at the CLI boundary. Proposed tool names and scopes are descriptive fields in this milestone and yield no execution authority.
- Before privileged execution, test absent and overbroad grants, cross-run and cross-principal decisions, expired and concurrent decisions, cancellation races, secret handling and argument redaction, canonical path scope, blocked destinations, and sandbox unavailability.
- Before cloud or remote access, test private context across direct and streaming inference, model fallback, embeddings, speech, background extraction, HTTP authentication and WebSocket handshakes. Use simulated providers in routine CI and controlled environments for live checks.
