# NEXUS-7 master architecture

**The Unified Intelligence Network** · Architecture proposal for Phase 0 review

NEXUS-7 will extend OpenJarvis as a modular monolith. JARVIS will own the lifecycle of user requests that need planning, delegation, supervision, and verification. Existing OpenJarvis chat, SDK, channel, and desktop entry points remain available throughout the rollout. [Repository audit](REPOSITORY_AUDIT.md)

## Runtime boundaries

```mermaid
flowchart TD
    UI["Existing CLI, FastAPI, React and Tauri"]
    Domain["NEXUS-7 task, result and event contracts"]
    Plan["JARVIS intent and planner"]
    Run["Supervisor, policy checks and cancellation"]
    Verify["Output validation and response composition"]
    Adapters["OpenJarvis agents, engines, tools and memory"]
    Records["Task state, artifacts and audit records"]
    UI --> Domain
    Domain --> Plan --> Run --> Verify --> UI
    Run --> Adapters
    Run --> Records
    Verify --> Records
```

Phase 1 introduces the contracts and a CLI plan inspector. The planner, supervisor, public API, and specialist adapters enter in later phases. Keep `openjarvis.nexus7` independent of frontend and provider SDKs. Compose adapters at the application boundary. Each adapter receives explicitly resolved dependencies and a task-scoped grant.

| Boundary | Reuse as shipped | NEXUS-7 work |
| --- | --- | --- |
| Agent and skill discovery | `AgentRegistry`, `ToolRegistry`, `SkillRegistry`, `BaseAgent`, `AgentContext`, `AgentResult` | Associate roles with actual registered implementations, available capabilities, required tools, and runtime health. |
| Models | `InferenceEngine`, engine discovery, model catalog, routing-policy interface | Filter approved destinations by privacy, capability, and availability before ranking by cost, latency, and quality. Persist the route decision. |
| Tool execution | `BaseTool`, `ToolSpec`, `ToolExecutor`, resolver, security gate primitives | Enforce action-specific scope and approvals at dispatch, including direct adapters. Gate outputs and audit only approved metadata. |
| Workflow | `WorkflowGraph` and graph ordering, existing scheduler and managed-agent interfaces | Adapt workflow execution only after deadline and deterministic-result behavior are verified. Own task-state transitions and cancellation at the supervisor boundary. |
| Memory | Retrieval and fact-store interfaces, existing local providers, context builders | Add scoped retrieval, provenance, consent, retention, and deletion across relevant stores before automatic recall. |
| Observability | `EventBus`, trace and telemetry sinks | Publish versioned task events correlated by run/task, with safe summaries. Durable state will be the source for reconnect and history. |
| UI and desktop | React, FastAPI and current Tauri process lifecycle | Add task, artifact, and approval views after the underlying APIs and policies exist. |

## Task and result contracts

- A task identifies its run, task, parent task, conversation, agent, and capability. It records objective, description or instructions, input context and artifact references, dependencies, requested tools, permission scope, output schema, retry policy, deadline or timeout, and current status.
- A result names the task and agent, status, summary, structured output, artifact references, citations, warnings, errors, verification status, and execution metrics. State transitions and attempt records preserve prior result or error information. Artifact references carry identity, workspace ownership and media type, and resolve to verified files once an artifact store is introduced.
- Plans require unique IDs, existing dependencies and parents, acyclic relationships, and bounded size. Version the envelope and validate the task, result, and event boundary at deserialization. Treat output-schema references and all model-proposed fields as data. Resolve registered validators explicitly before any execution.
- Start a run with sequential, read-only or explicitly authorized local work. Introduce bounded parallel workers, hierarchy, separate reviewer tasks, research synthesis, and resumable approvals after lifecycle invariants are tested. A task reaches completion only after its result meets its contract. Apply idempotency to retriable side effects and use deterministic terminal-task selection.
- Compose one response with the verified outcome, relevant sources and artifacts, partial failures, and pending approvals. Expose observed transitions rather than inferred percent completion.

## Specialist rollout

| Role | Capability and integration direction |
| --- | --- |
| JARVIS | Plan, route, supervise, and compose results in the product layer. |
| FRIDAY | Research with existing search, browser, and deep-research components after egress and provenance checks. |
| ULTRON | Code analysis, generation, and testing. Run authorized code only through verified isolation. |
| SENTINEL | Validate contracts, source claims, and outputs. Couple safety decisions to deterministic backend gates. |
| ARCHIVE | Use retrieval and fact stores for scoped knowledge and user-approved preferences. |
| VISION | Route images and extracted frames to configured vision-capable models. |
| EDITH | Create and validate real documents, spreadsheets, and presentations through artifact adapters. |
| NOVA | Integrate dedicated image and media providers according to supported operations. |
| CORTANA | Build on STT, TTS, and staged voice sessions with explicit audio egress policy. |
| ATLAS | Run data preparation, analysis, and visualization in scoped execution environments. |
| ORACLE | Decompose and synthesize complex work. Measure against task and reasoning evaluations. |

For the reviewed first milestone and exact change surface, see the [roadmap](ROADMAP.md). For permission and trust boundaries, see the [security model](SECURITY_MODEL.md).
