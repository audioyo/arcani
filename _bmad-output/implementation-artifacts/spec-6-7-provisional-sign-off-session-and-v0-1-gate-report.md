---
title: 'Story 6.7: Provisional sign-off session and v0.1 gate report'
type: 'feature'
created: '2026-12-27'
status: 'in-progress'
baseline_commit: 'bf13b8e40f3a9285a23e030a97922a2e8450ce07'
route: 'dispatch'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-6-context.md'
  - '{project-root}/docs/listening-checklist.md'
  - '{project-root}/CLAUDE.md'
---

<frozen-after-approval reason="human-owned intent - do not modify unless human renegotiates">

## Intent

**Problem:** All four starters wait for Audio's ears. The sign-off tool does not read the answers, the verdict, or the spot-check coverage, cannot show what is left after a break, and nothing states from evidence whether v0.1 is done.

**Approach:** Two pull requests. Part 1: a stricter sign-off tool with a status view, per-test evidence from CI, and a gate report tool. Part 2: Audio listens and signs the eight renders, the goldens are committed, and the gate report is generated from a full run on main.

## Boundaries & Constraints

**Decisions (Audio, 2026-12-27):**
- A yes answer with verdict `approve` is allowed only when that item's note says why it is acceptable. The gate report lists each one.
- RX is needed only for a suspected click. The `equipment` field says whether RX was used. This narrows `docs/project-plan.md` line 307.
- A wording fix in signed notes needs only a new run of the sign-off tool. A changed answer, coverage, or verdict needs a new listen of the parts concerned.
- The AD-20 title becomes "The spacing rule comes from one spectral component table; the carrier rule reads the recipe". Wording only.

**Always:**
- Sign-off is refused unless every result field is filled in, every item is answered yes or no, and the verdict is `approve`. Note and Time stay optional, except the note on a yes.
- Each result file holds the SHA-256 of the WAV heard, written by a tool. Sign-off is refused when it is not the hash of the `--heard` WAV.
- A 44.1 kHz sign-off is refused unless the heard ranges, merged, cover every transition-list window. The message names each missed entry.
- The draft's signer, date, and coverage equal the result file's. `date` is the day that render's listen was finished.
- A record holds the SHA-256 of its result file, line endings read as LF. The golden check fails when the file is missing or changed.
- The gate fails on any missing evidence. Not found, skipped, or not applicable where a result is expected is never a pass.
- The gate accepts only a full run on main, started by dispatch or schedule, in which every required job succeeded.
- Only Audio answers the checklist and gives the verdict. The agent may type in what Audio reports, never fill a gap.
- An item that fails by ear: commit the rejecting result file and a design log entry; fix on a separate branch under the owning story, with its own review, merged to main first; then re-render all eight. Only renders whose bytes changed lose their record and are heard again.
- Tests first, by a fresh-context QA agent, as a tests-only commit.

**Never:**
- On the 6.7 branches: change an engine sample, recipe, hash pin, or threshold, or bump the engine version.
- Mark 6.7 `done` before the gate report passes.
- Write a golden or record in CI, or fetch LFS there.
- Raise a CI budget without Audio.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected | Error |
| --- | --- | --- | --- |
| Blank result file | recipe, rate, and hash only | refused, names each empty field and item | exit 1 |
| Verdict not approve | `REJECT`, or items listed | refused | exit 1 |
| Yes without a note | verdict `approve` | refused, names the item | exit 1 |
| Notes for older bytes | file's hash is not the heard WAV's | refused, names both hashes | exit 1 |
| Spot check gap | Focus 44.1 kHz without 1490 to 1510 s | refused, names the seam at 1500 s | exit 1 |
| Adjoining ranges | `[[0, 5], [5, 10]]` for window 0 to 10 s | covered | none |
| Two faults | incomplete result file and dirty tree | result file refusal, per the spec order | exit 1 |
| Status, partly heard | 48 kHz coverage `[[0, 1200]]` | "heard 0 to 1200 of 2700 s", rest listed | exit 0 |
| Status, re-rendered | current WAV's hash is not the notes' or record's | needs a new listen | exit 0 |
| Gate, test skipped or absent | in the evidence file its row names | row fails, names the test | exit 1 |
| Gate, same test skipped elsewhere | another job's file | ignored | none |
| Gate, wrong run | PR run, failed job, skipped nightly, or missing artifact | NOT DONE, names it | exit 1 |
| Gate, stale run | relevant file differs from the run's commit | NOT DONE, names the file | exit 1 |
| Gate, pending entry | seven of eight signed | NOT DONE, names the render | exit 1 |

