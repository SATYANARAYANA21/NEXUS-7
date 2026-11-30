"""Read the explicitly selected local validation configuration."""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import BinaryIO

import tomllib

from openjarvis.core.events import EventBus
from openjarvis.nexus7.contracts import (
    MAX_PLAN_BYTES,
    SCHEMA_VERSION,
    InspectionError,
    InspectionLimits,
    InspectionResult,
    inspect_plan,
)

MAX_CONFIG_BYTES = 4096
_NAME_SURROGATE = 0x20000000
_RECALL_ON_OPEN = 0x00040000
_RECALL_ON_DATA_ACCESS = 0x00400000


def _check_windows_path(path: Path) -> None:
    import ctypes

    # Explicit remote drives and UNC/device paths are outside offline inspection.
    if (
        path.drive.startswith("\\\\")
        or any(":" in part for part in path.parts[1:])
        or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 5, 6)
    ):
        raise InspectionError("config_read", "Use a local configuration file.")
    for component in (*reversed(path.parents), path):
        info = component.lstat()
        # A name-surrogate reparse point (such as a junction) may redirect
        # to a remote path. Offline or recall-on-access content may hydrate.
        recall_flags = (
            stat.FILE_ATTRIBUTE_OFFLINE | _RECALL_ON_OPEN | _RECALL_ON_DATA_ACCESS
        )
        if (
            info.st_reparse_tag & _NAME_SURROGATE
            or info.st_file_attributes & recall_flags
        ):
            raise InspectionError(
                "config_read", "Use a locally available configuration file."
            )


def load_config(path: Path) -> InspectionLimits:
    """Read one bounded TOML file without loading OpenJarvis runtime settings."""
    try:
        path = Path(os.path.abspath(path))
        if os.name == "nt":
            _check_windows_path(path)
        if not stat.S_ISREG(path.stat().st_mode):
            raise InspectionError("config_read", "Use a regular configuration file.")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise InspectionError(
                    "config_read", "Use a regular configuration file."
                )
            raw = stream.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError:
        raise InspectionError(
            "config_missing", "Configuration file was not found."
        ) from None
    except (OSError, ValueError):
        raise InspectionError(
            "config_read", "Cannot read the configuration file."
        ) from None
    if len(raw) > MAX_CONFIG_BYTES:
        raise InspectionError(
            "config_size", f"Configuration exceeds {MAX_CONFIG_BYTES} bytes."
        )
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        raise InspectionError(
            "config_format", "Expected a valid UTF-8 TOML file."
        ) from None

    if set(data) != {"schema_version", "max_tasks", "max_timeout_seconds"}:
        raise InspectionError(
            "config_fields",
            "Set exactly schema_version, max_tasks and max_timeout_seconds.",
        )
    if (
        type(data["schema_version"]) is not int
        or data["schema_version"] != SCHEMA_VERSION
    ):
        raise InspectionError(
            "config_version", f"Set schema_version to {SCHEMA_VERSION}."
        )
    try:
        return InspectionLimits(data["max_tasks"], data["max_timeout_seconds"])
    except InspectionError as exc:
        raise InspectionError("config_limits", str(exc)) from None


def inspect_config(
    path: Path, plan_stream: BinaryIO, *, bus: EventBus
) -> InspectionResult:
    """Load settings and inspect the bounded input stream independently of the CLI."""
    limits = load_config(path)
    try:
        raw = plan_stream.read(MAX_PLAN_BYTES + 1)
    except OSError:
        raise InspectionError("plan_read", "Cannot read the plan from stdin.") from None
    return inspect_plan(raw, limits, bus=bus)
