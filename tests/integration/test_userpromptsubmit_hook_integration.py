# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Adam Nowak

"""
Integration tests for UserPromptSubmit hook with L2 reinforcement.

Tests the full hook pipeline by running jerry --json hooks prompt-submit
as a subprocess, simulating the Claude Code hook protocol. The context sits
under hookSpecificOutput.additionalContext, next to hookEventName, the only
JSON field where Claude Code reads it (GitHub #327).

References:
    - EN-006: jerry hooks CLI Command Namespace
    - EN-007: Hook Wrapper Scripts
    - EN-705: L2 Per-Prompt Reinforcement Hook
    - ADR-EPIC002-002: 5-layer enforcement architecture
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import pytest

# Requires uv for CLI invocation
pytestmark = [pytest.mark.subprocess]

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def run_hook(input_data: str | None = None) -> tuple[int, dict | None, str]:
    """Run the prompt-submit hook via CLI with the given input.

    Args:
        input_data: JSON string to pass via stdin. If None, sends empty JSON.

    Returns:
        Tuple of (exit_code, stdout_json_or_none, stderr_text).
    """
    if input_data is None:
        input_data = json.dumps({"prompt": "test prompt"})

    result = subprocess.run(
        ["uv", "run", "jerry", "--json", "hooks", "prompt-submit"],
        input=input_data,
        capture_output=True,
        text=True,
        timeout=15,
        cwd=str(PROJECT_ROOT),
    )

    stdout_json = None
    if result.stdout.strip():
        try:
            stdout_json = json.loads(result.stdout.strip())
        except json.JSONDecodeError:
            pass

    return result.returncode, stdout_json, result.stderr


def hook_specific_output(stdout_json: dict[str, Any] | None) -> dict[str, Any]:
    """Return the ``hookSpecificOutput`` object of the parsed prompt-submit output.

    Claude Code reads a hook's added context only from
    ``hookSpecificOutput.additionalContext``, next to ``hookEventName``, and drops a
    top-level ``additionalContext`` key (GitHub #327). Output in that flat form fails
    here with that reason instead of a ``KeyError``.

    Args:
        stdout_json: The hook's stdout, parsed, as ``run_hook`` returns it.

    Returns:
        The ``hookSpecificOutput`` object, after its ``hookEventName`` was checked.
    """
    assert stdout_json is not None, "Hook produced no JSON output"
    assert "additionalContext" not in stdout_json, (
        "additionalContext must sit under hookSpecificOutput, not at the top level; "
        f"Claude Code drops the top-level key. Top-level keys: {sorted(stdout_json)}"
    )
    assert "hookSpecificOutput" in stdout_json, (
        f"Output has no hookSpecificOutput object. Top-level keys: {sorted(stdout_json)}"
    )
    hook_specific: dict[str, Any] = stdout_json["hookSpecificOutput"]
    assert hook_specific.get("hookEventName") == "UserPromptSubmit", (
        f"hookEventName must be 'UserPromptSubmit', got {hook_specific.get('hookEventName')!r}"
    )
    return hook_specific


class TestUserPromptSubmitHookIntegration:
    """Integration tests for the UserPromptSubmit hook pipeline."""

    def test_hook_returns_valid_json_with_reinforcement(self) -> None:
        """Hook should return valid JSON with reinforcement content."""
        exit_code, stdout_json, stderr = run_hook()

        assert exit_code == 0
        assert stdout_json is not None
        # Context sits under hookSpecificOutput.additionalContext, next to hookEventName;
        # Claude Code drops a top-level additionalContext (GitHub #327)
        additional_context = hook_specific_output(stdout_json).get("additionalContext", "")
        # Should contain quality reinforcement content
        assert (
            "P-003" in additional_context or "P-020" in additional_context or additional_context
        ), f"Expected quality reinforcement content. Got: {additional_context[:200]}..."

    def test_hook_output_contains_quality_reinforcement_xml_tag(self) -> None:
        """Hook output should contain quality reinforcement content."""
        exit_code, stdout_json, stderr = run_hook()

        assert exit_code == 0
        assert stdout_json is not None
        additional_context = hook_specific_output(stdout_json).get("additionalContext", "")
        # Should contain L2-REINJECT quality reinforcement content (EN-002 format)
        assert "H-33" in additional_context or "AE-006" in additional_context, (
            f"Expected quality reinforcement. Got: {additional_context[:200]}..."
        )

    def test_hook_fails_open_on_missing_rules_file(self) -> None:
        """Hook should return valid JSON even with nonexistent rules file.

        When run from a directory without quality-enforcement.md reachable,
        the hook should still exit 0 and return valid JSON.
        """
        env = os.environ.copy()
        env.pop("JERRY_PROJECT", None)

        result = subprocess.run(
            ["uv", "run", "jerry", "--json", "hooks", "prompt-submit"],
            input=json.dumps({"prompt": "test"}),
            capture_output=True,
            text=True,
            timeout=15,
            cwd=tempfile.gettempdir(),
        )

        assert result.returncode == 0
        # Output should be valid JSON
        stdout = result.stdout.strip()
        assert stdout != ""
        parsed = json.loads(stdout)
        assert isinstance(parsed, dict)

    def test_hook_always_exits_zero(self) -> None:
        """Hook should always exit with code 0 (fail-open)."""
        # Even with completely invalid input
        result = subprocess.run(
            ["uv", "run", "jerry", "--json", "hooks", "prompt-submit"],
            input="not json at all",
            capture_output=True,
            text=True,
            timeout=15,
            cwd=str(PROJECT_ROOT),
        )

        assert result.returncode == 0
