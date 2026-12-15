---
title: 'Story 5.2: Clicks, dropouts, NaN and infinite values'
type: 'feature'
created: '2026-12-14'
status: 'done'
baseline_commit: 'c553d1726d5474a5e8add7323115c4e057ed2945'
route: 'dispatch'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-5-context.md'
  - '{project-root}/CLAUDE.md'
---

<frozen-after-approval reason="human-owned intent - do not modify unless human renegotiates">

## Intent

**Problem:** The click tool (`tests/assertions/clicks.py`) judges only seams, ramp edges and one 20 min loop render, so a click elsewhere in a session goes unseen. No dropout check exists, and no NaN or infinite check exists beyond tools that happen to fail on "not finite"; `cli/wav.cpp:57` silently writes NaN as 0. Rows `dropout-length` and `invalid-samples` are still pending in `tests/tables/thresholds.tsv`.

**Approach:** Add one scan that every engine render in a sweep passes through: clicks and dropouts on both output channels, and NaN or infinite values on the float output and every tap. The fast tier sweeps every compile-accepted recipe under `recipes/` for its first 60 s at both rates. The full tier sweeps every recipe at full length, and the 8 h fixture inside its long jobs. Calibrate each tool on Python-synthesized signals first.

Decisions (planning, 2026-12-14; Audio can overrule any of them at approval):

1. **Spec first.** A new `## Render scans` passage in `docs/signal-spec.md` states the click scan (row `click-highpass` high-pass, row `click-level`, 50 ms edge exclusion, overlapping chunks so every checked sample is covered), the dropout rule, and the invalid-sample rule. It merges with worked vectors and a design log entry before any code.
2. **Dropout rule.** A dropout is a run of more than `N = seconds-to-samples(0.001, fs)` consecutive non-exempt zero samples in an output channel. `N` is 44 at 44.1 kHz (0.998 ms; 45 samples is 1.020 ms) and 48 at 48 kHz, both pinned as vectors. A run of `N` passes, `N + 1` fails. A zero is `x == 0.0`, so +0.0 and -0.0 both count; subnormal and other non-zero values do not. Exempt frames come from the ideal closed form (decision 9). Only consecutive non-exempt zeros count, so a zero run that starts in a designed silence counts only its frames past the silence. An engine zero a frame or so outside the ideal silence, or a carrier zero crossing, adds at most a few frames.
3. **Fast tier.** `tests/python/test_render_scan.py` runs in every pytest job. It renders each recipe (fixtures now, Epic 6 starters automatically) for `min(length, 60.05 s)` at both rates with every tap (`arcani-tapdump --window 0 FRAMES`), so the click tool's last-50 ms exclusion falls after 60 s and every sample from 50 ms to 60 s is checked. It checks clicks and dropouts on the output and invalid samples on the output and all 11 taps.
4. **Full tier.** One new job, `scan-full-windows-x64`, runs the same module with `--scan-tier full`: every recipe except the 8 h fixture, at full length (a looping recipe at its max run time), both rates. The output streams from `arcani-tapdump` over a pipe in chunks, so no full-length file is written. One platform is enough, because the full-tier hash compare already proves engine output is byte-identical across the AD-9 matrix. Estimate: about 27 h of audio per run, about 10 to 15 min of job time, billed cost $0 (public repo). Its budget is set from the PR run with a design log entry.
5. **Streaming finite check in C++.** `arcani-tapdump` (streamed mode) and `arcani-longrun` gain a check that requests every tap and fails on the first non-finite value in the output or any tap, naming the stream and frame. It lives in a shared harness header under `tests/`, never in `engine/` or the product CLI.
6. **8 h fixture.** In `long-continuous-44k` and `long-continuous-48k`, `arcani-longrun` runs the finite check and pipes its float output to a Python stream scanner for clicks and dropouts. Hashes are unchanged. The shard jobs only hash, as now. A test proves the fixture has no exempt frames. Budgets are reset from the PR run.
7. **Must-fail and must-pass cases, all in the harness:**
   - Clicks: the calibrated 0.01 step (`STEP` in `tests/python/test_click_tool.py`) added at one sample of a real render, in a sounding stretch outside both 50 ms exclusions; and a second step on a chunk boundary of the stream scanner.
   - Dropouts: an `N + 1` zero run in a sounding stretch, and one split across a chunk boundary. Must-pass: an `N` run in a sounding stretch, and a real fade-to-silence render where a carrier zero sample adjoins the silence.
   - Invalid samples: one NaN and one infinite value in a tap and in the output (Python), and a test-only `--doctor-nonfinite STREAM FRAME` option on both C++ tools.
