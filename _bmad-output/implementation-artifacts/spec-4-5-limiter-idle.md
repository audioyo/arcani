---
title: 'Story 4.5: Limiter idle'
type: 'feature'
created: '2026-11-27'
status: 'done'
baseline_commit: '7ad54391167202007612c4579b7f488e9367f7e2'
route: 'dispatch'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-4-context.md'
  - '{project-root}/CLAUDE.md'
---

<frozen-after-approval reason="human-owned intent - do not modify unless human renegotiates">

## Intent

**Problem:** The stereo-linked limiter is an identity stub (`engine/src/render/renderer.cpp:138`). Nothing defines it, nothing can show it acting, and no render proves it stays idle, so a hidden gain change could reach the binaural pair unnoticed (design log 2026-10-27 (k), 2026-10-28 (p)).

**Approach:** Specify a real, zero-latency, stereo-linked limiter in a new `## Limiter` section of `docs/signal-spec.md`, with worked vectors, implement it in the engine and the Python reference, expose its input and gain-reduction taps, and add a `limiter_idle` assertion to every CLI report. First settle the CI headroom item carried over from Story 4.4.

Decisions (planning, 2026-11-27; Audio can overrule any of them at approval):

1. **Law.** Stateless per-frame sample-peak clamp. `p = max(|m_L|, |m_R|)`; if `p > C` then `r = C / p`, else `r = 1.0` exactly; `out[c] = m[c] * r`. One `r` per frame for both channels. No state, no attack or release time, so no value is invented and seek needs nothing. Zero latency (no lookahead), stated in the spec (design log 2026-11-04 (ee)).
2. **Ceiling.** `C = 10^(-1/20)` (-1 dBFS sample peak), the -1 dB of row `true-peak` that design log (p) names as the limiter ceiling, stored as one binary64 hex constant in the engine and cross-checked against the row by a test. A zero-latency limiter cannot read true peak, which the true-peak assertion still judges.
3. **Mode.** Final mode only. Measure mode uses `C = +infinity`, so `r = 1.0` and the output is unchanged; the loudness measurement and every measure-mode fixture keep their bytes and pins.
4. **Taps.** `master` stays the master chain output (equal to the render output, the isolation-master point). Two taps are added: `master_gained` (the limiter input, `(join * g) * gM`) and `limiter_gain` (`r`, the same value in both channels).
5. **Assertion.** `limiter_idle` (row `limiter-idle`, 0 samples): passes when `r` is exactly 1.0 on every frame and the output equals `master_gained` bit for bit. It runs in the CLI on every render and report, in both modes, and in the Python assertion library.
6. **Must-fail render.** `stub-chain-1s-beat-6.json` with its stored gain edited in the harness to 0.00 dB (legal: row `loudness-gain` is [-60, 0], and the gain is excluded from the loudness hash). It peaks near +6 dBFS before the limiter, so `limiter_idle` fails.
7. **Existing tests that now drive the limiter.** The final-mode gain-vector checks (`test_api.cpp:1085-1118`, `test_store_gain.py:244`) move their "0 dB changes nothing" comparison to the `master_gained` tap and also expect the limiter to act there. The -6.50 dB true-peak must-fails (`test_cli.cpp:612`, `test_true_peak_cli.py:168`) expect `limiter_idle` to fail as well. No threshold moves.
8. **CI headroom first.** Trim Story 4.4 test time before adding tests: render only `[0, O + B)` in the superseded-window test, and render each long gain fixture once per module. If full macos-arm64 or fast windows-x64 is still above 85 percent of its budget, raise that budget with a design log entry.
9. **Isolation while the limiter acts** (Audio, 2026-12-01, renegotiated after implementation found the conflict). A per-frame linked gain carries one ear's waveform into the other channel: on the 0 dB must-fail the muted ear reads about -12.7 dB, and about -53.5 dB at -6.50 dB. Smoothed release variants (50 ms to 1 s, with and without a 5 ms hold) still miss 60 dB at 0 dB and need invented times. Audio kept the instant limiter. The 60 dB isolation after the master chain (row `binaural-isolation-master`) is guaranteed while the limiter is idle, which `limiter_idle` requires of every passing render. The muted must-fail asserts that isolation drops below 60 dB while the limiter acts, and the spec section states why. No threshold moves.

