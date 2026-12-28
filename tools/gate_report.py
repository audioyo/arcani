"""v0.1 gate report (Story 6.7): says from evidence whether v0.1 is done. Dev PC only.

Usage:
  python tools/gate_report.py --artifacts DIR --run-json FILE --renders DIR --out FILE
                              [--golden-dir DIR] [--repo-root DIR]

- --artifacts: one folder per artifact of a full run on main
  (`gh run download ID --dir DIR --pattern "evidence-*"`):
  evidence-windows-x64/{catch2,pytest}.xml,
  evidence-scan-full-windows-x64/{sweep,starters}.xml, and
  evidence-golden/golden-<platform>/manifest.json.
- --run-json: `gh run view ID --json
  workflowName,headBranch,headSha,event,conclusion,jobs`.
- --renders: the dev PC's <stem>-<rate>.wav and <stem>-<rate>.report.json,
  rendered with ARCANI_REFERENCE_MACHINE=1.

The report is always written. Its first line after the title is `Verdict:
DONE` (exit 0) or `Verdict: NOT DONE` (exit 1), and every reason for the
second is listed. Evidence that is missing, skipped, or not applicable where a
result is expected is never a pass. Exit 2 on a usage error.

What is checked, in order: the run (workflow full, main, dispatch or schedule,
every required job a success); that no file but the ones in MAY_CHANGE differs
from the run's commit; that ci/hash_tolerance.json lists nothing; the golden
manifest (exactly the four starters, each signed provisional by Audio at both
rates, on a complete and approving result file) and then
tools/golden_check.py compare; every threshold row for every starter and rate;
and the six S0.5 review outcomes.

Each row of tests/tables/thresholds.tsv is either in the table (TEST_ROWS,
HASH_ROWS, SPEED_ROW), with the artifact, file, and test that measured it, or
in COVERED with the reason why the green full run covers it. The tests are
named here, not read from the test modules, so a test or window that is lost
there fails the gate. "Not applicable" is decided from the recipe alone.

Standard library only.
"""

import argparse
import contextlib
import io
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import golden_check  # noqa: E402
from check_listening_result import ITEMS, answer_of, cell, text_problems, values_of  # noqa: E402
from ci_verdict import REQUIRED_JOBS  # noqa: E402
from golden_signoff import draft_mismatches, result_text, signable_problems  # noqa: E402
from hash_compare import DEFAULT_PLATFORMS, DEFAULT_REFERENCE  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
RATES = golden_check.RATES
SIGNER, STAGE = "Audio", "provisional"
WORKFLOW, BRANCH, EVENTS = "full", "main", ("workflow_dispatch", "schedule")

# Files that may differ from the run's commit. The list is the Story 6.7 spec's: records written after the run. Tests of
# the run do read some of them, such as the spine and the design log; the gate itself reads the S0.5 review and the
# spine as they are now.
MAY_CHANGE = ("docs/gate-report-v0.1.md", "docs/timeline-guidebook.html", "docs/design-log.md", "CLAUDE.md")
MAY_CHANGE_FOLDERS = ("_bmad-output/", ".claude/", ".agents/")

ARCH = "_bmad-output/planning-artifacts/architecture/architecture-Arcani-2026-10-27"
SPINE = f"{ARCH}/ARCHITECTURE-SPINE.md"
REVIEW = f"{ARCH}/reviews/review-independent-s0-5.md"
DECISIONS = ("AD-4", "AD-5", "AD-9", "AD-19", "AD-20", "Stack")
OUTCOMES = ("lock", "change")

CATCH2 = "evidence-windows-x64/catch2.xml"
PYTEST = "evidence-windows-x64/pytest.xml"
SWEEP = "evidence-scan-full-windows-x64/sweep.xml"
STARTERS = "evidence-scan-full-windows-x64/starters.xml"
GOLDEN = "evidence-golden"
PLATFORM = "windows-x64"  # every evidence file of TEST_ROWS is from this platform

