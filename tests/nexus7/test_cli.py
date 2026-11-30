"""Inspect at the local file, event bus, and CLI boundaries."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import UUID

import pytest
import tomllib
from click.testing import CliRunner

from openjarvis.core.events import EventBus, EventType
from openjarvis.nexus7.cli import main
from openjarvis.nexus7.config import MAX_CONFIG_BYTES, inspect_config, load_config
from openjarvis.nexus7.contracts import MAX_PLAN_BYTES, InspectionError

REPO_ROOT = Path(__file__).resolve().parents[2]
SECRET = "private-credential-marker"
PLAN = json.dumps(
    {
        "schema_version": 1,
        "plan_id": SECRET,
        "objective": SECRET,
        "metadata": {SECRET: SECRET},
        "tasks": [
            {
                "task_id": SECRET,
                "objective": SECRET,
                "dependencies": [],
                "permissions": ["L4"],
                "input_references": [SECRET],
                "output_contract": SECRET,
                "requested_tools": ["shell_exec"],
                "timeout_seconds": 10,
            }
        ],
    }
).encode()
SETTINGS = b"schema_version = 1\nmax_tasks = 2\nmax_timeout_seconds = 10\n"


@pytest.fixture
def config_path(tmp_path):
    path = tmp_path / "config.toml"
    path.write_bytes(SETTINGS)
    return path


def test_event_subscriber_receives_only_projected_metadata(config_path):
    bus = EventBus(record_history=True)
    subscriber = Mock()
    bus.subscribe(EventType.NEXUS7_PLAN_VALIDATED, subscriber)
    result = inspect_config(config_path, io.BytesIO(PLAN), bus=bus)
    (event,) = bus.history
    subscriber.assert_called_once_with(event)
    assert event.event_type.value == "nexus7.plan_validated"
    assert (
        event.data
        == result.safe_payload()
        == {
            "event_version": 1,
            "inspection_id": result.inspection_id,
            "schema_version": 1,
            "task_count": 1,
            "outcome": "valid",
        }
    )
    assert UUID(result.inspection_id).version == 4
    assert SECRET not in json.dumps(event.data)


def test_invalid_plan_does_not_publish(config_path):
    bus = EventBus(record_history=True)
    with pytest.raises(InspectionError, match="valid UTF-8 JSON"):
        inspect_config(config_path, io.BytesIO(b"{"), bus=bus)
    assert not bus.history


def test_plan_stream_read_is_bounded_and_errors_are_safe(config_path):
    stream = Mock(spec=io.BytesIO)
    stream.read.side_effect = OSError(SECRET)
    bus = EventBus(record_history=True)
    with pytest.raises(InspectionError) as error:
        inspect_config(config_path, stream, bus=bus)
    stream.read.assert_called_once_with(MAX_PLAN_BYTES + 1)
    assert error.value.code == "plan_read"
    assert SECRET not in str(error.value)
    assert not bus.history


def test_publication_error_fails_safely(config_path, monkeypatch):
    bus = EventBus()
    monkeypatch.setattr(bus, "publish", Mock(side_effect=OSError(SECRET)))
    with pytest.raises(InspectionError) as error:
        inspect_config(config_path, io.BytesIO(PLAN), bus=bus)
    assert error.value.code == "event_publication"
    assert SECRET not in str(error.value)


def test_broken_observer_does_not_stop_other_subscribers(config_path):
    bus = EventBus()
    downstream = Mock()
    bus.subscribe(
        EventType.NEXUS7_PLAN_VALIDATED, Mock(side_effect=RuntimeError("test"))
    )
    bus.subscribe(EventType.NEXUS7_PLAN_VALIDATED, downstream)
    result = inspect_config(config_path, io.BytesIO(PLAN), bus=bus)
    downstream.assert_called_once()
    assert downstream.call_args.args[0].data == result.safe_payload()


def test_unreadable_file_is_reported(config_path, monkeypatch):
    from openjarvis.nexus7 import config

    monkeypatch.setattr(config.os, "open", Mock(side_effect=PermissionError(SECRET)))
    with pytest.raises(InspectionError) as error:
        load_config(config_path)
    assert error.value.code == "config_read"
    assert SECRET not in str(error.value)


@pytest.mark.skipif(os.name != "nt", reason="Windows path forms")
@pytest.mark.parametrize("path", [r"\\host\share\x.toml", r"C:\local.toml:hidden"])
def test_windows_remote_and_stream_paths_are_rejected_before_stat(path, monkeypatch):
    real_stat, real_lstat = os.stat, os.lstat
    visited = []

    def watch(operation):
        def tracked(target, *args, **kwargs):
            if isinstance(target, (str, os.PathLike)) and os.fspath(target) == path:
                visited.append(target)
                raise AssertionError("configuration path reached the filesystem")
            return operation(target, *args, **kwargs)

        return tracked

    monkeypatch.setattr(os, "stat", watch(real_stat))
    monkeypatch.setattr(os, "lstat", watch(real_lstat))
    result = CliRunner().invoke(main, ["inspect", "--config", path], input=PLAN)
    assert result.exit_code == 1
    assert json.loads(result.output)["error"]["code"] == "config_read"
    assert not visited


@pytest.mark.skipif(os.name != "nt", reason="Windows drive and file attributes")
def test_windows_mapped_drive_is_rejected(config_path, monkeypatch):
    import ctypes

    monkeypatch.setattr(ctypes.windll.kernel32, "GetDriveTypeW", Mock(return_value=4))
    probe = Mock(side_effect=AssertionError("remote drive reached the filesystem"))
    monkeypatch.setattr(Path, "lstat", probe)
    with pytest.raises(InspectionError) as error:
        load_config(config_path)
    assert error.value.code == "config_read"
    probe.assert_not_called()


@pytest.mark.skipif(os.name != "nt", reason="Windows drive and file attributes")
@pytest.mark.parametrize(("tag", "attributes"), [(0xA0000003, 0), (0, 0x00400000)])
def test_windows_redirected_or_offline_ancestor_is_rejected(
    config_path, monkeypatch, tag, attributes
):
    original = Path.lstat

    def pretend(path):
        if path == config_path.parent:
            return SimpleNamespace(st_reparse_tag=tag, st_file_attributes=attributes)
        return original(path)

    monkeypatch.setattr(Path, "lstat", pretend)
    with pytest.raises(InspectionError) as error:
        load_config(config_path)
    assert error.value.code == "config_read"


@pytest.mark.parametrize(
    ("contents", "code"),
    [
        (b"private-credential-marker = [", "config_format"),
        (b"\xff", "config_format"),
        (b" " * (MAX_CONFIG_BYTES + 1), "config_size"),
        (SETTINGS + b"private-credential-marker = true\n", "config_fields"),
        (
            SETTINGS.replace(b"schema_version = 1", b"schema_version = 2"),
            "config_version",
        ),
        (SETTINGS.replace(b"max_tasks = 2", b"max_tasks = true"), "config_limits"),
        (
            SETTINGS.replace(b"max_timeout_seconds = 10", b"max_timeout_seconds = 0"),
            "config_limits",
        ),
    ],
)
def test_bad_configuration(config_path, contents, code):
    config_path.write_bytes(contents)
    result = CliRunner().invoke(
        main, ["inspect", "--config", str(config_path)], input=PLAN
    )
    assert result.exit_code == 1
    assert json.loads(result.output)["error"]["code"] == code
    assert SECRET not in result.output


def test_console_scripts_and_help():
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    scripts = project["project"]["scripts"]
    assert scripts["jarvis"] == "openjarvis.cli:main"
    assert scripts["nexus7"] == "openjarvis.nexus7.cli:main"
    group_help = CliRunner().invoke(main, ["--help"])
    command_help = CliRunner().invoke(main, ["inspect", "--help"])
    assert group_help.exit_code == command_help.exit_code == 0
    assert "inspect" in group_help.output
    assert "--config" in command_help.output
    assert "stdin" in command_help.output


def test_valid_cli_with_repository_config():
    path = REPO_ROOT / "configs" / "nexus7" / "config.toml"
    result = CliRunner().invoke(main, ["inspect", "--config", str(path)], input=PLAN)
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["outcome"] == "valid"
    assert SECRET not in result.output


def test_invalid_cli_plan_reports_safe_error(config_path):
    raw = PLAN.replace(b'"L4"', json.dumps(SECRET).encode())
    result = CliRunner().invoke(
        main, ["inspect", "--config", str(config_path)], input=raw
    )
    assert result.exit_code == 1
    error = json.loads(result.output)["error"]
    assert error["code"] == "invalid_permission"
    assert "tasks[0].permissions" in error["message"]
    assert SECRET not in result.output


def test_missing_option_and_missing_file(tmp_path):
    runner = CliRunner()
    missing_option = runner.invoke(main, ["inspect"])
    assert missing_option.exit_code == 2
    assert "Missing option '--config'" in missing_option.output
    path = tmp_path / f"{SECRET}.toml"
    result = runner.invoke(main, ["inspect", "--config", str(path)], input=PLAN)
    assert result.exit_code == 1
    assert json.loads(result.output)["error"]["code"] == "config_missing"
    assert SECRET not in result.output


def test_inspection_does_not_cross_runtime_boundaries(config_path):
    # Install the non-removable audit hook in a child process. The profile
    # catches calls into already-imported integrations as well as new imports.
    script = """
