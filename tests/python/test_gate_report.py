"""The v0.1 gate report (Story 6.7, Command Contracts, matrix rows "Gate ...",
and acceptance criteria).

Contract with `tools/gate_report.py --artifacts DIR --run-json FILE --renders
DIR --out FILE [--golden-dir DIR] [--repo-root DIR]`:

- DIR of --artifacts has one folder per artifact: `evidence-windows-x64` with
  catch2.xml and pytest.xml, `evidence-scan-full-windows-x64` with sweep.xml
  and starters.xml, `evidence-golden` with golden-<platform>/manifest.json.
  FILE of --run-json is `gh run view ID --json
  workflowName,headBranch,headSha,event,conclusion,jobs`. --renders holds the
  dev PC's `<stem>-<rate>.wav` and `<stem>-<rate>.report.json`.
- The report is always written. Its first line is a `# ` title and the next
  line that is not blank is `Verdict: DONE` (exit 0) or `Verdict: NOT DONE`
  (exit 1). A missing option exits 2.
- Missing evidence is never a pass: a mapped test that is absent, skipped,
  failed, or in error in the one evidence file its row names fails the row
  and is named by its test ID. The same test skipped in another file is
  ignored.
- The run must be the workflow `full` on main, started by dispatch or
  schedule, with conclusion success and every job of
  tools/ci_verdict.py REQUIRED_JOBS plus `verdict` a success.
- No file may differ from the run's headSha, uncommitted changes included,
  but docs/gate-report-v0.1.md, docs/timeline-guidebook.html,
  docs/design-log.md, _bmad-output/, CLAUDE.md, .claude/, and .agents/.
- The golden manifest lists exactly focus, learn, relax, and sleep, each
  signed `provisional` by Audio at both rates; then golden_check.py's compare
  passes on evidence-golden.
- Render speed comes from the dev PC report: result pass, at the row or
  above, with the WAV hash and the determinism key of the record.
- The six S0.5 decisions each have one `lock` or `change` row in the review
  file, and the spine has no `[REVIEW PENDING]`.
- Report content: for every mapped row, starter, and rate, a line with the
  row id, the stem, the rate, the result (`pass` or `not applicable`), and
  the platform; every other row of tests/tables/thresholds.tsv on a line
  that says "covered by the green full run" with a reason; the eight record
  hashes and the four platforms; the measured render speed; every accepted
  yes with its note; the six S0.5 outcomes; that the window tests are
  measured in windows; full sign-off by a second listener as Phase 1; and
  "v0.1 is done" only when it is.
- Not applicable comes from the recipe: `coupling-timing` for a starter
  without a gamma layer, both binaural isolation rows without a binaural
  layer.

Interface choices of this file, where the spec is silent: the judged files
(recipes, golden, result files, S0.5 files, sprint status, tolerance file,
design log) are read under --repo-root; the starter table, thresholds, and
required jobs may come from the tool's own checkout.

The mapped tests are named here from the modules that hold them, so a renamed
or lost test or window fails here before a full run does. Every case runs on a
temp git repo and evidence files doctored there: one repo is prepared per
worker, and each test doctors its own copy. No test needs a build. The git
tests skip without git.
"""

import copy
import importlib.util
import json
import os
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

import golden_common as g
import listening_common as lc
import test_render_scan as sweep_tests
import test_starters as starter_tests
from assertions import row as table_row

GATE = g.REPO_ROOT / "tools" / "gate_report.py"
GIT = shutil.which("git")
STEMS = ("focus", "learn", "relax", "sleep")
RENDERS = [(s, rate) for s in STEMS for rate in g.RATES]
ARCH = "_bmad-output/planning-artifacts/architecture/architecture-Arcani-2026-10-27"
SPINE = f"{ARCH}/ARCHITECTURE-SPINE.md"
REVIEW = f"{ARCH}/reviews/review-independent-s0-5.md"
DECISIONS = ("AD-4", "AD-5", "AD-9", "AD-19", "AD-20", "Stack")
CPP = g.REPO_ROOT / "tests" / "cpp"

X64 = "evidence-windows-x64"
SCAN = "evidence-scan-full-windows-x64"
CATCH2, PYTEST = f"{X64}/catch2.xml", f"{X64}/pytest.xml"
SWEEP, FULL_LENGTH = f"{SCAN}/sweep.xml", f"{SCAN}/starters.xml"
FILES = (CATCH2, PYTEST, SWEEP, FULL_LENGTH)

BLOCK_CASE = "every starter renders the same samples at every block size in every window"
DRIFT_CASE = "drift: every compile-accepted recipe is under row drift-8h at both rates"
ISOLATION_CASE = ("isolation: the Sleep starter passes both rows with either ear muted, at full level and in the fade")
WINDOW_ROWS = ("reference-match", "envelope-shape", "frequency-accuracy", "coupling-timing", "gain-ramp-min")
VALIDATOR_ROWS = ("carrier-rule", "spacing-rule")
FULL_LENGTH_ROWS = ("limiter-idle", "loudness-tolerance", "true-peak")
SWEEP_ROWS = ("click-level", "dropout-length", "invalid-samples")
ISOLATION_ROWS = ("binaural-isolation-engine", "binaural-isolation-master")
HASH_ROWS = ("determinism", "cross-platform")
MAPPED = (*WINDOW_ROWS, *VALIDATOR_ROWS, *FULL_LENGTH_ROWS, *SWEEP_ROWS, "block-size-invariance", "drift-8h",
          *ISOLATION_ROWS, *HASH_ROWS, "render-speed")

needs_git = pytest.mark.skipif(GIT is None, reason="git is not on PATH")