8. **Rows.** Clear `pending` on `dropout-length` and `invalid-samples`, so `tools/check_row_coverage.py` sees all four rows in use. No threshold changes.
9. **Designed silences are exempt (Audio, 2026-12-14, option A).** A frame of an ear is exempt when every layer reaching that ear has an ideal level of exactly 0 there. The two designed silences are a gain held at 0 (layer or master; the zero frames of Gain ramps) and the off share of the theta on-off shape at 100 percent depth. A missing layer counts as level 0. The binaural ear is exempt only while the binaural gain is held at 0, and a master gain held at 0 makes both ears exempt. Gamma bursts are not a silence: only the AM depth is gated and the gamma carrier always plays (`docs/signal-spec.md:1595`); gamma at 100 percent depth is 0 only at single trough samples. The four on-off fixtures pass. A zero run inside a sounding pulse still fails.
10. **Chunks and short renders.** The click chunk length is `min(20 s, render length)`. The stream scanner carries the open zero run and the click overlap from one pipe read to the next. A render with no samples outside the two 50 ms exclusions (100 ms or shorter; row `session-length` allows 0 s) reports "clicks: nothing to check" and passes clicks; dropouts and invalid samples are still checked.
11. **Invalid samples first.** A render with a NaN or infinite value reports that failure first, and its clicks and dropouts as "not checked: invalid samples", not as more failures.

## Boundaries & Constraints

**Always:**
- A fresh-context QA agent writes the failing tests first, as a tests-only commit.
- Every check has a passing case and a must-fail case doctored in the harness.
- Reuse `clicks.highpass` and `clicks.peak_dbfs` unchanged. Move `click_chunks` from `tests/python/test_loop_render.py` into `clicks.py`.
- Run `tools/check_wall_time.py --estimate` and log the timings.

**Never:**
- Change engine output bytes, any hash pin, or the product `arcani-render`.
- Write a full-length or 8 h float file to disk in CI.
- Add a C++ click filter (one click tool, in Python).
- Weaken a threshold, or exempt a recipe from the sweep by name.
- Use a matrix job, or write starter recipes.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Clean sweep | every recipe, both rates, both tiers | no click, dropout or invalid sample | N/A |
| Single-sample step | real render plus one step | click fails | report names recipe, rate, channel, frame |
| Zero run at limit | synthesized run of N, then N + 1 | N passes, N + 1 fails | report names run start and length |
| Fade to silence | Story 4.4 fade fixture | zeros after the fade are exempt and pass | N/A |
| One NaN or infinity | output or any tap, Python and C++ | fails; clicks and dropouts "not checked" | report names stream and frame; C++ tool exits non-zero |
| Run across a chunk boundary | N + 1 zeros split over two pipe reads | fails | report names run start and length |
| Theta on-off at 100 percent | `theta-smoothed-on-off-1hz.json` | off-share zeros exempt, passes | N/A |
| Very short render | 100 ms or shorter | clicks "nothing to check", passes; other checks run | N/A |

</frozen-after-approval>

## Code Map

- `tests/assertions/clicks.py:32-80`: `highpass`, `peak_dbfs`, `check` (Story 1.4 result shape; NaN fails as "not finite"). `tests/python/test_click_tool.py`: calibration to model.
- `tests/python/test_loop_render.py:544-600`: `full` fixture (`--output-only`), `click_chunks`, and the existing whole-render scan to reuse.
- `tests/tables/thresholds.tsv:27-30`: the four rows. `tests/assertions/__init__.py:29` `row()`; `tools/check_row_coverage.py` fails a used row that is still pending.
- `tests/tapdump/main.cpp:6, 47-50, 204-208`: modes; `--window START FRAMES` gives all taps, `--output-only [FRAMES]` streams the output to a file today. Add pipe output and the finite check here.
- `tests/longrun/main.cpp:386`, `cli/block_render.hpp:86`: `render_blocks` with a per-block callback; longrun requests no taps today.
- `engine/include/arcani/arcani.h:87-103, 255`: `arc_taps` (11 taps), `arc_render` float64 interleaved output.
- `tests/python/gain_common.py:164-230` (`schedules`, `edges`, `dump_window`), `loudness_common.py:245-286`, `reference/gain.py` (`frames`, `values`): gain per frame for the exemption.
- `docs/signal-spec.md`: seconds-to-samples :44; theta envelopes and depth law :488-510 (on-off off share gives `a = 0` at 100 percent depth); Gain ramps :4626 (zero frames :4711, fade ends in exact +0.0 :4690). No click section exists yet; design log (ll) :449 defines the tool, (i) :776 the dropout.
- `.github/workflows/full.yml` (long jobs :782ff, verdict), `tools/ci_verdict.py` REQUIRED_JOBS, `ci/wall_time_budget.json`, `tests/python/test_ci_workflows.py`, `test_wall_time.py`: the new job and budget changes. Latest times in design log (jjj) :100: full windows-x64 24.6 of 45 min, long continuous 4.9 of 10.
- Closes: `deferred-work.md:97-99` (end fade at the cap, done in (eee)); also ticks this row in the records commit.

