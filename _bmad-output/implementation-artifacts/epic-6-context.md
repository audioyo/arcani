# Epic 6 Context: Four starters you have heard and signed

<!-- Compiled from planning artifacts. Edit freely. Regenerate with compile-epic-context if planning docs change. -->

## Goal

Focus, Learn, Relax, and Sleep render as recipes that pass every Epic 1 to 5 check at both sample rates on all four AD-9 platforms, and each carries Audio's provisional sign-off bound to the exact bytes heard. Golden records make any change to an approved sound fail CI, and nothing becomes golden without Audio's ears. A gate report then states, from CI evidence, whether v0.1 is done. This epic closes v0.1; full sign-off by a second listener follows in Phase 1.

## Stories

- Story 6.1: Golden records and Git LFS
- Story 6.2: Listening checklist
- Story 6.3: Focus starter
- Story 6.4: Learn starter
- Story 6.5: Relax starter
- Story 6.6: Sleep starter
- Story 6.7: Provisional sign-off session and v0.1 gate report

## Requirements & Constraints

- **Sign-off record:** stage (`provisional` or `full`), signer, date, SHA-256 of the file heard, coverage (`full`, or the time ranges of a spot check), and the determinism key at sign-off. The sign-off tool computes the hash itself, never accepts a supplied one, and runs on the dev PC only. No CI path writes a golden or a record.
- **CI golden check:** each manifest entry's render SHA-256 must equal its record's hash; a mismatch or missing golden fails. Both stages pass. A stored file that no longer matches its record is reported unsigned and fails, whatever its stage. A determinism key change with identical bytes (such as an engine version bump) keeps the sign-off.
- **Pending entries:** from Story 6.3 on, a starter with a recipe is rendered and hash-compared on all four platforms while it waits, so a platform difference shows before Audio listens. A starter awaiting sign-off reports pending, not failed, until Story 6.7 is `done` in `sprint-status.yaml`; after that a pending entry fails.
- **Tolerance-mode platforms:** a platform in -100 dBFS tolerance mode compares starter renders sample by sample with the same-run Windows x64 render instead of the golden hash. Only exact-mode platforms check the golden hash.
- **Listening coverage (design log (v)):** each starter heard in full at 48 kHz; the 44.1 kHz copy spot-checked at every entry in its transition list (opening, every loop seam, every gain ramp or fade start and end, the ending). The sign-off tool refuses a 44.1 kHz record whose ranges miss any entry, and shows what is already heard when a session resumes.
- **Checklist:** clicks and seams, roughness of the 40 Hz gamma AM, comfort over the full session length, carrier audibility on earbuds, loudness, one ear louder than the other, unevenness over time. It asks about the sound only and is followable by a listener with no signal background. Setup: Reaper at full length, RX spectral view, earbuds and headphones; one result file per render, linked from its sign-off record.
- **Each starter:** compiles in `final` mode with its stored gain, passes the validator (including spacing) and the AD-5 zero-level check from the first sample, passes every Epic 1 to 5 assertion at 44.1 and 48 kHz (looping starters judged to max run time: Focus 45 min, Learn 20 min), matches across the AD-9 matrix and against the reference, targets -36 LUFS-I, and is listed in the golden manifest as awaiting sign-off. Its rationale cites the design log entry for every value, and its describe-the-sound note matches `docs/listening-modes.md`. Both pass the wording check.
- **Quick earbud listen (design log (sss)):** as each starter lands (6.3 to 6.6), Audio plays 3 minutes of its 48 kHz render at full level on earbuds: Focus and Learn 5:00 to 8:00, Relax 10:00 to 13:00, Sleep 0:00 to 3:00, which covers its 60 s fade-in and then full level (design log (www)). The note goes in the story's spec. It is a quick check, never a sign-off or a result file.
- **Starter values** are fixed in `starter-recipes.md`; read them there. Every starter ends in a master fade to silence: Focus, Relax, and Sleep over the last 5 min, Learn over the last 2 min (design log (eee), decision 9, and (rrr)). Only Sleep has a binaural layer, and no starter runs gamma and binaural together. Sleep ends in a master fade to silence with an exactly zero final sample and no more than 45 min of output. Relax measures coupling timing on the pre-gain theta and gamma taps during its level ramps.
- **Failures by ear:** log in the design log, fix in the story that owns the cause, re-render, and listen again. A changed default or threshold gets its own entry. A starter that fails a rule is resolved through the signal spec, never by weakening the rule.
- **Gate report:** every assertion for four starters at two rates, with pass or fail on the platform that ran it (Windows x64 at least), equal render hashes on the other platforms (design log (qqq)), render speed from the dev PC, the eight sign-off records, and the S0.5 review outcomes for AD-4, AD-5, AD-9, AD-19, AD-20 and the Stack (fails if any is pending).
- **Process:** tests first from the acceptance criteria as a tests-only commit by a fresh-context QA agent; every must-fail case is doctored in the harness, never in a stored golden or in `engine/`; never weaken a threshold.