import os
import sys

path = sys.argv[1]
forbidden = (
    "openjarvis.engine", "openjarvis.agents", "openjarvis.tools",
    "openjarvis.scheduler", "openjarvis.sdk", "openjarvis.system",
    "openai", "anthropic", "httpx", "playwright",
)
violations = []
reads = []
checking_cli = False

def audit(event, args):
    if event == "open":
        target, mode, flags = args
        if isinstance(target, int) and mode == "r":
            return
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
            violations.append(event)
        elif checking_cli:
            if target != path:
                violations.append((event, target))
            else:
                reads.append(target)
    elif event == "import" and args[0].startswith(forbidden):
        violations.append(event)
    elif event.startswith(("socket.", "subprocess.", "os.system", "os.spawn")):
        violations.append(event)
    elif event in {"os.mkdir", "os.remove", "os.rename", "os.rmdir", "os.truncate"}:
        violations.append(event)

def profile(frame, event, arg):
    if event == "call" and frame.f_globals.get("__name__", "").startswith(forbidden):
        violations.append(frame.f_globals["__name__"])

sys.addaudithook(audit)
sys.setprofile(profile)
try:
    from openjarvis.nexus7.cli import main
    if os.name == "nt":
        import ctypes
    checking_cli = True
    main.main(args=["inspect", "--config", path], standalone_mode=False)
finally:
    sys.setprofile(None)
assert not violations, violations
assert reads == [path], reads
"""
    paths = [str(REPO_ROOT / "src")]
    if parent_path := os.environ.get("PYTHONPATH"):
        paths.append(parent_path)
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(paths)}
    result = subprocess.run(
        [sys.executable, "-B", "-c", script, str(config_path)],
        env=env,
        input=PLAN,
        capture_output=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr.decode()
    assert json.loads(result.stdout)["task_count"] == 1
