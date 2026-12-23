---
title: 'Story 5.1: Whole-session 8-hour drift and full-tier sharding'
type: 'feature'
created: '2026-12-02'
status: 'done'
baseline_commit: 'fcd32ceff306eee387dd66cbcdf367f32f0e120c'
route: 'dispatch'
review_loop_iteration: 1
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-5-context.md'
  - '{project-root}/CLAUDE.md'
---

<frozen-after-approval reason="human-owned intent - do not modify unless human renegotiates">

## Intent

**Problem:** The 8 h session length (range row `session-length`, design log (u)) is declared, not proven. No render longer than 45 min exists, drift is checked only on fixed frequencies (`tests/cpp/test_phase.cpp:166`), and no rate curve is checked at all. A full 8 h render takes about 5.5 min per rate on the dev PC (measured 2026-12-02: a 1 h, three-layer render at 48 kHz ran at 88 times real time), so it cannot fit in today's full jobs, which already run 27 to 35 min.

**Approach:** Add one 8 h fixture with all three layers on rate curves. Prove drift three ways: analytically for every fixture, by seek windows at the start, hour four and hour eight, and by real 8 h renders split into shards in new full-tier jobs and hash-joined against one continuous render. First extract the single block-render helper in `cli/main.cpp` (retro action 3), and add the end-to-end store step 8 test that Audio folded in (retro action 1).

Decisions (planning, 2026-12-02; Audio can overrule any of them at approval):

1. **Fixture.** `recipes/fixtures/valid/drift-8h-all-layers.json` has `length_s` 28800. It contains `gamma-cycle-swell-theta-cycle.json` (450 Hz theta carrier on a 4 +-2 Hz, 60 s curve; 250 Hz gamma carrier, smooth swell at 45 +-15 Hz, 60 s) plus the Sleep binaural cycle (100 Hz left carrier, 1.5 +-1.5 Hz beat, 60 s, 270 degrees). The values are test placeholders. It must pass spacing (`arcani-tapdump --spacing`). The 60 s periods divide 8 h exactly.
2. **Window checks run by seek, in pytest (both tiers).** Seek is pure and O(1). Three 60 s windows (one full curve period each) end at 60 s, 4 h + 60 s, and 8 h, so the last window is the last 60 s of the session. Each window measures theta 0 degree times against the absolute closed form (under row `drift-8h`), every gamma envelope peak against its coupling phase (row `coupling-timing`, 2 ms), and every carrier and rate against the schedule (row `frequency-accuracy`). A 10 s slice of each window is checked against the Python reference (`stub_chain.render(start=)`) on output and every tap, below row `reference-match`. This reuses the absolute-time helpers in `tests/python/test_loop_render.py:182-293`.
3. **Analytic drift (fast tier).** A new `## Drift` passage in `docs/signal-spec.md`, with worked vectors, gives the worst-case timing error from the integer increments: the center, carrier and rate increment error, plus the period increment error of a rate curve over the run. Every compile-accepted recipe under `recipes/` is checked at `length_s`, or at `max_run_time_min` for a looping recipe, under 1 ms in C++ and in exact `Fraction` Python. The four `starter-*-layers` fixtures stand in for starters, and Epic 6 starters join automatically.
4. **Session length.** Exactly 28800 s compiles. 28800 + 1/44100 and 28800 + 1/48000 are each rejected through the C API and the CLI, with parameter `/length_s`, value, rule `range.max` and limit `<= 28800 s (row session-length)`.
5. **Shards and tier placement (as in the AC: every PR into main and nightly).** A test-only `tests/longrun/` tool links `arcani_cli_core` and its new helper. It renders a frame range after `arc_seek`, streaming, and prints SHA-256 of the float64 output and of the 24-bit PCM for each segment and for the whole range. New full jobs, all in `ci/wall_time_budget.json` and `tools/ci_verdict.py` REQUIRED_JOBS:
   - `long-<platform>-1` and `long-<platform>-2` for windows-x64, windows-arm64, macos-arm64 and android-arm64 (a static aarch64 binary from `android-build`, like the hashprobe). They render hours 0 to 4 and 4 to 8 at both rates.
   - `long-continuous-44k` and `long-continuous-48k` on windows-x64. Each renders 8 h with no seek and prints the same segment hashes.
   - The `hash-compare` job checks that every platform's shard hashes equal the continuous segment hashes and equal each other.
   - Starting budgets are 3 times the dev PC time, rounded up to 5 min. They are set from the PR run with a design log entry, sized for 50 percent runner variance (retro action 4).
   - This overrides the older ledger plan of nightly and manual runs only (deferred-work :101, design log (yy)). The renders run in parallel jobs, hosted runners are free on this public repo, and PR wall time grows only if a long job is slower than today's 35 min jobs.
