---
title: 'Story 6.5: Relax starter'
type: 'feature'
created: '2026-12-24'
status: 'done'
baseline_commit: '1b3b42e05f79199f1929a1e9365a837c40cd5cac'
route: 'dispatch'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-6-context.md'
  - '{project-root}/_bmad-output/specs/spec-arcani-v0-1/starter-recipes.md'
  - '{project-root}/_bmad-output/implementation-artifacts/spec-6-4-learn-starter.md'
  - '{project-root}/CLAUDE.md'
---

<frozen-after-approval reason="human-owned intent - do not modify unless human renegotiates">

## Intent

**Problem:** Relax, the third v0.1 starter, has no recipe. It is the first starter whose layers have their own level ramps, and the starter tests do not measure those yet.

**Approach:** Add `recipes/relax.json` with its stored gain, a Relax row and a layer ramp check in the starter tests, and the render keys on its manifest entry. Audio then plays 10:00 to 13:00 of the 48 kHz render on earbuds.

## Boundaries & Constraints

**Always:**
- Signal values are those of `starter-recipes.md`: 450 Hz theta reference carrier, sine AM at 6 Hz, 75 percent; 250 Hz gamma PAC carrier, AM at 40 Hz, smooth swell peaking at coupling phase 0 degrees, 25 percent; no binaural layer; 30 min, not looping; -36 LUFS-I.
- Layer ramps from silence to full, starting at 0 s: theta reference over 600 s, gamma PAC over 120 s. One master ramp, full to silence over 1500 to 1800 s; the master starts at full.
- `when_to_use` "Meditation, breaks, winding down"; `evidence_strength` "Weak for relaxation, none for PAC".
- Coupling timing is measured on the theta and gamma taps before layer gain, from the first whole swell of the session.
- The gain is stored on the dev PC with `--store-gain`.
- Tests first, by a fresh-context QA agent, as a tests-only commit.

**Never:**
- Change an engine sample, hash pin, existing recipe hash, or threshold value.
- Weaken a check for Focus or Learn while extending the shared tests.
- Add a sign-off record or golden WAV. Relax stays pending, and the earbud listen is not a sign-off.
- Build Sleep.

</frozen-after-approval>

## Code Map

- `recipes/learn.json`: the model for `relax.json`; same member order and rationale style (`YYYY-MM-DD (x)` cites). Layer `gain` goes last in its layer, shaped as in `recipes/fixtures/valid/gain-layer-ramp-10min.json`; no `loop`. Do not edit either file.
- `tests/python/test_starters.py`:
  - `STARTERS`: Relax needs `story` S6.5, `seams_s` `()`, `spacing_hz` 148, `window_s` 5, and windows at 0 (start), 60 (gamma ramp), 120 (gamma full), 300 (theta ramp), 600 (full level), 1050 (body), 1500 (fade start), 1650 (fade), 1800 s (end).
  - Cites, 2026-10-27 unless dated: theta carrier (g); (m) for theta rate "sine AM at 6 Hz", gamma carrier, "depth 25 percent", "smooth swell at 0 degrees", length "30 min", and target; gamma rate (a); phase (b); seed (l); theta depth 2026-10-29 (s); theta ramp 2026-10-29 (r) "from silence to full level over the first 10 minutes"; gamma ramp 2026-11-01 (t) "from silence to full over the first 2 minutes"; end fade 2026-12-22 (rrr) "last 5 min of its 30". The rest as for Learn. No loop body row, and the rationale need not cite the new entry (vvv).
  - `test_must_fail_compiles_are_rejected_by_rule`: Relax passes the silent theta case, since its gamma layer is also silent at 0 s. The doctored copy must also drop the gamma layer's `gain`.
  - `gain_problems` reads the master schedule only. Add the same check for each layer the recipe has (never the all-zero binaural tap): `gc.LAYER_PAIRS` taps against `gc.reference_gain().values`, plus the ramp tool, with a doctored must-fail.
  - `timing_problems` misses the first swells: the tool drops 0.5 s at each end (`TRIM_S`). For the start window, also time the cut tiled three times (it holds whole cycles), so the swell at 1/6 s is measured. Must-fail: gamma 20 ms late in the first 0.45 s only.
  - `test_the_windows_cover_every_place_and_whole_cycles` skips a recipe without a loop. For every starter, also require a window at the start, middle, and end of each layer ramp.
