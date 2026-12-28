"""The golden check's render mode with the real renderer, and the committed
self-test entry (Story 6.1, decisions 4, 6, and 7; docs/signal-spec.md,
Golden records).

Contract with `tools/golden_check.py render --renderer EXE --platform P
--out DIR [--tolerance FILE] [--design-log FILE] [--golden-dir DIR ...]
[--repo-root DIR]`:

- Renders every rate of every signed entry, and of every pending entry that
  lists a recipe (Story 6.3), with `arcani-render RECIPE --out
  WAV --report REPORT --rate R --mode final` and writes `DIR/manifest.json`
  as `{"platform": P, "renders": [{"recipe", "rate", "exit_code", "sha256",
  "determinism_key"}, ...]}`; `sha256` is the SHA-256 of the whole WAV file
  (header included, lowercase hex), equal to a direct render's, and
  `determinism_key` is the report's. A pending entry without a recipe
  renders nothing.
- No two WAVs exist at once in the temp directory: each is deleted before
  the next render starts (one 48 kHz WAV of a 45 min starter is about
  780 MB, the 44.1 and 48 kHz pair about 1.5 GB), and none is left
  when the mode ends (Story 6.3).
- Any non-zero render exit is recorded and makes the mode exit 1 after the
  manifest is written: a doctored copy of stub-chain-1s-beat-6.json with
  loudness_gain_db 0.00 fails limiter_idle in final mode (exit 4).
- With a tolerance file listing (P, `golden-<stem>-<rate>`), platform P
  copies its WAV to `DIR/<stem>-<rate>.wav`; windows-x64 copies its own WAV
  of every entry that any platform runs in tolerance mode; other platforms
  copy none.

Self-test entry, tests/data/golden-selftest/: manifest.json with one signed
entry (recipes/fixtures/valid/stub-chain-1s-beat-6.json, rates 44100 and
48000, mode final), records stub-chain-1s-beat-6-44100.json and -48000.json
that validate, and wav/stub-chain-1s-beat-6-48000.wav, a strict LFS pointer
whose oid is the 48 kHz record sha256 and whose size is the 48 kHz WAV
size. A fresh render of the fixture at each rate on this platform hashes to
its record (pinned like ci/hash_expected.json). End to end: render mode on
`golden` and the self-test directory, copied as all four platforms, then
compare with `--golden-dir golden --golden-dir tests/data/golden-selftest`
passes and reports every starter that is still pending. The signed starters'
records are pinned to the short renders in a copy, and the whole run is
repeated with all four signed (Story 6.7), so it holds before and after the
sign-off session. A starter is 20 to 45 min long, so these
tests render the real manifest against a repo root where each starter's path
holds the 1 s self-test fixture (golden_common.short_root).

Every must-fail input is doctored in a temp copy. The binary tests skip
only when cmake is not on PATH, or when Windows application control blocks
a binary (preview_common).
"""

import json
import os
import shutil
import sys

import pytest

import golden_common as g
import preview_common as common
from golden_common import OTHER_RECIPE, OTHER_STEM, SELF_RECIPE, SELF_STEM


@pytest.fixture(scope="module")
def render():
    return common.build("arcani-render", common.RENDER)


def direct(render, recipe, rate, out_dir):
    """(exit code, WAV sha256, determinism key, WAV size) of a direct final-mode render."""
    out_dir.mkdir(parents=True, exist_ok=True)
    wav = out_dir / f"direct-{rate}.wav"
    report = out_dir / f"direct-{rate}.report.json"
    r = common.run(render, [recipe, "--out", wav, "--report", report, "--rate", rate, "--mode", "final"])
    key = json.loads(report.read_text(encoding="utf-8"))["determinism_key"]
    return r.returncode, g.sha256_file(wav), key, wav.stat().st_size


def run_render(render, golden_dir, platform, out, *extra, repo_root=g.REPO_ROOT, tolerance=None, env=None):
    return g.check(["render", "--renderer", render, "--platform", platform, "--out", out,
                    "--golden-dir", golden_dir, "--repo-root", repo_root,
                    "--tolerance", tolerance or g.TOLERANCE, "--design-log", g.DESIGN_LOG, *extra], env=env)


def synthetic_golden(tmp_path, rates=(44100,), pending=False, recipe=SELF_RECIPE, name="gd"):
    d = tmp_path / name
    entries = [{"name": "render-entry", "recipe": recipe, "rates": list(rates), "mode": "final"}]
    if pending:
        entries.append({"name": "starter-without-recipe", "status": "pending", "story": "6-3-focus-starter"})
    g.write_json(d / "manifest.json", {"source": "Story 6.1 harness", "entries": entries})
    (d / "records").mkdir(exist_ok=True)
    return d


