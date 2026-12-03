"""hash_compare.py long-run mode: the 8 h shards joined against the
continuous render by segment hash (Story 5.1, decision 5).

Contract with tools/hash_compare.py (stdlib only):

  python tools/hash_compare.py --longrun ROOT [--platforms a,b,c,d]

- ROOT holds one directory per long job, `longrun-<job>/`, each with
  `manifest-<rate>.json` (the arcani-longrun manifest: tool, platform, job,
  recipe, recipe_hash, engine_version, rate, seek, start_frame, end_frame,
  segment_frames, segments [{index, start_frame, frames, f64_sha256,
  pcm24_sha256}], range {start_frame, frames, f64_sha256, pcm24_sha256},
  seconds, times_real_time).
- Jobs: `long-<platform>-1` and `long-<platform>-2` for each platform
  (default windows-x64, windows-arm64, macos-arm64, android-arm64), each
  with manifest-44100.json and manifest-48000.json (shard 1 covers
  [0, 4 h), shard 2 [4 h, 8 h), seek true); `long-continuous-44k` with
  manifest-44100.json only and `long-continuous-48k` with
  manifest-48000.json only (seek false, covering [0, N)).
- Exit 0, with a summary line, when every manifest is present, every
  recipe_hash and engine_version agree, each platform's two shards'
  segments (index, start_frame, frames) are exactly the continuous render's
  segments at that rate with equal f64_sha256 and pcm24_sha256, and each
  shard's range hashes are equal across platforms.
- Exit 1 with one line per problem, naming the job, the rate, and for a
  segment its index and which hash (f64 or pcm24), for: a missing
  manifest; a differing segment hash (a deliberately broken shard); a
  missing segment; a mismatched recipe hash or engine version; a shard
  with seek false; a continuous render that does not start at 0 or that
  seeks; a shard range hash that differs across platforms.

Synthetic manifests in tmp_path: 10-frame segments, a 40-frame session per
rate, shard bound 20 (the real frames come from drift_constants; the tool
reads them from the manifests).
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
COMPARE = REPO_ROOT / "tools" / "hash_compare.py"
PLATFORMS = ["windows-x64", "windows-arm64", "macos-arm64", "android-arm64"]
RATES = (44100, 48000)
CONTINUOUS = {44100: "long-continuous-44k", 48000: "long-continuous-48k"}
SEG = 10
N = 40
BOUND = 20
RECIPE_HASH = "41" * 32
ENGINE = "0.0.1"


def h(*parts):
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()


def segment(rate, k, start, end):
    a, b = max(k * SEG, start), min((k + 1) * SEG, end)
    return {"index": k, "start_frame": a, "frames": b - a, "f64_sha256": h("f64", rate, k),
            "pcm24_sha256": h("pcm24", rate, k)}


def manifest(job, platform, rate, start, end, seek):
    segs = [segment(rate, k, start, end) for k in range(start // SEG, (end + SEG - 1) // SEG)]
    return {"tool": "arcani-longrun", "platform": platform, "job": job, "recipe": "drift-8h-all-layers.json",
            "recipe_hash": RECIPE_HASH, "engine_version": ENGINE, "rate": rate, "seek": seek, "start_frame": start,
            "end_frame": end, "segment_frames": SEG, "segments": segs,
            "range": {"start_frame": start, "frames": end - start, "f64_sha256": h("range-f64", rate, start, end),
                      "pcm24_sha256": h("range-pcm24", rate, start, end)},
            "seconds": 1.5, "times_real_time": 100.0}


def write(root, job, rate, data):
    d = root / f"longrun-{job}"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"manifest-{rate}.json").write_text(json.dumps(data, indent=2), encoding="utf-8", newline="\n")


def path_of(root, job, rate):
    return root / f"longrun-{job}" / f"manifest-{rate}.json"


def edit(root, job, rate, change):
    p = path_of(root, job, rate)
    data = json.loads(p.read_text(encoding="utf-8"))
    change(data)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8", newline="\n")


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "longrun"
    for platform in PLATFORMS:
        for rate in RATES:
            write(r, f"long-{platform}-1", rate, manifest(f"long-{platform}-1", platform, rate, 0, BOUND, True))
            write(r, f"long-{platform}-2", rate, manifest(f"long-{platform}-2", platform, rate, BOUND, N, True))
    for rate, job in CONTINUOUS.items():
        write(r, job, rate, manifest(job, "windows-x64", rate, 0, N, False))
    return r


def compare(root, *extra):
    r = subprocess.run([sys.executable, str(COMPARE), "--longrun", str(root), *map(str, extra)], capture_output=True,
                       text=True, timeout=60)
    return r.returncode, r.stdout + r.stderr


def assert_one_line_names(output, *needles):
    lines = [line for line in output.splitlines() if all(str(n) in line for n in needles)]
    assert lines, f"no single line names all of {needles}:\n{output}"


def test_all_match_passes(root):
    code, out = compare(root)
    assert code == 0, out
    assert out.strip(), "no summary line"


def test_platform_option_limits_the_compare(root):
    for rate in RATES:
        path_of(root, "long-android-arm64-1", rate).unlink()
    code, out = compare(root)
    assert code == 1, out
    code, out = compare(root, "--platforms", "windows-x64,windows-arm64,macos-arm64")
    assert code == 0, out


def test_missing_manifest_fails_naming_job_and_rate(root):
    path_of(root, "long-macos-arm64-2", 48000).unlink()
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, "long-macos-arm64-2", 48000)


def test_missing_continuous_manifest_fails(root):
    path_of(root, "long-continuous-44k", 44100).unlink()
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, "long-continuous-44k", 44100)


@pytest.mark.parametrize("which, key", [("f64", "f64_sha256"), ("pcm24", "pcm24_sha256")])
def test_a_deliberately_broken_shard_fails_naming_the_segment_and_hash(root, which, key):
    def broken(data):
        data["segments"][1][key] = h("broken")

    edit(root, "long-windows-arm64-2", 44100, broken)
    code, out = compare(root)
    assert code == 1, out
    k = BOUND // SEG + 1
    assert_one_line_names(out, "long-windows-arm64-2", 44100, k, which)


def test_a_broken_continuous_segment_fails(root):
    def broken(data):
        data["segments"][0]["f64_sha256"] = h("broken")

    edit(root, "long-continuous-48k", 48000, broken)
    code, out = compare(root)
    assert code == 1, out
    assert any("48000" in line and "f64" in line for line in out.splitlines()), out


def test_missing_segment_fails(root):
    def dropped(data):
        del data["segments"][-1]

    edit(root, "long-android-arm64-1", 48000, dropped)
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, "long-android-arm64-1", 48000, BOUND // SEG - 1)


def test_moved_segment_boundary_fails(root):
    def moved(data):
        data["segments"][0]["frames"] -= 1
        data["segments"][1]["start_frame"] -= 1
        data["segments"][1]["frames"] += 1

    edit(root, "long-windows-x64-1", 44100, moved)
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, "long-windows-x64-1", 44100)


def test_mismatched_recipe_hash_fails(root):
    edit(root, "long-macos-arm64-1", 44100, lambda d: d.update(recipe_hash="ab" * 32))
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, "long-macos-arm64-1", 44100, "recipe")


def test_mismatched_engine_version_fails(root):
    edit(root, "long-windows-x64-2", 48000, lambda d: d.update(engine_version="9.9.9"))
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, "long-windows-x64-2", 48000, "engine")


def test_shard_without_seek_fails(root):
    edit(root, "long-windows-arm64-1", 48000, lambda d: d.update(seek=False))
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, "long-windows-arm64-1", 48000, "seek")


def test_continuous_that_seeks_fails(root):
    edit(root, "long-continuous-44k", 44100, lambda d: d.update(seek=True))
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, "long-continuous-44k", 44100, "seek")


def test_continuous_not_from_frame_0_fails(root):
    job = CONTINUOUS[48000]
    write(root, job, 48000, manifest(job, "windows-x64", 48000, SEG, N, False))
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, job, 48000)


def test_shard_range_hash_differing_across_platforms_fails(root):
    def other(data):
        data["range"]["pcm24_sha256"] = h("other")

    edit(root, "long-android-arm64-2", 44100, other)
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, "long-android-arm64-2", 44100, "pcm24")


def test_every_problem_gets_its_own_line(root):
    path_of(root, "long-macos-arm64-2", 44100).unlink()
    edit(root, "long-windows-x64-1", 48000, lambda d: d.update(seek=False))
    code, out = compare(root)
    assert code == 1, out
    assert_one_line_names(out, "long-macos-arm64-2", 44100)
    assert_one_line_names(out, "long-windows-x64-1", 48000, "seek")