- `tests/cpp/test_determinism.cpp`, `starter_windows` (:126): takes ramp windows from the master gain only. Add the theta reference and gamma PAC layer ramps; Focus and Learn have none, so their windows stay.
- `tests/python/test_golden_check.py` (docstring :71, `LISTED_RECIPES`) and `tests/python/test_golden_render.py` (:238): name the starters that list a recipe.
- `golden/manifest.json`: copy the key set of the Learn entry. The manifest tests fail with only the recipe or only the keys, so add both together.
- `docs/design-log.md`: new entry 2026-12-24 (vvv) at the top of Entries, naming S6.5, and a table row like "Learn loop and level". `starter-recipes.md`: a line like "Learn loop". `recipes/README.md`: the starter list in its first paragraph.
- `tools/transition_list.py` already lists the layer ramps. No change expected in `engine/`, `tools/`, `.github/`, or `tests/tables/`.
- CI time: Story 6.4 measured full windows-arm64 at 37.4 of 45 min. Relax adds an estimated 1.5 to 3 min, so expect 86 to 90 percent. The other jobs stay below 85.

## Tasks & Acceptance

**Execution:**
- [x] `tests/python/test_starters.py`, `tests/cpp/test_determinism.cpp`, `tests/python/test_golden_check.py`, `tests/python/test_golden_render.py` -- failing tests first, tests only
- [x] `recipes/relax.json` -- recipe, then `--store-gain`
- [x] `golden/manifest.json` -- recipe, rates, and mode on the Relax entry
- [x] `docs/design-log.md`, `starter-recipes.md`, `recipes/README.md` -- ramps, stored gain, measured results, CI estimate
- [x] `ci/wall_time_budget.json` -- full windows-arm64 45 to 50 min only if the PR run shows it above 85 percent (Audio approved 2026-12-24); any other raise needs Audio
- [x] Audio: earbud listen, 10:00 to 13:00 at 48 kHz, noted here

**Acceptance Criteria:**
- Given `recipes/relax.json`, when compiled in final mode, then the validator passes with 148 Hz minimum spacing in each ear, and the zero-level check passes from the first sample.
- Given the windows at both rates, when measured, then every check of `test_starters.py` passes, both channels are identical, and each layer's gain follows its schedule.
- Given the start, gamma ramp, and theta ramp windows, when timing is measured before layer gain, then every gamma envelope peak is within the `coupling-timing` row (2 ms) of its coupling phase, including the first whole swell (peak at 1/6 s).
- Given a full-length final render at each rate, when measured, then every report assertion passes with loudness on, there is no seam, and the final sample is exactly zero.
- Given the recipe text, when read, then each value's design log entry is cited and exists, the two fields equal the docs, and the wording check passes.
- Given a full CI run, when `hash-compare` runs, then Relax matches on all four platforms at both rates and reports pending.
- Given the earbud listen, when a problem is heard, then it is logged and fixed or given an owner before the story closes.

## Implementation Notes

