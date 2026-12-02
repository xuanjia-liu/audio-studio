"""The Claude Code plugin in plugin/: manifests, the launcher and the session check."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / "plugin"
LAUNCHER = PLUGIN / "bin" / "audio-studio-mcp"
CHECK = PLUGIN / "hooks" / "check-install.sh"

needs_sh = pytest.mark.skipif(sys.platform == "win32" or shutil.which("sh") is None,
                              reason="the launcher is a POSIX sh script")


def test_marketplace_points_at_the_plugin():
    market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    manifest = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    [entry] = market["plugins"]
    assert entry["name"] == manifest["name"] == "audio-studio"
    assert (REPO / entry["source"]).resolve() == PLUGIN


def test_mcp_and_hooks_run_scripts_that_exist():
    server = json.loads((PLUGIN / ".mcp.json").read_text(encoding="utf-8"))["mcpServers"]["audio-studio"]
    assert server["args"] == ["${CLAUDE_PLUGIN_ROOT}/bin/audio-studio-mcp"]
    hooks = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    [command] = [h["command"] for group in hooks["SessionStart"] for h in group["hooks"]]
    assert "${CLAUDE_PLUGIN_ROOT}/hooks/check-install.sh" in command
    assert LAUNCHER.is_file()
    assert CHECK.is_file()


def run(script: Path, home: Path, *args: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "AUDIO_STUDIO_HOME": str(home)}
    return subprocess.run(["sh", str(script), *args], env=env, capture_output=True, text=True,
                          timeout=10, check=False)


def fake_install(home: Path) -> None:
    bin_dir = home / ".venv" / "bin"
    bin_dir.mkdir(parents=True)
    server = bin_dir / "audio-studio-mcp"
    server.write_text('#!/bin/sh\necho "server $*"\n', encoding="utf-8")
    server.chmod(0o755)


@needs_sh
def test_launcher_without_an_install_points_to_setup(tmp_path):
    result = run(LAUNCHER, tmp_path / "missing")
    assert result.returncode == 1
    assert "/audio-studio:setup" in result.stderr
    assert result.stdout == ""


@needs_sh
def test_launcher_runs_the_installed_server_with_its_arguments(tmp_path):
    fake_install(tmp_path)
    result = run(LAUNCHER, tmp_path, "--ui", "8790")
    assert result.returncode == 0
    assert result.stdout.strip() == "server --ui 8790"


@needs_sh
def test_session_check_speaks_only_when_nothing_is_installed(tmp_path):
    missing = run(CHECK, tmp_path / "missing")
    assert missing.returncode == 0
    assert "audio-studio:setup" in missing.stdout

    fake_install(tmp_path)
    installed = run(CHECK, tmp_path)
    assert installed.returncode == 0
    assert installed.stdout == ""
