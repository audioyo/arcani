---
title: 'Story 6.3: Focus starter'
type: 'feature'
created: '2026-12-23'
status: 'done'
baseline_commit: '99b03ace5629e24d6c6ef49273e802c0ccf5868c'
route: 'dispatch'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/implementation-artifacts/epic-6-context.md'
  - '{project-root}/_bmad-output/specs/spec-arcani-v0-1/starter-recipes.md'
  - '{project-root}/CLAUDE.md'
---

<frozen-after-approval reason="human-owned intent - do not modify unless human renegotiates">

## Intent

**Problem:** No starter recipe exists. Recipes have no describe-the-sound fields, and CI skips a starter that waits for sign-off, so a platform difference would first show after Audio has listened.

**Approach:** Add `recipes/focus.json` with its stored gain and two describe-the-sound fields, one starter test file that 6.4 to 6.6 reuse, and a four-platform hash comparison of pending starters. Audio then plays 5:00 to 8:00 of the 48 kHz render on earbuds.

## Boundaries & Constraints

**Always:**
- Signal values are those of `starter-recipes.md`: 450 Hz theta reference carrier, sine AM at 6 Hz, 75 percent; 250 Hz gamma PAC carrier, AM at 40 Hz, 50 ms bursts at 0 degrees, 100 percent; no binaural layer; 45 min; -36 LUFS-I.
- Both level changes are master ramps: silence to full over 0 to 300 s, full to silence over 2400 to 2700 s. Loop: opening 300 s, body 600 s, so three seams (15, 25, 35 min) to spot-check.
- New top-level text fields `when_to_use` and `evidence_strength`, after `rationale`: optional in the schema (fixtures stay valid), tagged hash-excluded, required of every starter by test. `schema_version` stays 1.0.
- The gain is stored on the dev PC with `--store-gain`.
- Tests first, by a fresh-context QA agent, as a tests-only commit.

**Never:**
- Change an engine sample, hash pin, existing recipe hash, or threshold value.
- Add a sign-off record, golden WAV, or result file. Focus stays pending.
- Use the earbud listen as a sign-off.
- Build Learn, Relax, or Sleep.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Pending, no recipe | `{name, status, story}` and no `recipes/<name>.json` | nothing rendered, reports pending | N/A |
| Pending, recipe | also `recipe`, `rates`, `mode` | rendered on each platform; equal hashes pass, still reported pending | N/A |
| Recipe not listed | `recipes/<name>.json` exists, entry has no `recipe` | manifest fails | names entry and file |
| Partial keys | `recipe` without `rates` or `mode` | manifest fails | names the entry |
| Platform differs | one hash unlike windows-x64 | compare fails | names recipe, rate, platform |
| Tolerance mode | pair listed in `ci/hash_tolerance.json` | sample comparison replaces the hash | fails at or above -100 dBFS |
| Render missing or failed | no row, or non-zero exit | compare fails | names platform and exit code |
| Text edited | either new field changed or removed | recipe and loudness hashes unchanged | N/A |
| Text wrong type | a number | schema and engine both reject | rule `type`, names the field |

</frozen-after-approval>

## Code Map

- `recipes/recipe.schema.json`, `engine/src/recipe/field_table.cpp`: field lists kept in step by `tests/cpp/test_recipe.cpp` and `test_recipe_schema.py` (`FIELDS`); `HASH_EXCLUDED` in `test_recipe_hash.py`. `strip_hash_excluded` (`recipe.cpp:382`) and `tools/recipe_hash.py` read the tags; no change expected.
- `recipes/fixtures/valid/gain-end-fade-loop.json`, `starter-focus-layers.json`: closest recipes. Do not edit.
- `tools/golden_check.py`: `PENDING_KEYS`, `Entry`, `entry_problems`, `load_manifests` (orphans count signed entries only), `render_one`, `cmd_render`, `cmd_compare`. Reuse the tolerance branch of `compare_signed`. All WAVs stay in one temp folder and each is hashed in one read (about 780 MB): hash in chunks and delete each when done.
- `test_golden_check.py` :287, :359 and `test_golden_render.py` :179, :189 pin the old pending keys and "renders nothing".
- `tests/assertions/`: every measuring tool exists; add none. `test_render_scan.py` and the drift tests find `recipes/focus.json` by themselves.
- `.github/workflows/full.yml` :1784: `scan-full-windows-x64` (10.0 of 20 min) has room for the full-length starter test. `ci/wall_time_budget.json`; `test_ci_workflows.py` holds timeout at twice the budget.

## Tasks & Acceptance

**Execution:**
- [x] `tests/python/test_starters.py` (new), the schema, hash, golden, and CI workflow tests, `tests/cpp/test_recipe.cpp` -- failing tests first, tests only -- a table row per starter so 6.4 to 6.6 add rows
- [x] `recipes/recipe.schema.json`, `engine/src/recipe/field_table.cpp`, `recipes/README.md` -- the two fields
- [x] `recipes/focus.json` -- recipe, then `--store-gain`
- [x] `tools/golden_check.py`, `golden/manifest.json`, `docs/signal-spec.md` (Golden records) -- pending renders and the matrix above
- [x] `.github/workflows/full.yml`, `ci/wall_time_budget.json`, `docs/ci-setup.md` -- full-length starter test in the scan job; android-arm64 5 to 10 min (four starters reach about 4.5 of 5); fast windows-x64 45 to 50 (38.1 of 45 at worst, before this story)
- [x] `docs/design-log.md`, `starter-recipes.md` -- loop times, master ramps, fields, stored gain, budgets
- [x] Audio: earbud listen, 5:00 to 8:00 at 48 kHz, noted below