6. **Windows-arm64 (retro action 4).** If the PR run puts full windows-arm64 above 85 percent of its budget, split its pytest into two named jobs with a deterministic `--ci-shard i/2` conftest option. Otherwise log the measurement and leave it.
7. **Store step 8 end to end.** A second CLI binary, `arcani-render-hooks`, is built only with tests (compile definition `ARCANI_CLI_TEST_HOOKS`). In it, env var `ARCANI_TEST_STEP8_GAIN_DB` raises the gain that step 8 compiles, staying within row `loudness-gain`. Case A: a 60 s or longer fixture refuses with exit 1, the `rule=true_peak` line, unchanged recipe bytes, and no `.partial`. Case B (restated by Audio, 2026-12-02, after the QA agent found the original case impossible: the true-peak filter has two phases whose coefficients sum to 8205/8192, +0.014 dB, so any frame the limiter clamps to -1 dBFS reads about -0.98 dBTP, and an idle limiter leaves output equal to input): a hooked gain that drives the limiter input to about +6 dBTP. The refusal line's `true_peak_dbtp` must match the Python true-peak reading of the limiter input (`master_gained`) and sit well above the reading of the clamped output (about -1 dBTP), so metering the output would show. No threshold moves. Accepted by Audio 2026-12-03 (review 1, B11): +6 dBTP cannot be reached, because step 8 rounds the limiter input to 24 bits and so clips at full scale; the test asserts the refusal reports the input reading (+0.012 dBTP at hooked gain 0.00) and not the output reading (-0.967 dBTP). A test proves the product `arcani-render` ignores the variable and no preset or workflow sets it (precedent: `ARCANI_REFERENCE_MACHINE`).

8. **Must-fail drift fault (Audio, 2026-12-02).** The AC's "lose one sample per hour" loses only 8 samples (about 0.17 ms at 48 kHz) by hour eight, which is under row `drift-8h`, so it could not fail. The doctored theta tap instead loses one sample per minute: 480 samples (10 ms at 48 kHz, 10.9 ms at 44.1 kHz) by hour eight, which fails, and 1 sample (about 0.02 ms) at minute one, which passes. No threshold moves. The epics.md AC is reworded to match.

## Boundaries & Constraints

**Always:**
- The spec passage, vectors and design log entries merge before engine or tool code.
- A fresh-context QA agent writes the failing tests first, as a tests-only commit.
- Every check has a passing case and a must-fail case doctored in the harness.
- The fixture joins the four-platform hash check through windowed probe components at both rates.
- Run `tools/check_wall_time.py --estimate` and log it. Billed cost stays $0 (public repo).
- Retro action 3 lands as its own refactor commit, with every CLI byte and report unchanged.

**Never:**
- Change engine output bytes or any hash pin.
- Write an 8 h WAV or tap file to disk in CI, or dump whole-session taps.
- Run 8 h renders inside the existing platform jobs or the fast tier.
- Use a matrix job (the CI tests need literal job ids).
- Put a hook in the product binary.
- Weaken any threshold.
- Write starter recipes (Epic 6).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Hour-eight window | fixture, both rates | theta error < 1 ms, gamma peaks within 2 ms, frequencies within 0.01 Hz, reference match | N/A |
| Must-fail drift | theta tap losing one sample per minute (decision 8) | fails at hour eight, passes at minute one | report fail |
| Shards vs continuous | 2 shards on each of 4 platforms against the continuous render | every segment hash is equal | job fails, verdict blocks merge |
| Length 8 h + 1 sample | 28800 + 1/fs, both rates | rejected with parameter, value, rule, limit | exit 1 |
| Step 8 refusal (hooked) | cases A and B | exit 1, `rule=true_peak`, bytes unchanged, no `.partial` | N/A |

