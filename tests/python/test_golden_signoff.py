"""The dev PC sign-off tool (Story 6.1, decision 5; docs/signal-spec.md,
Golden records, Sign-off tool).

Contract with `tools/golden_signoff.py --recipe PATH --rate R --heard WAV
--record DRAFT [--renderer EXE] [--golden-dir DIR] [--repo-root DIR]`:

- DRAFT is a JSON object with exactly `stage`, `signer`, `date`,
  `coverage`, and (Story 6.2, SPEC-6-2 CAP-5) `listening_result`, the
  repo-relative path of the render's result file. There is no hash
  argument: `--sha256` is an unknown option (argparse, exit 2).
- `listening_result` must be exactly `docs/listening-results/<stem>-<rate>.md`
  for the recipe and rate signed (`/` separators, relative to `--repo-root`),
  and that file must exist and be whole by the structure of
  `tools/check_listening_result.py` (every field and item once; its recipe
  and rate equal to the ones signed). It refuses, naming `listening_result`
  or the result file, a draft without the key, a file that does not exist,
  a misplaced path (absolute, backslashes, another folder, under
  `golden/`), the other rate's or another recipe's result file, a file
  whose recipe or rate field differs (the same recipe file name in another
  folder included), and a file that is not whole.
- Story 6.7, in the same step: it refuses, exit 1, a result file with an
  empty field or an item not answered yes or no (each one named, so a blank
  file from `docs/listening-results/TEMPLATE.md` is refused), a verdict that
  is not `approve`, a yes without a note (names the item), a listener, date,
  or coverage unlike the draft's signer, date, and coverage (names the
  field; coverage compared as parsed values), and, at 44.1 kHz, heard ranges
  that, merged, miss a window of the recipe's transition list (names each
  missed entry by kind and time). At 48 kHz only `full` is accepted; at 44.1
  kHz `full` covers every window. `approve`, `yes`, `no`, and `full` ignore
  case and outer spaces. A recipe whose transition list cannot be read is a
  refusal, not a traceback. In the heard-WAV step it refuses a `wav sha256`
  that is not the `--heard` WAV's (names both hashes). These refusals come
  before the dirty tree one, the hash refusal after it.
- It refuses, non-zero exit, a message naming the cause, and nothing
  written, when `CI` or `GITHUB_ACTIONS` is set and not empty; when there is
  no draft or the draft file is missing; when the draft has another key (a
  supplied `sha256`, `determinism_key`, `audio`, or `commit` included) or
  lacks one, or a value is invalid; when the recipe has no
  `loudness_gain_db`; when `git status --porcelain` in the repo root lists a
  path under `engine/`, `cli/`, or the recipe; and when its own golden render
  exits non-zero or the heard WAV is not byte-identical to it.
- Otherwise it writes `records/<stem>-<rate>.json` (exactly the twelve
  record keys, in the order recipe, rate, stage, signer, date, sha256,
  coverage, listening_result, listening_result_sha256, determinism_key,
  audio, commit; the result file's hash reads its line endings as LF) with the SHA-256 it computed of the heard file, the render report's
  determinism key, `audio` (`lfs` at 48 kHz, `local-backup` at 44.1 kHz),
  and `git rev-parse HEAD` as `commit`; at 48 kHz it copies the heard WAV to
  `wav/<stem>-48000.wav`, at 44.1 kHz it copies nothing. It never edits the
  manifest. A dirty path elsewhere in the tree does not refuse. `--recipe`
  may be given with Windows backslashes; the record's recipe and
  listening_result have `/` separators either way.

`--new-result` and `--status` (Story 6.7) are tested in
test_golden_session.py.

Every case runs in a temp git repo (engine/, cli/, recipes/ with a
committed copy of stub-chain-1s-beat-6.json, golden/manifest.json, and a
committed complete result file per rate built by listening_common) passed
as `--repo-root`; the checkout is never touched. Success runs clear `CI` and
`GITHUB_ACTIONS` from the environment, so the tests behave the same under
CI. The binary tests skip only when cmake is not on PATH or Windows
application control blocks a binary; the git tests skip without git.
"""

import json
import os
import re
import shutil
import subprocess

import pytest

import golden_common as g
import listening_common as lc
import preview_common as common
from golden_common import SELF_RECIPE, SELF_STEM

GIT = shutil.which("git")
NO_GAIN = "recipes/fixtures/valid/both-layers-without-loudness-fields.json"

pytestmark = pytest.mark.skipif(GIT is None, reason="git is not on PATH")