## Boundaries & Constraints

**Always:** Spec section, vectors, and design log entries merge before engine or reference code. Tests go first as a tests-only commit by a fresh-context QA agent. Every check has a passing fixture and a must-fail fixture doctored in the harness. Engine stays pure C++ with no I/O, using engine-owned operations only (`fabs`, compare, divide, multiply). `-ffp-contract=off`. Clear `pending` on row `limiter-idle`. Keep added CI time under 1 min of CPU per platform.

**Never:** No release, attack, lookahead, or oversampling. No limiter in measure mode. No channel mixing: the limiter reads both channels only to derive `r`. No recipe field for the limiter. No change to the bytes of any measure-mode render or any hash pin. No starter recipes (Epic 6).

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Idle, final | peak at or below C | `r` exactly 1.0, output == `master_gained` bit for bit; pins unchanged | N/A |
| Silence | both channels 0 | `r` = 1.0 (no division) | N/A |
| Measure mode, peak 2.0 | any measure render | `r` = 1.0, output unchanged | N/A |
| Must-fail | beat-6 at 0.00 dB, final | `r` < 1 on some frames, `limiter_idle` fails, the same `r` both channels | report `fail` |
| Muted ear, limiter acting | must-fail render with an ear muted | `r` is the same in both channels; isolation after the master chain drops below row `binaural-isolation-master` (decision 9); the idle muted render still passes it | N/A |
| Reference | must-fail render | output and taps match the Python reference below -100 dBFS | N/A |

</frozen-after-approval>

## Code Map

- `docs/signal-spec.md`: new `## Limiter` after `## Gain ramps`; edit Stub chain :312-359 (stage text, `out` line :352, taps :359) and Gain ramps Per sample :4626, Taps :4631.
- `docs/design-log.md`: Current state row :35 (limiter), new entry for decisions 1 to 3 and 8.
- `engine/src/render/renderer.{hpp,cpp}`: `Taps` :27-39, block members :76 (a separate output block), stub :129/:138, copy-out :167-181.
- `engine/src/plan/plan.{hpp,cpp}`: the ceiling per mode (`kGainStep` :36 is the hex-constant precedent); `engine/src/validate/validate.hpp:169` `kCarrierRatio` is the row cross-check precedent (`test_validate.cpp:638`).
- `engine/include/arcani/arcani.h:87-99` `arc_taps` (comment :92), `engine/src/api/api.cpp:390-401`.
- `tests/tapdump/main.cpp:20-30, 210-231`: ten files become twelve; add a frame limit to `--output-only` for item 8.
- `reference/stub_chain.py:10-11, 71-72, 184-191` (KEYS; `output = master.copy()` :190).
- `cli/main.cpp`, `cli/report.*`: request the two taps per block and fold `limiter_idle` into the report.
- Tap key lists to extend: `tools/signal_spec_vectors.py:5056`, `tests/python/gain_common.py:38-45, 235-236`, `test_reference_match.py:138-143`, `test_loop_render.py:105-106`, `test_binaural_reference.py:447-448`, `test_gain_ramps_reference.py:136`, `test_store_gain.py:65`, `tests/cpp/api_helpers.hpp:139-174`, `gain_helpers.hpp:47-63`.
- Tests to redesign (decision 7): `test_api.cpp:1085-1118`, `test_store_gain.py:244, 264`, `test_cli.cpp:612`, `test_true_peak_cli.py:168, 178`.
- Isolation: `tests/cpp/test_isolation.cpp:167, 337-349` (measure mode today; add a final-mode muted must-fail case).
- CI headroom: `ci/wall_time_budget.json`; `tests/python/test_gain_ramps_loudness.py:77, 105, 133`; `loudness_common.py:286-302`.
- Unchanged pins: `ci/hash_expected.json:114, 119` (`stub-chain-final-*`, peak 0.632) and every measure-mode pin.

## Tasks & Acceptance