# The places each starter is measured at (tests/python/test_starters.py, `windows`).
WINDOWS = {
    "focus": ("start", "ramp-in", "full level", "body", "seam", "fade start", "fade", "end"),
    "learn": ("start", "ramp-in", "full level", "body", "seam", "fade start", "fade", "end"),
    "relax": ("start", "gamma ramp", "gamma full", "theta ramp", "full level", "body", "fade start", "fade", "end"),
    "sleep": ("start", "beat rising", "beat top", "beat falling", "full level", "body", "fade start", "fade", "end"),
}
RENDERS = [(stem, rate) for stem in WINDOWS for rate in RATES]

STARTER_TESTS, SCAN_TESTS = "tests.python.test_starters", "tests.python.test_render_scan"
BLOCK_CASE = "every starter renders the same samples at every block size in every window"
DRIFT_CASE = "drift: every compile-accepted recipe is under row drift-8h at both rates"
ISOLATION_CASE = "isolation: the Sleep starter passes both rows with either ear muted, at full level and in the fade"


def window_tests(stem, rate):
    return [f"test_the_window_passes_every_signal_check[{stem}-{rate}-{place}]" for place in WINDOWS[stem]]


def validator_test(stem, rate):
    return [f"test_the_validator_passes_in_final_mode_with_the_expected_spacing[{stem}-{rate}]"]


def full_length_test(stem, rate):
    return [f"test_full_length_final_render_passes_every_assertion_and_ends_at_zero[{stem}-{rate}]"]


def sweep_test(stem, rate):
    return [f"test_full_sweep_every_recipe_at_full_length_passes_the_stream_scan[{stem}.json-{rate}]"]


def catch2_section(case):
    return lambda stem, rate: [f"{case}/{stem}.json@{rate}"]


def isolation_test(stem, rate):
    """One case holds both rates and both ears, of Sleep alone: another starter with a binaural layer has no test."""
    return [ISOLATION_CASE] if stem == "sleep" else []


# {row: (evidence file, pytest module or None for Catch2, tests of a starter and rate, recipe member the row needs)}
TEST_ROWS = {
    **{row: (PYTEST, STARTER_TESTS, window_tests, None)
       for row in ("reference-match", "envelope-shape", "frequency-accuracy")},
    "coupling-timing": (PYTEST, STARTER_TESTS, window_tests, "gamma_pac"),
    "gain-ramp-min": (PYTEST, STARTER_TESTS, window_tests, None),
    **{row: (PYTEST, STARTER_TESTS, validator_test, None) for row in ("carrier-rule", "spacing-rule")},
    **{row: (STARTERS, STARTER_TESTS, full_length_test, None)
       for row in ("limiter-idle", "loudness-tolerance", "true-peak")},
    **{row: (SWEEP, SCAN_TESTS, sweep_test, None) for row in ("click-level", "dropout-length", "invalid-samples")},
    "block-size-invariance": (CATCH2, None, catch2_section(BLOCK_CASE), None),
    "drift-8h": (CATCH2, None, catch2_section(DRIFT_CASE), None),
    **{row: (CATCH2, None, isolation_test, "binaural")
       for row in ("binaural-isolation-engine", "binaural-isolation-master")},
}
HASH_ROWS = ("determinism", "cross-platform")
SPEED_ROW = "render-speed"
MAPPED = (*TEST_ROWS, *HASH_ROWS, SPEED_ROW)