</frozen-after-approval>

## Command Contracts

Usage errors exit 2. Words (`approve`, `yes`, `no`, `full`) ignore case and outer spaces; coverage is compared as parsed values.

- `golden_signoff.py --new-result --recipe R --rate N --heard WAV [--repo-root DIR]`: writes the result file from the template with recipe, rate, and `wav sha256` filled in. Refuses (exit 1) when an existing file has uncommitted content, so notes are never lost.
- `golden_signoff.py --status [--golden-dir DIR] [--repo-root DIR]`: stdout, one line `<stem> <rate>: <state>` per render, then indented `heard`, `remaining`, and `unanswered` lines. No renderer. Current bytes are `build/<stem>-<rate>.wav` under the repo root; when absent, the line adds "current render not found". States, first match wins: `unreadable` (names the problem), `needs a new listen`, `notes changed`, `signed`, `rejected`, `ready to sign` (would pass every result-file check), `heard, answers missing`, `partly heard`, `not started`.
- Sign-off itself keeps its options; a missing `--recipe`, `--rate`, or `--heard` stays a usage error. At 48 kHz only `full` is accepted.
- `gate_report.py --artifacts DIR --run-json FILE --renders DIR --out FILE [--golden-dir DIR] [--repo-root DIR]`: `--artifacts` has one folder per artifact name; `--run-json` is `gh run view ID --json workflowName,headBranch,headSha,event,conclusion,jobs`; `--renders` holds `<stem>-<rate>.wav` and `.report.json`. The report is always written; the first line after the title is `Verdict: DONE` or `Verdict: NOT DONE`. Exit 0 or 1.
- Evidence files: `evidence-windows-x64/{catch2,pytest}.xml`, `evidence-scan-full-windows-x64/{sweep,starters}.xml`, `evidence-golden/golden-<platform>/manifest.json`.

## Code Map

- `tools/golden_signoff.py`: `load_draft`, `check_result_file`, `signoff`. Completeness and coverage refusals go in the result-file step; the hash match goes in the heard-WAV step. Turn `Unreadable` from the transition list into `Refused`.
- `tools/check_listening_result.py`: `FIELDS` gains `wav sha256`. Keep `result_problems` structure only, so half-filled files pass during a session; add a completeness function, no new flag.
- `tools/transition_list.py`: reuse `transition_list(recipe, window_s)`; do not change it. Windows are already clipped to the render.
- `tools/golden_check.py`: `RECORD_KEYS`, `record_problems`, `compare_signed` gain `listening_result_sha256`; the LF hash helper lives here (a test copies this file without other tools). Self-test records may lack both listening keys; the file is read only when the hash key is present.
- Tests that reverse or must hold for both pending and signed entries, with real WAVs on the dev PC, proved in part 1 on a doctored signed copy:
  - `test_golden_check.py`: `test_real_manifest_lists_the_four_starters_pending`, `test_real_manifest_validates_and_reports_pending`, `test_real_golden_dir_holds_no_records_or_wavs_yet`, `test_listening_result_is_checked_by_form_only`, `test_pointers_mode_passes_the_real_golden_dirs`
  - `test_golden_render.py`: the end-to-end self-test; `REQUIRED_RECORD_KEYS` drops both listening keys
  - `test_golden_signoff.py`: `test_signoff_accepts_a_blank_result_file_from_the_template`; `draft()` coverage must cover the fixture's windows
  - `golden_common.Tree` gets its own repo root with recipes and complete result files; `listening_common.result_text` defaults become complete and match `draft()`
