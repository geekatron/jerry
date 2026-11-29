# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Adam Nowak

"""
HooksSessionStartHandler - CLI handler for the SessionStart hook.

Reads Claude Code ``SessionStart`` JSON from stdin, invokes the project
context query, quality reinforcement engine, resumption context
generator, and WORKTRACKER.md injection, then prints a JSON response
whose ``hookSpecificOutput.additionalContext`` combines all four.

Output Format:
    ``{"hookSpecificOutput": {"hookEventName": "SessionStart",
    "additionalContext": "<text>"}}``. In a hook's JSON output, Claude Code
    reads added context only from ``hookSpecificOutput.additionalContext``,
    next to ``hookEventName``, and drops a top-level ``additionalContext``
    key (GitHub #327). ``schemas/hooks/session-start-output.schema.json``
    describes this shape.

Design Principles:
    - **Fail-open everywhere**: Each step is wrapped in try/except.
      Step failures log to stderr, but processing continues.
    - **Exit 0 always**: The handler always exits 0 even on partial failure.
    - **Valid JSON always**: The response is always valid JSON.

References:
    - EN-006: jerry hooks CLI Command Namespace
    - EN-001: Local context support for session hook
    - EN-004: ResumptionContextGenerator
    - EN-008 TASK-002: WORKTRACKER.md auto-injection in resumption
    - PROJ-004: Context Resilience
"""

from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from src.application.ports.primary.iquerydispatcher import IQueryDispatcher
from src.application.queries import RetrieveProjectContextQuery
from src.context_monitoring.application.ports.checkpoint_repository import (
    ICheckpointRepository,
)
from src.context_monitoring.application.ports.context_state import ContextState
from src.context_monitoring.application.ports.context_state_store import (
    IContextStateStore,
)
from src.context_monitoring.application.services.resumption_context_generator import (
    ResumptionContextGenerator,
)
from src.infrastructure.internal.enforcement.session_quality_context_generator import (
    SessionQualityContextGenerator,
)

# TASK-002: Max chars for WORKTRACKER.md injection (prevents context bloat)
_WORKTRACKER_MAX_CHARS = 4000

logger = logging.getLogger(__name__)


