# golden

Golden renders and their sign-off records (Story 6.1; `docs/signal-spec.md`, Golden records). A golden changes only after a human listening sign-off, through `tools/golden_signoff.py` on the dev PC. No CI job writes here.

- `manifest.json`: every golden entry, signed (recipe, rates, mode) or pending (its story key). Plain text.
- `records/<stem>-<rate>.json`: one sign-off record per signed entry and rate: stage, signer, date, the SHA-256 of the WAV heard, coverage, the link to the listening result file and its SHA-256 (`listening_result`, `listening_result_sha256`, required; `docs/listening-checklist.md`), the determinism key at sign-off, and the commit. Plain text.
- `wav/<stem>-48000.wav`: the 48 kHz golden, stored in Git LFS (`.gitattributes` routes only `golden/wav/**`). A 44.1 kHz golden is never stored; its record binds it, and the WAV stays in a local backup.

A plain clone fetches no golden (`.lfsconfig` excludes `golden/**`), and CI never fetches LFS: a golden's hash is read from its LFS pointer. To listen to one, fetch only it: `git lfs pull --include "golden/wav/<stem>-48000.wav" --exclude ""` (the empty `--exclude` overrides the `.lfsconfig` exclude, which would otherwise win; confirm this on the dev PC at the first real sign-off).
