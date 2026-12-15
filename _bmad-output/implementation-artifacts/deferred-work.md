# Deferred Work

- source_spec: none
  summary: (closed by Story 0.1 part 2, `spec-0-1-part-2-compile-flags-and-symbol-denylist.md`; Story 0.1 done in sprint status) Story 0.1 part 2, compile-flag check (`-ffp-contract=off` present, no fast-math, on every toolchain) and engine undefined-symbol denylist, each with its must-fail case.
  evidence: Split from Story 0.1 on 2026-11-02 at Audio's choice; independently shippable once the part 1 build exists.
- source_spec: none
  summary: (closed by Story 0.1 part 3, `spec-0-1-part-3-four-platform-ci-and-hash-compare.md`; the physical-phone probe moved to its own row below) Story 0.1 part 3, full four-platform CI matrix (Windows arm64, macOS arm64, Android NDK arm64 on the USB phone via the guarded self-hosted runner), hash compare tool with exact and tolerance modes, wall-time budget table with CI minutes estimate, and nightly skip when main is unchanged.
  evidence: Split from Story 0.1 on 2026-11-02 at Audio's choice; depends on part 1 but ships as its own reviewable change. Repo is public, so hosted runners cost nothing; the self-hosted PC runner must refuse fork pull requests.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-1-part-1-build-skeleton-and-fast-ci.md`
  summary: (closed by Story 0.1 part 2 for the AD-9 output flags: `CMakeLists.txt` sets `-ffp-contract=off` on both toolchains; reproducible-binary flags dropped by design log 2026-11-02 (z), see the row below) Part 2 must set the engine compile flags (`-ffp-contract=off`, no fast-math, warnings as errors, reproducible-binary flags such as `/Brepro` and `-ffile-prefix-map`) in CMake, not only check for them.
  evidence: Review finding 8; part 1 CMake sets only C++20 and Release, and AD-9 bit-exactness depends on these flags before any DSP code lands.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-1-part-1-build-skeleton-and-fast-ci.md`
  summary: Check that the CLAUDE.md Build, C++ tests, and Render commands name an existing preset and the real built binary path, not only that they are non-empty.
  evidence: Review finding 13; `test_repo_layout.py` checks text only, so the documented `build/windows-clang-cl/cli/arcani-render` path can go stale silently. Revisit when the real render command replaces the stub.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-1-part-1-build-skeleton-and-fast-ci.md`
  summary: (closed by Story 0.1 part 3) `tests/cmake/test_pin_check.py` needs a macOS preset or a skip on hosts other than Windows and Linux before part 3 runs pytest on macOS.
  evidence: Review finding 18. Closed: part 3 adds the `macos-appleclang` preset and the tests pick it on Darwin.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-1-part-1-build-skeleton-and-fast-ci.md`
  summary: Local ctest on the dev PC is blocked by Windows Smart App Control; C++ tests are verified on GitHub Actions until Audio turns it off (Win+R, `windowsdefender:`, App and browser control).
  evidence: Review finding 20; CodeIntegrity event 3077/3118 blocked `arcani_tests.exe` on 2026-11-02, while pytest passes locally and fast run 1 passed on both CI jobs.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-1-part-2-compile-flags-and-symbol-denylist.md`
  summary: Reproducible-binary flags (`/Brepro` on clang-cl, `-ffile-prefix-map` on clang) are not set; part 2 sets only the AD-9 output flags and warnings.
  evidence: Decided 2026-11-02 (Audio): no requirement asks for identical binaries, only identical output; design log 2026-11-02 (z). Revisit if a later story needs binary-level reproducibility.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-1-part-2-compile-flags-and-symbol-denylist.md`
  summary: (closed by Story 0.2) Scan `engine/` sources for floating-point pragmas (`#pragma clang fp`, `#pragma STDC FP_CONTRACT`, `#pragma float_control`, `#pragma fenv_access`) and fail, since they can re-enable contraction or reassociation while every compile flag looks clean.
  evidence: Review pass 1 finding 7 (part 2); the flag check reads only command lines. No engine source has such a pragma yet; add before or with Story 0.2's first DSP code. Closed: `tools/check_fp_pragmas.py` runs in both workflows, with clean and must-fail fixtures.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-1-part-2-compile-flags-and-symbol-denylist.md`
  summary: Add an environment and locale family to the engine symbol denylist (`getenv`, `setlocale`, `localeconv`, `std::locale` constructors, locale-dependent `strtod`), so host settings cannot change engine results.
  evidence: Review pass 1 finding 20 (part 2); not one of the five families in the part 2 intent. Natural home is Story 1.6, which extends the denylist with unseeded randomness.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-1-part-2-compile-flags-and-symbol-denylist.md`
  summary: (closed: flag check part by Story 1.4, `tools/check_compile_flags.py` applies every rule to `cli/` sources, design log 2026-11-05 (ii); symbol denylist part by Story 1.6, `tools/check_engine_symbols.py` checks the WAV writer library `arcani_cli_core` against the randomness and clock families, design log 2026-11-06 (kk)) Extend the AD-9 flag check (and the symbol denylist where it applies) from `engine/` sources to `cli/` once the WAV writer or any sample conversion lands there. The symbol denylist part stays open for Story 1.6.
  evidence: Review pass 1 finding 21 (part 2); flags are already project-wide and a test asserts `cli/main.cpp` has them, but the checker enforced engine sources only. Story 1.4 or 1.6 is the trigger.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-1-part-3-four-platform-ci-and-hash-compare.md`
  summary: Run the NDK arm64 hash probe on a physical Android phone, in addition to the static binary on the hosted arm64 Linux runner. Owner since 2026-11-04: the Phase 0 part 2 stack spike, which must run the engine library from the real Android app build (same NDK as `toolchain.json`) on a physical phone and match the hashes before it closes (AD-9, design log 2026-11-04 (ee)).
  evidence: No phone is available yet (Audio, 2026-11-02); the hosted run uses real arm64 hardware and the real NDK compiler but not the Android OS. Design log 2026-11-02 (aa).
