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
  folder included), and an incomplete file. A blank file
  made from `docs/listening-results/TEMPLATE.md` with only recipe and rate
  filled in is accepted (the SPEC success signal).
- It refuses, non-zero exit, a message naming the cause, and nothing
  written, when `CI` or `GITHUB_ACTIONS` is set and not empty; when there is
  no draft or the draft file is missing; when the draft has another key (a
  supplied `sha256`, `determinism_key`, `audio`, or `commit` included) or
  lacks one, or a value is invalid; when the recipe has no
  `loudness_gain_db`; when `git status --porcelain` in the repo root lists a
  path under `engine/`, `cli/`, or the recipe; and when its own golden render
  exits non-zero or the heard WAV is not byte-identical to it.
- Otherwise it writes `records/<stem>-<rate>.json` (exactly the eleven
  record keys, in the order recipe, rate, stage, signer, date, sha256,
  coverage, listening_result, determinism_key, audio, commit) with the SHA-256 it computed of the heard file, the render report's
  determinism key, `audio` (`lfs` at 48 kHz, `local-backup` at 44.1 kHz),
  and `git rev-parse HEAD` as `commit`; at 48 kHz it copies the heard WAV to
  `wav/<stem>-48000.wav`, at 44.1 kHz it copies nothing. It never edits the
  manifest. A dirty path elsewhere in the tree does not refuse. `--recipe`
  may be given with Windows backslashes; the record's recipe and
  listening_result have `/` separators either way.

