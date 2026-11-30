# NEXUS-7 engineering roadmap

Phase 0 is the foundation audit. The project owner approved Phase 1, Milestone 1. [Audit](REPOSITORY_AUDIT.md)

## Phase 1 milestone

Milestone 1 adds `nexus7 inspect --config PATH` as an opt-in CLI. It validates a versioned plan from stdin and publishes a safe inspection event through OpenJarvis's `EventBus`. The TOML sets a task count limit, timeout ceiling, and schema version. The command returns a JSON summary or a structured error. The package provides contracts for plans, tasks, results, and events.

### Milestone 1 file scope

| Path | Change |
| --- | --- |
| `pyproject.toml` | Register the additional `nexus7` console script. Retain the existing entry points, dependencies, and versioning. |
| `src/openjarvis/core/events.py` | Add the `NEXUS7_PLAN_VALIDATED` event category to the existing Python enum. |
| `src/openjarvis/nexus7/__init__.py` | Add the product package. |
| `src/openjarvis/nexus7/config.py` | Load the explicitly selected TOML and enforce Phase 1 validation bounds. |
| `src/openjarvis/nexus7/contracts.py` | Define versioned typed plans, tasks, results, statuses, errors and events with strict decoding and plan validation. |
| `src/openjarvis/nexus7/cli.py` | Add the inspect command, JSON and exit-code boundary, and event publication through injected OpenJarvis `EventBus`. |
| `configs/nexus7/config.toml` | Provide a local example configuration for the inspector. |
| `tests/nexus7/test_contracts.py` | Cover contract round trips, malformed types, invalid references, dependency and parent cycles, and bounds. |
| `tests/nexus7/test_cli.py` | Cover command routing, config and input failures, JSON output, event projection, and absence of side effects using controlled fixtures. |
| `docs/nexus7/ROADMAP.md` | Record the CLI usage with a runnable example and capture the milestone verification results. |

Reuse the existing `EventBus` implementation and publish through an inspector-owned bus. Verify existing CLI packaging, imports, and CI behavior before adding any further hooks.

### Phase 1 acceptance criteria

1. Installing the project on a supported Python provides both `jarvis` and `nexus7`. Existing `jarvis --version` and relevant CLI tests pass.
2. The documented stdin/TOML example validates offline. It returns deterministic summary fields and a versioned event with a generated inspection ID and outcome. A real OpenJarvis event-bus subscriber receives the same safe event payload in the integration test.
3. Task and result contracts round-trip. Unsupported schema versions, wrong types, invalid status or scope, duplicate IDs, unknown links, cycles, and size or timeout violations fail with stable actionable errors and a nonzero CLI status.
4. Validation never grants authority from a supplied permission scope. Tests demonstrate that inspection invokes no provider, dispatcher, scheduler, or persistent store. Event projections exclude raw input, secrets, and tool arguments.
5. Targeted tests and lint pass, and the relevant upstream tests pass on the supported baseline. Record commands, versions, actual results, and explicitly identify any environment-dependent lane left unverified.

## Usage and contracts

Run this example from the OpenJarvis source root after installing the package. The console entry works with any explicitly supplied local TOML file. The repository sample lives outside the installed wheel.

```powershell
@'
{
  "schema_version": 1,
  "plan_id": "example",
  "objective": "Review the brief",
  "tasks": [
    {
      "task_id": "review",
      "objective": "Summarize key points",
      "dependencies": [],
      "permissions": ["L1"],
      "output_contract": "brief-review.v1",
      "timeout_seconds": 30
    }
  ]
}
'@ | nexus7 inspect --config configs/nexus7/config.toml
```

