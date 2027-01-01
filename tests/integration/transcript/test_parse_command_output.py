# SPDX-License-Identifier: Apache-2.0
# Copyright (c) 2026 Adam Nowak

"""Tests for the files that `jerry transcript parse` leaves in its output folder.

Each test runs the real command: a failed run must leave nothing behind, and a new run must
replace the chunks of an earlier one.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from src.transcript.application.commands import ParseTranscriptCommand
from src.transcript.application.handlers.commands.parse_transcript_command_handler import (
    ParseTranscriptCommandHandler,
)
from src.transcript.application.services.chunker import TranscriptChunker
from src.transcript.infrastructure.adapters.vtt_parser import VTTParser

pytestmark = pytest.mark.integration

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TEN_PER_CHUNK = ("--no-token-limit", "--chunk-size", "10")


def _write_vtt(path: Path, segments: int) -> Path:
    cues = [
        f"00:{i // 60:02d}:{i % 60:02d}.000 --> 00:{i // 60:02d}:{i % 60:02d}.900\n"
        f"<v Alice>Sentence number {i}.</v>\n"
        for i in range(segments)
    ]
    path.write_text("WEBVTT\n\n" + "\n".join(cues), encoding="utf-8")
    return path


def _parse(source: Path, output_dir: Path, *options: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "src.interface.cli.main",
            "transcript",
            "parse",
            str(source),
            "--output-dir",
            str(output_dir),
            *options,
        ],
        cwd=PROJECT_ROOT,
        env={**os.environ, "PYTHONPATH": str(PROJECT_ROOT)},
        capture_output=True,
        text=True,
        timeout=60,
    )


def _chunk_files(output_dir: Path) -> set[str]:
    return {f"chunks/{path.name}" for path in (output_dir / "chunks").iterdir()}


def _indexed_files(output_dir: Path) -> set[str]:
    index = json.loads((output_dir / "index.json").read_text())
    return {chunk["file"] for chunk in index["chunks"]}


def test_good_file_writes_transcript_index_and_chunks(tmp_path: Path) -> None:
    output_dir = tmp_path / "new" / "out"

    result = _parse(_write_vtt(tmp_path / "a.vtt", 25), output_dir, *TEN_PER_CHUNK)

    assert result.returncode == 0, result.stdout + result.stderr
    transcript = json.loads((output_dir / "canonical-transcript.json").read_text())
    assert len(transcript["segments"]) == 25
    assert len(_indexed_files(output_dir)) == 3
    assert _chunk_files(output_dir) == _indexed_files(output_dir)
    assert str(output_dir / "index.json") in result.stdout


@pytest.mark.parametrize("name", ["missing.vtt", "notes.xyz", "broken.vtt"])
def test_failed_run_leaves_no_folder(tmp_path: Path, name: str) -> None:
    source = tmp_path / name
    if name != "missing.vtt":
        source.write_text("not a transcript\n", encoding="utf-8")
    output_dir = tmp_path / "out"

    result = _parse(source, output_dir)

    assert result.returncode != 0, result.stdout + result.stderr
    assert not output_dir.exists()


def test_error_while_chunking_keeps_the_earlier_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = _write_vtt(tmp_path / "a.vtt", 25)
    earlier, fresh = tmp_path / "earlier", tmp_path / "fresh"
    assert _parse(source, earlier, *TEN_PER_CHUNK).returncode == 0
    before = {path: path.read_bytes() for path in earlier.rglob("*.json")}

    def fail(self: TranscriptChunker, segments: object, output_dir: str) -> str:
        (Path(output_dir) / "chunks").mkdir(parents=True, exist_ok=True)
        (Path(output_dir) / "chunks" / "chunk-001.json").write_text("{}")
        raise OSError("disk full")

    monkeypatch.setattr(TranscriptChunker, "chunk", fail)
    handler = ParseTranscriptCommandHandler(vtt_parser=VTTParser(), chunker=TranscriptChunker())
    for output_dir in (earlier, fresh):
        command = ParseTranscriptCommand(path=str(source), output_dir=str(output_dir))
        result = handler.handle(command)
        assert not result.success
        assert result.error is not None and result.error["message"] == "disk full"

    assert not fresh.exists()
    assert {path: path.read_bytes() for path in earlier.rglob("*.json")} == before


def test_shorter_second_run_replaces_the_chunks(tmp_path: Path) -> None:
    output_dir = tmp_path / "out"
    _parse(_write_vtt(tmp_path / "long.vtt", 45), output_dir, *TEN_PER_CHUNK)
    assert len(_chunk_files(output_dir)) == 5

    result = _parse(_write_vtt(tmp_path / "short.vtt", 5), output_dir, *TEN_PER_CHUNK)

    assert result.returncode == 0, result.stdout + result.stderr
    assert _chunk_files(output_dir) == _indexed_files(output_dir) == {"chunks/chunk-001.json"}


def test_no_chunks_removes_earlier_chunks_but_no_other_file(tmp_path: Path) -> None:
    output_dir = tmp_path / "out"
    source = _write_vtt(tmp_path / "a.vtt", 25)
    _parse(source, output_dir, *TEN_PER_CHUNK)
    (output_dir / "notes.md").write_text("mine")

    result = _parse(source, output_dir, "--no-chunks")

    assert result.returncode == 0, result.stdout + result.stderr
    assert {path.name for path in output_dir.iterdir()} == {
        "canonical-transcript.json",
        "notes.md",
    }


def test_files_of_the_user_with_the_same_names_are_kept(tmp_path: Path) -> None:
    (tmp_path / "chunks").mkdir()
    (tmp_path / "chunks" / "notes.md").write_text("mine")
    (tmp_path / "index.json").write_text('{"mine": true}')

    result = _parse(_write_vtt(tmp_path / "a.vtt", 5), tmp_path, "--no-chunks")

    assert result.returncode == 0, result.stdout + result.stderr
    assert (tmp_path / "chunks" / "notes.md").read_text() == "mine"
    assert (tmp_path / "index.json").read_text() == '{"mine": true}'
