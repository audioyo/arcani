# Listening checklist, result file, and transition list

Sources: Story 6.2 AC (`_bmad-output/planning-artifacts/epics.md`), PRD FR-17, design log 2026-11-01 (v) and 2026-10-29 (q), the gamma rate entry's listening check (roughness peaks broadly at 20 to 50 Hz on carriers of a few hundred Hz), signal spec Loop and Gain ramps (rule 8), Story 3.3 checklist precedent (`listening-3-3-preview.md`).

## Checklist items (CAP-1, CAP-2)

Each item is a plain-word question about the sound, answered yes or no with an optional note and the time heard. No item asks about feelings, effects, or outcomes.

| Item | Listen for | Heard where |
| --- | --- | --- |
| Clicks and seams | any click, pop, tick, or jump; at every transition-list entry, does the sound pass through smoothly | Reaper by ear; RX spectral view for a vertical line at the time |
| Roughness of the gamma AM | does the fast pulse (40 Hz AM in every starter) sound rough, buzzy, or grating | headphones at 48 kHz; earbuds at 44.1 kHz |
| Comfort over the full length | does any part become tiring or unpleasant to keep listening to, by the end of the session | headphones, full 48 kHz listen |
| Carrier audibility on earbuds | can each tone be heard on earbuds, or does one (such as a low binaural carrier) vanish | earbuds |
| Loudness | is the level comfortable at a normal playback volume; does it jump at any point | at 48 kHz headphones, then the earbuds pass; earbuds at 44.1 kHz |
| One ear louder | is one ear louder than the other, where the recipe does not intend it | at 48 kHz headphones, then the earbuds pass; earbuds at 44.1 kHz |
| Unevenness over time | does the sound drift, wobble, swell, or thin out in a way the recipe does not describe | full listen |

Per render, the checklist shows a table naming each layer by carrier, modulation type, and rate (for example "250 Hz carrier, AM at 40 Hz, 50 ms bursts at coupling phase 0 degrees"), read from the recipe, so a technical reader can map a plain answer to a layer.

## Setup and coverage (CAP-3)

- Reaper plays each render at full length; RX spectral view checks a suspected click, and only that (Audio, 2026-12-27).
- Headphones for the full 48 kHz listen, then a few minutes on earbuds at full level for carrier audibility, loudness, and one ear louder; the 44.1 kHz spot check is all on earbuds (Audio, 2026-12-19, clarified 2026-12-22).
- Coverage per design log (v): the 48 kHz render in full; the 44.1 kHz render as a spot check of every entry in its transition list.
- Spot check window: 10 s before to 10 s after each entry, clipped to the render (Audio, 2026-12-19); threshold row `spot-check-window`. The sign-off tool checks heard ranges against these windows (Story 6.7).

## Result file (CAP-4, CAP-5)

One file per render at `docs/listening-results/<stem>-<rate>.md`, from `docs/listening-results/TEMPLATE.md`.

| Field | Content |
| --- | --- |
| recipe, rate | the render heard |
| wav sha256 | the SHA-256 of the WAV heard, written by `tools/golden_signoff.py --new-result` (Story 6.7) |
| listener, date | who, and the day that render's listen was finished |
| equipment | earbuds and headphones used, playback software, and whether RX was used |
| coverage | `full`, or the heard time ranges in seconds as a JSON list, one per transition-list entry, such as `[[0, 10], [290, 310]]` |
| answers | one per checklist item: yes or no, note, time; a yes needs a note to approve the render |
| verdict | approve, or the items that failed; "nothing needs changing" is valid |
| proposed changes | each routed to its owning story and logged in the design log |

The sign-off draft gains `listening_result`, the repo-relative path of this file. The sign-off tool refuses a draft without it or whose file does not exist. Record field order places it after `coverage`. The golden check fails a record without it, except in the self-test directory `tests/data/golden-selftest/` (Audio, 2026-12-22), so the 6.1 self-test records stay unchanged; a link that is present is checked for form everywhere. Since Story 6.7 the record also holds `listening_result_sha256`, the hash of the result file with line endings read as LF, and the sign-off tool refuses a file that is incomplete, does not approve, or whose `wav sha256` is not the heard WAV's.

## Transition list entries (CAP-6, CAP-7)

| Kind | Time | Source |
| --- | --- | --- |
| opening | 0 s | render start |
| opening end | `opening_s` (frame `O`) | `/loop/opening_s`; looping recipes only |
| seam k | `O + k * B` for k = 1 to M | Loop, Frames; equals report `loop.seam_frames` |
| ramp start, ramp end | `start_s`, `start_s + duration_s` | every ramp of `/theta_reference`, `/gamma_pac`, `/binaural`, `/master` `gain/ramps/<i>` |
| ending | `length_s` (frame `N`) | session end |

Output: entries in time order, each with kind, source path, seconds, and frame at 44100 and 48000 Hz, as JSON plus a readable table. Entries at the same time are all kept (an end fade ends at the ending). Rate cycles are not entries.

### Test fixture

Learn mode, 20 min cap (`length_s` 1200), opening 300 s, body 240 s: seams at 540, 780, 1020 s (M = 3). Both layers start silent: the theta reference ramps in 0 to 300 s and the gamma PAC layer fades in 60 to 240 s; the master fades to silence 900 to 1200 s. Placeholder values, not starter defaults. Expected list: opening 0, ramp starts and ends, opening end 300, seams 540, 780, 1020, master fade start 900, master fade end 1200, ending 1200.