def git(repo, *args):
    env = os.environ.copy()
    env.update({"GIT_AUTHOR_NAME": "Arcani test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
                "GIT_COMMITTER_NAME": "Arcani test", "GIT_COMMITTER_EMAIL": "test@example.invalid"})
    r = subprocess.run([GIT, *args], cwd=repo, capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    return r

RESULT48 = f"docs/listening-results/{SELF_STEM}-48000.md"


@pytest.fixture(scope="module")
def render():
    return common.build("arcani-render", common.RENDER)


@pytest.fixture(scope="module")
def heard(render, tmp_path_factory):
    """{rate: (wav path, report determinism key)}: the fixture rendered as
    the listener heard it, outside every temp repo."""
    d = tmp_path_factory.mktemp("heard")
    out = {}
    for rate in g.RATES:
        wav = d / f"heard-{rate}.wav"
        report = d / f"heard-{rate}.report.json"
        r = common.run(render, [g.REPO_ROOT / SELF_RECIPE, "--out", wav, "--report", report, "--rate", rate,
                                "--mode", "final"])
        assert r.returncode == 0, r.stdout + r.stderr
        out[rate] = (wav, json.loads(report.read_text(encoding="utf-8"))["determinism_key"])
    return out


MANIFEST_TEXT = '{\n  "source": "temp repo",\n  "entries": []\n}\n'


def result(heard, rate=48000, recipe=SELF_RECIPE, values=None, **change):
    """The complete result file text of the heard WAV, optionally doctored."""
    return lc.result_text(recipe, rate, values={"wav sha256": g.sha256_file(heard[rate][0]), **(values or {})}, **change)


@pytest.fixture
def repo(tmp_path, heard):
    root = tmp_path / "repo"
    for d in ("engine", "cli", "recipes/fixtures/valid", "docs", "golden"):
        (root / d).mkdir(parents=True)
    git(root, "init", "-q")
    git(root, "config", "core.autocrlf", "false")
    (root / "engine" / "README.md").write_text("engine\n", encoding="utf-8")
    (root / "cli" / "README.md").write_text("cli\n", encoding="utf-8")
    (root / "docs" / "notes.md").write_text("notes\n", encoding="utf-8")
    (root / "golden" / "manifest.json").write_text(MANIFEST_TEXT, encoding="utf-8", newline="\n")
    for rel in (SELF_RECIPE, NO_GAIN):
        shutil.copyfile(g.REPO_ROOT / rel, root / rel)
    for rate in g.RATES:
        lc.write_result(root, SELF_RECIPE, rate, text=result(heard, rate))
    shutil.copyfile(g.REPO_ROOT / ".gitattributes", root / ".gitattributes")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return root


def draft(tmp_path, rate=48000, /, **change):
    # rate is positional-only so a supplied "rate" key reaches the draft (Story 6.1 implementation fix).
    data = {"stage": "provisional", "signer": lc.LISTENER, "date": lc.LISTEN_DATE, "coverage": lc.COVERAGE[rate],
            "listening_result": g.result_rel(SELF_RECIPE, rate)}
    for k, v in change.items():
        if v is _DROP:
            data.pop(k)
        else:
            data[k] = v
    path = tmp_path / f"draft-{rate}.json"
    g.write_json(path, data)
    return path


_DROP = object()


def sign(render, repo, rate, heard_wav, draft_path, recipe=SELF_RECIPE, env=None, extra=()):
    args = ["--recipe", recipe, "--rate", rate, "--heard", heard_wav]
    if draft_path is not None:
        args += ["--record", draft_path]
    args += ["--renderer", render, "--golden-dir", repo / "golden", "--repo-root", repo, *extra]
    return g.signoff(args, env=env, cwd=repo)


def nothing_written(repo):
    gd = repo / "golden"
    assert sorted(p.relative_to(gd).as_posix() for p in gd.rglob("*") if p.is_file()) == ["manifest.json"]
    assert (gd / "manifest.json").read_text(encoding="utf-8") == MANIFEST_TEXT


def refused(r, repo, *needles):
    assert r.returncode != 0, g.output(r)
    out = g.output(r)
    for n in needles:
        assert n.lower() in out.lower(), (n, out)
    nothing_written(repo)


def test_signoff_tool_is_standard_library_only():
    assert g.SIGNOFF.is_file(), f"missing {g.SIGNOFF} (Story 6.1)"
    text = g.SIGNOFF.read_text(encoding="utf-8")
    for module in ("yaml", "numpy", "pytest", "requests"):
        assert f"import {module}" not in text and f"from {module}" not in text, module


def test_signoff_has_no_hash_option():
    r = g.signoff(["--help"])
    assert r.returncode == 0, g.output(r)
    assert "--sha256" not in g.output(r) and "--hash" not in g.output(r), g.output(r)


# ------------------------------------------------------------ success


def head(repo):
    return git(repo, "rev-parse", "HEAD").stdout.strip()


def test_signoff_at_48k_writes_the_record_and_copies_the_wav(render, heard, repo, tmp_path):
    wav, key = heard[48000]
    (repo / "docs" / "notes.md").write_text("dirty outside engine, cli, and the recipe\n", encoding="utf-8")
    (repo / "untracked.txt").write_text("x\n", encoding="utf-8")
    r = sign(render, repo, 48000, wav, draft(tmp_path))
    assert r.returncode == 0, g.output(r)
    rec = g.read_json(repo / "golden" / "records" / f"{SELF_STEM}-48000.json")
    assert list(rec) == list(g.RECORD_KEYS), list(rec)
    assert rec == {"recipe": SELF_RECIPE, "rate": 48000, "stage": "provisional", "signer": "Audio",
                   "date": "2026-12-15", "sha256": g.sha256_file(wav), "coverage": "full",
                   "listening_result": f"docs/listening-results/{SELF_STEM}-48000.md",
                   "listening_result_sha256": g.lf_sha256(repo / RESULT48),
                   "determinism_key": key, "audio": "lfs", "commit": head(repo)}
    copied = repo / "golden" / "wav" / f"{SELF_STEM}-48000.wav"
    assert copied.read_bytes() == wav.read_bytes()
    assert (repo / "golden" / "manifest.json").read_text(encoding="utf-8") == MANIFEST_TEXT


def test_signoff_at_44k_writes_a_local_backup_record_and_copies_nothing(render, heard, repo, tmp_path):
    wav, key = heard[44100]
    lc.write_result(repo, SELF_RECIPE, 44100, text=result(heard, 44100, values={"listener": "Second listener"}))
    r = sign(render, repo, 44100, wav, draft(tmp_path, 44100, stage="full", signer="Second listener"))
    assert r.returncode == 0, g.output(r)
    rec = g.read_json(repo / "golden" / "records" / f"{SELF_STEM}-44100.json")
    assert list(rec) == list(g.RECORD_KEYS), list(rec)
    assert rec == {"recipe": SELF_RECIPE, "rate": 44100, "stage": "full", "signer": "Second listener",
                   "date": "2026-12-15", "sha256": g.sha256_file(wav), "coverage": [[0, 0.5], [0.5, 1]],
                   "listening_result": f"docs/listening-results/{SELF_STEM}-44100.md",
                   "listening_result_sha256": g.lf_sha256(repo / f"docs/listening-results/{SELF_STEM}-44100.md"),
                   "determinism_key": key, "audio": "local-backup", "commit": head(repo)}
    wav_dir = repo / "golden" / "wav"
    assert not wav_dir.exists() or list(wav_dir.iterdir()) == []
    assert (repo / "golden" / "manifest.json").read_text(encoding="utf-8") == MANIFEST_TEXT


def test_signoff_accepts_a_recipe_with_backslashes_and_records_slashes(render, heard, repo, tmp_path):
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path), recipe=SELF_RECIPE.replace("/", "\\"))
    assert r.returncode == 0, g.output(r)
    rec = g.read_json(repo / "golden" / "records" / f"{SELF_STEM}-48000.json")
    assert rec["recipe"] == SELF_RECIPE, rec
    assert rec["listening_result"] == f"docs/listening-results/{SELF_STEM}-48000.md", rec


