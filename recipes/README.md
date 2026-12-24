# recipes

Session recipes. One JSON recipe fully defines a session. This folder holds the v0.1 starter recipes, the schema, and the shared test fixtures. `focus.json` (Story 6.3), `learn.json` (Story 6.4), and `relax.json` (Story 6.5) are the first three starters; Sleep follows in Story 6.6.

## Schema

`recipe.schema.json` (JSON Schema draft 2020-12) holds structure and types only. Locked ranges live in `tests/tables/ranges.tsv` and are checked by the engine at compile, after parse and in both modes (Story 1.3), never in the schema. Every object rejects unknown properties.

## Locked ranges at compile

Each numeric field names its range row in the engine field table (`engine/src/recipe/field_table.cpp`); the engine keeps its own copy of those rows (`engine/src/validate/validate.cpp`), and a test proves the copy equals `ranges.tsv`.

| Field | Range row | Range |
| --- | --- | --- |
| `length_s` | `session-length` | 0 to 28800 s (8 h), inclusive |
| `loudness_target_lufs` | `loudness-tones` | -36 LUFS-I exactly |
| `loudness_gain_db` (when present) | `loudness-gain` | -60 to 0 dB, inclusive |
| `theta_reference.carrier_hz` | `theta-carrier` | 100 to 500 Hz, inclusive |
| `theta_reference.rate_hz` | `theta-rate` | 1 to 6 Hz, inclusive |
| `theta_reference.am_depth_percent` | `theta-depth` | 0 to 100 percent, inclusive |
| `theta_reference.rate_cycle.period_s` | `rate-cycle-period` | exactly 60 s |
| `theta_reference.rate_cycle.start_phase_deg` | `rate-cycle-start-phase` | 0 to 360 degrees, inclusive (360 is the same point as 0) |
| `gamma_pac.carrier_hz` | `gamma-carrier` | 200 to 500 Hz, inclusive |
| `gamma_pac.rate_hz` | `gamma-rate` | 30 to 60 Hz, inclusive |
| `gamma_pac.am_depth_percent` | `coupling-depth` | 0 to 100 percent, inclusive |
| `gamma_pac.coupling_phase_deg` | `coupling-phase` | 0 to 360 degrees, inclusive (360 is the same point as 0) |
| `gamma_pac.rate_cycle.period_s` | `rate-cycle-period` | exactly 60 s |
| `gamma_pac.rate_cycle.start_phase_deg` | `rate-cycle-start-phase` | 0 to 360 degrees, inclusive (360 is the same point as 0) |
| `binaural.carrier_left_hz` | `binaural-carrier` | 0 Hz up to, not including, 1000 Hz |
| `binaural.beat_rate_hz` | `beat-rate` | 0 Hz up to, not including, 30 Hz |
| right carrier (`carrier_left_hz + beat_rate_hz`, derived) | `binaural-carrier-right` | 0 Hz up to, not including, 1030 Hz; reported on `binaural.beat_rate_hz` |
| `binaural.beat_rate_cycle.period_s` | `rate-cycle-period` | exactly 60 s |
| `binaural.beat_rate_cycle.start_phase_deg` | `rate-cycle-start-phase` | 0 to 360 degrees, inclusive (360 is the same point as 0) |
| `loop.max_run_time_min` with `loop.mode` `focus` | `max-run-time-focus` | exactly 45 min |
| `loop.max_run_time_min` with `loop.mode` `learn` | `max-run-time-learn` | exactly 20 min |