- `tests/cpp/CMakeLists.txt`: one ctest entry runs all Catch2 cases. Add reporters `console` and `junit::out=` with an absolute path.
- `tests/cpp/test_determinism.cpp`, `test_drift.cpp`: the block-size and drift cases require the four real starters by name at both rates, one `DYNAMIC_SECTION` each (`focus.json@44100`). Today they check fixtures or any recipe, and drift skips one that does not compile. `test_render_scan.py::test_full_sweep*` fails when a real starter does not compile.
- `.github/workflows/full.yml`: write the evidence files above, upload with `!cancelled()` and default retention. `hash-compare` uploads the four golden manifests as `evidence-golden`; the `golden-*` uploads stay at 1 day, which `test_ci_workflows.py` pins. No push trigger exists, so a merge starts no full run.
- `tools/gate_report.py` (new, dev PC). Each table row names artifact, file, and exact test ID, built from the starters, rates, and windows, so a lost window fails:
  - `test_starters.py` window test: `reference-match`, `envelope-shape`, `frequency-accuracy`, `coupling-timing`, `gain-ramp-min`; the report says these are measured in windows
  - validator test: `carrier-rule`, `spacing-rule`; full-length test: `limiter-idle`, `loudness-tolerance`, `true-peak`
  - full sweep: `click-level`, `dropout-length`, `invalid-samples`; Catch2: `block-size-invariance`, `drift-8h`, both isolation rows (Sleep)
  - `determinism`, `cross-platform`: four platforms' hashes equal each other and the records, or the tolerance comparison
  - `render-speed`: dev PC report, `pass`, WAV hash and determinism key equal to the record's (`ARCANI_REFERENCE_MACHINE=1`)
  - Not applicable is decided from the recipe (no binaural layer, no gamma), never from a result
  - Every other row of `tests/tables/thresholds.tsv` is listed as "covered by the green full run" with a reason. A test fails if a row is in neither list. The implementer checks that each mapped test measures its row.
- Gate order: exactly focus, learn, relax, sleep, each signed `provisional` by Audio at both rates; then `compare`, which alone lets pending pass. Required jobs: `ci_verdict.REQUIRED_JOBS` plus `verdict`.
- Stale check: any difference, uncommitted included, from the run's `headSha`, except `docs/gate-report-v0.1.md`, `docs/timeline-guidebook.html`, `docs/design-log.md`, `_bmad-output/`, `CLAUDE.md`, `.claude/`, `.agents/`.
- S0.5: verdict table in `_bmad-output/planning-artifacts/architecture/architecture-Arcani-2026-10-27/reviews/review-independent-s0-5.md`. Closed means one `lock` or `change` row per decision and no `[REVIEW PENDING]` in the spine. Parser pattern: `tests/python/test_architecture_review.py`.
- LFS: no pre-push hook today; about 2.3 GiB of the 10 GiB quota.

## Tasks & Acceptance

**Part 1, tooling:**
- [x] tests named above, new `tests/python/test_gate_report.py` -- failing tests, one tests-only commit
- [x] `tools/check_listening_result.py`, `tools/golden_signoff.py`, `tools/golden_check.py` -- refusals, new result, status, hashes
- [x] `tests/cpp/CMakeLists.txt`, `.github/workflows/full.yml` -- evidence artifacts
- [x] `tools/gate_report.py` -- report and verdict
- [x] `docs/listening-results/TEMPLATE.md`, `docs/listening-checklist.md`, `docs/signal-spec.md`, `docs/project-plan.md` line 307, `spec-6-2-listening-checklist/` (SPEC and companion), `docs/design-log.md` -- match the tools and Audio's decisions; coverage example as JSON ranges
- [x] `ARCHITECTURE-SPINE.md` -- AD-20 title, with a design log line and memlog entry
- [x] `deferred-work.md`, `sprint-status.yaml`, guidebook -- close the three 6.7 rows and the AD-20 row

