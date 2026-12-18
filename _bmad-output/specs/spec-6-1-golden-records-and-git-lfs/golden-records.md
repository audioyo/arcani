# Golden records

Sources: Story 6.1 AC (`_bmad-output/planning-artifacts/epics.md`), design log 2026-10-29 (q) and 2026-11-01 (v), AD-15, Audio's 48 kHz-only decision (2026-12-15).

## Record fields

| Field | Values | Rule |
| --- | --- | --- |
| recipe | recipe file under `recipes/` | lookup key with rate |
| rate | 44100 or 48000 | lookup key with recipe |
| stage | `provisional` (Audio) or `full` (second listener) | CI accepts both |
| signer | name | required |
| date | ISO date | required |
| sha256 | SHA-256 of the WAV heard | computed by the sign-off tool, never supplied |
| coverage | `full`, or a list of heard time ranges | per (v): 48 kHz heard in full; 44.1 kHz spot-checked (opening, every loop seam, every transition, ending) |
| determinism_key | key at sign-off (recipe hash, asset hashes, engine version, sample rate) | informational; a change with matching bytes carries the sign-off over |
| audio | `lfs` (48 kHz) or `local-backup` (44.1 kHz) | 48 kHz must have an LFS pointer in `golden/` |

## Manifest states and CI verdicts

| State | Condition | Verdict |
| --- | --- | --- |
| signed | render SHA-256 equals record sha256; 48 kHz pointer oid equals record sha256 | pass (report stage) |
| carried over | as signed, but determinism key differs from the record | pass, reported "carried over" |
| changed | render SHA-256 differs from record | fail |
| unsigned | stored file (pointer oid) differs from record sha256, any stage | fail, reported unsigned |
| missing | listed entry has no record, or a 48 kHz entry has no pointer | fail |
| pending | listed as awaiting sign-off, Story 6.7 not `done` | pass, reported pending |
| pending late | listed as awaiting sign-off, Story 6.7 `done` | fail |

## Platform modes

| Mode | Source | Check |
| --- | --- | --- |
| exact | (platform, `golden-<stem>-<rate>`) pair absent from `ci/hash_tolerance.json` | golden hash compare above |
| tolerance | pair listed there (S0.2 fallback) | sample by sample against the same-run Windows x64 render of the same recipe, within -100 dBFS; no golden hash check |

## Must-fail cases (harness only)

- One render byte changed: changed.
- One byte changed in a `full` golden (harness copy): unsigned.
- Record removed; 48 kHz pointer removed: missing.
- Pending entry with Story 6.7 `done` (harness copy of `sprint-status.yaml`): pending late.
- Tolerance mode: a difference just above -100 dBFS fails.
- Sign-off tool: run without a record, with a supplied hash, or under a CI environment: refused.
