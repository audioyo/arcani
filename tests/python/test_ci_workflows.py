"""Structure of the fast and full CI workflows, presets, and platform pins.

Contract with .github/workflows/full.yml:

- Triggers exactly: `pull_request` with branches [main], `schedule` with one
  cron `0 3 * * *`, and `workflow_dispatch`.
- Jobs exactly: gate, windows-x64, windows-arm64, macos-arm64,
  android-build, android-arm64, contract-mustfail, hash-compare, verdict.
- runs-on (exact labels, no "or newer"): gate ubuntu-24.04, windows-x64
  windows-2025, windows-arm64 windows-11-arm, macos-arm64 macos-15,
  android-build ubuntu-24.04, android-arm64 ubuntu-24.04-arm,
  contract-mustfail ubuntu-24.04-arm, hash-compare ubuntu-24.04, verdict
  ubuntu-24.04. No `self-hosted` label anywhere in either workflow.
- Workflow-level `permissions` is exactly `contents: read` in both
  workflows. Only the gate job adds `actions: read` (its job-level
  permissions grant only read scopes, from contents and actions); no other
  job sets permissions beyond `contents: read`.
- `concurrency` has a group per ref (mentions github.ref or github.head_ref)
  and `cancel-in-progress` is an expression mentioning `pull_request`, so
  only pull request runs cancel each other.
- Every job other than gate depends on gate, directly or through another
  job; each job that needs gate directly (other than verdict) has an `if:`
  reading `needs.gate.outputs.run`. verdict has `if:` containing `always()`,
  needs every other job, and runs `tools/ci_verdict.py --needs` on
  `toJSON(needs)`. gate runs `tools/nightly_gate.py` with `--event`.
- windows-x64 and windows-arm64 use preset windows-clang-cl (windows-arm64
  reads the `windows_arm64` pins); macos-arm64 uses preset macos-appleclang
  and runs `xcode-select`; android-build reads `android_ndk` from
  toolchain.json, uses preset android-arm64, and runs
  tools/check_compile_flags.py and tools/check_engine_symbols.py;
  android-arm64 needs android-build. Each probe job (windows-x64,
  windows-arm64, macos-arm64, android-arm64) runs tools/hash_manifest.py
  with `--platform <job id>` and uploads artifact `hashprobe-<job id>`.
  hash-compare needs all four probe jobs and runs tools/hash_compare.py.
  contract-mustfail sets ARCANI_HASHPROBE_EXTRA_FLAGS with -ffp-contract=fast
  and runs `hash_compare.py --must-differ` (in one run step).
- ARCANI_HASHPROBE_EXTRA_FLAGS appears in no other job, nowhere in fast.yml,
  and in no preset. ARCANI_ENGINE_TEST_EXTRA_SOURCE appears in neither
  workflow.

Contract with both workflows (every job):

- The first step's `run` records the start time and contains
  `ARCANI_JOB_START` (for example `echo "ARCANI_JOB_START=$(date +%s)" >>
  "$GITHUB_ENV"`).
- One step uses `astral-sh/setup-uv@<sha>`.
- The last step has an `if:` containing `always()` and runs
  `tools/check_wall_time.py` with `--tier <fast|full>` (the workflow's tier),
  `--job <job id>`, and the recorded `ARCANI_JOB_START`.
- `timeout-minutes` is set.
- Every `uses:` (step or job level) is `owner/repo[/path]@<40 hex>`.

fast.yml keeps trigger `push` and exactly the jobs linux-x64 and windows-x64
(their `name:`, when set, equals the job id: the branch rule uses them).

fast.yml table checks (Story 0.3), in both jobs linux-x64 and windows-x64:

- The `actions/checkout` step has `with: fetch-depth: 0` (the table-log
  check needs the merge base with origin/main).
- A step whose `run` calls `tools/check_table_log.py` with `--base` and
  `git merge-base origin/main HEAD` comes before the step named
  "Configure, build, ctest".
- A step whose `run` calls `tools/check_row_coverage.py` comes after the
  step named "Python tests"; the wall-time step stays last.

fast.yml wording check (Story 0.4), in both jobs linux-x64 and windows-x64:
a step whose `run` calls `tools/check_wording.py` comes after the
`actions/checkout` step and before the step named "Configure, build, ctest".

CMakePresets.json gains configure presets `macos-appleclang` (condition
hostSystemName equals Darwin) and `android-arm64` (condition hostSystemName
equals Linux; toolchainFile, or cache CMAKE_TOOLCHAIN_FILE, is
`$env{ANDROID_NDK_ROOT}/build/cmake/android.toolchain.cmake`; cache
ANDROID_ABI arm64-v8a, ANDROID_PLATFORM `android-<api_level>` from
toolchain.json android_ndk, ARCANI_BUILD_TESTS OFF). cmake/Pins.cmake
mentions apple_clang, android_ndk, AppleClang, and ANDROID.
tests/hashprobe/CMakeLists.txt declares the ARCANI_HASHPROBE_EXTRA_FLAGS
cache variable.

Reference machine (Story 1.4): ARCANI_REFERENCE_MACHINE appears in no
workflow file (.github/workflows/*.yml and *.yaml) and not in
CMakePresets.json, so no CI job is ever the render speed reference machine.

Long-run jobs (Story 5.1, decision 5), all in full.yml:

- Jobs `long-<platform>-1` and `long-<platform>-2` for windows-x64
  (runs-on windows-2025), windows-arm64 (windows-11-arm), macos-arm64
  (macos-15), and android-arm64 (ubuntu-24.04-arm), and
  `long-continuous-44k` and `long-continuous-48k` (windows-2025).
- Every long job runs `arcani-longrun` on
  recipes/fixtures/valid/drift-8h-all-layers.json with `--manifest` and
  `--job <job id>`; a shard job runs it with both `--rate 44100` and
  `--rate 48000` and the shard bounds (drift_constants shard_bounds_s:
  shard 1 from bound 0 to bound 1, shard 2 from bound 1 to bound 2); a
  continuous job runs it with `--no-seek`, only its own rate, from 0 to the
  last bound. It uploads artifact `longrun-<job id>`, runs no pytest and no
  ctest, and is not a matrix job (no `strategy`).
- The android long jobs need android-build and download the
  `android-probe-binary` artifact, whose upload path in android-build
  includes tests/longrun/arcani-longrun. Every other long job needs gate
  directly, with the usual `if:` on needs.gate.outputs.run.
- hash-compare needs every probe job and every long job and runs
  `hash_compare.py --longrun`. verdict needs every job.
- Every long job is in ci/wall_time_budget.json tier full on its runner,
  its budget a positive multiple of 5 min (1.5 times the slowest PR run
  time, rounded up to 5 min, design log (jjj)) and its timeout-minutes twice
  the budget.
- ARCANI_TEST_STEP8_GAIN_DB (the store step 8 test hook, decision 7)
  appears in no workflow file and not in CMakePresets.json.
- Must-fails, on synthetic jobs and texts: a wrong shard, one rate, a
  seek-free shard, a seeked or half-session continuous render, a missing or
  off-grid budget, a timeout not twice it, and a workflow that sets the
  step 8 hook are each caught.

Render scans (Story 5.2), in full.yml:

- Job `scan-full-windows-x64` (runs-on windows-2025) needs gate directly,
  with the usual `if:` on needs.gate.outputs.run, has no `strategy` (no
  matrix), builds only `arcani-tapdump` and `arcani-render` (every
  `cmake --build` names its targets, and only those; Story 6.3 adds
  arcani-render), runs no ctest, and runs
  `uv run --locked pytest -n auto tests/python/test_render_scan.py
  --scan-tier full -k test_full_sweep`. Story 6.3: it also runs
  `uv run --locked pytest ... tests/python/test_starters.py --scan-tier full
  -k test_full_length` (the full-length final renders of the starters).
  verdict needs it (FULL_JOBS). It is in
  ci/wall_time_budget.json tier full on its runner, its budget a positive
  multiple of 5 min and its timeout-minutes twice the budget.
- `long-continuous-44k` and `long-continuous-48k` run arcani-longrun inside
  `uv run --locked python tools/scan_stream.py --recipe <8 h fixture> --rate
  R -- <arcani-longrun ...>` with `--finite-check` and `--pipe-out` added.
  The shard jobs run neither option nor tools/scan_stream.py.
- Story 6.3 budgets: full android-arm64 10 min (four starters rendered at
  two rates reach about 4.5 of the old 5) and fast windows-x64 50 min (38.1
  of the old 45 at worst), each timeout twice that.
- Must-fails, on synthetic jobs: a matrix, a missing `--scan-tier full`,
  another test file, no gate need, a full build, no starter step or one
  without its options, a continuous job without
  the scan wrapper or either option or with the wrong rate, and a shard job
  with any of them are each caught.

Golden records (Story 6.1, decisions 2, 4, and 6; docs/signal-spec.md,
Golden records):

- fast.yml and full.yml set top-level `env` `GIT_LFS_SKIP_SMUDGE` to "1"
  (string or integer 1). No `actions/checkout` step in any workflow has an
  `lfs` key, so no job fetches an LFS object. No workflow file mentions
  `golden_signoff` (no CI job signs off).
- Each probe job (windows-x64, windows-arm64, macos-arm64, android-arm64)
  runs `tools/golden_check.py render` with `--platform <job id>` and both
  `--golden-dir golden` (the starters, Story 6.3) and
  `--golden-dir tests/data/golden-selftest`, with an `--out` that is not
  under `golden/`, and uploads artifact `golden-<job id>` with
  `retention-days: 1`.
- android-build's `android-probe-binary` upload path includes
  build/android-arm64/cli/arcani-render, and its static-binary check step
  (the step whose `run` checks `statically linked`) checks
  build/android-arm64/cli/arcani-render; cli/CMakeLists.txt links
  arcani-render statically on Android (`if(ANDROID)` with
  `target_link_options(arcani-render PRIVATE -static)`).
- hash-compare downloads the artifacts with `pattern: golden-*` and runs
  `golden_check.py compare` with both `--golden-dir golden` and
  `--golden-dir tests/data/golden-selftest`, `golden_check.py pointers`, and
  `golden_check.py unchanged`.
- The golden steps add no job: the job list above is unchanged.
- Must-fails, on synthetic texts: a checkout with `lfs: true`, a workflow
  without the skip-smudge variable, a workflow that runs the sign-off tool,
  a render step writing under golden/, and a render, compare, or unchanged
  command without either golden directory are each caught.

Gate evidence (Story 6.7), in full.yml and tests/cpp/CMakeLists.txt:

- windows-x64 uploads artifact `evidence-windows-x64` with exactly
  catch2.xml and pytest.xml at its top level; scan-full-windows-x64 uploads
  `evidence-scan-full-windows-x64` with sweep.xml (the test_render_scan.py
  run) and starters.xml (the test_starters.py run). Each pytest run writes
  its file with `--junitxml`. The Catch2 file comes from the ctest entry
  arcani_tests, which runs with the reporters `console` and
  `junit::out=<absolute path>` (it starts with a CMake directory variable).
- hash-compare uploads `evidence-golden`, only the four golden manifests,
  each as golden-<platform>/manifest.json.
- Every evidence upload has an `if:` with `!cancelled()`, so a failed test
  leaves its evidence, and no `retention-days` (the default), while the
  `golden-*` uploads stay at 1 day (above).
- An upload keeps the paths below the deepest folder its `path` entries
  share, so the entries are one folder, or files of one folder.
- An upload comes after every step that writes one of its files.
- Must-fails, on synthetic jobs: no upload, an upload before such a step, a skipped upload, a retention
  set, a missing or misnamed file, files of two folders, two runs writing
  one file, and golden WAVs in the evidence are each caught.

YAML 1.1 parses the `on:` key as Python True; both spellings are handled.
"""

