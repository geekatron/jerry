# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Adam Nowak

"""Regression tests for deeply nested emphasis in ``jerry ast`` commands (#490)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

import src.interface.cli.ast_commands as ast_commands_module
from src.interface.cli.ast_commands import (
    ast_detect,
    ast_frontmatter,
    ast_metadata,
    ast_modify,
    ast_parse,
    ast_query,
    ast_reinject,
    ast_render,
    ast_sections,
    ast_validate,
)


@pytest.fixture(autouse=True)
def _disable_path_containment() -> None:
    original = ast_commands_module._ENFORCE_PATH_CONTAINMENT
    ast_commands_module._ENFORCE_PATH_CONTAINMENT = False
    yield  # type: ignore[misc]
    ast_commands_module._ENFORCE_PATH_CONTAINMENT = original


COMMANDS: list[tuple[str, Callable[[Path], int]]] = [
    ("parse", lambda p: ast_parse(str(p))),
    ("render", lambda p: ast_render(str(p))),
    ("validate", lambda p: ast_validate(str(p))),
    ("query", lambda p: ast_query(str(p), "paragraph")),
    ("frontmatter", lambda p: ast_frontmatter(str(p))),
    ("modify", lambda p: ast_modify(str(p), "status", "x")),
    ("reinject", lambda p: ast_reinject(str(p))),
    ("sections", lambda p: ast_sections(str(p))),
    ("metadata", lambda p: ast_metadata(str(p))),
    ("detect", lambda p: ast_detect(str(p))),
]


@pytest.mark.parametrize(("name", "run"), COMMANDS, ids=[name for name, _ in COMMANDS])
@pytest.mark.parametrize("delimiter", ["*", "_"])
def test_a_long_run_of_emphasis_does_not_end_in_uncaught_exception(
    name: str,
    run: Callable[[Path], int],
    delimiter: str,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "deep.md"
    path.write_text(delimiter * 2000 + "a" + delimiter * 2000 + "\n", encoding="utf-8")

    code = run(path)
    captured = capsys.readouterr()

    assert code in (0, 2)
    assert "RecursionError" not in captured.err
    assert "Traceback" not in captured.err
    if code == 2:
        lines = [line for line in captured.err.splitlines() if line.strip()]
        assert len(lines) == 1


def test_short_emphasis_still_parses(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "short.md"
    path.write_text("a**b**c\n", encoding="utf-8")

    assert ast_parse(str(path)) == 0
    assert '"type": "paragraph"' in capsys.readouterr().out


def test_block_nesting_stays_capped(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = tmp_path / "quotes.md"
    path.write_text(">" * 2000 + " x\n", encoding="utf-8")

    assert ast_parse(str(path)) == 0
    assert '"type": "blockquote"' in capsys.readouterr().out