**Execution:**
- [x] `tests/tapdump/main.cpp`, `tests/python/test_gain_ramps_loudness.py`, `loudness_common.py`, `ci/wall_time_budget.json` -- CI headroom trim (decision 8), its own commit, timings in the design log. (1d9e56e; the budget raise, if any, is decided from the PR run per design log (fff).)
- [x] `docs/signal-spec.md`, `tools/signal_spec_vectors.py`, `tests/data/signal_spec_vectors.json`, `docs/design-log.md` -- Limiter section, vectors (ceiling hex, idle, clamp at one channel and both, silence, tie at `p == C`), log entries.
- [x] Failing tests (QA agent, tests-only commit 54d3c85; two test inputs corrected in 5523e7b) -- `tests/cpp/test_limiter.cpp`, `tests/python/test_limiter.py` (assertion calibration and reference match), the decision-7 edits, the tap-list edits, and the isolation case.
- [x] Engine, C API, tapdump, Python reference, CLI report -- implement until green.

**Acceptance Criteria:**
- Given every existing render, when the suite runs, then `limiter_idle` passes, every hash pin is unchanged, and the output equals `master_gained` bit for bit.
- Given the must-fail render, when rendered and checked, then `limiter_idle` fails, `r` is the same in both channels on every frame, muted-ear isolation after the master chain falls below 60 dB as decision 9 states (and stays at least 60 dB on every idle final render), and output and taps match the reference below -100 dBFS.
- Given the full suite on the dev PC and in CI, then everything passes and `tools/check_row_coverage.py` sees `limiter-idle` in use.

## Implementation Notes

**Decision 8 done (1d9e56e).** `arcani-tapdump --output-only FRAMES`; the superseded-window test dumps `[0, O + B)` only and the same dump gives the Python window reading of `gain-ramp-in-loop.json` at 44.1 kHz. Dev PC: `test_gain_ramps_loudness.py` 123.9 s to 110.2 s serial. Budgets unchanged until the PR run (design log (fff)).

**Isolation conflict resolved (decision 9, 5f481eb).** The measurements behind it (stateless clamp: -12.7 dB at 0.00 dB, -53.5 dB at -6.50 dB; smoothed releases 50 ms to 1 s with and without a 5 ms hold: -29 to -63 dB at 0.00 dB, the best variant, 1 s with hold, -57 to -63 dB, none 60 dB on every ear and rate) are in design log (ggg). For decision 7: after the limiter, the -6.50 dB copy still fails `true_peak` (about -0.97 dBTP at both rates), so it fails both `limiter_idle` and `true_peak`.

Everything below follows `docs/signal-spec.md`, Limiter (and the edits it makes to Stub chain, Session length, Per sample, Output and taps; Gain ramps, Per sample, Taps, Ramp tool; Loudness gain, Applied gain, Final-mode checks; True peak, Report), and its vectors (`tests/data/signal_spec_vectors.json`, keys `limiter_constants` and `limiter_cases`; C++ `kLimiter_*` and `kLimiterCases` in the generated `spec_tables.hpp`). Vector constants are cross-checked against the rows, never used in their place. Row `limiter-idle` stays pending until a test reads it through the loaders; the implementation clears it.

**Engine (`engine/src/core/limiter.{hpp,cpp}`, plan, renderer).**

```
namespace arcani::core {
// Limiter, Law: r for one frame. a_L = |m_l|, a_R = |m_r|, p = a_L >= a_R ? a_L : a_R;
// p > ceiling ? ceiling / p : 1.0 (exactly, no division). ceiling = +infinity gives 1.0.
double limiter_gain(double m_l, double m_r, double ceiling) noexcept;
}
namespace arcani::plan {
inline constexpr double kLimiterCeiling = 0x1.c8520affa0a4bp-1;   // Limiter, Ceiling (row true-peak)
// Plan gains: double limiter_ceiling;  kLimiterCeiling in final mode, +infinity in measure mode.
}
```

Renderer: per frame, `master_g[c] = (join[c] * master_gain) * g_master`; `r = core::limiter_gain(master_g[L], master_g[R], plan.limiter_ceiling)`; `out[c] = master_g[c] * r`; the `master` tap and the output are `out`. `render::Taps` gains `master_gained` and `limiter_gain` after `binaural_gained`. Past the session end every tap and the output are `+0.0` except `limiter_gain`, which is `1.0`.

**C API (`engine/include/arcani/arcani.h`).** `arc_taps` gains, after `binaural_gained` and in this order, `double* master_gained;` (the limiter input) and `double* limiter_gain;` (`r`, the same value in both channels). The existing nine keep their names and positions; `master` still equals the render output.