import json
import re
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKFLOWS = REPO_ROOT / ".github" / "workflows"
BUDGET = REPO_ROOT / "ci" / "wall_time_budget.json"
LONG_PLATFORM_RUNNERS = {
    "windows-x64": "windows-2025",
    "windows-arm64": "windows-11-arm",
    "macos-arm64": "macos-15",
    "android-arm64": "ubuntu-24.04-arm",
}
LONG_SHARD_JOBS = [f"long-{p}-{i}" for p in LONG_PLATFORM_RUNNERS for i in (1, 2)]
LONG_CONTINUOUS_JOBS = {"long-continuous-44k": 44100, "long-continuous-48k": 48000}
LONG_JOBS = LONG_SHARD_JOBS + list(LONG_CONTINUOUS_JOBS)
SCAN_JOB = "scan-full-windows-x64"
FULL_JOBS = ["gate", "windows-x64", "windows-arm64", "macos-arm64", "android-build",
             "android-arm64", "contract-mustfail", "hash-compare", "verdict"] + LONG_JOBS + [SCAN_JOB]
RUNS_ON = {
    "gate": "ubuntu-24.04",
    "windows-x64": "windows-2025",
    "windows-arm64": "windows-11-arm",
    "macos-arm64": "macos-15",
    "android-build": "ubuntu-24.04",
    "android-arm64": "ubuntu-24.04-arm",
    "contract-mustfail": "ubuntu-24.04-arm",
    "hash-compare": "ubuntu-24.04",
    "verdict": "ubuntu-24.04",
    **{f"long-{p}-{i}": label for p, label in LONG_PLATFORM_RUNNERS.items() for i in (1, 2)},
    "long-continuous-44k": "windows-2025",
    "long-continuous-48k": "windows-2025",
    SCAN_JOB: "windows-2025",
}
PROBE_JOBS = ["windows-x64", "windows-arm64", "macos-arm64", "android-arm64"]
TIERS = {"fast.yml": "fast", "full.yml": "full"}
USES_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$")


def raw(name):
    path = WORKFLOWS / name
    assert path.is_file(), f"missing {path}"
    return path.read_text(encoding="utf-8")


def load(name):
    return yaml.safe_load(raw(name))


def triggers(wf):
    if "on" in wf:
        return wf["on"]
    assert True in wf, f"workflow has no on: key: {sorted(map(str, wf))}"
    return wf[True]


def job_text(job):
    return yaml.safe_dump(job, sort_keys=False, width=10_000)


def runs(job):
    return [s["run"] for s in job.get("steps", []) if isinstance(s.get("run"), str)]


def as_list(value):
    if value is None:
        return []
    return [value] if isinstance(value, str) else list(value)


def all_uses(wf):
    for job_id, job in wf["jobs"].items():
        if "uses" in job:
            yield job_id, job["uses"]
        for step in job.get("steps", []):
            if "uses" in step:
                yield job_id, step["uses"]


both = pytest.mark.parametrize("name", ["fast.yml", "full.yml"])


# ---------------------------------------------------------------- full.yml


def test_full_triggers():
    on = triggers(load("full.yml"))
    assert set(on) == {"pull_request", "schedule", "workflow_dispatch"}, on
    assert on["pull_request"]["branches"] == ["main"], on["pull_request"]
    assert on["schedule"] == [{"cron": "0 3 * * *"}], on["schedule"]


def test_full_jobs_exact():
    assert set(load("full.yml")["jobs"]) == set(FULL_JOBS)


@pytest.mark.parametrize("job_id, label", sorted(RUNS_ON.items()))
def test_full_runner_labels(job_id, label):
    assert load("full.yml")["jobs"][job_id]["runs-on"] == label


@both
def test_no_self_hosted_runner(name):
    assert "self-hosted" not in raw(name).lower()


def test_verdict_always_runs_and_needs_every_job():
    job = load("full.yml")["jobs"]["verdict"]
    assert "always()" in str(job.get("if", "")), job.get("if")
    assert set(as_list(job.get("needs"))) == set(FULL_JOBS) - {"verdict"}
    assert any("tools/ci_verdict.py" in r and "--needs" in r for r in runs(job)), runs(job)
    assert "toJSON(needs)" in job_text(job)


def test_every_job_depends_on_gate():
    jobs = load("full.yml")["jobs"]

    def ancestors(job_id, seen=None):
        seen = set() if seen is None else seen
        for parent in as_list(jobs[job_id].get("needs")):
            if parent not in seen:
                seen.add(parent)
                ancestors(parent, seen)
        return seen

    for job_id in jobs:
        if job_id == "gate":
            continue
        assert "gate" in ancestors(job_id), job_id
        if "gate" in as_list(jobs[job_id].get("needs")) and job_id != "verdict":
            assert "needs.gate.outputs.run" in str(jobs[job_id].get("if", "")), (
                job_id, jobs[job_id].get("if"))


def test_gate_runs_nightly_gate():
    job = load("full.yml")["jobs"]["gate"]
    assert any("tools/nightly_gate.py" in r and "--event" in r for r in runs(job)), runs(job)


@both
def test_uses_pinned_by_full_sha(name):
    found = list(all_uses(load(name)))
    assert found, f"{name} uses no actions"
    for job_id, uses in found:
        assert USES_RE.match(uses.strip()), f"{name} {job_id}: {uses}"


@both
def test_workflow_permissions_read_only(name):
    wf = load(name)
    assert wf.get("permissions") == {"contents": "read"}, wf.get("permissions")
    for job_id, job in wf["jobs"].items():
        perms = job.get("permissions")
        if name == "full.yml" and job_id == "gate":
            assert isinstance(perms, dict) and perms.get("actions") == "read", perms
            assert set(perms) <= {"contents", "actions"}, perms
            assert all(v == "read" for v in perms.values()), perms
        else:
            assert perms in (None, {"contents": "read"}), (name, job_id, perms)


def test_full_concurrency_cancels_pull_requests_only():
    conc = load("full.yml").get("concurrency")
    assert isinstance(conc, dict), conc
    group = str(conc.get("group", ""))
    assert "github.ref" in group or "github.head_ref" in group, group
    cancel = conc.get("cancel-in-progress")
    assert isinstance(cancel, str) and "pull_request" in cancel, cancel


def test_windows_jobs_use_clang_cl_preset():
    jobs = load("full.yml")["jobs"]
    for job_id in ("windows-x64", "windows-arm64"):
        assert re.search(r"--preset[ =]windows-clang-cl\b", job_text(jobs[job_id])), job_id
    assert "windows_arm64" in job_text(jobs["windows-arm64"])


def test_macos_job_uses_appleclang_preset_and_pinned_xcode():
    text = job_text(load("full.yml")["jobs"]["macos-arm64"])
    assert re.search(r"--preset[ =]macos-appleclang\b", text), text
    assert "xcode-select" in text, text


def test_android_build_job():
    job = load("full.yml")["jobs"]["android-build"]
    text = job_text(job)
    assert re.search(r"--preset[ =]android-arm64\b", text), text
    assert "android_ndk" in text, text
    assert any("tools/check_compile_flags.py" in r for r in runs(job)), runs(job)
    assert any("tools/check_engine_symbols.py" in r for r in runs(job)), runs(job)