class HooksSessionStartHandler:
    """CLI handler for the Claude Code SessionStart hook.

    Combines project context, quality reinforcement, and checkpoint
    resumption context into a single ``hookSpecificOutput.additionalContext``
    payload.

    Each processing step is fail-open: failures log to stderr and
    processing continues with an empty contribution from the failed step.

    Attributes:
        _query_dispatcher: Query dispatcher for project context retrieval.
        _projects_dir: Path to the projects directory for context queries.
        _checkpoint_repository: Repository for loading the latest checkpoint.
        _resumption_generator: Generator for resumption context XML.
        _quality_context_generator: Generator for L1 session quality context XML.
        _context_state_store: Optional store for cross-invocation state (EN-016).

    Example:
        >>> handler = HooksSessionStartHandler(
        ...     query_dispatcher=dispatcher,
        ...     projects_dir="projects",
        ...     checkpoint_repository=repo,
        ...     resumption_generator=generator,
        ...     quality_context_generator=generator,
        ...     context_state_store=state_store,
        ... )
        >>> exit_code = handler.handle(stdin_json)
    """

    def __init__(
        self,
        query_dispatcher: IQueryDispatcher,
        projects_dir: str,
        checkpoint_repository: ICheckpointRepository,
        resumption_generator: ResumptionContextGenerator,
        quality_context_generator: SessionQualityContextGenerator,
        context_state_store: IContextStateStore | None = None,
    ) -> None:
        """Initialize the handler with required services.

        Args:
            query_dispatcher: Query dispatcher for project context retrieval.
            projects_dir: Path to the projects directory for context queries.
            checkpoint_repository: Repository for loading the latest checkpoint.
            resumption_generator: Generator for resumption context XML.
            quality_context_generator: Generator for L1 session quality context XML.
            context_state_store: Optional cross-invocation state store (EN-016).
                When provided, injects compaction/clear detection context.
        """
        self._query_dispatcher = query_dispatcher
        self._projects_dir = projects_dir
        self._checkpoint_repository = checkpoint_repository
        self._resumption_generator = resumption_generator
        self._quality_context_generator = quality_context_generator
        self._context_state_store = context_state_store

    def handle(self, stdin_json: str) -> int:
        """Handle a SessionStart hook event.

        Reads the hook input JSON, fetches project context, quality
        reinforcement, and resumption checkpoint data (all fail-open),
        and prints the combined JSON response to stdout. The context text
        is printed as ``hookSpecificOutput.additionalContext`` with
        ``hookEventName`` set to ``SessionStart``, the only field of a
        hook's JSON output where Claude Code reads added context.

        Args:
            stdin_json: The JSON payload from the Claude Code hook.

        Returns:
            Exit code (always 0).
        """
        context_parts: list[str] = []

        # Step 1: Parse hook input (fail-open)
        hook_data: dict[str, Any] = {}
        try:
            hook_data = json.loads(stdin_json)
        except (json.JSONDecodeError, TypeError, ValueError) as exc:
            print(f"[hooks/session-start] Failed to parse hook input: {exc}", file=sys.stderr)

        session_id: str = hook_data.get("session_id", "")

        # Step 1b: Compaction/clear detection from state file (EN-016, fail-open)
        compaction_xml = self._detect_compaction_or_clear(session_id)
        if compaction_xml:
            context_parts.append(compaction_xml)

        # Step 2: Project context query (fail-open)
        try:
            query = RetrieveProjectContextQuery(base_path=self._projects_dir)
            context = self._query_dispatcher.dispatch(query)

            jerry_project = context.get("jerry_project") or ""
            project_id = context.get("project_id") or ""

            if jerry_project or project_id:
                project_xml = (
                    "<project-context>\n"
                    f"  <jerry-project>{jerry_project}</jerry-project>\n"
                    f"  <project-id>{project_id}</project-id>\n"
                    "</project-context>"
                )
            else:
                project_xml = (
                    "<project-context>\n"
                    "  <jerry-project></jerry-project>\n"
                    "  <project-id></project-id>\n"
                    "  <project-required/>\n"
                    "</project-context>"
                )
            context_parts.append(project_xml)
        except Exception as exc:  # noqa: BLE001
            print(
                f"[hooks/session-start] Project context query failed: {exc}",
                file=sys.stderr,
            )

        # Step 3: Quality context XML preamble (fail-open)
        try:
            quality_context = self._quality_context_generator.generate()
            if quality_context.preamble:
                context_parts.append(quality_context.preamble)
        except Exception as exc:  # noqa: BLE001
            print(
                f"[hooks/session-start] Quality context generation failed: {exc}",
                file=sys.stderr,
            )

        # Step 4: Resumption context from latest checkpoint (fail-open)
        # DEF-005: acknowledge() MUST be called AFTER checkpoint data is
        # formatted for the response, ensuring delivery before marking consumed.
        try:
            checkpoint = self._checkpoint_repository.get_latest_unacknowledged()
            if checkpoint is not None:
                resumption_xml = self._resumption_generator.generate(checkpoint)
                if resumption_xml:
                    context_parts.append(resumption_xml)
                # DEF-005: Acknowledge after successful formatting
                try:
                    self._checkpoint_repository.acknowledge(checkpoint.checkpoint_id)
                except Exception as ack_exc:  # noqa: BLE001
                    print(
                        f"[hooks/session-start] Checkpoint acknowledge failed: {ack_exc}",
                        file=sys.stderr,
                    )
        except Exception as exc:  # noqa: BLE001
            print(
                f"[hooks/session-start] Resumption context generation failed: {exc}",
                file=sys.stderr,
            )

        # Step 5: WORKTRACKER.md injection (TASK-002, fail-open)
        try:
            worktracker_xml = self._read_worktracker()
            if worktracker_xml:
                context_parts.append(worktracker_xml)
        except Exception as exc:  # noqa: BLE001
            print(
                f"[hooks/session-start] WORKTRACKER.md injection failed: {exc}",
                file=sys.stderr,
            )

        # Assemble and emit response. In a hook's JSON output, Claude Code reads
        # added context only from hookSpecificOutput.additionalContext, next to
        # hookEventName; it drops a top-level additionalContext key (GitHub #327).
        additional_context = "\n\n".join(context_parts)
        response: dict[str, Any] = {
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": additional_context,
            }
        }
        print(json.dumps(response))

        return 0

    def _read_worktracker(self) -> str | None:
        """Read WORKTRACKER.md for the active project and format as XML.

        TASK-002: Injects WORKTRACKER.md content into session start context
        so the LLM has work item state for resumption. Truncates to
        _WORKTRACKER_MAX_CHARS to prevent context bloat.

        Returns:
            XML string with worktracker content, or None if unavailable.
        """
        project_id = os.environ.get("JERRY_PROJECT")
        if not project_id:
            return None

        project_root = os.environ.get("CLAUDE_PROJECT_DIR")
        if project_root:
            base = Path(project_root)
        else:
            base = Path.cwd()

        worktracker_path = base / "projects" / project_id / "WORKTRACKER.md"
        if not worktracker_path.exists():
            return None

        content = worktracker_path.read_text(encoding="utf-8")
        if not content.strip():
            return None

        # Truncate to prevent context bloat
        if len(content) > _WORKTRACKER_MAX_CHARS:
            content = content[:_WORKTRACKER_MAX_CHARS] + "\n... (truncated)"

        # Escape XML-special characters to prevent malformed XML
        escaped_content = xml_escape(content)

        return f"<worktracker>\n{escaped_content}\n</worktracker>"

    def _detect_compaction_or_clear(self, session_id: str) -> str | None:
        """Detect compaction or session clear from the cross-invocation state file.

        EN-016: Compares the incoming session_id with the state file's
        ``previous_session_id`` to determine what happened:

        - Same session_id + state exists → compaction (context was compressed)
        - Different session_id + state exists → /clear (new session started)
        - No state file → initial start (no previous context)

        Fail-open: any error returns None.

        Args:
            session_id: The session_id from the current SessionStart hook input.

        Returns:
            XML context string, or None if no detection or state unavailable.
        """
        if self._context_state_store is None:
            return None

        try:
            state = self._context_state_store.load()
        except Exception as exc:  # noqa: BLE001
            print(
                f"[hooks/session-start] State file read failed: {exc}",
                file=sys.stderr,
            )
            return None

        if state is None:
            return None

        if not session_id or not state.previous_session_id:
            return None

        if session_id == state.previous_session_id:
            return self._compaction_notice(state)
        return self._session_reset_notice(state)

    def _compaction_notice(self, state: ContextState) -> str:
        """Generate a compaction notice XML block.

        Tells the LLM that context was just compacted and provides the
        pre-compaction tier so it can adjust its behavior accordingly.

        Args:
            state: The pre-compaction context state.

        Returns:
            XML string with compaction notice.
        """
        return (
            "<compaction-notice>\n"
            f"  <pre-compaction-tier>{xml_escape(state.last_tier)}</pre-compaction-tier>\n"
            f"  <pre-compaction-tokens>{state.previous_tokens}</pre-compaction-tokens>\n"
            "  <action>Context was compacted. Re-read ORCHESTRATION.yaml and "
            "WORKTRACKER.md to re-orient. Resume from the checkpoint below.</action>\n"
            "</compaction-notice>"
        )

    def _session_reset_notice(self, state: ContextState) -> str:
        """Generate a session reset notice XML block.

        Tells the LLM that a /clear was issued and a new session started.
        The previous session's state is provided for reference.

        Args:
            state: The previous session's context state.

        Returns:
            XML string with session reset notice.
        """
        return (
            "<session-reset>\n"
            f"  <previous-session-tier>{xml_escape(state.last_tier)}</previous-session-tier>\n"
            "  <action>New session started (/clear). Previous session context is gone. "
            "Re-read ORCHESTRATION.yaml and WORKTRACKER.md to re-orient.</action>\n"
            "</session-reset>"
        )