**Tap dump (`tests/tapdump/main.cpp`).** Every form that writes taps writes twelve files: the ten of today plus `master_gained.f64` and `limiter_gain.f64` (same layout). `--output-only [FRAMES]` and the printed lines are unchanged.

**Reference (`reference/limiter.py`, `reference/stub_chain.py`).** `limiter.CEILING = float.fromhex("0x1.c8520affa0a4bp-1")`; `limiter.apply(left, right, final)` takes the two limiter input channels (float64 arrays of equal length) and returns `(out_left, out_right, r)`, with `r = 1.0` everywhere when `final` is false. `stub_chain.render` returns `KEYS = ("output", "theta", "gamma", "bus", "join", "master", "theta_gained", "gamma_gained", "binaural", "binaural_gained", "master_gained", "limiter_gain")`; `master` and `output` are the limiter output; `limiter_gain` is `1.0` on window frames at or past `N`.

**Python assertion (`tests/assertions/limiter.py`, NumPy and standard library).** `ROW = "limiter-idle"`; `reduced_samples(output, master_gained, limiter_gain)` returns the count of channel samples `k` with `limiter_gain[k] != 1.0` or the bits of `output[k]` not equal to the bits of `master_gained[k]` (compared as `view(np.uint64)`, so `-0.0` against `+0.0` counts); `check_limiter_idle(output, master_gained, limiter_gain)` returns the assertion dict (name `limiter_idle`, row, threshold the row's value, unit the row's unit, measured the count as an int, result `pass` when the count is at most the threshold, note `""`). Inputs are 1-D interleaved float64 arrays; different lengths or an odd length raise `ValueError`; empty arrays pass with 0.

**Command line (`cli/report.{hpp,cpp}`, `cli/main.cpp`).**

```
// Limiter, Assertion: the count of channel samples k of the three interleaved spans (equal sizes) where
// limiter_gain[k] != 1.0 or the bits of out[k] differ from those of master_gained[k].
std::uint64_t limiter_reduced_samples(std::span<const double> out, std::span<const double> master_gained,
                                      std::span<const double> limiter_gain) noexcept;
// name limiter_idle, row limiter-idle, threshold and unit from the row, measured count, pass when count <= threshold.
Assertion limiter_idle_assertion(const arcani::test::tables::Row& row, std::uint64_t count);
```

`run()` reads row `limiter-idle` before anything is opened (a table error exits 3, nothing written), requests `master_gained` and `limiter_gain` with every `arc_render` call of the WAV pass, sums the count before the preview gain and 24-bit rounding, and pushes the assertion right after render speed, in both modes and with every option. `--store-gain` is unchanged (it writes no report). A failed `limiter_idle` exits 4 with the WAV and report written.

**Test contracts (the QA agent may split differently; keep added CI time under 1 min of CPU per platform; the must-fail renders are 1 s):**