def test_signoff_record_validates_through_compare(render, heard, repo, tmp_path):
    for rate in g.RATES:
        assert sign(render, repo, rate, heard[rate][0], draft(tmp_path, rate)).returncode == 0
    gd = repo / "golden"
    g.write_json(gd / "manifest.json", {"source": "temp", "entries": [
        {"name": "signed-here", "recipe": SELF_RECIPE, "rates": [44100, 48000], "mode": "final"}]})
    root = tmp_path / "artifacts"
    renders = [{"recipe": SELF_RECIPE, "rate": rate, "exit_code": 0, "sha256": g.sha256_file(heard[rate][0]),
                "determinism_key": heard[rate][1]} for rate in g.RATES]
    for p in g.PLATFORMS:
        g.write_json(root / f"golden-{p}" / "manifest.json", {"platform": p, "renders": renders})

    def compare():
        return g.check(["compare", root, "--golden-dir", gd, "--repo-root", repo,
                        "--sprint-status", g.sprint_copy(tmp_path / "s.yaml"), "--design-log", g.DESIGN_LOG])

    r = compare()
    assert r.returncode == 0, g.output(r)
    # A wording fix in signed notes (Story 6.7): the check fails until the sign-off tool runs again.
    path = repo / RESULT48
    path.write_text(path.read_text(encoding="utf-8").replace("RX not used", "RX was not used"), encoding="utf-8",
                    newline="\n")
    r = compare()
    assert r.returncode == 1 and g.line_with(r, RESULT48), g.output(r)
    assert sign(render, repo, 48000, heard[48000][0], draft(tmp_path)).returncode == 0
    r = compare()
    assert r.returncode == 0, g.output(r)


