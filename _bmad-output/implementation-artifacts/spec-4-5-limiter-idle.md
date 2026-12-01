---
title: 'Story 4.5: Limiter idle'
type: 'feature'
created: '2026-11-27'
status: 'in-progress'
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
- [ ] `tests/tapdump/main.cpp`, `tests/python/test_gain_ramps_loudness.py`, `loudness_common.py`, `ci/wall_time_budget.json` -- CI headroom trim (decision 8), its own commit, timings in the design log.
- [ ] `docs/signal-spec.md`, `tools/signal_spec_vectors.py`, `tests/data/signal_spec_vectors.json`, `docs/design-log.md` -- Limiter section, vectors (ceiling hex, idle, clamp at one channel and both, silence, tie at `p == C`), log entries.
- [ ] Failing tests (QA agent, tests-only commit) -- `tests/cpp/test_limiter.cpp`, `tests/python/test_limiter.py` (assertion calibration and reference match), the decision-7 edits, the tap-list edits, and the isolation case.
- [ ] Engine, C API, tapdump, Python reference, CLI report -- implement until green.

**Acceptance Criteria:**
- Given every existing render, when the suite runs, then `limiter_idle` passes, every hash pin is unchanged, and the output equals `master_gained` bit for bit.
- Given the must-fail render, when rendered and checked, then `limiter_idle` fails, `r` is the same in both channels on every frame, muted-ear isolation after the master chain falls below 60 dB as decision 9 states (and stays at least 60 dB on every idle final render), and output and taps match the reference below -100 dBFS.
- Given the full suite on the dev PC and in CI, then everything passes and `tools/check_row_coverage.py` sees `limiter-idle` in use.

## Implementation Notes

**Decision 8 done (1d9e56e).** `arcani-tapdump --output-only FRAMES`; the superseded-window test dumps `[0, O + B)` only and the same dump gives the Python window reading of `gain-ramp-in-loop.json` at 44.1 kHz. Dev PC: `test_gain_ramps_loudness.py` 123.9 s to 110.2 s serial. Budgets unchanged until the PR run (design log (fff)).

**Blocked before the spec section (2026-12-01): the approved law cannot meet the isolation row of the I/O matrix and the second acceptance criterion.** Any gain shared by both channels that changes from frame to frame amplitude-modulates the muted channel by the other channel's content. Measured with the Python reference and the muted-ear method of `tests/cpp/isolation.hpp` (Hann single-bin DFT at the active ear's carrier, whole render), decision 1's law at `C = 0x1.c8520affa0a4bp-1`:

| Render (final mode, `stub-chain-1s-beat-6.json`) | Muted ear | Frames with `r < 1` (44.1 / 48 kHz) | Isolation after the master chain |
| --- | --- | --- | --- |
| stored gain 0.00 dB (decision 6 must-fail) | left | 24736 / 26620 | -12.7 dB |
| stored gain 0.00 dB | right | 23800 / 25400 | -12.8 dB |
| stored gain -6.50 dB (decision 7 must-fail) | left | 1656 / 1812 | -53.4 dB |
| stored gain -6.50 dB | right | 2200 / 2400 | -53.7 dB |

Row `binaural-isolation-master` needs at least 60 dB. With the left ear muted the left channel is the 300 Hz theta carrier times `r`, and `r` follows the peaks of the 300 Hz plus 406 Hz sum in the right channel, so `r` holds 106 Hz and the product holds 406 Hz, the active ear's carrier. No stateless linked law avoids this; only an idle limiter (`r = 1.0` on every frame) keeps isolation exact. The Never list rules out attack and release smoothing, and AD-4 rules out an unlinked limiter. Options for Audio, recommendation A:

- **A (recommended).** Keep the law. Isolation of at least 60 dB after the master chain is guaranteed while the limiter is idle, which `limiter_idle` already requires of every passing render. The muted-ear must-fail case reports its isolation and asserts that it falls below 60 dB, showing why v0.1 requires an idle limiter. Edits: I/O matrix row 5 and AC 2 (frozen; Audio).
- **B.** A per-channel (unlinked) clamp: isolation stays exact, but the two ears get different gains whenever it acts. Contradicts AD-4 and decision 1.
- **C.** Smooth `r` with attack and release times: needs invented values, and the Never list forbids it.

For decision 7: after the limiter, the -6.50 dB copy still fails `true_peak` (about -0.97 dBTP at both rates: the clamp flattens the peaks and the oversampled peak overshoots), so its expectation (both `limiter_idle` and `true_peak` fail) holds.

## Spec Change Log

## Review Triage Log

## Design Notes

Phased handoff on `story/4-5-limiter-idle`, as in 4.1 to 4.4. The engine evaluates exactly `p = fmax(fabs(mL), fabs(mR))`, compares `p > C`, and divides only then, so an idle frame multiplies by 1.0 exactly and keeps its bytes. The clamp is continuous in its input, so the engine and reference agree at the boundary to within the master error bound. The peak channel's output can sit one ulp above `C`; the true-peak assertion, not the limiter, guards the ceiling.

## Verification

**Commands:**
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl` -- expected: build passes, ctest green.
- `uv run --locked pytest -n auto` -- expected: all pass.
- `uv run python tools/hash_compare.py` probe check -- expected: no pin moves.