- **Tests (a1d7a35, fresh-context QA agent, tests only):** done and committed; do not change them. The rationale must cite 2026-10-27 (a), (b), (g), (l), (m), 2026-10-29 (r), (s), 2026-11-01 (t), and 2026-12-22 (rrr). The start window is timed twice for every starter, which adds CI time beyond Relax itself.
- **Verification runs:** a full `uv run pytest` takes about 25 min with 7 workers. Build first, then run independent groups side by side with at most about 8 busy processes in total. Leave the work uncommitted.
- **Recipe:** stored gain -36.50 dB, as in the trial, and the same from a 44.1 kHz store; design log 2026-12-24 (vvv). `ci/wall_time_budget.json` is unchanged: no job of the PR run is above 85 percent.
- **CI (PR #37):** fast and full green after re-runs of macOS jobs cancelled before their first step. Relax agrees on all four platforms at both rates, pending sign-off. Full windows-arm64 took 36.3 of 45 min (81 percent), so the approved raise to 50 min was not used.
- **Earbud listen (Audio, reported 2026-12-25; a quick check, not a sign-off):** played 0:00 to 6:00 and 10:00 to 15:00 of the 48 kHz render (SHA-256 `129ae628bc5be03a...`), more than the 10:00 to 13:00 asked for. Reported: passes, all clear, no issues. No problem to log. The last 5 min, the fade, were not part of this listen.

## Spec Change Log

## Review Triage Log

Review 1, 2026-12-24: blind, edge case, and verification gap reviewers; 15 notes, no gap in verification, no fault in the recipe values.

| Finding | Verdict | Evidence and outcome |
| --- | --- | --- |
| Layer gain check cannot see a silent theta start | medium | Confirmed: theta zeroed for 1 s gives no problem from `gain_problems` or `match_problems` (both absolute, 1e-5). The engine is right: no zero after frame 0. Patched |
| Silent theta must-fail lacks Relax's own shape (gamma ramp kept, theta later) | low | The rule's partial overlaps are pinned by the gain compile vectors (theta fades before gamma, theta rises after gamma). A second case adds little. Rejected |
| Log: gamma leads "for most of" the first 10 min | low | Its gain is higher throughout: theta is 20.4 dB down at 2 min, 6.0 dB at 5 min. Patched |
| Earbud listen misses the ramps | low | True; the range is Audio's (entry (sss)). Offered to Audio as an extra listen, and entry (vvv) says where the ramps are judged. Patched |
| Near-silent opening not logged | low | At 10 s gamma gain is -35 dB, theta -63 dB. Follows from (r) and (t). Patched in (vvv) |
| Rationale cites (rrr) for the master start | low | (rrr) sets the end fade only. Patched: (vvv) cited for the start |
| C++ layer windows can vanish unnoticed | low | True of `starts.size() >= 2`, but only by deleting the helper calls; the fix adds a guard. Rejected |
| C++ helper leaves out the binaural layer gain (two reviewers) | low | Confirmed; the comment says every layer. One line. Patched |
| Python layer gain check reads the left channel only | low | `channel_problems` proves both ears equal without a binaural layer, so Relax is covered. Deferred to Story 6.6 |
| No starter test pins the loudness window | low | `test_gain_ramps_loudness.py` pins the window start for the same 10 min ramp shape. Rejected |
| First swell must-fail uses 20 ms, not twice the row | false | The spec sets 20 ms, and the tool's limit is the same row in both runs |
| Guidebook behind the branch | low | Confirmed; updated with the implementation commit |
| Gain without `ramps` raises KeyError in two tests | false | No starter has such a gain, and it would fail loudly |
| Doubled ramp test fails if a layer ramp starts late | false | No starter has one, and it would fail loudly |
| Tiled cut assumes whole carrier cycles | false | 450 and 250 Hz are whole over 5 and 6 s in all three rows |

## Design Notes

Scratch trial on the dev PC, 2026-12-24, not in the repo. Results: stored gain -36.50 dB from either rate; both rates pass every report check with loudness on: window (minutes 10 to 25) -36.00 and whole session -36.61 LUFS-I, true peak -30.5 dBTP, limiter idle. All nine windows pass at both rates, with layer gains within 3e-8 of their schedules. The spec reviewer's own copy also passed the full-length click scan at both rates.

## Verification

**Commands** (independent ones run side by side):
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl` -- expected: build and ctest pass
- `uv run pytest -n 4` -- expected: pass
- `uv run pytest tests/python/test_starters.py --scan-tier full -k test_full_length -n 4` -- expected: pass
- `uv run python tools/check_wording.py` -- expected: clean, with new files added to git first
