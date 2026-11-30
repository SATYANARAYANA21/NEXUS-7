"""Versioned NEXUS-7 contracts and offline validation."""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from enum import Enum
from graphlib import CycleError, TopologicalSorter
from typing import TypeAlias
from uuid import uuid4

from openjarvis.core.events import EventBus, EventType

SCHEMA_VERSION = 1
MAX_PLAN_BYTES = 256 * 1024
MAX_TASKS = 128
MAX_TIMEOUT_SECONDS = 3600
MAX_COLLECTION = 128
MAX_DEPTH = 12
MAX_TEXT = 4096
_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}")
JSONValue: TypeAlias = (
    str | int | float | bool | None | list["JSONValue"] | dict[str, "JSONValue"]
)


class InspectionError(Exception):
    """An error whose code and message are safe to display."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class PermissionLevel(str, Enum):
    OBSERVE = "L0"
    ANALYZE = "L1"
    CREATE = "L2"
    EXECUTE = "L3"
    SENSITIVE = "L4"


class TaskStatus(str, Enum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class VerificationStatus(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class InspectionLimits:
    max_tasks: int
    max_timeout_seconds: int

    def __post_init__(self) -> None:
        _integer(self.max_tasks, "max_tasks", MAX_TASKS)
        _integer(self.max_timeout_seconds, "max_timeout_seconds", MAX_TIMEOUT_SECONDS)


@dataclass(frozen=True, slots=True)
class TaskDefinition:
    task_id: str
    objective: str
    dependencies: tuple[str, ...]
    permissions: tuple[PermissionLevel, ...]
    output_contract: str
    timeout_seconds: int
    capability: str | None = None
    agent_id: str | None = None
    parent_task_id: str | None = None
    input_references: tuple[str, ...] = ()
    requested_tools: tuple[str, ...] = ()
    max_attempts: int = 1


@dataclass(frozen=True, slots=True)
class ExecutionPlan:
    schema_version: int
    plan_id: str
    objective: str
    tasks: tuple[TaskDefinition, ...]
    conversation_id: str | None
    metadata: dict[str, JSONValue]


@dataclass(frozen=True, slots=True)
class TaskResult:
    """Transport contract for future execution adapters."""

    schema_version: int
    task_id: str
    status: TaskStatus
    summary: str
    structured_output: dict[str, JSONValue]
    agent_id: str | None = None
    artifact_references: tuple[str, ...] = ()
    citations: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    execution_metrics: dict[str, int | float] | None = None

    @classmethod
    def from_payload(cls, payload: object) -> TaskResult:
        _check_json_tree(payload)
        fields = _object(
            payload,
            "result",
            required=("schema_version", "task_id", "status", "summary"),
            optional=(
                "structured_output",
                "agent_id",
                "artifact_references",
                "citations",
                "warnings",
                "errors",
                "verification_status",
                "execution_metrics",
            ),
        )
        _check_version(fields["schema_version"])
        try:
            status = TaskStatus(fields["status"])
        except ValueError:
            raise InspectionError(
                "invalid_status",
                "result.status must be succeeded, failed or cancelled.",
            ) from None
        try:
            verification = VerificationStatus(
                fields.get("verification_status", "unverified")
            )
        except ValueError:
            raise InspectionError(
                "invalid_verification",
                "result.verification_status must be unverified, verified or rejected.",
            ) from None
        metrics = fields.get("execution_metrics")
        execution_metrics = None
        if metrics is not None:
            execution_metrics = {}
            for key, value in _mapping(metrics, "result.execution_metrics").items():
                if type(value) not in (int, float) or value < 0:
                    raise InspectionError(
                        "invalid_metric",
                        "Execution metrics must be nonnegative numbers.",
                    )
                execution_metrics[_identifier(key, "execution metric name")] = value
        return cls(
            schema_version=SCHEMA_VERSION,
            task_id=_identifier(fields["task_id"], "result.task_id"),
            status=status,
            summary=_text(fields["summary"], "result.summary"),
            structured_output=_mapping(
                fields.get("structured_output", {}), "result.structured_output"
            ),
            agent_id=_optional_identifier(fields, "agent_id", "result"),
            artifact_references=_strings(
                fields.get("artifact_references", []), "result.artifact_references"
            ),
            citations=_strings(fields.get("citations", []), "result.citations"),
            warnings=_strings(fields.get("warnings", []), "result.warnings"),
            errors=_strings(fields.get("errors", []), "result.errors"),
            verification_status=verification,
            execution_metrics=execution_metrics,
        )


@dataclass(frozen=True, slots=True)
class InspectionResult:
    inspection_id: str
    schema_version: int
    task_count: int

    def safe_payload(self) -> dict[str, str | int]:
        """Project only generated values and approved structural metadata."""
        return {
            "event_version": 1,
            "inspection_id": self.inspection_id,
            "schema_version": self.schema_version,
            "task_count": self.task_count,
            "outcome": "valid",
        }


def _mapping(value: object, location: str) -> dict[str, JSONValue]:
    if type(value) is not dict:
        raise InspectionError("invalid_type", f"{location} must be an object.")
    return value


def _object(
    value: object,
    location: str,
    *,
    required: tuple[str, ...],
    optional: tuple[str, ...],
) -> dict[str, JSONValue]:
    fields = _mapping(value, location)
    missing = [field for field in required if field not in fields]
    if missing:
        raise InspectionError(
            "missing_field",
            f"{location} is missing required fields: {', '.join(missing)}.",
        )
    if fields.keys() - set(required) - set(optional):
        allowed = ", ".join((*required, *optional))
        raise InspectionError(
            "unknown_field",
            f"{location} contains an unknown field. Allowed fields: {allowed}.",
        )
    return fields


def _text(value: object, location: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InspectionError("invalid_type", f"{location} must be a nonblank string.")
    return value


def _identifier(value: object, location: str) -> str:
    if not isinstance(value, str) or _IDENTIFIER.fullmatch(value) is None:
        raise InspectionError(
            "invalid_identifier",
            f"{location} must contain 1 to 64 identifier characters.",
        )
    return value


def _optional_identifier(
    fields: dict[str, JSONValue], key: str, location: str
) -> str | None:
    value = fields.get(key)
    return None if value is None else _identifier(value, f"{location}.{key}")


def _array(value: object, location: str) -> list[JSONValue]:
    if type(value) is not list:
        raise InspectionError("invalid_type", f"{location} must be an array.")
    return value


def _strings(value: object, location: str) -> tuple[str, ...]:
    return tuple(
        _text(item, f"{location}[{index}]")
        for index, item in enumerate(_array(value, location))
    )


def _integer(value: object, location: str, ceiling: int) -> int:
    if type(value) is not int or not 1 <= value <= ceiling:
        raise InspectionError(
            "invalid_limit", f"{location} must be an integer from 1 to {ceiling}."
        )
    return value


def _check_version(value: object) -> None:
    if type(value) is not int or value != SCHEMA_VERSION:
        raise InspectionError(
            "unsupported_version",
            f"schema_version must be the integer {SCHEMA_VERSION}.",
        )


def _check_json_tree(payload: object) -> None:
    pending = [(payload, 0)]
    while pending:
        value, depth = pending.pop()
        if depth > MAX_DEPTH:
            raise InspectionError(
                "plan_depth", f"Input nesting exceeds {MAX_DEPTH} levels."
            )
        if type(value) in (dict, list) and len(value) > MAX_COLLECTION:
            raise InspectionError(
                "collection_size",
                f"Arrays and objects may contain up to {MAX_COLLECTION} items.",
            )
        if type(value) is dict:
            for key, item in value.items():
                if type(key) is not str or len(key) > MAX_TEXT:
                    raise InspectionError(
                        "invalid_key", "Object keys must be bounded strings."
                    )
                pending.append((item, depth + 1))
        elif type(value) is list:
            pending.extend((item, depth + 1) for item in value)
        elif type(value) is str:
            if len(value) > MAX_TEXT:
                raise InspectionError(
                    "text_size", f"Strings may contain up to {MAX_TEXT} characters."
                )
        elif type(value) is float:
            if not math.isfinite(value):
                raise InspectionError("invalid_number", "JSON numbers must be finite.")
        elif value is not None and type(value) not in (bool, int):
            raise InspectionError("invalid_type", "Use JSON-compatible values.")


def _unique_json_object(pairs: list[tuple[str, JSONValue]]) -> dict[str, JSONValue]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise InspectionError("duplicate_field", "A JSON object repeats a field name.")
    return fields


def _parse_task(
    value: JSONValue, index: int, limits: InspectionLimits
) -> TaskDefinition:
    location = f"tasks[{index}]"
    fields = _object(
        value,
        location,
        required=(
            "task_id",
            "objective",
            "dependencies",
            "permissions",
            "output_contract",
            "timeout_seconds",
        ),
        optional=(
            "capability",
            "agent_id",
            "parent_task_id",
            "input_references",
            "requested_tools",
            "max_attempts",
        ),
    )
    dependencies = tuple(
        _identifier(item, f"{location}.dependencies[{dep_index}]")
        for dep_index, item in enumerate(
            _array(fields["dependencies"], f"{location}.dependencies")
        )
    )
    permission_values = _array(fields["permissions"], f"{location}.permissions")
    try:
        permissions = tuple(PermissionLevel(item) for item in permission_values)
    except ValueError:
        raise InspectionError(
            "invalid_permission",
            f"{location}.permissions must contain only L0 through L4.",
        ) from None
    if len(set(permissions)) != len(permissions):
        raise InspectionError(
            "duplicate_permission", f"{location}.permissions contains duplicates."
        )
    if len(set(dependencies)) != len(dependencies):
        raise InspectionError(
            "duplicate_dependency", f"{location}.dependencies contains duplicates."
        )
    return TaskDefinition(
        task_id=_identifier(fields["task_id"], f"{location}.task_id"),
        objective=_text(fields["objective"], f"{location}.objective"),
        dependencies=dependencies,
        permissions=permissions,
        output_contract=_text(fields["output_contract"], f"{location}.output_contract"),
        timeout_seconds=_integer(
            fields["timeout_seconds"],
            f"{location}.timeout_seconds",
            limits.max_timeout_seconds,
        ),
        capability=_optional_identifier(fields, "capability", location),
        agent_id=_optional_identifier(fields, "agent_id", location),
        parent_task_id=_optional_identifier(fields, "parent_task_id", location),
        input_references=_strings(
            fields.get("input_references", []), f"{location}.input_references"
        ),
        requested_tools=_strings(
            fields.get("requested_tools", []), f"{location}.requested_tools"
        ),
        max_attempts=_integer(
            fields.get("max_attempts", 1), f"{location}.max_attempts", 5
        ),
    )


def _check_links(tasks: tuple[TaskDefinition, ...]) -> None:
    task_ids = {task.task_id for task in tasks}
    if len(task_ids) != len(tasks):
        raise InspectionError(
            "duplicate_task", "Each task_id must be unique within the plan."
        )
    for index, task in enumerate(tasks):
        if set(task.dependencies) - task_ids:
            raise InspectionError(
                "unknown_dependency",
                f"tasks[{index}].dependencies refers to an unknown task.",
            )
        if task.parent_task_id is not None and task.parent_task_id not in task_ids:
            raise InspectionError(
                "unknown_parent",
                f"tasks[{index}].parent_task_id refers to an unknown task.",
            )
    for name, graph in (
        ("dependency", {task.task_id: task.dependencies for task in tasks}),
        (
            "parent",
            {
                task.task_id: (task.parent_task_id,) if task.parent_task_id else ()
                for task in tasks
            },
        ),
    ):
        try:
            TopologicalSorter(graph).prepare()
        except CycleError:
            raise InspectionError(
                f"{name}_cycle", f"The task {name} graph contains a cycle."
            ) from None


def parse_plan(raw: bytes, limits: InspectionLimits) -> ExecutionPlan:
    """Decode a bounded UTF-8 JSON plan and validate its structure."""
    if len(raw) > MAX_PLAN_BYTES:
        raise InspectionError("plan_size", f"Plan exceeds {MAX_PLAN_BYTES} bytes.")
    try:
        payload = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_json_object)
    except RecursionError:
        raise InspectionError(
            "plan_depth", f"Input nesting exceeds {MAX_DEPTH} levels."
        ) from None
    except ValueError:
        raise InspectionError(
            "plan_format", "Expected a valid UTF-8 JSON plan on stdin."
        ) from None
    _check_json_tree(payload)
    fields = _object(
        payload,
        "plan",
        required=("schema_version", "plan_id", "objective", "tasks"),
        optional=("conversation_id", "metadata"),
    )
    _check_version(fields["schema_version"])
    definitions = _array(fields["tasks"], "tasks")
    if not 1 <= len(definitions) <= limits.max_tasks:
        raise InspectionError(
            "task_count", f"The plan must contain 1 to {limits.max_tasks} tasks."
        )
    tasks = tuple(
        _parse_task(value, index, limits) for index, value in enumerate(definitions)
    )
    _check_links(tasks)
    return ExecutionPlan(
        schema_version=SCHEMA_VERSION,
        plan_id=_identifier(fields["plan_id"], "plan.plan_id"),
        objective=_text(fields["objective"], "plan.objective"),
        tasks=tasks,
        conversation_id=_optional_identifier(fields, "conversation_id", "plan"),
        metadata=_mapping(fields.get("metadata", {}), "plan.metadata"),
    )


def inspect_plan(
    raw: bytes, limits: InspectionLimits, *, bus: EventBus
) -> InspectionResult:
    """Validate the plan and publish one safe event through the supplied bus."""
    plan = parse_plan(raw, limits)
    result = InspectionResult(uuid4().hex, plan.schema_version, len(plan.tasks))
    try:
        bus.publish(EventType.NEXUS7_PLAN_VALIDATED, result.safe_payload())
    except Exception:
        raise InspectionError(
            "event_publication",
            "The plan passed validation, but its event could not be published.",
        ) from None
    return result