def test_android_run_job_needs_build():
    job = load("full.yml")["jobs"]["android-arm64"]
    assert "android-build" in as_list(job.get("needs"))


@pytest.mark.parametrize("job_id", PROBE_JOBS)
def test_probe_jobs_write_and_upload_manifest(job_id):
    job = load("full.yml")["jobs"][job_id]
    assert any("tools/hash_manifest.py" in r and re.search(rf"--platform[ =]{job_id}\b", r)
               for r in runs(job)), runs(job)
    assert f"hashprobe-{job_id}" in job_text(job)


def test_hash_compare_job():
    job = load("full.yml")["jobs"]["hash-compare"]
    assert set(PROBE_JOBS) <= set(as_list(job.get("needs"))), job.get("needs")
    assert any("tools/hash_compare.py" in r for r in runs(job)), runs(job)


def test_contract_mustfail_job():
    job = load("full.yml")["jobs"]["contract-mustfail"]
    text = job_text(job)
    assert "ARCANI_HASHPROBE_EXTRA_FLAGS" in text, text
    assert "-ffp-contract=fast" in text, text
    assert any("hash_compare.py" in r and "--must-differ" in r for r in runs(job)), runs(job)


def test_extra_flags_only_in_contract_mustfail():
    wf = load("full.yml")
    for job_id, job in wf["jobs"].items():
        if job_id != "contract-mustfail":
            assert "ARCANI_HASHPROBE_EXTRA_FLAGS" not in job_text(job), job_id
    top = {k: v for k, v in wf.items() if k != "jobs"}
    assert "ARCANI_HASHPROBE_EXTRA_FLAGS" not in yaml.safe_dump(top)
    assert "ARCANI_HASHPROBE_EXTRA_FLAGS" not in raw("fast.yml")
    presets = (REPO_ROOT / "CMakePresets.json").read_text(encoding="utf-8")
    assert "ARCANI_HASHPROBE_EXTRA_FLAGS" not in presets


@both
def test_engine_fault_injection_stays_out(name):
    assert "ARCANI_ENGINE_TEST_EXTRA_SOURCE" not in raw(name)


# ------------------------------------------------------- every job, both


def job_params():
    out = []
    for name in ("fast.yml", "full.yml"):
        path = WORKFLOWS / name
        jobs = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"] if path.is_file() else {}
        out += [(name, job_id) for job_id in jobs] or [(name, "<no jobs>")]
    return out


@pytest.mark.parametrize("name, job_id", job_params())
def test_job_records_start_first(name, job_id):
    steps = load(name)["jobs"][job_id]["steps"]
    assert "ARCANI_JOB_START" in str(steps[0].get("run", "")), steps[0]


@pytest.mark.parametrize("name, job_id", job_params())
def test_job_sets_up_uv(name, job_id):
    steps = load(name)["jobs"][job_id]["steps"]
    assert any(str(s.get("uses", "")).startswith("astral-sh/setup-uv@") for s in steps), job_id


@pytest.mark.parametrize("name, job_id", job_params())
def test_job_checks_wall_time_last(name, job_id):
    last = load(name)["jobs"][job_id]["steps"][-1]
    assert "always()" in str(last.get("if", "")), last
    text = str(last.get("run", ""))
    assert "tools/check_wall_time.py" in text, text
    assert re.search(rf"--tier[ =]{TIERS[name]}\b", text), text
    assert re.search(rf"--job[ =]{re.escape(job_id)}(?![\w-])", text), text
    assert "ARCANI_JOB_START" in text, text


@pytest.mark.parametrize("name, job_id", job_params())
def test_job_sets_timeout(name, job_id):
    job = load(name)["jobs"][job_id]
    assert isinstance(job.get("timeout-minutes"), int) and job["timeout-minutes"] > 0, job_id


# ---------------------------------------------------------------- fast.yml


def test_fast_keeps_trigger_and_jobs():
    wf = load("fast.yml")
    assert "push" in triggers(wf)
    assert set(wf["jobs"]) == {"linux-x64", "windows-x64"}
    for job_id, job in wf["jobs"].items():
        assert job.get("name", job_id) == job_id


# ----------------------------------------------------------- presets, pins


def load_presets():
    data = json.loads((REPO_ROOT / "CMakePresets.json").read_text(encoding="utf-8"))
    return {p["name"]: p for p in data["configurePresets"]}


def resolved(presets, name):
    """Returns (preset, merged cache variables) following inherits."""
    preset = presets[name]
    cache = {}
    for parent in reversed(as_list(preset.get("inherits"))):
        cache.update(resolved(presets, parent)[1])
    for key, value in preset.get("cacheVariables", {}).items():
        cache[key] = value["value"] if isinstance(value, dict) else value
    return preset, cache


def condition_host(preset):
    cond = preset.get("condition", {})
    assert cond.get("type") == "equals" and cond.get("lhs") == "${hostSystemName}", cond
    return cond.get("rhs")


def test_macos_preset():
    presets = load_presets()
    assert "macos-appleclang" in presets, sorted(presets)
    assert condition_host(presets["macos-appleclang"]) == "Darwin"


def test_android_preset():
    presets = load_presets()
    assert "android-arm64" in presets, sorted(presets)
    preset, cache = resolved(presets, "android-arm64")
    assert condition_host(preset) == "Linux"
    toolchain_file = preset.get("toolchainFile") or cache.get("CMAKE_TOOLCHAIN_FILE", "")
    assert toolchain_file.startswith("$env{ANDROID_NDK_ROOT}"), toolchain_file
    assert toolchain_file.endswith("build/cmake/android.toolchain.cmake"), toolchain_file
    api = json.loads((REPO_ROOT / "toolchain.json").read_text(encoding="utf-8"))["android_ndk"]["api_level"]
    assert cache.get("ANDROID_ABI") == "arm64-v8a", cache
    assert cache.get("ANDROID_PLATFORM") == f"android-{api}", cache
    assert str(cache.get("ARCANI_BUILD_TESTS")).upper() == "OFF", cache


def test_pins_cmake_covers_new_platforms():
    text = (REPO_ROOT / "cmake" / "Pins.cmake").read_text(encoding="utf-8")
    for needle in ("apple_clang", "android_ndk", "AppleClang", "ANDROID"):
        assert needle in text, needle


def test_hashprobe_declares_extra_flags_variable():
    path = REPO_ROOT / "tests" / "hashprobe" / "CMakeLists.txt"
    assert path.is_file(), f"missing {path}"
    text = path.read_text(encoding="utf-8")
    assert "arcani-hashprobe" in text
    assert "ARCANI_HASHPROBE_EXTRA_FLAGS" in text


# ------------------------------------------------------ fast.yml table checks

FAST_JOBS = ["linux-x64", "windows-x64"]


def step_index(steps, predicate, what):
    found = [i for i, s in enumerate(steps) if predicate(s)]
    assert found, f"no step {what}"
    return found[0]


def runs_tool(tool):
    return lambda s: tool in str(s.get("run", ""))


def named(name):
    return lambda s: s.get("name") == name


@pytest.mark.parametrize("job_id", FAST_JOBS)
def test_fast_checkout_fetches_full_history(job_id):
    steps = load("fast.yml")["jobs"][job_id]["steps"]
    checkout = [s for s in steps if str(s.get("uses", "")).startswith("actions/checkout@")]
    assert len(checkout) == 1, checkout
    assert (checkout[0].get("with") or {}).get("fetch-depth") == 0, checkout[0]


@pytest.mark.parametrize("job_id", FAST_JOBS)
def test_fast_table_log_check_runs_before_build(job_id):
    steps = load("fast.yml")["jobs"][job_id]["steps"]
    at = step_index(steps, runs_tool("tools/check_table_log.py"), "running check_table_log.py")
    text = str(steps[at]["run"])
    assert "--base" in text, text
    assert "git merge-base origin/main HEAD" in text, text
    build = step_index(steps, named("Configure, build, ctest"), "named Configure, build, ctest")
    checkout = step_index(steps, lambda s: str(s.get("uses", "")).startswith("actions/checkout@"),
                          "using actions/checkout")
    assert checkout < at < build, (checkout, at, build)


@pytest.mark.parametrize("job_id", FAST_JOBS)
def test_fast_coverage_check_runs_after_pytest(job_id):
    steps = load("fast.yml")["jobs"][job_id]["steps"]
    at = step_index(steps, runs_tool("tools/check_row_coverage.py"), "running check_row_coverage.py")
    pytest_step = step_index(steps, named("Python tests"), "named Python tests")
    build = step_index(steps, named("Configure, build, ctest"), "named Configure, build, ctest")
    assert build < pytest_step < at < len(steps) - 1, (build, pytest_step, at, len(steps))
    assert "tools/check_wall_time.py" in str(steps[-1].get("run", "")), steps[-1]


# ---------------------------------------------------- fast.yml wording check


@pytest.mark.parametrize("job_id", FAST_JOBS)
def test_fast_wording_check_runs_before_build(job_id):
    steps = load("fast.yml")["jobs"][job_id]["steps"]
    at = step_index(steps, runs_tool("tools/check_wording.py"), "running check_wording.py")
    build = step_index(steps, named("Configure, build, ctest"), "named Configure, build, ctest")
    checkout = step_index(steps, lambda s: str(s.get("uses", "")).startswith("actions/checkout@"),
                          "using actions/checkout")
    assert checkout < at < build, (checkout, at, build)


# ------------------------------------------- reference machine (Story 1.4)

