---
title: 'Story 6.2: Listening checklist'
type: 'feature'
created: '2026-12-22'
status: 'done'
baseline_commit: 'e26cfef6999068c302ab485783eda34d799bc513'
route: 'dispatch'
review_loop_iteration: 0
context:
  - '{project-root}/_bmad-output/specs/spec-6-2-listening-checklist/SPEC.md'
  - '{project-root}/_bmad-output/specs/spec-6-2-listening-checklist/listening-checklist.md'
  - '{project-root}/_bmad-output/implementation-artifacts/epic-6-context.md'
  - '{project-root}/CLAUDE.md'
---

<frozen-after-approval reason="human-owned intent - do not modify unless human renegotiates">

## Intent

**Problem:** Story 6.7 needs Audio to sign eight renders against one checklist, with a result file per render and a list of every transition a 44.1 kHz spot check must cover. None of these exist; 185 committed tests (8c0f782) fail for them.

**Approach:** Build what the spec kernel (first two `context` files, CAP-1 to CAP-7) defines and the tests pin: a transition list tool, the checklist, a result template with a structure checker, the `spot-check-window` threshold row, and the `listening_result` link in sign-off drafts and records.

**Decision (Audio, 2026-12-22):** the golden check fails any record without `listening_result`. The only exemption is the self-test directory `tests/data/golden-selftest/` of the checkout the tool lives in, matched by exact path; `--repo-root` does not move it, and a copy elsewhere is not exempt. A link that is present is checked for form everywhere.

## Boundaries & Constraints

**Always:**
- The kernel and the test docstrings are the contract. A test changes only for a decision or test defect recorded here, by a fresh-context QA agent, as a tests-only commit.
- Layer names and values come from the recipe, and the window from its row; none is hard-coded.
- Tools use the standard library only. Docs and tools pass `tools/check_wording.py`.

**Never:**
- Change engine output, a hash pin, `arcani-render` behavior, the self-test records, or an existing threshold.
- Add a real result file, sign-off, or starter.
- Build 6.7's work: refusing 44.1 kHz ranges that miss an entry, and the resume view.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| List | learn fixture | the 12 expected entries, seams equal to the report's at both rates | N/A |
| Ties | entries at 0, 300, 1200 s | all kept, in the pinned order | N/A |
| Ramp end frame | fractional start and duration | `n0 + L`, each converted on its own | N/A |
| Bad recipe | missing, not JSON, wrong type, body 0 | nothing on stdout | exit 1, one `transition_list: ` line |
| Blank result | template with recipe and rate filled in | checker and sign-off accept | N/A |
| Broken result | field or item missing or doubled, wrong render | checker exit 1, sign-off refuses | names file and field or item |
| Draft link | absent, misplaced, other render, no file | refused, nothing written | names `listening_result` or the file |
| Record without link | in the self-test folder / anywhere else | pass / golden check fails | names the record and `listening_result` |
| Usage error | bad options, no file | nothing listed or checked | exit 2 |

</frozen-after-approval>

## Code Map

- `tests/python/test_transition_list.py`, `test_listening_result.py`, `test_listening_checklist_6_2.py`, `listening_common.py`: contracts in the docstrings. Fixture: `tests/fixtures/transition_list/transition-list-learn.json`.
- `tools/golden_check.py`: `RECORD_KEYS` :73, `draft_problems` :135, `record_problems` :164 (missing and extra keys), `compare_signed` :508, `stem_of` :93, `RATES`. Reuse them.
- `tools/golden_signoff.py`: `DRAFT_KEYS`, `RECORD_ORDER`, `load_draft`, `signoff`, docstring, `--record` help. Import the checker's function; do not copy it.
- `tests/tables/thresholds.tsv`: tab-separated, columns id, value, unit, spec_row, source, pending. `tools/check_table_log.py` needs the row id in backticks on an added `docs/design-log.md` line.
- `docs/design-log.md`: newest entry first; next id 2026-12-22 (ooo); Current state table, row "Golden listening coverage".
- `docs/signal-spec.md` :5838 Golden records: Record table and Sign-off tool paragraph. Seconds-to-samples rule :44. Loop and Gain ramps for frames.
- Recipe fields: `carrier_hz`, `rate_hz`, `rate_cycle`, `shape`, `am_depth_percent`, `coupling` (`uncoupled`, `smooth_swell`, `bursts`), `coupling_phase_deg`; binaural `carrier_left_hz`, `beat_rate_hz`, `beat_rate_cycle`. Burst width is range row `burst-width`.
- `docs/timeline-guidebook.html` :723 story data, :778 `UPDATE_LOG`; its note "no separate implementation spec file" is superseded by this file.