def test_signoff_hashes_a_crlf_result_file_as_lf(render, heard, repo, tmp_path):
    path = repo / RESULT48
    lf = path.read_bytes()
    path.write_bytes(lf.replace(b"\n", b"\r\n"))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    assert r.returncode == 0, g.output(r)
    rec = g.read_json(repo / "golden" / "records" / f"{SELF_STEM}-48000.json")
    assert rec["listening_result_sha256"] == g.sha256_bytes(lf), rec


# ------------------------------------------------------------ refusals


@pytest.mark.parametrize("var", ["CI", "GITHUB_ACTIONS"])
def test_signoff_refuses_under_ci(render, heard, repo, tmp_path, var):
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path), env=g.clean_env(**{var: "true"}))
    refused(r, repo, var)


def test_signoff_refuses_without_a_draft(render, heard, repo):
    r = sign(render, repo, 48000, heard[48000][0], None)
    refused(r, repo, "record")


def test_signoff_refuses_a_missing_draft_file(render, heard, repo, tmp_path):
    r = sign(render, repo, 48000, heard[48000][0], tmp_path / "no-such-draft.json")
    refused(r, repo, "no-such-draft.json")


def test_signoff_refuses_a_draft_that_is_not_json(render, heard, repo, tmp_path):
    path = tmp_path / "broken-draft.json"
    path.write_text("{stage", encoding="utf-8")
    r = sign(render, repo, 48000, heard[48000][0], path)
    refused(r, repo, "broken-draft.json")


SUPPLIED = {
    "sha256": "0" * 64,
    "determinism_key": {"recipe_hash": "0" * 64, "asset_hashes": [], "engine_version": "0.0.1",
                        "sample_rate": 48000},
    "audio": "lfs",
    "commit": "0" * 40,
    "recipe": SELF_RECIPE,
    "rate": 48000,
    "note": "extra",
}


@pytest.mark.parametrize("key", list(SUPPLIED))
def test_signoff_refuses_a_draft_with_a_supplied_field(render, heard, repo, tmp_path, key):
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, **{key: SUPPLIED[key]}))
    refused(r, repo, key)


@pytest.mark.parametrize("key", g.DRAFT_KEYS)
def test_signoff_refuses_a_draft_missing_a_field(render, heard, repo, tmp_path, key):
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, **{key: _DROP}))
    refused(r, repo, key)


INVALID = [
    ("stage", "final"),
    ("signer", ""),
    ("date", "2026-02-30"),
    ("date", "12-15-2026"),
    ("coverage", [[0, 1]]),
    ("coverage", []),
]


@pytest.mark.parametrize("key, value", INVALID, ids=[f"{k}={v!r}" for k, v in INVALID])
def test_signoff_refuses_an_invalid_draft_value(render, heard, repo, tmp_path, key, value):
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, **{key: value}))
    refused(r, repo, key)


def test_signoff_refuses_bad_44k_coverage(render, heard, repo, tmp_path):
    r = sign(render, repo, 44100, heard[44100][0], draft(tmp_path, 44100, coverage=[[0.5, 0.25]]))
    refused(r, repo, "coverage")


def test_signoff_rejects_a_hash_argument(render, heard, repo, tmp_path):
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path), extra=("--sha256", "0" * 64))
    assert r.returncode == 2, g.output(r)
    nothing_written(repo)


def test_signoff_refuses_a_recipe_without_a_stored_gain(render, heard, repo, tmp_path):
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path), recipe=NO_GAIN)
    refused(r, repo, "loudness_gain_db")


@pytest.mark.parametrize("change", ["modified engine", "untracked cli", "modified recipe", "staged engine"])
def test_signoff_refuses_a_dirty_tree(render, heard, repo, tmp_path, change):
    if change == "modified engine":
        (repo / "engine" / "README.md").write_text("changed\n", encoding="utf-8")
        needle = "engine/"
    elif change == "untracked cli":
        (repo / "cli" / "new.cpp").write_text("// new\n", encoding="utf-8")
        needle = "cli/"
    elif change == "staged engine":
        (repo / "engine" / "new.h").write_text("// new\n", encoding="utf-8")
        git(repo, "add", "engine/new.h")
        needle = "engine/"
    else:
        path = repo / SELF_RECIPE
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8", newline="\n")
        needle = f"{SELF_STEM}.json"
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    refused(r, repo, needle)


def test_signoff_refuses_a_heard_wav_one_byte_off(render, heard, repo, tmp_path):
    data = bytearray(heard[48000][0].read_bytes())
    data[-1] ^= 1
    off = tmp_path / "heard-off.wav"
    off.write_bytes(bytes(data))
    # The notes name this WAV, so only the comparison with the fresh render can refuse it.
    lc.write_result(repo, SELF_RECIPE, 48000, text=result(heard, values={"wav sha256": g.sha256_file(off)}))
    r = sign(render, repo, 48000, off, draft(tmp_path))
    assert r.returncode != 0, g.output(r)
    out = g.output(r).lower()
    assert any(w in out for w in ("identical", "differ", "match")), out
    nothing_written(repo)