- source_spec: `_bmad-output/implementation-artifacts/spec-0-2-engine-sine-oscillator-spike-that-ships.md`
  summary: (closed by Story 0.3: `tests/tables/*.tsv`, loaders and assertion call in `tests/assertions/`, design log 2026-11-03 (cc)) Story 0.3 absorbs `tests/tables/thresholds.json` and `tests/tables/ranges.json` (C++ and Python loaders, uncited-row failure, two-way coverage, design log gate) and replaces the configure-time header in `tests/cpp/SpecTables.cmake`.
  evidence: Story 0.2 needed cited values before Story 0.3 builds the tables; its tests read the two interim files, never literals (design log 2026-11-03 (bb)).
- source_spec: `_bmad-output/implementation-artifacts/spec-0-2-engine-sine-oscillator-spike-that-ships.md`
  summary: (closed by Story 0.2: all four platforms byte-identical, full run 41648370470, design log 2026-11-03 (bb)) Record the four-platform `sine-44100` and `sine-48000` hash result from the pull request's `full` run in design log 2026-11-03 (bb), or apply the defined fallback if a platform cannot match.
  evidence: Pushing waits for Audio's go-ahead; local windows-x64 hashes are in the entry.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-2-engine-sine-oscillator-spike-that-ships.md`
  summary: (closed by Story 1.6: `ci/hash_expected.json` has the `sine-*` and `stub-chain-*` entries, scope `engine`, from full run 42236304155, design log 2026-11-06 (kk)) Add `sine-44100` and `sine-48000` entries to `ci/hash_expected.json` once the first four-platform `full` run confirms their hashes, so a toolchain change that shifts every platform alike fails CI. Now an AC of Story 1.6 (design log 2026-11-04 (ee)).
  evidence: Review pass 1 finding B6 (Story 0.2); today the sine components are compared only against `windows-x64` in the same run, and `ci/hash_expected.json` was on this story's do-not-change list.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-4-ci-wording-check.md`
  summary: Add the wording check (`uv run python tools/check_wording.py`) to the CLAUDE.md "Tests" commands so it runs locally after every change, not only in CI.
  evidence: Review pass 1 finding B12 (Story 0.4); the fix edits an agent-context file, which Audio owns, and Audio has an uncommitted CLAUDE.md edit in progress.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-5-independent-review-of-the-pending-architecture-decisions.md`
  summary: Phase 1 (stems): state that the AD-20 spacing rule applies between Core layers and any Tone source with a component model, and that broadband stems are handled by the FR-25 carrier guard; read literally, AD-20 would reject every stem recipe.
  evidence: Review A, AD-20 finding 4.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-5-independent-review-of-the-pending-architecture-decisions.md`
  summary: Phase 2 (Orbit): decide whether the AD-20 "within 40 dB of a layer's strongest line" reading is per ear or overall once Orbit makes gamma louder in one ear; and revisit adversary H26 (gamma mostly in one ear while theta is in both) when Orbit width ranges are set (FR-27).
  evidence: Review A, AD-20 finding 6 and AD-5 finding 3. No v0.1 effect.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-5-independent-review-of-the-pending-architecture-decisions.md`
  summary: (closed by Story 3.2: `starter-recipes.md` now gives 155 Hz, design log 2026-11-16 (ww)) Fix the Sleep theta reference carrier bound in `starter-recipes.md`: "at least 156 Hz" comes from entry (m)'s 3 Hz theta rate; with the steady 2 Hz rate of entry (n) the bound is 155 Hz (103 + 50 + 2). The 450 Hz carrier passes either way.
  evidence: Review A, AD-20 finding 7. Fix when that file is next touched.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-5-independent-review-of-the-pending-architecture-decisions.md`
  summary: Audio to consider clarifying CLAUDE.md Signal facts, spacing rule: "the binaural pair are exempt" can be read as exempting the whole binaural layer; AD-20 now says the two binaural carriers are exempt from each other, since they never share an ear (design log 2026-10-27 (e)).
  evidence: Review A, AD-20 finding 1. CLAUDE.md is Audio's rules file and was not edited in Story 0.5.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-5-independent-review-of-the-pending-architecture-decisions.md`
  summary: Phase 3 app build: set the APK `abiFilters` to arm64-v8a only (AD-9), and pin the Android Gradle build's `ndkVersion` to the `toolchain.json` NDK with the AD-9 flags checked on that build.
  evidence: Review B, AD-9 Q2 risk 2 and Q3 table; no story exists yet (epics.md covers v0.1).
