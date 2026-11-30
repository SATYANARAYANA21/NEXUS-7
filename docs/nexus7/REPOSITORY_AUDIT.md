# OpenJarvis repository audit

Phase 0 · 30 November 2026

The Windows workspace contains a nested `OpenJarvis-main` source snapshot. Both the outer workspace and inner source directory returned “not a git repository.” This audit therefore identifies the supplied snapshot by path. A commit or upstream delta could not be established. No runtime source or upstream documentation was edited. The audit inventories repository areas and traces representative entry points from source. Integration and security findings are static unless the baseline table identifies a runtime check.

## Repository map and existing inventory

| Source area | What the snapshot provides |
| --- | --- |
| `src/openjarvis/cli/`, `sdk.py`, `system/`, `core/` | Click CLI and Python SDK, composition with `SystemBuilder` and `JarvisSystem`, shared dataclasses, registries, layered configuration, credentials, and event bus. |
| `intelligence/`, `engine/`, `learning/routing/` | Model catalog, hardware recommendations, engine discovery, multi-engine dispatch, local and cloud adapters, heuristic and learned routing. |
| `agents/`, `workflow/`, `scheduler/` | Base contracts, simple and tool-using agents, orchestrator, RLM, research, external coding integrations, managed runs, DAG workflows, and two scheduler families. |
| `tools/`, `mcp/`, `skills/`, `connectors/`, `channels/`, `a2a/` | Registered tools, external MCP and skill resolution, data and messaging integrations, and agent protocol interfaces. Treat optional integrations as source inventory pending environment-specific tests. |
| `tools/storage/`, `memory/`, `sessions/`, `prompt/` | Retrieval indexes, automatic fact extraction, conversation/session abstractions, and prompt and local memory-file composition. |
| `security/`, `sandbox/` | Inference scanning, capability and rate gates, event-driven audit, taint, sensitive path and outbound address checks, container and WASM code paths. |
| `server/`, `daemon/`, `speech/` | FastAPI and background services, SSE/WebSockets, local and cloud speech adapters, and voice recording/playback utilities. |
| `traces/`, `telemetry/`, `learning/`, `evals/`, `bench/`, `analytics/` | Trace collection and storage, performance and energy metrics, learning experiments, evaluation and benchmark harnesses, and analytics. |
| `operators/`, `recipes/`, `templates/`, `mining/` | Operator profiles, reusable workflows and templates, optional mining subsystem. |
| `frontend/`, `frontend/src-tauri/` | React/TypeScript, Vite, Tailwind, Zustand, and Tauri 2. The release workflow targets `frontend/src-tauri`. The top-level `desktop/` contains parallel assets. |
| `rust/`, `configs/`, `deploy/`, `scripts/`, `examples/`, `tests/`, `docs/`, `.github/workflows/` | Rust workspace and PyO3 bridge, TOML presets and personas, service/install and release assets, examples, tests by subsystem, documentation, and CI definitions. |

Python 3.11–3.13 and Apache-2.0 licensing are declared in `pyproject.toml`. The CLI entry point is `jarvis`. The build uses Hatch/VCS with a source snapshot fallback version and a separate Maturin build for `openjarvis_rust`. Python fallback availability varies by subsystem. `[server]` enables FastAPI, Uvicorn, Pydantic and multipart handling. Desktop source installs use the desktop extra and the `desktop-native` group when the native extension is required. Optional voice, browser, retrieval, provider and sandbox features carry separate dependencies. The frontend declares Node >=22.22 and npm >=11.19.0,<12. The Rust workspace pins 1.89.

## Agent lifecycle