# ------------------------------------------------------------ self-test files


def selftest_manifest():
    path = g.SELFTEST / "manifest.json"
    assert path.is_file(), f"missing {path} (Story 6.1 self-test entry)"
    return g.read_json(path)


def test_selftest_manifest_has_one_signed_entry():
    data = selftest_manifest()
    assert set(data) == {"source", "entries"}, sorted(data)
    assert isinstance(data["source"], str) and data["source"].strip()
    assert len(data["entries"]) == 1, data["entries"]
    e = data["entries"][0]
    assert set(e) == {"name", "recipe", "rates", "mode"}, e
    assert isinstance(e["name"], str) and e["name"].strip()
    assert e["recipe"] == SELF_RECIPE and e["rates"] == [44100, 48000] and e["mode"] == "final", e
    assert (g.REPO_ROOT / SELF_RECIPE).is_file()


@pytest.mark.parametrize("rate", g.RATES)
def test_selftest_record_fields(rate):
    path = g.SELFTEST / "records" / f"{SELF_STEM}-{rate}.json"
    assert path.is_file(), f"missing {path}"
    rec = g.read_json(path)
    # The self-test records are pins, not a listening sign-off, so they carry no
    # listening key (Stories 6.2 and 6.7: nothing migrates; the check exempts this one
    # directory, by exact path, and fails any other record without them).
    assert tuple(sorted(rec)) == tuple(sorted(g.REQUIRED_RECORD_KEYS)), sorted(rec)
    assert rec["recipe"] == SELF_RECIPE and rec["rate"] == rate, rec
    assert rec["stage"] in ("provisional", "full"), rec
    assert g.HEX64.match(rec["sha256"]) and g.HEX40.match(rec["commit"]), rec
    assert rec["audio"] == ("lfs" if rate == 48000 else "local-backup"), rec
    if rate == 48000:
        assert rec["coverage"] == "full", rec
    key = rec["determinism_key"]
    assert set(key) == {"recipe_hash", "asset_hashes", "engine_version", "sample_rate"}, key
    assert key["sample_rate"] == rate and g.HEX64.match(key["recipe_hash"]), key


def test_selftest_holds_no_44k_wav_and_only_the_48k_pointer():
    files = sorted(p.name for p in (g.SELFTEST / "wav").iterdir())
    assert files == [f"{SELF_STEM}-48000.wav"], files


def test_selftest_48k_pointer_is_strict_and_names_the_record_hash():
    raw = (g.SELFTEST / "wav" / f"{SELF_STEM}-48000.wav").read_bytes()
    m = g.POINTER_RE.match(raw)
    assert m, raw[:200]
    rec = g.read_json(g.SELFTEST / "records" / f"{SELF_STEM}-48000.json")
    assert m.group(1).decode() == rec["sha256"]


@pytest.mark.parametrize("rate", g.RATES)
def test_selftest_records_pin_a_fresh_render(render, tmp_path, rate):
    code, sha, key, size = direct(render, g.REPO_ROOT / SELF_RECIPE, rate, tmp_path)
    assert code == 0
    rec = g.read_json(g.SELFTEST / "records" / f"{SELF_STEM}-{rate}.json")
    assert sha == rec["sha256"], f"{SELF_STEM} at {rate} Hz renders {sha}, record pins {rec['sha256']}"
    assert key["sample_rate"] == rate
    if rate == 48000:
        m = g.POINTER_RE.match((g.SELFTEST / "wav" / f"{SELF_STEM}-48000.wav").read_bytes())
        assert m and int(m.group(2)) == size, (m and m.group(2), size)


def test_selftest_validates_through_compare_with_its_own_records(tmp_path):
    root = tmp_path / "artifacts"
    renders = []
    for rate in g.RATES:
        rec = g.read_json(g.SELFTEST / "records" / f"{SELF_STEM}-{rate}.json")
        renders.append({"recipe": SELF_RECIPE, "rate": rate, "exit_code": 0, "sha256": rec["sha256"],
                        "determinism_key": rec["determinism_key"]})
    for p in g.PLATFORMS:
        g.write_json(root / f"golden-{p}" / "manifest.json", {"platform": p, "renders": renders})
    r = g.check(["compare", root, "--golden-dir", g.SELFTEST, "--strict-pointers",
                 "--sprint-status", g.sprint_copy(tmp_path / "s.yaml"), "--design-log", g.DESIGN_LOG])
    assert r.returncode == 0, g.output(r)