**Part 2, session:**
- [ ] eight renders with reports at `build/<stem>-<rate>.wav`, hashes equal to CI, result files made with `--new-result`
- [ ] Audio: four full 48 kHz listens (140 min, plus a few minutes each on earbuds), then four 44.1 kHz spot checks on earbuds (about 6 min of audio)
- [ ] a starter is committed only when both its rates are signed: result files, records, WAV, manifest entry together. One push when all four are signed; Audio's local backup holds the 44.1 kHz WAVs
- [ ] LFS: `git lfs install --local`, `git check-attr filter` on each WAV, push, then one golden fetched into a separate clone with the `golden/README.md` command and hashed; `git lfs push --dry-run` lists nothing left
- [ ] after merge: `gh workflow run full.yml --ref main`, then `docs/gate-report-v0.1.md`, 6.7 `done`, records. A failure of infrastructure gets a new full run; a failed test keeps 6.7 open

**Acceptance Criteria:**
- Given a session that stops partway, when `--status` runs, then no heard entry is listed as remaining and no unheard one as heard.
- Given a full run's artifacts, when the report is generated, then it lists every assertion for four starters at two rates with result and platform, the four platforms' equal hashes, dev PC render speed, the eight records, every accepted yes with its note, and the six S0.5 outcomes.
- Given a doctored failed test, differing hash, missing record, render speed under the row, or pending S0.5 outcome, when the report is generated, then it says NOT DONE and exits 1.
- Given all of it passes, then the report says v0.1 is done, and full sign-off by a second listener is listed as Phase 1.
- Checked by hand in review: a failed item follows the path under Always, and any changed default or threshold gets its own design log entry.

## Implementation Notes

- Implementation run 1 covers Part 1 only. Part 2 needs Audio. Commit on this branch, do not push.
- Tests-only commit 06cad8d (fresh-context QA agent). Make these tests pass; do not weaken or delete an assertion. The module docstrings hold the interface choices: field `wav sha256` after `rate`, record key `listening_result_sha256` after `listening_result`, report line content, Catch2 IDs `<case>/<starter>.json@<rate>`.
- `test_gate_report.py` costs about 5 worker-minutes, and CI is slower. Cut its setup cost without dropping a case or an assertion, for example one prepared repo per worker that each test copies, and report the time before and after.
- Tolerance mode: `ci/hash_tolerance.json` lists nothing today, and `evidence-golden` holds no WAVs to compare. When the list is not empty the gate says NOT DONE and names the entry; add a test, and a `deferred-work.md` row.
- S0.5: read only the first verdict table of the review file; a later table repeats four of the decisions.
- `--status` with `--new-result` is a usage error. `--new-result` is refused under CI like a sign-off; `--status` is not. Test both.
- Catch2 does not create the folder of `junit::out=`, so configure must create it.
- Part 1 is built and reviewed (5df01e0 to d7964ab); the spec stays `in-progress` until Part 2 is done. Gate test setup: 160 to 100 worker-seconds on the dev PC.
- The guidebook and `sprint-status.yaml` are kept by the session that runs this workflow; leave both alone. All eight listening renders are at `build/<stem>-<rate>.wav` and Audio may be playing them: never write, move, or delete those files.

## Spec Change Log

- 2026-12-27, before approval: four independent reviews (requirements, code fit, gate evidence, session). Added the WAV hash in the notes, the fail-by-ear path, run and staleness rules, evidence retention, the tests that must hold after signing, command contracts, and Audio's three answers.

## Review Triage Log

Review 1, 2026-12-28, diff bf13b8e to 134ab00. BH: blind hunter, EC: edge case hunter, VG: verification gap reviewer.