1. For the system path, `system/builder.py` resolves config, registry implementations, engine, model, tools, memory, and runtime services. `system/orchestrator.py` optionally injects retrieved context, selects direct inference or a registered agent, and runs it with `AgentContext`. Its built-in special-case intent routing currently recognizes morning-digest phrases. The SDK has its own assembly/streaming paths in `sdk.py`.
2. For serving, `cli/serve.py` builds engine, security, memory and agent dependencies and calls `server/app.py:create_app`. `server/routes.py` handles each chat completion, translating messages, resolving model and execution path, and dispatching direct inference, agent, or tool-aware streaming. `AgentStreamBridge` connects synchronous agent work and streaming events where used.
3. Agents are registered by key. `agents/_stubs.py` defines `BaseAgent`, `ToolUsingAgent`, `AgentContext` and `AgentResult`. `agents/orchestrator.py` runs bounded model/tool turns with continuation handling and loop guards.
4. Managed agents use `agents/manager.py`, `agents/scheduler.py` and `agents/executor.py` to persist agent state, schedule and lock ticks, apply retry logic, resolve model and tools, and finalize output and traces. The general scheduled task path lives under `scheduler/`. These lifecycles coexist with interactive chat.
5. `workflow/graph.py` validates and orders dependency graphs. `workflow/engine.py` handles agents, tools, conditions, transforms, and bounded loop nodes. Independent nodes share bounded thread-pool stages. The engine currently collects futures with `as_completed` before calling `result(timeout=...)`, so that timeout does not bound a running stage. Single-node stages run inline, and a parallel stage's last completed node can determine final output.

## Tool execution lifecycle

`ToolRegistry` and `agents/tool_resolver.py` resolve tool instances and dependencies for an entry point. `ToolSpec` provides name, description, parameters, timeout, capabilities, and confirmation metadata. Model calls are translated to `ToolCall`, then `tools/_stubs.py:ToolExecutor.execute` resolves the allowlisted instance and decodes arguments. It evaluates configured rate limits, outbound checking, capability and taint policy, and required confirmation. It publishes events and invokes the tool via a bounded worker pool. It normalizes the outcome and tracks result taint. The timeout can cancel queued work, while already-running Python work may continue. Tool-specific providers handle their own I/O and original side effects. `security/runtime.py` wires policy to agents and offers an executor-backed path for direct operations. Full schema validation, approval coverage, and boundary wiring need verification per adapter.

`tools/approval_store.py`, `tools/proactive_tools.py`, `agents/proactive_agent.py`, and `server/approval_routes.py` implement a distinct proactive-action queue, permission memory, and approve/deny endpoints. This queue and `ToolExecutor`'s interactive confirmation callback are separate paths. [Security model](SECURITY_MODEL.md)

## Model routing flow

1. `core/config.py` loads runtime TOML, accepts compatibility aliases, expands security profiles, and provides hardware-based engine and model recommendations. The checked-in presets are under `configs/openjarvis/`.
2. `engine/_discovery.py` instantiates registered engines, checks health, and queries model availability. `intelligence/model_catalog.py` provides known model metadata. Builder/serve assembly selects an engine and initial model using its entry-point configuration and availability.
3. `engine/multi.py` maps available model IDs to engines and preserves known ownership on discovery failures. Explicit cloud-style model IDs have cloud dispatch logic. `learning/routing/` provides heuristic and learned policies, and managed ticks can select among available models. These hooks do not form a universal product policy.
4. `server/routes.py` resolves request model overrides. Direct streaming may use `server/cloud_router.py` and a direct Ollama fallback, while other paths call `InferenceEngine`. Document privacy and cloud consent must be enforced before each destination is entered.

## Memory architecture

| Store or context | Existing behavior |
| --- | --- |
| Document and knowledge retrieval | `tools/storage/` registers SQLite by default and includes BM25, FAISS, ColBERT, dense, hybrid, and knowledge-graph implementations. Ingestion and storage tools persist chunks, and `context.py` filters trusted results and selects context by score and budget. |
| Long-term facts | `memory/service.py` handles completed exchanges when enabled. `extractor.py` invokes a model for fact extraction. `memory/store.py` provides local JSONL storage and configurable capacity. Automatic extraction defaults off. |
| Conversation and prompt context | `AgentContext` holds conversation state, `sessions/` supports session and compression primitives, and `server/session_store.py` stores channel sessions in SQLite. React chat has separate browser localStorage persistence. `prompt/` composes prompt and local memory files where wired. |
| Operational records | Managed agent state, scheduled tasks, traces, and telemetry have separate stores. Product-wide retention, subject ownership, and deletion across these stores require design. |