## Tasks & Acceptance

**Execution:**
- [x] `docs/signal-spec.md`, `tools/signal_spec_vectors.py`, `tests/data/signal_spec_vectors.json`, `docs/design-log.md` -- Render scans passage, dropout `N` and exempt-frame vectors, decisions -- spec before code.
- [x] Failing tests (QA agent, tests-only commit) -- tool calibration, fast sweep, full-tier option, stream scanner, C++ finite check and doctor option, 8 h fixture has no exempt frames, CI structure for the new job -- tests first.
- [x] `tests/assertions/clicks.py`, new `tests/assertions/dropouts.py`, `invalid.py`, `scan.py` -- tools and chunked stream scanner -- one scan for every sweep.
- [x] `tests/tapdump/main.cpp`, `tests/longrun/main.cpp`, shared `tests/scan/finite.hpp` -- pipe output, finite check, doctor option.
- [x] `tests/python/conftest.py`, `tests/python/test_render_scan.py` -- `--scan-tier` option and the sweep.
- [x] `.github/workflows/full.yml`, `tools/ci_verdict.py`, `ci/wall_time_budget.json` -- `scan-full-windows-x64` and the continuous-job scan.
- [x] `tests/tables/thresholds.tsv` -- clear both pending fields.
- [x] After the PR run: set budgets and log timings in the design log. (design log 2026-12-15 (lll), PR #29 runs 49606471805 and 49606422233)

**Acceptance Criteria:**
- Given the full suite on the dev PC and in CI, when it runs, then everything passes, no hash pin changes, and `tools/check_row_coverage.py` sees all four rows in use with none pending.
- Given a PR into main, when the full tier runs, then every recipe is scanned at full length at both rates, the 8 h fixture is scanned in both continuous jobs, every job is within budget, and a doctored scan fails the verdict.

## Implementation Notes

- **On-off at 100 percent (I/O matrix row "Theta on-off at 100 percent"):** `theta-smoothed-on-off-1hz.json` and the other three on-off fixtures are at 75 percent depth, where the theta level never reaches 0, so they pass trivially. The off-share exemption is proved on harness copies with `am_depth_percent` set to 100, written to the test's temporary folder (no new fixture, no starter); the swell copy keeps its gamma layer, so it has no exempt frame. Vectors cover the 1 Hz and 6 Hz copies.
- **Fade with a carrier zero adjoining the silence:** no real render puts an engine zero right before the end of a fade (the engine gain at `n1 - 1` is about 2.8e-8, not 0). The test renders `gain-master-fade.json` across the fade end and doctors in the harness one 0.0 at `n1 - 1`, then `N` zeros ending at `n1` (pass) and `N + 1` (fail).
- **Longrun all taps:** `arcani-longrun --finite-check` rides every tap on the limiter tap set of the one block loop (`cli::LimiterTaps::taps` pointed at `tests/scan/finite.hpp` buffers), so `cli/` is unchanged.
- **Exit code 4** is an invalid sample in both C++ tools.
- **QA test fix:** `scan_wrapped` in `test_ci_workflows.py` counted the `--target arcani-longrun` build step as a render; it now skips a step that only builds the target.
- **Program path:** `tools/scan_stream.py` resolves the program path before it starts the process, because Windows did not find the relative `build/.../arcani-longrun.exe` the workflows pass.
- **Provisional budgets:** `scan-full-windows-x64` 35 min (timeout 70) and the continuous jobs 10 to 15 min (timeout 30), from the dev PC timings in design log (kkk); the PR run sets them.

## Spec Change Log

## Review Triage Log

Review pass 1 (2026-12-15): blind hunter (BH), edge-case hunter (EC), verification gap (VG).

| # | Finding | Verdict | Evidence | Route |
| --- | --- | --- | --- | --- |
| VG1 | `scan.gain_zero_intervals` branches for a hold at 0 before a delayed ramp, a 0-to-0 ramp, and a hold at 0 between two ramps are never exercised | medium | No vector case or fixture reaches them (every `initial: 0` fixture ramps at frame 0); an over-exemption would hide a real dropout and still pass every test | patch |
| VG2 | C++ finite check ordering, right channel, and inf text pinned only by one left NaN | low | Detection (exit 4) is tested in both tools; covering order needs new doctor options (new surface) | reject |
| VG3 | `scan_stream.py` relative program path untested locally | low | The continuous CI jobs use it and fail loudly if it breaks | reject |
| BH1 | Guidebook behind the branch commits | low | True; records update, done with the review records commit | records |
| BH2 | Spec `in-review` while sprint-status says `in-progress` | false | The workflow sets the spec status at each step; sprint-status is synced when the story is presented | reject |
| BH3 | A click in the overlap of the last two chunks is listed twice | low | `click_chunks` adds `F - L`, whose checked part overlaps the one before; both chunks append the same frame; direct fix (one entry per frame) | patch |
| BH4 | Only one click per 20 s chunk is named | low | The render still fails and names the worst frame, as the Story 2.1 tool does; naming every click adds complexity | reject |
| BH5 | A `valid/` fixture that starts being rejected drops out of the sweep | low | By design the sweep covers compile-accepted recipes; some schema-valid fixtures are compile-rejected on purpose; each fixture's own engine tests catch a new rejection | reject |
| BH6 / EC6 | Fast sweep calls `scan_render` without taps, so a tap NaN report still judges clicks | low | The test asserts the tap invalid results first, so a tap NaN fails naming stream and frame before the report is read | reject |
| BH7 / EC1 / EC3 | `scan_stream.py` can leave the child running on an exception | false | `feed` is guarded against too many frames and argparse types the options; if Python exits the pipe closes and the child's write fails (exit 3), so it does not run to the timeout | reject |
| BH8 | Full sweep reimplements the pipe loop of `scan_stream.py` | low | `BufferedReader.read(n)` returns whole reads until EOF, and tapdump writes two stderr lines, so neither the `% 16` assert nor stderr can stall; `scan_stream.py` has its own tests | reject |
| BH9 | `scan-full-windows-x64` reruns the whole module, building `arcani-longrun` at test time | medium | The non-sweep tests run at both tiers, and the `longrun` fixture builds the target, against the job's tap-dump-only build; they already run in every pytest job | patch |
| BH10 | No per-job time estimate for the fast sweep in the existing jobs | medium | The fast sweep runs in every pytest job (fast windows-x64 33.9 of 45 min); design log (kkk) gives only a whole-suite time | records (measure and log; the PR-run task sets budgets) |
| BH11 | Same as VG2 | low | See VG2 | reject |
| BH12 | Rate-cycle off share at 100 percent depth has no independent vector | low | No fixture has the on-off shape at 100 percent depth; harness copies only | reject |
| BH13 | `arcani-longrun --finite-check` leaves the `Block` limiter spans stale | low | No reader of those spans exists in longrun; comment guards it | reject |
| BH14 | `dropouts.limit_frames` reimplements seconds-to-samples | low | Same result for the row value (vectors pin 44 and 48); sharing would create a circular import | reject |
| EC2 | `scan_stream.py` has no `--first` for a range not starting at 0 | low | No caller renders from a later start; the shard jobs do not scan | reject |
| EC4 | A doctor frame past the range exits 0 silently | false | Every doctor test asserts exit 4, so a mis-aimed doctor fails the test | reject |
| EC5 | Python report lists invalid failures by stream, not frame order | low | Every stream's first invalid sample is listed with its frame; order is cosmetic | reject |

## Verification

**Commands:**
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl` -- expected: build passes, ctest green.
- `uv run --locked pytest -n auto` -- expected: all pass.
- `uv run --locked pytest -n auto tests/python/test_render_scan.py --scan-tier full` -- expected: all pass; timing logged.
- `uv run python tools/check_wall_time.py --estimate` -- expected: logged in the design log.
