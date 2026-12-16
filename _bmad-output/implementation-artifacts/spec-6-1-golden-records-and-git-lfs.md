---
title: 'Story 6.1: Golden records and Git LFS'
type: 'feature'
created: '2026-12-15'
status: 'in-progress'
baseline_commit: '3c46ffa3645bb2acec17f2413503b30e738b0e55'
route: 'dispatch'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-6-context.md'
  - '{project-root}/_bmad-output/specs/spec-6-1-golden-records-and-git-lfs/SPEC.md'
  - '{project-root}/_bmad-output/specs/spec-6-1-golden-records-and-git-lfs/golden-records.md'
  - '{project-root}/_bmad-output/specs/spec-6-1-golden-records-and-git-lfs/storage-and-ci-budget.md'
  - '{project-root}/CLAUDE.md'
---

<frozen-after-approval reason="human-owned intent - do not modify unless human renegotiates">

## Intent

**Problem:** Nothing binds Audio's approval to the exact bytes heard, so a changed sound could pass CI, and a re-render could inherit a sign-off for audio nobody heard (AD-15, design log (q), (v)). The repo is public on GitHub Free LFS, so golden storage and download bandwidth are cost items.

**Approach:** A golden manifest and one sign-off record per recipe and rate, a dev-PC sign-off tool, and a full-tier golden check on every AD-9 platform that compares each render's WAV SHA-256 with its record, never fetching LFS. The F11 Drift wording chore and the CI-ratio estimate ride along. Record fields, verdicts and must-fail cases: `golden-records.md`; storage and CI figures: `storage-and-ci-budget.md` (both in `context`).

Decisions (planning, 2026-12-15; Audio can overrule any at approval):

1. **48 kHz only in LFS (Audio).** WAVs at `golden/wav/<stem>-48000.wav`. A 44.1 kHz record has `audio: local-backup` and no WAV. `.gitattributes` routes only `golden/wav/**` to LFS (the `golden/README.md` negation line goes), so `golden/manifest.json` and `golden/records/*.json` stay plain text that CI reads.
2. **No LFS fetch anywhere but Audio's.** `.lfsconfig` sets `lfs.fetchexclude = golden/**`. Workflows set `GIT_LFS_SKIP_SMUDGE: 1` and never `lfs: true`. A 48 kHz golden's file hash is its LFS pointer `oid sha256`. The "Include Git LFS objects in archives" setting is off (Audio confirmed).
   - In CI a `golden/wav/*` file must be a strict pointer (`version`, `oid sha256:<64 hex>`, `size`; LF or CRLF), and anything else fails. On the dev PC a real WAV (after `git lfs pull --include`) is hashed instead.
   - A layout test checks that every indexed `golden/wav/*` blob is a pointer. A `hash-compare` step checks that each is under 1 KiB at run time.
3. **Lookup by recipe and rate.** The record holds the determinism key at sign-off. A render whose key differs but whose WAV hash matches passes as "carried over". This amends the AC wording "keyed by determinism key"; design log (mmm) records the amendment, because a key-named path would turn a re-key into a missing golden.
4. **Golden render.** `arcani-render RECIPE --rate R --mode final`, hashing the whole WAV file (header included). The manifest entry names the recipe, rates and mode. Any non-zero exit fails the entry, exit 4 included, even though that exit still writes a WAV. The only build change is a static link of `arcani-render` on Android (`if(ANDROID) ... -static`, as in hashprobe and longrun); its behavior and bytes are unchanged.
5. **Sign-off tool** `tools/golden_signoff.py` (dev PC): takes the heard WAV, renders the recipe itself, and refuses unless the two files are byte-identical. It writes the record with the SHA-256 it computed (no hash argument exists) and copies the 48 kHz WAV into `golden/wav/`. It refuses when `CI` or `GITHUB_ACTIONS` is set, when `git status --porcelain` shows changes under `engine/`, `cli/` or the recipe, and when the recipe has no stored gain (final mode). The record stores the commit.
6. **Golden check** `tools/golden_check.py`:
   - `render` mode runs in each platform job (windows-x64, windows-arm64, macos-arm64, android-arm64). It renders every non-pending entry and uploads `golden-<platform>` with hash and determinism key. For a (platform, entry) pair in tolerance mode, it also uploads that WAV (`retention-days: 1`), and windows-x64 uploads its own for that entry.
   - `compare` mode runs in `hash-compare` and applies the verdict table.
   - Tolerance is keyed per (platform, `golden-<stem>-<rate>`) in `ci/hash_tolerance.json` through the existing `load_tolerance`. The level is measured on the decoded 24-bit WAV data chunks, not float32.
   - The check reads `sprint-status.yaml` with a stdlib parse of the one `development_status` key, because `hash-compare` runs `uv run --no-project` without PyYAML.