</frozen-after-approval>

## Code Map

- `cli/main.cpp:410-423, 465-486, 677-715, 723-743`: the four block loops (store step 4, store step 8, WAV pass, extra window passes). The limiter-input tap setup appears twice (:466-469, :662-667). The helper takes the renderer, start frame, frame count, optional `arc_taps`, and a per-block callback. Store steps are at :357-513, exit codes at :84-87.
- `cli/CMakeLists.txt:10-19`: the `ARCANI_CLI_TEST_EXTRA_SOURCE` precedent for the hooks target. `cli/recipe_write.cpp:378-396`: `true_peak_step`.
- `engine/include/arcani/arcani.h:250-259`: `arc_renderer_create`, `arc_render`, `arc_seek`. `docs/signal-spec.md`: Core 16-53 (drift :42, seconds-to-samples :44), Rate curve from :2158 (Error bound near :2279), Loop seek :2812.
- `tests/cpp/test_phase.cpp:93-220`, `spec_helpers.hpp:77-83`, `tests/python/test_signal_spec_core.py:150, 426`: today's analytic drift, to extend.
- `engine/src/validate/validate.cpp:255-260` (seconds compare), `test_validate.cpp:690, 732`: session length.
- `tests/python/test_loop_render.py:182-293`, `tests/assertions/coupling_timing.py:220, 466, 509`, `frequency.py:95, 117, 171, 238, 251`: window measurement. These tools treat sample 0 as t = 0, so pass the absolute start.
- `tests/tapdump/main.cpp` (`--window START FRAMES`), `loudness_common.tapdump`, `reference/stub_chain.py:123` (`start=`), `reference_match.match_stereo`.
- `tests/hashprobe/main.cpp:1079-1106`, `ci/hash_expected.json`, `tools/hash_compare.py:273`: windowed probe components and the longrun manifest compare.
- `.github/workflows/full.yml`: jobs at :27-742, android-build artifact at :441-549, hash-compare :700, verdict :742. `tools/ci_verdict.py:26-34`; `tests/python/test_ci_workflows.py:96-347` (FULL_JOBS, RUNS_ON, per-job step rules); `test_wall_time.py:211, 220` (table equals jobs, timeout is 2 times budget).
- `tests/cpp/test_cli.cpp:1692-2000`, `tests/python/test_gain_ramps_loudness.py:242` (tmp listing for no `.partial`), `test_true_peak_cli.py:157`: store tests to model.
- Closes: deferred-work :101-102 (8 h part) and :134 (step 8). Sprint action items 1, 3 and 4.

## Tasks & Acceptance

**Execution:**
- [x] `cli/main.cpp`: extract the block-render helper. Own commit; bytes and reports unchanged. (137a62e)
- [x] `_bmad-output/planning-artifacts/epics.md`, `epic-5-context.md`: reword the must-fail drift AC (decision 8).
- [x] `docs/signal-spec.md`, `tools/signal_spec_vectors.py`, `tests/data/signal_spec_vectors.json`, `docs/design-log.md`: the Drift passage and vectors, decisions 1 to 7, and the dev PC timing. (e8396c2; the dev PC long-run timing, budgets, probe pins and Case B measurement in entry (iii))
- [x] `recipes/fixtures/valid/drift-8h-all-layers.json` with hash vectors. (3dee6ec)
- [x] Failing tests (QA agent, tests-only commit): analytic drift for every recipe, session length, window checks and reference match, the must-fail drift, longrun shard and continuous equality on a short range, CI structure tests for the new jobs, and hooked step 8 cases A and B. (3ddf64a; Case B rewritten to the restated decision 7 in e63e636)
- [x] `tests/longrun/`, `cli/` hooks target, probe components, `.github/workflows/full.yml`, `tools/ci_verdict.py`, `tools/hash_compare.py`, `ci/wall_time_budget.json`: implement until green. (see Implementation Notes, second pass)
- [x] After the PR run: set the budgets, apply decision 6, and record the timings in the design log. (9931753; design log (jjj); decision 6 not triggered, 65 percent)

