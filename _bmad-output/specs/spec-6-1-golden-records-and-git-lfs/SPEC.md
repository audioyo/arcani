---
id: SPEC-6-1-golden-records-and-git-lfs
companions:
  - golden-records.md
  - storage-and-ci-budget.md
  - ../spec-arcani-v0-1/glossary.md
  - ../spec-arcani-v0-1/starter-recipes.md
sources: []
---

> **Canonical contract.** This SPEC and the files in `companions:` are the complete, preservation-validated contract for what to build, test, and validate. Source documents are for traceability only.

# Story 6.1: Golden records and Git LFS

## Why

Mandate and pain. Epic 6 starters become goldens only after Audio's ears approve them (AD-15, design log (q), (v)). Nothing yet binds an approval to the exact bytes heard, so a changed sound could pass, and a re-render could inherit a sign-off for audio nobody heard. The repo is public on GitHub Free (10 GiB LFS storage that never shrinks, 10 GiB/month bandwidth), so where the audio lives is also a cost item. Two items deferred to this story ride along: the Drift wording chore (Epic 5 retro F11) and the CI growth estimate from measured ratios (retro action 2).

## Capabilities

- **CAP-1** Sign-off record
  - **intent:** Every golden carries a record of stage (`provisional` or `full`), signer, date, the SHA-256 of the file heard, coverage (`full`, or the time ranges of a spot check), and the determinism key at sign-off.
  - **success:** A schema test accepts a complete record and rejects one missing any field or with an unknown stage or malformed coverage.
- **CAP-2** Sign-off tool
  - **intent:** Audio creates or replaces a golden only through a dev-PC tool that requires a sign-off record and computes the SHA-256 itself.
  - **success:** The tool refuses without a record, writes the hash it computed (never one supplied), and refuses to run under CI; a workflow test proves no CI job invokes it or writes under `golden/`.
- **CAP-3** Manifest and CI hash compare
  - **intent:** CI renders each recipe and rate listed in the golden manifest and compares the render's SHA-256 with its record's hash, accepting both stages.
  - **success:** Matching hash passes; one changed render byte fails; a missing record fails; a missing 48 kHz LFS pointer fails; no CI job downloads a golden WAV.
- **CAP-4** Unsigned detection
  - **intent:** A golden whose stored file no longer matches its record is unsigned, whatever its stage.
  - **success:** A must-fail `full` golden with one byte changed is reported unsigned and fails.
- **CAP-5** Pending starters
  - **intent:** A manifest entry awaiting sign-off is reported pending, not failed, while its story is in progress.
  - **success:** Pending passes while Story 6.7 is not `done` in `sprint-status.yaml`, and fails once it is.
- **CAP-6** Tolerance-mode platforms
  - **intent:** A platform the hash compare config runs in -100 dBFS tolerance mode compares starter renders sample by sample with the same-run Windows x64 render instead of the golden hash; only exact-mode platforms check the golden hash.
  - **success:** With a doctored tolerance config, the platform skips the golden hash, passes within -100 dBFS, and fails just above it.
- **CAP-7** LFS quota check
  - **intent:** The expected golden storage is checked against the repo's LFS storage and bandwidth quota, and the result and remedy are logged.
  - **success:** A design log entry states the figures and remedy in `storage-and-ci-budget.md`, and a test proves `.lfsconfig` excludes `golden/**` from fetch and CI checkout never fetches LFS.
- **CAP-8** Drift wording (F11, Audio option A, 2026-12-15)
  - **intent:** The signal spec Drift passage says "a rate's phase error, judged against 1 ms at its center rate" and notes that a tiny nonzero center beat rate can false-fail.
  - **success:** The passage is reworded, one worked vector for a tiny nonzero center beat rate is pinned in the drift vectors, row `drift-8h` is unchanged, and the deferred-work B6 row is closed.
- **CAP-9** CI growth estimate (Epic 5 retro action 2)
  - **intent:** The measured dev-PC-to-CI ratios are recorded and used to estimate this story's and each starter's CI growth.
  - **success:** `docs/ci-setup.md` or the design log holds the ratios and the estimate in `storage-and-ci-budget.md`; the PR run's measured times are logged against it.
- **CAP-10** Sign-off survives a re-key
  - **intent:** A determinism key change (such as an engine version bump) with identical render bytes keeps the sign-off.
  - **success:** A test with a bumped key and unchanged bytes passes and reports the sign-off as carried over.

## Constraints

- Only the four 48 kHz goldens are stored in Git LFS. Each 44.1 kHz render is bound by the hash in its record alone; Audio keeps its WAV in a local backup (Audio, 2026-12-15).
- Repo setting "Include Git LFS objects in archives" stays off (Audio confirmed 2026-12-15).
- `golden/` stays tracked in Git LFS. CI never downloads golden WAVs (LFS smudge off, no `lfs: true` checkout); they are fetched only for listening. A 48 kHz golden's file hash is read from its LFS pointer oid.
- No CI path writes a golden or a record.
- No engine output byte, hash pin, or product `arcani-render` behavior changes.
- No starter recipe, real golden WAV, or real sign-off lands in 6.1; the manifest lists the four starters as pending.
- Billed CI minutes stay 0 and LFS stays on the free tier; any paid need gets a cost estimate first (CLAUDE.md).
- Every must-fail case is doctored in the harness, never in a stored golden.
- Tests first, from these criteria, as a tests-only commit (CLAUDE.md rule 6).

## Non-goals

- Listening checklist (Story 6.2) and the starters themselves (6.3 to 6.6).
- The provisional sign-off session and v0.1 gate report (6.7).
- Full (second listener) sign-off workflow beyond accepting the `full` stage.
- Changing row `drift-8h` or how drift is judged (F11 keeps the check).
- Content storage or publish manifests (Phase 1).

## Success signal

On a PR into main, the full tier reports the four starters pending and green; a doctored run with one changed render byte, one changed golden byte, a missing record, or a pending entry after 6.7 is done fails the verdict; no job fetches an LFS object.

## Assumptions

- No platform is in tolerance mode today (`ci/hash_tolerance.json` entries empty), so CAP-6 is proved with a doctored config.
- Golden lookup is by recipe and rate, with the determinism key held in the record, so CAP-10 carry-over holds; a key-named path would turn a re-key into a missing golden.
- CI growth in 6.1 itself is near zero (pending entries, record checks); each starter later adds about 0.6 to 1.3 min per exact-mode platform (see `storage-and-ci-budget.md`).