| # | Finding | Verdict | Evidence | Route |
| --- | --- | --- | --- | --- |
| BH1 | Gate wants signer Audio, no document says so | medium | `SIGNER` in the gate; template says "your name", draft example "NAME" | patch (docs) |
| BH2, EC4 | `--new-result` takes any file | medium | only hashes `--heard`; a mix-up shows after the full listen | patch (file name must be `<stem>-<rate>.wav`; Focus and Sleep have one length, so a length check would not tell them apart) |
| BH3 | Withdrawing one rate leaves the other's record an orphan | medium | `load_manifests` reports a record or WAV without a signed entry | patch (docs) |
| BH4, EC7 | Artifacts not tied to the run JSON | low | true; the operator runs both commands from one run ID, and binding them needs a new file in each artifact | reject the check; the procedure in BH13 uses one run ID and a new folder |
| BH5 | "Covered by the green full run" printed for a run that is not green | low | printed always; direct wording fix | patch |
| BH6 | Reasons in `COVERED` name test files nothing checks | low | all exist today, nothing keeps it so | patch (test only) |
| BH7, EC8 | `MAY_CHANGE` comment is false | low | the spine and the design log are read by tests; the exemption itself is the spec's, and the gate reads the review live | patch (comment) |
| BH8 | Ranges past the end count | medium | reproduced: `[[0, 999999]]` leaves no gap on Focus | patch |
| BH9 | A UTF-8 BOM is rejected | medium | reproduced; PowerShell 5.1 writes one with `>` | patch |
| BH10, EC3 | Other spellings of `--recipe` land in the notes | medium | only backslashes are replaced | patch |
| BH11 | `--new-result` replaces committed notes of a signed render | low | needed for a new listen; git keeps the old file and `compare` fails loudly | reject |
| BH12, EC5 | Old record hides a rejection or a finished new listen | low | the checklist withdraws the record; it does not say that this comes first | patch (docs) |
| BH13 | Gate procedure in no operator document | medium | only in the docstring | patch (`docs/ci-setup.md`); `CLAUDE.md` deferred |
| BH14 | Records behind the work | low | kept by this session; setup cut from 160 to 100 worker-seconds | done with the records |

Fixes: a8a1c6d (tools and tests), d7964ab (documents). PR 39 run 1: fast green; full failed on macos-arm64 only (52250400254), the letter-case test of `--new-result`, which now runs on Windows alone, where the tool is used. Full verification after them, 2026-12-28: ctest 4 of 4, pytest 5700 passed and 362 skipped (360 full tier only, 2 need the Android NDK), wording check clean.
| EC1 | A row that starts with two pipes crashes `--status` | medium | reproduced: `first_cells` finds the item, `answer_rows` does not | patch |
| EC2 | A range number of 309 digits crashes | low | true, not met in use | reject |
| EC6 | Gate does not compare a record with its notes | medium | a hand-made record could show another date or coverage | patch |
| EC9 | `--out` that cannot be written | false | fails loudly with exit 1, never a pass | reject |
| VG1 | `compare` call untested | medium | filed evidence: removing it survived | patch (tests) |
| VG2 | Notes about other bytes untested in the gate | medium | filed | patch (tests) |
| VG3 | Starter with a binaural layer and no test, untested | medium | filed | patch (tests) |
| VG4 | A crashed gate, untested | medium | filed | patch (tests) |
| VG5 | A failing row could read pass | medium | filed | patch (tests) |
| VG6 | Heard lines after a new render untested | medium | filed; acceptance criterion 1 | patch (tests) |
| VG7 | Pipe in a note untested | medium | filed | patch (tests) |
| VG8 | Upload order untested | medium | filed | patch (tests) |
| VG9 | Refusals of `--new-result` and `--status` untested | medium | filed; the rest of the list is as cheap to add as the three named | patch (tests) |

## Verification

**Commands** (independent ones side by side, about 8 busy processes in total):
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl` -- expected: pass, JUnit file written
- `uv run pytest -n 4` -- expected: pass
- `uv run python tools/check_wording.py` -- expected: clean, new files added to git first
