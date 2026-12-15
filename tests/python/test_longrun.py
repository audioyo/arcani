"""The test-only long-run tool arcani-longrun (Story 5.1, decision 5): frame
ranges rendered after arc_seek, hashed segment by segment, so the shards of
an 8 h render can be joined against one continuous render by hash alone.

Contract with tests/longrun/ (target arcani-longrun, built with the tests,
at build/<preset>/tests/longrun/arcani-longrun(.exe)):

  arcani-longrun RECIPE --rate 44100|48000 --start-s S --end-s E
                 [--segment-s G] [--no-seek] [--platform NAME] [--job NAME]
                 [--manifest FILE]

- Measure mode. The range is frames [start, end), start =
  seconds_to_samples(S), end = seconds_to_samples(E); start < end <= N (the
  session frames), else exit 2 with "usage" on stderr. Segment frames =
  seconds_to_samples(G), G 3600 by default; start must be a multiple of it
  (exit 2 otherwise). --no-seek requires start 0 (exit 2 otherwise) and
  renders from frame 0 without arc_seek; otherwise arc_seek(start) first. A
  missing or bad option or rate exits 2 with "usage". A rejected recipe
  exits 1 with a "rejected: ..." line.
- stdout: one line per segment `segment INDEX START FRAMES F64_SHA256
  PCM24_SHA256` (INDEX the global segment number: segment k covers
  [k * seg, (k + 1) * seg), cut to the range), then `range START FRAMES
  F64_SHA256 PCM24_SHA256`, then `arcani-longrun: rate R frames N seconds T
  times_real_time X seek yes|no`.
- F64 = SHA-256 of the binary64 output samples, interleaved stereo, 8 bytes
  little-endian each. PCM24 = SHA-256 of the 24-bit rounded samples
  (docs/signal-spec.md, 24-bit rounding), 3 bytes little-endian each: the
  WAV data bytes without the header.
- --manifest FILE writes JSON with exactly the keys tool ("arcani-longrun"),
  platform, job, recipe (the file name), recipe_hash (tools/recipe_hash.py),
  engine_version (`arcani-render --version`), rate, seek (bool),
  start_frame, end_frame, segment_frames, segments (a list of {index,
  start_frame, frames, f64_sha256, pcm24_sha256}), range ({start_frame,
  frames, f64_sha256, pcm24_sha256}), seconds, times_real_time.

Checks here, on short ranges of recipes/fixtures/valid/drift-8h-all-layers.json
at both rates (never an 8 h render): with 2 s segments, the continuous
--no-seek render of [0 s, 8 s) has the same segment hashes as the two seeked
shards [0 s, 4 s) and [4 s, 8 s); every hash equals hashlib over
`arcani-tapdump RECIPE RATE OUT --output-only FRAMES` out.f64 (and its
24-bit rounding, harness copy of the spec rule) for the same frames; a
2 s shard at 4 h equals the `--window` dump bytes there. Must-fails,
doctored here: one changed sample, or the dump one frame off, gives
different hashes. Usage errors as listed.

The tests skip only when cmake is not on PATH, or when Windows application
control blocks a binary.
"""

import hashlib
import json
import re
import subprocess
import sys

import numpy as np
import pytest

import gain_common as gc
import preview_common as common
from assertions.tables import load_tables

REPO_ROOT = common.REPO_ROOT
LONGRUN = REPO_ROOT / "build" / common.PRESET / "tests" / "longrun" / f"arcani-longrun{common.EXE}"
VECTORS = json.loads(common.VECTORS.read_text(encoding="utf-8"))
DRIFT = VECTORS["drift_constants"]
FIXTURE = DRIFT["fixture_8h"]
FIXTURE_PATH = common.FIXTURES_VALID / FIXTURE
SAMPLE_RATES = [int(v) for v in load_tables()["sample-rates"].values]
SEGMENT_S = 2
SPAN_S = 8
MID_S = float(DRIFT["shard_bounds_s"][1])  # 4 h, the shard boundary
HEX = r"[0-9a-f]{64}"
SEGMENT_RE = re.compile(rf"^segment (\d+) (\d+) (\d+) ({HEX}) ({HEX})$")
RANGE_RE = re.compile(rf"^range (\d+) (\d+) ({HEX}) ({HEX})$")
SUMMARY_RE = re.compile(r"^arcani-longrun: rate (\d+) frames (\d+) seconds (\S+) times_real_time (\S+) seek (yes|no)$")
MANIFEST_KEYS = {"tool", "platform", "job", "recipe", "recipe_hash", "engine_version", "rate", "seek", "start_frame",
                 "end_frame", "segment_frames", "segments", "range", "seconds", "times_real_time"}