# ------------------------------------------------------------ render mode


def test_render_mode_on_the_selftest_matches_direct_renders(render, tmp_path):
    out = tmp_path / "out"
    r = run_render(render, g.SELFTEST, "windows-x64", out)
    assert r.returncode == 0, g.output(r)
    data = g.read_json(out / "manifest.json")
    assert data["platform"] == "windows-x64"
    assert sorted((x["recipe"], x["rate"]) for x in data["renders"]) == [(SELF_RECIPE, 44100), (SELF_RECIPE, 48000)]
    for x in data["renders"]:
        assert set(x) == {"recipe", "rate", "exit_code", "sha256", "determinism_key"}, x
        code, sha, key, _ = direct(render, g.REPO_ROOT / SELF_RECIPE, x["rate"], tmp_path / "d")
        assert x["exit_code"] == 0 == code
        assert x["sha256"] == sha
        assert x["determinism_key"] == key
    assert sorted(p.name for p in out.glob("*.wav")) == [], "no tolerance entry, so no WAV is copied"


def test_render_mode_renders_nothing_for_pending_entries(render, tmp_path):
    d = synthetic_golden(tmp_path, rates=(44100,), pending=True)
    out = tmp_path / "out"
    r = run_render(render, d, "macos-arm64", out)
    assert r.returncode == 0, g.output(r)
    data = g.read_json(out / "manifest.json")
    assert data["platform"] == "macos-arm64"
    assert [(x["recipe"], x["rate"]) for x in data["renders"]] == [(SELF_RECIPE, 44100)]


def pending_golden(tmp_path, recipe=OTHER_RECIPE, rates=(44100, 48000)):
    """A golden directory whose only entry is pending and lists a recipe."""
    d = tmp_path / "pending-gd"
    g.write_json(d / "manifest.json", {"source": "Story 6.3 harness", "entries": [
        {"name": "listed-starter", "status": "pending", "story": "6-3-focus-starter", "recipe": recipe,
         "rates": list(rates), "mode": "final"}]})
    return d


def test_render_mode_renders_a_pending_entry_that_lists_a_recipe(render, tmp_path):
    out = tmp_path / "out"
    r = run_render(render, pending_golden(tmp_path), "macos-arm64", out)
    assert r.returncode == 0, g.output(r)
    data = g.read_json(out / "manifest.json")
    assert data["platform"] == "macos-arm64"
    assert [(x["recipe"], x["rate"]) for x in data["renders"]] == [(OTHER_RECIPE, 44100), (OTHER_RECIPE, 48000)]
    for x in data["renders"]:
        code, sha, key, _ = direct(render, g.REPO_ROOT / OTHER_RECIPE, x["rate"], tmp_path / "d")
        assert (x["exit_code"], x["sha256"], x["determinism_key"]) == (0, sha, key) and code == 0, x
    assert list(out.glob("*.wav")) == []


def test_render_mode_copies_the_wav_of_a_pending_tolerance_pair(render, tmp_path):
    tol = g.write_tolerance(tmp_path / "tol.json", [g.tolerance_entry("windows-arm64", OTHER_STEM, 44100)])
    d = pending_golden(tmp_path)
    for platform, want in (("windows-arm64", [f"{OTHER_STEM}-44100.wav"]), ("windows-x64", [f"{OTHER_STEM}-44100.wav"]),
                           ("android-arm64", [])):
        out = tmp_path / f"out-{platform}"
        r = run_render(render, d, platform, out, tolerance=tol)
        assert r.returncode == 0, g.output(r)
        assert sorted(p.name for p in out.glob("*.wav")) == want, platform
        for name in want:
            assert g.sha256_file(out / name) == g.read_json(out / "manifest.json")["renders"][0]["sha256"], platform


def test_render_mode_on_the_real_manifest_renders_exactly_the_listed_recipes(render, tmp_path):
    """The entries of golden/manifest.json that list a recipe are rendered at
    each of their rates, and the others not at all."""
    want = g.manifest_recipes(g.GOLDEN)
    for recipe in ("recipes/focus.json", "recipes/learn.json", "recipes/relax.json", "recipes/sleep.json"):
        assert [x for x in want if x[0] == recipe] == [(recipe, 44100), (recipe, 48000)], want
    out = tmp_path / "out"
    r = run_render(render, g.GOLDEN, "windows-x64", out, repo_root=g.short_root(tmp_path / "root", g.GOLDEN))
    assert r.returncode == 0, g.output(r)
    data = g.read_json(out / "manifest.json")
    assert data["platform"] == "windows-x64"
    assert [(x["recipe"], x["rate"]) for x in data["renders"]] == want
    assert all(x["exit_code"] == 0 and g.HEX64.match(x["sha256"]) for x in data["renders"]), data