Every case runs in a temp git repo (engine/, cli/, recipes/ with a
committed copy of stub-chain-1s-beat-6.json, golden/manifest.json, and a
committed whole result file per rate built by listening_common) passed
as `--repo-root`; the checkout is never touched. Success runs clear `CI` and
`GITHUB_ACTIONS` from the environment, so the tests behave the same under
CI. The binary tests skip only when cmake is not on PATH or Windows
application control blocks a binary; the git tests skip without git.
"""

import json
import os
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


@pytest.fixture
def repo(tmp_path):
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
        lc.write_result(root, SELF_RECIPE, rate)
    shutil.copyfile(g.REPO_ROOT / ".gitattributes", root / ".gitattributes")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return root


def draft(tmp_path, rate=48000, /, **change):
    # rate is positional-only so a supplied "rate" key reaches the draft (Story 6.1 implementation fix).
    data = {"stage": "provisional", "signer": "Audio", "date": "2026-12-15",
            "coverage": "full" if rate == 48000 else [[0, 0.25], [0.75, 1]],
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
                   "determinism_key": key, "audio": "lfs", "commit": head(repo)}
    copied = repo / "golden" / "wav" / f"{SELF_STEM}-48000.wav"
    assert copied.read_bytes() == wav.read_bytes()
    assert (repo / "golden" / "manifest.json").read_text(encoding="utf-8") == MANIFEST_TEXT


def test_signoff_at_44k_writes_a_local_backup_record_and_copies_nothing(render, heard, repo, tmp_path):
    wav, key = heard[44100]
    r = sign(render, repo, 44100, wav, draft(tmp_path, 44100, stage="full", signer="Second listener"))
    assert r.returncode == 0, g.output(r)
    rec = g.read_json(repo / "golden" / "records" / f"{SELF_STEM}-44100.json")
    assert list(rec) == list(g.RECORD_KEYS), list(rec)
    assert rec == {"recipe": SELF_RECIPE, "rate": 44100, "stage": "full", "signer": "Second listener",
                   "date": "2026-12-15", "sha256": g.sha256_file(wav), "coverage": [[0, 0.25], [0.75, 1]],
                   "listening_result": f"docs/listening-results/{SELF_STEM}-44100.md",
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
    r = g.check(["compare", root, "--golden-dir", gd, "--repo-root", g.REPO_ROOT,
                 "--sprint-status", g.sprint_copy(tmp_path / "s.yaml"), "--design-log", g.DESIGN_LOG])
    assert r.returncode == 0, g.output(r)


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
    r = sign(render, repo, 48000, off, draft(tmp_path))
    assert r.returncode != 0, g.output(r)
    out = g.output(r).lower()
    assert any(w in out for w in ("identical", "differ", "match")), out
    nothing_written(repo)


def test_signoff_refuses_the_other_rates_wav(render, heard, repo, tmp_path):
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
    lc.write_result(repo, recipe, 48000)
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


RESULT48 = f"docs/listening-results/{SELF_STEM}-48000.md"


@pytest.mark.parametrize("rate", g.RATES)
def test_signoff_accepts_a_blank_result_file_from_the_template(render, heard, repo, tmp_path, rate):
    # SPEC-6-2 success signal: a blank result file made from the template, linked from the draft.
    lc.write_result(repo, SELF_RECIPE, rate, text=lc.from_template(SELF_RECIPE, rate))
    r = sign(render, repo, rate, heard[rate][0], draft(tmp_path, rate))
    assert r.returncode == 0, g.output(r)
    rec = g.read_json(repo / "golden" / "records" / f"{SELF_STEM}-{rate}.json")
    assert rec["listening_result"] == g.result_rel(SELF_RECIPE, rate), rec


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
            lc.write_result(repo, SELF_RECIPE, 48000, rel=rel.replace("\\", "/"))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, listening_result=value))
    refused(r, repo, "listening_result")


def test_signoff_refuses_a_result_file_under_golden(render, heard, repo, tmp_path):
    rel = f"golden/{SELF_STEM}-48000.md"
    lc.write_result(repo, SELF_RECIPE, 48000, rel=rel)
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
    lc.write_result(repo, g.OTHER_RECIPE, 48000)
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, listening_result=other))
    refused(r, repo, "listening_result")


@pytest.mark.parametrize("field, text", [
    ("rate", lc.result_text(SELF_RECIPE, 44100)),
    ("recipe", lc.result_text(g.OTHER_RECIPE, 48000)),
], ids=["rate", "recipe"])
def test_signoff_refuses_a_result_file_naming_another_render(render, heard, repo, tmp_path, field, text):
    lc.write_result(repo, SELF_RECIPE, 48000, text=text)
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    refused(r, repo, f"{SELF_STEM}-48000.md", field)


def test_signoff_refuses_a_result_file_naming_the_recipe_in_another_folder(render, heard, repo, tmp_path):
    # Same stem, so the file name and the link are right and only the recipe's folder differs.
    elsewhere = f"recipes/{SELF_STEM}.json"
    assert elsewhere != SELF_RECIPE
    lc.write_result(repo, SELF_RECIPE, 48000, text=lc.result_text(elsewhere, 48000))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    refused(r, repo, f"{SELF_STEM}-48000.md", "field recipe", elsewhere)


INCOMPLETE = [
    ("One ear louder", {"drop_item": "One ear louder"}),
    ("Loudness", {"double_item": "Loudness"}),
    ("verdict", {"drop_field": "verdict"}),
    ("date", {"double_field": "date"}),
]


@pytest.mark.parametrize("needle, change", INCOMPLETE, ids=[f"{list(c)[0]}={n}" for n, c in INCOMPLETE])
def test_signoff_refuses_an_incomplete_result_file(render, heard, repo, tmp_path, needle, change):
    lc.write_result(repo, SELF_RECIPE, 48000, text=lc.result_text(SELF_RECIPE, 48000, **change))
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path))
    refused(r, repo, f"{SELF_STEM}-48000.md", needle)


@pytest.mark.parametrize("value", ["", 7, None, [RESULT48]], ids=["empty", "number", "null", "list"])
def test_signoff_refuses_a_listening_result_that_is_not_a_path(render, heard, repo, tmp_path, value):
    r = sign(render, repo, 48000, heard[48000][0], draft(tmp_path, listening_result=value))
    refused(r, repo, "listening_result")