REFERENCE_ENV = "ARCANI_REFERENCE_MACHINE"


def workflow_texts():
    files = sorted(WORKFLOWS.glob("*.yml")) + sorted(WORKFLOWS.glob("*.yaml"))
    return {f.name: f.read_text(encoding="utf-8") for f in files}


def sets_reference_machine(text):
    """True when a workflow or preset text names the reference machine variable at all."""
    return REFERENCE_ENV in text


def test_no_workflow_or_preset_sets_the_reference_machine():
    """Render speed is checked on the dev PC only; no CI job may claim to be it."""
    texts = workflow_texts()
    assert {"fast.yml", "full.yml"} <= set(texts), sorted(texts)
    for name, text in texts.items():
        assert not sets_reference_machine(text), f"{name} mentions {REFERENCE_ENV}"
    presets = (REPO_ROOT / "CMakePresets.json").read_text(encoding="utf-8")
    assert not sets_reference_machine(presets), f"CMakePresets.json mentions {REFERENCE_ENV}"


@pytest.mark.parametrize("addition", [
    f"\nenv:\n  {REFERENCE_ENV}: '1'\n",
    f"\n      - run: echo \"{REFERENCE_ENV}=1\" >> \"$GITHUB_ENV\"\n",
    f"\n        env:\n          {REFERENCE_ENV}: 1\n",
])
def test_reference_machine_check_catches_a_workflow_that_sets_it(addition):
    assert sets_reference_machine(raw("fast.yml") + addition)


# ------------------------------------------------ long-run jobs (Story 5.1)

DRIFT = json.loads((REPO_ROOT / "tests" / "data" / "signal_spec_vectors.json").read_text(encoding="utf-8"))[
    "drift_constants"]
LONG_FIXTURE = "recipes/fixtures/valid/drift-8h-all-layers.json"
STEP8_ENV = "ARCANI_TEST_STEP8_GAIN_DB"


def longrun_runs(job):
    return [r for r in runs(job) if "arcani-longrun" in r]


def option_values(text, option):
    return [float(v) for v in re.findall(rf"{re.escape(option)}[ =]+([0-9.]+)", text)]


def test_long_job_lists_match_the_drift_constants():
    assert DRIFT["fixture_8h"] == Path(LONG_FIXTURE).name
    assert len(DRIFT["shard_bounds_s"]) == 3
    assert set(LONG_CONTINUOUS_JOBS.values()) == {44100, 48000}


@pytest.mark.parametrize("job_id", LONG_JOBS)
def test_long_job_runs_the_longrun_tool_with_a_manifest(job_id):
    jobs = load("full.yml")["jobs"]
    assert job_id in jobs, f"full.yml has no job {job_id}"
    job = jobs[job_id]
    found = longrun_runs(job)
    assert found, (job_id, runs(job))
    text = "\n".join(found)
    assert LONG_FIXTURE in text or Path(LONG_FIXTURE).name in text, text
    assert "--manifest" in text, text
    assert re.search(rf"--job[ =]+{re.escape(job_id)}(?![\w-])", text), text


def shard_problems(job, shard):
    """Problems of a shard job: both rates, the shard bounds of drift_constants, seek."""
    text = "\n".join(longrun_runs(job))
    bounds = [float(b) for b in DRIFT["shard_bounds_s"]]
    p = []
    if sorted(set(option_values(text, "--rate"))) != [44100.0, 48000.0]:
        p.append(f"rates {option_values(text, '--rate')}")
    if set(option_values(text, "--start-s")) != {bounds[shard - 1]}:
        p.append(f"start {option_values(text, '--start-s')}")
    if set(option_values(text, "--end-s")) != {bounds[shard]}:
        p.append(f"end {option_values(text, '--end-s')}")
    if "--no-seek" in text:
        p.append("--no-seek in a shard job")
    return p


def continuous_problems(job, rate):
    """Problems of a continuous job: no seek, its own rate only, the whole session."""
    text = "\n".join(longrun_runs(job))
    bounds = [float(b) for b in DRIFT["shard_bounds_s"]]
    p = []
    if "--no-seek" not in text:
        p.append("no --no-seek")
    if set(option_values(text, "--rate")) != {float(rate)}:
        p.append(f"rates {option_values(text, '--rate')}")
    if set(option_values(text, "--start-s")) != {bounds[0]}:
        p.append(f"start {option_values(text, '--start-s')}")
    if set(option_values(text, "--end-s")) != {bounds[-1]}:
        p.append(f"end {option_values(text, '--end-s')}")
    return p


def synthetic_long_job(lines):
    return {"steps": [{"run": line} for line in lines]}


def longrun_line(rate, start, end, *extra):
    return (f"build/x/tests/longrun/arcani-longrun {LONG_FIXTURE} --rate {rate} --start-s {start} --end-s {end} "
            + " ".join(extra) + " --manifest out/manifest-%d.json --job long-x" % rate)


@pytest.mark.parametrize("job_id", LONG_SHARD_JOBS)
def test_long_shard_job_renders_its_shard_at_both_rates(job_id):
    job = load("full.yml")["jobs"][job_id]
    assert not shard_problems(job, int(job_id.rsplit("-", 1)[1])), (job_id, longrun_runs(job))


@pytest.mark.parametrize("job_id", sorted(LONG_CONTINUOUS_JOBS))
def test_long_continuous_job_renders_the_whole_session_without_seek(job_id):
    job = load("full.yml")["jobs"][job_id]
    assert not continuous_problems(job, LONG_CONTINUOUS_JOBS[job_id]), (job_id, longrun_runs(job))


def test_shard_and_continuous_checks_pass_good_jobs_and_catch_doctored_ones():
    b = DRIFT["shard_bounds_s"]
    good = synthetic_long_job([longrun_line(44100, b[1], b[2]), longrun_line(48000, b[1], b[2])])
    assert not shard_problems(good, 2)
    # Must fail: the wrong shard, one rate only, a seek-free shard.
    assert shard_problems(good, 1)
    assert shard_problems(synthetic_long_job([longrun_line(44100, b[1], b[2])]), 2)
    assert shard_problems(synthetic_long_job([longrun_line(44100, b[1], b[2], "--no-seek"),
                                              longrun_line(48000, b[1], b[2], "--no-seek")]), 2)
    cont = synthetic_long_job([longrun_line(48000, b[0], b[2], "--no-seek")])
    assert not continuous_problems(cont, 48000)
    # Must fail: the other rate, a seeked render, half the session.
    assert continuous_problems(cont, 44100)
    assert continuous_problems(synthetic_long_job([longrun_line(48000, b[0], b[2])]), 48000)
    assert continuous_problems(synthetic_long_job([longrun_line(48000, b[0], b[1], "--no-seek")]), 48000)


@pytest.mark.parametrize("job_id", LONG_JOBS)
def test_long_job_uploads_its_manifest_and_runs_no_tests(job_id):
    job = load("full.yml")["jobs"][job_id]
    uploads = [s for s in job.get("steps", []) if str(s.get("uses", "")).startswith("actions/upload-artifact@")]
    assert any((s.get("with") or {}).get("name") == f"longrun-{job_id}" for s in uploads), uploads
    for r in runs(job):
        assert "pytest" not in r, (job_id, r)
        assert "ctest" not in r, (job_id, r)
    assert "strategy" not in job, (job_id, job.get("strategy"))


@pytest.mark.parametrize("job_id", [j for j in LONG_SHARD_JOBS if "android" in j])
def test_android_long_jobs_use_the_static_binary(job_id):
    jobs = load("full.yml")["jobs"]
    job = jobs[job_id]
    assert "android-build" in as_list(job.get("needs")), job.get("needs")
    downloads = [s for s in job.get("steps", []) if str(s.get("uses", "")).startswith("actions/download-artifact@")]
    assert any((s.get("with") or {}).get("name") == "android-probe-binary" for s in downloads), downloads
    build = jobs["android-build"]
    uploads = [s for s in build.get("steps", [])
               if (s.get("with") or {}).get("name") == "android-probe-binary"]
    assert len(uploads) == 1, uploads
    assert "tests/longrun/arcani-longrun" in str(uploads[0]["with"].get("path", "")), uploads[0]


@pytest.mark.parametrize("job_id", [j for j in LONG_JOBS if "android" not in j])
def test_other_long_jobs_need_gate(job_id):
    job = load("full.yml")["jobs"][job_id]
    assert "gate" in as_list(job.get("needs")), job.get("needs")
    assert "needs.gate.outputs.run" in str(job.get("if", "")), job.get("if")


def test_hash_compare_joins_the_long_jobs():
    job = load("full.yml")["jobs"]["hash-compare"]
    assert set(PROBE_JOBS + LONG_JOBS) <= set(as_list(job.get("needs"))), job.get("needs")
    assert any("hash_compare.py" in r and "--longrun" in r for r in runs(job)), runs(job)


def test_a_long_job_failure_does_not_hide_the_probe_compare():
    # Story 5.1 review 1 (E12, E13): hash-compare runs whenever the four probe
    # jobs succeeded, whatever the long jobs did, and each compare step runs
    # even when the other one failed. verdict still fails the run.
    job = load("full.yml")["jobs"]["hash-compare"]
    cond = str(job.get("if", ""))
    assert "!cancelled()" in cond, cond
    for probe in PROBE_JOBS:
        assert f"needs.{probe}.result == 'success'" in cond, (probe, cond)
    for long_job in LONG_JOBS:
        assert long_job not in cond, (long_job, cond)
    compares = [s for s in job["steps"] if "hash_compare.py" in str(s.get("run", ""))]
    assert len(compares) == 2, compares
    later = compares[1]
    assert "!cancelled()" in str(later.get("if", "")), later