def test_signoff_refuses_the_other_rates_wav(render, heard, repo, tmp_path):
    sha = g.sha256_file(heard[44100][0])
    lc.write_result(repo, SELF_RECIPE, 48000, text=result(heard, values={"wav sha256": sha}))
    r = sign(render, repo, 48000, heard[44100][0], draft(tmp_path))
    assert r.returncode != 0, g.output(r)
    nothing_written(repo)


def test_signoff_refuses_when_its_render_fails(render, heard, repo, tmp_path):
    path = repo / SELF_RECIPE
    src = path.read_text(encoding="utf-8")
    doctored = repo / "recipes" / "doctored-gain-0.json"
    doctored.write_text(src.replace('"loudness_gain_db": -10.00,', '"loudness_gain_db": 0.00,'), encoding="utf-8",
                        newline="\n")
    # Its own whole result file and link, so the refusal can only be the failed render.
    recipe = "recipes/doctored-gain-0.json"
    lc.write_result(repo, recipe, 48000, text=result(heard, recipe=recipe))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "doctored")
    r = sign(render, repo, 48000, heard[48000][0],
             draft(tmp_path, listening_result=g.result_rel(recipe, 48000)), recipe=recipe)
    refused(r, repo, "exit code 4")


def test_signoff_refuses_at_48k_when_the_wav_is_not_routed_to_lfs(render, heard, repo, tmp_path):
    # Review BH5: without the LFS filter a 0.78 GB golden would land in history as a plain blob.
    (repo / ".gitattributes").write_text("* text=auto eol=lf\n", encoding="utf-8", newline="\n")
    git(repo, "commit", "-q", "-am", "drop the LFS route")
    wav, _ = heard[48000]
    r = sign(render, repo, 48000, wav, draft(tmp_path))
    refused(r, repo, "not routed to Git LFS")


# ------------------------------------------------------------ listening_result (Story 6.2, CAP-5)


@pytest.mark.parametrize("rate", g.RATES)
def test_signoff_refuses_a_blank_result_file_naming_each_empty_field_and_item(render, heard, repo, tmp_path, rate):
    # Story 6.7: recipe, rate, and hash only, as --new-result leaves it.
    text = lc.from_template(SELF_RECIPE, rate, g.sha256_file(heard[rate][0]))
    lc.write_result(repo, SELF_RECIPE, rate, text=text)
    r = sign(render, repo, rate, heard[rate][0], draft(tmp_path, rate))
    assert r.returncode == 1, g.output(r)
    refused(r, repo, f"{SELF_STEM}-{rate}.md", "listener", "date", "equipment", "coverage", "verdict",
            "proposed changes", *lc.ITEMS)


def test_signoff_accepts_an_untracked_result_file(render, heard, repo, tmp_path):
    # The result file may still be uncommitted at sign-off; only engine/, cli/, and the recipe must be clean.
    git(repo, "rm", "-q", "--cached", RESULT48)
    git(repo, "commit", "-q", "-m", "untrack the result file")
    assert (repo / RESULT48).is_file()
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    assert r.returncode == 0, g.output(r)


def test_signoff_refuses_a_result_file_that_does_not_exist(render, heard, repo, tmp_path):
    (repo / RESULT48).unlink()
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    refused(r, repo, f"{SELF_STEM}-48000.md")


MISPLACED = {
    "absolute": None,  # the right file, given as an absolute path
    "backslashes": f"docs\\listening-results\\{SELF_STEM}-48000.md",
    "dot-prefix": f"./docs/listening-results/{SELF_STEM}-48000.md",
    "other-folder": f"docs/{SELF_STEM}-48000.md",
    "subfolder": f"docs/listening-results/sub/{SELF_STEM}-48000.md",
    "template": "docs/listening-results/TEMPLATE.md",
}


@pytest.mark.parametrize("case", list(MISPLACED))
def test_signoff_refuses_a_misplaced_result_file(render, heard, repo, tmp_path, case):
    rel = MISPLACED[case]
    if rel is None:
        value = str((repo / RESULT48).resolve())
    else:
        value = rel
        target = repo / rel.replace("\\", "/")
        if not target.exists():
            lc.write_result(repo, SELF_RECIPE, 48000, text=result(heard), rel=rel.replace("\\", "/"))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, listening_result=value))
    refused(r, repo, "listening_result")


def test_signoff_refuses_a_result_file_under_golden(render, heard, repo, tmp_path):
    rel = f"golden/{SELF_STEM}-48000.md"
    lc.write_result(repo, SELF_RECIPE, 48000, text=result(heard), rel=rel)
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, listening_result=rel))
    assert r.returncode != 0, g.output(r)
    assert "listening_result" in g.output(r), g.output(r)
    assert not (repo / "golden" / "records").exists(), g.output(r)
    assert not (repo / "golden" / "wav").exists(), g.output(r)