FAKE_RENDERER = """import json, os, sys
from pathlib import Path
args = sys.argv[1:]
wav, report = Path(args[args.index("--out") + 1]), Path(args[args.index("--report") + 1])
rate = int(args[args.index("--rate") + 1])
found = sorted(str(p) for p in Path(os.environ["FAKE_RENDER_TEMP"]).rglob("*.wav"))
with open(os.environ["FAKE_RENDER_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"rate": rate, "wavs": found}) + "\\n")
wav.write_bytes(b"fake" * rate)
report.write_text(json.dumps({"determinism_key": {"recipe_hash": "0" * 64, "asset_hashes": [],
                                                  "engine_version": "0.0.1", "sample_rate": rate}}))
"""


def test_render_mode_never_holds_two_wavs_at_once(tmp_path):
    """A stand-in renderer lists the WAVs that exist when each render starts."""
    script = tmp_path / "fake.py"
    script.write_text(FAKE_RENDERER, encoding="utf-8")
    if sys.platform == "win32":
        exe = tmp_path / "fake.cmd"
        exe.write_text(f'@"{sys.executable}" "{script}" %*\n', encoding="utf-8")
    else:
        exe = tmp_path / "fake.sh"
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
        os.chmod(exe, 0o755)
    temp, log = tmp_path / "temp", tmp_path / "log.txt"
    temp.mkdir()
    env = g.clean_env(TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp), FAKE_RENDER_TEMP=str(temp),
                      FAKE_RENDER_LOG=str(log))
    d = pending_golden(tmp_path)
    data = g.read_json(d / "manifest.json")
    data["entries"].append({"name": "signed-entry", "recipe": SELF_RECIPE, "rates": [44100, 48000], "mode": "final"})
    g.write_json(d / "manifest.json", data)
    out = tmp_path / "out"
    r = run_render(exe, d, "windows-x64", out, env=env)
    assert r.returncode == 0, g.output(r)
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [c["rate"] for c in calls] == [44100, 48000, 44100, 48000], calls
    assert [c["wavs"] for c in calls] == [[], [], [], []], calls
    assert list(temp.rglob("*.wav")) == []
    # Each hash is of the whole file.
    assert [x["sha256"] for x in g.read_json(out / "manifest.json")["renders"]] == [
        g.sha256_bytes(b"fake" * c["rate"]) for c in calls]


@pytest.mark.parametrize("pending", [False, True], ids=["signed", "pending"])
def test_render_mode_records_exit_4_and_exits_1(render, tmp_path, pending):
    repo = tmp_path / "root"
    src = (g.REPO_ROOT / SELF_RECIPE).read_text(encoding="utf-8")
    member = '"loudness_gain_db": -10.00,'
    assert src.count(member) == 1
    path = repo / "recipes" / "doctored-gain-0.json"
    path.parent.mkdir(parents=True)
    path.write_text(src.replace(member, '"loudness_gain_db": 0.00,'), encoding="utf-8", newline="\n")
    make = pending_golden if pending else synthetic_golden
    d = make(tmp_path, rates=(48000,), recipe="recipes/doctored-gain-0.json")
    out = tmp_path / "out"
    r = run_render(render, d, "windows-x64", out, repo_root=repo)
    assert r.returncode == 1, g.output(r)
    data = g.read_json(out / "manifest.json")
    assert len(data["renders"]) == 1, data
    assert data["renders"][0]["exit_code"] == 4, data
    assert data["renders"][0]["recipe"] == "recipes/doctored-gain-0.json" and data["renders"][0]["rate"] == 48000


def test_render_mode_copies_wavs_for_tolerance_pairs(render, tmp_path):
    d = synthetic_golden(tmp_path, rates=(44100,))
    tol = g.write_tolerance(tmp_path / "tol.json", [g.tolerance_entry("windows-arm64", SELF_STEM, 44100)])
    name = f"{SELF_STEM}-44100.wav"
    for platform, copies in (("windows-arm64", True), ("windows-x64", True), ("macos-arm64", False)):
        out = tmp_path / f"out-{platform}"
        r = run_render(render, d, platform, out, tolerance=tol)
        assert r.returncode == 0, g.output(r)
        data = g.read_json(out / "manifest.json")
        wavs = sorted(p.name for p in out.glob("*.wav"))
        if copies:
            assert wavs == [name], (platform, wavs)
            assert g.sha256_file(out / name) == data["renders"][0]["sha256"], platform
        else:
            assert wavs == [], (platform, wavs)