**Acceptance Criteria:**
- Given `recipes/focus.json`, when compiled in final mode, then the validator passes with 118 Hz minimum spacing, and the zero-level check passes from the first sample.
- Given windows in the ramp-in, body, a seam, the fade, and the end at both rates, when measured, then coupling timing, carrier and rate accuracy, AM depth, gain ramps, limiter idle, block-size determinism, and reference match pass; both channels are identical (no binaural layer to isolate).
- Given a full-length final render at each rate, when measured, then every report assertion passes with loudness on, and the final sample is exactly zero.
- Given the recipe text, when read, then each value's design log entry is cited and exists, the two fields equal `docs/listening-modes.md`, and the wording check passes.
- Given a full CI run, when `hash-compare` runs, then Focus matches on all four platforms at both rates and reports pending.
- Given the earbud listen, when a problem is heard, then it is logged and fixed or given an owner before the story closes.

## Implementation Notes

- **Tests (25680b8, fresh-context QA agent, tests only):** `evidence_strength` is held to the `starter-recipes.md` note, and the `listening-modes.md` cell must end with it, since that cell also lists the studies. The gamma AM depth is read from the 250 Hz carrier's 40 Hz side lines (row `spectrum-level`), because 50 ms burst edges are too wide-band for the envelope tool. Block-size determinism of every starter is in `tests/cpp/test_determinism.cpp`.
- **Recipe:** stored gain -36.37 dB, as in the trial; loop times and master ramps logged in design log 2026-12-23 (ttt).
- **`tools/golden_check.py`:** signed and pending entries share the row lookup and the tolerance comparison. WAVs are hashed in 1 MiB chunks and deleted one by one.
- **Earbud listen (Audio, reported 2026-12-23; a quick check, not a sign-off):** asked for 5:00 to 8:00 of the 48 kHz render (SHA-256 `9d3c7a95aa4c8dd9...`, the file all four CI platforms make). Both tones clear? "Clear". One ear louder? "Not really, mixed". Clicks, roughness, or anything bothersome? None. No problem to log.

## Spec Change Log

## Review Triage Log

Review 1, 2026-12-23: blind, edge case, and verification gap reviewers; 24 notes, 21 distinct.

| Finding | Verdict | Evidence and outcome |
| --- | --- | --- |
| Full windows-x64 estimate over 85 percent | medium | 39.9 + 3.8 = 43.7 of 50. Patched: 55 min, logged |
| Pending entry can list another recipe (two reviewers) | medium | `entry_problems` returned before the file check. Patched with a test |
| Recipe file with no manifest entry | low | `test_starters.py` catches it in every pytest job. Signal spec reworded to say so |
| Bad reference hash blames healthy platforms (two reviewers) | low | Confirmed in `compare_pending`. Patched with a test |
| Unreadable sprint status untested | low | Test added |
| Tolerance compare of 45 min files may be too slow | maybe-false | Medium if true; no tolerance entry exists. Deferred, in the ledger |
| `golden_check.py` docstring lacks the new verdict | low | Patched |
| "equal renders" printed after a tolerance pass | low | Now "renders agree" |
| `wav.unlink()` failure loses the manifest (two reviewers) | low | Not shown to happen and it fails loudly; the fix adds a guard. Rejected |
| No window at the fade start, nor at two seams | low | 2400 s window added; the later seams are covered by the full-length scan, and seams change no sample |
| Starter step skipped when the sweep fails | low | The job is red either way and a rerun shows both. Rejected |
| `ci-setup.md` rows contradict | low | Patched |
| Status labels differ for the loop | low | Now engineering default in both |
| Records behind the work | low | Updated with the commits, as for each story |
| CI could drop `--golden-dir golden` unnoticed | medium | Pre-verified gap. Tests added |
| Pending render without a determinism key passes | medium | Signed entries fail it and the signal spec says pending ones do too. Patched with a test |
| WAV size in a test docstring | low | Fixed |
| Entry name differs from the file only in case | low | `test_starters.py` and the manifest test pin the lowercase names. Rejected |
| Two entries with one file stem | low | Fails loudly at `mkdir`; no such pair exists. Rejected |
| `np.max` of an empty array in a test helper | low | Fixed |
| `evidence_strength` is not the whole listening-modes cell | false | The cell also lists studies; the strength text is equal, as Implementation Notes say |

## Design Notes

Scratch trial on the dev PC, 2026-12-23, not in the repo: stored gain -36.37 dB; at 48 kHz window -36.00 and whole session -36.29 LUFS-I, true peak -30.4 dBTP, limiter idle; full-length scans clean at both rates (worst click -112.8 dBFS); final sample zero. Each full render took about 26 s.

Master ramps, not layer ramps: one schedule moves both layers together, so their balance never changes. A 600 s body keeps seams few for a one-person listening session; oscillators never reset, so seams change no sample.

## Verification

**Commands:**
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl` -- expected: build and ctest pass
- `uv run pytest` -- expected: pass
- `uv run pytest tests/python/test_starters.py --scan-tier full` -- expected: pass
- `uv run python tools/check_wording.py` -- expected: clean