## Tasks & Acceptance

**Execution:**
- [x] `tests/python/` -- a fresh-context QA agent makes these changes as a tests-only commit, first:
  - `test_golden_check.py`: `test_record_without_listening_result_passes` becomes a must-fail; add the exemption by path, with a copy under a temp `--repo-root` that fails; update the docstring (:33-37).
  - `golden_common.py` :52-55 and `test_golden_render.py` :106-107: comments that say a record without the link passes. In `test_golden_render.py` :262-267, the copied self-test must fail with the missing-record line, not only the missing link.
  - `test_listening_checklist_6_2.py` :205 (defect): the greedy `.*` with `re.S` always leaves the captured body empty, so no checklist can pass. Use `[^\n]*` for both.
  - `test_golden_signoff.py` :345-357: give the doctored recipe its own result file and link, and assert the message names exit code 4, so the case still tests the failed render.
- [x] `tests/tables/thresholds.tsv`, `docs/design-log.md` -- add row `spot-check-window` (10, s; `spec_row` and `pending` empty; source starts "Design log 2026-12-22 (ooo): decided by Audio 2026-12-19") and entry (ooo), which also logs the required link -- the tools and tests read it.
- [x] `docs/signal-spec.md`, `golden/README.md` -- `listening_result` in the Record table, the missing-key rule with its exemption (:5872), the Sign-off tool paragraph (draft keys :5900 and :5903, refusals, what it writes :5908), the Self-test entry (:5910), and the README's record field list -- spec before code.
- [x] `tools/transition_list.py` -- the list as JSON and a table, plus a table naming each layer by carrier, modulation type, and rate -- CAP-6, CAP-7. It parses the threshold TSV itself (the tests reject any import outside the standard library). The layer table never prints a ramp source path, which the tests count.
- [x] `docs/listening-results/TEMPLATE.md`, `tools/check_listening_result.py` -- template and checker with an importable problems function -- CAP-4.
- [x] `docs/listening-checklist.md` -- seven items, setup, coverage, result file steps, and the command that prints the layer table -- CAP-1 to CAP-3.
- [x] `tools/golden_check.py`, `tools/golden_signoff.py` -- validate, require, and write the link -- CAP-5.
  - `record_problems` requires the link by default; only `compare_signed` turns that off, when `entry.golden_dir` equals the exempt path built from the module's `REPO_ROOT`.
  - Sign-off refuses in this order: CI, draft keys and other values, stored gain, link and result file, dirty tree, render, heard WAV.
  - Imports run one way: sign-off to the result checker and `golden_check`; `golden_check` imports neither.
- [x] `docs/timeline-guidebook.html`, `sprint-status.yaml` -- steps, criteria, status and `UPDATE_LOG` after each section commit -- CLAUDE.md Workflow.

**Acceptance Criteria:**
- Given the full pytest suite and ctest on the dev PC, when run, then all pass, with no test changed beyond the first task and no hash pin changed.
- Given the learn fixture, when the tool runs without `--json`, then every entry of the `--json` list has one table line, and the layer table names each layer once.

## Implementation Notes

- **First task done (a1c5489, fresh QA agent, tests only):** 188 cases red, 196 green over the six story test files.
- `golden_check.py` may import only `hash_compare.py` from `tools/`: a test copies just those two files into a temp checkout. Tests also depend on the existing messages `missing: ... no record <path>` and `arcani-render exit code N`.
- **Test gaps from review pass 1 (VG1 to VG4, BH4), a test defect under the Always rule:** a fresh-context QA agent adds the tests, tests only: the Layers table, the seconds and spot check columns, the four untested rejections, the layer name text, and stored record links that resolve.
- **Review pass 1 closed:** tests bf480af, checklist text 22c0086. Full pytest 5165 passed, 346 skipped (344 full-tier scans, 2 NDK); ctest 4 of 4.

## Spec Change Log

## Review Triage Log

Review pass 1 (2026-12-22): blind hunter (BH), edge-case hunter (EC), verification gap (VG).