**Acceptance Criteria:**
- Given the full suite on the dev PC and in CI, when it runs, then everything passes, every hash pin is unchanged, and `tools/check_row_coverage.py` sees `drift-8h` and `session-length` in use.
- Given a PR into main, when the full tier runs, then every long job is within its budget, the joined shard hashes equal the continuous render on all four platforms, and a deliberately broken shard fails the verdict.

### Review Findings

Review 2 (2026-12-03): blind hunter, edge case hunter, verification gap, acceptance auditor, on the branch diff against main.

- [x] [Review][Decision] The gamma rate is never measured against its schedule in the seek windows. Decision 2 and the I/O matrix ask for "every carrier and rate" within 0.01 Hz (row `frequency-accuracy`), including along rate curves. `tests/python/test_drift_windows.py:37-39` covers the gamma rate only by the reference match and coupling timing, because the frequency tool's envelope phase mode needs an uncoupled gamma tap. Review 1 rejected this as B5, but it departs from frozen intent with no Audio acceptance on record, and the guidebook ticks "rates within 0.01 Hz". Choose: add a direct gamma-rate measure, or accept the substitution and record it. Resolved by Audio 2026-12-03: accept the indirect check, recorded in design log (iii); no new test.
- [x] [Review][Patch] The drift-8h pin note puts "Design log 2026-12-02 (iii)" before `drift-8h-*:`, so it reads as part of the gain-ramps sentence, and the drift-8h sentence ends with no design log reference [ci/hash_expected.json:2]
- [x] [Review][Patch] The generator's `spec` field still lists sections up to 24-bit rounding, without Drift, so the generated vectors file under-reports its contents [tools/signal_spec_vectors.py:5873]
- [x] [Review][Patch] Review 1 finding B6 (a rate's timing error is divided by its center rate, which understates deep curves; the fixture's beat rate reaches 0 Hz) was "raised to Audio as a science note" but sits in no design log entry or deferred-work row. Add a deferred-work row so it outlives this spec [_bmad-output/implementation-artifacts/deferred-work.md]
- [x] [Review][Defer] The WAV pass's `RenderStatus::stopped` mapping to "cannot write <partial>" is not tested through the CLI. Dropping or reordering the branch would print an empty `error:` message, though exit 3 and cleanup are unchanged [cli/main.cpp] Deferred: the path was untested before the refactor too; forcing a mid-render write failure needs fault injection
- [x] [Review][Defer] `epic-5-context.md` (Store step 8) still asks for a case where the clamped output is under -1 dBTP and the limiter input is over it. That contradicts decision 7 as Audio accepted it (B11) [_bmad-output/implementation-artifacts/epic-5-context.md] Deferred: the fix edits a planning context doc