def window_test(stem, rate, place):
    return f"{starter_tests.test_the_window_passes_every_signal_check.__name__}[{stem}-{rate}-{place}]"


def validator_test(stem, rate):
    return f"{starter_tests.test_the_validator_passes_in_final_mode_with_the_expected_spacing.__name__}[{stem}-{rate}]"


def full_length_test(stem, rate):
    name = starter_tests.test_full_length_final_render_passes_every_assertion_and_ends_at_zero.__name__
    return f"{name}[{stem}-{rate}]"


def sweep_test(stem, rate):
    name = sweep_tests.test_full_sweep_every_recipe_at_full_length_passes_the_stream_scan.__name__
    return f"{name}[{stem}.json-{rate}]"


def places(stem):
    return [place for place, _ in starter_tests.STARTERS[stem]["windows"]]


def ci_verdict():
    spec = importlib.util.spec_from_file_location("ci_verdict_for_gate", g.REPO_ROOT / "tools" / "ci_verdict.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ------------------------------------------------------------ evidence


def evidence_cases():
    """{file: [[classname, name, status]]} of a green full run. The full-tier tests are skipped in the plain pytest
    run, as in CI, so a gate that looked there would fail or, worse, pass on the wrong file."""
    starters, scan = "tests.python.test_starters", "tests.python.test_render_scan"
    catch2 = "arcani_tests.exe.global"
    out = {f: [] for f in FILES}
    for case in (BLOCK_CASE, DRIFT_CASE):
        out[CATCH2].append([catch2, case, "pass"])
        out[CATCH2] += [[catch2, f"{case}/{s}.json@{rate}", "pass"] for s, rate in RENDERS]
    out[CATCH2].append([catch2, ISOLATION_CASE, "pass"])
    for s, rate in RENDERS:
        out[PYTEST] += [[starters, window_test(s, rate, place), "pass"] for place in places(s)]
        out[PYTEST].append([starters, validator_test(s, rate), "pass"])
        out[PYTEST].append([starters, full_length_test(s, rate), "skipped"])
        out[PYTEST].append([scan, sweep_test(s, rate), "skipped"])
        out[FULL_LENGTH].append([starters, full_length_test(s, rate), "pass"])
        out[SWEEP].append([scan, sweep_test(s, rate), "pass"])
    return out


def write_junit(path, cases):
    root = ET.Element("testsuites")
    suite = ET.SubElement(root, "testsuite", name="suite", tests=str(len(cases)))
    for classname, name, state in cases:
        case = ET.SubElement(suite, "testcase", classname=classname, name=name, time="0.01")
        if state != "pass":
            ET.SubElement(case, state, message="doctored").text = "doctored"
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def speed_report(rate, key, measured, result="pass"):
    row = table_row("render-speed")
    return {"engine_version": "0.0.1", "sample_rate": rate, "mode": "final", "determinism_key": key, "assertions": [
        {"name": "render speed", "row": "render-speed", "threshold": row.value, "unit": row.unit, "measured": measured,
         "result": result, "note": ""}]}


class Gate:
    """A repo where v0.1 is done, its evidence, and the dev PC renders. Doctor it, then `run`."""

    def __init__(self, tmp):
        self.repo, self.artifacts, self.renders = tmp / "repo", tmp / "artifacts", tmp / "renders"
        self.run_json, self.out = tmp / "run.json", self.repo / "docs" / "gate-report-v0.1.md"
        for rel in ("ci/hash_tolerance.json", "docs/design-log.md", "tests/tables/thresholds.tsv",
                    "tests/tables/ranges.tsv", "tools/ci_verdict.py", SPINE, REVIEW,
                    "_bmad-output/implementation-artifacts/sprint-status.yaml", "recipes/recipe.schema.json"):
            self.path(rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(g.REPO_ROOT / rel, self.path(rel))
        g.sprint_copy(self.path("_bmad-output/implementation-artifacts/sprint-status.yaml"), "in-progress")
        for rel in ("engine/README.md", "docs/signal-spec.md", "docs/timeline-guidebook.html", "CLAUDE.md",
                    ".claude/settings.json", ".agents/notes.md"):
            self.path(rel).parent.mkdir(parents=True, exist_ok=True)
            self.path(rel).write_text("text\n", encoding="utf-8")
        self.made = {(g.stem_of(recipe), rate): (data, key) for (recipe, rate), (data, key) in g.fake_renders().items()}
        g.signed_copy(self.repo, {(f"recipes/{s}.json", rate): (g.sha256_bytes(data), key)
                                  for (s, rate), (data, key) in self.made.items()})
        self.cases = evidence_cases()
        rows = [{"recipe": f"recipes/{s}.json", "rate": rate, "exit_code": 0, "sha256": self.sha(s, rate),
                 "determinism_key": self.made[(s, rate)][1]} for s, rate in RENDERS]
        for p in g.PLATFORMS:
            g.write_json(self.manifest(p), {"platform": p, "renders": rows})
        self.renders.mkdir()
        for (s, rate), (data, key) in self.made.items():
            (self.renders / f"{s}-{rate}.wav").write_bytes(data)
            g.write_json(self.report(s, rate), speed_report(rate, key, self.speed(s, rate)))
        jobs = ["gate", *ci_verdict().REQUIRED_JOBS, "verdict"]
        self.meta = {"workflowName": "full", "headBranch": "main", "headSha": None, "event": "workflow_dispatch",
                     "conclusion": "success", "jobs": [{"name": j, "status": "completed", "conclusion": "success"}
                                                       for j in jobs]}
        self.git("init", "-q", "--template=")
        self.git("config", "core.autocrlf", "false")
        self.commit()

    def copy(self, tmp):
        """The same gate under another folder, nothing shared with this one."""
        source = self.repo.parent
        for name in ("repo", "artifacts", "renders"):
            shutil.copytree(source / name, tmp / name)
        new = copy.copy(self)
        new.repo, new.artifacts, new.renders = tmp / "repo", tmp / "artifacts", tmp / "renders"
        new.run_json, new.out = tmp / "run.json", new.repo / "docs" / "gate-report-v0.1.md"
        new.made, new.cases, new.meta = (copy.deepcopy(x) for x in (self.made, self.cases, self.meta))
        return new

    def path(self, rel):
        return self.repo / rel

    def sha(self, stem, rate):
        return g.sha256_bytes(self.made[(stem, rate)][0])

    def speed(self, stem, rate):
        """A whole number well above the row, another one for each render."""
        return int(table_row("render-speed").value) * 5 + RENDERS.index((stem, rate))

    def manifest(self, platform):
        return self.artifacts / "evidence-golden" / f"golden-{platform}" / "manifest.json"

    def report(self, stem, rate):
        return self.renders / f"{stem}-{rate}.report.json"

    def record(self, stem, rate):
        return self.path(f"golden/records/{stem}-{rate}.json")

    def git(self, *args):
        env = {**os.environ, "GIT_AUTHOR_NAME": "Arcani test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
               "GIT_COMMITTER_NAME": "Arcani test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
        r = subprocess.run([GIT, *args], cwd=self.repo, capture_output=True, text=True, timeout=120, env=env)
        assert r.returncode == 0, r.stdout + r.stderr
        return r.stdout.strip()

    def commit(self, of_run=True):
        """Commits everything; of_run makes it the commit the full run was on."""
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", "step")
        if of_run:
            self.meta["headSha"] = self.git("rev-parse", "HEAD")

    def edit(self, path, change):
        data = g.read_json(path)
        change(data)
        g.write_json(path, data)

    def set_case(self, file, name, state):
        """Gives one test another state in one evidence file; None takes it away."""
        found = [c for c in self.cases[file] if c[1] == name]
        assert len(found) == 1, (file, name)
        if state is None:
            self.cases[file].remove(found[0])
        else:
            found[0][2] = state

    def job(self, name):
        return next(j for j in self.meta["jobs"] if j["name"] == name)

    def resign(self, stem, rate, values=None, **change):
        """Another result file text for a signed render, with a record that holds its hash."""
        recipe = f"recipes/{stem}.json"
        path = lc.write_result(self.repo, recipe, rate, text=lc.result_text(recipe, rate, values={
            "wav sha256": self.sha(stem, rate), "coverage": "full", **(values or {})}, **change))
        self.edit(self.record(stem, rate), lambda d: d.update(listening_result_sha256=g.lf_sha256(path)))

    def write_evidence(self):
        for file, cases in self.cases.items():
            write_junit(self.artifacts / file, cases)
        g.write_json(self.run_json, self.meta)

    def args(self):
        return ["--artifacts", self.artifacts, "--run-json", self.run_json, "--renders", self.renders, "--out",
                self.out, "--golden-dir", self.path("golden"), "--repo-root", self.repo]

    def run(self, write=True):
        if write:
            self.write_evidence()
        r = g.run_tool(GATE, self.args(), cwd=self.repo)
        assert "Traceback" not in g.output(r), g.output(r)
        assert self.out.is_file(), f"no report written: {g.output(r)}"
        text = self.out.read_text(encoding="utf-8")
        head = [line for line in text.splitlines() if line.strip()][:2]
        assert head[0].startswith("# "), head
        assert head[1] == ("Verdict: DONE" if r.returncode == 0 else "Verdict: NOT DONE"), (r.returncode, head)
        assert r.returncode in (0, 1), g.output(r)
        return r.returncode, text


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    return Gate(tmp_path_factory.mktemp("gate"))


@pytest.fixture
def gate(prepared, tmp_path):
    return prepared.copy(tmp_path)


def done(gate, **kw):
    code, text = gate.run(**kw)
    assert code == 0, text
    return text


def not_done(gate, *needles, **kw):
    """NOT DONE, and one line of the report holds every needle."""
    code, text = gate.run(**kw)
    assert code == 1, text
    assert "v0.1 is done" not in text, text
    assert [line for line in text.splitlines() if all(n in line for n in needles)], (needles, text)
    return text


def failing(text):
    """{(row, stem, rate)} of the assertion table lines whose result is fail."""
    cells = [[c.strip() for c in line.split("|")[1:5]] for line in text.splitlines() if line.startswith("| ")]
    return {(c[0], c[1], int(c[2])) for c in cells if len(c) == 4 and c[3] == "fail"}


def gate_module():
    spec = importlib.util.spec_from_file_location("gate_report_for_tests", GATE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ------------------------------------------------------------ the mapped tests exist


def test_every_test_file_named_as_cover_exists():
    named = {name for reason in gate_module().COVERED.values() for name in re.findall(r"\w+\.(?:py|cpp)", reason)}
    assert len(named) > 5, named
    assert [n for n in sorted(named) if not (g.REPO_ROOT / "tests" / ("cpp" if n.endswith(".cpp") else "python")
                                             / n).is_file()] == []


def test_the_mapped_tests_and_rows_exist():
    windows = {p.id for p in starter_tests.WINDOW_CASES}
    assert windows == {f"{s}-{rate}-{place}" for s, rate in RENDERS for place in places(s)}
    assert {(f"{s}.json", rate) for s, rate in RENDERS} <= set(sweep_tests.FULL_PARAMS)
    # Catch2 names, joined where the source wraps a string.
    text = "".join(p.read_text(encoding="utf-8") for p in sorted(CPP.glob("*.cpp")))
    for case in (BLOCK_CASE, DRIFT_CASE, ISOLATION_CASE):
        assert text.count(f'TEST_CASE("{case}"') == 1, case
    assert set(MAPPED) <= set(threshold_ids()), set(MAPPED) - set(threshold_ids())


def test_the_gate_tool_is_not_run_in_ci():
    for path in sorted((g.REPO_ROOT / ".github" / "workflows").glob("*.y*ml")):
        assert "gate_report.py" not in path.read_text(encoding="utf-8"), path.name


# ------------------------------------------------------------ a report that says DONE


def threshold_ids():
    lines = (g.REPO_ROOT / "tests" / "tables" / "thresholds.tsv").read_text(encoding="utf-8").splitlines()
    return [line.split("\t")[0] for line in lines[1:] if line.strip()]


def has_word(text, word):
    """The word on its own, so row `determinism` is not found in a longer id."""
    return re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", text) is not None


def row_lines(text, row, stem=None, rate=None):
    return [line for line in text.splitlines() if has_word(line, row) and (stem is None or has_word(line, stem))
            and (rate is None or re.search(rf"(?<!\d){rate}(?!\d)", line))]


COVERED = "covered by the green full run"


def covered_problems(text, ids):
    """Threshold rows in neither list, in both, or listed as covered without a reason."""
    p = []
    for row in ids:
        lines = [line for line in row_lines(text, row) if COVERED in line]
        if row in MAPPED:
            p += [f"{row}: mapped, but listed as covered"] if lines else []
        elif not lines:
            p.append(f"{row}: in neither list")
        else:
            reason = re.sub(rf"[|`*:.,;\s-]|{COVERED}", " ", lines[0].replace(row, ""))
            if len(reason.split()) < 3:
                p.append(f"{row}: no reason: {lines[0]}")
    return p


@needs_git
def test_a_done_report_holds_everything_the_gate_asks_for(gate):
    note = "the 40 Hz flutter is a little rough near 12 minutes, fine at this level"
    gate.resign("focus", 48000, answers={"Roughness of the gamma AM": ("yes", note)})
    gate.commit()
    text = done(gate)
    recipes = {s: g.read_json(gate.path(f"recipes/{s}.json")) for s in STEMS}
    for row in MAPPED:
        for s, rate in RENDERS:
            lines = row_lines(text, row, s, rate)
            assert lines, (row, s, rate, text)
            absent = (row == "coupling-timing" and "gamma_pac" not in recipes[s]) or (
                row in ISOLATION_ROWS and "binaural" not in recipes[s])
            want = "not applicable" if absent else "pass"
            assert all(want in line.lower() for line in lines), (row, s, rate, lines)
            if absent:
                assert not [x for x in lines if re.search(r"\bpass\b", x)], lines
            elif row == "render-speed":
                assert any("dev PC" in x and has_word(x, str(gate.speed(s, rate))) for x in lines), lines
            elif row not in HASH_ROWS:
                assert all("windows-x64" in x for x in lines), lines
    # Each mapped row names its artifact, its file, and its test.
    for row, s, rate, file, name in (
            ("frequency-accuracy", "learn", 44100, PYTEST, window_test("learn", 44100, "seam")),
            ("spacing-rule", "relax", 48000, PYTEST, validator_test("relax", 48000)),
            ("true-peak", "sleep", 44100, FULL_LENGTH, full_length_test("sleep", 44100)),
            ("click-level", "focus", 48000, SWEEP, sweep_test("focus", 48000)),
            ("drift-8h", "sleep", 48000, CATCH2, f"{DRIFT_CASE}/sleep.json@48000"),
            ("block-size-invariance", "relax", 44100, CATCH2, f"{BLOCK_CASE}/relax.json@44100"),
            ("binaural-isolation-master", "sleep", 44100, CATCH2, ISOLATION_CASE)):
        artifact, xml = file.split("/")
        assert [x for x in row_lines(text, row, s, rate) if artifact in x and xml in x and name in x], (row, name, text)
    assert covered_problems(text, threshold_ids()) == []
    assert covered_problems(text, ["no-such-row"]) == ["no-such-row: in neither list"]  # must fail
    # Records, platforms, the run, the accepted yes, S0.5, and what is left for Phase 1.
    for s, rate in RENDERS:
        assert [x for x in text.splitlines() if gate.sha(s, rate) in x], (s, rate)
    for needle in (*g.PLATFORMS, gate.meta["headSha"], "v0.1 is done"):
        assert needle in text, needle
    accepted = [x for x in text.splitlines() if note in x]
    assert len(accepted) == 1 and "Roughness of the gamma AM" in accepted[0], accepted
    assert has_word(accepted[0], "focus") and "48000" in accepted[0], accepted
    review = gate.path(REVIEW).read_text(encoding="utf-8")
    for decision in DECISIONS:
        outcome = re.search(rf"^\| {decision} \| (lock|change) \|", review, re.M)[1]
        assert [x for x in text.splitlines() if has_word(x, decision) and has_word(x, outcome)], (decision, outcome)
    lower = [x.lower() for x in text.splitlines()]
    assert [x for x in lower if "window" in x and "measured" in x], "it does not say what is measured in windows"
    assert [x for x in lower if "phase 1" in x and "second listener" in x], "it does not list the full sign-off"
    # The report is a document: no listed term, no em dash.
    r = lc.run(lc.WORDING, [gate.out])
    assert r.returncode == 0, lc.output(r)


@needs_git
def test_a_scheduled_run_counts_too(gate):
    gate.meta["event"] = "schedule"
    done(gate)


@needs_git
def test_pending_never_passes_the_gate_though_compare_alone_lets_it(gate):
    # A pending entry with equal renders passes golden_check.py compare while 6.7 is open.
    def change(d):
        d["entries"][2].update(status="pending", story="6-5-relax-starter")

    gate.edit(gate.path("golden/manifest.json"), change)
    for rate in g.RATES:
        gate.record("relax", rate).unlink()
    gate.path("golden/wav/relax-48000.wav").unlink()
    gate.commit()
    root = gate.artifacts / "evidence-golden"
    gate.write_evidence()
    alone = g.check(["compare", root, "--golden-dir", gate.path("golden"), "--repo-root", gate.repo, "--sprint-status",
                     gate.path("_bmad-output/implementation-artifacts/sprint-status.yaml")])
    assert "pending" in g.output(alone) and "pending late" not in g.output(alone), g.output(alone)
    text = not_done(gate, "relax", "pending")
    assert not [x for x in text.splitlines() if "learn" in x and "pending" in x], text


# ------------------------------------------------------------ evidence must-fails


MAPPED_CASES = {
    "window": (PYTEST, window_test("focus", 44100, "seam"), WINDOW_ROWS, [("focus", 44100)]),
    "validator": (PYTEST, validator_test("learn", 48000), VALIDATOR_ROWS, [("learn", 48000)]),
    "full-length": (FULL_LENGTH, full_length_test("relax", 44100), FULL_LENGTH_ROWS, [("relax", 44100)]),
    "sweep": (SWEEP, sweep_test("sleep", 48000), SWEEP_ROWS, [("sleep", 48000)]),
    "block-size": (CATCH2, f"{BLOCK_CASE}/focus.json@48000", ["block-size-invariance"], [("focus", 48000)]),
    "drift": (CATCH2, f"{DRIFT_CASE}/learn.json@44100", ["drift-8h"], [("learn", 44100)]),
    "isolation": (CATCH2, ISOLATION_CASE, ISOLATION_ROWS, [("sleep", 44100), ("sleep", 48000)]),
}


@needs_git
@pytest.mark.parametrize("state", [None, "skipped", "failure", "error"], ids=["absent", "skipped", "failed", "error"])
@pytest.mark.parametrize("case", list(MAPPED_CASES))
def test_a_mapped_test_that_did_not_pass_fails_its_row(gate, case, state):
    file, name, rows, renders = MAPPED_CASES[case]
    gate.set_case(file, name, state)
    text = not_done(gate, name)
    assert failing(text) == {(row, *render) for row in rows for render in renders}, text
    assert COVERED in text, text  # the run itself was green


@needs_git
@pytest.mark.parametrize("stem, rate", RENDERS)
def test_every_window_of_every_starter_is_required(gate, stem, rate):
    lost = [window_test(stem, rate, place) for place in places(stem)]
    for name in lost:
        gate.set_case(PYTEST, name, None)
    text = not_done(gate, lost[0])
    assert not [name for name in lost if name not in text], text


@needs_git
def test_a_pass_in_another_file_does_not_count(gate):
    # The plain pytest run says pass, the file the row names says skipped.
    name = full_length_test("focus", 48000)
    gate.set_case(PYTEST, name, "pass")
    gate.set_case(FULL_LENGTH, name, "skipped")
    not_done(gate, name)


@needs_git
def test_a_pass_of_the_same_name_in_another_module_does_not_count(gate):
    name = validator_test("focus", 44100)
    gate.set_case(PYTEST, name, None)
    gate.cases[PYTEST].append(["tests.python.test_other", name, "pass"])
    not_done(gate, name)


@needs_git
@pytest.mark.parametrize("artifact", [X64, SCAN, "evidence-golden"])
def test_a_missing_artifact_is_named(gate, artifact):
    gate.write_evidence()
    shutil.rmtree(gate.artifacts / artifact)
    not_done(gate, artifact, write=False)


@needs_git
@pytest.mark.parametrize("file", [*FILES, "evidence-golden/golden-macos-arm64/manifest.json"])
@pytest.mark.parametrize("how", ["missing", "broken"])
def test_a_missing_or_broken_evidence_file_is_named(gate, file, how):
    gate.write_evidence()
    if how == "missing":
        (gate.artifacts / file).unlink()
    else:
        (gate.artifacts / file).write_text("<testsuites><testsuite>", encoding="utf-8")
    not_done(gate, file.rsplit("/", 2)[-2] if file.endswith(".json") else file.rsplit("/", 1)[1], write=False)


@needs_git
def test_no_artifacts_at_all_still_writes_a_report(gate):
    g.write_json(gate.run_json, gate.meta)
    assert not (gate.artifacts / X64).exists()
    shutil.rmtree(gate.artifacts)
    not_done(gate, X64, write=False)


# ------------------------------------------------------------ the run


BAD_RUNS = {
    "pull-request": ({"event": "pull_request"}, "pull_request"),
    "push": ({"event": "push"}, "push"),
    "branch": ({"headBranch": "story/6-7-sign-off-and-gate-report"}, "story/6-7-sign-off-and-gate-report"),
    "workflow": ({"workflowName": "fast"}, "fast"),
    "failed": ({"conclusion": "failure"}, "failure"),
    "running": ({"conclusion": ""}, "conclusion"),
}


@needs_git
@pytest.mark.parametrize("case", list(BAD_RUNS))
def test_a_wrong_run_is_not_done(gate, case):
    change, needle = BAD_RUNS[case]
    gate.meta.update(change)
    text = not_done(gate, needle)
    assert COVERED not in text, text
    for row in set(threshold_ids()) - set(MAPPED):
        assert row_lines(text, row), (row, text)


@needs_git
@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "skipped", None], ids=str)
@pytest.mark.parametrize("job", ["android-arm64", "long-continuous-48k", "verdict"])
def test_a_required_job_that_did_not_succeed_is_named(gate, job, conclusion):
    # The run's own conclusion still says success, so only the job can fail it.
    if conclusion is None:
        gate.meta["jobs"].remove(gate.job(job))
    else:
        gate.job(job)["conclusion"] = conclusion
    not_done(gate, job)


@needs_git
def test_a_skipped_nightly_is_not_done(gate):
    # nightly_gate.py skips every job but gate and verdict, and the run still concludes success.
    gate.meta["event"] = "schedule"
    for job in ci_verdict().REQUIRED_JOBS:
        gate.job(job)["conclusion"] = "skipped"
    text = not_done(gate, "windows-x64", "skipped")
    assert [x for x in text.splitlines() if "scan-full-windows-x64" in x and "skipped" in x], text


@needs_git
@pytest.mark.parametrize("how", ["missing", "broken", "no-jobs"])
def test_unreadable_run_data_is_not_done(gate, how):
    gate.write_evidence()
    if how == "missing":
        gate.run_json.unlink()
    elif how == "broken":
        gate.run_json.write_text("{", encoding="utf-8")
    else:
        g.write_json(gate.run_json, {k: v for k, v in gate.meta.items() if k != "jobs"})
    not_done(gate, "jobs" if how == "no-jobs" else "run.json", write=False)


@needs_git
def test_run_data_with_a_byte_order_mark_is_read(gate):
    # Windows PowerShell 5.1 writes one with -Encoding utf8.
    gate.write_evidence()
    gate.run_json.write_bytes(b"\xef\xbb\xbf" + gate.run_json.read_bytes())
    done(gate, write=False)


@needs_git
def test_a_gate_that_breaks_is_not_done_and_still_writes_a_report(gate, monkeypatch):
    def broken(*_):
        raise RuntimeError("doctored failure")

    gate.write_evidence()
    module = gate_module()
    monkeypatch.setattr(module, "review_outcomes", broken)  # the last check, after all others passed
    assert module.main([str(a) for a in gate.args()]) == 1
    text = gate.out.read_text(encoding="utf-8")
    assert "Verdict: NOT DONE" in text.splitlines() and "Verdict: DONE" not in text, text
    assert "doctored failure" in text, text


# ------------------------------------------------------------ stale runs


@needs_git
@pytest.mark.parametrize("how", ["committed", "modified", "staged", "untracked", "deleted"])
def test_a_file_that_differs_from_the_run_is_named(gate, how):
    rel = "engine/new.cpp" if how == "untracked" else "engine/README.md"
    if how == "deleted":
        gate.path(rel).unlink()
    else:
        gate.path(rel).write_text("changed\n", encoding="utf-8")
    if how == "committed":
        gate.commit(of_run=False)
    elif how == "staged":
        gate.git("add", "-A")
    not_done(gate, rel)


@needs_git
@pytest.mark.parametrize("rel", ["docs/signal-spec.md", "recipes/recipe.schema.json", "tests/tables/ranges.tsv",
                                 "tools/ci_verdict.py", "docs/listening-results/focus-48000.md"])
def test_only_the_named_records_may_change_after_the_run(gate, rel):
    path = gate.path(rel)
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8", newline="\n")
    gate.commit(of_run=False)
    not_done(gate, rel)


@needs_git
@pytest.mark.parametrize("committed", [True, False], ids=["committed", "uncommitted"])
def test_records_that_may_change_after_the_run_do_not_make_it_stale(gate, committed):
    for rel in ("docs/gate-report-v0.1.md", "docs/timeline-guidebook.html", "docs/design-log.md", "CLAUDE.md",
                "_bmad-output/implementation-artifacts/deferred-work.md", ".claude/settings.json", ".agents/notes.md"):
        path = gate.path(rel)
        before = path.read_text(encoding="utf-8") if path.is_file() else ""
        path.write_text(before + "\nmore\n", encoding="utf-8", newline="\n")
    if committed:
        gate.commit(of_run=False)
    done(gate)


@needs_git
def test_a_run_of_an_unknown_commit_is_not_done(gate):
    gate.meta["headSha"] = "f" * 40
    not_done(gate, "f" * 40)


# ------------------------------------------------------------ sign-off and hashes


def drop_entry(data):
    data["entries"].pop(1)


def extra_entry(data):
    data["entries"].append({"name": "extra", "recipe": g.SELF_RECIPE, "rates": [44100, 48000], "mode": "final"})


@needs_git
def test_a_starter_missing_from_the_manifest_is_named(gate):
    gate.edit(gate.path("golden/manifest.json"), drop_entry)
    for name in ("records/learn-44100.json", "records/learn-48000.json", "wav/learn-48000.wav"):
        gate.path(f"golden/{name}").unlink()
    gate.commit()
    not_done(gate, "learn")


@needs_git
def test_an_extra_manifest_entry_is_named(gate):
    # Sound in itself: a recipe, records, a pointer, result files, and equal renders.
    gate.edit(gate.path("golden/manifest.json"), extra_entry)
    recipe = gate.path(g.SELF_RECIPE)
    recipe.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(g.REPO_ROOT / g.SELF_RECIPE, recipe)
    for rate in g.RATES:
        sha = g.fake_sha(g.SELF_STEM, rate)
        rec = g.record(g.SELF_RECIPE, rate, sha)
        g.write_json(gate.record(g.SELF_STEM, rate), rec)
        lc.write_result(gate.repo, g.SELF_RECIPE, rate, text=g.listened(g.SELF_RECIPE, rate, sha))
        for p in g.PLATFORMS:
            gate.edit(gate.manifest(p), lambda d: d["renders"].append({
                "recipe": g.SELF_RECIPE, "rate": rate, "exit_code": 0, "sha256": sha,
                "determinism_key": rec["determinism_key"]}))
    gate.path(f"golden/wav/{g.SELF_STEM}-48000.wav").write_bytes(
        g.pointer_text(g.fake_sha(g.SELF_STEM, 48000), 288044).encode("ascii"))
    gate.commit()
    not_done(gate, "extra")


@needs_git
def test_a_tolerance_entry_is_not_done(gate):
    # Tolerance mode compares WAVs, and evidence-golden holds none: the gate cannot judge such a platform.
    g.write_tolerance(gate.path("ci/hash_tolerance.json"), [g.tolerance_entry("macos-arm64", "focus", 48000)])
    gate.commit()
    not_done(gate, "ci/hash_tolerance.json", "macos-arm64", "golden-focus-48000")


@needs_git
def test_a_record_over_a_result_file_that_does_not_approve_is_named(gate):
    # The sign-off tool refuses such a file; a record made by hand is caught here.
    gate.resign("learn", 48000, answers={"Loudness": "yes"})
    gate.commit()
    not_done(gate, "learn-48000.md", "Loudness", "note")


@needs_git
@pytest.mark.parametrize("change, needle", [
    ({"signer": "Second listener"}, "listener"), ({"date": "2026-12-16"}, "date"), ({"coverage": [[0, 10]]}, "coverage"),
], ids=["signer", "date", "coverage"])
def test_a_record_unlike_its_result_file_is_named(gate, change, needle):
    gate.edit(gate.record("learn", 44100), lambda d: d.update(change))
    gate.commit()
    not_done(gate, "learn-44100.md", f"field {needle}", "record")


@needs_git
def test_notes_about_other_bytes_than_the_record_are_named(gate):
    # The record holds the right hash of these notes, so nothing else can catch it.
    gate.resign("focus", 48000, values={"wav sha256": lc.ANY_SHA})
    gate.commit()
    not_done(gate, "focus-48000.md", "wav sha256")


@needs_git
def test_a_pipe_in_a_note_is_refused_bare_and_shown_whole_when_escaped(gate):
    gate.resign("focus", 48000, answers={"Loudness": ("yes", "quiet | fine")})
    gate.commit()
    not_done(gate, "focus-48000.md", "item Loudness")
    gate.resign("focus", 48000, answers={"Loudness": ("yes", "quiet \\| fine")})
    gate.commit()
    assert "| focus | 48000 | Loudness | quiet \\| fine |" in done(gate).splitlines()


@needs_git
def test_a_golden_pointer_with_another_hash_than_its_record_fails_compare(gate):
    gate.path("golden/wav/focus-48000.wav").write_bytes(g.pointer_text(lc.ANY_SHA, 288044).encode("ascii"))
    gate.commit()
    not_done(gate, "golden compare", "focus-48000")


@needs_git
def test_an_orphan_record_fails_compare(gate):
    shutil.copyfile(gate.record("focus", 44100), gate.record("orphan", 44100))
    gate.commit()
    not_done(gate, "golden compare", "orphan-44100")


@needs_git
def test_a_starter_with_a_binaural_layer_and_no_isolation_test_fails_both_rows(gate):
    layer = g.read_json(gate.path("recipes/sleep.json"))["binaural"]
    gate.edit(gate.path("recipes/focus.json"), lambda d: d.update(binaural=layer))
    gate.commit()
    text = not_done(gate, "binaural-isolation-master", "focus", "no test")
    assert failing(text) == {(row, "focus", rate) for row in ISOLATION_ROWS for rate in g.RATES}, text


@needs_git
@pytest.mark.parametrize("change", ["added", "removed"])
def test_a_threshold_row_in_neither_list_is_named(gate, change):
    path = gate.path("tests/tables/thresholds.tsv")
    text = path.read_text(encoding="utf-8")
    line = next(x for x in text.splitlines(keepends=True) if x.startswith("click-level\t"))
    new = text + line.replace("click-level", "brand-new-row", 1) if change == "added" else text.replace(line, "")
    path.write_text(new, encoding="utf-8", newline="\n")
    gate.commit()
    not_done(gate, "thresholds.tsv", "brand-new-row" if change == "added" else "click-level")


@needs_git
@pytest.mark.parametrize("rate", g.RATES)
def test_seven_of_eight_signed_names_the_render(gate, rate):
    """The entry lists both rates but one record is not there; then it lists only the rate that is signed."""
    gate.record("relax", rate).unlink()
    if rate == 48000:
        gate.path("golden/wav/relax-48000.wav").unlink()
    gate.commit()
    not_done(gate, "relax", str(rate))
    left = next(x for x in g.RATES if x != rate)
    gate.edit(gate.path("golden/manifest.json"), lambda d: d["entries"][2].update(rates=[left]))
    gate.commit()
    not_done(gate, "relax", str(rate))


@needs_git
@pytest.mark.parametrize("change, needle", [({"signer": "Second listener"}, "Second listener"), ({"stage": "full"}, "full")],
                         ids=["signer", "stage"])
def test_a_record_that_is_not_a_provisional_sign_off_by_audio_is_named(gate, change, needle):
    gate.edit(gate.record("sleep", 44100), lambda d: d.update(change))
    gate.commit()
    not_done(gate, "sleep", "44100", needle)


@needs_git
def test_a_result_file_changed_after_sign_off_is_named(gate):
    path = gate.path(g.result_rel("recipes/learn.json", 44100))
    path.write_text(path.read_text(encoding="utf-8").replace("RX not used", "RX used"), encoding="utf-8", newline="\n")
    gate.commit()
    not_done(gate, "learn-44100.md")


@needs_git
@pytest.mark.parametrize("platform", g.PLATFORMS)
def test_a_differing_platform_hash_is_named(gate, platform):
    def change(d):
        d["renders"][3]["sha256"] = g.fake_sha("learn", 48000, "other")

    gate.edit(gate.manifest(platform), change)
    text = not_done(gate, "learn", "48000", platform)
    assert failing(text) == {(row, "learn", 48000) for row in HASH_ROWS}, text


@needs_git
def test_platforms_that_agree_on_other_bytes_than_the_record_fail(gate):
    for p in g.PLATFORMS:
        gate.edit(gate.manifest(p), lambda d: d["renders"][0].update(sha256=g.fake_sha("focus", 44100, "new")))
    not_done(gate, "focus", "44100")


@needs_git
def test_a_failed_golden_render_is_named(gate):
    gate.edit(gate.manifest("android-arm64"), lambda d: d["renders"][7].update(exit_code=4))
    not_done(gate, "sleep", "48000", "android-arm64")


# ------------------------------------------------------------ render speed


def slow(factor, result):
    def change(gate):
        key = gate.made[("learn", 48000)][1]
        g.write_json(gate.report("learn", 48000),
                     speed_report(48000, key, table_row("render-speed").value * factor, result))
    return change


def other_key(gate):
    gate.edit(gate.report("learn", 48000), lambda d: d["determinism_key"].update(recipe_hash="0" * 64))


def other_wav(gate):
    path = gate.renders / "learn-48000.wav"
    path.write_bytes(path.read_bytes() + b"\0")


BAD_SPEED = {
    "under-the-row": slow(0.5, "fail"),
    "under-the-row-but-says-pass": slow(0.5, "pass"),
    "not-the-reference-machine": slow(5, "not_applicable"),
    "no-speed-assertion": lambda gate: gate.edit(gate.report("learn", 48000), lambda d: d.update(assertions=[])),
    "another-determinism-key": other_key,
    "another-wav": other_wav,
    "no-report": lambda gate: gate.report("learn", 48000).unlink(),
    "no-wav": lambda gate: (gate.renders / "learn-48000.wav").unlink(),
}


@needs_git
@pytest.mark.parametrize("case", list(BAD_SPEED))
def test_render_speed_that_is_not_proved_is_named(gate, case):
    BAD_SPEED[case](gate)
    text = not_done(gate, "render-speed", "learn", "48000")
    assert not [x for x in row_lines(text, "render-speed", "focus", 48000) if "fail" in x.lower()], text


# ------------------------------------------------------------ the S0.5 review


def pending_tag(gate):
    path = gate.path(SPINE)
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^### AD-9: .*$", text, re.M)
    path.write_text(text.replace(m[0], m[0] + " [REVIEW PENDING]"), encoding="utf-8", newline="\n")


def verdict_row(change):
    def doctor(gate):
        path = gate.path(REVIEW)
        text = path.read_text(encoding="utf-8")
        m = re.search(r"^\| AD-9 \| change \|.*\n", text, re.M)
        path.write_text(text.replace(m[0], change(m[0])), encoding="utf-8", newline="\n")
    return doctor


BAD_REVIEWS = {
    "pending-tag": (pending_tag, "REVIEW PENDING"),
    "no-row": (verdict_row(lambda line: ""), "AD-9"),
    "pending-verdict": (verdict_row(lambda line: line.replace("| change |", "| pending |", 1)), "AD-9"),
    "two-rows": (verdict_row(lambda line: line + line), "AD-9"),
    "no-file": (lambda gate: gate.path(REVIEW).unlink(), "review-independent-s0-5.md"),
}


@needs_git
@pytest.mark.parametrize("case", list(BAD_REVIEWS))
def test_an_open_s0_5_outcome_is_not_done(gate, case):
    doctor, needle = BAD_REVIEWS[case]
    doctor(gate)
    not_done(gate, needle)


# ------------------------------------------------------------ usage


@needs_git
@pytest.mark.parametrize("option", ["--artifacts", "--run-json", "--renders", "--out"])
def test_a_missing_option_is_a_usage_error(gate, option):
    args = gate.args()
    at = args.index(option)
    r = g.run_tool(GATE, args[:at] + args[at + 2:], cwd=gate.repo)
    assert r.returncode == 2 and option in g.output(r), g.output(r)


@needs_git
def test_not_applicable_is_decided_from_the_recipe_never_from_a_result(gate):
    # Focus has a gamma layer: lost timing evidence is a failure, not "not applicable".
    for place in places("focus"):
        gate.set_case(PYTEST, window_test("focus", 48000, place), "skipped")
    gate.set_case(CATCH2, ISOLATION_CASE, "skipped")
    text = not_done(gate, "coupling-timing", "focus", "48000")
    for row, stem in (("coupling-timing", "focus"), ("binaural-isolation-engine", "sleep")):
        lines = row_lines(text, row, stem, 48000)
        assert lines and not [x for x in lines if "not applicable" in x.lower()], lines
    assert all("not applicable" in x.lower() for x in row_lines(text, "coupling-timing", "sleep", 48000)), text
