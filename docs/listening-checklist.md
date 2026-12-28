# Listening checklist

One pass through this list per render, one result file per render. You need no signal background: every item is a question about the sound, in plain words. Write down what you hear, not how it affects you.

Two jobs, which can be two people. The **listener** needs the WAV, the printed transition list, and the result file the operator started, and follows Setup, Coverage, Items, and Result file steps 2 to 4. The **operator** has the repo and does everything else: the render, the transition list, the checks, the sign-off, and the commit.

Spec: `_bmad-output/specs/spec-6-2-listening-checklist/`. Signal spec: `docs/signal-spec.md`, Golden records. Design log 2026-11-01 (v), 2026-12-22 (ooo), and 2026-12-27 (xxx).

## Make the render

Sign-off accepts only a WAV that is byte-identical to a final-mode render, so listen to exactly that file. Run these from the repo root, after a build. `RECIPE` is the recipe path, `<stem>` is the recipe file name without `.json`, and `<rate>` is 48000 or 44100.

1. The recipe needs its stored gain first (`loudness_gain_db`). If it has none, store it, then commit the recipe:

   ```
   build/windows-clang-cl/cli/arcani-render RECIPE --store-gain
   ```

2. Render in final mode, at the rate you will listen to:

   ```
   build/windows-clang-cl/cli/arcani-render RECIPE --out build/<stem>-<rate>.wav --rate <rate> --mode final
   ```

Keep the WAV unchanged until sign-off. Do not listen to a `--preview` or measure-mode render, or to a file exported from Reaper.

## Setup

- **Reaper** plays each render at full length. Set the project sample rate and the audio device to the render's rate, so that nothing converts it. Use no effects, leave every fader at 0 dB, and turn system sound enhancements off.
- **RX** spectral view is needed only for a suspected click, and the equipment field says whether it was used: a click shows as a thin vertical line at its time. A line at the very start or end of a render that starts or stops at full level is expected, unless you also hear a click there.
- **Headphones** for the full 48 kHz listen.
- **Earbuds** for the short second pass at 48 kHz and for the 44.1 kHz spot check.
- Set the playback volume to a normal level on a part that plays at full level, after the last fade-in in the transition list, then go back to the start and leave the volume there for the whole render. Do not turn it up during a quiet start: a starter can begin in silence and build up. When you change between headphones and earbuds, set it again the same way.

## Coverage

- **48 kHz render:** listen to it in full, on headphones, for every item but carrier audibility. Then replay a few minutes on earbuds, for three items: carrier audibility, loudness, and one ear louder. Pick a part after the last fade-in and before any fade-out in the transition list, so that every tone is at full level.
- **44.1 kHz render:** a spot check on earbuds, for every item, of every entry in its transition list: the opening, the opening end, every loop seam, every gain ramp or fade start and end, and the ending.
- Each spot check plays from 10 s before to 10 s after the transition-list entry, clipped to the render (threshold row `spot-check-window`).
- Write down one time range per transition-list entry. Entries at the same time share one range.

## Transition list and layers

Run this from the repo root before you listen. `RECIPE` is the recipe path:

```
uv run --locked python tools/transition_list.py RECIPE
```

It prints two tables:

- **Layers:** each layer named by carrier, modulation type, and rate, read from the recipe. It shows which tones and pulses are meant to be there; the key below puts it in plain words.
- **Transitions:** every entry with its time in seconds, its frame at both rates, and its spot check start and end. Set Reaper's ruler to seconds, so that its times match.

Words in the layer table:

- `carrier`: a steady tone you can hear. A higher number of Hz is a higher pitch.
- `AM at`: how many times a second that tone gets louder and quieter. 2 to 6 Hz is a slow pulse you can count; 40 Hz is a fast flutter.
- `smooth swell` or `bursts`: the fast flutter comes and goes with the slow pulse, gradually or in short bursts. That is intended.
- `binaural beat rate`: each ear gets a slightly different pitch, and the two together can seem to beat slowly.
- `envelope`, `coupling phase`, and `depth`: detail for a technical reader. You do not need these.

