---
title: 'Story 6.4: Learn starter'
type: 'feature'
created: '2026-12-23'
status: 'done'
baseline_commit: '61aab754be940ee76bc7234936ca897836a77ac2'
route: 'dispatch'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-6-context.md'
  - '{project-root}/_bmad-output/specs/spec-arcani-v0-1/starter-recipes.md'
  - '{project-root}/_bmad-output/implementation-artifacts/spec-6-3-focus-starter.md'
  - '{project-root}/CLAUDE.md'
---

<frozen-after-approval reason="human-owned intent - do not modify unless human renegotiates">

## Intent

**Problem:** Learn, the second v0.1 starter, has no recipe.

**Approach:** Add `recipes/learn.json` with its stored gain, a Learn row in `tests/python/test_starters.py`, and the render keys on its manifest entry. Story 6.3 built everything else. Audio then plays 5:00 to 8:00 of the 48 kHz render on earbuds.

## Boundaries & Constraints

**Always:**
- Signal values are those of `starter-recipes.md`: 450 Hz theta reference carrier, sine AM at 5.5 Hz, 75 percent; 250 Hz gamma PAC carrier, AM at 40 Hz, smooth swell peaking at coupling phase 0 degrees, 100 percent; no binaural layer; 20 min; -36 LUFS-I.
- Both level changes are master ramps, as in Focus: silence to full over 0 to 300 s, full to silence over 1080 to 1200 s.
- Loop (engineering default, approved by Audio 2026-12-24): mode learn, opening 300 s, body 600 s, as in Focus, so one seam at 15 min. The end fade starts after the first body pass.
- `when_to_use` "Right after studying or practice"; `evidence_strength` "Low to medium for the theta rate and for the phase".
- The gain is stored on the dev PC with `--store-gain`.
- Tests first, by a fresh-context QA agent, as a tests-only commit.

**Never:**
- Change an engine sample, hash pin, existing recipe hash, or threshold value.
- Add a sign-off record or golden WAV. Learn stays pending, and the earbud listen is not a sign-off.
- Build Relax or Sleep.

</frozen-after-approval>

## Code Map

- `recipes/focus.json`: the model for `learn.json`; same member order, rationale style (`YYYY-MM-DD (x)` cites), and text fields. Do not edit it.
- `tests/python/test_starters.py`: `STARTERS` holds one row per starter; every test runs per row. Learn needs `story` S6.4, seams `(900,)`, `spacing_hz` 149, windows at 0, 150, 300, 600, 900, 1080 (fade start), 1140, and 1200 s, and a `window_s` with whole cycles of both 5.5 and 40 Hz (an even number of seconds). Cites as for Focus, except: theta rate "sine AM at 5.5 Hz" (m); smooth swell 2026-10-27 (m), its peak at 0 degrees 2026-10-27 (d); end fade 2 min 2026-12-22 (rrr); loop body "600 s" from the new S6.4 entry.
- `tests/cpp/test_determinism.cpp` (starter case near :201): finds `recipes/*.json` by itself; check it reaches Learn and change it only if it does not.
- `tests/python/test_golden_check.py` (docstring :71 and the committed manifest test): pins that only Focus lists a recipe.
- `golden/manifest.json`: copy the key set of the Focus entry.
- `docs/design-log.md`: new entry 2026-12-24 (uuu) at the top of Entries, plus a table row like "Focus loop and level"; correct the row "End fade at the cap (Focus, Learn)". `starter-recipes.md`: the line "Loop body length in Learn".
- `engine/`, `tools/`, `.github/`, `tests/tables/`: no change expected.
- CI time: Story 6.3 measured fast windows-x64 40.0 of 50 min and full windows-x64 38.2 of 55; no job is above 85 percent.

## Tasks & Acceptance

**Execution:**
- [x] `tests/python/test_starters.py` (a row), `tests/cpp/test_determinism.cpp`, golden manifest tests -- failing tests first, tests only
- [x] `recipes/learn.json` -- recipe, then `--store-gain`
- [x] `golden/manifest.json` -- recipe, rates, and mode on the Learn entry
- [x] `docs/design-log.md`, `starter-recipes.md` -- loop times and stored gain; correct the log's table row "End fade at the cap (Focus, Learn)", which still says 5 min for Learn (2 min since 2026-12-22 (rrr))
- [x] `ci/wall_time_budget.json` -- only if the Story 6.3 CI run shows a job above 85 percent
- [x] Audio: earbud listen, 5:00 to 8:00 at 48 kHz, noted here