`seed` is bounded by the schema. `loudness_gain_db` is written by `arcani-render --store-gain`, not authored; when present it is checked against `loudness-gain` in both modes, right after `loudness_target_lufs` (Story 4.2). A range fault is rule `range.min` or `range.max`, with the value and a limit that names the bound and the row, for example `>= 100 Hz (row theta-carrier)`. Absent layers are not checked. After the ranges, the carrier rule (threshold row `carrier-rule`) checks `theta_reference.carrier_hz` against 4 times `theta_reference.rate_hz` (rule `carrier_rule`; every in-range pair passes), and `theta_reference.shape` `custom` is rejected with rule `shape not modeled in the signal spec`, limit `sine, smoothed_on_off, sawtooth, reverse_saw`. Any other shape text is a schema fault (rule `enum`). Then the carrier rule checks `gamma_pac.carrier_hz` against 4 times `gamma_pac.rate_hz` (rule `carrier_rule`; not every in-range pair passes: a 60 Hz rate needs at least 240 Hz), and `gamma_pac.carrier_wave` `triangle` or `softened_square` is rejected with rule `non-sine carrier not modeled`, limit `sine`. Any other carrier wave or coupling text is a schema fault (rule `enum`). Then the coupling rules (docs/signal-spec.md, Coupling and Bursts): `smooth_swell` or `bursts` with gamma depth above 0 and no theta reference, or theta depth 0, is rejected on `/gamma_pac/coupling` (value the coupling) with rule `coupled gamma needs a theta reference with AM depth`; `smooth_swell` or `bursts` without `coupling_phase_deg` is rule `coupled gamma needs a coupling phase` (limit `present with coupling smooth_swell` or `present with coupling bursts`); `uncoupled` with `coupling_phase_deg` is rule `coupling phase needs coupled gamma`.

A theta or gamma rate cycle (Story 2.6, docs/signal-spec.md, Rate curve) is checked right after its layer's own fields, at its worst case, reported on `theta_reference.rate_cycle.swing_hz` or `gamma_pac.rate_cycle.swing_hz` with the derived value: `swing_hz` at least 0 (rule `range.min`, limit `>= 0 Hz`), then `rate_hz - swing_hz` and `rate_hz + swing_hz` against `theta-rate` or `gamma-rate`; then `period_s` and `start_phase_deg` against their rows. The carrier rule then judges that layer's carrier against `rate_hz + swing_hz`, the highest rate. Only the envelope rate follows a cycle, never a carrier.

