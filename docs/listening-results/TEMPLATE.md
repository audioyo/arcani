# Listening result

<!-- `tools/golden_signoff.py --new-result` makes docs/listening-results/<stem>-<rate>.md from this file. How to: docs/listening-checklist.md, Result file. Keep every field line and every table row, each once. -->

- recipe:
- rate:
- wav sha256:
- listener:
- date:
- equipment:
- coverage:

<!-- recipe, rate, and wav sha256 are filled in by the tool: leave them alone. listener: your name; the v0.1 gate accepts a provisional sign-off only when this is exactly Audio. date: the day you finished this render, YYYY-MM-DD. equipment: headphones and earbuds used, playback software, and whether RX was used (it is needed only for a suspected click). coverage: full, or at 44.1 kHz the heard time ranges in seconds as a JSON list, one per transition-list entry (entries at the same time share one range), such as [[0, 10], [290, 310]]. During a session, write down the ranges heard so far. -->

## Answers

Yes means you heard what the item asks about. No means you did not. The time heard (in seconds) is optional, and so is the note, except on a yes: to approve the render anyway, the note must say why the yes is acceptable. Do not write a | in a note.

| Item | Answer | Note | Time |
| --- | --- | --- | --- |
| Clicks and seams | | | |
| Roughness of the gamma AM | | | |
| Comfort over the full length | | | |
| Carrier audibility on earbuds | | | |
| Loudness | | | |
| One ear louder | | | |
| Unevenness over time | | | |

## Verdict

- verdict:
- proposed changes:

<!-- verdict: approve, or the items that failed. proposed changes: "nothing needs changing" is valid; otherwise name the story that owns each change and its design log entry. -->