| # | Finding | Verdict | Evidence | Route |
| --- | --- | --- | --- | --- |
| BH1 | A result file is not bound to the WAV it describes | low | The record holds the SHA-256; stale notes need a re-render plus a reused file. The approved field list has no hash | patch (checklist: start a fresh file for every new listen) |
| BH2 / EC8 | One result path for both sign-off stages | medium | `result_path` has no stage, and the record path has none either, so a full sign-off replaces both; no doc says so | patch (checklist: replaced, git keeps the earlier notes) |
| BH3 | Sign-off accepts a file whose verdict rejects the render | medium | Reproduced: `verdict: REJECT` is whole. Free text is the approved design, but no step says to sign only on approve | patch (checklist) |
| BH4 / VG-o1 | A link to a file never committed passes CI, and checklist step 6 overstates the protection | medium | Form-only check and untracked files allowed, both by design; no step says to commit the file | patch (checklist step; repo test that stored links resolve) |
| BH5 | The checklist does not say how to make the WAV | medium | Sign-off needs the bytes of a `--mode final` render; the word final is absent, so a full listen can be wasted | patch (checklist) |
| BH6 / EC7 | Draft and result file can disagree on listener, date, coverage | medium | Only recipe and rate are compared; blank files must pass, so the operator is the check | patch (checklist: use the same values) |
| BH7 | Coverage wording conflicts for entries at the same time | medium | Coverage says they share one spot check; step 2 and the template ask one range per entry; 6.7 reads these ranges | patch (checklist, template) |
| BH8 | Transition kinds are not explained to a plain listener | medium | `ramp_start`, `opening_end` and JSON Pointers have no key; Reaper shows minutes by default | patch (checklist key, ruler in seconds) |
| BH9 | Layer table omits a non-sine gamma carrier wave | low | The engine rejects every non-sine carrier in v0.1 (run: "non-sine carrier not modeled"), so no render has one | reject |
| BH10 | Binaural row names only the left carrier | low | Left carrier and beat rate define the right one; the names the recipe holds are printed | reject |
| BH11 / EC5 | Fields inside an HTML comment count | low | Real, but needs a deliberate multi-line comment around a field; fix adds parsing | reject |
| BH12 | A backslash recipe path gives a misleading message | low | Reproduced; likely on this PC, and a direct wording fix | patch (template and checklist say `/` separators) |
| BH13 | Playback setup omits device rate, gain, effects | low | Any of them can cause a false yes; direct text | patch (checklist) |
| BH14 | Compound questions make a bare yes ambiguous | low | Loudness and Clicks and seams each ask several things; notes stay optional (approved) | patch (checklist: say which in the note) |
| BH15 | Entry (ooo) and the coverage row differ in status | false | The row's status belongs to entry (v), which (ooo) amends without locking | reject |
| BH16 | Guidebook lags commit 7cdf300 | false | Open task of this spec, done with the records commit | reject |
| EC1 | Opening plus body past the session is listed | low | `arcani-render` rejects that recipe with a named rule, so no render exists to check; fix adds a guard | reject |
| EC2 | A ramp end can round one frame past the ending | low | The engine rejects it (rule 10); no render exists; fix adds a guard | reject |
| EC3 | A huge length_s hangs the tool | low | Needs a mistyped recipe the engine rejects; fix adds a limit | reject |
| EC4 | Non-cp1252 text crashes the table on Windows | low | Loud, and no recipe path or name has such text | reject |
| EC6 | A `- rate:` bullet under proposed changes fails the file | low | Loud and names the field; fix adds section parsing | reject |
| VG1 | The Layers table can be empty with all tests green | medium | Mutation run by the reviewer: 38 of 38 passed | patch (test) |
| VG2 | Seconds and spot check columns are unchecked | medium | Same evidence | patch (test) |
| VG3 | Four rejection paths have no test | medium | Same evidence | patch (test) |
| VG4 | Coupling, envelope, depth, and cycle text is unchecked | medium | Same evidence | patch (test) |

## Verification

**Commands:**
- `uv run --locked pytest -n auto` -- expected: all pass, including the 188 now red.
- `powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl` -- expected: build and ctest green.
- `uv run --locked python tools/check_row_coverage.py` (only after the full pytest and ctest runs, which write its input) and `uv run --locked python tools/check_table_log.py --base main` -- expected: exit 0.
- `uv run --locked python tools/check_wording.py`, after `git add` of new files (it scans tracked files only) -- expected: clean.