def s2s(t, fs):
    return gc.seconds_to_samples(t, fs)


def f64_sha(stereo):
    return hashlib.sha256(np.ascontiguousarray(stereo, dtype="<f8").tobytes()).hexdigest()


def pcm24_sha(stereo):
    return hashlib.sha256(common.data_bytes(common.quantize_24(stereo))).hexdigest()


def parse(stdout):
    """{"segments": [(index, start, frames, f64, pcm24)], "range": (...), "summary": match}; asserts the line shapes."""
    lines = stdout.strip().splitlines()
    assert len(lines) >= 3, stdout
    segments = []
    for line in lines[:-2]:
        m = SEGMENT_RE.match(line)
        assert m, f"not a segment line: {line!r}"
        segments.append((int(m[1]), int(m[2]), int(m[3]), m[4], m[5]))
    m = RANGE_RE.match(lines[-2])
    assert m, f"not a range line: {lines[-2]!r}"
    summary = SUMMARY_RE.match(lines[-1])
    assert summary, f"not a summary line: {lines[-1]!r}"
    return {"segments": segments, "range": (int(m[1]), int(m[2]), m[3], m[4]), "summary": summary}


@pytest.fixture(scope="module")
def longrun():
    return common.build("arcani-longrun", LONGRUN)


@pytest.fixture(scope="module")
def tapdump():
    return common.build("arcani-tapdump", common.TAPDUMP)


def run_longrun(exe, fs, start_s, end_s, *extra, segment_s=SEGMENT_S, recipe=FIXTURE_PATH, want=0):
    args = [recipe, "--rate", fs, "--start-s", start_s, "--end-s", end_s]
    if segment_s is not None:
        args += ["--segment-s", segment_s]
    r = common.run(exe, args + list(extra), timeout=600)
    assert r.returncode == want, (args, extra, r.returncode, r.stdout + r.stderr)
    return r


@pytest.fixture(scope="module")
def dumps(tapdump, tmp_path_factory):
    """{fs: interleaved float64 output of frames [0, 8 s + 1 frame)} by --output-only."""
    out = {}
    for fs in SAMPLE_RATES:
        d = tmp_path_factory.mktemp(f"longrun-dump-{fs}")
        frames = s2s(SPAN_S, fs) + 1
        r = common.run(tapdump, [FIXTURE_PATH, fs, d, "--output-only", frames], timeout=600)
        assert r.returncode == 0, r.stdout + r.stderr
        data = np.fromfile(d / "out.f64", dtype="<f8")
        assert data.size == 2 * frames, data.size
        gc.unlink(d / "out.f64")
        out[fs] = data
    return out


def expected_segments(data, fs, start, end, seg):
    """The segment tuples the contract gives for frames [start, end) of an output starting at frame 0."""
    out = []
    k = start // seg
    while k * seg < end:
        a, b = max(k * seg, start), min((k + 1) * seg, end)
        part = data[2 * a:2 * b]
        out.append((k, a, b - a, f64_sha(part), pcm24_sha(part)))
        k += 1
    return out


