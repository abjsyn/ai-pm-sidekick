#!/usr/bin/env python3
"""Shared path resolution helpers decoupling Plugin Root from Workspace Root."""
from __future__ import annotations

import argparse
import os
from pathlib import Path

__all__ = [
    "get_plugin_root",
    "get_workspace_dir",
    "get_plugin_data_dir",
    "add_workspace_arg",
]


def get_plugin_root() -> Path:
    """Return the read-only plugin/harness root containing templates, skills, frameworks, and dist."""
    return Path(__file__).resolve().parent.parent


def get_workspace_dir(cli_arg: str | None = None) -> Path:
    """Resolve the user workspace directory (--workspace -> PM_SIDEKICK_WORKSPACE -> cwd)."""
    if cli_arg is not None and str(cli_arg).strip() != "":
        return Path(str(cli_arg).strip()).expanduser().resolve()
    env_workspace = os.environ.get("PM_SIDEKICK_WORKSPACE")
    if env_workspace is not None and env_workspace.strip() != "":
        return Path(env_workspace.strip()).expanduser().resolve()
    return Path.cwd().resolve()


def get_plugin_data_dir() -> Path:
    """Resolve the plugin data directory (PLUGIN_DATA -> ~/.ai-pm-sidekick)."""
    env_data = os.environ.get("PLUGIN_DATA")
    if env_data is not None and env_data.strip() != "":
        return Path(env_data.strip()).expanduser().resolve()
    return (Path.home() / ".ai-pm-sidekick").resolve()


def add_workspace_arg(parser: argparse.ArgumentParser) -> argparse.Action:
    """Register the optional --workspace CLI argument on an argparse parser."""
    return parser.add_argument(
        "--workspace",
        type=str,
        default=None,
        help="Target user workspace directory (overrides PM_SIDEKICK_WORKSPACE; defaults to current working directory).",
    )