The kinds of transition:

- `opening`: the sound starts.
- `opening_end`: the opening is over and the part that repeats starts.
- `seam`: the repeating part ends and starts again.
- `ramp_start`: a layer, or the whole sound, starts to get louder or quieter.
- `ramp_end`: that change is complete, and the level holds.
- `ending`: the sound stops.

## Items

Answer every item with yes or no. Yes means you heard what the item asks about; no means you did not. Add a note and the time you heard it when that is useful; a yes needs a note if you approve the render.

### Clicks and seams

Listen for any click, pop, tick, or jump, above all at each entry in the transition list.

Is there a click, pop, tick, or jump anywhere, or a transition that does not pass smoothly? If yes, say in the note which one, and give the time.

Listen in Reaper. If you suspect a click, look at its time in RX spectral view.

### Roughness of the gamma AM

Listen for the fast pulse: a quick, steady flutter on one of the tones. Its rate is the gamma PAC layer's AM rate in the layer table (40 Hz in every starter). A render without that layer has no fast pulse: answer no and note "no gamma layer".

Does the fast pulse sound rough, buzzy, or grating?

Listen on headphones in the full 48 kHz listen, and on earbuds in a 44.1 kHz spot check.

### Comfort over the full length

Listen for any sound that is fine at first but wears on the ear by the end of the session.

Does any part become tiring or unpleasant to keep listening to?

Listen on headphones, in the full 48 kHz listen. In a 44.1 kHz spot check, answer on earbuds for the parts you heard.

### Carrier audibility on earbuds

Listen for each tone in the layer table, one at a time. A low tone is the easiest to lose.

Does any tone vanish on earbuds?

Listen on earbuds, at the volume you set.

### Loudness

Listen for the overall level, and for any sudden change in it.

Is the render too loud or too quiet at a normal playback volume, or does its level jump at any point? If yes, say in the note which one: too loud, too quiet, or a jump and its time.

At 48 kHz, listen on headphones and in the earbuds pass; if they differ, answer yes and say in the note which one. In a 44.1 kHz spot check, listen on earbuds.

### One ear louder

Listen for the balance between left and right. Swap the two sides once, so that you do not mistake your own ears or the earbuds for the render. A binaural layer plays a slightly different pitch in each ear, and that is intended; a different loudness is not.

Is one ear louder than the other?

At 48 kHz, listen on headphones and in the earbuds pass; if they differ, answer yes and say in the note which one. In a 44.1 kHz spot check, listen on earbuds.

### Unevenness over time

Listen for drift, wobble, swelling, or thinning over minutes. The pulses in the layer table and the ramps and fades in the transition list are intended.

Does the sound drift, wobble, swell, or thin out in a way those tables do not explain?

Listen on headphones, in the full 48 kHz listen. In a 44.1 kHz spot check, answer on earbuds for the parts you heard.

## Result file

Every new listen, for a changed render or by a second listener, starts from a fresh file that replaces the old one. Git history keeps the earlier notes.

1. **Start the file** (operator), once the WAV is rendered:

   ```
   uv run --locked python tools/golden_signoff.py --new-result --recipe RECIPE --rate <rate> --heard build/<stem>-<rate>.wav
   ```

   It writes `docs/listening-results/<stem>-<rate>.md` from `docs/listening-results/TEMPLATE.md`, with the recipe, the rate, and `wav sha256`, the hash of the WAV, filled in. The WAV must have the name shown, for that recipe and rate, so that you do not listen to the wrong one. The hash ties the notes to those bytes, so leave the three lines alone. It refuses when the file is there with notes that are not committed. Result files never go under `golden/`.