- source_spec: `_bmad-output/implementation-artifacts/spec-0-5-independent-review-of-the-pending-architecture-decisions.md`
  summary: Tone zone effects (Phase 1): IEEE denormals can be slow on x86 in decaying filter or reverb tails; avoid producing them arithmetically, never by flushing, since AD-9 now requires IEEE denormal handling.
  evidence: Review B, AD-9 Q3 table, denormal row.
- source_spec: `_bmad-output/implementation-artifacts/spec-0-5-independent-review-of-the-pending-architecture-decisions.md`
  summary: Refresh the dev PC's uv-managed Python 3.14 patch occasionally (`uv python upgrade`); 3.14.10 is a security release. Cannot change engine bytes.
  evidence: Review B, Stack findings, Python row.

- source_spec: `_bmad-output/implementation-artifacts/spec-0-5-independent-review-of-the-pending-architecture-decisions.md`
  summary: Make CI enforce the narrowed AD-9 fallback, so a `ci/hash_tolerance.json` entry must name its rule-4 review and why the cause lies outside the AD-9 code rules, not only cite a design log entry.
  evidence: `tools/hash_compare.py` accepts any entry that cites a design log entry (design log 2026-11-02 (aa)); the narrowed condition from design log 2026-11-04 (ee) is prose only. Natural owner: Story 1.6 or Story 6.1.
- source_spec: `_bmad-output/implementation-artifacts/spec-1-1-minimal-recipe-schema-and-recipe-hash.md`
  summary: Find the cause of the one-off `arcani_tests` ctest failure seen on the first clean `windows-clang-cl` workflow run of Story 1.1 (11 s, output not captured), if it recurs.
  evidence: Unverified (would be medium). Six reruns and a second clean build passed; settle it by capturing `ctest --output-on-failure` on any recurrence locally or in CI.
