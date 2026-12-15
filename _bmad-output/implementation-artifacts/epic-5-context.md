# Epic 5 Context: Holds up for hours

<!-- Compiled from planning artifacts. Edit freely. Regenerate with compile-epic-context if planning docs change. -->

## Goal

Eight-hour renders stay on time at hour eight, and no render anywhere has a click, dropout, NaN, or infinite sample. There are two tiers. The fast tier runs on every change: drift is computed analytically from the integer phase increments, and clicks, dropouts, and invalid samples are checked on 60 s renders. The full tier runs on every pull request into main and nightly: real 8-hour renders and full-length starters at both sample rates, sharded across CI jobs so each job fits its wall-time budget. This makes the session-length range (up to 8 h) a proven limit rather than a declared one. It also makes the click check scan whole renders, not only known edges, before the Epic 6 starters and goldens rely on it.

## Stories

- Story 5.1: Whole-session 8-hour drift and full-tier sharding
- Story 5.2: Clicks, dropouts, NaN and infinite values

## Requirements & Constraints

- **Drift (row `drift-8h`, 1 ms):** at hour eight, theta reference phase error is under 1 ms, measured from the tap against the closed form. Every gamma envelope peak stays within 2 ms of its coupling phase, and every carrier and rate stays within 0.01 Hz of the schedule, including along rate curves. The 8-hour fixture has a theta reference on a rate curve, coupled gamma, and a binaural layer on a rate curve, and all of it passes the spacing rule.
- **Session length (range row `session-length`, 0 to 8 h inclusive, design log (u)):** exactly 8 h compiles. One sample longer is rejected with parameter, value, rule, and limit.
- **Must-fail drift:** a theta tap doctored in the harness to lose one sample per minute fails at hour eight and passes at minute one. One sample per hour would lose only 8 samples (about 0.17 ms at 48 kHz) by hour eight, under row `drift-8h`, so it could not fail; one per minute loses 480 samples (10 ms at 48 kHz, 10.9 ms at 44.1 kHz) by hour eight and 1 sample at minute one (Story 5.1 decision 8, Audio, 2026-12-02).
- **Fast-tier drift:** for every fixture and starter, drift at the full session length (or the max run time for a looping recipe) is computed analytically from the integer increments and is under 1 ms. Over T seconds the timing error at frequency f is `|f_q - f| * T / f`. At 0 Hz there is no drift.
- **Sharding:** the shards of an 8-hour render, made with seek and joined in order, are byte-identical to one continuous render. Every shard finishes within its wall-time budget. The full tier runs across the AD-9 matrix (Windows x64, Windows arm64, macOS arm64, Android NDK arm64), and any failure blocks merge.
- **Reference windows:** the Python reference seeks to windows at the start, hour four, and hour eight. Engine taps and output in each window match the reference below -100 dBFS.
- **Clicks (rows `click-level` -60 dBFS, `click-highpass` 8 kHz):** every render in both tiers is scanned end to end with no discontinuity above the limit. A must-fail render with a single-sample step fails.
- **Dropouts (row `dropout-length`, 1 ms):** the tool is first calibrated on Python-synthesized zero runs of known length. A run of exactly 1 ms passes and one sample longer fails, in any channel where the recipe sets a non-zero level. Stretches where the recipe's level schedule is zero (such as after a fade to silence) are exempt.
- **Invalid samples (row `invalid-samples`, 0):** any NaN or infinite value in the engine's pre-quantization float output or in any per-layer tap fails. Must-fail taps with one NaN and with one infinite value each fail.
- **Store step 8 end-to-end test (folded into 5.1 by Audio, Epic 4 retro action 1):** add a test-only hook so one real recipe exceeds the true-peak ceiling under `--store-gain`. Assert exit 1, the `rule=true_peak` line, unchanged recipe bytes, and no `RECIPE.partial`. Also add a case where the clamped output is under -1 dBTP but the limiter input is over it.
- **Process:** a fresh-context QA agent writes the failing tests first. Every assertion has a passing and a must-fail fixture, doctored in the harness and never in `engine/`. Every measurement tool is calibrated on closed-form Python signals before it judges an engine render. New engine fixtures join the four-platform hash check at 44.1 and 48 kHz. A new or changed threshold, range, or budget needs a design log entry. Never weaken a threshold.

## Technical Decisions

- **Seek is pure (AD-1):** seek to frame k sets every phase to `(phase[0] + k * inc) mod 2^64`, the same value continuous stepping reaches. Rate-curve cycle phases, envelope accumulators, and gain schedules depend only on k, so a shard can start anywhere. Sharding relies on this. Do not add state that seek cannot rebuild.
- **Bit-exact rules (AD-9):** 64-bit integer phase accumulators, the phase increment quantization and seconds-to-samples rules from the signal spec, engine-owned sine, `-ffp-contract=off`, no fast-math. Analytical drift uses these same increments.
- **Signal spec is the only formula source:** any new formula (drift computation, dropout exemption from the level schedule) goes into its section of `docs/signal-spec.md`, with worked vectors, before engine or reference implement it.
- **Tooling stays outside `engine/`:** the click, dropout, and invalid-sample tools and the shard join live in `cli/`, tools, or tests. `engine/` stays pure C++ standard library.
- **One render helper first (Epic 4 retro action 3):** before adding shard renders, extract a single block-render helper in `cli/main.cpp` (renderer, frame range, taps, per-block callback). That file already has four hand-written render loops, and the "meter the limiter input" rule is written out twice.
- **CI budgets:** they live in `ci/wall_time_budget.json`. Each job's timeout is twice its budget, and a job fails when it runs over. Hosted runners are free on this public repo, so the limit is job wall time, not cost (still run `tools/check_wall_time.py --estimate` after a change). Latest PR #27 times: full windows-arm64 32.9 of 40 min (82 percent), full windows-x64 33.2 of 45, fast windows-x64 33.9 of 45, full macos-arm64 18.3 of 35. Fast windows-x64 has varied by about 50 percent on near-identical code.
- **Sharding order (Epic 4 retro action 4):** start sharding with full windows-arm64. Size budgets for about 50 percent runner variance on fast windows-x64.
- **Nightly skip** (design log (aa)) stays as is: a nightly run skips only when main is unchanged since the last passing full run.

## Cross-Story Dependencies

- 5.1 and 5.2 can run in either order. Both add CI load, so 5.1's sharding sets the room 5.2's whole-render scans have in the full tier.
- **Tier placement to settle in the 5.1 spec:** an older ledger row (deferred-work, sharding) planned to run 8-hour renders on nightly and manual runs only. The 5.1 acceptance criteria say every pull request into main and nightly. The criteria win unless Audio changes them.
- 5.2's dropout exemption reads the level schedule from Story 4.4 (layer and master gain ramps, fades to silence ending in exact zeros). The click tool comes from Epic 2, which until now judged only seams and edges.
- Builds on the Story 0.1 CI tiers, budget table, and hash compare; the Story 0.2 analytical drift over one increment; the Epic 2 rate curves and loop; and the Epic 4 gains and stored gain.
- Epic 6 consumes both stories: each starter must pass every Epic 1 to 5 assertion at full length at both rates. A looping starter is judged to its max run time (Focus 45 min, Learn 20 min).