Rejected:
- E1: `hash_compare.py --longrun` skips the cross-platform shard range check when a continuous manifest is missing. low: the missing manifest is already reported, so the run is red (= review 1 E9).
- E2: a manifest segment with no `index` makes `sorted()` raise TypeError. low: manifests come only from our tool, and a traceback still fails the job (= review 1 E6, E7).
- E3: a thread constructor or worker that throws in longrun calls `std::terminate`. low: test tool, `bad_alloc` only, the job still fails (= review 1 E3, E4).
- E4: `render_blocks` overruns a buffer under 2 * kBlockFrames. false: the header states the precondition and every caller allocates exactly that (= review 1 E1).
- E5: commit 4b546ef claims every shard is checked across platforms. low: same root cause as E1.
- A3, B1: spec `status: 'done'` against sprint `review`, and AC 2 not yet shown. Rejected: the fix edits the spec under review, and AC 2 waits on the open "After the PR run" task.
- A4: long-job budgets count render time only, not install and build overhead. low: the budgets are provisional and reset from the PR run (open task).
- A5: the hook replaces the step 8 gain instead of raising it. low: test-only binary; wording only.
- A6: looping recipes are judged at `length_s`, not explicitly at `max_run_time_min`. false: Loop rule 2 makes the two equal for every compile-accepted looping recipe, and only compile-accepted recipes are judged.
- B2: session paths and a stale scratchpad paragraph remain in the spec. Rejected: the fix edits the spec under review (= review 1 B10).
- B4: the analytic must-fail never doctors the beat-rate or gamma paths. false: `test_drift.cpp:281` and `test_drift_analytic.py:200, 224` cross-check every increment and the worst signal (the beat rate) against the independent generator's vectors, so a wrong beat-rate formula fails.
- B7: the 8 h proof covers measure mode only, with no gain ramp, fade or limiter. Rejected: the fixture is set by decision 1, so the fix edits the spec.
- B8: no one measured what the new window checks cost the fast tier. low: the CI wall-time budget gate fails a breach, and the PR-run task records timings.
- B10: the longrun chunk `memcpy` assumes kChunkFrames is a multiple of kBlockFrames. low: holds today; the fix adds guards for a change nobody plans.
- B11: Case B uses the same input as Case A, and `case_b_readings` renders twice. low: Audio accepted Case B (B11, review 1); the duplicate render costs seconds.
- B12: `hash-compare` now waits for the slowest long job before reporting the probe compare. low: the verdict waits on every long job anyway, so merge time is unchanged; the fix restructures jobs.

## Implementation Notes

**State on 2026-12-02 after the first implementation pass (handed back partway).** Commits: 137a62e helper (`cli/block_render.{hpp,cpp}` in `arcani_cli_core`, timer supplied by the caller; all CLI bytes and reports unchanged), e8396c2 Drift passage, vectors (`drift`, `drift_worst`, `drift_constants`) and design log (hhh), 3dee6ec fixture (spacing margins 34.0 Hz left, 32.4 Hz right), 3ddf64a failing tests (QA). Worst analytic drift on the fixture: 6.6e-10 s at 44.1 kHz, 2.0e-10 s at 48 kHz (beat rate).

**Ready in the scratchpad, not yet applied** (`C:\Users\goegl\AppData\Local\Temp\claude\095c7e58b6991b19\52986e5b-dc6c-4f00-a22d-c77b10f7ef59\scratchpad`): `longrun` (main.cpp, sha256_stream.hpp, CMakeLists.txt; goes to `tests/longrun/` with `add_subdirectory(tests/longrun)` after `tests/hashprobe`; hashing on two threads, about 90 to 100 times real time); `patch_probe.py REPO` (probe components `drift-8h-44100`, 264600 samples, sha256 a5869e14c35e8de10215e2a4e60625064b81ff19858de0a3d5583b45576ccdc4, and `drift-8h-48000`, 288000 samples, sha256 e742695e300ab696d03f5ba8befab3c55ca222b38c016b2ae794b0e48c87d7ab, both scope engine; pins still to add to `ci/hash_expected.json` with a source note); `patch_hooks.py REPO` (the `arcani-render-hooks` target, untested); `patch_ci.py REPO 20` (10 long jobs via `gen_long_jobs.py`, `longrun_compare.py`, android-build artifact with the longrun binary, hash-compare and verdict needs, REQUIRED_JOBS, budgets 20 min and timeout 40, `hash_compare.py --longrun`). These were written before the QA tests: adapt them to the tests, never the reverse. The tests expect, among others, a literal `--job <id>`, artifact `longrun-<job id>`, and `--rate`, `--start-s`, `--end-s` options matching the `drift_constants` shard bounds.

**Dev PC 8 h check (worktree, machine shared with QA):** both shards of each rate equal the continuous render on all eight 1 h segments, float64 and 24-bit; each shard (4 h, both rates) about 5.3 min; continuous 5.1 min at 44.1 kHz, 5.5 min at 48 kHz. Add this as the dev PC timing line in the design log.

