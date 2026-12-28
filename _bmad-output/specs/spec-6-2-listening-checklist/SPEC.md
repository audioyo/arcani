---
id: SPEC-6-2-listening-checklist
companions:
  - listening-checklist.md
  - ../spec-6-1-golden-records-and-git-lfs/golden-records.md
  - ../spec-arcani-v0-1/glossary.md
  - ../spec-arcani-v0-1/starter-recipes.md
sources: []
---

> **Canonical contract.** This SPEC and the files in `companions:` are the complete, preservation-validated contract for what to build, test, and validate. Source documents are for traceability only.

# Story 6.2: Listening checklist

## Why

Mandate. v0.1 closes on Audio's provisional sign-off of eight renders (design log (q)), and the second-listener sign-off later comes from alpha testers with no signal background. Without one checklist, each sign-off checks different things, and a 44.1 kHz spot check can miss a seam or ramp, since Audio requires every loop and transition be heard (design log (v)). Story 6.7 consumes the checklist, the result files, and the transition list.

## Capabilities

- **CAP-1** Checklist content
  - **intent:** `docs/listening-checklist.md` covers clicks and seams, roughness of the gamma AM (40 Hz in every starter), comfort over the full session length, carrier audibility on earbuds, loudness, one ear louder than the other, and unevenness over time.
  - **success:** A test finds each of the seven items in the checklist, and the S0.4 wording check passes on it.
- **CAP-2** Plain words for any listener
  - **intent:** Each item is a question about the sound only, answerable by a listener with no signal background.
  - **success:** No item asks about feelings or outcomes; each states what to listen for and takes a yes or no answer with an optional note and time.
- **CAP-3** Setup and coverage
  - **intent:** The checklist names Reaper for full-length playback, RX spectral view for a suspected click, earbuds and headphones, and the coverage of design log (v).
  - **success:** The checklist states each tool; the full 48 kHz listen on headphones; earbuds for the carrier audibility item and the 44.1 kHz spot check; and a spot check window of 10 s before to 10 s after each transition-list entry (Audio, 2026-12-19).
- **CAP-4** Result file per render
  - **intent:** Following the checklist yields one result file per render with listener, date, equipment, coverage, an answer per item, and a verdict.
  - **success:** A template holds every field in `listening-checklist.md`, and a test fails a result file missing any field or item.
- **CAP-5** Record links the result
  - **intent:** A sign-off record links to its render's result file.
  - **success:** The sign-off tool writes `listening_result` into the record and refuses a draft without it or whose file does not exist; the golden record check requires the new field on every record except the self-test records (Audio, 2026-12-22). Since Story 6.7 it also refuses a result file that is incomplete, does not approve, or is about other bytes, and the record holds the file's SHA-256, which the golden check compares.
- **CAP-6** Transition list tool
  - **intent:** For a recipe, a tool lists the opening, the opening end, every loop seam, every gain ramp or fade start and end, and the ending, so a spot check can cover each.
  - **success:** Output carries each entry's kind, source path, seconds, and frame at 44100 and 48000 Hz, in time order, as JSON plus a readable table.
- **CAP-7** Transition list test
  - **intent:** The list is proved on a fixture with a ramp-in, a layer fade-in, three loop seams, and a fade to silence.
  - **success:** The tool's list equals the expected list in `listening-checklist.md`, and its seam frames equal the CLI report's `loop.seam_frames` at both rates.

## Constraints

- No engine output byte, hash pin, or `arcani-render` output changes.
- No real result file or sign-off lands in 6.2; Story 6.7 fills them.
- Result files live in `docs/listening-results/`, never under `golden/`, which only the sign-off tool writes.
- Each layer is named by carrier, modulation type, and rate read from the recipe (CLAUDE.md rules 2 and 5); the plain-word questions sit beside those names.
- Checklist and template pass the wording check: no term from `tools/wording/terms.tsv`, no outcome or feeling words, no em dashes.
- Tests first from these criteria as a tests-only commit (CLAUDE.md rule 6).
- CI growth near zero (one small pytest; the wording check already scans tracked files); billed minutes stay 0.

## Non-goals

- The sign-off tool's refusal of a 44.1 kHz record whose ranges miss a transition entry, and its resume view (delivered by Story 6.7: `tools/golden_signoff.py`, `--status`).
- Listening to or signing any starter (6.7); the starters themselves (6.3 to 6.6).
- Rate cycles as transition entries; they are heard in the full listen.
- The full (second listener) sign-off workflow and tester recruitment (Phase 1).

## Success signal

Audio runs the transition list tool on the fixture and gets every opening, join, seam, ramp, and ending time, matching the report's seams; a complete, approving result file linked from a sign-off draft is accepted by the tool, and a blank file, or the same draft without the link, is refused (a blank file signed until Story 6.7).

## Assumptions

- The opening is the render start (0 s); the join into the first body pass is its own entry, apart from seams 1 to M, as in the report.
- `listening_result` is a listener-supplied draft field; no record exists yet, so nothing migrates.
- The fixture's location and whether it joins render sweeps is the dev's call, costed against the CI budget.