## Technical Decisions

- **Golden storage (AD-15, Audio 2026-12-15):** `golden/` is tracked in Git LFS, but only the four 48 kHz goldens are stored there. Each 44.1 kHz render is bound by the hash in its record alone, and Audio keeps that WAV in a local backup. The epic text's figure of about 4.6 GB for eight renders is superseded: 48 kHz only is about 2.3 GiB, and the largest file is about 0.78 GB.
- **LFS quota traps (GitHub Free, public repo: 10 GiB storage, 10 GiB/month bandwidth, 2 GB per file):** storage keeps every replaced version, so about three full re-records fit. Outside clones spend Audio's bandwidth, so `.lfsconfig` excludes `golden/**` from fetch, and Audio pulls with `--include`. The repo setting "Include Git LFS objects in archives" stays off. CI never fetches LFS (smudge off, no `lfs: true` checkout). A 48 kHz golden's hash is read from its LFS pointer oid.
- **Golden lookup is by recipe and rate**, with the determinism key held in the record. A key-named path would turn a re-key into a missing golden and break carry-over.
- **Describe-the-sound fields** (when to use, evidence strength) arrive with the Focus story and are tagged hash-excluded, so editing them changes neither the recipe hash nor the loudness hash.
- **Stored loudness gain** is written on the dev PC only (`--store-gain`), never in CI.
- **CI cost:** billed minutes stay 0 (public repo, hosted runners). Estimate each story's CI growth from the measured ratios: pytest on CI about 4 to 5 times the 4-worker dev PC time, long renders about 0.5 times. Each starter's full-length renders at both rates add roughly 0.6 to 1.3 min per exact-mode platform, about 4.2 min for all four. Any paid need gets a cost estimate first.
- **No engine output byte or hash pin changes** in 6.1 or 6.2. No real golden WAV or sign-off lands before 6.7.

## Cross-Story Dependencies

- 6.1 must land before the starters, which list themselves in its manifest as pending. 6.2's checklist and transition list tool must land before 6.7, which consumes both.
- 6.3 to 6.6 consume Epics 1 to 5 in full: every assertion, the whole-render click, dropout, and NaN scans, analytic drift, sharded full-tier renders, stored gain, and the four-platform hash check. Starters join the fast sweep, the full sweep, and the drift check automatically.
- 6.1 picks up two deferred items: reword the signal-spec Drift passage to "a rate's phase error, judged against 1 ms at its center rate", with one worked vector for a tiny nonzero center beat rate (Epic 5 retro F11, closes deferred-work B6), and record the CI ratio estimate (Epic 5 retro action 2). It is also the natural owner for enforcing the narrowed tolerance-entry condition (design log (ee)) in `tools/hash_compare.py`.
- Epic 4 retro item 2 (every starter rendered in `final` mode under the limiter-idle and true-peak checks) is closed since Story 6.6: `test_full_length_*` in `tests/python/test_starters.py`.
- 6.7 closes v0.1 only when every assertion passes, every hash matches, and all eight renders carry Audio's provisional sign-off.