## Frontend and backend communication

React mounts chat, dashboard, settings, onboarding, data sources, agents, and logs in `frontend/src/App.tsx`. State and browser persistence are in `lib/store.ts`. `lib/api.ts` resolves a base URL and supplies authenticated HTTP calls where used. Vite proxies `/v1`, `/api`, and `/health` in development, with WebSocket upgrades on `/v1`. The web build writes to `src/openjarvis/server/static`. The desktop build uses `frontend/dist`. `frontend/src-tauri/src/lib.rs` handles native commands, local process lifecycle, and API base discovery.

| Surface | Transport and backend |
| --- | --- |
| Chat and model actions | `components/Chat/InputArea.tsx` calls `lib/sse.ts` for JSON requests and SSE responses on `/v1/chat/completions`. Model operations under `/v1/models` are handled by `server/routes.py`. A separate `/v1/chat/stream` WebSocket is defined in `api_routes.py`. |
| Managed agents | REST under `/v1/managed-agents`, `/v1/templates`, and `/v1/tools` via `agent_manager_routes.py`. `lib/useAgentEvents.ts` subscribes to `/v1/agents/events` via `ws_bridge.py` when the relevant router is mounted. |
| Data, visibility, approvals | REST under `/v1/memory`, `/v1/sessions`, `/v1/traces`, `/v1/telemetry`, `/v1/skills`, and `/v1/approvals`. Connector uploads use `/v1/connectors/upload/ingest` and its files variant. |
| Research and health | `POST /api/research` streams research events. `/health`, `/v1/info` and `/v1/security/scan` expose status. Other server routers cover channels, webhooks, analytics, digest, feedback, and optimization. |
| Voice | `/v1/speech/transcribe`, `/v1/speech/synthesize`, and health routes in `server/api_routes.py`. The source includes Faster Whisper, OpenAI and Deepgram STT and local Kokoro and cloud TTS implementations. Device, language, and provider behavior remains unverified here. |

## Baseline on the supplied Windows host

| Check | Outcome |
| --- | --- |
| Static Python parse | 1,423 Python files under `src` and `tests` parsed with zero errors via Python 3.14.7's `ast.parse(feature_version=(3, 11))`. Grammar check only. |
| Frontend dependency-audit policy | `node --test scripts/check-audit.node-test.mjs` from `frontend` passed all 5 tests on Node v24.21.0. These tests use sample audit reports. |
| Frontend application tests and build | Ran `npm.cmd test` and `npm.cmd run build` with npm 11.19.0. Both stopped before executing application checks because `frontend/node_modules` was absent and Vitest and TypeScript were unavailable. |
| Python tests and lint | No project `.venv`, supported Python interpreter, `uv`, pytest or Ruff available in the inspected environment. The only discovered executable reported Python 3.14.7. Full runtime, lint, and coverage baseline pending. |
| Rust, Docker, desktop, live services | Cargo, rustc and Docker were absent from PATH. Native extension, sandbox, Tauri build, live model, cloud, and audio checks remain pending. Dependency vulnerability scans were not run. |

The repository provides `Makefile` targets for setup, native build, Ruff and pytest. CI includes Linux Python 3.11/3.12 with a 60% coverage floor, Windows 3.12/3.13 targeted and PyO3 checks, Rust Clippy/tests, frontend Vitest/typecheck/build/audit, and separate desktop and container lanes. The [roadmap](ROADMAP.md) records reproduction commands and Phase 1 gates.

## Gaps and priorities

Keep inference, registries, retrieval backends, tracing and the UI framework. Extend runtime composition with typed task and event contracts, explicit routing and permission adapters, and a supervisor. Product gaps include durable task lifecycle and progress, capability and privacy policy, secure action approval, end-to-end cancellation, independent verification, artifact lifecycle, and consistent memory controls. Multilingual voice, vision, and office/media integrations require capability and output validation before they can be advertised. The highest-priority runtime risks are egress paths outside a common policy, expired approval state transitions, weak isolation assumptions, and deadlines that do not stop work. [Security model](SECURITY_MODEL.md)