- `tests/cpp/test_limiter.cpp` (guarded by `__has_include("core/limiter.hpp")` where it calls internal code): `kLimiter_ceiling` has bits `kLimiter_ceiling_bits`, equals `plan::kLimiterCeiling`, and is the binary64 nearest `10^(v / 20)` for `v` the value of row `true-peak` read through the loader (within one ulp of `std::pow` in the test, and `kLimiter_ceiling_db == v`); `core::limiter_gain` bit for bit on every `kLimiterCases` row (`+infinity` ceiling for measure rows), and `m * r` gives both output bits; through the C API at both rates: the committed final fixture, and measure renders of the fixtures the API tests use today, keep `out == master_gained == master` bit for bit with `limiter_gain` exactly 1.0 on every sample; the must-fail copy (`kLimiter_must_fail_fixture` with `loudness_gain_db` replaced by `kLimiter_must_fail_gain`) in final mode: some frames with `r < 1`, `r` equal in both channels on every frame, `out[c] == master_gained[c] * r` bit for bit, `r == C / p` exactly where `p > C` and `1.0` elsewhere, the peak of `out` at most one ulp above `C`; in measure mode the same copy is idle; past the end (extra frames) every tap and the output are `+0.0` and `limiter_gain` is `1.0`; seek into the must-fail render equals the continuous render; `cli::limiter_reduced_samples` and `cli::limiter_idle_assertion` on harness spans (pass 0; one `r` of 0.5 fails with 1; one `-0.0` against `+0.0` fails with 1; both channels of one frame fail with 2).
- `tests/cpp/test_api.cpp`, `test_stages.cpp`, `api_helpers.hpp`, `gain_helpers.hpp`: the two new taps exist; on every pre-4.5 fixture `master_gained` equals `(join * g) * gM` and the output bit for bit; decision 7: the final-mode gain-vector checks compare `master_gained` (not the output) with `join * g` bit for bit, keep "0.00 changes nothing" on `master_gained`, and expect the limiter to act (some `r < 1`) where `master_gained` peaks above `C`.
- `tests/cpp/test_isolation.cpp`: final-mode muted cases: the committed final fixture (idle) at least 60 dB with either ear muted; the must-fail copy with either ear muted: the limiter acts, `r` is the same in both channels, and the isolation assertion against row `binaural-isolation-master` fails (decision 9).
- `tests/cpp/test_cli.cpp` and the Python CLI tests that list assertions: every report, both modes, has `limiter_idle` right after `render speed`, pass, measured 0, threshold and unit from the row; the must-fail copy in final mode exits 4 with `limiter_idle` fail and measured above 0, the WAV equal to the engine output; decision 7: the -6.50 dB copy fails exactly `limiter_idle` and `true_peak` (`test_cli.cpp:612`, `test_true_peak_cli.py:168, 178`); `true_peak` stays the last assertion; a preview report has `limiter_idle` pass.
- `tests/python/test_limiter.py`: the assertion on synthesized arrays (identical pass; one `r` changed fails; one output bit changed fails, `-0.0` against `+0.0` included; a length mismatch raises); `reference.limiter.apply` bit for bit on every `limiter_cases` row; the reference must-fail render (`mode="final"`): twelve keys, `output == master`, `output == master_gained * r` bit for bit, `r` below 1 somewhere and 1.0 where idle, the Python assertion fails; the committed final fixture passes it; engine against reference on the must-fail copy at both rates (tap dump `--final`): output, `master`, `master_gained`, and `limiter_gain` below row `reference-match`, and the Python assertion on the engine taps fails.
- `tests/python/test_store_gain.py` (decision 7 at :244, :264) and the tap key lists named in the Code Map: twelve keys and twelve files.
- `tools/check_row_coverage.py` sees `limiter-idle` in use.

**Implementation (6269717..1dd4e73, 2026-12-01).** Failing tests 54d3c85 by a fresh QA agent. Engine, tap dump, reference, assertion, CLI, row cleared. Dev PC: ctest 4 of 4 green; the hash probe matches every pin in `ci/hash_expected.json` (26 components, `stub-chain-final-*` unchanged); `pytest -n auto` 3961 pass, 2 skipped, 4 failed in 19.7 min. One failure (`test_render_previews.py::...[.]`) passes on rerun (a parallel-run flake, not touched by this story). Three were test-side; the orchestrator corrected their inputs in 5523e7b (no threshold or assertion logic changed), and they pass:

- `test_limiter.py::test_assertion_fails_one_changed_gain_or_output_bit`: its harness input `gained * 4.0` clamps three frames (six samples) under the test's own law, so `count_nonzero(rr != 1.0) == 2` cannot hold; the assertion code under test is not involved.
- `test_tables_usage_file.py::test_first_process_truncates_the_usage_file` and `test_child_process_adds_to_the_usage_file`: they expect a measure render to read only row `render-speed`; decision 5 makes every render read `limiter-idle` too, so the expected lists need `limiter-idle` (not updated by the QA commit).

## Spec Change Log

## Review Triage Log

Pass 1 (2026-12-01): blind-hunter (B), edge-case-hunter (E), verification-gap (V; no gaps).

