# Changelog

All notable changes to the Jerry Framework will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- **ci(dependabot):** hold `webvtt-py` below 0.6 in Dependabot's uv updates — from 0.6.0 it skips malformed cues instead of raising, so the transcript parser would report a damaged file as complete; the hold lifts once the parser handles skipped cues (Dependabot #444)
- **build(deps):** raise the `pytest-bdd` floor to 9.0.1 in the `test` extra, so pytest 9.2 can come in — pytest 9.2.0 removed the private `FixtureManager._arg2fixturedefs` that pytest-bdd 8.1.0 reads, which failed every scenario in Dependabot's #444; pytest-bdd 9.0.1 fixes it (pytest-dev/pytest-bdd#850), and as a major release it is outside Dependabot's minor-and-patch group
- **docs(proj-024):** close EPIC-004 (security-scan pipeline hardening) — STORY-028 alerting runtime-proven via owner-authorized staged test (alert issue created with detailed body + valid date, then reused via comment, no duplicate); EN-007, FEAT-002, EPIC-004 all completed; closes umbrella issue #301
- **docs(proj-024):** close BUG-009 (click CVE) with pipeline evidence — resolved 2026-08-06 (fix on main via PR #338, green scheduled scan 31079097567, alert issue #335 auto-closed); records first runtime proof of STORY-028's auto-close criterion (#336)
- **ci(coverage):** move Codecov's settings file from the repository root to `.github/codecov.yml`, one of the folders Codecov reads it from; the settings are unchanged, and the Codecov guard test reads the new path
- **ci(coverage):** write out the layout of Codecov's pull request comment in `.github/codecov.yml` (`comment.layout` and `comment.behavior`) — the file tables that Codecov's default layout already shows for a pull request that changes code under `src/` (the changed files that have uncovered lines, and every changed file with its coverage) are kept, and the comment gains the Coverage Diff counts (lines, hits, misses, partials) and a legend; the Codecov guard test fails if the layout is changed, so the file tables cannot be lost unseen
- **style:** reformat 324 Markdown files repo-wide (.context/, docs/, skills/, runbooks/, projects/) for ruff 0.16.1's new Markdown code-block formatting — no formatter exclusions (an initial projects/ exclusion was rejected in review as a shortcut and reverted) (PROJ-024 EN-010/TASK-036, #339)
- **docs(proj-001):** conform 8 legacy pre-schema task entities to the current worktracker schema (enum vocabulary DONE→completed / HIGH→high, backfilled frontmatter derived from each file's own metadata, `## Content`→`## Summary` heading renames); rename 3 adversarial-critic reports whose `EN-` filename prefixes falsely triggered entity schema validation (#339)
- **deps(dev):** bump uv-minor-patch group — ruff 0.15.22→0.16.1, filelock 3.31.0→3.32.2, bump-my-version 1.4.1→1.5.0, pre-commit 4.6.0→4.6.1 (Dependabot #334)
- **docs(readme):** say how an installed Jerry gets a new version — a short Updating part in the Quick Start, with `/plugin marketplace update jerry-framework` (after `git pull` for a local clone) and a link to the installation guide's Updating section; Claude Code's auto-update is off by default for third-party marketplaces

### Security
- **ci(security):** keep the scheduled security scan's CVE alert working when the audit finds many vulnerabilities, and treat advisory text as data — on 2026-10-24, 2026-10-25 and 2026-10-26 the full pip-audit table (about 214 KB for 34 findings) reached the alert step in one environment variable, which Linux refuses above 131,072 bytes, so the step failed before its script ran and the alert issue was not updated. The `security-audit` action now exports a bounded copy (every finding first, then the descriptions, about 40,000 bytes, with a notice when anything was cut), and one sanitizer makes the only copy of pip-audit's text that the job log, the step summary and the export show (or, in a degraded export, advisory ids matched by a fixed pattern). The alert step posts the findings from a file in a code fence of at most 57,000 bytes, finds the open alert issue by its label or else by its exact title among the issues that the scan itself opened, and fails only when nothing can be posted. A scan stops after 15 minutes, and `tests/security/` holds the tests that run the real scripts of the three steps (#418)
- **build(deps):** set minimum versions for twelve dependencies in `[tool.uv]` constraints, so the lock file, the test runs and installs made with uv cannot move back to a release that a published advisory affects: urllib3 2.8.0, pip 26.2 and mako 1.4.2 are raised (mako's for GitHub Security Advisory GHSA-5639-2j2p-m4mx, a path traversal on Windows), and anyio 4.14.2, certifi 2026.10.19, filelock 4.2.1, httpcore2 2.10.0, httpx2 2.12.0 and virtualenv 21.14.13 are added, and msgpack, pydantic-settings and click keep theirs; the lock keeps every version it has (#418)
- **ci(workflows):** `version-bump.yml` and `docs.yml` no longer run dependency code in a job that holds a write token. Read-only jobs (`bump`, `build`) run it; token jobs (`push`, `deploy`) run git, shell and two pinned actions and check what they receive. `push` accepts only a version commit titled `chore(release): bump version to vX [skip-bump]`, and a real release runs only on `main`; a manual `dry_run` runs its checks and pushes nothing; `release.yml` follows in #433 (#418)
- **fix(deps):** constrain `msgpack>=1.2.4` (resolves 1.2.4) via `[tool.uv]` constraints — msgpack 1.2.4 caps how many items its decoder allocates in advance for an array or map header at 10,000, where earlier versions allocated the full count named in the header; the upstream release notes link the change to advisory GHSA-j8c6-9vc5-hj6x, which is not published yet, so `pip-audit` reports nothing for 1.2.3 today. `msgpack` reaches Jerry only through `pip-audit`, via `cachecontrol` (#418)
- **ci(codeowners):** seven more paths now need a code owner's approval before a pull request that changes them can merge, as the workflow files do: `scripts/security/`, `scripts/sync_versions.py`, `pyproject.toml`, `uv.lock`, `pytest.ini`, `mkdocs.yml` and `overrides/`. The scheduled security scan, which can write issues, runs the audit script in `scripts/security/` and installs from `pyproject.toml` and `uv.lock`; the job that uploads coverage with a repository secret runs its tests with `pytest.ini`; no job with write access runs the other three paths today, and they are covered in case a job layout changes. Dependabot's uv pull requests, which update `uv.lock`, asked nobody for a review before. Each pattern starts with `/`, so only the files at those places in the repository are covered.
- **fix(deps):** constrain `msgpack>=1.2.3` (resolves 1.2.3) via `[tool.uv]` constraints — remediates Common Vulnerabilities and Exposures (CVE) identifier CVE-2026-114613 (GitHub Security Advisory GHSA-j586-36cw-2gc2, rated high): the C extension of `msgpack` leaked the decoded value each time the default `strict_map_key` check rejected a map key, so repeated malformed input could use up memory, and a stale reference in the streaming `Unpacker` could cause a use-after-free (memory used after it was released). `msgpack` reaches Jerry only through `pip-audit` (via `cachecontrol`); it was the one finding `pip-audit` reported on `main`, which failed the pre-push `pip-audit` check and would fail the scheduled security scan (#418)
- **BUG-010 (Option C — user-declared trusted roots):** `jerry ast` path containment redesigned so the default allowed set is the user's project root **plus** explicitly-configured `ast.trusted_roots` entries (env `JERRY_AST__TRUSTED_ROOTS`, or `.jerry/config.toml`). No OS temp/scratchpad directory is auto-trusted. `--root` stays an exclusive per-invocation override; a new `--quiet` flag suppresses stderr advisory notes so stdout carries only the JSON/render payload. Broad roots (filesystem/drive root, `$HOME`, or an ancestor of `$HOME`) emit a stderr warning; a match via a configured non-project root emits a one-line stderr transparency note. A C4 adversarial tournament closed six Criticals of the earlier auto-widen approach (index-based trust, write-path TOCTOU [CWE-367], fail-open ownership gate, same-uid/uid-0 multi-tenant, `TMPDIR` poisoning, stderr/JSON corruption) plus three config-input-hygiene findings (an empty entry trusting cwd, a `JERRY_PROJECT` `..` traversal reading outside `projects/`, and silent relative entries). The interim temp-auto-trust and temp-root ownership-gate approach — flagged by the tournament and never released — was removed; `_is_broad_containment_root` ancestor-of-`$HOME` detection (cross-platform, covering `/home`, `/Users`, `C:\Users`) was retained. All `jerry ast` diagnostic/error messages now print to stderr, so stdout carries only the JSON/render payload for pipeline consumers (#337, #341, #371)
- **fix(deps):** constrain `click>=8.3.3` (resolves 8.4.2) via `[tool.uv]` constraints — remediates PYSEC-2026-2132 command injection in `click.edit()`, the sole finding keeping the daily scheduled scan red since ~2026-07-18 (#336)
- **fix(ci):** create the missing `security-alert` GitHub label — the scheduled scan's rolling-alert issue step had failed on every run since ~2026-07-18 because the label was never created; alerting now proven end-to-end (run 31039187847 → alert issue #335)
- **fix(deps):** bump 5 transitive dependencies to patched versions via `[tool.uv]` constraints — urllib3 2.7.0, pip 26.1.2, pydantic-settings 2.14.2, msgpack 1.2.1, mako 1.3.12 — clearing 9 pip-audit advisories (PYSEC-2026-141/142, PYSEC-2026-196, CVE-2026-3219, CVE-2026-6357, GHSA-4xgf-cpjx-pc3j, GHSA-6v7p-g79w-8964, CVE-2026-44307) (#301)
- **ci(release):** split `release.yml` so that only the `release` job can write to the repository. `validate`, `ci` and `build` have `contents: read` and check out without credentials; `build` makes only the software bill of materials (SBOM). `release` checks the tag and the version, then makes both archives and the checksums itself from the tagged commit, with a script that has its own tests (`scripts/release/`), before it attests and publishes. A manual run does the checks that need no tag, and the packing, without the attestation and the release. The SBOM tool is pinned (#433)
- **ci(release):** the release notes cut the `[skip-bump]` marker out of each commit subject, in any letter case, and still list every commit; before, the marker, a flag for the version bump workflow, showed in the notes (#433)

### Removed
- Delete `requirements.txt`, `requirements-dev.txt`, `requirements-test.txt` — dead pip artifacts that triggered broken Dependabot PRs (#251); uv-only per H-05
- Remove pip fallback from release archive — `release.yml` no longer bundles requirements files
- Remove all `pip install` instructions from docs, error messages, and CI comments — replaced with `uv add`/`uv tool install`/`uv run`

### Fixed
- **fix(transcript):** `jerry transcript parse` no longer leaves files of a failed run or of an earlier one in its output folder — the command created the folder before it checked the format and parsed the file, so a failed run left an empty folder or part of the output, and chunks of an earlier, longer transcript stayed next to the new ones. The output is now built in a temporary folder and copied once parsing and chunking have succeeded, after the `index.json` and `chunks/chunk-NNN.json` of the earlier run are removed, also with `--no-chunks`; other files in the folder are kept (#495)
- **fix(hooks):** the SessionStart and UserPromptSubmit hooks now print the context they add as `hookSpecificOutput.additionalContext`, next to `hookEventName`, the only field of a hook's JSON output from which Claude Code reads added context — both hooks printed a top-level `additionalContext` key, which Claude Code drops: a session's debug log shows the project, quality and resume context at session start dropped, and the prompt hook printed its context-fill and quality-rule text in the same shape, so the same rule applies to it, though no session has shown that; tests now run both hooks in-process and check what they print against the shipped schemas, and the tests that read the old key read the new one (#327)
- **fix(hooks):** remove the two `_comment` keys from `hooks/hooks.json` — Claude Code does not define that key on an entry of a hook event, so it ignored both and showed a notice about them at the start of every session; `schemas/hooks.schema.json` no longer accepts `_comment` either, so the repository's checks now fail on the key that Claude Code ignores, and a new test fails when an entry of `hooks/hooks.json` has a key other than `matcher` and `hooks` (#468)
- **fix(ci):** send only `coverage.xml` to Codecov (`disable_search: true`), so an old coverage report committed as project evidence is no longer uploaded with it — Codecov last processed an upload of `main` on 25 February 2026 (the latest, read on 19 November, was refused as expired), and Codecov has shown no coverage numbers on pull requests since. A new `codecov.yml` asks for the pull request comment with the project coverage number, sets the `codecov/project` and `codecov/patch` statuses to informational (they report success whatever the coverage), and makes Codecov say on the pull request when it cannot process an upload
- **test(security):** make the allowlist test fixtures independent of the wall clock — three tests in `tests/security/test_audit_allowlist.py` built their accepted-vulnerability entry with a fixed `review_by` date of 2026-08-30, and the script counts an entry as expired once today reaches that date, so from 2026-08-30 on those three tests failed in every run. Both dates of the entry (`accepted_on` yesterday, `review_by` 30 days ahead) are now derived from the current day by one helper, which keeps the entry unexpired and inside the 90-day cap on any day. Only the test file changes; the script and `.github/security/audit-allowlist.yml` are untouched (#418)
- **fix(ci):** security-scan CVE alert issue now lists the actual findings and a valid date (STORY-028 AC-4) — the `security-audit` composite action exposes a `vuln-details` output (pip-audit `--desc` table), `security-scan.yml` embeds it in a fenced block, and the scan date is computed in-shell via `date -u` instead of the non-existent `github.run_started_at` context property that rendered blank (#301)
- **fix(ci):** correct `cyclonedx-py` output flag from `--outfile` to `-o` — fixes v0.31.4 release SBOM generation failure
- Migrate 7 enum classes from `(str, Enum)` to `StrEnum` in `docs/schemas/types/session_context.py` — Python 3.11+ modernization, unblocks ruff 0.15.10 UP042 rule
- **ci(concurrency):** no run of `ci.yml` on `main` is cancelled by another run any more — a push now has a concurrency group of its own (its run id) instead of the group that every push shared, and the runs of one pull request still share one, so a newer run still cancels an older one. On 2026-11-20 the run for `main`'s head (run 44785063452) was cancelled soon after a run for an older merge, created 71 seconds after that merge, joined the same group; `main`'s head was left with no finished CI run and no coverage upload. `tests/security/test_ci_concurrency_guard.py` reads the setting
- **fix(ci):** replace bare `python3 -m py_compile` with `uv run python -m py_compile` in plugin-validation — closes last H-05 violation
- **fix(ci):** scope `pull-requests:write` to `coverage-report` job only — eliminates PR write blast radius for 14 jobs (TASK-021)
- **fix(ci):** restrict push triggers to `main`/`master` branches — closes untrusted-branch CI trigger attack surface (TASK-022)
- **fix(ci):** migrate lint, type-check, security jobs to `uv sync --frozen` — eliminates 4 H-05 violations and closes supply chain gap (TASK-017)
- **fix(ci):** scan full dependency tree via `uv export --all-extras` for pip-audit — replaces 3-package hand-picked list with complete lockfile audit (TASK-018)
- **fix(hooks):** quote `${CLAUDE_PLUGIN_ROOT}` in the six hook commands of `hooks/hooks.json` — On macOS, Claude Desktop keeps plugins under Application Support, a path with a space, so the shell split the unquoted path, uv could not find the plugin folder and the hooks failed, and the failing PreToolUse hook refused every Bash, Write and Edit call; the agent and skill instructions that pass the plugin folder to `uv run --directory` quote it now too, because Claude Code puts the path into their text, and a new test starts each hook command from a folder whose path has a space (#435)

### Changed
- **docs(proj-024):** worktracker traceability for the ruff 0.16.1 formatting alignment — EN-010/TASK-036 entities with full evidence chain including the review-rejected `projects/**` formatter-exclusion shortcut and its correction; EPIC-003 Phase 4 reopen/re-close window documented (#339)
- **docs(proj-024):** worktracker audit + remediation — evidence-based closure of 5 security-hardening items via 6 independent verifier reports, hierarchy restructure (container enablers EN-008/EN-009), 2 lost entities recreated, 30 completion dates backfilled from git evidence, manifest rebuilt (86/86 entities consistent, re-audit PASSED)
- **refactor(ci):** remove redundant `test-pip` job (8 matrix cells) — uv test matrix provides equivalent coverage (TASK-016)
- **refactor(ci):** consolidate 6 validation jobs (`lockfile-check`, `template-validation`, `frontmatter-validation`, `license-headers`, `version-sync`, `hard-rule-ceiling`) into single `validation` job (TASK-019)
- **refactor(ci):** merge `lint` and `type-check` into `static-analysis` job with shared `uv sync --frozen --extra dev` (TASK-020)

### Added
- ADR-secscan-hardening-001: dependency security-scan pipeline hardening — DRY composite audit action, owner CVE accept-list with `review_by` expiry, non-blocking CI policy, and the meaningful-audit guard (#301)
- **feat(ci):** composite action `.github/actions/security-audit` — unified pip-audit scan with CVE accept-list, D5 meaningful-audit guard, and `vuln-found` output for downstream issue management (#301)
- `.github/security/audit-allowlist.yml` — CVE accept-list with 90-day expiry enforcement; empty by default (all current CVEs have published fixes)
- `scripts/security/audit_allowlist.py` — fail-closed parser for the accept-list: validates required fields, enforces 90-day cap, checks expiry, emits `--ignore-vuln` flags for pip-audit (#301)
- **feat(ci):** `security-scan.yml` hardened — scheduled scan now uses composite action (fixes E4 false-green bug), adds auto-issue creation/update/close via `gh` CLI for rolling CVE alert management (#301)
- CODEOWNERS entries for `.github/actions/` and `.github/security/` — requires maintainer review to prevent supply-chain attacks via action script or CVE suppression abuse (#301)
- ADR-output-path-resolution-001: Unified Output Path Resolution Protocol (P1/P2/P3/P4 layered resolution chain)
- AD-M-011 MEDIUM standard: agents SHOULD use project-relative output paths per ADR-output-path-resolution-001
- `filename_pattern` field in agent-governance-v1.schema.json for Priority 2 base-path resolution
- `skill-output-path-enforcement` pre-commit hook (L5 CI gate) — prevents regression to `skills/*/output/` paths
- `.gitignore` rule for `skills/*/output/` to prevent future accumulation
- Domain-first ADR naming convention: `ADR-{domain-slug}-{NNN}` (ADR-agent-design-001, ADR-routing-triggers-001, ADR-output-path-resolution-001)
- Output Path Resolution section in 32 agent .md files with H-31 engagement-id fallback and Tier 1 ADR reference
- P1/P2/P3 output path options in prompt-templates.md Templates 2 and 3
- CHANGELOG.md using Keep a Changelog format, enforced by CI (`changelog-check` job)
- CI enforcement: `changelog-check` job in `ci.yml` fails PRs that don't update CHANGELOG.md (exempts bots, `[skip-changelog]` escape hatch)
- Dependabot configuration for automated GitHub Actions and pip dependency updates (`.github/dependabot.yml`)
- Reference documentation for CI/CD pipeline security controls (`docs/reference/ci-cd-pipeline-security.md`)
- Explanation documentation for CI/CD supply chain security model (`docs/explanation/ci-cd-supply-chain-security.md`)
- Three Diataxis how-to guides for CI/CD operations: update SHA-pinned action, add CI job, add GitHub Actions dependency (#155, #156, #157)
- `SecurityEnforcementEngine` — consolidated pre-tool-use security enforcement with 82 tests covering blocked paths, sensitive files, dangerous commands, git force push blocking, PII/secrets detection (#150)
- `PatternLibraryAdapter` — wraps existing patterns.yaml for secrets/PII detection with T-06 compliance
- `SecurityRules` — injectable frozen dataclass for security rule definitions

### Fixed
- **BUG-006**: Agent output paths hardcoded to `skills/*/output/` replaced with project-relative `projects/${JERRY_PROJECT}/` paths across 107 config files, 32 agents, 13 skills per ADR-output-path-resolution-001 (#230)
- **BUG-012**: 5 pm-pmm agents migrated from repo-root `docs/pm-pmm/` to project-relative paths (#245)
- **BUG-013**: 2 prompt-engineering agents — `{PROJECT_ID}` placeholder replaced with `${JERRY_PROJECT}` env var (#246)
- **BUG-014**: 12 agents across adversary/transcript/saucer-boy-fw/worktracker — governance YAML `output:` sections added (#247)
- **BUG-007**: tspec-generator RULE-OT-04 fallback for unrecognized extension outcomes — warns instead of silent skip (#195)
- **BUG-008**: tspec-analyst staleness detection — cross-references Feature file snapshot against live UC flow count (#197)
- **BUG-009**: tspec-analyst aggregate coverage mode across multiple slices (#196)
- **BUG-010**: uc-slicer Step 0 duplicate slice_id detection with H-31 clarification (#199)
- **BUG-011**: Banned-term check uses word-boundary matching (`\b`) instead of substring matching (#198)
- Diataxis SKILL.md plural/singular naming inconsistencies (`howto/` to `how-to/`, `explanations/` to `explanation/`)
- **BUG-001**: Memory-keeper MCP tool names corrected across 26 governance files — `store`/`retrieve`/`search`/`list`/`delete` replaced with actual API names `context_save`/`context_get`/`context_search`/`context_session_list`/`context_batch_delete` (#111)
- **BUG-002**: Version bump regex case sensitivity verified already implemented (src/version/ bounded context with case-insensitive regex) (#132)
- **BUG-005**: Hook tests rewritten from `scripts/tests/` to `tests/` targeting CLI enforcement — deleted `test_hooks.py`, `test_patterns.py`, removed pytest.ini `--ignore` entries (#214)
- **BUG-007**: 8 broken mkdocs anchor links fixed across 7 docs files — heading renames in INSTALLATION.md, missing References section in rescore report, truncated nav-table slugs in voice scores (#213)
- 8 bypass vectors closed: null byte injection, non-string type confusion, subshell cd evasion, multi-space git push, two-stage download-execute, non-rm destructive deletion, path suffix false positives
- Claude Code settings migrated from deprecated fields to schema-valid configuration — removed invalid `hooks`, `stash`, `grep` fields (#180)
- Skill-level permission entries added to `settings.local.json` so proactive skill invocations (H-22) don't prompt for permission (#181)
- Deprecated Bash command patterns (`/bin/bash`, `bash -c`) replaced with direct command syntax in all settings permission entries (#182)
- `pymdown-extensions` upgraded to 10.21.2 — fixes `filename=None` crash with Pygments 2.20.0 in mkdocs code block rendering
- Flaky 50-file batch performance test thresholds relaxed from 500ms to 1000ms to handle pre-commit hook concurrent load
- `uv.lock` regenerated after Dependabot pip updates caused lockfile drift — unblocks CI on main

### Changed
- Dependabot `package-ecosystem` switched from `pip` to `uv` — updates both `pyproject.toml` and `uv.lock` together, preventing future lockfile drift
- Added `uv lock --check` CI job for lockfile freshness verification at PR time
- 28 stale eng-team output files removed from `skills/eng-team/output/` (600K)
- ADR-PROJ007-001 renamed to ADR-agent-design-001 (domain-first naming convention)
- ADR-PROJ007-002 renamed to ADR-routing-triggers-001 (domain-first naming convention)
- quality-enforcement.md References table: added Location column with file paths for ADR-EPIC002-001/002
- `hooks.json`: PreToolUse consolidated from dual hooks (standalone script + CLI) to single CLI path; NotebookEdit added to matcher
- `hooks.json`: SubagentStop consolidated from dual hooks (standalone handoff script + CLI lifecycle) to single CLI path — handoff orchestration superseded by `/orchestration` skill (#178)
- `hooks/pre-tool-use.py`: Updated wrapper with consolidation documentation
- `version-bump.yml`: `workflow_dispatch` now respects `[skip-bump]` marker to prevent double-bumping (F-004)
- `ci.yml`: Removed redundant `uv run python scripts/validate-agent-frontmatter.py` step — P-003 check now included in `uv run jerry agents validate-frontmatter` (#193)
- `ValidateFrontmatterCommandHandler`: Split from 1 file (H-10 violation) into 4 files — `validate_frontmatter_command.py`, `validate_frontmatter_command_handler.py`, `frontmatter_file_result.py`, `validate_frontmatter_result.py` (#193)
- `ValidateFrontmatterCommandHandler`: P-003 Agent/Task tool restriction check ported from standalone script — detects delegation tools in non-T5 agents with governance.yaml tier lookup and fail-closed semantics (#193)

### Removed
- `scripts/pre_tool_use.py` — deleted, all security enforcement ported to `SecurityEnforcementEngine` via CLI (#177)
- `scripts/subagent_stop.py` — deleted, lifecycle tracking consolidated to CLI handler (#178)
- `scripts/validate-agent-frontmatter.py` — deleted, all validation including P-003 check ported to CLI handler (#193)
- `scripts/tests/` — entire directory removed, all tests migrated to `tests/` (#214)
- `pytest.ini`: Removed `--ignore` entries for `scripts/tests/test_hooks.py` and `scripts/tests/test_patterns.py`; removed `scripts/tests` from `testpaths`

### Added
- `.gitattributes` — comprehensive cross-platform line ending normalization (136 lines, red-team reviewed) with LF enforcement for all text files, CRLF for Windows scripts, binary markers, semantic diff drivers (#116)
- `tests/unit/agents/test_p003_agent_tool_restriction.py` — 8 tests for P-003 Agent tool restriction in CLI handler (#193)
- `docs/audits/h32-parity-audit-20260330.md` — full cross-project H-32 GitHub Issue parity audit (20 projects, 89 issues, 37 entities)

### Security
- Memory-keeper MCP tool names corrected from wrong names (`store`/`retrieve`) to actual API names (`context_save`/`context_get`) in `.claude/settings.local.json`; wildcard `mcp__memory-keeper__*` retained for trusted server access
- P-003 enforcement consolidated: Agent/Task tool restriction now enforced by single CLI handler with fail-closed governance.yaml lookup, replacing dual-path enforcement (standalone script + CLI) (#193)

## [0.28.0] - 2026-03-12

### Added
- `/use-case` skill — guided use case authoring (uc-author) and Jacobson UC 2.0 slicing (uc-slicer) with Cockburn 12-step methodology, rejection artifact pattern for inter-agent error propagation, and 2D detail_level x realization_level state matrix ([#109](https://github.com/geekatron/jerry/issues/109), [PR #149](https://github.com/geekatron/jerry/pull/149))
- `/test-spec` skill — BDD test specification generation from use cases via Clark transformation (tspec-generator) with 7 Cs coverage analysis (tspec-analyst) ([#109](https://github.com/geekatron/jerry/issues/109), [PR #149](https://github.com/geekatron/jerry/pull/149))
- `/contract-design` skill — API contract generation from use case realization artifacts producing OpenAPI 3.1 specifications (cd-generator) with 9-step validation (cd-validator), three-layer description quality validation, and PROTOTYPE review checklist ([#109](https://github.com/geekatron/jerry/issues/109), [PR #149](https://github.com/geekatron/jerry/pull/149))
- `use-case-realization-v1.schema.json` — JSON Schema (Draft 2020-12) for use case artifact YAML frontmatter validation with allOf conditional constraints for lifecycle state consistency
- `test-specification-v1.schema.json` — JSON Schema (Draft 2020-12) for BDD Feature file YAML frontmatter validation
- Rejection artifact pattern (`{artifact_path}-rejection.yaml`) — structured inter-agent error propagation with T1-T5 security mitigations (ADR-PM001)
- `work/` fallback output paths for all 6 PROJ-021 agents when `JERRY_PROJECT` is not set ([#192](https://github.com/geekatron/jerry/issues/192))

## [0.25.0] - 2026-03-09

### Fixed
- **BUG-003**: `version-bump.yml` fails because `uv sync` re-resolves dependencies and dirties `uv.lock` — replaced all bare `uv sync` with `uv sync --frozen` across CI workflows ([#151](https://github.com/geekatron/jerry/issues/151), [PR #152](https://github.com/geekatron/jerry/pull/152))
- **BUG-003/F-003**: Skip-bump guard changed from `author.name` (spoofable via `git config`) to `github.actor` (authenticated identity set by GitHub)

### Security
- **EN-001**: All GitHub Actions pinned to commit SHAs instead of floating tags to prevent supply-chain attacks via tag force-push ([#153](https://github.com/geekatron/jerry/issues/153), [PR #154](https://github.com/geekatron/jerry/pull/154))
  - `actions/checkout` — `@v5` → `@08c6903cd8c0fde910a37f88322edcfb5dd907a8`
  - `astral-sh/setup-uv` — `@v5` → `@d4b2f3b6ecc6e67c4457f6d3e41ec42d3d0fcb86`
  - `actions/upload-artifact` — `@v4` → `@ea165f8d65b6e75b540449e92b4886f43607fa02`
  - `actions/download-artifact` — `@v4` → `@95815c38cf2ff2164869cbab79da8d1f422bc89e`
  - `softprops/action-gh-release` — `@v2` → `@da05d552573ad5aba039eaac05058a918a7bf631`
  - `actions/github-script` — `@v7` → `@60a0d83039c74a4aee543508d2ffcb1c3799cdea`
  - `MishaKav/pytest-coverage-comment` — `@main` → SHA-pinned
- **EN-001**: `uv` binary pinned to `0.10.9` across all workflows (previously `version: "latest"` partially defeated SHA pinning)
- **EN-001**: `bump-my-version` pinned to exact version `1.2.7` to prevent supply-chain attacks via PyPI
- **EN-001**: Prerelease label input validated as alphanumeric-only to prevent shell injection via `workflow_dispatch`
- **EN-001**: Pip tool versions pinned in CI — `pyright==1.1.408`, `pip-audit==2.10.0`, `filelock==3.20.3`, `mypy==1.19.1`, `ruff==0.14.11`

### Changed
- **EN-001**: `release.yml` migrated from pip fallback to uv-only (`uv sync --frozen` + `uv run`) — H-05 compliance
- **EN-001**: `docs.yml` migrated from `actions/setup-python` + `pip install` to `astral-sh/setup-uv` + `uv sync --frozen --extra dev` — H-05 compliance
- **EN-001**: All `uv sync` calls across `ci.yml` now use `--frozen` flag for reproducible builds

## [0.24.0] - 2026-03-08

### Added
- Product Management and Product Marketing (`/pm-pmm`) skill with 5 specialized agents
- User Experience (`/user-experience`) skill with 10 framework specialist agents

---

> **Enforced**: The `changelog-check` CI job fails any PR that does not modify this file.
> Exempt: Dependabot PRs, version-bump bot commits, and PRs with `[skip-changelog]` in the title.
> The version-bump workflow promotes `[Unreleased]` entries to a versioned section when a new release tag is created.