**Case B (decision 7 restated by Audio).** First rewrite `test_case_b_precondition_*` and `test_case_b_hooked_store_still_refuses` in `tests/python/test_store_step8_hooks.py` to the restated case as their own tests-only commit, then implement.

**Cleanup:** remove the worktree at `C:\Users\goegl\AppData\Local\Temp\claude\095c7e58b6991b19\52986e5b-dc6c-4f00-a22d-c77b10f7ef59\scratchpad\wt` with `git worktree remove --force` when done. Leave `wt-main` (another session's) alone.

**Second pass (2026-12-02).** The scratchpad patches were applied and adapted to the QA tests: `hash_compare.py --longrun` names the job and rate on every recipe-hash, engine-version, missing-segment, and cross-platform range problem (the most common value is the reference). Long-job budgets: shard jobs 35 min, continuous jobs 20 min (3 times the dev PC render time, rounded up to 5 min), design log (iii). Case B: Audio's "about +6 dBTP" at the limiter input is not reachable through step 8, which rounds the limiter input to 24 bits and so clips at full scale: at hooked gain 0.00 (top of row `loudness-gain`) the rounded input reads +0.012 dBTP and the clamped output -0.967 dBTP. The test asserts the refusal value is the input reading (within 1e-12 dB) and not the output reading; Audio to confirm. Still open: the PR run (budgets, decision 6, confirm the drift probe pins on four platforms).

## Spec Change Log

- 2026-12-03: review 1 finding B11. Decision 7 Case B amended with Audio's acceptance: the +6 dBTP case cannot be reached through step 8 (24-bit rounding clips the limiter input at full scale), so the test asserts the input reading (+0.012 dBTP) over the output reading (-0.967 dBTP). Avoids a test that can never pass or a product change to step 8. KEEP: every code and test change of the first pass; only the review patches (E12, B2, V1) follow.
- 2026-12-02: decision 7 Case B restated by Audio (the original precondition is unreachable with the true-peak filter's +0.014 dB phases; see the decision text). Avoids a test that can never pass. KEEP: Case A and the product-binary checks.

## Review Triage Log

Review 1 (2026-12-03): blind hunter (B), edge case hunter (E), verification gap (V), on the diff since the baseline. Build, ctest (4 of 4) and pytest (4194 passed, 2 NDK-only skips) green before review.

| # | Finding | Verdict | Evidence | Route |
|---|---------|---------|----------|-------|
| E1 | `render_blocks` overruns a buffer under 2 * kBlockFrames | false | The header states the precondition and all five callers (four in `cli/main.cpp`, one in `tests/longrun/main.cpp`) allocate exactly 2 * kBlockFrames | reject |
| E2 | `seek_to` different from `first` misreports `Block::first` | false | Every caller that seeks passes the same value for both | reject |
| E3 | A throwing `std::thread` constructor in longrun calls `std::terminate` | low | Real only when thread creation fails; test tool; fix adds a try/join wrapper | reject |
| E4, B12 | An exception in a longrun hashing thread terminates without exit 3 | low | Real only on `bad_alloc` in a test tool; the job still fails red; fix adds exception_ptr plumbing | reject |
| E5 | `arc_plan_recipe_hash` or `arc_engine_version` may return null | false | `arcani.h:108-124`: a static string and "" for NULL; the plan is non-null there | reject |
| E6, E7 | Malformed manifest field types give a Python traceback | low | Manifests come from our tool only; a traceback still exits non-zero and fails the job | reject |
| E8 | An empty `--platforms` passes on zero platforms | low | The workflow passes no `--platforms`; misuse only; fix adds a guard | reject |
| E9 | A missing continuous manifest skips the cross-platform shard range check | low | The missing manifest is already reported, so the run is red; only an extra diagnostic is lost | reject |
| E10, B15 | A 2-to-2 tie names the wrong platforms | low | Real, but the run is red either way and a tie needs two simultaneous platform faults; fix adds a branch | reject |
| E11, B3 | The longrun compare never pins the session length or the recipe | false | `tests/python/test_ci_workflows.py:566-625` pins the fixture path and the `--start-s`/`--end-s` shard bounds of every long job to `drift_constants` | reject |
| E12, E13, V other | A long-run failure hides the four-platform probe compare (step order under `set -e`; job skipped when any long job fails) | medium | `full.yml` hash-compare: the long-run step precedes the probe compare with no `if:`, and the job has no `if:`, so one slow macOS shard drops the AD-9 compare and the drift-8h pin confirmation for that run | patch |
| E14, B13 | The step 8 hook passes the gain text through unnormalized | low | Test-only binary; tests set canonical text; a non-JSON form fails loudly at compile | reject |
| E15 | NaN tau escapes `recipe_drift` | false | Only compile-accepted recipes reach it, and compile rejects period 0 and missing members | reject |
| E16 | `inc_c - inc_l` wraps when the right carrier is below the left | false | `f_c = f_l + r` with r >= 0 (row beat-rate), and the must-fail doctors theta, not the left carrier | reject |
| E17 | Vector generator asserts on a 0 Hz center with a rate cycle | false | A cycle needs swing <= center, so a 0 Hz center has no cycle; no recipe in the repo reaches it | reject |
| B1 | The hour-eight seek window is never compared with the continuous render | low | Shard 2 ties seek at 4 h to the real render; seek purity is proven by the existing seek and loop tests; fix adds a new tool output | reject |
| B2 | The design log says drift at 8 h is "proven by sharded 8 h renders" | low | `docs/design-log.md:51`: the shards prove seek equals the real render, not timing; direct wording fix | patch |
| B4 | = E12 | medium | see E12 | patch |
| B5 | The gamma rate is not measured to 0.01 Hz along its curve at hour eight | low | Covered by the reference match on the gamma tap (first 10 s of each window) and by the analytic increment bound; a direct measure needs a tool feature | reject |
| B6 | Drift divides a rate's phase error by the center rate, which understates deep curves | low | Margin is about 1e6 (6.6e-10 s against 1 ms); for the beat rate trough at 0 Hz, time error has no meaning; raised to Audio as a science note | reject |
| B7 | Ten hand-copied long jobs; generator not committed | low | Pins are read from `toolchain.json` at run time, and the structure tests check every job; repo convention (no matrix, decision 5) | reject |
| B8 | Long jobs skip the toolchain checks | low | The platform jobs run them on the same runner images in the same run | reject |
| B9 | The CI usage increase was not raised with Audio | false | Decision 5 (Audio-approved) sets the long jobs; billed cost stays $0 on the public repo and design log (iii) logs the estimate | reject |
| B10 | The spec carries session residue and a status mismatch | low | Fix edits this build's spec | reject |
| B11 | Case B (frozen decision 7: about +6 dBTP at the limiter input) is not met: +0.012 dBTP input against -0.967 dBTP output | high | Step 8 rounds the limiter input to 24 bits, which clamps at full scale, so no gain in row loudness-gain reaches +6 dBTP; the frozen decision cannot be met as written | intent_gap: resolved by Audio 2026-12-03, accept the current test; no code change |
| B14 | Dead `#ifdef ARC_ERROR_FIELD_BYTES` fallback and duplicate test name | false | Repo convention in ten C++ test files; only one branch compiles | reject |
| V1 | Render speed timing is now opt-in through `RenderOptions::timer`, and no test checks the wiring | medium | Pre-verified: dropping `wav_pass.timer` leaves `timer.total` at 0 and both reference-machine tests still pass | patch |

## Design Notes

Segment hashes make "joined shards are byte-identical" checkable without moving 8 GB of audio between jobs. If every segment hash matches and the segment boundaries are the same, the concatenations are equal. The continuous render is needed on only one platform: the cross-platform equality of the shard hashes carries it to the others.

## Verification

**Commands:**
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl`: expected: build passes, ctest green.
- `uv run --locked pytest -n auto`: expected: all pass.
- `uv run python tools/check_wall_time.py --estimate`: expected: logged in the design log.
- The longrun tool on the 8 h fixture on the dev PC, 2 shards against the continuous render: expected: equal hashes, with timings logged.