7. **Self-test entry.** One short compile-accepted fixture with a stored gain that exits 0 in final mode at both rates gets committed test records and a hand-written 48 kHz pointer in `tests/data/golden-selftest/` (not LFS-routed). Name the fixture in Implementation Notes.
   - A test helper, not the sign-off tool, builds the records from dev PC renders, pinned like `ci/hash_expected.json`.
   - Every platform job renders the entry, and compare runs against it with `--golden-dir`, so the render, pointer and compare path is proven on four platforms before any starter exists.
8. **Pending.** A manifest entry `{"status": "pending", "story": "<sprint key>"}` passes as pending while `6-7-provisional-sign-off-session-and-v0-1-gate-report` is not `done` in `sprint-status.yaml`, and fails after. A missing 6-7 key, or a pending story key absent from `sprint-status.yaml`, fails. The manifest lists Focus, Learn, Relax and Sleep as pending against 6-3 to 6-6.
9. **Drift (F11, Audio option A).** Reword the "Timing error of a rate or the beat rate" bullet to "a rate's phase error, judged against 1 ms at its center rate". Note that a tiny nonzero center beat rate can false-fail. Add one worked vector, built from an inline recipe at a 1e-8 Hz center beat rate under its own key and table. It must not be a fixture under `recipes/`, where the all-recipes drift test would fail on it. Row `drift-8h` is unchanged. Close deferred-work B6.
10. **CI ratios (retro action 2).** A new `docs/ci-setup.md` section records the ratios (pytest on CI about 4 to 5 times the 4-worker dev PC; long renders about 0.5 times) and the estimate: near zero for 6.1, plus the self-test renders; about 4.2 min per platform once all four starters are signed.

## Boundaries & Constraints

**Always:**
- A fresh-context QA agent writes the failing tests first, as a tests-only commit.
- Every verdict in `golden-records.md` has a harness test, and every must-fail case is doctored in a temp copy.
- New jobs or steps update `FULL_JOBS`, `REQUIRED_JOBS`, `verdict.needs` and the budgets together. Log the PR run's times in the design log (next id (mmm)).
- Docs pass `tools/check_wording.py`.

**Never:**
- Change engine output bytes, any hash pin in `ci/hash_expected.json`, or product `arcani-render` behavior.
- Add a starter recipe, a real golden WAV, or a real sign-off.
- Let any workflow invoke the sign-off tool or write under `golden/`.
- Weaken a threshold, or change row `drift-8h`.
- Enforce the design log (ee) tolerance-entry condition in `hash_compare.py`; it stays deferred.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Signed | render hash = record = pointer oid | pass, stage shown | N/A |
| Re-key | engine version bumped, bytes equal | pass, "carried over" | N/A |
| Changed render | one render byte differs | fail | names recipe, rate, platform |
| Unsigned | `full` golden WAV one byte changed (oid differs) | fail, "unsigned" | names record |
| Missing | record or 48 kHz pointer absent | fail | names entry |
| Pending | 6-7 not done / done | pass pending / fail | names entry and story |
| Tolerance | doctored config, diff below / above -100 dBFS | pass / fail, golden hash skipped | names platform |
| Sign-off misuse | no record, WAV differs from render, `CI` set, dirty engine tree, no stored gain | refused, non-zero exit | message names the cause |
| Bad manifest | unknown recipe, rate outside 44100/48000, duplicate entry, orphan record | fail | names entry |
| Not a pointer | real WAV or malformed pointer in `golden/wav/` in CI | fail | names file |
| Render assertion | `arcani-render` exits 4 | entry fails | names exit code |

</frozen-after-approval>

## Code Map

- `tools/hash_compare.py:159-200` `load_tolerance`, `:63-64` platforms and reference: reuse. `measured_dbfs` :140 decodes float32, so add a 24-bit decode for WAVs. Do not change compare mode.
- `.github/workflows/full.yml`: probe steps windows-x64 :191-204, windows-arm64 ~:312, macos-arm64 ~:425, android-arm64 :563-609; `android-build` :448 (add `arcani-render` to the `android-probe-binary` upload and its static check :532); `hash-compare` :1699-1759. Every `actions/checkout` has no `lfs:` key.
- `cli/main.cpp:808-810`, `cli/report.cpp:174-240`: `determinism_key` in the report; there is no WAV hash today. Exit codes `cli/main.cpp:50-58`.
- `cli/CMakeLists.txt:28-30`: add the Android static link (pattern `tests/hashprobe/CMakeLists.txt:27`); `full.yml:529-538` static file check.
- `hash-compare` runs `uv run --no-project` (`full.yml:1743,1749`); `ci/wall_time_budget.json:16` android-arm64 is 5 min (starters at about 4.2 min per platform will need a raise in 6.3).
- `tests/python/test_ci_workflows.py`: `runs`, `job_text`, `all_uses`, `step_index` (:196-210, :492-504); patterns `test_hash_compare_job` :345, `test_probe_jobs_write_and_upload_manifest` :338; `FULL_JOBS` :157, `PROBE_JOBS` :174. `tools/ci_verdict.py:26` `REQUIRED_JOBS`.
- `tests/python/test_repo_layout.py:18-29`: matches the literal `golden/**`. Update it to `golden/wav/**`, and assert with `git check-attr` that `golden/manifest.json` and `golden/records/*` are not LFS. `.gitattributes`, `golden/README.md`.
- `tools/check_recipes_unchanged.py`: model for a "golden unchanged" CI step.
- `tools/check_row_coverage.py:29-36,100`: sprint-status reading (`yaml.safe_load`, `--sprint-status` override); pyyaml is dev-only, so run with `uv run --locked`.
- `tools/signal_spec_vectors.py:5746` `drift_signals(recipe, fs)` takes a dict; inline precedent `component_cases` :2936; tables :6628-6639. `tests/python/test_signal_spec_core.py:252-290` doc-equals-JSON (update the per-section table count). `tests/python/test_drift_analytic.py:190-226`, `tests/cpp/test_drift.cpp:281-318` read the fixture rows only.
- `docs/signal-spec.md` Drift :2873, the bullet to reword :2891; `_bmad-output/implementation-artifacts/deferred-work.md:145-147` B6 (close as "(closed by Story 6.1: ...)").
- `docs/ci-setup.md` (41 lines, no timing section); `docs/design-log.md` (Current state table :12; entries from :93).