A looping recipe (Story 2.7, docs/signal-spec.md, Loop) is checked after every range check above, in this order, first failure wins: `loop.max_run_time_min` against its mode's row (rule `range.min` or `range.max`, for example limit `<= 45 min (row max-run-time-focus)`); `length_s` equal to `max_run_time_min * 60`, since the session ends at the cap (rule `loop session ends at the max run time`, reported on `length_s`); `opening_s` at least 0 and `body_s` above 0 (rule `range.min`); `opening_s`, then `body_s`, a whole number of samples at 44.1 and 48 kHz, which is a multiple of 0.25 s (rule `loop time not whole samples`); with any rate cycle, `body_s` a whole multiple of each cycle's `period_s`, so every pass carries the same schedule (rule `loop body not whole rate cycles`, the limit naming the period's path); and `opening_s + body_s` at most `length_s` (rule `loop opening and body exceed the session`). The opening plays once, then the body repeats; every phase keeps running on the one engine clock, so a looping recipe renders the same samples as the same recipe without `loop`, and the output stops at the cap; an end fade is a master gain ramp that ends there (Story 4.4).

Gain schedules (Story 4.4, docs/signal-spec.md, Gain ramps): `theta_reference`, `gamma_pac`, and `binaural` may end with a `gain` member, and the top-level `master` object holds one more, applied after the loudness gain. A `gain` is `initial` plus optional `ramps`, each with `start_s`, `duration_s`, and `to`; gains are linear, 0 to 1 (`layer-gain`, rule `range.min` or `range.max`), at most 8 ramps per schedule (`gain-ramp-count`). Then, for a looping recipe, every ramp ends at or before the opening end or starts at or after the end of the first body pass (rule `gain.loop_body`); after every other rule, each ramp lasts at least 10 ms (`gain-ramp-min`, rule `gain.ramp_min`), lies inside the session (rule `gain.outside_session`), and starts at or after the end of the ramp before it (rule `gain.overlap`); and coupled gamma with depth is rejected where the theta reference gain is 0 while the gamma gain is not (rule `coupling.theta_silent`). Every ramp is a raised cosine and holds its end value exactly; an absent `gain` is 1.0 on every sample.

A beat rate cycle (docs/signal-spec.md, Rate curve) is checked at its worst case, all reported on `binaural.beat_rate_cycle.swing_hz` with the derived value: `swing_hz` at least 0 (rule `range.min`, limit `>= 0 Hz`), `beat_rate_hz - swing_hz` and `beat_rate_hz + swing_hz` against `beat-rate`, and `(carrier_left_hz + beat_rate_hz) + swing_hz` against `binaural-carrier-right`; then `period_s` and `start_phase_deg` against their rows. Last, `binaural.waveform` `triangle` is rejected with rule `non-sine binaural not modeled`, limit `sine`; any other waveform text is a schema fault (rule `enum`).

| Field | Type | Required | Tag |
| --- | --- | --- | --- |
| `schema_version` | string, `MAJOR.MINOR`, major 1 | yes | none |
| `engine_version` | string, `X.Y.Z` | yes | none |
| `seed` | integer, 0 to 2^53 - 1 | yes | none |
| `author` | string | yes | hash-excluded |
| `date` | string, `YYYY-MM-DD` | yes | hash-excluded |
| `rationale` | string | yes | hash-excluded |
| `when_to_use` | string: when to play the session (`docs/listening-modes.md`; Story 6.3) | no; every starter has it | hash-excluded |
| `evidence_strength` | string: how strong the evidence behind the sound is (`docs/listening-modes.md`; Story 6.3) | no; every starter has it | hash-excluded |
| `length_s` | number, seconds | yes | loudness-relevant |
| `loudness_target_lufs` | number, LUFS | yes | loudness-relevant |
| `loudness_gain_db` | number, dB | no | hash-excluded |
| `loudness_hash` | string, 64 lowercase hex digits | no | hash-excluded |
| `theta_reference` | object | no | loudness-relevant |
| `theta_reference.carrier_hz` | number, Hz | yes, in its layer | loudness-relevant |
| `theta_reference.rate_hz` | number, Hz | yes, in its layer | loudness-relevant |
| `theta_reference.am_depth_percent` | number, percent | yes, in its layer | loudness-relevant |
| `theta_reference.shape` | string, one of `sine`, `smoothed_on_off`, `sawtooth`, `reverse_saw`, `custom` | yes, in its layer | loudness-relevant |
| `theta_reference.rate_cycle` | object: the theta rate is `rate_hz + swing_hz * sin(2 pi t / period_s + start_phase_deg)`; members `swing_hz`, `period_s`, `start_phase_deg`, each required in it, as for `binaural.beat_rate_cycle` | no | loudness-relevant |
| `gamma_pac` | object | no | loudness-relevant |
| `gamma_pac.carrier_hz` | number, Hz | yes, in its layer | loudness-relevant |
| `gamma_pac.rate_hz` | number, Hz | yes, in its layer | loudness-relevant |
| `gamma_pac.am_depth_percent` | number, percent | yes, in its layer | loudness-relevant |
| `gamma_pac.carrier_wave` | string, one of `sine`, `triangle`, `softened_square` | yes, in its layer | loudness-relevant |
| `gamma_pac.coupling` | string, `uncoupled`, `smooth_swell`, or `bursts` | yes, in its layer | loudness-relevant |
| `gamma_pac.coupling_phase_deg` | number, degrees | with `smooth_swell` or `bursts` only (compile rule) | loudness-relevant |
| `gamma_pac.rate_cycle` | object: the gamma rate is `rate_hz + swing_hz * sin(2 pi t / period_s + start_phase_deg)`; members as for `theta_reference.rate_cycle` | no | loudness-relevant |
| `binaural` | object | no | loudness-relevant |
| `binaural.carrier_left_hz` | number, Hz | yes, in its layer | loudness-relevant |
| `binaural.beat_rate_hz` | number, Hz; with a cycle, its center | yes, in its layer | loudness-relevant |
| `binaural.beat_rate_cycle` | object: the beat rate is `beat_rate_hz + swing_hz * sin(2 pi t / period_s + start_phase_deg)` | no | loudness-relevant |
| `binaural.beat_rate_cycle.swing_hz` | number, Hz | yes, in its object | loudness-relevant |
| `binaural.beat_rate_cycle.period_s` | number, seconds | yes, in its object | loudness-relevant |
| `binaural.beat_rate_cycle.start_phase_deg` | number, degrees (0 at the center rising, 270 at the minimum) | yes, in its object | loudness-relevant |
| `binaural.waveform` | string, `sine` or `triangle`; absent means `sine` | no | loudness-relevant |
| `loop` | object: a looping session, an opening played once, then a body repeated until the session ends at the max run time (Story 2.7) | no | loudness-relevant |
| `loop.mode` | string, `focus` or `learn`: picks the max run time row | yes, in its object | loudness-relevant |
| `loop.opening_s` | number, seconds | yes, in its object | loudness-relevant |
| `loop.body_s` | number, seconds | yes, in its object | loudness-relevant |
| `loop.max_run_time_min` | number, minutes | yes, in its object | loudness-relevant |

`date` is checked for shape only (`YYYY-MM-DD`, month 01 to 12, day 01 to 31), not for whether the date exists: `2026-02-31` passes.

Names are `snake_case`, with a unit suffix (`_hz`, `_deg`, `_db`, `_lufs`, `_s`, `_min`, `_percent`) on every quantity. Layers are fixed top-level keys, never an array.

## Tags

Each property carries one `x-arcani-tag`:

- `hash-excluded`: left out of the recipe hash (metadata and the stored loudness result).
- `loudness-relevant`: changes the rendered loudness.
- `none`: neither.

## Versioning

Every recipe declares `schema_version` (`MAJOR.MINOR`) and `engine_version` (`X.Y.Z`). The supported schema major is 1; the engine rejects any other major with rule `schema_version.major`, and the schema pattern rejects it too. Both versions are part of the recipe hash.

## Recipe hash

Parse strictly (RFC 8259 plus I-JSON: no comments, trailing commas, duplicate keys, NaN, or lone surrogates), remove every `hash-excluded` field, write the rest as RFC 8785 canonical JSON, SHA-256 the UTF-8 bytes, and write lowercase hex. The engine (`engine/src/recipe/`) and `tools/recipe_hash.py` compute it independently:

```
uv run python tools/recipe_hash.py RECIPE.json
uv run python tools/recipe_hash.py --write-vectors   # refresh tests/data/recipe_hash_vectors.json
```

## Loudness hash

The loudness hash (Story 4.2, `docs/signal-spec.md`, Loudness gain) names the content a stored gain was measured for. Parse strictly, keep only the top-level members tagged `loudness-relevant` that are present (`length_s`, `loudness_target_lufs`, `theta_reference`, `gamma_pac`, `binaural`, `loop`), write that object as RFC 8785 canonical JSON, SHA-256 the UTF-8 bytes, and write lowercase hex. `schema_version`, `engine_version`, `seed`, and every `hash-excluded` member are left out, so editing the metadata, the seed, or the versions keeps a stored gain valid. It is not the recipe hash, and the recipe hash is unchanged by it. The engine computes it at compile; `tools/recipe_hash.py` computes it independently.

## Stored gain

`arcani-render RECIPE --store-gain [--rate 44100|48000]` compiles the recipe in measure mode, renders only the loudness window (`docs/signal-spec.md`, Loudness, Window), measures it, and writes `loudness_gain_db` and `loudness_hash` into the file:

- The gain is `target - L` rounded half away from zero to 0.01 dB and written with exactly two decimals (for example `-35.27`). A gain outside `loudness-gain` (a recipe that would need a boost, or a silent window) is refused with rule `range.min` or `range.max` on `/loudness_gain_db`, and nothing is written. A non-looping recipe whose steady part (the longest stretch with no gain ramp) is shorter than 60 s is refused with rule `loudness_window_rule`.
- Only the two members change. A member that exists keeps its key and whitespace and gets a new value; a missing one is inserted right after `loudness_target_lufs`, with that member's leading whitespace. The new bytes must compile in `final` mode before the file is replaced (a temp file, then a rename). Storing twice writes the same bytes.
- It uses `--rate` alone; `--out`, `--report`, `--preview`, `--mode`, and `--loudness` are usage errors with it.

`final` mode then requires both members (rule `final.required`), and a stored `loudness_hash` that differs from the recipe's loudness hash is rejected with rule `final.loudness_hash` (value the stored hash, limit `=` and the computed hash). In `final` mode the engine multiplies the master chain by the stored gain; `measure` mode uses 1.0. `--mode final --loudness` adds the report assertions `loudness` (window within 1 LU of the target) and `loudness_whole` (whole render at most 1 LU above it). Only the dev PC stores gains: CI never writes one, and a CI step fails when a run leaves any file under `recipes/` changed or added.

## Fixtures

`fixtures/valid/` and `fixtures/invalid/` are shared by the Python and C++ tests; the folder is the expected schema verdict. `valid/` means schema-valid: a valid fixture can still be out of a locked range and rejected at compile (`both-layers-loudness-target-changed.json`, -36.5 LUFS-I, is one; so are the gamma fixtures rejected by the carrier rule and the non-sine carrier rule, and `swell-no-theta.json`, `swell-theta-depth-0.json`, `swell-no-coupling-phase.json`, `uncoupled-with-coupling-phase.json`, `bursts-no-theta.json`, and `bursts-no-coupling-phase.json`, rejected by the coupling rules, and `binaural-waveform-triangle.json`, `binaural-cycle-below-0.json`, and `binaural-cycle-above-30.json`, rejected by the waveform rule and the beat rate cycle worst case, and `theta-cycle-below-1.json`, `theta-cycle-above-6.json`, `gamma-cycle-below-30.json`, `gamma-cycle-above-60.json`, and `gamma-cycle-carrier-rule.json`, rejected by the theta and gamma rate cycle worst case and the carrier rule at the highest rate, and the twelve `loop-*.json` fixtures other than `loop-swell-theta-cycle.json`, `loop-bursts-theta-cycle.json`, and `loop-focus-no-cycle.json`, each rejected by one loop rule, docs/signal-spec.md, Vectors: loop compile cases, and `spacing-binaural-250-256-gamma-260.json`, rejected by the spacing rule in the right ear, docs/signal-spec.md, Spacing). `fixtures/invalid-expected.json` names the expected error for each invalid fixture. Fixture values are placeholders, not starter defaults, apart from the four Story 3.2 starter layer fixtures (`starter-focus-layers.json`, `starter-learn-layers.json`, `starter-relax-layers.json`, `starter-sleep-layers.json`): the layer configurations of the starters in `_bmad-output/specs/spec-arcani-v0-1/starter-recipes.md` (design log 2026-10-27 (m), (n)), with no ramps, fades, or level fields. They are not the Epic 6 starter recipes; Story 3.3 renders its previews from them. The five `gain-*.json` fixtures (Story 4.4, docs/signal-spec.md, Gain ramps, Fixtures) exercise the gain schedules; `gain-theta-silent.json` is rejected by rule `coupling.theta_silent`, and `gain-layer-ramp-10min-stored.json` is `gain-layer-ramp-10min.json` with its gain stored on the dev PC. `theta-cycle-sine-stored.json` (Story 4.2) is `theta-cycle-sine.json` with a gain stored by `arcani-render --store-gain` on the dev PC; CI renders it as committed in final mode and never re-stores it (design log 2026-11-25 (ccc)). The two Story 3.3 checklist fixtures, `preview-gamma-250-am-60-swell.json` and `preview-gamma-250-am-60-bursts.json` (a 450 Hz carrier amplitude-modulated by the sine envelope at 6 Hz, 75 percent depth, beside a 250 Hz sine carrier amplitude-modulated at 60 Hz, 100 percent depth, as a smooth swell or as 50 ms bursts at the 0 degree coupling phase, 180 s), join them in the listening preview set (docs/signal-spec.md, Preview).
