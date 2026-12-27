---
title: 'Story 6.6: Sleep starter'
type: 'feature'
created: '2026-12-25'
status: 'done'
baseline_commit: 'b5f8f653cfd6b772b578c9fedc92d518e5126717'
route: 'dispatch'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-6-context.md'
  - '{project-root}/_bmad-output/specs/spec-arcani-v0-1/starter-recipes.md'
  - '{project-root}/_bmad-output/implementation-artifacts/spec-6-5-relax-starter.md'
  - '{project-root}/CLAUDE.md'
---

<frozen-after-approval reason="human-owned intent - do not modify unless human renegotiates">

## Intent

**Problem:** Sleep, the last v0.1 starter, has no recipe. It is the only starter with a binaural layer, and the starter tests read the left ear only.

**Approach:** Add `recipes/sleep.json` with its stored gain, a Sleep row with checks in both ears, a muted-ear isolation test on the recipe itself, and the render keys on its manifest entry. Audio then plays 0:00 to 3:00 of the 48 kHz render on earbuds.

## Boundaries & Constraints

**Always:**
- Signal values are those of `starter-recipes.md`: 450 Hz theta reference carrier, sine AM at a steady 2 Hz, 75 percent; no gamma PAC layer; binaural layer 100 Hz left, 100 Hz plus the beat rate right, the beat rate cycling sinusoidally over 0 to 3 Hz every 60 s from 0 Hz rising (center 1.5, swing 1.5, start phase 270 degrees); 45 min, not looping; -36 LUFS-I.
- Two master ramps: silence to full over 0 to 60 s, and full to silence over 2400 to 2700 s. No layer gains. The 60 s fade-in is a new value (Audio, 2026-12-25: "a much shorter fade in, around 1 minute"), logged in (www).
- CI time limits: full windows-arm64 and fast windows-x64 each go up by 5 min only if the PR run shows that job above 85 percent of its budget (Audio, 2026-12-25). Any other raise needs Audio.
- `when_to_use` "Pre-sleep, in bed"; `evidence_strength` "Weak, preliminary".
- The gain is stored on the dev PC with `--store-gain`.
- Tests first, by a fresh-context QA agent, as a tests-only commit.

**Never:**
- Change an engine sample, hash pin, existing recipe hash, or threshold value.
- Weaken a check for Focus, Learn, or Relax while extending the shared tests.
- Add a sign-off record or golden WAV. Sleep stays pending, and the earbud listen is not a sign-off.
- Start Story 6.7.

</frozen-after-approval>

## Code Map