def names_step8_hook(text):
    return STEP8_ENV in text


def test_no_workflow_or_preset_names_the_step8_hook():
    texts = workflow_texts()
    assert {"fast.yml", "full.yml"} <= set(texts), sorted(texts)
    for name, text in texts.items():
        assert not names_step8_hook(text), f"{name} mentions {STEP8_ENV}"
    presets = (REPO_ROOT / "CMakePresets.json").read_text(encoding="utf-8")
    assert not names_step8_hook(presets), f"CMakePresets.json mentions {STEP8_ENV}"


@pytest.mark.parametrize("addition", [
    f"\nenv:\n  {STEP8_ENV}: '0.00'\n",
    f"\n      - run: echo \"{STEP8_ENV}=0.00\" >> \"$GITHUB_ENV\"\n",
])
def test_step8_hook_check_catches_a_workflow_that_sets_it(addition):
    assert names_step8_hook(raw("full.yml") + addition)


def budget_problems(table, jobs, job_ids):
    """Each job in the full budget table on its runner, its budget a multiple of 5 min, its timeout twice it."""
    p = []
    for job_id in job_ids:
        entry = table.get(job_id)
        if entry is None:
            p.append(f"{job_id}: not in ci/wall_time_budget.json tier full")
            continue
        if entry.get("budget_minutes", 0) <= 0 or entry["budget_minutes"] % 5 != 0:
            p.append(f"{job_id}: budget {entry.get('budget_minutes')} not a positive multiple of 5 min")
        if job_id in jobs:
            if entry.get("runner") != jobs[job_id].get("runs-on"):
                p.append(f"{job_id}: runner {entry.get('runner')} vs {jobs[job_id].get('runs-on')}")
            if jobs[job_id].get("timeout-minutes") != 2 * entry.get("budget_minutes", 0):
                p.append(f"{job_id}: timeout {jobs[job_id].get('timeout-minutes')} is not twice the budget")
        else:
            p.append(f"{job_id}: not in full.yml")
    return p


def test_long_jobs_have_budgets_and_twice_timeouts():
    table = json.loads(BUDGET.read_text(encoding="utf-8"))["tiers"]["full"]
    jobs = load("full.yml")["jobs"]
    assert not budget_problems(table, jobs, LONG_JOBS)


def test_budget_check_catches_a_missing_or_mismatched_long_job():
    good_table = {"long-x": {"budget_minutes": 25, "runner": "windows-2025"}}
    good_jobs = {"long-x": {"runs-on": "windows-2025", "timeout-minutes": 50}}
    assert not budget_problems(good_table, good_jobs, ["long-x"])
    # Must fail: no entry, a budget off the 5 min grid, a timeout not twice it, another runner.
    assert budget_problems({}, good_jobs, ["long-x"])
    assert budget_problems({"long-x": {"budget_minutes": 23, "runner": "windows-2025"}},
                           {"long-x": {"runs-on": "windows-2025", "timeout-minutes": 46}}, ["long-x"])
    assert budget_problems(good_table, {"long-x": {"runs-on": "windows-2025", "timeout-minutes": 25}}, ["long-x"])
    assert budget_problems(good_table, {"long-x": {"runs-on": "macos-15", "timeout-minutes": 50}}, ["long-x"])


# ------------------------------------------------ render scans (Story 5.2)


def joined(text):
    """A run text with shell line continuations (backslash or backtick) joined."""
    return re.sub(r"[\\`][ \t]*\r?\n[ \t]*", " ", text)


# The full-tier runs of the scan job: (test file, the only tests selected). Story 6.3 adds the second.
SCAN_RUNS = (("test_render_scan.py", "test_full_sweep"), ("test_starters.py", "test_full_length"))
SCAN_TARGETS = {"arcani-tapdump", "arcani-render"}


def scan_job_problems(job):
    """Problems of the full-tier scan job."""
    p = []
    if "strategy" in job:
        p.append("a matrix (strategy)")
    if "gate" not in as_list(job.get("needs")):
        p.append(f"needs {job.get('needs')}, not gate")
    if "needs.gate.outputs.run" not in str(job.get("if", "")):
        p.append(f"if {job.get('if')!r} does not read needs.gate.outputs.run")
    texts = [joined(r) for r in runs(job)]
    pytest_runs = [line for t in texts for line in t.splitlines() if "pytest" in line]
    # Only the full-length tests: the other tests of each module already run in every pytest job.
    for module, selection in SCAN_RUNS:
        found = [t for t in pytest_runs if "uv run --locked pytest" in t and f"tests/python/{module}" in t]
        if not any(re.search(r"--scan-tier[ =]full\b", t) for t in found):
            p.append(f"no `uv run --locked pytest tests/python/{module} --scan-tier full`: {pytest_runs}")
        if not found or not all(re.search(rf"-k[ =]['\"]?{selection}\b", t) for t in found):
            p.append(f"no `-k {selection}` selection for {module}: {pytest_runs}")
    builds = [line for t in texts for line in t.splitlines()
              if re.search(r"cmake\b.*--build", line) or "--workflow" in line]
    built = set()
    for line in builds:
        targets = {x for m in re.finditer(r"--target[ =]+((?:(?!-)\S+[ \t]*)+)", line) for x in m.group(1).split()}
        if not targets or not targets <= SCAN_TARGETS or "--workflow" in line:
            p.append(f"a build of more than {sorted(SCAN_TARGETS)}: {line}")
        built |= targets
    if "arcani-tapdump" not in built:
        p.append("no cmake --build of arcani-tapdump")
    if any("ctest" in t for t in texts):
        p.append("runs ctest")
    return p


def scan_wrapped(job):
    """Run steps that start arcani-longrun (a step that only builds the target is not a render)."""
    return [joined(r) for r in runs(job)
            if "arcani-longrun" in r and "arcani-longrun" in r.replace("--target arcani-longrun", "")]


def continuous_scan_problems(job, rate):
    """Problems of a continuous job's scan: longrun under tools/scan_stream.py, both options, its rate."""
    texts = scan_wrapped(job)
    if not texts:
        return ["no arcani-longrun run"]
    p = []
    for t in texts:
        at = t.find("tools/scan_stream.py")
        lr = t.find("arcani-longrun")
        if at < 0 or not 0 <= t.rfind("uv run --locked python", 0, at) < at:
            p.append(f"arcani-longrun not run by `uv run --locked python tools/scan_stream.py`: {t}")
            continue
        if not at < lr:
            p.append(f"tools/scan_stream.py does not wrap arcani-longrun: {t}")
            continue
        wrapper, inner = t[at:lr], t[lr:]
        if not re.search(rf"--rate[ =]+{rate}\b", wrapper):
            p.append(f"scan_stream.py without --rate {rate}: {wrapper}")
        if not re.search(r"--recipe[ =]+\S*drift-8h-all-layers\.json", wrapper):
            p.append(f"scan_stream.py without --recipe of the 8 h fixture: {wrapper}")
        for option in ("--finite-check", "--pipe-out"):
            if not re.search(rf"{option}(?![\w-])", inner):
                p.append(f"arcani-longrun without {option}")
    return p


def shard_scan_problems(job):
    p = []
    for t in scan_wrapped(job):
        for needle in ("tools/scan_stream.py", "--finite-check", "--pipe-out"):
            if needle in t:
                p.append(f"a shard job with {needle}")
    return p


def test_scan_job_runs_the_full_tier_render_scan():
    jobs = load("full.yml")["jobs"]
    assert SCAN_JOB in jobs, f"full.yml has no job {SCAN_JOB}"
    assert not scan_job_problems(jobs[SCAN_JOB]), scan_job_problems(jobs[SCAN_JOB])


def test_scan_job_has_a_budget_and_twice_timeout():
    table = json.loads(BUDGET.read_text(encoding="utf-8"))["tiers"]["full"]
    jobs = load("full.yml")["jobs"]
    assert not budget_problems(table, jobs, [SCAN_JOB])
    assert table[SCAN_JOB]["multiplier"] == 2 and table[SCAN_JOB]["runs_per_month"] == 45, table[SCAN_JOB]


