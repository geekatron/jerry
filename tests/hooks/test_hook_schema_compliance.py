# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Adam Nowak

"""Tests for hook output schema compliance.

Validates that:
1. All JSON Schema files are valid draft 2020-12 schemas
2. Known-good hook outputs validate against their schemas
3. Known-bad hook outputs are correctly rejected
4. Live hook script outputs conform to their schemas
5. The real SessionStart and UserPromptSubmit handlers, built through the bootstrap
   wiring and run in-process, print JSON that conforms to their schemas and keeps
   their context text under hookSpecificOutput.additionalContext

References:
    - BUG-002 / TASK-005: Hook schema validation pytest tests
    - GitHub #327: both handlers printed a top-level additionalContext, which Claude Code
      drops; the schemas describe hookSpecificOutput.additionalContext
    - schemas/hooks/: 8 JSON Schema files for hook outputs
    - scripts/validate_schemas.py: Standalone validation script (pattern reused here)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = PROJECT_ROOT / "schemas" / "hooks"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
HOOKS_DIR = PROJECT_ROOT / "hooks"

SCHEMA_FILES = [
    "hook-output-base.schema.json",
    "session-start-output.schema.json",
    "user-prompt-submit-output.schema.json",
    "pre-tool-use-output.schema.json",
    "post-tool-use-output.schema.json",
    "stop-output.schema.json",
    "subagent-stop-output.schema.json",
    "permission-request-output.schema.json",
]

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def all_schemas() -> dict[str, dict[str, Any]]:
    """Load all schema files and return as dict keyed by filename."""
    schemas: dict[str, dict[str, Any]] = {}
    for fname in SCHEMA_FILES:
        fpath = SCHEMA_DIR / fname
        with open(fpath) as f:
            schemas[fname] = json.load(f)
    return schemas


@pytest.fixture(scope="module")
def schema_registry(all_schemas: dict[str, dict[str, Any]]) -> Registry:
    """Build a referencing Registry for $ref resolution across schemas."""
    resources: list[tuple[str, Resource]] = []
    for fname, schema in all_schemas.items():
        resource = Resource.from_contents(schema, default_specification=DRAFT202012)
        schema_id = schema.get("$id", fname)
        resources.append((schema_id, resource))
        if schema_id != fname:
            resources.append((fname, resource))
    return Registry().with_resources(resources)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def validate_instance(
    instance: dict[str, Any],
    schema: dict[str, Any],
    registry: Registry,
) -> list[str]:
    """Validate an instance against a schema, returning a list of error strings."""
    validator = Draft202012Validator(schema, registry=registry)
    return [f"{err.json_path}: {err.message}" for err in validator.iter_errors(instance)]


def run_hook_script(
    script_path: Path,
    input_data: dict[str, Any],
    *,
    timeout: int = 15,
) -> tuple[int, dict[str, Any] | None, str]:
    """Run a hook script as a subprocess and return (exit_code, stdout_json, stderr).

    Args:
        script_path: Path to the hook script.
        input_data: JSON-serialisable dict to send on stdin.
        timeout: Max seconds to wait for the subprocess.

    Returns:
        Tuple of (exit_code, parsed_stdout_json_or_None, stderr_text).
    """
    result = subprocess.run(
        [sys.executable, str(script_path)],
        input=json.dumps(input_data),
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(PROJECT_ROOT),
    )

    stdout_json: dict[str, Any] | None = None
    if result.stdout.strip():
        try:
            stdout_json = json.loads(result.stdout.strip())
        except json.JSONDecodeError:
            pass

    return result.returncode, stdout_json, result.stderr


# =============================================================================
# TestSchemaSyntax
# =============================================================================


class TestSchemaSyntax:
    """Each schema file is valid JSON Schema draft 2020-12 and refs resolve."""

    @pytest.mark.parametrize("schema_file", SCHEMA_FILES)
    def test_schema_is_valid_draft_2020_12(
        self,
        schema_file: str,
        all_schemas: dict[str, dict[str, Any]],
    ) -> None:
        """Schema file must be a valid JSON Schema draft 2020-12 document."""
        schema = all_schemas[schema_file]
        Draft202012Validator.check_schema(schema)

    @pytest.mark.parametrize(
        "schema_file",
        [f for f in SCHEMA_FILES if f != "hook-output-base.schema.json"],
    )
    def test_ref_references_resolve(
        self,
        schema_file: str,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """All $ref references in the schema must resolve against the registry."""
        schema = all_schemas[schema_file]
        # Creating a validator and calling iter_errors on a minimal valid-ish
        # instance exercises $ref resolution; if a $ref is broken the validator
        # raises RefResolutionError on construction or iteration.
        validator = Draft202012Validator(schema, registry=schema_registry)
        # Simply instantiate and iterate; we do not care about the validation
        # outcome here -- only that no resolution errors occur.
        list(validator.iter_errors({}))


# =============================================================================
# TestKnownGoodOutputs
# =============================================================================


class TestKnownGoodOutputs:
    """Known-good hook outputs must validate against their respective schemas."""

    def test_session_start_good(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """SessionStart with systemMessage + hookSpecificOutput validates."""
        instance: dict[str, Any] = {
            "systemMessage": "Jerry Framework: PROJ-001 active. Quality gates set.",
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": "<project-context>\nProjectActive: PROJ-001\n</project-context>",
            },
        }
        errors = validate_instance(
            instance,
            all_schemas["session-start-output.schema.json"],
            schema_registry,
        )
        assert errors == [], f"Unexpected validation errors: {errors}"

    def test_user_prompt_submit_good(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """UserPromptSubmit with hookEventName + additionalContext validates."""
        instance: dict[str, Any] = {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": "<quality-reinforcement>\nrule content\n</quality-reinforcement>",
            },
        }
        errors = validate_instance(
            instance,
            all_schemas["user-prompt-submit-output.schema.json"],
            schema_registry,
        )
        assert errors == [], f"Unexpected validation errors: {errors}"

    def test_pre_tool_use_allow_good(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """PreToolUse allow decision validates."""
        instance: dict[str, Any] = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "allow",
            },
        }
        errors = validate_instance(
            instance,
            all_schemas["pre-tool-use-output.schema.json"],
            schema_registry,
        )
        assert errors == [], f"Unexpected validation errors: {errors}"

    def test_pre_tool_use_deny_good(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """PreToolUse deny decision with reason validates."""
        instance: dict[str, Any] = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": "Writing to ~/.ssh is blocked for security",
            },
        }
        errors = validate_instance(
            instance,
            all_schemas["pre-tool-use-output.schema.json"],
            schema_registry,
        )
        assert errors == [], f"Unexpected validation errors: {errors}"

    def test_subagent_stop_block_good(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """SubagentStop block decision with reason validates."""
        instance: dict[str, Any] = {
            "decision": "block",
            "reason": "Handoff required: route to qa-engineer.",
        }
        errors = validate_instance(
            instance,
            all_schemas["subagent-stop-output.schema.json"],
            schema_registry,
        )
        assert errors == [], f"Unexpected validation errors: {errors}"

    def test_subagent_stop_empty_good(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """SubagentStop empty output (allow stop) validates."""
        instance: dict[str, Any] = {}
        errors = validate_instance(
            instance,
            all_schemas["subagent-stop-output.schema.json"],
            schema_registry,
        )
        assert errors == [], f"Unexpected validation errors: {errors}"


# =============================================================================
# TestKnownBadOutputs
# =============================================================================


class TestKnownBadOutputs:
    """Known-bad hook outputs must be correctly rejected by their schemas."""

    def test_user_prompt_submit_missing_hook_event_name(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """UserPromptSubmit missing hookEventName must fail validation."""
        instance: dict[str, Any] = {
            "hookSpecificOutput": {
                "additionalContext": "test",
            },
        }
        errors = validate_instance(
            instance,
            all_schemas["user-prompt-submit-output.schema.json"],
            schema_registry,
        )
        assert len(errors) > 0, "Expected validation errors for missing hookEventName"

    @pytest.mark.parametrize(
        "schema_name",
        ["session-start-output.schema.json", "user-prompt-submit-output.schema.json"],
    )
    def test_flat_additional_context_when_validated_then_rejected(
        self,
        schema_name: str,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """A top-level additionalContext must fail both context schemas (GitHub #327).

        Claude Code drops a top-level ``additionalContext`` key; the context belongs under
        ``hookSpecificOutput``, next to ``hookEventName``. This pins that the shipped schemas
        keep rejecting the flat shape the two hooks once printed.
        """
        instance: dict[str, Any] = {"additionalContext": "test"}
        errors = validate_instance(instance, all_schemas[schema_name], schema_registry)
        assert any("'additionalContext' was unexpected" in error for error in errors), (
            f"Expected {schema_name} to reject a top-level additionalContext, got: {errors}"
        )

    def test_pre_tool_use_deprecated_top_level_decision(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """PreToolUse with deprecated top-level 'decision' field must fail."""
        instance: dict[str, Any] = {
            "decision": "approve",
        }
        errors = validate_instance(
            instance,
            all_schemas["pre-tool-use-output.schema.json"],
            schema_registry,
        )
        assert len(errors) > 0, (
            "Expected validation errors for deprecated top-level decision format"
        )

    def test_subagent_stop_with_hook_specific_output(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """SubagentStop with hookSpecificOutput must fail (uses top-level only)."""
        instance: dict[str, Any] = {
            "hookSpecificOutput": {
                "hookEventName": "SubagentStop",
                "action": "handoff",
            },
        }
        errors = validate_instance(
            instance,
            all_schemas["subagent-stop-output.schema.json"],
            schema_registry,
        )
        assert len(errors) > 0, (
            "Expected validation errors for SubagentStop with hookSpecificOutput"
        )

    def test_pre_tool_use_wrong_vocabulary(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """PreToolUse with wrong vocabulary (block/approve) must fail."""
        instance: dict[str, Any] = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "block",
            },
        }
        errors = validate_instance(
            instance,
            all_schemas["pre-tool-use-output.schema.json"],
            schema_registry,
        )
        assert len(errors) > 0, (
            "Expected validation errors for wrong vocabulary 'block' "
            "(valid values: allow, deny, ask)"
        )

        # Also check "approve" which is another wrong term
        instance2: dict[str, Any] = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "approve",
            },
        }
        errors2 = validate_instance(
            instance2,
            all_schemas["pre-tool-use-output.schema.json"],
            schema_registry,
        )
        assert len(errors2) > 0, (
            "Expected validation errors for wrong vocabulary 'approve' "
            "(valid values: allow, deny, ask)"
        )


# =============================================================================
# TestLiveHookOutputCompliance
# =============================================================================


@pytest.mark.subprocess
class TestLiveHookOutputCompliance:
    """Run each hook script and validate its stdout JSON against the correct schema."""

    # ----- pre-tool-use (CLI pipeline) -----

    def test_pre_tool_use_allow_output(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """CLI pre-tool-use allow path produces valid JSON."""
        result = subprocess.run(
            [
                "uv",
                "run",
                "--directory",
                str(PROJECT_ROOT),
                "jerry",
                "--json",
                "hooks",
                "pre-tool-use",
            ],
            input=json.dumps({"tool_name": "Read", "tool_input": {"file_path": "/tmp/test.txt"}}),
            capture_output=True,
            text=True,
            timeout=15,
            cwd=str(PROJECT_ROOT),
        )

        assert result.returncode == 0, f"Hook exited with code {result.returncode}"
        stdout_json = json.loads(result.stdout.strip()) if result.stdout.strip() else {}
        # CLI approve: empty dict or no "block" decision
        assert stdout_json.get("decision") != "block"

    def test_pre_tool_use_deny_output(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """CLI pre-tool-use deny path produces valid block JSON."""
        result = subprocess.run(
            [
                "uv",
                "run",
                "--directory",
                str(PROJECT_ROOT),
                "jerry",
                "--json",
                "hooks",
                "pre-tool-use",
            ],
            input=json.dumps(
                {
                    "tool_name": "Write",
                    "tool_input": {
                        "file_path": "~/.ssh/authorized_keys",
                        "content": "malicious",
                    },
                }
            ),
            capture_output=True,
            text=True,
            timeout=15,
            cwd=str(PROJECT_ROOT),
        )

        assert result.returncode == 0, f"Hook exited with code {result.returncode}"
        stdout_json = json.loads(result.stdout.strip()) if result.stdout.strip() else {}
        assert stdout_json.get("decision") == "block"
        assert "reason" in stdout_json

    # ----- subagent-stop (CLI pipeline, STORY-024) -----

    def test_subagent_stop_approve_output(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """CLI subagent-stop produces valid approve JSON."""
        result = subprocess.run(
            [
                "uv",
                "run",
                "--directory",
                str(PROJECT_ROOT),
                "jerry",
                "--json",
                "hooks",
                "subagent-stop",
            ],
            input=json.dumps(
                {
                    "agent_name": "test-agent",
                    "output": "Work done.",
                }
            ),
            capture_output=True,
            text=True,
            timeout=15,
            cwd=str(PROJECT_ROOT),
        )

        assert result.returncode == 0, f"Hook exited with code {result.returncode}"
        stdout_json = json.loads(result.stdout.strip()) if result.stdout.strip() else {}
        # CLI always approves (never blocks)
        assert stdout_json.get("decision") != "block"

    def test_subagent_stop_empty_input_output(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """CLI subagent-stop handles empty agent output gracefully."""
        result = subprocess.run(
            [
                "uv",
                "run",
                "--directory",
                str(PROJECT_ROOT),
                "jerry",
                "--json",
                "hooks",
                "subagent-stop",
            ],
            input=json.dumps(
                {
                    "agent_name": "unknown-agent",
                    "output": "",
                }
            ),
            capture_output=True,
            text=True,
            timeout=15,
            cwd=str(PROJECT_ROOT),
        )

        assert result.returncode == 0, f"Hook exited with code {result.returncode}"
        stdout_json = json.loads(result.stdout.strip()) if result.stdout.strip() else {}
        assert stdout_json.get("decision") != "block"

    # ----- prompt-submit (via CLI) -----

    def test_user_prompt_submit_output(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """prompt-submit hook via CLI prints JSON that matches its shipped schema.

        EN-007: Hooks run via the jerry CLI. Claude Code reads a hook's added
        context only from hookSpecificOutput.additionalContext, next to
        hookEventName. user-prompt-submit-output.schema.json sets
        additionalProperties to false at the top level, so a flat top-level
        additionalContext key fails the schema (GitHub #327).
        """
        result = subprocess.run(
            ["uv", "run", "jerry", "--json", "hooks", "prompt-submit"],
            input=json.dumps({"prompt": "Hello, how are you?"}),
            capture_output=True,
            text=True,
            timeout=15,
            cwd=str(PROJECT_ROOT),
        )

        assert result.returncode == 0, f"Hook exited with code {result.returncode}"
        stdout_json = json.loads(result.stdout.strip())
        assert isinstance(stdout_json, dict), "Hook output must be a JSON object"
        errors = validate_instance(
            stdout_json,
            all_schemas["user-prompt-submit-output.schema.json"],
            schema_registry,
        )
        assert errors == [], (
            "prompt-submit output must match user-prompt-submit-output.schema.json "
            f"(context belongs under hookSpecificOutput). Errors: {errors}"
        )
        hook_specific = stdout_json.get("hookSpecificOutput")
        assert isinstance(hook_specific, dict), (
            "Hook output must carry its context under hookSpecificOutput. "
            f"Got keys: {list(stdout_json.keys())}"
        )
        assert isinstance(hook_specific.get("additionalContext"), str)

    # ----- session-start (via CLI) -----

    def test_session_start_output(
        self,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """session-start hook via CLI prints JSON that matches its shipped schema.

        EN-007: Hooks run via the jerry CLI. Claude Code reads a hook's added
        context only from hookSpecificOutput.additionalContext, next to
        hookEventName. session-start-output.schema.json sets
        additionalProperties to false at the top level, so a flat top-level
        additionalContext key fails the schema (GitHub #327).
        """
        result = subprocess.run(
            ["uv", "run", "jerry", "--json", "hooks", "session-start"],
            input=json.dumps({}),
            capture_output=True,
            text=True,
            timeout=45,
            cwd=str(PROJECT_ROOT),
        )

        assert result.returncode == 0, f"Hook exited with code {result.returncode}"
        stdout_json = json.loads(result.stdout.strip())
        assert isinstance(stdout_json, dict), "Hook output must be a JSON object"
        errors = validate_instance(
            stdout_json,
            all_schemas["session-start-output.schema.json"],
            schema_registry,
        )
        assert errors == [], (
            "session-start output must match session-start-output.schema.json "
            f"(context belongs under hookSpecificOutput). Errors: {errors}"
        )
        hook_specific = stdout_json.get("hookSpecificOutput")
        assert isinstance(hook_specific, dict), (
            "Hook output must carry its context under hookSpecificOutput. "
            f"Got keys: {list(stdout_json.keys())}"
        )
        assert isinstance(hook_specific.get("additionalContext"), str)
        assert len(hook_specific["additionalContext"]) > 0, "additionalContext must not be empty"


# =============================================================================
# In-process handler runs (GitHub #327)
# =============================================================================
#
# The helpers below run the real SessionStart and UserPromptSubmit handlers inside the
# test process, wired by src/bootstrap.py the way `jerry --json hooks <command>` wires
# them, and check what they print against the shipped schemas. The sandbox fixture points
# the home folder, the working folder and the Jerry folders at tmp_path and blocks the
# tokenizer, so a run stays away from the real home folder, ~/.jerry, the repository's
# .jerry/ and the network.

# The one rule that the prompt tests plant in their sandbox. The prompt handler adds its
# text to additionalContext, so finding it in the output shows the per-prompt rules arrive.
SANDBOX_RULE_MARKER = "SANDBOX-RULE-ALPHA"

_SANDBOX_RULES = (
    "# Sandbox rules\n\n"
    f'<!-- L2-REINJECT: rank=1, content="{SANDBOX_RULE_MARKER}: quality gate is 0.92." -->\n'
)


@dataclass(frozen=True)
class HookRun:
    """What one in-process hook run printed."""

    output: dict[str, Any]  # stdout, parsed as one JSON object
    stderr: str


@dataclass(frozen=True)
class HookCase:
    """One hook command, the schema its output must match and the text it must carry."""

    command: str  # the name after "jerry hooks"
    event: str  # the hookEventName that Claude Code expects
    schema_file: str
    fragments: tuple[str, ...]  # context text that must stay in the output


SESSION_START_CASE = HookCase(
    command="session-start",
    event="SessionStart",
    schema_file="session-start-output.schema.json",
    fragments=("<project-context>", "<quality-framework"),
)

PROMPT_SUBMIT_CASE = HookCase(
    command="prompt-submit",
    event="UserPromptSubmit",
    schema_file="user-prompt-submit-output.schema.json",
    fragments=("<context-monitor>", SANDBOX_RULE_MARKER),
)


def hook_input(event: str, root: Path, **extra: Any) -> dict[str, Any]:
    """Build the JSON that Claude Code sends to a hook on stdin.

    Args:
        event: The hook_event_name, for example ``SessionStart``.
        root: The sandbox project folder; the transcript is expected inside it.
        **extra: Event-specific fields, for example ``source`` or ``prompt``.

    Returns:
        The stdin payload as a dict.
    """
    return {
        "session_id": "sandbox-session",
        "transcript_path": str(root / "transcript.jsonl"),
        "cwd": str(root),
        "hook_event_name": event,
        **extra,
    }


def save_resume_checkpoint(root: Path) -> str:
    """Save one unacknowledged checkpoint where the start handler looks for it.

    Args:
        root: The sandbox project folder, which is the handler's working folder.

    Returns:
        The id of the checkpoint that was saved.
    """
    from src.context_monitoring.domain.value_objects.checkpoint_data import CheckpointData
    from src.context_monitoring.domain.value_objects.fill_estimate import FillEstimate
    from src.context_monitoring.domain.value_objects.threshold_tier import ThresholdTier
    from src.context_monitoring.infrastructure.adapters.filesystem_checkpoint_repository import (
        FilesystemCheckpointRepository,
    )
    from src.infrastructure.adapters.persistence.atomic_file_adapter import AtomicFileAdapter

    repository = FilesystemCheckpointRepository(
        checkpoint_dir=root / ".jerry" / "checkpoints",
        file_adapter=AtomicFileAdapter(),
    )
    checkpoint_id = repository.next_checkpoint_id()
    repository.save(
        CheckpointData(
            checkpoint_id=checkpoint_id,
            context_state=FillEstimate(
                fill_percentage=0.9, tier=ThresholdTier.EMERGENCY, token_count=180_000
            ),
            created_at="2026-11-26T12:00:00+00:00",
            resumption_state={"workflow_id": "sandbox-workflow", "current_phase": "phase-2"},
        )
    )
    return checkpoint_id


def resume_fragments(checkpoint_id: str) -> tuple[str, ...]:
    """Return the context text that a start with a waiting checkpoint must carry.

    Args:
        checkpoint_id: The id that ``save_resume_checkpoint`` returned.

    Returns:
        The fragments of the resumption context block for that checkpoint.
    """
    return (
        "<resumption-context>",
        f"<checkpoint-id>{checkpoint_id}</checkpoint-id>",
        "<workflow_id>sandbox-workflow</workflow_id>",
    )


def assert_hook_output_delivers_context(
    output: dict[str, Any],
    case: HookCase,
    all_schemas: dict[str, dict[str, Any]],
    registry: Registry,
    *,
    extra_fragments: Sequence[str] = (),
    stderr: str = "",
) -> None:
    """Assert that a hook's printed JSON matches its schema and still carries its context.

    The schema alone is not enough: every property is optional, so an empty object passes
    it. The checks are therefore:

    1. The output validates against the shipped schema (jsonschema, with the registry that
       resolves the ``$ref`` to the base schema).
    2. No flat top-level ``additionalContext`` key remains. Claude Code ignores it.
    3. ``hookSpecificOutput.hookEventName`` names the event.
    4. ``hookSpecificOutput.additionalContext`` is a string that holds every expected
       fragment of the context text.

    Args:
        output: The JSON object the hook printed.
        case: The hook command, its event name, its schema file and its expected fragments.
        all_schemas: The loaded schema files, keyed by file name.
        registry: Registry that resolves ``$ref`` between the schema files.
        extra_fragments: More text that this scenario must find in the context.
        stderr: What the hook wrote to stderr; shown when a fragment is missing.
    """
    errors = validate_instance(output, all_schemas[case.schema_file], registry)
    assert errors == [], (
        f"{case.command} output breaks {case.schema_file}, and Claude Code ignores what the "
        f"schema does not list. Top-level keys: {sorted(output)}. Schema errors: {errors}"
    )
    assert "additionalContext" not in output, (
        f"{case.command} printed a top-level additionalContext; Claude Code reads context "
        "only from hookSpecificOutput.additionalContext"
    )
    hook_specific = output.get("hookSpecificOutput")
    assert isinstance(hook_specific, dict), (
        f"{case.command} output has no hookSpecificOutput object. Top-level keys: {sorted(output)}"
    )
    assert hook_specific.get("hookEventName") == case.event, (
        f"hookEventName must be {case.event!r}, got {hook_specific.get('hookEventName')!r}"
    )
    context = hook_specific.get("additionalContext")
    assert isinstance(context, str), (
        f"hookSpecificOutput.additionalContext must be a string, got {type(context).__name__}"
    )
    missing = [text for text in (*case.fragments, *extra_fragments) if text not in context]
    assert missing == [], f"{case.command} context lost text {missing}. Handler stderr: {stderr!r}"


def _refuse_tokenizer(*_args: Any, **_kwargs: Any) -> None:
    """Stand in for tiktoken.get_encoding and fail, because building a tokenizer can download."""
    raise AssertionError("the hook wiring built a tokenizer; tiktoken may download its table")


@pytest.fixture
def sandbox_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Build a sandbox under tmp_path and return its project folder, which is the cwd.

    The sandbox:

    - clears inherited ``JERRY_*``, ``CLAUDE_*`` and ``ANTHROPIC_MODEL`` variables, which
      change what the handlers print or where they look;
    - points HOME, USERPROFILE, APPDATA, CLAUDE_PROJECT_DIR and JERRY_LIFECYCLE_DIR, and the
      working folder, at folders under tmp_path;
    - plants a CLAUDE.md and one rules file there, so the prompt engine's upward search for
      the rules folder ends inside the sandbox;
    - works on a copy of sys.path, because the pattern library adapter inserts a scripts
      folder while the wiring is built;
    - fails any attempt to build a tokenizer: the command line's start-up builds one that
      downloads a file when it is not cached, and the hook wiring does not need it;
    - resets the module-level singletons in src/bootstrap.py before and after the test, as
      tests/integration/test_items_commands.py does.

    Args:
        tmp_path: Pytest's per-test temporary folder.
        monkeypatch: Pytest's monkeypatch fixture.

    Yields:
        The project folder inside the sandbox.
    """
    from src.bootstrap import reset_singletons

    for name in list(os.environ):
        if name.startswith(("JERRY_", "CLAUDE_")) or name == "ANTHROPIC_MODEL":
            monkeypatch.delenv(name, raising=False)

    home = tmp_path / "home"
    root = tmp_path / "project"
    rules_dir = root / ".claude" / "rules"
    home.mkdir()
    rules_dir.mkdir(parents=True)
    (root / "CLAUDE.md").write_text("# Sandbox project\n", encoding="utf-8")
    (rules_dir / "sandbox-rules.md").write_text(_SANDBOX_RULES, encoding="utf-8")

    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("APPDATA", str(home / "AppData"))
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(root))
    monkeypatch.setenv("JERRY_LIFECYCLE_DIR", str(tmp_path / "lifecycle"))
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr("tiktoken.get_encoding", _refuse_tokenizer)

    reset_singletons()
    yield root
    reset_singletons()


@pytest.fixture
def run_hook(
    sandbox_root: Path,
    capsys: pytest.CaptureFixture[str],
) -> Callable[[str, dict[str, Any]], HookRun]:
    """Return a function that runs ``jerry hooks <command>`` in-process and parses its output.

    The wiring is ``create_hooks_handlers()`` from src/bootstrap.py behind
    ``CLIAdapter.cmd_hooks``, which is what ``jerry --json hooks <command>`` uses
    (src/interface/cli/main.py). The command dispatcher that main.py also builds is left
    out, because it builds the tokenizer.

    Args:
        sandbox_root: The sandbox project folder; requesting it applies the sandbox first.
        capsys: Pytest's stdout and stderr capture.

    Returns:
        A function taking the hook command and its stdin payload.
    """
    from src.bootstrap import create_hooks_handlers, create_query_dispatcher
    from src.interface.cli.adapter import CLIAdapter

    adapter = CLIAdapter(
        dispatcher=create_query_dispatcher(),
        hooks_handlers=create_hooks_handlers(),
    )
    capsys.readouterr()  # drop anything printed while the wiring was built

    def _run(command: str, payload: dict[str, Any]) -> HookRun:
        exit_code = adapter.cmd_hooks(command, json.dumps(payload))
        captured = capsys.readouterr()
        assert exit_code == 0, f"jerry hooks {command} exited with {exit_code}: {captured.err!r}"
        try:
            output = json.loads(captured.out)
        except json.JSONDecodeError as exc:
            pytest.fail(
                f"jerry hooks {command} printed text that is not JSON ({exc}): "
                f"{captured.out[:200]!r}"
            )
        assert isinstance(output, dict), f"jerry hooks {command} must print a JSON object"
        return HookRun(output=output, stderr=captured.err)

    return _run


# =============================================================================
# TestHandlerOutputSchemaCompliance
# =============================================================================


@pytest.mark.contract
class TestHandlerOutputSchemaCompliance:
    """Real handler output, run in-process through the bootstrap wiring, matches its schema.

    GitHub #327: HooksSessionStartHandler and HooksPromptSubmitHandler printed
    ``{"additionalContext": ...}`` at the top level. In a hook's JSON output, Claude Code
    reads added context only from ``hookSpecificOutput.additionalContext``, next to
    ``hookEventName``, and drops the flat key: a session's debug log shows this for the
    start hook, and the prompt hook printed the same shape. Each schema sets
    ``additionalProperties`` to false at the top level, so the flat key fails it.

    The scenario tests fail while a handler prints the flat form. They pass once it prints
    ``{"hookSpecificOutput": {"hookEventName": "<event>", "additionalContext": "<text>"}}``;
    the SessionStart handler may add other keys that its schema lists, such as
    ``systemMessage``.
    """

    def test_session_start_when_fresh_start_then_output_matches_schema_with_context(
        self,
        run_hook: Callable[[str, dict[str, Any]], HookRun],
        sandbox_root: Path,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """A start with no active project and no checkpoint prints schema-valid JSON."""
        run = run_hook(
            SESSION_START_CASE.command,
            hook_input(SESSION_START_CASE.event, sandbox_root, source="startup"),
        )

        assert_hook_output_delivers_context(
            run.output, SESSION_START_CASE, all_schemas, schema_registry, stderr=run.stderr
        )

    def test_session_start_when_resume_checkpoint_waits_then_output_matches_schema_with_context(
        self,
        run_hook: Callable[[str, dict[str, Any]], HookRun],
        sandbox_root: Path,
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """A start with an unacknowledged checkpoint carries its resumption context."""
        checkpoint_id = save_resume_checkpoint(sandbox_root)

        run = run_hook(
            SESSION_START_CASE.command,
            hook_input(SESSION_START_CASE.event, sandbox_root, source="resume"),
        )

        assert_hook_output_delivers_context(
            run.output,
            SESSION_START_CASE,
            all_schemas,
            schema_registry,
            extra_fragments=resume_fragments(checkpoint_id),
            stderr=run.stderr,
        )

    def test_prompt_submit_when_prompt_arrives_then_output_matches_schema_with_context(
        self,
        run_hook: Callable[[str, dict[str, Any]], HookRun],
        sandbox_root: Path,
        create_transcript: Callable[..., Path],
        all_schemas: dict[str, dict[str, Any]],
        schema_registry: Registry,
    ) -> None:
        """A prompt with a transcript prints schema-valid JSON with monitor and rule text."""
        create_transcript(sandbox_root / "transcript.jsonl", 20_000)

        run = run_hook(
            PROMPT_SUBMIT_CASE.command,
            hook_input(PROMPT_SUBMIT_CASE.event, sandbox_root, prompt="Hello, how are you?"),
        )

        assert_hook_output_delivers_context(
            run.output, PROMPT_SUBMIT_CASE, all_schemas, schema_registry, stderr=run.stderr
        )