def test_signoff_refuses_the_other_rates_result_file(render, heard, repo, tmp_path):
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, listening_result=g.result_rel(SELF_RECIPE, 44100)))
    refused(r, repo, "listening_result")


def test_signoff_refuses_another_recipes_result_file(render, heard, repo, tmp_path):
    other = g.result_rel(g.OTHER_RECIPE, 48000)
    lc.write_result(repo, g.OTHER_RECIPE, 48000, text=result(heard, recipe=g.OTHER_RECIPE))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, listening_result=other))
    refused(r, repo, "listening_result")


@pytest.mark.parametrize("field, value", [("rate", "44100"), ("recipe", g.OTHER_RECIPE)], ids=["rate", "recipe"])
def test_signoff_refuses_a_result_file_naming_another_render(render, heard, repo, tmp_path, field, value):
    lc.write_result(repo, SELF_RECIPE, 48000, text=result(heard, values={field: value}))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    refused(r, repo, f"{SELF_STEM}-48000.md", field)


def test_signoff_refuses_a_result_file_naming_the_recipe_in_another_folder(render, heard, repo, tmp_path):
    # Same stem, so the file name and the link are right and only the recipe's folder differs.
    elsewhere = f"recipes/{SELF_STEM}.json"
    assert elsewhere != SELF_RECIPE
    lc.write_result(repo, SELF_RECIPE, 48000, text=result(heard, recipe=elsewhere))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    refused(r, repo, f"{SELF_STEM}-48000.md", "field recipe", elsewhere)


INCOMPLETE = [
    ("One ear louder", {"drop_item": "One ear louder"}),
    ("Loudness", {"double_item": "Loudness"}),
    ("verdict", {"drop_field": "verdict"}),
    ("date", {"double_field": "date"}),
]


@pytest.mark.parametrize("needle, change", INCOMPLETE, ids=[f"{list(c)[0]}={n}" for n, c in INCOMPLETE])
def test_signoff_refuses_a_result_file_that_is_not_whole(render, heard, repo, tmp_path, needle, change):
    lc.write_result(repo, SELF_RECIPE, 48000, text=result(heard, **change))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    refused(r, repo, f"{SELF_STEM}-48000.md", needle)


@pytest.mark.parametrize("value", ["", 7, None, [RESULT48]], ids=["empty", "number", "null", "list"])
def test_signoff_refuses_a_listening_result_that_is_not_a_path(render, heard, repo, tmp_path, value):
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, listening_result=value))
    refused(r, repo, "listening_result")


# ------------------------------------------------------------ a complete, approving result file (Story 6.7)


def refused_notes(render, heard, repo, tmp_path, text, *needles, rate=48000, **change):
    """Sign-off with this result file text: exit 1, the file and every needle named, nothing written."""
    lc.write_result(repo, SELF_RECIPE, rate, text=text)
    r = sign(render, repo, rate, heard[rate][0], draft(tmp_path, rate, **change))
    assert r.returncode == 1, g.output(r)
    assert "Traceback" not in g.output(r), g.output(r)
    refused(r, repo, f"{SELF_STEM}-{rate}.md", *needles)
    return g.output(r)


def signs(render, heard, repo, tmp_path, text, rate=48000, **change):
    lc.write_result(repo, SELF_RECIPE, rate, text=text)
    r = sign(render, repo, rate, heard[rate][0], draft(tmp_path, rate, **change))
    assert r.returncode == 0, g.output(r)
    return g.read_json(repo / "golden" / "records" / f"{SELF_STEM}-{rate}.json")


@pytest.mark.parametrize("field", [f for f in lc.FIELDS if f not in ("recipe", "rate")])
def test_signoff_refuses_one_empty_field(render, heard, repo, tmp_path, field):
    refused_notes(render, heard, repo, tmp_path, result(heard, values={field: ""}), field)


@pytest.mark.parametrize("answer", ["", "maybe", "y", "yes and no"], ids=repr)
@pytest.mark.parametrize("item", lc.ITEMS)
def test_signoff_refuses_one_item_not_answered_yes_or_no(render, heard, repo, tmp_path, item, answer):
    out = refused_notes(render, heard, repo, tmp_path, result(heard, answers={item: (answer, "a note")}), item)
    assert [i for i in lc.ITEMS if i != item and i in out] == [], out


@pytest.mark.parametrize("verdict", ["REJECT", "Clicks and seams", "Loudness, One ear louder", "approve except Loudness",
                                     "not approve"])
def test_signoff_refuses_a_verdict_that_is_not_approve(render, heard, repo, tmp_path, verdict):
    refused_notes(render, heard, repo, tmp_path, result(heard, values={"verdict": verdict}), "verdict", verdict)