**Acceptance Criteria:**
- Given `recipes/learn.json`, when compiled in final mode, then the validator passes with 149 Hz minimum spacing, and the zero-level check passes from the first sample.
- Given the windows at both rates, when measured, then every check of `test_starters.py` passes and both channels are identical.
- Given a full-length final render at each rate, when measured, then every report assertion passes with loudness on, with one seam at 900 s, and the final sample is exactly zero.
- Given the recipe text, when read, then each value's design log entry is cited and exists, the two fields equal the docs, and the wording check passes.
- Given a full CI run, when `hash-compare` runs, then Learn matches on all four platforms at both rates and reports pending.
- Given the earbud listen, when a problem is heard, then it is logged and fixed or given an owner before the story closes.

## Implementation Notes

- **Tests (1d06598, fresh-context QA agent, tests only):** done. Review 1 then made one check in `test_golden_check.py` stricter and reworded a comment in `test_starters.py`. `tests/cpp/test_determinism.cpp` reaches Learn by itself. The new log heading must be `### 2026-12-24 (uuu): ...` and name S6.4, its text must hold "600 s", and the rationale must cite it. Add the recipe and its manifest keys together: the manifest tests fail with only one.
- **Recipe:** stored gain -35.65 dB, as in the trial, and the same from a 44.1 kHz store; design log 2026-12-24 (uuu). `ci/wall_time_budget.json` is unchanged: no job of the Story 6.3 run is above 85 percent. The recipe list in `recipes/README.md` now names Learn.
- **Checked on the dev PC:** the full-length stream scan (clicks included), the reference match, and coupling timing, which the trial left out, pass at both rates.
- **Earbud listen (Audio, reported 2026-12-24; a quick check, not a sign-off):** asked for 5:00 to 8:00 of the 48 kHz render (SHA-256 `40ffa94ffc0613b4...`). Reported: "it passes". No problem to log.

## Spec Change Log

## Review Triage Log

Review 1, 2026-12-24: blind, edge case, and verification gap reviewers; 17 notes, no gap in verification, none about the sound.

| Finding | Verdict | Evidence and outcome |
| --- | --- | --- |
| Guidebook behind the work (three reviewers) | low | Confirmed; updated with the implementation commit |
| Guidebook start line cites 61aab75 | low | Confirmed; the start is 201a278. Patched |
| Sprint status and spec status differ | low | Synced to review with the implementation commit |
| Phase cites only entry (d), which reads "proposed" | low | (rrr) locked it. Patched |
| Rationale labels one engineering default only | false | It opens with "All values are provisional" and cites an entry for each value, which holds its status; same wording as Focus |
| Rationale does not name Roberts et al. | false | The cited entry (m) names the study |
| Equal layer levels not in the recipe | false | No gain member is set, and entry (rrr) logs the level difference for Learn |
| Entry (uuu) lacks the measured results | low | Patched |
| Entry (uuu) lacks the CI estimate | low | Patched |
| `starter-recipes.md` lacks the Learn spacing | false | Entry (ww) holds 149 Hz per ear; Known risks lists only the starter at risk |
| Manifest compare test passes if every recipe is blamed | low | Confirmed. Patched |
| Starter list repeated in `test_golden_render.py` | low | A forgotten starter still fails `test_golden_check.py` and `test_starters.py`; the fix moves a table. Rejected |
| `window_s` comment unclear | low | Patched |
| C++ determinism test passes without `learn.json` | low | `test_starters.py` fails on a missing recipe; the fix adds a guard. Rejected |
| `test_determinism.cpp` named in the tests task but unchanged | false | The task was to check it; Implementation Notes say it reaches Learn by itself |

## Design Notes

Scratch trial on the dev PC, 2026-12-23, not in the repo. Results: stored gain -35.65 dB; both rates pass every report check with loudness on: window -36.00 and whole session -36.51 LUFS-I, true peak -29.6 dBTP, limiter idle; minimum spacing 149 Hz in both ears; final sample zero.
Not run on the trial: the full-length click scan, the reference match, and coupling timing.

## Verification

**Commands:**
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl` -- expected: build and ctest pass
- `uv run pytest -n 4` -- expected: pass
- `uv run pytest tests/python/test_starters.py --scan-tier full -k test_full_length` -- expected: pass
- `uv run python tools/check_wording.py` -- expected: clean, with new files added to git first
