# Independent review: signal defaults behind the four v0.1 starters

Date: 2026-12-22. Scope: CLAUDE.md rule 4 review before Story 6.3. Reviewer had a fresh context, took no part in writing the project, and wrote only this file.

## Question

Which signal defaults used by Focus, Learn, Relax, and Sleep (`_bmad-output/specs/spec-arcani-v0-1/starter-recipes.md`) can lock, which should change, and which need Audio? Covered: every value whose status in `docs/design-log.md` is proposed, provisional, placeholder, engineering default, or open.

**Short answer:** nothing found here blocks building Focus. Most values can lock, many only as engineering defaults with weak evidence. Two things should change (the evidence labels, and missing source rows in the research library). Four points need Audio, and all are cheapest to settle before the Story 6.7 sign-off.

Verdict words: **lock** = ready to lock; **lock, weak** = ready to lock as an engineering default with the weak evidence stated; **change**; **owner** = needs Audio's decision.

## Verdicts

"Audio changes" means a later change alters starter samples, so the affected starters need new goldens and a new listening pass.

| # | Default | Log status, entry | Starters | Verdict | Audio changes |
| --- | --- | --- | --- | --- | --- |
| 1 | Gamma rate 40 Hz | proposed, 2026-10-27 (a) | Focus, Learn, Relax | lock (weak on what listeners gain) | yes |
| 2 | Coupling phase defined on the in-file theta reference envelope, 0 degrees at its maximum | proposed, (b) | same | lock | no (a definition) |
| 3 | Coupling phase default 0 degrees | proposed, (b) | same | lock, weak | yes |
| 4 | Learn swell peaks at 0 degrees | proposed, (d) | Learn | lock, weak | yes |
| 5 | Gamma envelope runs free inside bursts | proposed, 2026-11-13 (qq) | Focus | lock, weak | yes |
| 6 | Bursts: 50 ms full width, 10 ms raised-cosine edges | engineering default, 2026-10-28 (o), (qq) | Focus | lock, weak | yes |
| 7 | Gamma carrier always plays; AM only dips it (`a = 1 - d * (1 - e)`), so the layer is quietest at the coupling phase | proposed and engineering default, (o), (mm), (nn), (qq) | Focus, Learn, Relax | **owner** | yes |
| 8 | Gamma carrier 250 Hz beside a 450 Hz theta reference | provisional and engineering default, (g), (m) | same | **owner** (the stated reason is incomplete) | yes |
| 9 | Gamma depth 100 percent (Focus, Learn), 25 percent (Relax) | provisional, assumed, (m) | same | lock, weak | yes |
| 10 | Spacing minimum 50 Hz | placeholder, (e), (ww) | all | lock, weak | no, up to 118 Hz |
| 11 | Component floor 40 dB | placeholder, (i) | all | lock, weak | no, up to about 59 dB |
| 12 | Carrier rule, 4 times the layer's named rate | provisional, (vv) | all | lock, weak (reviewed 2026-11-16, not reopened) | no |
| 13 | Theta rate 6 Hz (Focus, Relax), 5.5 Hz (Learn) | plan open decision; provisional, (m) | Focus, Relax, Learn | lock, weak (Learn's is the better sourced) | yes |
| 14 | Theta reference AM: sine envelope, 75 percent depth | assumed (m); engineering default (s) | all | lock, weak | yes |
| 15 | 5 min ramp-in | provisional, (m) | Focus, Learn | lock, weak | yes |
| 16 | 5 min end fade | engineering default, (eee) decision 9 | Focus | lock, weak | yes |
| 17 | 5 min end fade inside a 20 min cap | engineering default, (eee), (m), (uu) | Learn | **owner** | yes |
| 18 | Max run time 45 min | engineering default, (m), (uu) | Focus | lock, weak | yes |
| 19 | Relax level ramps: theta reference 10 min, gamma PAC 2 min | engineering default, (r), (t) | Relax | lock, weak | yes |
| 20 | Relax 30 min with no end fade | provisional, (m) | Relax | **owner** (looks like an oversight) | yes |
| 21 | Sleep binaural: 100 Hz left carrier, beat rate 0 to 3 Hz every 60 s | proposed, provisional, (i), (n), (pp) | Sleep | lock, weak (range, cycle, and carrier sourced) | yes |
| 22 | Sleep cycle shape (sinusoid) and start phase 270 degrees | engineering default, (n), (pp) | Sleep | lock, weak | yes |
| 23 | Sleep theta reference at a steady 2 Hz | engineering default, (n) | Sleep | lock, weak | yes |
| 24 | Sleep 45 min with a 5 min fade | engineering default, (m) | Sleep | lock, weak | yes |
| 25 | Equal layer levels (every layer at peak gain 1.0) | **not logged** | all | lock, weak, after a log entry | yes |
| 26 | -36 LUFS-I target; loudness window on the steady part | engineering default, proposed, (g), (m), (w), (x) | all | lock, weak | gain only |
| 27 | Raised-cosine gain ramp law | engineering default, (eee) | all | lock, weak | yes |
| 28 | Evidence strength labels in `docs/listening-modes.md` | not a signal value | Focus, Relax | **change** | no |

Tooling, CI, determinism, toolchain, WAV, and later-phase rows were left out: they are not signal choices the starters make.

## Evidence checked

- Repo: `docs/design-log.md` (Current state and entries (a), (b), (d) to (i), (k), (m) to (o), (r) to (t), (w), (x), (mm), (nn), (pp), (qq), (uu), (vv), (ww), (eee)); `docs/research-library.md`; `docs/listening-modes.md`; `docs/signal-spec.md` (Theta reference, Gamma PAC layer, Coupling, Bursts, Loop, Components, Spacing, Gain ramps); the three research runs; the starter layer fixtures; `listening-3-3-result-2026-11-19.md`; `deferred-work.md`; Stories 6.3 to 6.7.
- Read in full text: Ross et al. 2003 (author PDF, including Figures 3 to 6), Alekseichuk et al. 2016 and Roberts et al. 2018 (relevant sections).
- Read as abstracts on PubMed: Ross, Picton, and Pantev 2002 (Hearing Research 165, 68 to 84); Umegaki 1993 (PMID 8377060, the research run's ref [4]); Turi et al. 2020; Akkad et al. 2021; Galambos et al. 1981.
- Parciauskaite et al. 2021: figures confirmed from the open full text.
- NumPy calculation of the ideal layer formulas at 48 kHz, 2 to 4 s. It reproduces the log's burst figures (-37.7 dB at 326 Hz; worst line at or above 394 Hz -59.0 dB at 40 Hz and -51.3 dB at 60 Hz), so the model matches.

## Findings

### Gamma rate (row 1)

1. **The response peak is well supported.** Umegaki 1993: with a 500 Hz carrier the response is largest at 30 or 40 Hz and drops quickly at 50 Hz. Parciauskaite et al. 2021: individual peaks averaged 41.9 Hz (SD 2.3, 37 adults, range 36 to 53 Hz). Note that their stimulus swept only 35 to 55 Hz, so it could not have found a peak outside that band.
2. **Relevance to listeners is not supported, and the log says so.** In Alekseichuk et al. 2016, 40 Hz bursts on theta peaks "did not improve performance".
3. **A skeptic's alternative for Focus is 42 Hz.** It is the measured average individual peak and exactly 7 times 6 Hz, so every burst would be identical. 40 Hz has far more literature behind it, and burst variation was not heard as a problem. Not worth changing.

### Coupling phase (rows 2 to 4)

4. **The definition is sound.** It is the only phase that can be measured in the file.
5. **The case for peak is as weak as entry (b) says.** It rests on electrical stimulation at 75 to 200 Hz gamma. Turi et al. 2020 found peak coupling had no effect, while trough coupling and, less so, smooth amplitude modulation reduced performance. The research run reports Akkad's direct peak against trough test as not significant (p = 0.162). Alekseichuk's effect sizes are all measured against sham (peak 0.48, trough 0.1); I found no stated p-value for peak directly against trough in the text I read.
6. **Learn has no better option.** Trough has brain recordings behind it (Lega et al. 2016), but phase in sound does not map to a known phase in the brain. A skeptic would pick uncoupled gamma as the neutral choice. With no evidence either way, one shared convention is reasonable. My search also found no study comparing coupling phases in sound.
7. **Wording fix to the library, optional.** Alekseichuk reports a significant gain for every peak-coupled rate from 80 to 200 Hz, with the largest effects at 80 and 100 Hz (g = 0.48 and 0.45).

### Free-running gamma envelope inside bursts (row 5)

Theta 6 Hz, gamma AM at 40 Hz, so each theta cycle holds 40 / 6 = 6.667 gamma cycles. The gamma phase at the burst center moves 240 degrees per burst, and the pattern repeats every 3 bursts (0.5 s).

| Quantity | Burst A (0 degrees) | Burst B (240 degrees) | Burst C (120 degrees) |
| --- | --- | --- | --- |
| Gamma AM peak nearest the burst center | 0 ms | +8.3 ms | -8.3 ms |
| Dips inside the 50 ms (time: lowest level) | -12.5 ms: 0; +12.5 ms: 0 | -20.9: 0.91; -4.2: 0; +17.3: 0.29 | -17.3: 0.29; +4.2: 0; +20.9: 0.91 |
| 40 Hz AM strength in the burst | 0.518 | 0.363 | 0.363 |
| Level in the burst against the plain carrier | -3.7 dB | -2.9 dB | -2.9 dB |
| Center of the dips against the burst center | 0 ms | +1.8 ms | -1.8 ms |

So the pattern is one stronger burst and two weaker ones: 30 percent (3.1 dB) less 40 Hz AM and a 0.8 dB level difference. At 45 Hz the phase steps by 180 degrees and alternate bursts center on a gamma trough, as the ledger says. At 60 Hz all bursts match.

8. **Free running is the better choice for a 40 Hz layer.** Restarting the AM at each burst makes the envelope repeat every theta cycle, so it can only hold multiples of 6 Hz. The 40 Hz line then vanishes exactly and its energy moves mainly to 36 and 42 Hz. Free running keeps a true 40 Hz line (0.136 of the mean) that adds up in step from burst to burst (average 0.40, against 0.00 with a restart). "AM at 40 Hz" is literally true only for the free-running form.
9. **The cost is small.** The three-burst pattern adds faint envelope lines at 2 Hz and 4 Hz (1.8 and 2.6 percent of the mean, about -35 and -32 dB). It moves no spectral line into the theta reference; the spacing result stands.
10. **Alekseichuk does not settle it.** The paper says bursts lasted 50 ms at each peak and does not say, in the sections I read, what gamma phase each burst started on.
11. **Listening is thin.** The 3.3 pass was one spot check on headphones, no earbuds. Story 6.7 hears Focus in full, which is enough. This closes the review half of `deferred-work.md` line 95.

### Burst shape (row 6)

12. **50 ms is borrowed from a different gamma rate.** At 80 Hz it holds four cycles; at 40 Hz it holds two.
13. **A skeptic has a paper.** Ross, Picton, and Pantev 2002: the response to 40 Hz AM tones grows over about 200 ms, starting about 40 ms after onset, and stops within 50 ms of the end. A 50 ms burst followed by a 117 ms gap is therefore too short to reach the steady response within one burst. My inference: Focus's bursts probably drive a smaller 40 Hz response than Learn's swell. No study tested this pattern.
14. **Still fine for v0.1.** The shape is honest as a sound design choice, and the edges are justified by the computed spectra. Add the Ross 2002 finding to the log, and compare bursts with the swell in Phase 1.

### The gamma layer is quietest where its AM is deepest (row 7)

15. **This is not recorded anywhere I could find.** The law `a = 1 - d * (1 - e)` never goes above 1. Deeper AM therefore means a lower average level, and depth peaks on the theta peak. So the 250 Hz layer dips just when the 450 Hz layer swells. Its own theta-rate envelope line, relative to its mean and with a negative sign for opposite phase: Focus -0.25, Learn -0.33, Relax -0.07 (theta reference: +0.60).
16. **Effect on the combined sound.** With equal layer gains, the theta-rate swing of the summed power is:

| Starter | Theta reference alone | Today (0 degrees) | Trough coupling (180 degrees) | Constant-average AM law (0 degrees) |
| --- | --- | --- | --- | --- |
| Focus | 1.02 | 0.15 | 0.57 | 0.48 |
| Learn | 1.02 | 0.14 | 0.71 | 0.55 |
| Relax | 1.02 | 0.26 | 0.43 | 0.36 |

    The two carriers sit more than a critical band apart, so the ear still separates them and the 450 Hz pulse stays intact. The figure is for the whole mix, not for either tone.
17. **It is not a rule violation.** The specs define coupling as AM depth, and depth does peak at 0 degrees. Audio chose the always-playing carrier because it sounds less abrupt, and the preview sounded good.
18. **It matters for the Phase 1 comparison.** Peak and trough recipes would differ in total theta-rhythm strength as well as in phase (0.14 against 0.71 in Learn), so a result could not be credited to phase.
19. **Alternative.** Keep the average constant: `a = 1 + d * g * (2 * e - 1)`, rescaled to stay at or below 1. That is the usual form of an AM tone in hearing studies, and it removes the layer's own theta-rate line. It is an engine, spec, reference, vector, and hash change, not a recipe edit.
20. **Recommendation:** keep it for v0.1, write the behavior into the signal spec and design log, and settle the law before any peak against trough comparison.

### Which carrier goes where (row 8)

21. **The cited paper also contains the counter-evidence.** Entry (m) picks 250 Hz because lower carriers give larger responses (Ross et al. 2003: 30 percent per octave, confirmed). That is for a tone alone. The same paper found that a second, higher tone suppresses the 250 Hz response most of all. With a steady pure tone one octave above, the response fell to about half (Figure 6; about 0.47 at 1.8 times the carrier, my reading of the graph). With a second AM tone at 500 Hz it fell to about a third (Figure 3).
22. **A 450 Hz theta reference is just such a tone.** The reverse layout suffers less: a 500 Hz AM tone beside a 250 Hz one kept about 83 percent. From the paper's bars, 500 Hz beside 250 Hz gives about 1.9 nAm; 250 Hz beside a steady higher tone gives about 1.3 nAm.
23. **Limits.** Those tests used about 80 dB, continuous AM, and equal levels; here the theta reference is itself modulated and the target is much quieter. The numbers indicate a direction, not an effect size, and a larger response is not a known benefit.
24. **The swap is recipe-only.** Theta reference at 250 Hz and gamma at 450 Hz are inside the locked ranges, pass the carrier rule, and mirror today's spacing (118 Hz in Focus). It would sound different: the 40 Hz flutter would move to the higher tone, which nobody has heard yet.
25. **Recommendation:** keep today's layout for v0.1, correct the stated reason, and add the swapped layout to Phase 1. If Audio wants to try it, do it before sign-off.

### Spacing minimum and component floor (rows 10 and 11)

26. **50 Hz is not a critical-band value.** The Glasberg and Moore 1990 formula, `24.7 * (4.37 f / 1000 + 1)`, gives about 60 Hz at 326 Hz, 66 Hz at 385 Hz, and 73 Hz at 450 Hz. The older Zwicker figure is about 100 Hz below 500 Hz. A skeptic would pick 100 Hz.
27. **Every starter already passes 100 Hz.** Closest pairs: Focus 118 Hz, Relax 148 Hz, Learn 149 Hz, Sleep 345 Hz. A stricter minimum up to 118 Hz changes no starter audio, only the validator and some fixtures (closest today: 64 Hz).
28. **40 dB is arbitrary but harmless.** Focus with other floors:

| Floor | Highest burst line | Distance to the 444 Hz theta line |
| --- | --- | --- |
| 40 dB | 326 Hz | 118 Hz |
| 45 dB | 350 Hz | 94 Hz |
| 50 dB | 356 Hz | 88 Hz |
| 55 dB | 380 Hz | 64 Hz |
| 60 dB | 404 Hz | 40 Hz, fails |

    Learn and Relax do not move at any floor down to 80 dB. The two values act together: 100 Hz with a 40 dB floor passes Focus; 100 Hz with 45 dB fails it.
29. **Recommendation:** lock both as engineering defaults. Do not describe 50 Hz as a critical band. Before the designer lets people place carriers freely, replace it with a sourced, frequency-dependent minimum.

### Arcs, lengths, and endings (rows 15 to 20, 24, 27)

30. **No study sets any ramp or fade.** The raised cosine is gentle: 50 percent through a fade the level is down 6 dB, 75 percent through it is down 17 dB. A 5 min fade is therefore quiet for its last 1 to 2 minutes.
31. **Focus is fine:** 35 of 45 min at full level.
32. **Learn is mostly ramp.** 5 min up plus 5 min down leaves 10 of 20 min at full level (about 15 min within 6 dB). Learn's main source used longer: Roberts et al. 2018 played 36 min of 5.5 Hz pulsed tones with lights, and its device drifted in rate for the first 10 to 15 min. A shorter fade or a longer cap would sit closer to it. The cap is locked to one value in `ranges.tsv`, so changing it needs a range row; shortening the fade is a recipe edit.
33. **Relax stops dead.** Focus, Learn, and Sleep fade to silence; Relax has no ending in `starter-recipes.md`, entry (m), or Story 6.5. Audio removed the same hard stop from Focus and Learn in Story 4.4. The click test skips the last 50 ms, so no test will flag it. Recommend a master fade, 5 min for consistency. The steady part would then be 10 to 25 min, still the longest ramp-free stretch, so the loudness window rule works unchanged.
34. **Relax's gamma arrives before its theta reference.** At 2 min gamma is at full level while the theta reference is at 0.10 of full amplitude (-20 dB). Audio decided this in entry (t); the timing between them is unaffected. Check by ear.

### Sleep (rows 21 to 24)

35. **Range, cycle, and carrier follow Lee et al. 2024** (10 people, no replication found by the research run). Shape, start phase, and the 2 Hz theta reference do not. Lee's stimulus had no in-file rhythm and no 450 Hz tone, so Sleep is not a copy of it. "Weak, preliminary" is an accurate label.
36. **The 100 Hz pair may be hard to hear.** It plays 3.4 dB above the theta reference in average power, but the ear is much less sensitive at 100 Hz than at 450 Hz, small earbuds roll off low, and the preview had no earbuds pass. The Story 6.2 checklist already covers this.

### Remaining values (rows 9, 12 to 14, 25, 26)

37. **Equal layer levels are a hidden default.** Nothing logs the choice to leave every layer at gain 1.0. By average power, gamma sits above the theta reference by 2.6 dB in Focus, 1.4 dB in Learn, and 2.8 dB in Relax. Log it as an engineering default.
38. **6 Hz for Focus and Relax** has a binaural study behind it (Jirakittayakorn and Wongsawat 2017), and these starters have no binaural layer. **5.5 Hz for Learn** has a closer source: Roberts used pulsed tones that exist in the file. Both are fine for v0.1.
39. **100 percent depth is supported** for response size (Ross 2003 used it; Umegaki 1993 found the response rises with depth). 25 percent in Relax and 75 percent for the theta reference are taste, and are logged as such.

### Labels and records (row 28)

40. **"Moderate" is too strong for Focus and Relax.** These labels go into the recipes from Story 6.3.
    - Focus cites Alekseichuk (electrical, 80 Hz and up, and 40 Hz did nothing) and Garcia-Argibay (binaural beats). Focus is 40 Hz sound with no binaural layer. Neither source tested anything like it.
    - Relax cites a binaural study and a moving-sound study. Relax has no binaural layer and no movement.
    - Suggested: "Weak: no study tested this sound" for Focus, and "Weak for relaxation, none for PAC" for Relax. Learn's "moderate for the theta rate" is generous (one lab, sound plus light); "low to medium" fits better. Sleep stays.
    - `starter-recipes.md` already warns about the Focus citation; `listening-modes.md` still leads with it.
41. **Rule 3 gap.** Entries (a) and (b) rest on sources that are in the research run but not in `docs/research-library.md`: Galambos 1981, Picton 2003, Ross 2000, Umegaki 1993, Yokota 2025, Parciauskaite 2021, Bolland 2025, Turi 2020, Akkad 2021, and the delay studies. Add rows before locking rows 1 to 4. Add Ross 2002, Glasberg and Moore 1990, and the suppression result of Ross 2003 at the same time.

## Conditions on locking

1. Add the missing library rows (finding 41) before rows 1 to 4 are marked locked.
2. Log rows 7, 8, and 25 with the facts above, whatever Audio decides.
3. Mark rows 5, 6, 10, and 11 as engineering defaults with this review as their record, and close `deferred-work.md` line 95.
4. Settle the four owner points before the Story 6.7 sign-off. Focus can be built now; only points 1 and 2 below could change its sound, and the label change (finding 40) its evidence text.

## Owner decisions, in plain language

1. **Should the lower tone keep getting quieter on each pulse?** The two tones partly cancel each other's rhythm. Recommend: keep for v0.1, write it down, revisit before testing peak against trough.
2. **Should the flutter stay on the low tone?** The paper used to choose 250 Hz also shows that a higher tone playing alongside weakens the response to it. Recommend: keep for v0.1, try the swap in Phase 1.
3. **How should Relax end?** Today it cuts off at 30 minutes. Recommend: a 5 minute fade, like the others.
4. **Is 10 minutes at full level enough for Learn?** Half of its 20 minutes is fade-in and fade-out. Recommend: shorten the end fade to 1 or 2 minutes, or accept it as is. No study sets the number.

Also for approval, not a signal change: softer evidence labels for Focus, Relax, and Learn (finding 40).

## Not verified

- Akkad's p-values (the article page did not load; the figures are the research run's).
- Zwicker's 100 Hz figure and the Plomp and Levelt roughness curve in their original papers (search summaries only).
- The Ross et al. 2003 values at 1.33 to 2 times the carrier are read from graphs, not a table.
- The sound-to-cortex delay preprint (research run ref [23]) was due for a re-check by 2026-10-01. My one PubMed search did not find it, so that check is still open.
- "No study compares coupling phases in sound" rests on the research run and two short searches of mine, not a systematic search. The nearest new item is a 2026 preprint combining music with 39 Hz light modulated by musical rhythm (Kubit et al.): light, not sound alone, and no phase comparison in its abstract.
- I did not listen to anything, run the engine, or run the test suite.