@pytest.mark.parametrize("item", ["Clicks and seams", "Unevenness over time"])
def test_signoff_refuses_a_yes_without_a_note_and_accepts_one_with(render, heard, repo, tmp_path, item):
    for note in ("", "   "):
        out = refused_notes(render, heard, repo, tmp_path, result(heard, answers={item: ("yes", note)}), item, "note")
        assert [i for i in lc.ITEMS if i != item and i in out] == [], out
    signs(render, heard, repo, tmp_path, result(heard, answers={item: ("yes", "faint, and it stays below the tones")}))


def test_signoff_refuses_a_bare_pipe_in_a_note_and_accepts_an_escaped_one(render, heard, repo, tmp_path):
    bare = result(heard, answers={"Loudness": ("yes", "quiet | fine")})
    out = refused_notes(render, heard, repo, tmp_path, bare, "item Loudness")
    assert [i for i in lc.ITEMS if i != "Loudness" and i in out] == [], out
    signs(render, heard, repo, tmp_path, result(heard, answers={"Loudness": ("yes", "quiet \\| fine")}))


def test_signoff_refuses_a_heard_range_past_the_end(render, heard, repo, tmp_path):
    past = [[0, 999999]]
    refused_notes(render, heard, repo, tmp_path, result(heard, 44100, values={"coverage": json.dumps(past)}),
                  "coverage", "0 to 999999", "1 s", rate=44100, coverage=past)


def test_signoff_reads_a_draft_with_a_byte_order_mark(render, heard, repo, tmp_path):
    # Windows PowerShell 5.1 writes one with -Encoding utf8.
    path = draft(tmp_path)
    path.write_bytes(b"\xef\xbb\xbf" + path.read_bytes())
    r = sign(render, repo, 48000, heard[48000][0], path)
    assert r.returncode == 0, g.output(r)


def test_signoff_words_ignore_case_and_outer_spaces(render, heard, repo, tmp_path):
    text = result(heard, values={"verdict": "  Approve ", "coverage": " FULL  "},
                  answers={"Loudness": " No ", "One ear louder": ("YES", "the left earbud was loose")})
    assert signs(render, heard, repo, tmp_path, text)["coverage"] == "full"


@pytest.mark.parametrize("field, value, change", [
    ("listener", "Someone else", {}), ("date", "2026-12-14", {}),
    ("listener", lc.LISTENER, {"signer": "Someone else"}), ("date", lc.LISTEN_DATE, {"date": "2026-12-16"}),
], ids=["listener", "date", "draft-signer", "draft-date"])
def test_signoff_refuses_a_draft_unlike_the_result_file(render, heard, repo, tmp_path, field, value, change):
    refused_notes(render, heard, repo, tmp_path, result(heard, values={field: value}), field, **change)


def test_signoff_refuses_a_coverage_unlike_the_draft(render, heard, repo, tmp_path):
    # Both cover every window, so only the difference can refuse it.
    refused_notes(render, heard, repo, tmp_path, result(heard, 44100, values={"coverage": "[[0, 1]]"}), "coverage",
                  rate=44100)
    refused_notes(render, heard, repo, tmp_path, result(heard, 44100, values={"coverage": "full"}), "coverage",
                  rate=44100)


def test_signoff_compares_coverage_as_parsed_values(render, heard, repo, tmp_path):
    text = result(heard, 44100, values={"coverage": "[[0.0,0.50],  [0.5, 1.0]]"})
    assert signs(render, heard, repo, tmp_path, text, rate=44100)["coverage"] == [[0, 0.5], [0.5, 1]]


@pytest.mark.parametrize("coverage", ["0 to 1", "[[0, 1]", "[[1, 0]]", "[0, 1]", "[]", "most of it"])
def test_signoff_refuses_a_coverage_that_is_not_full_or_ranges(render, heard, repo, tmp_path, coverage):
    refused_notes(render, heard, repo, tmp_path, result(heard, 44100, values={"coverage": coverage}), "coverage",
                  rate=44100)


def test_signoff_at_48k_accepts_only_full(render, heard, repo, tmp_path):
    refused_notes(render, heard, repo, tmp_path, result(heard, values={"coverage": "[[0, 1]]"}), "coverage")


def test_signoff_at_44k_accepts_full(render, heard, repo, tmp_path):
    rec = signs(render, heard, repo, tmp_path, result(heard, 44100, values={"coverage": "full"}), rate=44100,
                coverage="full")
    assert rec["coverage"] == "full", rec


def test_signoff_refuses_a_gap_inside_a_window(render, heard, repo, tmp_path):
    # The 1 s fixture's opening and ending windows are both 0 to 1 s.
    gap = [[0, 0.25], [0.75, 1]]
    refused_notes(render, heard, repo, tmp_path, result(heard, 44100, values={"coverage": json.dumps(gap)}),
                  "opening", "ending", rate=44100, coverage=gap)


