"""Schema, graph and bounds tests for the offline inspection contracts."""

import json
from dataclasses import asdict

import pytest

from openjarvis.nexus7.contracts import (
    MAX_COLLECTION,
    MAX_DEPTH,
    MAX_PLAN_BYTES,
    MAX_TASKS,
    MAX_TEXT,
    MAX_TIMEOUT_SECONDS,
    InspectionError,
    InspectionLimits,
    PermissionLevel,
    TaskResult,
    TaskStatus,
    VerificationStatus,
    parse_plan,
)

LIMITS = InspectionLimits(max_tasks=2, max_timeout_seconds=30)


@pytest.fixture
def payload() -> dict:
    first = {
        "task_id": "review",
        "objective": "Review the brief",
        "dependencies": [],
        "permissions": ["L0", "L1"],
        "output_contract": "brief-review.v1",
        "timeout_seconds": 30,
    }
    second = {
        **first,
        "task_id": "summarize",
        "dependencies": ["review"],
        "parent_task_id": "review",
        "agent_id": "jarvis",
        "capability": "summarize",
        "input_references": ["brief:example"],
        "requested_tools": ["calculator"],
        "max_attempts": 2,
    }
    return {
        "schema_version": 1,
        "plan_id": "example-plan",
        "objective": "Summarize the brief",
        "tasks": [first, second],
        "metadata": {"tags": ["offline"], "options": {"draft": True}},
    }


def test_valid_plan_round_trip(payload):
    plan = parse_plan(json.dumps(payload).encode(), LIMITS)
    assert plan.plan_id == "example-plan"
    assert plan.tasks[0].permissions == (
        PermissionLevel.OBSERVE,
        PermissionLevel.ANALYZE,
    )
    assert plan.tasks[1].parent_task_id == "review"
    assert parse_plan(json.dumps(asdict(plan)).encode(), LIMITS) == plan


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("schema_version", 2, "unsupported_version"),
        ("schema_version", True, "unsupported_version"),
        ("plan_id", "space here", "invalid_identifier"),
        ("objective", [], "invalid_type"),
        ("objective", " ", "invalid_type"),
        ("tasks", {}, "invalid_type"),
        ("tasks", [], "task_count"),
        ("metadata", [], "invalid_type"),
        ("metadata", {"number": float("inf")}, "invalid_number"),
        ("private-unknown-key", "private-value", "unknown_field"),
    ],
)
def test_invalid_plan_fields(payload, field, value, code):
    payload[field] = value
    assert_plan_error(json.dumps(payload).encode(), code)


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("task_id", "summarize", "duplicate_task"),
        ("dependencies", ["absent"], "unknown_dependency"),
        ("dependencies", ["summarize"], "dependency_cycle"),
        ("dependencies", ["summarize", "summarize"], "duplicate_dependency"),
        ("parent_task_id", "absent", "unknown_parent"),
        ("parent_task_id", "summarize", "parent_cycle"),
        ("permissions", ["L5"], "invalid_permission"),
        ("permissions", [1], "invalid_permission"),
        ("permissions", ["L0", "L0"], "duplicate_permission"),
        ("permissions", "L0", "invalid_type"),
        ("timeout_seconds", 31, "invalid_limit"),
        ("timeout_seconds", False, "invalid_limit"),
        ("max_attempts", 0, "invalid_limit"),
        ("output_contract", {}, "invalid_type"),
        ("requested_tools", [1], "invalid_type"),
        ("unknown", "private", "unknown_field"),
    ],
)
def test_invalid_task_fields(payload, field, value, code):
    payload["tasks"][0][field] = value
    assert_plan_error(json.dumps(payload).encode(), code)


@pytest.mark.parametrize("field", ["schema_version", "objective", "plan_id", "tasks"])
def test_missing_plan_fields(payload, field):
    payload.pop(field)
    assert_plan_error(json.dumps(payload).encode(), "missing_field")


def test_missing_task_field(payload):
    payload["tasks"][0].pop("permissions")
    assert_plan_error(json.dumps(payload).encode(), "missing_field")


def test_task_ceiling(payload):
    payload["tasks"].append({**payload["tasks"][0], "task_id": "one-too-many"})
    assert_plan_error(json.dumps(payload).encode(), "task_count")


@pytest.mark.parametrize(
    ("max_tasks", "max_timeout"),
    [(0, 1), (True, 1), (MAX_TASKS + 1, 1), (1, MAX_TIMEOUT_SECONDS + 1)],
)
def test_programmatic_limits_enforce_hard_bounds(max_tasks, max_timeout):
    with pytest.raises(InspectionError) as error:
        InspectionLimits(max_tasks, max_timeout)
    assert error.value.code == "invalid_limit"


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        (b"", "plan_format"),
        (b"\xff", "plan_format"),
        (b'{"a": {"secret": 1, "secret": 2}}', "duplicate_field"),
        (b" " * (MAX_PLAN_BYTES + 1), "plan_size"),
        (b"[" * (MAX_DEPTH + 1) + b"0" + b"]" * (MAX_DEPTH + 1), "plan_depth"),
        (json.dumps([0] * (MAX_COLLECTION + 1)).encode(), "collection_size"),
        (json.dumps("A" * (MAX_TEXT + 1)).encode(), "text_size"),
    ],
)
def test_invalid_json_limits(raw, code):
    assert_plan_error(raw, code)


def test_task_result_round_trip():
    result = TaskResult.from_payload(
        {
            "schema_version": 1,
            "task_id": "review",
            "status": "succeeded",
            "summary": "Review complete",
            "structured_output": {"score": 3},
            "citations": ["example:1"],
            "verification_status": "verified",
            "execution_metrics": {"duration_seconds": 0.5},
        }
    )
    assert result.status is TaskStatus.SUCCEEDED
    assert result.verification_status is VerificationStatus.VERIFIED
    assert TaskResult.from_payload(json.loads(json.dumps(asdict(result)))) == result


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("status", "other", "invalid_status"),
        ("verification_status", "other", "invalid_verification"),
        ("execution_metrics", {"duration": -1}, "invalid_metric"),
        ("execution_metrics", {"duration": True}, "invalid_metric"),
    ],
)
def test_task_result_rejects_invalid_fields(field, value, code):
    record = {
        "schema_version": 1,
        "task_id": "review",
        "status": "succeeded",
        "summary": "Review",
        field: value,
    }
    with pytest.raises(InspectionError) as error:
        TaskResult.from_payload(record)
    assert error.value.code == code


def assert_plan_error(raw, code):
    with pytest.raises(InspectionError) as error:
        parse_plan(raw, LIMITS)
    assert error.value.code == code