# ------------------------------------------------------------ shards and continuous


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_continuous_render_equals_two_seeked_shards(longrun, fs):
    seg = s2s(SEGMENT_S, fs)
    cont = parse(run_longrun(longrun, fs, 0, SPAN_S, "--no-seek").stdout)
    first = parse(run_longrun(longrun, fs, 0, SPAN_S // 2).stdout)
    second = parse(run_longrun(longrun, fs, SPAN_S // 2, SPAN_S).stdout)
    assert cont["summary"][5] == "no" and first["summary"][5] == "yes" and second["summary"][5] == "yes"
    assert len(cont["segments"]) == SPAN_S // SEGMENT_S
    assert first["segments"] + second["segments"] == cont["segments"]
    assert [s[0] for s in cont["segments"]] == list(range(SPAN_S // SEGMENT_S))
    assert all(s[2] == seg and s[1] == s[0] * seg for s in cont["segments"])
    assert cont["range"][:2] == (0, s2s(SPAN_S, fs))
    assert first["range"][:2] == (0, s2s(SPAN_S // 2, fs))
    assert second["range"][:2] == (s2s(SPAN_S // 2, fs), s2s(SPAN_S // 2, fs))
    for p in (cont, first, second):
        assert int(p["summary"][1]) == fs
        assert float(p["summary"][3]) >= 0.0 and float(p["summary"][4]) > 0.0


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_hashes_equal_hashlib_over_the_tap_dump_output(longrun, dumps, fs):
    data = dumps[fs]
    seg = s2s(SEGMENT_S, fs)
    end = s2s(SPAN_S, fs)
    cont = parse(run_longrun(longrun, fs, 0, SPAN_S, "--no-seek").stdout)
    assert cont["segments"] == expected_segments(data, fs, 0, end, seg)
    whole = data[:2 * end]
    assert cont["range"] == (0, end, f64_sha(whole), pcm24_sha(whole))
    second = parse(run_longrun(longrun, fs, SPAN_S // 2, SPAN_S).stdout)
    half = s2s(SPAN_S // 2, fs)
    assert second["range"] == (half, end - half, f64_sha(data[2 * half:2 * end]), pcm24_sha(data[2 * half:2 * end]))
    # The default segment (3600 s) is longer than the range: one segment, cut to it.
    one = parse(run_longrun(longrun, fs, 0, SPAN_S, segment_s=None).stdout)
    assert one["segments"] == [(0, 0, end, f64_sha(whole), pcm24_sha(whole))]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_must_fail_a_doctored_sample_or_a_frame_off_changes_the_hashes(longrun, dumps, fs):
    data = dumps[fs].copy()
    seg = s2s(SEGMENT_S, fs)
    shard = parse(run_longrun(longrun, fs, 0, SPAN_S // 2).stdout)
    good = expected_segments(data, fs, 0, s2s(SPAN_S // 2, fs), seg)
    assert shard["segments"] == good
    # One sample changed by one unit in the last place.
    doctored = data.copy()
    doctored[2 * seg + 7] = np.nextafter(doctored[2 * seg + 7], np.inf)
    bad = expected_segments(doctored, fs, 0, s2s(SPAN_S // 2, fs), seg)
    assert bad[0] == shard["segments"][0]
    assert bad[1][3] != shard["segments"][1][3]
    # The output one frame late (a shard seeked one frame off).
    late = expected_segments(data[2:], fs, 0, s2s(SPAN_S // 2, fs), seg)
    assert all(a[3] != b[3] and a[4] != b[4] for a, b in zip(late, shard["segments"]))


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_mid_session_shard_equals_the_window_dump(longrun, tapdump, tmp_path, fs):
    start = s2s(MID_S, fs)
    seg = s2s(SEGMENT_S, fs)
    assert start % seg == 0
    p = parse(run_longrun(longrun, fs, MID_S, MID_S + SEGMENT_S).stdout)
    window = common.tapdump_window(tapdump, FIXTURE_PATH, fs, start, seg, tmp_path / "w")
    assert p["segments"] == [(start // seg, start, seg, f64_sha(window), pcm24_sha(window))]
    assert p["range"] == (start, seg, f64_sha(window), pcm24_sha(window))
    assert p["summary"][5] == "yes"
    # Must fail: the window one frame off.
    off = common.tapdump_window(tapdump, FIXTURE_PATH, fs, start + 1, seg, tmp_path / "off")
    assert f64_sha(off) != p["range"][2] and pcm24_sha(off) != p["range"][3]


def test_last_segment_ends_at_the_session_end(longrun, tapdump, tmp_path):
    fs = SAMPLE_RATES[0]
    n = int(DRIFT["frames"][str(fs)]["end_frame"])
    seg = s2s(SEGMENT_S, fs)
    end_s = float(DRIFT["shard_bounds_s"][-1])
    p = parse(run_longrun(longrun, fs, end_s - SEGMENT_S, end_s).stdout)
    window = common.tapdump_window(tapdump, FIXTURE_PATH, fs, n - seg, seg, tmp_path / "w")
    assert p["segments"] == [((n - seg) // seg, n - seg, seg, f64_sha(window), pcm24_sha(window))]


# ------------------------------------------------------------ manifest


def recipe_hash(path):
    r = subprocess.run([sys.executable, str(REPO_ROOT / "tools" / "recipe_hash.py"), str(path)], capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout.split()[0]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_manifest_records_the_run(longrun, tmp_path, fs):
    manifest = tmp_path / f"manifest-{fs}.json"
    r = run_longrun(longrun, fs, 0, SPAN_S // 2, "--platform", "test-platform", "--job", "long-test-1",
                    "--manifest", manifest)
    p = parse(r.stdout)
    m = json.loads(manifest.read_text(encoding="utf-8"))
    assert set(m) == MANIFEST_KEYS, sorted(m)
    version = common.run(common.build("arcani-render", common.RENDER), ["--version"])
    assert version.returncode == 0
    assert m["tool"] == "arcani-longrun"
    assert m["platform"] == "test-platform" and m["job"] == "long-test-1"
    assert m["recipe"] == FIXTURE
    assert m["recipe_hash"] == recipe_hash(FIXTURE_PATH)
    assert m["engine_version"] == version.stdout.strip()
    assert m["rate"] == fs and m["seek"] is True
    assert m["start_frame"] == 0 and m["end_frame"] == s2s(SPAN_S // 2, fs)
    assert m["segment_frames"] == s2s(SEGMENT_S, fs)
    assert [(s["index"], s["start_frame"], s["frames"], s["f64_sha256"], s["pcm24_sha256"])
            for s in m["segments"]] == p["segments"]
    assert (m["range"]["start_frame"], m["range"]["frames"], m["range"]["f64_sha256"],
            m["range"]["pcm24_sha256"]) == p["range"]
    assert isinstance(m["seconds"], (int, float)) and m["seconds"] >= 0
    assert isinstance(m["times_real_time"], (int, float)) and m["times_real_time"] > 0
    cont = tmp_path / "cont.json"
    run_longrun(longrun, fs, 0, SPAN_S // 2, "--no-seek", "--manifest", cont)
    assert json.loads(cont.read_text(encoding="utf-8"))["seek"] is False


# ------------------------------------------------------------ usage and rejection


USAGE_CASES = {
    "start equals end": (["--start-s", 4, "--end-s", 4], 2),
    "start after end": (["--start-s", 6, "--end-s", 4], 2),
    "end past the session": (["--start-s", 0, "--end-s", "28800.5"], 2),
    "start not on a segment": (["--start-s", 1, "--end-s", 4], 2),
    "no-seek from a later start": (["--start-s", 2, "--end-s", 4, "--no-seek"], 2),
    "unknown option": (["--start-s", 0, "--end-s", 4, "--frames", 10], 2),
    "missing end": (["--start-s", 0], 2),
}


@pytest.mark.parametrize("case", sorted(USAGE_CASES))
def test_usage_errors_exit_2(longrun, case):
    extra, want = USAGE_CASES[case]
    fs = SAMPLE_RATES[0]
    args = [FIXTURE_PATH, "--rate", fs, "--segment-s", SEGMENT_S] + extra
    r = common.run(longrun, args, timeout=120)
    assert r.returncode == want, (case, r.returncode, r.stdout + r.stderr)
    assert "usage" in r.stderr, (case, r.stderr)
    assert not SEGMENT_RE.search(r.stdout), (case, r.stdout)


def test_unsupported_rate_and_no_arguments_exit_2(longrun):
    r = common.run(longrun, [FIXTURE_PATH, "--rate", 22050, "--start-s", 0, "--end-s", 4], timeout=120)
    assert r.returncode == 2 and "usage" in r.stderr, r.stdout + r.stderr
    r = common.run(longrun, [], timeout=120)
    assert r.returncode == 2 and "usage" in r.stderr, r.stdout + r.stderr


def test_rejected_recipe_exits_1(longrun):
    path = common.FIXTURES_VALID / "gamma-cycle-carrier-rule.json"
    assert path.is_file()
    r = common.run(longrun, [path, "--rate", SAMPLE_RATES[0], "--start-s", 0, "--end-s", 1], timeout=120)
    assert r.returncode == 1, r.stdout + r.stderr
    assert any(line.startswith("rejected: ") for line in r.stderr.splitlines()), r.stderr