- source_spec: `_bmad-output/implementation-artifacts/spec-1-2-c-api-fixed-stage-list-seek-and-isolation-assertion.md`
  summary: Add an isolation calibration case with a second component in the muted channel at the spacing-rule distance from the measured carrier, once a layer other than the binaural pair shares a channel (Story 2.5).
  evidence: Unverified (would be medium). Calibration today holds only the leaked carrier in the muted channel; Hann sidelobe leakage from a 50 Hz neighbour into the single-bin DFT is unmeasured. Settle it with a Python calibration signal carrying a known interferer and a check that the C++ measurement still reads the known leakage within 0.5 dB.
- source_spec: `_bmad-output/implementation-artifacts/spec-1-2-c-api-fixed-stage-list-seek-and-isolation-assertion.md`
  summary: (closed by Story 4.2: every valid fixture that stores a loudness_hash now carries its real loudness hash, and final mode checks it with rule final.loudness_hash) Replace the shared placeholder `loudness_hash` in the valid recipe fixtures (Story 1.1 and Story 1.2 stub-chain ones) when Story 4.2 makes `final` mode check the hash match, or those fixtures and the final-mode API tests will fail.
  evidence: Every valid fixture carries the same placeholder hash; `tests/cpp/test_api.cpp` compiles stub-chain fixtures in `final` mode.
- source_spec: `_bmad-output/implementation-artifacts/spec-1-2-c-api-fixed-stage-list-seek-and-isolation-assertion.md`
  summary: Prove the denormal guard at the C API call sites with a fixture whose output contains subnormals, rendered with host FTZ and DAZ set and compared byte for byte with an IEEE-mode render, once a layer (Epic 2 envelopes or ramps) can produce one.
  evidence: Review finding VG (Story 1.2 triage row 21): the stub chain never produces a subnormal, so deleting a call-site guard keeps the flush-mode tests green; the host-rounding test added in review observes the call sites for rounding only.
- source_spec: `_bmad-output/implementation-artifacts/spec-1-6-determinism-and-block-size-invariance.md`
  summary: Make the hash probe report how many `arc_render` calls (and of which sizes) produced each `stub-chain-blocks-*` component, and assert it against row `block-sizes`, so a loop bug that renders in one call cannot pass the block-size proof on Android.
  evidence: Review pass 1 finding 20 (Story 1.6, verification gap); today only byte equality with the one-call component and a source-text check of `kBlockSizes` are tested.
- source_spec: `_bmad-output/implementation-artifacts/spec-2-3-gamma-coupled-smooth-swell.md`
  summary: In Story 4.4, reject coupled gamma wherever gamma level and depth are non-zero while the theta reference layer's gain, including its ramp, is exactly zero per sample (master gain does not count; gamma level uses the same definition), with a must-fail fixture where a theta-only fade to silence ends before a coupled gamma fade (AD-5, design log 2026-11-04 (ee), Story 2.3 AC).
  evidence: Decided 2026-11-10 (Audio): no level or fade field exists before Story 4.4, so no recipe can reach zero level in Story 2.3; 2.3 ships the missing-theta and zero-AM-depth rejections only.