# ------------------------------------------------------------ end to end


@pytest.mark.parametrize("all_signed", [False, True], ids=["as-it-is", "all-signed"])
def test_end_to_end_selftest_on_four_platforms_with_the_real_golden_dir(render, tmp_path, all_signed):
    out = tmp_path / "out"
    repo = g.short_root(tmp_path / "root", g.GOLDEN, g.SELFTEST)
    r = run_render(render, g.GOLDEN, "windows-x64", out, "--golden-dir", g.SELFTEST, repo_root=repo)
    assert r.returncode == 0, g.output(r)
    # The real manifest, its signed entries' records pinned to these short renders; then all four signed.
    pins = {(x["recipe"], x["rate"]): (x["sha256"], x["determinism_key"])
            for x in g.read_json(out / "manifest.json")["renders"]}
    golden = g.signed_copy(repo, pins, sign_all=all_signed)
    rendered = [(x["recipe"], x["rate"]) for x in g.read_json(out / "manifest.json")["renders"]]
    assert rendered == g.manifest_recipes(g.GOLDEN) + g.manifest_recipes(g.SELFTEST), rendered
    root = tmp_path / "artifacts"
    g.copy_artifact_for_platforms(out, root)
    sprint = g.sprint_copy(tmp_path / "s.yaml")
    r = g.check(["compare", root, "--golden-dir", golden, "--golden-dir", g.SELFTEST, "--strict-pointers",
                 "--repo-root", repo, "--sprint-status", sprint, "--design-log", g.DESIGN_LOG,
                 "--tolerance", g.TOLERANCE])
    assert r.returncode == 0, g.output(r)
    for e in g.read_json(golden / "manifest.json")["entries"]:
        if e.get("status") == "pending":
            assert g.line_with(r, "pending", e["name"]), g.output(r)
        else:
            for rate in e["rates"]:
                assert g.line_with(r, e["recipe"], str(rate), "macos-arm64 signed"), g.output(r)
    # A doctored compare of the same artifacts fails: one changed render byte,
    # a missing record (doctored copy of the self-test dir), a late pending.
    data = g.read_json(root / "golden-macos-arm64" / "manifest.json")
    row = next(x for x in data["renders"] if x["recipe"] == SELF_RECIPE)
    row["sha256"] = g.fake_sha(SELF_STEM, row["rate"], "changed")
    g.write_json(root / "golden-macos-arm64" / "manifest.json", data)
    r = g.check(["compare", root, "--golden-dir", golden, "--golden-dir", g.SELFTEST,
                 "--repo-root", repo, "--sprint-status", sprint, "--design-log", g.DESIGN_LOG])
    assert r.returncode == 1, g.output(r)
    assert g.line_with(r, "macos-arm64"), g.output(r)
    g.copy_artifact_for_platforms(out, root)
    late = g.sprint_copy(tmp_path / "late.yaml", "done")
    r = g.check(["compare", root, "--golden-dir", golden, "--golden-dir", g.SELFTEST,
                 "--repo-root", repo, "--sprint-status", late, "--design-log", g.DESIGN_LOG])
    waiting = [e["name"] for e in g.read_json(golden / "manifest.json")["entries"] if "status" in e]
    assert r.returncode == (1 if waiting else 0), g.output(r)
    assert all(g.line_with(r, "pending late", name) for name in waiting), g.output(r)
    copy = tmp_path / "selftest-copy"
    shutil.copytree(g.SELFTEST, copy)
    (copy / "records" / f"{SELF_STEM}-44100.json").unlink()
    r = g.check(["compare", root, "--golden-dir", golden, "--golden-dir", copy,
                 "--repo-root", repo, "--sprint-status", sprint, "--design-log", g.DESIGN_LOG])
    assert r.returncode == 1, g.output(r)
    # The copy is not exempt from the listening keys (Stories 6.2 and 6.7), so its 48 kHz record
    # may fail too; the missing 44.1 kHz record must have its own line.
    assert g.line_with(r, "missing", "no record", f"{SELF_STEM}-44100.json"), g.output(r)