# Every other threshold row: what it bounds, and the tests of the green full run that hold it.
COVERED = {
    "sine-error": "bounds the engine sine, not one render (test_signal_spec_core.py, test_probe_sine.py)",
    "cycle-cosine-error": "bounds the rate cycle cosine, not one render (test_binaural.cpp)",
    "sample-rates": "lists the two rates every row above is judged at",
    "coupling-timing-calibration": "checks the timing tool on synthesized signals (test_coupling_timing_tool.py)",
    "coupling-independence": "compares renders with and without a binaural layer, on fixtures; no starter has gamma "
                             "and binaural together (test_binaural_ad5.py)",
    "spacing-time-error": "bounds the time a spacing error names, on fixtures (test_spacing.cpp)",
    "spectral-component-level": "sets which lines the spacing check reads (test_components.cpp)",
    "component-level-error": "bounds the component table against the signal spec vectors (test_components.cpp)",
    "component-frequency-error": "bounds the component table against the signal spec vectors (test_components.cpp)",
    "frequency-accuracy-calibration": "checks the frequency tool on synthesized tones (test_frequency_tool.py)",
    "reference-match-min-level": "sets the level from which a match is judged (test_reference_match.py)",
    "cross-platform-fallback": "applies only to an entry of ci/hash_tolerance.json, and the gate needs that list "
                               "empty (test_hash_compare.py)",
    "block-sizes": "lists the call sizes the block size row above is judged at (test_determinism.cpp)",
    "click-highpass": "sets the filter of the click scan (test_click_tool.py)",
    "loudness-meter-calibration": "checks the loudness meters on synthesized cases (test_loudness_tool.py)",
    "loudness-meter-agreement": "compares the two loudness meters on a set of renders (test_loudness_cli.py)",
    "loudness-window-min": "sets the shortest stretch the loudness is measured on (test_loudness.cpp)",
    "true-peak-meter-over": "checks the two peak meters on synthesized cases (test_true_peak_tool.py)",
    "true-peak-meter-under": "checks the two peak meters on synthesized cases (test_true_peak_tool.py)",
    "spectrum-frequency": "checks the spectrum tool on synthesized lines (test_spectrum_tool.py)",
    "spectrum-level": "checks the spectrum tool on synthesized lines (test_spectrum_tool.py)",
    "preview-length": "applies to listening previews only, not to a session render (test_preview.cpp)",
    "preview-seam-tail": "applies to listening previews only, not to a session render (test_preview.cpp)",
    "preview-peak-level": "applies to listening previews only, not to a session render (test_preview.cpp)",
    "spot-check-window": "sets the heard ranges of a 44.1 kHz sign-off, which the sign-off tool checked "
                         "(test_transition_list.py, test_golden_signoff.py)",
}


class Unusable(Exception):
    """A file the gate needs cannot be used; the text names it."""


def read_json(path, name, kind=dict):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))  # PowerShell 5.1 writes a BOM
    except (OSError, ValueError) as exc:
        raise Unusable(f"{name} cannot be read: {exc}") from exc
    if not isinstance(data, kind):
        raise Unusable(f"{name} is not a JSON {'object' if kind is dict else 'list'}")
    return data


def read_text(path, name):
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        raise Unusable(f"{name} cannot be read: {exc}") from exc


# ------------------------------------------------------------ the run


def run_problems(run):
    """Why the run is not a full run on main in which every required job succeeded."""
    problems = []
    for key, allowed in (("workflowName", (WORKFLOW,)), ("headBranch", (BRANCH,)), ("event", EVENTS),
                         ("conclusion", ("success",))):
        if run.get(key) not in allowed:
            problems.append(f"run: {key} is {run.get(key)!r}, not {' or '.join(allowed)}")
    jobs = run.get("jobs")
    if not isinstance(jobs, list):
        return problems + ["run: the run data has no list of jobs"]
    for name in (*REQUIRED_JOBS, "verdict"):
        found = [j.get("conclusion") for j in jobs if isinstance(j, dict) and j.get("name") == name]
        if not found:
            problems.append(f"run: required job {name} is not in the run")
        problems += [f"run: required job {name} concluded {c!r}, not success" for c in found if c != "success"]
    return problems


def git_lines(repo_root, *args):
    try:
        r = subprocess.run(["git", "-C", str(repo_root), *args], capture_output=True)
    except OSError as exc:
        raise Unusable(f"cannot run git: {exc}") from exc
    if r.returncode != 0:
        raise Unusable(f"git {args[0]} failed: {r.stderr.decode('utf-8', 'replace').strip()}")
    return [x for x in r.stdout.decode("utf-8", "replace").split("\0") if x]