| # | Finding | Verdict | Evidence | Route |
|---|---------|---------|----------|-------|
| E3 | `--store-gain` step 8 meters the limited final output, so it can store a gain that drives the limiter | medium | Real at `cli/main.cpp:460-480`: step 8 renders final mode with the limiter active; a sample peak above C is clamped and can read at or below -1 dBTP, weakening the Story 4.3 refusal. Fix: meter the limiter input. | patch |
| B9/E6 | `most == 0 ? 1 : most` in `cli::limiter_reduced_samples` is dead | low | Real at `cli/report.cpp:292`: unequal sizes imply `most > 0`; direct deletion. | patch |
| E7 | Vector generator truncates a non-integer true-peak row through `int()` | low | Real at `tools/signal_spec_vectors.py:3854, 3931`; direct correction, vectors unchanged. | patch |
| B3/V | Spec notes and guidebook still report three failures held | low | Real; notes corrected and UPDATE_LOG line added for 5523e7b (records). | patch |
| B5 | Smoothed-release numbers differ between notes and log (ggg) | low | Real wording mismatch (both true, framed differently); notes now give the full range and the best variant. | patch |
| B1 | Engine version not bumped | low | Precedent Story 4.4 B12: versioning is set at the v0.1 release; every v0.1 story changed output at 0.0.1. | reject |
| B2 | `arc_taps` grows with no ABI size field | low | Pre-existing design; every story since 1.2 appended taps; no binary consumer exists before Phase 3. | reject |
| B4 | Spec, sprint status, and guidebook statuses differ | false | In-flight states during review; they move at step 5, as in 4.2 to 4.4. | reject |
| B6 | Plan, PRD, and architecture still promise 60 dB with the limiter engaged | low | `docs/project-plan.md:316` gives the reason for 60 dB against 90 dB, not a limiter-acting guarantee; AD-4 and the S0.5 review close adversary H7 by the zero bound of (p), which decision 9 follows. | reject |
| B7 | No independent review recorded for decision 9 and the law | false | The S0.5 independent review (`review-independent-s0-5.md:64`) closed H7 (an acting linked limiter modulates the binaural pair) by the zero bound, the basis of decision 9; law and ceiling are logged as engineering default, not locked, as with the 4.4 ramp law. | reject |
| B8/E1/E2 | Design Notes say `fmax`; engine ternary and reference `np.maximum` differ on NaN | low | No layer or gain can produce NaN (validated recipes, bounded layers; NaN scanning is Story 5.2); the fix would edit this spec or add guards. | reject |
| B9b | C++ count path differs from Python on mismatched lengths | low | Unreachable: `main.cpp` always passes three spans of `n * 2`. | reject |
| B10/E4 | Render speed timing now includes two tap copies | low | Two block copies per 4096 frames, negligible against the row; the fix restructures timing. | reject |
| B11 | Acting-limiter coverage only on the theta plus binaural stub fixture | low | The AC names the must-fail render, which matches below -100 dBFS; v0.1 never lets the limiter act. | reject |
| B12 | Isolation must-fail does not pin the measured leak | low | The AC asks that isolation drops; pinning a failure amount adds a threshold no source sets. | reject |
| B13 | `SpecTables.cmake` validates only the ceiling bits format | low | Developer-only compile error on a malformed generated vector; the fix adds checks. | reject |
| B14 | Decision 8 task ticked while the budget waits on the PR run | low | The task text says the budget is decided from the PR run; CI timings are added to the story's entry from the PR run, as in (eee). | reject |
| E5 | A preview's `limiter_idle` covers only the preview frames | false | Previews are measure mode only (`cli/main.cpp:221` rejects `--preview` with final), where the limiter is bypassed. | reject |
| E8 | Decision 8 "render each long fixture once" only partly done | low | The whole-session renders now happen once per fixture and mode; the remaining tap dumps are short windows; decision 8's 85 percent clause covers the budget. | reject |

## Design Notes

Phased handoff on `story/4-5-limiter-idle`, as in 4.1 to 4.4. The engine evaluates exactly `p = fmax(fabs(mL), fabs(mR))`, compares `p > C`, and divides only then, so an idle frame multiplies by 1.0 exactly and keeps its bytes. The clamp is continuous in its input, so the engine and reference agree at the boundary to within the master error bound. The peak channel's output can sit one ulp above `C`; the true-peak assertion, not the limiter, guards the ceiling.

## Verification

**Commands:**
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl` -- expected: build passes, ctest green.
- `uv run --locked pytest -n auto` -- expected: all pass.
- `uv run python tools/hash_compare.py` probe check -- expected: no pin moves.