def test_scan_job_check_catches_doctored_jobs():
    good = {"needs": "gate", "if": "needs.gate.outputs.run == 'true'", "runs-on": "windows-2025", "steps": [
        {"run": "cmake --build --preset windows-clang-cl --target arcani-tapdump"},
        {"run": "uv run --locked pytest -n auto tests/python/test_render_scan.py --scan-tier full -k test_full_sweep"},
        {"run": "uv run --locked pytest -n auto tests/python/test_starters.py --scan-tier full -k test_full_length"}]}
    assert not scan_job_problems(good)

    def doctored(**change):
        job = json.loads(json.dumps(good))
        job.update(change)
        return job

    assert scan_job_problems(doctored(strategy={"matrix": {"rate": [44100, 48000]}}))
    assert scan_job_problems(doctored(needs="windows-x64"))
    assert scan_job_problems(doctored(**{"if": "always()"}))
    steps = good["steps"]

    def swapped(i, old, new):
        assert old in steps[i]["run"], (i, old)
        return doctored(steps=[dict(s, run=s["run"].replace(old, new)) if k == i else s for k, s in enumerate(steps)])

    # Each of the two pytest runs, the sweep and (Story 6.3) the starters.
    for i, (module, selection) in enumerate(SCAN_RUNS, start=1):
        assert scan_job_problems(swapped(i, " --scan-tier full", ""))
        assert scan_job_problems(swapped(i, "--scan-tier full", "--scan-tier fast"))
        assert scan_job_problems(swapped(i, module, "test_loop_render.py"))
        assert scan_job_problems(swapped(i, f" -k {selection}", ""))
        assert scan_job_problems(doctored(steps=steps[:i] + steps[i + 1:]))
    assert scan_job_problems(swapped(0, " --target arcani-tapdump", ""))
    assert scan_job_problems(swapped(0, "--build --preset windows-clang-cl --target arcani-tapdump",
                                     "--workflow --preset windows-clang-cl"))
    assert scan_job_problems(swapped(0, "arcani-tapdump", "arcani_tests"))
    assert scan_job_problems(swapped(0, "arcani-tapdump", "arcani-tapdump arcani_tests"))
    assert scan_job_problems(doctored(steps=steps + [{"run": "ctest --preset windows-clang-cl"}]))
    assert scan_job_problems(doctored(steps=steps[1:]))
    # The renderer may be built beside the tap dump, in one command or two.
    assert not scan_job_problems(swapped(0, "arcani-tapdump", "arcani-tapdump arcani-render"))
    assert not scan_job_problems(swapped(0, "arcani-tapdump", "arcani-tapdump --target arcani-render"))
    assert not scan_job_problems(doctored(steps=steps + [{"run": steps[0]["run"].replace("tapdump", "render")}]))


@pytest.mark.parametrize("tier, job_id, minutes", [("full", "android-arm64", 10), ("fast", "windows-x64", 50)])
def test_story_6_3_budgets_and_twice_timeouts(tier, job_id, minutes):
    table = json.loads(BUDGET.read_text(encoding="utf-8"))["tiers"][tier]
    jobs = load(f"{tier}.yml")["jobs"]
    assert table[job_id]["budget_minutes"] == minutes, table[job_id]
    assert not budget_problems(table, jobs, [job_id])


@pytest.mark.parametrize("job_id", sorted(LONG_CONTINUOUS_JOBS))
def test_continuous_jobs_scan_the_8h_render_through_the_stream_scanner(job_id):
    job = load("full.yml")["jobs"][job_id]
    assert not continuous_scan_problems(job, LONG_CONTINUOUS_JOBS[job_id]), scan_wrapped(job)
    # The options are unchanged otherwise (Story 5.1).
    assert not continuous_problems(job, LONG_CONTINUOUS_JOBS[job_id]), scan_wrapped(job)


@pytest.mark.parametrize("job_id", LONG_SHARD_JOBS)
def test_shard_jobs_only_hash(job_id):
    job = load("full.yml")["jobs"][job_id]
    assert not shard_scan_problems(job), scan_wrapped(job)


def scan_line(rate, *drop, wrap=True, wrapper_rate=None):
    b = DRIFT["shard_bounds_s"]
    inner = longrun_line(rate, b[0], b[2], "--no-seek", "--finite-check", "--pipe-out")
    for option in drop:
        inner = inner.replace(" " + option, "")
    if not wrap:
        return inner
    return (f"uv run --locked python tools/scan_stream.py --recipe {LONG_FIXTURE} "
            f"--rate {wrapper_rate or rate} -- {inner}")


def test_continuous_and_shard_scan_checks_catch_doctored_jobs():
    good = synthetic_long_job([scan_line(48000)])
    assert not continuous_scan_problems(good, 48000)
    assert not continuous_problems(good, 48000)
    continued = synthetic_long_job([scan_line(48000).replace(" -- ", " `\n  -- ")])
    assert not continuous_scan_problems(continued, 48000)
    # Must fail: no wrapper, either option missing, the wrapper at the other rate.
    assert continuous_scan_problems(synthetic_long_job([scan_line(48000, wrap=False)]), 48000)
    assert continuous_scan_problems(synthetic_long_job([scan_line(48000, "--finite-check")]), 48000)
    assert continuous_scan_problems(synthetic_long_job([scan_line(48000, "--pipe-out")]), 48000)
    assert continuous_scan_problems(synthetic_long_job([scan_line(48000, wrapper_rate=44100)]), 48000)
    assert continuous_scan_problems(synthetic_long_job([]), 48000)
    # Shards only hash.
    b = DRIFT["shard_bounds_s"]
    shard = synthetic_long_job([longrun_line(44100, b[0], b[1]), longrun_line(48000, b[0], b[1])])
    assert not shard_scan_problems(shard)
    assert shard_scan_problems(synthetic_long_job([longrun_line(44100, b[0], b[1], "--finite-check")]))
    assert shard_scan_problems(synthetic_long_job([longrun_line(44100, b[0], b[1], "--pipe-out")]))
    assert shard_scan_problems(synthetic_long_job([scan_line(44100)]))


# ------------------------------------------------ golden records (Story 6.1)

SELFTEST_DIR = "tests/data/golden-selftest"


def workflow_files():
    return sorted(list(WORKFLOWS.glob("*.yml")) + list(WORKFLOWS.glob("*.yaml")))


def lfs_problems(wf):
    """Problems of a parsed workflow against the no-LFS-fetch rule."""
    p = []
    env = wf.get("env") or {}
    if env.get("GIT_LFS_SKIP_SMUDGE") not in ("1", 1):
        p.append(f"top-level env GIT_LFS_SKIP_SMUDGE is {env.get('GIT_LFS_SKIP_SMUDGE')!r}")
    for job_id, job in (wf.get("jobs") or {}).items():
        for step in job.get("steps", []):
            if str(step.get("uses", "")).startswith("actions/checkout@") and "lfs" in (step.get("with") or {}):
                p.append(f"{job_id}: checkout has an lfs key")
    return p


def names_signoff(text):
    return "golden_signoff" in text


@both
def test_workflow_skips_lfs_smudge_and_never_fetches_lfs(name):
    assert lfs_problems(load(name)) == []


def test_no_workflow_checkout_fetches_lfs():
    for path in workflow_files():
        wf = yaml.safe_load(path.read_text(encoding="utf-8"))
        for job_id, job in (wf.get("jobs") or {}).items():
            for step in job.get("steps", []):
                if str(step.get("uses", "")).startswith("actions/checkout@"):
                    assert "lfs" not in (step.get("with") or {}), (path.name, job_id)


def test_no_workflow_runs_the_signoff_tool():
    files = workflow_files()
    assert files
    for path in files:
        assert not names_signoff(path.read_text(encoding="utf-8")), path.name


def golden_render_out(text):
    """The --out value of a golden_check.py render line, unquoted."""
    m = re.search(r"--out[ =](\S+)", text)
    return None if m is None else m.group(1).strip("'\"")


def under_golden(value):
    return re.match(r"^(\./)?golden([/\\]|$)", value or "") is not None


def golden_dir_problems(what, text):
    """A golden_check.py command must name the starters' directory and the self-test one."""
    return [f"{what} without --golden-dir {d}" for d in ("golden", SELFTEST_DIR)
            if not re.search(rf"--golden-dir[ =]{re.escape(d)}(?![\w/-])", text)]


def golden_compare_problems(job):
    compare = [t for t in (joined(r) for r in runs(job)) if "tools/golden_check.py compare" in t]
    if len(compare) != 1:
        return [f"{len(compare)} steps run tools/golden_check.py compare"]
    return golden_dir_problems("compare", compare[0])


def golden_render_problems(job, job_id):
    p = []
    lines = [joined(r) for r in runs(job)]
    found = [t for t in lines if "tools/golden_check.py render" in t]
    if not found:
        return ["no step runs tools/golden_check.py render"]
    text = found[0]
    if not re.search(rf"--platform[ =]{re.escape(job_id)}(?![\w-])", text):
        p.append(f"render without --platform {job_id}")
    p += golden_dir_problems("render", text)
    out = golden_render_out(text)
    if out is None:
        p.append("render without --out")
    elif under_golden(out):
        p.append(f"render --out {out} is under golden/")
    uploads = [s for s in job.get("steps", []) if str(s.get("uses", "")).startswith("actions/upload-artifact@")
               and (s.get("with") or {}).get("name") == f"golden-{job_id}"]
    if len(uploads) != 1:
        p.append(f"{len(uploads)} uploads of golden-{job_id}")
    else:
        if uploads[0]["with"].get("retention-days") != 1:
            p.append(f"golden-{job_id} retention-days {uploads[0]['with'].get('retention-days')!r}")
        # A failed render's manifest carries the exit code for compare, so the
        # upload runs after a failed render too (Story 6.1 review BH2).
        cond = str(uploads[0].get("if", ""))
        if "!cancelled()" not in cond and "always()" not in cond:
            p.append(f"golden-{job_id} upload is skipped after a failed render (if: {cond!r})")
    # The job that renders also proves it wrote nothing under the golden dirs
    # (Story 6.1 review BH3 / VG1).
    steps = job.get("steps", [])
    render_at = next((i for i, s in enumerate(steps) if "tools/golden_check.py render" in joined(s.get("run", ""))),
                     None)
    unchanged = [s for s in steps[(render_at or 0) + 1:] if "tools/golden_check.py unchanged" in joined(s.get("run", ""))]
    if not unchanged:
        p.append("no golden_check.py unchanged step after the render")
    else:
        text = joined(unchanged[0]["run"])
        if str(unchanged[0].get("if", "")) != "always()":
            p.append("golden unchanged step does not run with if: always()")
        p += golden_dir_problems("golden unchanged step", text)
    return p