- `recipes/relax.json`: model for member order and rationale style. `recipes/fixtures/valid/starter-sleep-layers.json`: model for the two layers. Edit neither.
- `tests/python/test_starters.py`:
  - `STARTERS`: `story` S6.6, `seams_s` `()`, `window_s` 5, windows start 0, beat rising 15, beat top 30 (also mid fade-in), beat falling 45, full level 60 (also cycle end), body 1215 (beat rate changing fastest), fade start 2400, fade 2550, end 2700 s. Spacing differs per ear: 348 Hz left, 345 Hz right, so `spacing_hz` must take an ear pair.
  - Cites, 2026-10-27 unless dated: theta carrier (g); theta rate (n) "steady 2 Hz delta rate"; depth 2026-10-29 (s); left carrier (n) "100 Hz left carrier"; beat cycle (n) "cycles over 0 to 3 Hz every 60 s"; start phase 2026-11-12 (pp) "start phase 270 degrees"; length (m) "45 min"; end fade (m) "the last 5 min a fade to silence"; target (m); seed (l); fade-in (www), whose text must hold "from silence to full over the first 60 s".
  - `gain_problems`, `click_problems`, and the level gate in `match_problems` read channel 0. Read both ears for every starter, name the ear in each message, and add `binaural_gained` to the click taps (closes the deferred-work item owned by 6.6; timing needs no right-ear check, since Sleep has no gamma and `channel_problems` covers the others). This breaks the exact-count must-fails of all four starters (`len(faded) == 2`, the silent join, Relax's start window): change them to exact per-ear counts, never to `>=`. Must-fail: right-ear-only gain and click faults, only the right ear blamed.
  - `frequency_problems`: add each ear's `binaural` tap through `frequency.check_phase` against `100 t` left and `100 t + curve_phase(t, 1.5, cycle)` right, with `t` the absolute session time. Must-fail in the body window: `carrier_left_hz` and `beat_rate_hz` off by twice the row, start phase off by 2 degrees. Swing off by twice the row shows only in the beat top window. Swapped ears fail in the start window (0.20 Hz); without that case the start-window must-fail test is empty for Sleep.
  - `channel_problems` is skipped with a binaural layer. For Sleep require: both ears equal in the theta taps and `bus`, gamma taps +0.0, ears different in `binaural`. Must-fail: one right-ear bit in theta, one nonzero gamma sample, the right binaural ear copied from the left.
  - `test_the_windows_cover_every_place_and_whole_cycles`: also require the quarter points of the first beat rate cycle.
  - `test_the_signal_values_are_the_spec_values`: the added-layer case must add `gamma_pac` for Sleep.
  - `test_must_fail_compiles_are_rejected_by_rule`: the spacing case needs gamma. For Sleep put the theta reference carrier at 140 Hz (35 Hz in the right ear; the error names the binaural carrier).
  - The docstring says the binaural taps are +0.0 and names three starters; update it.
- `tests/cpp/test_isolation.cpp`: new case on `recipes/sleep.json` in final mode, both rates, each ear muted, 60 s windows (one whole beat cycle) through `api::seek`, `iso::measure_band`. Left muted: band 100 to 103 Hz, right active. Right muted: 100 Hz, left active. From 60 s (full level): join against `binaural-isolation-engine`, output against `binaural-isolation-master`. From 2520 s (inside the fade): output only, since the join tap is before the master gain. The limiter gain must be 1.0 throughout. Must-fail, at 60 s: 0.1 percent crosstalk on join fails the engine row; crosstalk 1 dB above the master row on output fails the master row (pattern at :423). Request only the taps read: a full tap set for 60 s is about 0.5 GB. `ARCANI_RECIPES_DIR` is already defined for this target.
- `tests/cpp/test_determinism.cpp`, `starter_windows`: add the session start for every starter, and the quarter points of the first beat rate cycle when there is one.
- `tests/python/test_golden_check.py` (docstring, `LISTED_RECIPES` and its comment), `tests/python/test_golden_render.py` (:238): add Sleep.
- `golden/manifest.json`: same key set as Relax. Recipe and keys must land together.
- `docs/design-log.md`: new entry 2026-12-25 (www), naming S6.6, plus a row like "Relax ramps and level". `starter-recipes.md`: the fade-in in the Sleep table row, and a line like "Relax ramps". `recipes/README.md`: first paragraph.
- Automatic, no edit: fast and full render scans, `test_drift.cpp`, transition list. No change expected in `engine/`, `cli/`, `tools/`, or `tests/tables/`; `.github/` only with a budget raise.

## Tasks & Acceptance

**Execution:**
- [x] `tests/python/test_starters.py`, `tests/cpp/test_isolation.cpp`, `tests/cpp/test_determinism.cpp`, `tests/python/test_golden_check.py`, `tests/python/test_golden_render.py` -- failing tests first, tests only
- [x] `recipes/sleep.json` -- recipe, then `--store-gain`
- [x] `golden/manifest.json` -- recipe, rates, and mode on the Sleep entry
- [x] `docs/design-log.md`, `starter-recipes.md`, `recipes/README.md` -- fade-in, end fade, stored gain, measured results, CI estimate
- [x] `ci/wall_time_budget.json` -- only under the CI rule above. A raise also needs the job's timeout in `.github/workflows/` at twice the new budget (`test_wall_time.py`)
- [x] `deferred-work.md`, `sprint-status.yaml`, `epic-6-context.md`, `docs/timeline-guidebook.html` -- records per section; close the both-ears item, and Epic 4 retro item 2 once Sleep's full-length renders pass
- [x] Audio: earbud listen, 0:00 to 3:00 at 48 kHz, noted here

**Acceptance Criteria:**
- Given `recipes/sleep.json`, when compiled in final mode, then the validator passes with minimum spacing 348 Hz left and 345 Hz right.
- Given the windows at both rates, when measured, then every check of `test_starters.py` passes in both ears, and each ear's binaural frequency stays within the `frequency-accuracy` row of its schedule.
- Given either ear muted over one whole 60 s beat cycle, at full level and in the fade, when measured, then the `binaural-isolation-engine` and `binaural-isolation-master` rows pass.
- Given a full-length final render at each rate, when measured, then every report assertion passes with loudness on, the length is exactly 45 min, and the final sample is exactly zero in both ears.
- Given the recipe text, when read, then each value's design log entry is cited and exists, the two fields equal the docs, and the wording check passes.
- Given a full CI run, when `hash-compare` runs, then Sleep matches on all four platforms at both rates and reports pending.
- Given the earbud listen, when a problem is heard, then it is logged and fixed or given an owner before the story closes.

## Implementation Notes

- **Tests (6e9c75a, fresh-context QA agent, tests only):** done and committed; do not change them. The (www) heading must contain "S6.6" and its text must hold "from silence to full over the first 60 s". The rationale must cite 2026-10-27 (g), (l), (m), (n), 2026-10-29 (s), 2026-11-12 (pp), and 2026-12-25 (www).
- **CI time:** the new isolation case takes about 35 s on the dev PC and runs in every job that runs ctest; reading both ears adds about 14 percent to the window tests of all four starters. Both come on top of the CI estimate below, so say so in (www).
- **Verification runs:** a full `uv run pytest` takes about 25 min with 7 workers. Build first, then run independent groups side by side with at most about 8 busy processes in total. Leave the work uncommitted. The records task (`sprint-status.yaml`, `epic-6-context.md`, the guidebook), the CI budget, and Audio's listen are the orchestrator's; close only the both-ears row in `deferred-work.md`.

- **Local verification after the review fixes, 2026-12-25:** ctest 4 of 4; pytest 5391 passed, 362 skipped; full-length starter renders 8 passed; wording check clean.
- **Earbud listen (Audio, reported 2026-12-26; a quick check, not a sign-off):** asked to play 0:00 to 3:00 of the 48 kHz render (SHA-256 `6eb80c8ad8601af7...`) on earbuds. Reported: "It feels so right. I hear both. Good levels. No clicks or errors." So the 60 s fade-in, the audibility of both layers, and their balance pass by ear. No problem to log. The rest of the session and the end fade were not part of this listen.
- **CI (PR #38, commit 4f666ec):** fast run 51884448675 green; full run 51884453733 green on attempt 2, after a re-run of the macos-arm64 job, which had got no runner. The Sleep renders agree on all four platforms at both rates. Full windows-arm64 took 39.0 of 45 min (87 percent), so its budget is now 50 min (c95bd43).
- **Recipe:** stored gain -36.23 dB, as in the trial, and byte-identical from a 44.1 kHz store; design log 2026-12-25 (www). The full-length 48 kHz render has SHA-256 `6eb80c8ad8601af7...`.

## Spec Change Log

## Review Triage Log

Review 1, 2026-12-25: blind, edge case, and verification gap reviewers; no gap in verification, no fault in the recipe values.

| Finding | Verdict | Evidence and outcome |
| --- | --- | --- |
| Edge: binaural frequency check skips the first and last 0.5 s | low | True of `check_phase`, but the per-ear reference match reads those frames. Rejected |
| Edge and blind: a constant phase offset passes the frequency check, and the docstring says otherwise | low | True; the reference match catches it. Docstrings patched |
| Edge and blind: `sleep_text()` checks ramp times, not levels | low | True. Three REQUIREs added |
| Edge: beat top test needs a window of that name for a later starter | false | It would raise KeyError, a loud failure; no such starter exists |
| Edge: the engine row is not measured in the fade | false | By design: the join tap is before the master gain; spec and test comment say so |
| Blind: guidebook lacks the failing-tests commit | low | True. Added with the implementation commit |
| Blind and verification: the listen range is no longer all at full level | low | True. Range kept, wording patched in epics, epic context, guidebook, and (www) |
| Blind: stale "v0.1 starter values" row | low | True. Patched |
| Blind: CI estimate does not add up | low | True: the base is 36.3 to 37.4 min. Patched |
| Blind: other CI jobs have no figure | medium | True: fast linux-x64 (26.9 of 35 min) may near 85 percent and has no approval. Patched, raised with Audio |
| Blind: source of -233 dB unclear | low | Re-measured on the final recipe with the committed test: all 12 passing readings about -233 dB. Wording patched |
| Blind: isolation not measured during the fade-in | low | True, but both ears share one master gain per frame, and the end fade window tests that. Rejected |
| Blind: closed both-ears row omits timing | low | True. Patched |
| Blind: no mid-session block-size window for Sleep | false | The windows at 2400, 2550, and 2700 s already test large sample indices, at beat bottom and top |
| Blind: balance of the two layers not stated | low | True: both at layer gain 1.0. Added to (www) |

## Design Notes

Scratch trial on the dev PC with the 60 s fade-in, 2026-12-25, not in the repo: stored gain -36.23 dB from either rate. Both rates pass every report check with loudness on: 1 to 40 min -36.00 and whole session -36.16 LUFS-I, true peak -30.2 dBTP, limiter idle. All nine windows pass in both ears at both rates; the largest beat rate error is 0.0001 Hz (row 0.01 Hz). Isolation, from a spec reviewer's program against the built engine before the fade-in was added: join and output about -233 dB at both rates, both ears, at full level and from 2520 s; limiter idle.

The earbud listen from 0:00 now hears the fade-in first, then 2 min at full level.

CI estimate: full windows-arm64 took 30.8, 34.1, 37.4, and 36.3 of 45 min before Focus and after Focus, Learn, and Relax. Sleep adds about 2 to 3 min, so expect 85 to 90 percent. Fast windows-x64 ranged from 34 to 40 of 50 min and may touch 85 percent. `scan-full-windows-x64` reached 13.6 of 20 min. Billed minutes stay 0. A macOS job cancelled before its first step needs a re-run before `hash-compare` reports.

## Verification

**Commands** (independent ones run side by side, about 8 busy processes in total):
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl` -- expected: build and ctest pass
- `uv run pytest -n 4` -- expected: pass
- `uv run pytest tests/python/test_starters.py --scan-tier full -k test_full_length -n 4` -- expected: pass
- `uv run python tools/check_wording.py` -- expected: clean, with new files added to git first
