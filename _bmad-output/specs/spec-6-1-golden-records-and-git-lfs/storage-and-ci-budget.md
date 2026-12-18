# Storage and CI budget

## LFS storage (GitHub Free, public repo)

Quota reported by Audio 2026-12-15: 10 GiB storage, 10 GiB/month download bandwidth, 2 GB per file. Verify current GitHub rules at the records step.

Goldens, 24-bit stereo, starters 140 min total (Focus 45, Learn 20, Relax 30, Sleep 45):

| Set | Size | Largest file |
| --- | --- | --- |
| 48 kHz only (chosen) | about 2.3 GiB | about 0.78 GB (45 min) |
| 44.1 kHz | about 2.1 GiB | not stored |
| both | about 4.3 GiB (AC says about 4.6 GB) | |

Traps and remedies:

| Trap | Effect | Remedy |
| --- | --- | --- |
| Storage keeps every version | a replaced golden still counts; freeing may need repo deletion or support | 48 kHz only: about 3 full re-records fit (2.3 GiB each) |
| Public clones spend bandwidth | about 2 full fetches a month exhaust it, then LFS downloads block, Audio's included | `.lfsconfig` `lfs.fetchexclude = golden/**`; Audio fetches with `git lfs pull --include`; CI smudge off |
| Download ZIP with LFS objects | each ZIP spends bandwidth | repo setting "Include Git LFS objects in archives" off (Audio confirmed 2026-12-15) |

## CI growth (Epic 5 retro action 2)

Measured ratios (design log (lll), retro F1): pytest step on CI about 4 to 5 times the 4-worker dev PC time; long render jobs about 0.5 times the dev PC estimate.

| Item | Estimate |
| --- | --- |
| 6.1 itself | near zero: record, manifest and tool tests; pending entries render nothing |
| Each starter, full-length golden renders at both rates, per exact-mode platform | about 0.6 min (Learn) to 1.3 min (Focus, Sleep), scaled from the 8 h scanned render steps (4.5 min at 48 kHz, 9.8 min at 44.1 kHz) |
| All four starters | about 4.2 min per exact-mode platform |
| Billed minutes | 0 (public repo, GitHub-hosted runners) |

The dev refines these from a dev PC run times the ratios before the PR, and logs the PR run's measured times against them.