def test_signoff_refuses_notes_for_older_bytes_naming_both_hashes(render, heard, repo, tmp_path):
    lc.write_result(repo, SELF_RECIPE, 48000, text=result(heard, values={"wav sha256": lc.ANY_SHA}))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    assert r.returncode == 1, g.output(r)
    refused(r, repo, lc.ANY_SHA, g.sha256_file(heard[48000][0]))


def test_signoff_refuses_the_result_file_before_a_dirty_tree(render, heard, repo, tmp_path):
    (repo / "engine" / "README.md").write_text("changed\n", encoding="utf-8")
    out = refused_notes(render, heard, repo, tmp_path, result(heard, values={"verdict": ""}), "verdict")
    assert "uncommitted" not in out, out
    # The hash is in the later heard-WAV step, so there the dirty tree is named first.
    lc.write_result(repo, SELF_RECIPE, 48000, text=result(heard, values={"wav sha256": lc.ANY_SHA}))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    refused(r, repo, "engine/")
    assert lc.ANY_SHA not in g.output(r), g.output(r)


# ------------------------------------------------------------ transition-list windows on Focus (no render needed)


FOCUS = "recipes/focus.json"
# Every window of Focus at 44.1 kHz: opening, ramp end and opening end, three seams, the fade, and the ending.
FOCUS_RANGES = [[0, 10], [290, 310], [890, 910], [1490, 1510], [2090, 2110], [2390, 2410], [2690, 2700]]


def sign_focus(repo, tmp_path, coverage, recipe_text=None):
    """Sign-off of Focus at 44.1 kHz with these heard ranges. There is no renderer, so notes that pass every
    result file check are refused only by the render step, which says `golden render`."""
    path = repo / FOCUS
    shutil.copyfile(g.REPO_ROOT / FOCUS, path)
    if recipe_text is not None:
        path.write_text(recipe_text, encoding="utf-8", newline="\n")
    wav = tmp_path / "focus.wav"
    wav.write_bytes(g.wav_bytes(g.base_samples()))
    lc.write_result(repo, FOCUS, 44100, text=lc.result_text(FOCUS, 44100, values={
        "wav sha256": g.sha256_file(wav), "coverage": json.dumps(coverage)}))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "focus")
    r = sign(tmp_path / "no-renderer", repo, 44100, wav,
             draft(tmp_path, 44100, coverage=coverage, listening_result=g.result_rel(FOCUS, 44100)), recipe=FOCUS)
    assert r.returncode == 1 and "Traceback" not in g.output(r), g.output(r)
    nothing_written(repo)
    return g.output(r)


@pytest.mark.parametrize("coverage", [
    FOCUS_RANGES,
    [[0, 5], [5, 10], *FOCUS_RANGES[1:]],
    [[4, 10], [0, 6], *reversed(FOCUS_RANGES[1:])],
    [[0, 2700]],
], ids=["one-per-window", "adjoining", "overlapping-out-of-order", "one-range"])
def test_ranges_that_cover_every_window_pass_the_coverage_check(repo, tmp_path, coverage):
    assert "golden render" in sign_focus(repo, tmp_path, coverage)


def test_a_missed_seam_is_named_with_its_time(repo, tmp_path):
    out = sign_focus(repo, tmp_path, [x for x in FOCUS_RANGES if x != [1490, 1510]])
    assert "seam" in out and re.search(r"\b1500 s\b", out), out
    assert "golden render" not in out, out
    for other in (300, 900, 2100, 2400, 2700):
        assert not re.search(rf"\b{other} s\b", out), out


def test_every_missed_entry_is_named(repo, tmp_path):
    # The ramp end and opening end at 300 s, half of the seam at 900 s, and the fade start.
    out = sign_focus(repo, tmp_path, [[0, 10], [890, 900], [1490, 1510], [2090, 2110], [2690, 2700]])
    for kind, second in (("ramp_end", 300), ("opening_end", 300), ("seam", 900), ("ramp_start", 2400)):
        assert kind in out and re.search(rf"\b{second} s\b", out), (kind, second, out)
    for other in (1500, 2100, 2700):
        assert not re.search(rf"\b{other} s\b", out), out


def test_a_gap_between_two_ranges_in_one_window_is_missed(repo, tmp_path):
    out = sign_focus(repo, tmp_path, [[0, 5], [5.5, 10], *FOCUS_RANGES[1:]])
    assert "opening" in out and "golden render" not in out, out


def test_an_unreadable_transition_list_is_a_refusal(repo, tmp_path):
    recipe = json.loads((g.REPO_ROOT / FOCUS).read_text(encoding="utf-8"))
    recipe["master"]["gain"]["ramps"][-1]["start_s"] = recipe["length_s"] + 60  # after the end of the session
    out = sign_focus(repo, tmp_path, [[0, 2700]], recipe_text=json.dumps(recipe, indent=2) + "\n")
    assert "golden sign-off refused" in out and "/master/gain/ramps/1" in out, out
