# NEXUS-7 architecture decisions

Proposed for review with the Phase 0 audit. [Roadmap](ROADMAP.md)

## ADR-001 · Extend the OpenJarvis modular monolith

Keep product contracts and orchestration under `openjarvis.nexus7`. Use OpenJarvis's inference interface, registries, tool gates, storage abstractions and event bus. A separate framework would create another lifecycle and policy boundary. Upstream composition remains in place while product adapters are introduced only when a milestone needs them.

## ADR-002 · Keep graph validation and run supervision distinct

Reuse existing graph primitives when their invariants match the product contracts. Own task lifecycle and verification in the product layer. Existing WorkflowEngine execution is a candidate adapter after its deadline behavior and terminal output selection are verified. A graph establishes dependency order, while run state governs approvals, events, cancellation, recovery and result verification.

## ADR-003 · Start with a versioned contract and opt-in inspection

Use a separate console entry point in the existing package to exercise real serialization, validation and event publication. This provides an integration seam with low compatibility risk. A chat or frontend hook in the same milestone would enlarge the change surface before run state and access policy exist. Keep runtime request handling in the later phase that implements supervision.

## ADR-004 · Make authorization and egress backend responsibilities

Use OpenJarvis primitives behind a task-scoped dispatch boundary. Privileged approvals must be atomic, expiring and bound to the exact action. Enable providers by configured data/destination policy before ranking. A review agent can reject output, while deterministic policy remains authoritative. Validate compatibility and policy enforcement separately for legacy entry points and product adapters. [Security model](SECURITY_MODEL.md)

## ADR-005 · Keep persistence layered and events minimal

Reuse SQLite-backed stores and retrieval/fact interfaces as appropriate. When durable task state is needed, use an owned, versioned task store with explicit retention. Start with in-process events through OpenJarvis's bus. Add durable replay when the supervisor and UI require reconnect and history. Persist a safe projection and resolve private artifacts through owner-scoped references.