def stale_problems(repo_root, sha):
    """Files that differ from the run's commit in the working tree or the index, untracked ones included."""
    if not isinstance(sha, str) or not golden_check.HEX40.fullmatch(sha):
        return [f"stale: the run's headSha is not a commit hash: {sha!r}"]
    try:
        diff = ("diff", "--name-only", "--no-renames", "-z")
        found = {*git_lines(repo_root, *diff, sha, "--"), *git_lines(repo_root, *diff, "--cached", sha, "--"),
                 *git_lines(repo_root, "ls-files", "--others", "--exclude-standard", "-z")}
    except Unusable as exc:
        return [f"stale: cannot compare the files with the run's commit {sha}: {exc}"]
    return [f"stale: {name} differs from the run's commit {sha[:12]}" for name in sorted(found)
            if name not in MAY_CHANGE and not name.startswith(MAY_CHANGE_FOLDERS)]


# ------------------------------------------------------------ sign-off


def tolerance_problems(repo_root):
    """Tolerance mode needs the WAVs of the run, which the evidence does not hold."""
    name = "ci/hash_tolerance.json"
    try:
        entries = read_json(repo_root / name, name).get("entries")
    except Unusable as exc:
        return [str(exc)]
    if not isinstance(entries, list):
        return [f"{name}: entries is not a list"]
    return [f"{name} lists {e.get('platform')} {e.get('component')}: the gate cannot judge tolerance mode, since the "
            "evidence holds no WAVs to compare" if isinstance(e, dict) else f"{name} has a bad entry {e!r}"
            for e in entries]


def signed_renders(repo_root, golden):
    """({(stem, rate): record}, accepted yes answers, problems): exactly the four starters, each signed provisional by
    Audio at both rates. A pending entry fails here, though golden_check.py compare lets it pass."""
    records, accepted, problems = {}, [], []
    try:
        entries = read_json(golden / "manifest.json", "golden manifest").get("entries")
        if not isinstance(entries, list) or not all(isinstance(e, dict) for e in entries):
            raise Unusable("golden manifest: entries is not a list of objects")
    except Unusable as exc:
        return records, accepted, [str(exc)]
    problems += [f"golden manifest: entry {e.get('name')!r} is not one of the four starters"
                 for e in entries if e.get("name") not in WINDOWS]
    for stem in WINDOWS:
        found = [e for e in entries if e.get("name") == stem]
        if len(found) != 1:
            problems.append(f"golden manifest: {len(found)} entries for {stem}, expected 1")
            continue
        entry, recipe = found[0], f"recipes/{stem}.json"
        if "status" in entry:
            problems.append(f"golden manifest: {stem} is still {entry['status']}, not signed at "
                            f"{' and '.join(map(str, RATES))} Hz")
            continue
        if entry.get("recipe") != recipe:
            problems.append(f"golden manifest: {stem} lists recipe {entry.get('recipe')!r}, not {recipe}")
            continue
        for rate in RATES:
            where = f"sign-off of {stem} at {rate} Hz"
            if not isinstance(entry.get("rates"), list) or rate not in entry["rates"]:
                problems.append(f"{where}: the golden manifest does not list this rate")
                continue
            try:
                record = read_json(golden / "records" / f"{stem}-{rate}.json", f"record {stem}-{rate}.json")
            except Unusable as exc:
                problems.append(f"{where}: {exc}")
                continue
            bad = golden_check.record_problems(record, recipe, rate)
            if bad:
                problems += [f"{where}: record {stem}-{rate}.json: {p}" for p in bad]
                continue
            for key, want in (("stage", STAGE), ("signer", SIGNER)):
                if record[key] != want:
                    problems.append(f"{where}: {key} is {record[key]!r}, not {want}")
            records[(stem, rate)] = record
            yes, bad = result_file(repo_root, recipe, rate, record)
            problems += [f"{where}: {p}" for p in bad]
            accepted += [(stem, rate, item, note) for item, note in yes]
    return records, accepted, problems