## Tasks & Acceptance

**Execution:**
- [x] `docs/signal-spec.md`, `tools/signal_spec_vectors.py`, `tests/data/signal_spec_vectors.json`, `docs/design-log.md` -- Drift rewording and worked vector; new Golden records passage (record, manifest, verdicts); entry (mmm) with the LFS quota figures and remedy -- spec before code.
- [x] Failing tests (QA agent, tests-only commit) -- record schema, sign-off tool, check verdicts, tolerance branch, pending, workflow structure (no LFS fetch, no golden writes, golden steps on four platforms), repo layout -- tests first.
- [x] `tools/golden_signoff.py`, `tools/golden_check.py`, `golden/manifest.json`, `golden/README.md`, `.gitattributes`, `.lfsconfig`, `tests/data/golden-selftest/` -- tools, pending manifest, routing, self-test records.
- [x] `cli/CMakeLists.txt`, `.github/workflows/full.yml`, `tools/ci_verdict.py`, `ci/wall_time_budget.json` -- Android static link; `GIT_LFS_SKIP_SMUDGE`; render steps; compare, pointer-size and golden-unchanged steps in `hash-compare`; android `arcani-render` upload.
- [x] `docs/ci-setup.md`, `deferred-work.md` -- ratios and estimate; close B6.
- [ ] After the PR run: log job times against the estimate in the design log.

**Acceptance Criteria:**
- Given the full suite on the dev PC and in CI, when it runs, then everything passes, no existing hash pin changes, and the four starters report pending.
- Given a PR into main, when the full tier runs, then all four platforms render the self-test entry and match its record, no job fetches an LFS object, and a doctored compare (changed byte, missing record, late pending) fails the verdict.

## Implementation Notes

- **Self-test fixture (decision 7):** `recipes/fixtures/valid/stub-chain-1s-beat-6.json` (1 s, stored gain -10.00 dB, exit 0 in final mode at both rates; its final render is already pinned on four platforms as `stub-chain-final-*`). Records and the 48 kHz pointer are written by the test helper `tests/python/golden_selftest.py` (dev PC renders; sha256 44100 `4bbd6511...`, 48000 `e83a9a82...`, 288044 bytes), never by the sign-off tool. Entry name `selftest-stub-chain`.
- **Interfaces:** as written in `docs/signal-spec.md`, Golden records. `tools/golden_check.py` modes `render`, `compare`, `pointers`, `unchanged`; `--golden-dir` repeatable, relative paths read from the working directory, default `<repo root>/golden`. `tools/golden_signoff.py` imports its schema and render helpers from `tools/golden_check.py`.
- **No new jobs:** render steps in the four probe jobs, and pointers, compare and unchanged steps in `hash-compare`, so `FULL_JOBS`, `REQUIRED_JOBS`, `verdict.needs` and `ci/wall_time_budget.json` are unchanged; budgets get revisited from the PR run.
- **Test fix during implementation:** `tests/python/test_golden_signoff.py` helper `draft(tmp_path, rate=48000, **change)` swallowed a supplied `rate` key as its own parameter, so the `[rate]` supplied-field case never put `rate` in the draft. `rate` is now positional-only; no assertion changed.
- **Dev PC configure:** a change to `tests/data/signal_spec_vectors.json` re-runs `tests/cpp/SpecTables.cmake`, about 8 to 10 min of configure on the dev PC; not a hang.

## Spec Change Log

## Review Triage Log

## Verification

**Commands:**
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl` -- expected: build and ctest green.
- `uv run --locked pytest -n auto` -- expected: all pass.
- `uv run --locked python tools/golden_check.py compare --help` and a local compare against the self-test records -- expected: pass with the starters pending.
- `uv run python tools/signal_spec_vectors.py --check` -- expected: no diff.