@pytest.mark.parametrize("job_id", PROBE_JOBS)
def test_probe_job_renders_the_selftest_golden_and_uploads_it(job_id):
    assert golden_render_problems(load("full.yml")["jobs"][job_id], job_id) == []


def test_android_build_ships_a_static_arcani_render():
    job = load("full.yml")["jobs"]["android-build"]
    uploads = [s for s in job.get("steps", []) if (s.get("with") or {}).get("name") == "android-probe-binary"]
    assert len(uploads) == 1, uploads
    assert "build/android-arm64/cli/arcani-render" in str(uploads[0]["with"].get("path", "")), uploads[0]
    static = [s for s in job.get("steps", []) if "statically linked" in str(s.get("run", ""))]
    assert len(static) == 1, static
    assert "build/android-arm64/cli/arcani-render" in static[0]["run"], static[0]["run"]


def test_cli_cmake_links_arcani_render_statically_on_android():
    text = (REPO_ROOT / "cli" / "CMakeLists.txt").read_text(encoding="utf-8")
    m = re.search(r"if\s*\(\s*ANDROID\s*\)(.*?)endif\s*\(", text, re.DOTALL)
    assert m, "cli/CMakeLists.txt has no if(ANDROID) block"
    assert re.search(r"target_link_options\s*\(\s*arcani-render\s+PRIVATE\s+-static\s*\)", m.group(1)), m.group(1)


def test_hash_compare_runs_the_golden_check():
    job = load("full.yml")["jobs"]["hash-compare"]
    downloads = [s for s in job.get("steps", []) if str(s.get("uses", "")).startswith("actions/download-artifact@")]
    assert any((s.get("with") or {}).get("pattern") == "golden-*" for s in downloads), downloads
    lines = [joined(r) for r in runs(job)]
    assert golden_compare_problems(job) == [], lines
    assert any("golden_check.py pointers" in t for t in lines), lines
    assert any("golden_check.py unchanged" in t for t in lines), lines


def test_golden_checks_catch_doctored_workflows():
    checkout = {"uses": "actions/checkout@" + "0" * 40, "with": {"persist-credentials": False}}
    good = {"env": {"GIT_LFS_SKIP_SMUDGE": "1"}, "jobs": {"a": {"steps": [checkout]}}}
    assert lfs_problems(good) == []
    assert lfs_problems({**good, "env": {"GIT_LFS_SKIP_SMUDGE": 1}}) == []
    assert lfs_problems({**good, "env": {}}), "no skip-smudge variable"
    assert lfs_problems({**good, "env": {"GIT_LFS_SKIP_SMUDGE": "0"}})
    bad = {"env": good["env"], "jobs": {"a": {"steps": [{"uses": "actions/checkout@" + "0" * 40,
                                                          "with": {"lfs": True}}]}}}
    assert lfs_problems(bad), "a checkout with lfs: true"
    assert names_signoff("run: uv run python tools/golden_signoff.py --recipe x")
    upload = {"uses": "actions/upload-artifact@" + "0" * 40, "if": "${{ !cancelled() }}",
              "with": {"name": "golden-macos-arm64", "path": "golden-out", "retention-days": 1}}
    unchanged = {"if": "always()", "run": "uv run --no-project python tools/golden_check.py unchanged "
                 f"--golden-dir golden --golden-dir {SELFTEST_DIR}"}

    def job(line, up=upload, check=unchanged):
        return {"steps": [{"run": line}, up] + ([check] if check else [])}

    ok = ("uv run --no-project python tools/golden_check.py render --renderer build/x --platform macos-arm64 "
          f"--golden-dir golden --golden-dir {SELFTEST_DIR} --out golden-out")
    assert golden_render_problems(job(ok), "macos-arm64") == []
    assert golden_render_problems(job(ok.replace("--out golden-out", "--out golden/wav")), "macos-arm64")
    assert golden_render_problems(job(ok.replace("--out golden-out", "--out ./golden")), "macos-arm64")
    assert golden_render_problems(job(ok.replace("macos-arm64", "windows-x64")), "macos-arm64")
    both = f"--golden-dir golden --golden-dir {SELFTEST_DIR}"
    compare = f"uv run --no-project python tools/golden_check.py compare golden-artifacts --strict-pointers {both}"
    assert golden_compare_problems({"steps": [{"run": compare}]}) == []
    assert golden_compare_problems({"steps": [{"run": "true"}]})
    for left, missing in ((f"--golden-dir {SELFTEST_DIR}", "golden"), ("--golden-dir golden", SELFTEST_DIR)):
        assert golden_render_problems(job(ok.replace(both, left)), "macos-arm64") == [
            f"render without --golden-dir {missing}"]
        assert golden_compare_problems({"steps": [{"run": compare.replace(both, left)}]}) == [
            f"compare without --golden-dir {missing}"]
        assert golden_render_problems(job(ok, check={**unchanged, "run": unchanged["run"].replace(both, left)}),
                                      "macos-arm64") == [f"golden unchanged step without --golden-dir {missing}"]
    assert golden_render_problems(job(ok, {**upload, "with": {**upload["with"], "retention-days": 7}}),
                                  "macos-arm64")
    assert golden_render_problems({"steps": [{"run": ok}]}, "macos-arm64")
    assert golden_render_problems(job(ok, {k: v for k, v in upload.items() if k != "if"}), "macos-arm64")
    assert golden_render_problems(job(ok, check=None), "macos-arm64")
    assert golden_render_problems(job(ok, check={**unchanged, "if": "success()"}), "macos-arm64")


# ------------------------------------------------ gate evidence (Story 6.7)

TESTS_CMAKE = REPO_ROOT / "tests" / "cpp" / "CMakeLists.txt"
# {job: (artifact, {file: the test file whose pytest run writes it, or None for every test})}
PYTEST_EVIDENCE = {
    "windows-x64": ("evidence-windows-x64", {"pytest.xml": None}),
    SCAN_JOB: ("evidence-scan-full-windows-x64", {"sweep.xml": "test_render_scan.py", "starters.xml": "test_starters.py"}),
}
GOLDEN_ARTIFACTS = "golden-artifacts"


def slashes(text):
    return text.replace("\\", "/")


def evidence_upload(job, artifact):
    """(problems, path entries) of the upload step of an evidence artifact."""
    found = [s for s in job.get("steps", []) if str(s.get("uses", "")).startswith("actions/upload-artifact@")
             and (s.get("with") or {}).get("name") == artifact]
    if len(found) != 1:
        return [f"{len(found)} uploads of {artifact}"], []
    p = []
    if "!cancelled()" not in str(found[0].get("if", "")):
        p.append(f"{artifact} upload is skipped after a failed step (if: {found[0].get('if')!r})")
    if "retention-days" in found[0]["with"]:
        p.append(f"{artifact} sets retention-days {found[0]['with']['retention-days']!r}")
    entries = [slashes(x.strip()).rstrip("/") for x in str(found[0]["with"].get("path", "")).splitlines() if x.strip()]
    return p, entries


def evidence_folder(artifact, entries, files):
    """(problems, folder) of the one folder whose files the artifact holds at its top level."""
    if len(entries) == 1 and not entries[0].endswith(".xml"):
        return [], entries[0]
    folders = {e.rpartition("/")[0] for e in entries}
    if len(folders) != 1 or {e.rpartition("/")[2] for e in entries} != set(files):
        return [f"{artifact} uploads {entries}, not one folder with {sorted(files)}"], None
    return [], folders.pop()


def junit_outputs(job):
    """{path: pytest command} of every pytest run with --junitxml, and the runs without one."""
    out, without = {}, []
    for text in (slashes(joined(r)) for r in runs(job)):
        for line in text.splitlines():
            if not re.search(r"\bpytest\b", line):
                continue
            m = re.search(r"--junit-?xml[ =]+['\"]?([^\s'\"]+)", line)
            if m is None:
                without.append(line)
            elif m[1] in out:
                without.append(f"{m[1]} is written twice: {line}")
            else:
                out[m[1]] = line
    return out, without


def catch2_output(cmake_text):
    """(problems, path) of the arcani_tests ctest entry's JUnit file."""
    m = re.search(r"add_test\(\s*NAME\s+arcani_tests\s+COMMAND\s+arcani_tests\b(.*?)\)", cmake_text, re.S)
    if m is None:
        return ["no ctest entry arcani_tests that runs arcani_tests"], None
    reporters = re.findall(r"(?:--reporter|-r)[\s=]+\"?([^\s\"]+)", m[1])
    p = [] if "console" in reporters else [f"no console reporter: {reporters}"]
    paths = [x.removeprefix("junit::out=") for x in reporters if x.startswith("junit::out=")]
    if len(paths) != 1:
        return p + [f"{len(paths)} junit::out= reporters: {reporters}"], None
    if not re.match(r"\$\{(CMAKE_SOURCE_DIR|CMAKE_BINARY_DIR|PROJECT_SOURCE_DIR|PROJECT_BINARY_DIR|"
                    r"CMAKE_CURRENT_BINARY_DIR)\}/", paths[0]):
        p.append(f"junit::out={paths[0]} is not an absolute path")
    if not paths[0].endswith("/catch2.xml"):
        p.append(f"junit::out={paths[0]} is not catch2.xml")
    return p, paths[0]


CMAKE_DIRS = {"${CMAKE_SOURCE_DIR}/": "", "${PROJECT_SOURCE_DIR}/": "",
              "${CMAKE_BINARY_DIR}/": "build/windows-clang-cl/", "${PROJECT_BINARY_DIR}/": "build/windows-clang-cl/",
              "${CMAKE_CURRENT_BINARY_DIR}/": "build/windows-clang-cl/tests/cpp/"}


