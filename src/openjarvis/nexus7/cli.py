"""Click entry point for offline NEXUS-7 inspection."""

import json
import sys
from pathlib import Path

import click

from openjarvis.core.events import EventBus
from openjarvis.nexus7.config import inspect_config
from openjarvis.nexus7.contracts import InspectionError


@click.group()
def main() -> None:
    """NEXUS-7 — The Unified Intelligence Network."""


@main.command()
@click.option(
    "--config",
    required=True,
    metavar="PATH",
    help="Local TOML validation settings.",
)
def inspect(config: str) -> None:
    """Validate a JARVIS execution plan supplied as UTF-8 JSON on stdin."""
    try:
        stdin = getattr(sys.stdin, "buffer", None)
        if stdin is None:
            raise InspectionError("plan_read", "A binary stdin stream is required.")
        result = inspect_config(Path(config), stdin, bus=EventBus())
    except InspectionError as exc:
        click.echo(
            json.dumps({"error": {"code": exc.code, "message": str(exc)}}),
            err=True,
        )
        raise click.exceptions.Exit(1) from None
    click.echo(json.dumps(result.safe_payload()))


if __name__ == "__main__":
    main()
