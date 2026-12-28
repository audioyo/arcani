# CI setup: manual steps for Audio

The workflows live in `.github/workflows/`. Two tiers run there:

- **fast** (`fast.yml`): every push, Windows x64 and Linux x64.
- **full** (`full.yml`): every pull request into `main`, nightly at 03:00 UTC (your time: 9 pm the evening before in standard time, 10 pm in daylight time), and manual runs. Windows x64, Windows arm64, macOS arm64, and the Android NDK arm64 build, plus the hash compare. Its last job, `verdict`, passes only when every other job passed, or when the nightly run was skipped because `main` had not changed.

Every runner is GitHub-hosted. The repo is public, so these runs are free. Background and numbers: design log entries 2026-11-02 (y) and (aa).

These settings are in GitHub, not in the repo, so they are done by hand, once, in the order below. The branch rule comes after the first full run, because a check only shows up in the picker after it has run.

## 1. Spending cap at $0

So a mistake can never bill you.

1. On GitHub, open your account menu (top right), then **Settings**.
2. Open **Billing and licensing**, then **Budgets and alerts** (older layout: **Spending limits**).
3. For **Actions**, set the budget (or spending limit) to **$0** and turn on **Stop usage when budget limit is reached**.
4. Save.

## 2. First full run (from the pull request)

The **Run workflow** button only appears for a workflow that is already on the default branch (`main`). Until `full.yml` is merged, the first full run comes from the pull request itself.

1. Push the story branch and open a pull request into `main`. The full workflow starts on its own.
2. Open the pull request's **Checks** tab (or the repo's **Actions** tab, then the **full** workflow) and wait for it to end.
3. Every job should be green, and each job's last step prints its wall time against its budget. Tell Claude the run number so the design log can record it and the budgets can be corrected.

After `full.yml` is on `main`, you can also start a run by hand: **Actions**, the **full** workflow, **Run workflow**.

## 3. Branch rule for `main`

Do this after the first full run (step 2), so `verdict` shows up in the picker.

1. Open the repo `audioyo/arcani`, then **Settings**, then **Rules** (or **Branches**).
2. Edit the rule for `main` that part 1 set up (design log entry (y)).
3. Keep: require a pull request before merging; require the status checks `windows-x64` and `linux-x64` from `fast`; require branches to be up to date.
4. Add the status check **`verdict`** from the workflow **full**.
5. Save.

After this, a pull request into `main` cannot merge unless the full tier passed. The full workflow also has a job called `windows-x64`; the `windows-x64` check required in step 3 is the fast one, and both must pass anyway.

## v0.1 gate report

Do this on the dev PC once all four starters are signed and merged. Run every block in one PowerShell window, from the repo root, with no uncommitted files.

1. Start the full run on `main`:

   ```powershell
   git switch main
   git pull
   gh workflow run full.yml --ref main
   gh run list --workflow full.yml --branch main --limit 3
   ```

2. When the run has finished, put its ID (from the list above) in `$id`, then download its evidence and save its data. Both commands use the same ID, because the gate cannot tell evidence of another run apart. The folder must be new, so the first command fails if it is there already:

   ```powershell
   $id = "RUN_ID"
   $dir = "build/gate-$id"
   New-Item -ItemType Directory -Path $dir -ErrorAction Stop
   gh run download $id --dir "$dir/artifacts" --pattern "evidence-*"
   gh run view $id --json workflowName,headBranch,headSha,event,conclusion,jobs | Out-File -Encoding utf8 "$dir/run.json"
   ```