| Contract | Version 1 fields and rules |
| --- | --- |
| TOML settings | Exactly `schema_version = 1`, `max_tasks` (1–128), and `max_timeout_seconds` (1–3600). The sample selects 64 tasks and 300 seconds. |
| JSON plan | Required `schema_version`, `plan_id`, `objective`, and nonempty `tasks`. Optional `conversation_id` and `metadata` object. |
| Task | Required `task_id`, `objective`, `dependencies`, `permissions`, `output_contract`, and `timeout_seconds`. Optional `capability`, `agent_id`, `parent_task_id`, `input_references`, `requested_tools`, and `max_attempts` (1–5, default 1). Dependencies and parents must reference existing tasks and are checked for cycles independently. The permission list may be empty or contain unique levels L0–L4. |
| Task result | Version, task ID, status and summary are required. Optional agent, structured output, artifact references, citations, warnings, errors, verification status and nonnegative execution metrics support future adapters. Status values are `succeeded`, `failed`, and `cancelled`. Verification values are `unverified`, `verified`, and `rejected`. |
| Inspection event and stdout | `nexus7.plan_validated` emits `event_version` (1), `schema_version` (1), `inspection_id` (random UUIDv4 in hex), `task_count`, and `outcome` (`valid`). The same field set appears on stdout. |

Version 1 rejects unknown fields in fixed schema objects and duplicate JSON keys. Use the plan's `metadata` and result's `structured_output` objects for extensible JSON data. JSON is UTF-8 and limited to 256 KiB, nesting depth 12, 128 entries per array or object, and 4,096 characters per string. The TOML is UTF-8 and limited to 4 KiB. IDs are 1–64 ASCII identifier characters. These contracts treat references and requested tools as opaque data. Lifecycle transitions, actual attempts, artifact resolution and permission enforcement belong to later execution milestones.

Exit code 0 indicates successful validation and local publication. Exit code 1 indicates a read, parse, validation, or publication error, reported to stderr as JSON with `error.code` and `error.message`. Exit code 2 indicates a Click usage error. OpenJarvis's EventBus isolates observer exceptions. The CLI owns its in-process bus, and programmatic callers can pass a bus to `inspect_config` or `inspect_plan` to observe the event.

`contracts.py` defines and validates data and builds the event allowlist. `config.py` handles the bounded TOML and plan-stream reads. `cli.py` handles Click and terminal output. Inspection performs no model, agent, tool, browser, scheduler, or application network calls and writes no application files. Use an already local file and a local stdin source. The Windows path guard rejects explicit UNC/device paths, mapped remote drives, alternate streams, and detected redirect/recall attributes. The inspector relies on the OS for filesystem placement and concurrent namespace changes. An embedding application's subscribers and interpreter import caches are outside the inspector's application I/O boundary.

## Validation commands

Run from the inner source root in a supported setup. Use the repository's CI lanes for release checks and coverage. Python 3.12 is the recommended common Windows baseline.

```powershell
uv sync --python 3.12 --extra dev --extra server --extra inference-cloud --extra framework-comparison
uv run maturin develop --manifest-path rust/crates/openjarvis-python/Cargo.toml
uv run python -c "import openjarvis_rust"
uv run jarvis --version
uv run ruff check src/ tests/
uv run ruff format --check src/ tests/
uv run pytest tests/core tests/cli tests/agents tests/security tests/server tests/workflow -q -m "not live and not cloud and not hub"
uv run pytest tests/ -n auto -q --tb=short -m "not live and not cloud and not hub" --cov=openjarvis --cov-report=term-missing --cov-fail-under=60
```

For Milestone 1, validate the console entry and contract suite.

```powershell
uv run nexus7 --help
uv run pytest tests/nexus7 -q
```

Run frontend checks from `frontend/`, using the npm version declared by the package.

```powershell
npm.cmd ci
node --test scripts/check-audit.node-test.mjs
npm.cmd test
npx.cmd tsc --noEmit
npm.cmd run build
```

Run `cargo clippy --workspace --all-targets -- -D warnings` and `cargo test --workspace` from `rust/`. Follow `.github/workflows/desktop.yml` for platform Tauri build prerequisites and release checks. From `frontend/`, validate the desktop web bundle with `npm.cmd run build:tauri` and run `cargo test --manifest-path src-tauri/Cargo.toml` once the platform toolchain is available. Use the Docker and live marker lanes only with their engines, providers, test credentials, devices, or hardware available.

### Milestone 1 verification on Windows

The milestone was tested with CPython 3.12.16, uv 0.13.10, and Ruff 0.17.5. The table shows the arguments passed to the validation executables. The initial test runs used source plus cached dependency archives on `PYTHONPATH` while the locked environment was being installed.