- source_spec: `_bmad-output/implementation-artifacts/spec-2-3-gamma-coupled-smooth-swell.md`
  summary: (closed by Story 3.1: the rule 4 review `review-carrier-rule-coupled-gamma-2026-11-16.md` keeps the gamma rate alone, the layer's own named rate at its worst case along a rate cycle; coupling does not change it; recorded in docs/signal-spec.md, Components, Carrier rule, and design log 2026-11-16 (vv); `check_carrier_rule` and every error text unchanged; Story 3.3 gets a listening line for a 250 Hz carrier with coupled gamma AM at 60 Hz) (progress review 2026-11-16: room proposes the stricter reading, gamma rate plus theta rate, as the default; Focus and Learn pass at 184 Hz against their 250 Hz carrier; needs a design log entry and rule 4 review at the start of Story 3.1) Decide whether the carrier rule for coupled gamma checks the gamma carrier against the gamma rate alone (today) or against the gamma rate plus the theta rate, its highest modulation component with a smooth swell (a 240 Hz carrier at 60 Hz gamma and 6 Hz theta would then fail, limit 264 Hz).
  evidence: Unverified, would be medium. Story 2.3 review pass 1 row 5: no doc defines "modulation rate" for a carrier with two nested modulations; settle with Audio and the research library before Story 3.1's component model.
- source_spec: `_bmad-output/implementation-artifacts/spec-2-4-gamma-coupled-50-ms-bursts.md`
  summary: (listening part closed by Story 3.3, 2026-11-19: Audio heard the Focus preview on headphones, nothing noted, `listening-3-3-result-2026-11-19.md`; the independent review stays open) (progress review 2026-11-16: gets its own line on the Story 3.3 listening checklist; does not block Story 3.1 or 3.2, since burst phase does not move any spectral line) Independent review and a listening note for the free-running gamma envelope inside bursts before design log (qq) locks.
  evidence: Story 2.4 review row 13 (medium). With a free-running gamma envelope each burst opens on a different gamma phase (240 degrees per theta cycle at 40 Hz; at 45 Hz alternate bursts center on a gamma trough), unlike the research run, which restarted the AM per burst. Audio approved it in the frozen spec, but rule 4 asks for an independent review of signal defaults, and burst-to-burst variation has not been listened to; settle in the Story 3.3 listening preview or Phase 0.
- source_spec: `_bmad-output/implementation-artifacts/spec-2-7-looping-body-and-seams.md`
  summary: (closed by Story 4.4, design log (eee): the Focus and Learn looping sessions end with a 5 min fade at the cap; Story 5.2 now scans every render at full length, the end included, PR #29 merged 30d4d46) In Story 4.4, add an end fade at the max run time cap for Focus and Learn looping sessions (and the ramp-in inside the opening), so a looping session no longer stops hard at the cap; the click tool then judges the end too, not only its last-50 ms exclusion.
  evidence: Decided 2026-11-14 (Audio, option A): in Story 2.7 the output ends at the cap with no fade, because gain ramps are Story 4.4 (docs/signal-spec.md, Loop, End at the cap; design log 2026-11-14 (uu)).
- source_spec: none
  summary: (closed by Story 5.1, PR #28 merged 69b0ee9: the 8 h renders run as ten parallel full-tier long jobs on every PR into main and nightly, joined in hash-compare, budgets 10 min each, design log (hhh) and (jjj); this overrides the nightly-and-manual plan below) (progress 2026-11-19, design log (yy): the Python tests now run on every runner core in the same jobs; the 8 hour renders part stays open for Story 5.1) Before Story 5.1, shard the full CI tier and run the whole-session 8 hour renders on nightly and manual runs only, so the fast tier stays under its 45 min job limit. The drift threshold does not change.
  evidence: Progress review 2026-11-16: fast windows-x64 at 37.4 of 45 min and full windows-x64 at 36.5 of 45 after Story 2.7 (design log (oo)), before any 8 hour render exists. The repo is public, so hosted runners are free; the limit is job wall time, not cost.
- source_spec: none
  summary: (closed by Story 3.2: design log 2026-11-16 (ww) lists the margin per starter and per ear; the CLI report and `arc_plan_spacing` give it for any recipe) In Story 3.2, report the worst-case spacing margin per starter and per ear (distance to the 50 Hz placeholder), so when a critical-band source replaces the placeholder it is clear at once which starters still pass.
  evidence: Progress review 2026-11-16: 50 Hz is a placeholder (design log 2026-10-27 (e), project plan spacing note); Story 3.2 checks the whole session, including rate curves.
- source_spec: `_bmad-output/implementation-artifacts/spec-3-1-spectral-component-table-per-shape.md`
  summary: (closed by Story 3.2: the spacing error detail gives the first time and the rates there, and the closed form `max(0, |c| - H)` from the multipliers judges rows that sweep together by their real distance; docs/signal-spec.md, Spacing) In Story 3.2, report where in the session or rate range the minimum distance occurs (the table holds only whole-session intervals plus the rate multipliers), and judge rows that sweep with the same cycle by their actual distance over the cycle, not by interval overlap, so lines that move together are not rejected for crossing intervals they never share at one instant.
  evidence: Story 3.1 review (blind hunter): theta rows and gamma `(i, j)` rows both move with the theta cycle; interval overlap over-rejects them. No starter has a theta or gamma rate cycle, so no starter is affected; the Epic 2 rate-cycle fixtures are.
- source_spec: `_bmad-output/implementation-artifacts/spec-3-1-spectral-component-table-per-shape.md`
  summary: (closed by Story 3.2: the carrier rule stays on the recipe fields; the AD-20 wording note is in design log 2026-11-16 (ww) and goes to Audio at sign-off) Decide in Story 3.2 whether the carrier rule is restated on the component table (AD-20 title: "Carrier and spacing rules come from one spectral component table") or AD-20's wording is narrowed; Story 3.1 kept `check_carrier_rule` on the recipe fields by its frozen decision.
  evidence: Story 3.1 review (blind hunter); the rule 4 review of 2026-11-16 defines the modulation rate as the layer's own named rate, which the table's multipliers also give.
- source_spec: `_bmad-output/implementation-artifacts/spec-3-1-spectral-component-table-per-shape.md`
  summary: (closed by Story 3.3, 2026-11-19: lines W1, W2, B1 to B3 of `listening-3-3-result-2026-11-19.md`, heard on headphones, nothing needs changing) Story 3.3 listening checklist must carry a line for a 250 Hz carrier with gamma AM at 60 Hz, coupled (smooth swell and bursts), per the carrier rule review condition.
  evidence: Rule 4 review `review-carrier-rule-coupled-gamma-2026-11-16.md`, condition 2; today it exists only in the Story 3.1 spec and design log (vv).
- source_spec: `_bmad-output/implementation-artifacts/spec-3-1-spectral-component-table-per-shape.md`
  summary: `docs/project-plan.md` still names a 300 Hz starter gamma carrier (lines 96, 103, 149, 318) and a 240/360 Hz example (108); the starters use 250 Hz (design log 2026-10-27 (m)).
  evidence: Found by the carrier rule review and the Story 3.1 blind hunter; pre-existing, not caused by Story 3.1.
- source_spec: `_bmad-output/implementation-artifacts/spec-3-2-spacing-rule-per-ear-whole-session.md`
  summary: A session shorter than one 60 s rate cycle is judged on the whole cycle, so a collision that never plays can reject the recipe, and the detail's first time can lie past `length_s`. Settle with the Story 4.4 session lengths.
  evidence: Story 3.2 review; docs/signal-spec.md, Spacing, Where the minimum occurs ("a session shorter than P may end before it"). No starter is shorter than 20 min.
- source_spec: `_bmad-output/implementation-artifacts/spec-3-2-spacing-rule-per-ear-whole-session.md`
  summary: The location of the minimum (first time and rates) is given only in a rejection detail; a passing plan's worst pair has no time or rates in `arc_spacing`, the report `spacing` block, or `spacing.tsv`. Add it for the designer GUI.
  evidence: Story 3.2 review; the contract kept the margins to distance, margin, and the two row indices.
- source_spec: `_bmad-output/implementation-artifacts/spec-3-3-early-listening-preview.md`
  summary: The render speed assertion of a preview counts the F preview frames, but no test renders a preview with `ARCANI_REFERENCE_MACHINE=1`, so a preview speed pass or fail is never driven. Add one when the reference-machine speed tests (`tests/cpp/test_cli.cpp`, render speed cases) are next touched.
  evidence: Story 3.3 review; `cli/main.cpp` passes `out_frames` to `cli::render_speed`, and the `--preview` CLI tests run with the variable unset.
- source_spec: `_bmad-output/implementation-artifacts/spec-4-1-loudness-meter.md`
  summary: (closed by Story 4.2: the gain is rounded half away from zero to 0.01 dB before storing, design log 2026-11-25 (bbb)) Story 4.2 must decide how a stored loudness_gain_db stays byte-identical across platforms (round the gain before storing, or pin the measuring platform), since the 4.1 meters call tan and log10 and are not bit-exact across platforms.
  evidence: Review pass 1 finding B9; the 4.1 Implementation Notes say the readings may differ in the last bits; 4.2 requires measuring twice to write identical bytes.
- source_spec: `_bmad-output/implementation-artifacts/spec-4-1-loudness-meter.md`
  summary: Story 4.4 must prove the looping loudness window starts at the opening end frame O, with a fixture whose ramp-in makes the opening differ from the body, since no 4.1 fixture can tell [O, O + B) from [0, B).
  evidence: Review pass 1 finding V2; the verification reviewer measured the same reading for the true window, [0, B), and block-shifted windows on every looping fixture.
- source_spec: `_bmad-output/implementation-artifacts/spec-4-3-true-peak.md`
  summary: (closed by Story 5.1, PR #28 merged 69b0ee9: the test-only `arcani-render-hooks` binary drives store step 8 end to end, Case A and Case B as accepted by Audio, design log (iii)) (owner: Story 5.1, Audio 2026-12-02, Epic 4 retro action item 1; since Story 4.5 step 8 meters the limiter input, so also test a case whose clamped output passes while the limiter input fails) Run the `--store-gain` true-peak refusal (store step 8) end to end through the binary, checking exit 1, the `rule=true_peak` line, unchanged recipe bytes, and no `RECIPE.partial`.
  evidence: Story 4.3 review V1 (medium, pre-verified): only the pure `true_peak_step` is tested; no real recipe exceeds the ceiling at -36 LUFS-I with a gain at most 0 dB, and tables are compiled in, so a test hook is needed.
- source_spec: `_bmad-output/implementation-artifacts/spec-4-4-gain-ramps.md`
  summary: At the start of Story 4.5, settle the CI wall-time headroom before adding tests. Full macos-arm64 ran 26.1 of its 30 min budget after Story 4.4 (from 14.8), and fast windows-x64 ran 34.0 of 45 (from 29.8). Either trim Story 4.4 test time, raise a budget with a design log entry, or both. Trimming options: dump only `[0, O + B)` with `--window` in the superseded-window test, not the whole 20 min session (847 MB at 44.1 kHz), and reuse long fixture renders across the gain loudness tests.
  evidence: PR #26 fast run 45940061561 and full run 45940067719 (design log 2026-11-26 (eee), CI line); budgets in `ci/wall_time_budget.json`, timeout twice the budget. The repo is public, so hosted minutes are free; the limit is job wall time. 4.5 adds limiter checks on every render.
- source_spec: `_bmad-output/implementation-artifacts/spec-5-1-whole-session-8-hour-drift-and-full-tier-sharding.md`
  summary: (code review 2 of Story 5.1, 2026-12-03) The WAV pass maps `RenderStatus::stopped` from `render_blocks` to "cannot write <partial>" in `cli/main.cpp`, but no CLI test forces a mid-render write failure. Dropping or reordering that branch would print an empty `error:` message (exit 3 and cleanup unchanged).
  evidence: Verification gap reviewer; `tests/cpp/test_block_render.cpp` checks only the helper's `stopped` status. The path was untested before the Story 5.1 refactor; a test needs fault injection.
- source_spec: `_bmad-output/implementation-artifacts/spec-5-1-whole-session-8-hour-drift-and-full-tier-sharding.md`
  summary: (code review 2 of Story 5.1, 2026-12-03) `epic-5-context.md`, Store step 8, still asks for a case where the clamped output is under -1 dBTP and the limiter input is over it. Decision 7 as Audio accepted it (review 1, B11) tests the reported input reading (+0.012 dBTP) over the output reading (-0.967 dBTP) instead. Reword the context doc.
  evidence: Acceptance auditor; spec decision 7 amendment and design log 2026-12-02 (iii).
- source_spec: `_bmad-output/implementation-artifacts/spec-5-1-whole-session-8-hour-drift-and-full-tier-sharding.md`
  summary: (science question for Audio, from Story 5.1 review 1 finding B6) `docs/signal-spec.md`, Drift, turns a rate's phase error into a time error by dividing by the center rate. On a deep curve the local rate is far below the center (the 8 h fixture's beat rate reaches 0 Hz), so the time error at the trough is understated, and at 0 Hz it has no meaning. Decide whether row `drift-8h` should be read in phase for rates, or at the local rate.
  evidence: Story 5.1 review 1 B6 (raised, not logged) and review 2. The margin today is about 1e6 (6.6e-10 s against 1 ms at 44.1 kHz), so no recipe is near the row.