3. Build, then render the four starters at both rates as the reference machine, which measures the render speed. Close other heavy programs first. The renders take about 4.6 GB, in a folder of their own, so the WAVs you listened to stay as they are:

   ```powershell
   powershell -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl
   New-Item -ItemType Directory -Path "$dir/renders"
   $env:ARCANI_REFERENCE_MACHINE = "1"
   foreach ($stem in "focus", "learn", "relax", "sleep") {
     foreach ($rate in 44100, 48000) {
       & "build/windows-clang-cl/cli/arcani-render.exe" "recipes/$stem.json" --out "$dir/renders/$stem-$rate.wav" --rate $rate --mode final
       if ($LASTEXITCODE -ne 0) { Write-Warning "$stem at $rate Hz failed" }
     }
   }
   Remove-Item Env:ARCANI_REFERENCE_MACHINE
   ```

4. Write the report:

   ```powershell
   uv run --locked python tools/gate_report.py --artifacts "$dir/artifacts" --run-json "$dir/run.json" --renders "$dir/renders" --out docs/gate-report-v0.1.md
   ```

   It prints `DONE` or `NOT DONE`, and the report lists every reason for the second. Commit the report, then delete the folder in `build/`.

The `evidence-*` artifacts set no retention, so GitHub keeps them for the repo's default time, 90 days unless you changed it (**Settings**, **Actions**, **General**). After that, start a new full run.

## CI time estimates (Epic 5 retro action 2)

Use these ratios to estimate how much a story adds to each job before it lands (design log 2026-12-15 (lll), (mmm)):

- **pytest:** a CI runner takes about 4 to 5 times as long as the dev PC with 4 workers (`-n 4`). Estimate a new test's CI time as 4 to 5 times its dev PC time at 4 workers, not 2.
- **Long renders:** the hosted runners render about twice as fast as the dev PC estimate, so a long render job takes about 0.5 times the dev PC time.

Estimates:

| Item | Estimate |
| --- | --- |
| Story 6.1 itself | near zero: record, manifest, and tool tests, plus two 1 s self-test renders per platform and the golden compare in `hash-compare` |
| Each starter, signed, its full-length golden renders at both rates, per exact-mode platform | about 0.6 min (Learn) to 1.3 min (Focus, Sleep), scaled from the 8 h scanned render steps (4.5 min at 48 kHz, 9.8 min at 44.1 kHz) |
| All four starters, signed | about 4.2 min per exact-mode platform; an estimated 4.5 min in all on `android-arm64` (budget 10 min since Story 6.3). Full `windows-x64` (budget 55 since Story 6.3) and full `macos-arm64` (27.1 to 30.8 of 40 before the starters) are checked again as each starter lands. The per-starter figure skews high, because its 8 h basis includes scan time |
| Story 6.1 PR run, measured | near zero, as estimated: golden steps 1 s or less per probe job; full windows-arm64 at 89 percent of 40 min before any starter, raised to 45 (design log (nnn)) |
| Story 6.3 (Focus) | pytest jobs about 2 to 2.5 min (`test_starters.py`, about 110 s of single-worker dev PC time); each probe job up to 1.3 min for the two pending renders; `scan-full-windows-x64` about 1 to 2 min for the full-length renders and scans. Budgets raised first: fast windows-x64 45 to 50 min, full windows-x64 50 to 55, full android-arm64 5 to 10 (design log (ttt)) |
| Billed minutes | 0 (public repo, GitHub-hosted runners) |

Each story logs its PR run's measured times against its estimate in the design log.

## Git LFS and the goldens

Only the 48 kHz goldens (`golden/wav/`) are stored in Git LFS; GitHub Free gives a public repo 10 GiB of LFS storage and 10 GiB a month of download bandwidth (design log 2026-12-15 (mmm)). To keep that bandwidth for you:

- A plain clone downloads no golden: `.lfsconfig` excludes `golden/**` from fetch, and CI never fetches LFS.
- To listen to a golden, fetch only it: `git lfs pull --include "golden/wav/<stem>-48000.wav" --exclude ""` (the empty `--exclude` overrides the `.lfsconfig` exclude, which would otherwise win; confirm this on the dev PC at the first real sign-off).
- Keep the repo setting **Settings**, **General**, **Archives**, "Include Git LFS objects in archives" off.