| Command | Observed result |
| --- | --- |
| `python -B -m pytest -p no:cacheprovider --confcutdir=tests/nexus7 tests/nexus7 -q` | 72 passed. Includes CLI startup auditing, event allowlisting and suppression, Windows path guards, and schema bounds. |
| `python -B -m pytest -p no:cacheprovider tests/nexus7 tests/core/test_events.py tests/cli/test_cli.py -q -m "not live and not cloud and not hub"` | 105 passed both with cached dependencies and in the final locked environment. The locked run took 14.54 seconds. Three existing analytics consent tests reported a Click deprecation warning. Pytest-asyncio also reported an unset existing fixture scope setting at startup. |
| `ruff check --no-cache src/openjarvis/nexus7 src/openjarvis/core/events.py tests/nexus7` and `ruff format --no-cache --check src/openjarvis/nexus7 src/openjarvis/core/events.py tests/nexus7` | Passed after applying Ruff's import ordering to two changed files. Seven files checked for formatting. |
| `ruff check --no-cache src/ tests/` and `ruff format --no-cache --check src/ tests/` | Passed. Ruff reported 1,443 files already formatted. |
| `uv python install 3.12 --no-bin` | The restricted attempt failed DNS. The approved retry installed CPython 3.12.16 in a temporary location. |
| `uv sync --locked --python 3.12 --no-dev --extra dev --extra server` | Passed. Installed 85 packages, including the editable OpenJarvis project, into a temporary environment using the existing lockfile. |
| `uv build --offline --python $runtimeNexus --wheel --out-dir $distNexus` | Passed. Built `openjarvis-0.0.0+unknown-py3-none-any.whl`. The version is the configured fallback for a source snapshot without Git metadata. |
| `uv venv --offline --python $runtimeNexus $wheelEnvNexus`, `python -m ensurepip`, and `python -m pip --disable-pip-version-check install --no-index --no-deps openjarvis-0.0.0+unknown-py3-none-any.whl` | Passed in a fresh temporary environment. Verified the imported OpenJarvis package came from the installed wheel. The preceding sandbox-only install via uv failed to handle the sandbox path, and a sandbox-only launcher run after pip installation exited before help. The verification retry used a normal Windows temporary path. |
| `nexus7 inspect --help` and the piped `nexus7 inspect --config configs/nexus7/config.toml` example above | Passed using the installed wheel launcher and locally available locked dependencies. Inspection returned `outcome: valid`, version 1, and one task. |
| `jarvis --version` and `jarvis --help` | Passed using the installed wheel launcher. Reported `0.0.0+unknown` and included `ask`, `chat`, and `serve`. |
| `git status --short`, `git rev-parse --verify HEAD`, `git remote -v`, and `git diff --stat` | Blocked because the supplied source snapshot has no Git metadata. Reviewed the ten-file change set directly. |

The milestone scope affects Python and packaging. Frontend, native, live-provider, and deployment lanes were outside this verification run.

## Subsequent increments

| Phase | Deliverable and exit evidence |
| --- | --- |
| 2 · JARVIS intelligence | One bounded, read-only request runs from validated plan to verified result. Tests cover invalid plans, timeouts, cancellation and truthful progress. |
| 3 · Specialist network | JARVIS, FRIDAY, ULTRON, SENTINEL, and ARCHIVE resolve by capability. A controlled test proves sequential and bounded parallel work plus independent review. |
| 4 · Tools and automation | Add approved browser, file, code, document and scheduler adapters. Exercise denial, expiration, concurrent approval, idempotency and fail-closed isolation. |
| 5 · Memory | Add inspectable, scoped preference, project, and document memory. Test recall, provenance, retention and deletion across supported stores. |
| 6 · Voice and multimodal | Ship push-to-talk first, followed by tested multilingual speech and configured vision/media. Test device and provider failure and privacy behavior. |
| 7 · Product experience | Add agent, task, memory, automation and artifact views from authoritative backend state. Test accessibility, reconnect, approvals and artifact integrity. |
| 8 · Desktop | Extend Tauri with scoped system integration. Verify supported OS lifecycle, authentication, permissions and packaging. |
| 9 · Evaluation | Set measured baselines for task success, routing and planning quality, reliability, latency, cost, memory retrieval and policy enforcement. Compare against recorded runs. |