def catch2_problems(job, folder, cmake_text):
    """The ctest JUnit file is in the uploaded folder, or a step copies it there."""
    p, path = catch2_output(cmake_text)
    if path is None or folder is None:
        return p
    for prefix, place in CMAKE_DIRS.items():
        path = path.replace(prefix, place)
    copied = [t for t in (slashes(joined(r)) for r in runs(job)) if path in t and folder in t.replace(path, "")
              and re.search(r"\b(cp|copy|Copy-Item)\b", t)]
    if path != f"{folder}/catch2.xml" and not copied:
        p.append(f"{path} is not in the uploaded folder {folder}, and no step copies it there")
    return p


def early_upload_problems(job, artifact, folder, catch2):
    """The steps after the upload that write one of its files: a pytest run, and with catch2 the ctest run."""
    steps = job.get("steps", [])
    at = next(i for i, s in enumerate(steps) if (s.get("with") or {}).get("name") == artifact)
    writes = [rf"--junit-?xml[ =]+['\"]?{re.escape(folder)}/"] + ([r"\bctest\b|--workflow\b"] if catch2 else [])
    return [f"{artifact} is uploaded before the step that runs: {s['run'].strip()}" for s in steps[at + 1:]
            if isinstance(s.get("run"), str) and re.search("|".join(writes), slashes(joined(s["run"])))]


def pytest_evidence_problems(job, job_id, cmake_text=None):
    artifact, files = PYTEST_EVIDENCE[job_id]
    names = set(files) | ({"catch2.xml"} if cmake_text is not None else set())
    p, entries = evidence_upload(job, artifact)
    if not entries:
        return p
    found, folder = evidence_folder(artifact, entries, names)
    p += found
    outputs, without = junit_outputs(job)
    p += [f"no evidence file: {line}" for line in without]
    if folder is not None:
        p += early_upload_problems(job, artifact, folder, cmake_text is not None)
        for name, module in files.items():
            line = outputs.pop(f"{folder}/{name}", None)
            if line is None:
                p.append(f"no pytest run writes {folder}/{name}")
            elif module is not None and f"tests/python/{module}" not in line:
                p.append(f"{name} is not the {module} run: {line}")
        p += [f"{path} is not evidence of {artifact}" for path in outputs]
        if cmake_text is not None:
            p += catch2_problems(job, folder, cmake_text)
    return p


def golden_evidence_problems(job):
    p, entries = evidence_upload(job, "evidence-golden")
    wide = {f"{GOLDEN_ARTIFACTS}/*/manifest.json", f"{GOLDEN_ARTIFACTS}/**/manifest.json",
            f"{GOLDEN_ARTIFACTS}/golden-*/manifest.json"}
    each = {f"{GOLDEN_ARTIFACTS}/golden-{x}/manifest.json" for x in PROBE_JOBS}
    if entries and not (len(entries) == 1 and entries[0] in wide) and set(entries) != each:
        p.append(f"evidence-golden uploads {entries}, not the four golden manifests")
    steps = job.get("steps", [])
    at = [i for i, s in enumerate(steps) if (s.get("with") or {}).get("name") == "evidence-golden"]
    fetch = [i for i, s in enumerate(steps) if (s.get("with") or {}).get("pattern") == "golden-*"
             and (s.get("with") or {}).get("path") == GOLDEN_ARTIFACTS]
    if at and (not fetch or at[0] < fetch[0]):
        p.append("evidence-golden is uploaded before the golden manifests are fetched")
    return p


def test_ctest_writes_the_catch2_junit_file_to_an_absolute_path():
    assert catch2_output(TESTS_CMAKE.read_text(encoding="utf-8"))[0] == []


def test_windows_x64_uploads_the_catch2_and_pytest_evidence():
    job = load("full.yml")["jobs"]["windows-x64"]
    assert pytest_evidence_problems(job, "windows-x64", TESTS_CMAKE.read_text(encoding="utf-8")) == []


def test_scan_job_uploads_the_sweep_and_starters_evidence():
    assert pytest_evidence_problems(load("full.yml")["jobs"][SCAN_JOB], SCAN_JOB) == []


def test_hash_compare_uploads_the_four_golden_manifests_as_evidence():
    assert golden_evidence_problems(load("full.yml")["jobs"]["hash-compare"]) == []


def evidence_step(name, path, **change):
    step = {"uses": "actions/upload-artifact@" + "0" * 40, "if": "${{ !cancelled() }}",
            "with": {"name": name, "path": path}}
    step.update(change)
    return step


def test_evidence_checks_catch_doctored_jobs():
    cmake = ('add_test(NAME arcani_tests COMMAND arcani_tests --reporter console\n'
             '  --reporter "junit::out=${CMAKE_SOURCE_DIR}/build/evidence/catch2.xml")\n')
    tests = {"run": "uv run --locked pytest -n auto --junitxml=build/evidence/pytest.xml"}
    name = "evidence-windows-x64"

    def x64(*steps, text=cmake):
        return pytest_evidence_problems({"steps": list(steps)}, "windows-x64", text)

    assert x64(tests, evidence_step(name, "build/evidence")) == []
    assert x64(tests, evidence_step(name, "build/evidence/catch2.xml\nbuild/evidence/pytest.xml\n")) == []
    copied = cmake.replace("${CMAKE_SOURCE_DIR}/build/evidence", "${CMAKE_BINARY_DIR}")
    copy = {"run": "Copy-Item build/windows-clang-cl/catch2.xml build/evidence"}
    assert x64(copy, tests, evidence_step(name, "build/evidence"), text=copied) == []
    ctest = {"run": "powershell -NoProfile -File tools/dev.ps1 cmake --workflow --preset windows-clang-cl"}
    assert x64(ctest, tests, evidence_step(name, "build/evidence")) == []
    # Must fail: an upload before pytest or before ctest.
    assert x64(ctest, evidence_step(name, "build/evidence"), tests)
    assert x64(tests, evidence_step(name, "build/evidence"), ctest)
    # Must fail: no upload, one skipped after a failure, a set retention, a file short, files of two folders.
    assert x64(tests)
    assert x64(tests, evidence_step(name, "build/evidence", **{"if": "success()"}))
    assert x64(tests, evidence_step(name, "build/evidence",
                                    **{"with": {"name": name, "path": "build/evidence", "retention-days": 1}}))
    assert x64(tests, evidence_step(name, "build/evidence/pytest.xml"))
    assert x64(tests, evidence_step(name, "build/evidence/pytest.xml\nbuild/other/catch2.xml"))
    # No --junitxml, another file name, and a Catch2 file nothing puts in the folder.
    assert x64({"run": "uv run --locked pytest -n auto"}, evidence_step(name, "build/evidence"))
    assert x64({"run": tests["run"].replace("pytest.xml", "results.xml")}, evidence_step(name, "build/evidence"))
    assert x64(tests, evidence_step(name, "build/evidence"), text=copied)
    # The ctest entry: no JUnit reporter, no console reporter, a relative path.
    for old, new in (('--reporter "junit::out=${CMAKE_SOURCE_DIR}/build/evidence/catch2.xml"', ""),
                     ("--reporter console", ""), ("${CMAKE_SOURCE_DIR}/", "")):
        assert old in cmake and x64(tests, evidence_step(name, "build/evidence"), text=cmake.replace(old, new)), old

    scan = "evidence-scan-full-windows-x64"
    sweep = {"run": "uv run --locked pytest tests/python/test_render_scan.py --scan-tier full --junitxml build/e/sweep.xml"}
    starters = {"run": "uv run --locked pytest tests/python/test_starters.py --scan-tier full --junitxml build/e/starters.xml"}
    assert pytest_evidence_problems({"steps": [sweep, starters, evidence_step(scan, "build/e/")]}, SCAN_JOB) == []
    swapped = [{"run": s["run"].replace(a, b)} for s, a, b in ((sweep, "sweep.xml", "starters.xml"),
                                                               (starters, "starters.xml", "sweep.xml"))]
    twice = [sweep, {"run": starters["run"].replace("starters.xml", "sweep.xml")}]
    assert pytest_evidence_problems({"steps": [sweep, evidence_step(scan, "build/e"), starters]}, SCAN_JOB)
    for steps in (swapped, twice, [sweep]):
        assert pytest_evidence_problems({"steps": [*steps, evidence_step(scan, "build/e")]}, SCAN_JOB), steps

    fetch = {"uses": "actions/download-artifact@" + "0" * 40, "with": {"pattern": "golden-*", "path": GOLDEN_ARTIFACTS}}
    good = evidence_step("evidence-golden", "golden-artifacts/*/manifest.json")
    each = "\n".join(f"golden-artifacts/golden-{x}/manifest.json" for x in PROBE_JOBS)
    assert golden_evidence_problems({"steps": [fetch, good]}) == []
    assert golden_evidence_problems({"steps": [fetch, evidence_step("evidence-golden", each)]}) == []
    assert golden_evidence_problems({"steps": [fetch]})
    assert golden_evidence_problems({"steps": [good, fetch]})
    assert golden_evidence_problems({"steps": [fetch, evidence_step("evidence-golden", GOLDEN_ARTIFACTS)]}), "WAVs too"
    assert golden_evidence_problems({"steps": [fetch, evidence_step("evidence-golden", each.split("\n")[0])]})
    assert golden_evidence_problems({"steps": [fetch, evidence_step("evidence-golden", each, **{"if": "success()"})]})