2. **Fill in the fields:** the listener (the v0.1 gate accepts a provisional sign-off only when this is exactly `Audio`), the date you finished this render, the equipment (headphones and earbuds used, playback software, and whether RX was used), and the coverage: `full`, or the time ranges heard in seconds as a JSON list, one per transition-list entry (entries at the same time share one range), such as `[[0, 10], [290, 310]]`. During a session, write down the ranges heard so far.
3. **Answer every item** with yes or no, with times in seconds as in the transition list, then give the verdict: approve, or the items that failed. To approve a render with a yes, say in that item's note why it is acceptable; the gate report lists each one. Do not write a `|` in a note.
4. **Proposed changes:** "nothing needs changing" is a valid answer. Otherwise name the story that owns each change, and log it in `docs/design-log.md`.
5. **See what is left**, at any time, such as after a break (operator):

   ```
   uv run --locked python tools/golden_signoff.py --status
   ```

   For each render it prints a state, what was heard, what remains, and which items are unanswered. It changes nothing. `ready to sign` means the sign-off tool will accept the file; `needs a new listen` means the WAV in `build/` is not the one the notes or the record are about. To check the structure of one file alone:

   ```
   uv run --locked python tools/check_listening_result.py docs/listening-results/<stem>-<rate>.md
   ```

6. **Write the sign-off draft** as a JSON file outside `golden/`, such as `build/<stem>-<rate>-draft.json`:

   ```
   {"stage": "provisional", "signer": "Audio", "date": "YYYY-MM-DD", "coverage": "full",
    "listening_result": "docs/listening-results/<stem>-<rate>.md"}
   ```

   `stage` is `provisional` or `full` (a second listener). `signer`, `date`, and `coverage` are the listener, date, and coverage of the result file; the tool refuses a difference. For a provisional sign-off, listener and signer must both be exactly `Audio`, or the v0.1 gate report says NOT DONE; for `full`, they are the second listener's name. At 48 kHz only `"full"` is accepted.
7. **Sign:**

   ```
   uv run --locked python tools/golden_signoff.py --recipe RECIPE --rate <rate> --heard build/<stem>-<rate>.wav --record build/<stem>-<rate>-draft.json
   ```

   It refuses, naming the cause, unless every field is filled in, every item is answered, every yes has a note, the verdict is approve, the heard ranges at 44.1 kHz cover every entry of the transition list, and the result file is about the very WAV you pass. It writes the link (`listening_result`) and the hash of the result file (`listening_result_sha256`) into the record. At 48 kHz it also copies the WAV to `golden/wav/`.
8. At 44.1 kHz, copy the signed WAV to your local backup. The repo keeps only its hash, and `build/` is not kept.
9. Once both rates are signed, change the starter's entry in `golden/manifest.json` from pending to signed, with exactly the keys `name`, `recipe`, `rates`, and `mode`. The tool never edits the manifest.
10. Commit the result files, the records, the 48 kHz WAV in `golden/wav/`, and the manifest together. CI fails a record whose result file is missing or was changed after sign-off.

**Changing signed notes.** A wording fix needs only step 7 again, since the record holds the hash of the file. A changed answer, coverage, or verdict needs a new listen of the parts concerned.

**A render that fails by ear.** Commit the result file with its verdict and log the failure in `docs/design-log.md`. The fix goes on its own branch under the story that owns the cause, and is merged first. Then render again: only a render whose bytes changed is heard again.

If the starter was already signed, withdraw it in the same commit as the rejecting file, and before you run `--new-result`. All of it goes together, because CI fails a record or a stored WAV without a signed entry, and an old record hides the state of the new listen:

- set its entry in `golden/manifest.json` back to pending, as it was before it was signed;
- delete the records of both rates, `golden/records/<stem>-44100.json` and `golden/records/<stem>-48000.json`;
- delete the stored WAV, `golden/wav/<stem>-48000.wav`.

After the fix, a rate whose new render has the SHA-256 in its old record does not need a new listen. Restore its record, and at 48 kHz its stored WAV, from git history, in the commit that signs the starter again. `<commit>` is the last commit before the withdrawal; leave out the WAV at 44.1 kHz:

```
git restore --source=<commit> -- golden/records/<stem>-48000.json golden/wav/<stem>-48000.wav
```