def result_file(repo_root, recipe, rate, record):
    """([(item, note)] of its yes answers, problems) of the result file a record binds. The sign-off tool refused
    anything else than a complete, approving file; it is read again, so that a hand-made record cannot pass."""
    problems = golden_check.result_file_problems(repo_root, record)
    rel = golden_check.result_path(recipe, rate)
    try:
        text = result_text((repo_root / rel).read_bytes())
        recipe_data = json.loads((repo_root / recipe).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [], problems or [f"{rel} or {recipe} cannot be read: {exc}"]
    found = text_problems(text, Path(rel).name, recipe, rate)
    if found or not isinstance(recipe_data, dict):
        return [], problems + [f"{rel}: {p}" for p in found or [f"{recipe} is not an object"]]
    values, answers = values_of(text)
    problems += [f"{rel}: {p}" for p in signable_problems(values, answers, recipe_data, rate)]
    problems += [f"{rel}: {p}" for p in draft_mismatches(values, record, "record")]
    if values["wav sha256"] != record["sha256"]:
        problems.append(f"{rel}: its wav sha256 is not the record's")
    return [(i, cell(answers[i], 1)) for i in ITEMS if answer_of(answers[i]) == "yes"], problems


def compare_problems(repo_root, golden, evidence):
    """The failures of tools/golden_check.py compare on the run's golden manifests."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = golden_check.main([
            "compare", str(evidence), "--golden-dir", str(golden), "--repo-root", str(repo_root),
            "--tolerance", str(repo_root / "ci" / "hash_tolerance.json"),
            "--design-log", str(repo_root / "docs" / "design-log.md"),
            "--sprint-status", str(repo_root / golden_check.DEFAULT_SPRINT_STATUS.relative_to(REPO_ROOT))])
    if code == 0:
        return []
    failed = [line for line in out.getvalue().splitlines() if line.strip() and not line.startswith("golden: ")]
    return [f"golden compare: {line}" for line in failed or [f"exit code {code}"]]


# ------------------------------------------------------------ assertions


class Junit:
    """One JUnit file: {test name: [(classname, state)]}, or the reason it cannot be read."""

    def __init__(self, artifacts, file):
        self.file, self.cases, self.problem = file, {}, None
        artifact = file.split("/")[0]
        if not (artifacts / artifact).is_dir():
            self.problem = f"artifact {artifact} is missing, so there is no {file}"
            return
        try:
            root = ET.parse(artifacts / file).getroot()
        except (OSError, ET.ParseError) as exc:
            self.problem = f"{file} cannot be read: {exc}"
            return
        for case in root.iter("testcase"):
            states = [x.tag for x in case if x.tag in ("failure", "error", "skipped")]
            self.cases.setdefault(case.get("name"), []).append((case.get("classname"), states[0] if states else "pass"))

    def problem_with(self, module, test):
        """None when the test passed here, else why not. For a file that could be read."""
        found = [state for classname, state in self.cases.get(test, []) if module in (None, classname)]
        if not found:
            return "absent"
        return next((state for state in found if state != "pass"), None)


class Row:
    """One line of the assertion table."""

    def __init__(self, row, stem, rate, result, platform, evidence):
        self.row, self.stem, self.rate, self.result = row, stem, rate, result
        self.platform, self.evidence = platform, evidence


def test_rows(repo_root, artifacts):
    """(rows, problems) of every row of TEST_ROWS for every render."""
    files = {file: Junit(artifacts, file) for file in (CATCH2, PYTEST, SWEEP, STARTERS)}
    rows, problems = [], [f"evidence: {j.problem}" for j in files.values() if j.problem]
    recipes = {}
    for stem in WINDOWS:
        try:
            recipes[stem] = read_json(repo_root / "recipes" / f"{stem}.json", f"recipes/{stem}.json")
        except Unusable as exc:
            problems.append(str(exc))
    for row, (file, module, tests_of, member) in TEST_ROWS.items():
        for stem, rate in RENDERS:
            where = f"{row} for {stem} at {rate} Hz"
            if stem in recipes and member is not None and member not in recipes[stem]:
                rows.append(Row(row, stem, rate, "not applicable", PLATFORM, f"the recipe has no {member} layer"))
                continue
            if files[file].problem:  # one reason, given above, for every row of this file
                rows.append(Row(row, stem, rate, "fail", PLATFORM, f"{file} cannot be used"))
                continue
            tests = tests_of(stem, rate)
            bad = [f"{test} is {why} in {file}" for test in tests if (why := files[file].problem_with(module, test))]
            if not tests:
                bad.append(f"no test of {file} measures this starter")
            if stem not in recipes:
                bad.append(f"recipes/{stem}.json cannot be read")
            problems += [f"{where}: {p}" for p in bad]
            rows.append(Row(row, stem, rate, "fail" if bad else "pass", PLATFORM, f"{file}: {', '.join(tests)}"))
    return rows, problems


def platform_hashes(artifacts):
    """({platform: {(recipe, rate): sha256}}, problems) of the golden renders of the run."""
    if not (artifacts / GOLDEN).is_dir():
        return {}, [f"evidence: artifact {GOLDEN} is missing"]
    out, problems = {}, []
    for platform in DEFAULT_PLATFORMS:
        rel = f"{GOLDEN}/golden-{platform}/manifest.json"
        try:
            renders = read_json(artifacts / rel, rel).get("renders")
            if not isinstance(renders, list):
                raise Unusable(f"{rel} has no list of renders")
        except Unusable as exc:
            problems.append(f"evidence: {exc}")
            continue
        out[platform] = {(r.get("recipe"), r.get("rate")): r.get("sha256") for r in renders
                         if isinstance(r, dict) and r.get("exit_code") == 0}
    return out, problems


def hash_rows(artifacts, records):
    """(rows, problems): `determinism`, each platform's render has the hash of the record, which is a dev PC render;
    `cross-platform`, the platforms' renders have one hash."""
    hashes, problems = platform_hashes(artifacts)
    rows = []
    for row in HASH_ROWS:
        for stem, rate in RENDERS:
            found = {p: hashes.get(p, {}).get((f"recipes/{stem}.json", rate)) for p in DEFAULT_PLATFORMS}
            if row == "determinism":
                want, name = records.get((stem, rate), {}).get("sha256"), "the sign-off record"
            else:
                want, name = found[DEFAULT_REFERENCE], DEFAULT_REFERENCE
            where = f"{row} for {stem} at {rate} Hz"
            if want is None:
                bad = [f"{where}: no hash from {name}"]
            else:
                bad = [f"{where} on {p}: render hash {h}, {name} has {want}" for p, h in found.items() if h != want]
            problems += bad
            rows.append(Row(row, stem, rate, "fail" if bad else "pass", ", ".join(DEFAULT_PLATFORMS),
                            f"{GOLDEN}: every render hash against {name}"))
    return rows, problems


def speed_problems(renders, stem, rate, record, bound):
    """(measured speed or None, problems) of one dev PC render."""
    name = f"{stem}-{rate}.report.json"
    try:
        report = read_json(renders / name, name)
        sha = golden_check.file_sha256(renders / f"{stem}-{rate}.wav")
    except (Unusable, OSError) as exc:
        return None, [str(exc)]
    problems, measured = [], None
    if record is None:
        problems.append("there is no sign-off record to compare with")
    else:
        if sha != record["sha256"]:
            problems.append(f"{stem}-{rate}.wav has hash {sha}, the record has {record['sha256']}")
        if report.get("determinism_key") != record["determinism_key"]:
            problems.append(f"the determinism key of {name} is not the record's")
    listed = report.get("assertions")
    found = [a for a in listed if isinstance(a, dict) and a.get("row") == SPEED_ROW] if isinstance(listed, list) else []
    if len(found) != 1:
        return None, problems + [f"{name} has {len(found)} assertions for this row, expected 1"]
    if golden_check.is_number(found[0].get("measured")):
        measured = found[0]["measured"]
    if found[0].get("result") != "pass":
        problems.append(f"{name} says {found[0].get('result')!r}; render on the dev PC with ARCANI_REFERENCE_MACHINE=1")
    if measured is None or bound is None or measured < bound:
        problems.append(f"measured {measured} times real time, the row is {bound}")
    return measured, problems


def speed_rows(renders, records, bound):
    rows, problems = [], []
    for stem, rate in RENDERS:
        measured, bad = speed_problems(renders, stem, rate, records.get((stem, rate)), bound)
        problems += [f"{SPEED_ROW} for {stem} at {rate} Hz: {p}" for p in bad]
        speed = "no speed" if measured is None else f"{measured:.6g} times real time"
        rows.append(Row(SPEED_ROW, stem, rate, "fail" if bad else "pass", "dev PC",
                        f"{speed}, {stem}-{rate}.report.json"))
    return rows, problems


def thresholds(repo_root):
    """({row id: value text}, problems): every row of the table is mapped or covered, and the reverse."""
    name = "tests/tables/thresholds.tsv"
    try:
        lines = read_text(repo_root / name, name).splitlines()
    except Unusable as exc:
        return {}, [str(exc)]
    table = {}
    for line in lines[1:]:
        if line.strip():
            row_id, value, *_ = [*line.split("\t"), ""]
            table[row_id] = value
    known = {*MAPPED, *COVERED}
    return table, ([f"{name}: row {r} is neither mapped to a test nor listed as covered" for r in table if r not in known]
                   + [f"{name}: row {r} is gone, but the gate reports it" for r in sorted(known - set(table))])


# ------------------------------------------------------------ the S0.5 review


def first_verdict_table(text):
    """[(decision, verdict)] of the first `| Decision | Verdict |` table. Later tables of the review repeat some of
    the decisions as one reviewer saw them."""
    rows, inside = [], False
    for line in text.splitlines():
        if not line.strip().startswith("|"):
            if inside:
                break
            continue
        row = [c.strip().strip("`*").strip() for c in line.strip().strip("|").split("|")]
        if inside and len(row) >= 2 and not set(line.strip()) <= set("|-: "):
            rows.append((row[0], row[1]))
        inside = inside or row[:2] == ["Decision", "Verdict"]
    return rows


def review_outcomes(repo_root):
    """({decision: verdict text}, problems) of the independent architecture review."""
    outcomes, problems = {}, []
    try:
        rows = first_verdict_table(read_text(repo_root / REVIEW, REVIEW))
        for decision in DECISIONS:
            found = [v for d, v in rows if d == decision]
            outcomes[decision] = ", ".join(found) or "no row"
            if len(found) != 1 or found[0] not in OUTCOMES:
                problems.append(f"S0.5 review: {decision} has verdict rows {found}, expected one lock or change")
    except Unusable as exc:
        problems.append(f"S0.5 review: {exc}")
    try:
        for n, line in enumerate(read_text(repo_root / SPINE, SPINE).splitlines(), start=1):
            if "[REVIEW PENDING]" in line:
                problems.append(f"S0.5 review: [REVIEW PENDING] in ARCHITECTURE-SPINE.md, line {n}: {line.strip()[:80]}")
    except Unusable as exc:
        problems.append(f"S0.5 review: {exc}")
    return outcomes, problems


# ------------------------------------------------------------ the report


def table(header, rows):
    # A cell never breaks its row: a line break or a bare pipe from an input file is defused.
    def line(cells):
        return "| " + " | ".join(re.sub(r"(?<!\\)\|", r"\\|", " ".join(str(c).split())) for c in cells) + " |"
    return [line(header), line(["---"] * len(header)), *(line(r) for r in rows)]


def coverage_text(coverage):
    return coverage if isinstance(coverage, str) else json.dumps(coverage)


def gate(args):
    """(done, report text)"""
    repo_root, artifacts = args.repo_root.resolve(), args.artifacts
    golden = repo_root / args.golden_dir
    run, green = {}, False
    try:
        run = read_json(args.run_json, args.run_json.name)
        problems = run_problems(run)
        green = not problems
        problems += stale_problems(repo_root, run.get("headSha"))
    except Unusable as exc:
        problems = [f"run: {exc}"]
    problems += tolerance_problems(repo_root)
    records, accepted, found = signed_renders(repo_root, golden)
    problems += found + compare_problems(repo_root, golden, artifacts / GOLDEN)
    values, found = thresholds(repo_root)
    problems += found
    try:
        bound = float(values.get(SPEED_ROW, ""))
    except ValueError:
        bound = None
    rows = []
    for more, found in (test_rows(repo_root, artifacts), hash_rows(artifacts, records),
                        speed_rows(args.renders, records, bound)):
        rows += more
        problems += found
    outcomes, found = review_outcomes(repo_root)
    problems += found
    done = not problems

    out = ["# v0.1 gate report", "", f"Verdict: {'DONE' if done else 'NOT DONE'}", ""]
    if done:
        out += ["v0.1 is done: every check below passed, every render hash matches its sign-off record, and all eight "
                "renders carry Audio's provisional sign-off."]
    else:
        out += [f"The gate is still open. Reasons ({len(problems)}):", "",
                *(f"- {' '.join(p.split())}" for p in problems)]
    cover = "covered by the green full run" if green else "not shown, since the run given is not a green full run on main"
    hashes = "Each hash is the SHA-256 of the WAV heard."
    if done:
        hashes += (f" The renders on {', '.join(DEFAULT_PLATFORMS)} are compared with it in the rows `determinism` and "
                   "`cross-platform` above.")
    out += ["", "Written by `tools/gate_report.py` from the evidence of one full run on main, the sign-off records, and "
            "the dev PC renders. Do not edit it by hand.",
            "", "## Run", "",
            *table(["Workflow", "Branch", "Event", "Conclusion", "Commit"],
                   [[run.get(k, "missing") for k in ("workflowName", "headBranch", "event", "conclusion", "headSha")]]),
            "", "## Assertions", "",
            "One line per threshold row, starter, and rate. The rows of `test_the_window_passes_every_signal_check` are "
            "measured in windows of a few seconds at the places named, not over the whole render. The other rows read "
            "the whole render, but for block size invariance (0.25 s windows), isolation (60 s windows), drift "
            "(computed for the whole session), and the carrier and spacing rules (computed from the recipe).", "",
            *table(["Row", "Starter", "Rate (Hz)", "Result", "Platform", "Evidence"],
                   [[r.row, r.stem, r.rate, r.result, r.platform, r.evidence] for r in rows]),
            "", "## Other threshold rows", "",
            "These judge a tool, a fixture, or a formula, not a starter render.", "",
            *(f"- `{r}`: {cover}; it {COVERED[r]}." for r in values if r in COVERED),
            "", "## Sign-off records", "",
            hashes, "",
            *table(["Starter", "Rate (Hz)", "Stage", "Signer", "Date", "Heard", "SHA-256"],
                   [[s, r, x["stage"], x["signer"], x["date"], coverage_text(x["coverage"]), x["sha256"]]
                    for (s, r), x in records.items()]),
            "", "## Accepted yes answers", ""]
    if accepted:
        out += ["Heard, noted, and approved by the listener.", "",
                *table(["Starter", "Rate (Hz)", "Item", "Why it is acceptable"], accepted)]
    else:
        out += ["None: every item of every result file read is answered no."]
    out += ["", "## Architecture review (S0.5)", "", *table(["Decision", "Outcome"], outcomes.items()),
            "", "## Left for Phase 1", "",
            "- Full sign-off by a second listener (stage `full`) is Phase 1 work. v0.1 needs the provisional stage only."]
    return done, "\n".join(out) + "\n"


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description="Write the v0.1 gate report (dev PC only, Story 6.7).")
    parser.add_argument("--artifacts", type=Path, required=True, help="folder with one folder per evidence artifact")
    parser.add_argument("--run-json", type=Path, required=True, help="gh run view ID --json ... of the full run")
    parser.add_argument("--renders", type=Path, required=True, help="folder with the dev PC renders and reports")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--golden-dir", type=Path, default=Path("golden"))
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        done, text = gate(args)
    except Exception as exc:  # the report is always written, and a gate that broke is not a pass
        done = False
        text = f"# v0.1 gate report\n\nVerdict: NOT DONE\n\n- the gate itself failed: {type(exc).__name__}: {exc}\n"
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8", newline="\n")
    print(f"gate report: {'DONE' if done else 'NOT DONE'}, written to {args.out}")
    return 0 if done else 1


if __name__ == "__main__":
    sys.exit(main())
