# Listening checklist

One pass through this list per render, one result file per render. You need no signal background: every item is a question about the sound, in plain words. Write down what you hear, not how it affects you.

Spec: `_bmad-output/specs/spec-6-2-listening-checklist/`. Signal spec: `docs/signal-spec.md`, Golden records. Design log 2026-11-01 (v) and 2026-12-22 (ooo).

## Setup

- **Reaper** plays each render at full length. Set the project sample rate to the render's rate, so that Reaper does not convert it.
- **RX** spectral view checks any suspected click: a click shows as a thin vertical line at its time.
- **Headphones** for the full 48 kHz listen.
- **Earbuds** for the carrier audibility item and for the 44.1 kHz spot check.
- Set the playback volume once, at a normal level, and leave it there for the whole render. Start low: a starter can begin in silence and build up.

## Coverage

- **48 kHz render:** listen to it in full, on headphones. Then answer the carrier audibility item on earbuds.
- **44.1 kHz render:** a spot check on earbuds of every entry in its transition list: the opening, the opening end, every loop seam, every gain ramp or fade start and end, and the ending.
- Each spot check plays from 10 s before to 10 s after the transition-list entry, clipped to the render (threshold row `spot-check-window`). Entries at the same time share one spot check.

## Transition list and layers

Run this from the repo root before you listen. `RECIPE` is the recipe path:

```
uv run --locked python tools/transition_list.py RECIPE
```

It prints two tables:

- **Layers:** each layer named by carrier, modulation type, and rate, read from the recipe. You do not need it to answer the items. It lets a technical reader match a plain answer to a layer, and it shows which pulses are meant to be there.
- **Transitions:** every entry with its time in seconds, its frame at both rates, and its spot check start and end.

## Items

Answer every item with yes or no. Yes means you heard what the item asks about; no means you did not. Add a note and the time you heard it when that is useful.

### Clicks and seams

Listen for any click, pop, tick, or jump, above all at each entry in the transition list.

Is there a click, pop, tick, or jump anywhere, or a transition that does not pass smoothly?

Listen in Reaper, then look at the time in RX spectral view.

### Roughness of the gamma AM

Listen for the fast pulse: a quick, steady flutter on one of the tones. Its rate is the gamma PAC layer's AM rate in the layer table (40 Hz in every starter). A render without that layer has no fast pulse: answer no and note "no gamma layer".

Does the fast pulse sound rough, buzzy, or grating?

Listen on headphones.

### Comfort over the full length

Listen for any sound that is fine at first but wears on the ear by the end of the session.

Does any part become tiring or unpleasant to keep listening to?

Listen on headphones, in the full 48 kHz listen. In a 44.1 kHz spot check, answer for the parts you heard.

### Carrier audibility on earbuds

Listen for each tone in the layer table, one at a time. A low tone is the easiest to lose.

Does any tone vanish on earbuds?

Listen on earbuds, at the volume you set.

### Loudness

Listen for the overall level, and for any sudden change in it.

Is the render too loud or too quiet at a normal playback volume, or does its level jump at any point?

Listen on headphones and on earbuds.

### One ear louder

Listen for the balance between left and right. Swap the two sides once, so that you do not mistake your own ears or the earbuds for the render. A binaural layer plays a slightly different pitch in each ear, and that is intended; a different loudness is not.

Is one ear louder than the other?

Listen on headphones and on earbuds.

### Unevenness over time

Listen for drift, wobble, swelling, or thinning over minutes. The pulses in the layer table and the ramps and fades in the transition list are intended.

Does the sound drift, wobble, swell, or thin out in a way those tables do not explain?

Listen in the full 48 kHz listen. In a 44.1 kHz spot check, answer for the parts you heard.

## Result file

1. Copy `docs/listening-results/TEMPLATE.md` to `docs/listening-results/<stem>-<rate>.md`. `<stem>` is the recipe file name without `.json`; `<rate>` is 44100 or 48000. Result files never go under `golden/`.
2. Fill in the fields: the recipe path from the repo root, the rate, the listener, the date, the equipment (headphones and earbuds used, playback software), and the coverage: `full`, or the time ranges heard, one per transition-list entry.
3. Fill in one answer per item, then the verdict: approve, or the items that failed.
4. Under proposed changes, "nothing needs changing" is a valid answer. Otherwise name the story that owns each change, and log it in `docs/design-log.md`.
5. Check that the file is whole:

   ```
   uv run --locked python tools/check_listening_result.py docs/listening-results/<stem>-<rate>.md
   ```

6. To sign off the render, put the file's path in the sign-off draft as `listening_result`, next to `stage`, `signer`, `date`, and `coverage`. `tools/golden_signoff.py` refuses a draft without it, or whose result file is missing or not whole, and writes the link into the record. The golden check in CI then fails if the link is ever removed.
