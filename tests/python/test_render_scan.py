"""Render scans: clicks, dropouts, NaN and infinite values (Story 5.2).

docs/signal-spec.md, Render scans, and its vectors (tests/data/
signal_spec_vectors.json, keys `scan_constants`, `scan_rates`,
`scan_exempt`). Rows `click-level`, `click-highpass`, `dropout-length`, and
`invalid-samples` are read through the assertion call `assertions.row`; no
threshold is written here as a literal.

Contract with the tools (tests/assertions/, NumPy and the standard library
only; `scan` may also import reference/):

- `assertions.clicks` gains `CHUNK_S = 20.0`, `exclude_frames(fs)` =
  round(EXCLUDE_S * fs), `chunk_frames(fs, frames)` =
  min(round(CHUNK_S * fs), frames), and `click_chunks(n, length, k)` (moved
  from test_loop_render.py). highpass, peak_dbfs, and check are unchanged.
- `assertions.dropouts`: ROW "dropout-length"; `limit_frames(fs)` = the
  seconds-to-samples rule on row value / 1000.0 (44 and 48);
  `zero_runs(x, exempt=None, first=0)` the maximal runs of non-exempt zeros
  (x == 0.0, so -0.0 counts and a subnormal does not) as (first + start,
  length); `check(name, x, fs, exempt=None, first=0)` the Story 1.4 shape
  plus `limit_frames`, `longest`, `failing`; a run of N passes, N + 1 fails,
  note "zero run at frame S, L samples".
- `assertions.invalid`: ROW "invalid-samples"; `check(name, x, first=0)` on
  interleaved stereo: measured the count of NaN or infinite samples, note
  "<value> at frame F, <channel>" (value nan, inf, -inf; channel left or
  right) and keys `frame`, `channel` of the first one, None on a pass.
- `assertions.scan`: `STREAMS` (equals scan_constants.streams), `TAP_FILES`,
  `exempt(recipe, fs, start, count)` (bool, shape (count, 2)),
  `exempt_intervals(recipe, fs, start, count)` ([left, right] lists of
  merged (s, e)), `scan_render(name, fs, output, taps=None, recipe=None,
  first=0, exempt=None)` (report with invalid, clicks, dropouts, failures),
  and `StreamScanner(name, fs, frames, recipe=None, first=0)` with
  `.feed(samples)` and `.finish()`, whose report equals scan_render on the
  same output; feeding past `frames` or finishing early raises ValueError.
  A render with an invalid sample reports clicks and dropouts as "not
  checked" with note "not checked: invalid samples"; a render of 2 * k
  frames or fewer (100 ms or shorter) reports clicks "nothing to check" and
  passes them, while dropouts and invalid samples are still checked.
- `tools/scan_stream.py --recipe RECIPE --rate FS [--frames F] [--name NAME]
  -- COMMAND ...`: scans COMMAND's binary64 stdout; prints `scan: NAME at FS
  Hz: pass ...` and exits 0, or exits 1 with `scan: FAIL ...` lines.

Contract with the test-only C++ tools (shared header tests/scan/finite.hpp):

- `arcani-tapdump RECIPE RATE - --stream [FRAMES] [--doctor-nonfinite STREAM
  FRAME]`: the output on stdout as binary64 (the bytes of out.f64 of
  `--output-only FRAMES`), stderr `arcani-tapdump: frames N total T`, exit 0;
  on the first invalid sample in the output or any tap, the stderr line
  `arcani-tapdump: invalid sample: stream=NAME frame=F channel=left|right
  value=nan|inf|-inf`, exit 4, and that call's output (65536 frames per
  call) is not written. An unknown STREAM, or the doctor option outside
  --stream, or an OUT_DIR other than `-` with --stream, exits 2.
- `arcani-longrun ... --finite-check [--pipe-out] [--doctor-nonfinite STREAM
  FRAME]`: hashes unchanged; --pipe-out writes the binary64 output to stdout
  and the text lines to stderr; the doctor exits 4 with its `invalid
  sample:` line and writes no manifest; the doctor without --finite-check
  exits 2.

Tiers: `--scan-tier fast|full` (tests/python/conftest.py, default fast). The
calibration, vector, must-fail, and C++ tests run at both tiers. The fast
sweep (every compile-accepted recipe under recipes/, recursively, both rates,
F = min(N, seconds_to_samples(60.05, fs)) frames via `--window 0 F`, output
and all eleven taps, each file deleted once read) runs at fast and skips at
full. The full sweep (every recipe but drift_constants.fixture_8h, full
length, both rates, `--stream` piped into StreamScanner) runs only at full.
The full job `scan-full-windows-x64` runs only the full sweep (`-k
test_full_sweep`): the other tests already run in every pytest job.

Every doctored signal is doctored here in the harness, never in engine/. The
binary tests skip only when cmake is not on PATH, or when Windows
application control blocks a binary.
"""

import copy
import dataclasses
import importlib
import json
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

import gain_common as gc
import preview_common as common
from assertions import row as table_row
from assertions import used_ids
from assertions.tables import load_tables

REPO_ROOT = common.REPO_ROOT
RECIPES = REPO_ROOT / "recipes"
FIXTURES_VALID = common.FIXTURES_VALID
SCAN_STREAM = REPO_ROOT / "tools" / "scan_stream.py"
LONGRUN = REPO_ROOT / "build" / common.PRESET / "tests" / "longrun" / f"arcani-longrun{common.EXE}"
VECTORS = json.loads(common.VECTORS.read_text(encoding="utf-8"))
SAMPLE_RATES = [int(v) for v in load_tables()["sample-rates"].values]
DRIFT = VECTORS["drift_constants"]
FIXTURE_8H = DRIFT["fixture_8h"]

STEP = 0.01  # the calibrated step of tests/python/test_click_tool.py
STARTERS = ("starter-focus-layers.json", "starter-learn-layers.json", "starter-relax-layers.json",
            "starter-sleep-layers.json")
REAL_STARTERS = ("focus.json", "learn.json", "relax.json", "sleep.json")  # recipes/, required by name (Story 6.7)
ON_OFF_FIXTURES = ("theta-smoothed-on-off-1hz.json", "theta-smoothed-on-off-6hz.json",
                   "theta-cycle-smoothed-on-off.json", "swell-smoothed-on-off-180deg-100pct.json")
FADE_FIXTURE = "gain-master-fade.json"
SHORT_FIXTURE = "stub-chain-1s-beat-6.json"  # 1 s, theta reference and binaural layer, sounding in both ears
STREAM_FIXTURE = "bursts-40hz.json"  # 5 s: several 65536-frame calls
CALL_FRAMES = 65536  # frames per arc_render call of the streamed tap dump
PIPE_READ_FRAMES = 65536
EARS = ("left", "right")


# ------------------------------------------------------------ modules


def tool(name):
    return importlib.import_module(f"assertions.{name}")


def clicks():
    return tool("clicks")


def dropouts():
    return tool("dropouts")


def invalid():
    return tool("invalid")


def scan():
    return tool("scan")


def seconds_to_samples(t, fs):
    return gc.seconds_to_samples(float(t), fs)


def scan_tier(config):
    """The --scan-tier option (tests/python/conftest.py); a missing option raises ValueError."""
    tier = config.getoption("--scan-tier")
    assert tier in ("fast", "full"), tier
    return tier


# ------------------------------------------------------------ rows and vectors


def level_row():
    r = table_row("click-level")
    assert r.unit == "dBFS", r
    return r


def dropout_row():
    r = table_row("dropout-length")
    assert r.kind == "thresholds" and r.unit == "ms", r
    return r


def invalid_row():
    r = table_row("invalid-samples")
    assert r.kind == "thresholds", r
    return r


def scan_constants():
    assert "scan_constants" in VECTORS, "the vectors file has no scan_constants (Story 5.2)"
    return VECTORS["scan_constants"]


def rate_vector(fs):
    found = [r for r in VECTORS["scan_rates"] if r["fs"] == fs]
    assert len(found) == 1, fs
    return found[0]


def limit(fs):
    """N_drop from the row, harness copy of the Render scans, Dropouts rule."""
    return seconds_to_samples(dropout_row().value / 1000.0, fs)


def exclusion(fs):
    return seconds_to_samples(float(scan_constants()["exclude_s"]), fs)


# ------------------------------------------------------------ synthesis


def stereo(left, right):
    out = np.empty(2 * left.size, dtype=np.float64)
    out[0::2] = left
    out[1::2] = right
    return out


def channel(x, c):
    return np.ascontiguousarray(np.asarray(x)[c::2])


def sines(fs, frames, amplitude=0.5):
    """A 450 Hz sine left and a 460 Hz sine right, interleaved; no exact zero past frame 0."""
    n = np.arange(frames, dtype=np.float64) + 0.25
    left = amplitude * np.sin(2.0 * np.pi * 450.0 * n / fs)
    right = amplitude * np.sin(2.0 * np.pi * 460.0 * n / fs)
    return stereo(left, right)


def smooth_am_stereo(fs, seconds):
    """test_click_tool's smooth AM tone (450 Hz carrier, 6 Hz sine envelope, 100 percent depth) in both ears."""
    t = np.arange(int(round(seconds * fs)), dtype=np.float64) / fs
    x = (0.5 + 0.5 * np.cos(2.0 * np.pi * 6.0 * t)) * np.sin(2.0 * np.pi * 450.0 * t)
    return stereo(x, x.copy())


def set_run(x, c, start, length, value=0.0):
    x = x.copy()
    x[2 * start + c:2 * (start + length) + c:2] = value
    return x


def add_step(x, c, frame, size=STEP):
    x = x.copy()
    x[2 * frame + c::2] += size
    return x


def report_without_name(r):
    out = dict(r)
    out.pop("name", None)
    return out


def failure_lines(report, *needles):
    return [f for f in report["failures"] if all(n in f for n in needles)]


# ------------------------------------------------------------ rows


def test_dropout_and_invalid_rows_are_no_longer_pending():
    rows = load_tables()
    for row_id in (scan_constants()["rows"]["dropout"], scan_constants()["rows"]["invalid"]):
        assert rows[row_id].pending == "", (row_id, rows[row_id].pending)


def test_scan_constants_name_the_four_rows_and_the_tool_constants():
    c = scan_constants()
    assert c["rows"] == {"click_level": clicks().LEVEL_ROW, "click_highpass": clicks().HIGHPASS_ROW,
                         "dropout": dropouts().ROW, "invalid": invalid().ROW}
    assert float(c["exclude_s"]) == clicks().EXCLUDE_S
    assert float(c["chunk_s"]) == clicks().CHUNK_S
    assert float(c["dropout_ms"]) == dropout_row().value
    assert invalid_row().value == 0


def test_streams_equal_the_vectors_and_name_every_tap_file():
    mod = scan()
    assert tuple(mod.STREAMS) == tuple(scan_constants()["streams"])
    assert tuple(mod.STREAMS) == gc.TAP_KEYS
    assert dict(mod.TAP_FILES) == gc.TAP_FILES


# ------------------------------------------------------------ vectors: rates


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_dropout_limit_equals_the_vectors_and_reads_the_row(fs):
    mod = dropouts()
    v = rate_vector(fs)
    n = mod.limit_frames(fs)
    assert "dropout-length" in used_ids()
    assert n == int(v["dropout_frames"]) == limit(fs)
    assert int(v["over_frames"]) == n + 1
    assert f"{n * 1000.0 / fs:.3f}" == v["dropout_ms"]
    assert f"{(n + 1) * 1000.0 / fs:.3f}" == v["over_ms"]


def test_dropout_limit_reads_the_row_on_every_call(monkeypatch):
    import assertions
    mod = dropouts()
    dropout_row()  # loads the table
    rows = dict(assertions._table())
    doubled = dataclasses.replace(rows["dropout-length"], values=(2 * rows["dropout-length"].value,),
                                  value_text="doubled")
    rows["dropout-length"] = doubled
    monkeypatch.setattr(assertions, "_rows", rows)
    for fs in SAMPLE_RATES:
        assert mod.limit_frames(fs) == seconds_to_samples(doubled.value / 1000.0, fs)


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_click_chunk_constants_equal_the_vectors(fs):
    mod = clicks()
    v = rate_vector(fs)
    k = mod.exclude_frames(fs)
    assert k == int(v["exclude_frames"]) == exclusion(fs)
    big = 10 * int(v["chunk_frames"])
    length = mod.chunk_frames(fs, big)
    assert length == int(v["chunk_frames"]) == seconds_to_samples(mod.CHUNK_S, fs)
    assert length - 2 * k == int(v["chunk_step"])
    assert mod.chunk_frames(fs, 1000) == 1000
    assert mod.chunk_frames(fs, length) == length
    fast = seconds_to_samples(float(scan_constants()["fast_s"]), fs)
    assert fast == int(v["fast_frames"])
    # The last 50 ms exclusion falls after 60 s, so every sample from 50 ms to 60 s is checked.
    assert fast - k >= seconds_to_samples(60.0, fs)


def test_click_chunks_cover_every_checked_sample():
    mod = clicks()
    for n, length, k in ((1000, 100, 5), (52_920_000, 882_000, 2205), (57_600_000, 960_000, 2400), (1000, 1000, 5),
                         (2_648_205, 882_000, 2205), (2_882_400, 960_000, 2400)):
        starts = mod.click_chunks(n, length, k)
        covered_to = k
        for s in starts:
            assert s + k <= covered_to, (n, s)
            covered_to = max(covered_to, s + length - k)
        assert covered_to == n - k and starts[-1] + length == n, (n, length, k)


# ------------------------------------------------------------ vectors: exempt frames


def exempt_recipe(fixture, theta_depth):
    recipe = json.loads((FIXTURES_VALID / fixture).read_text(encoding="utf-8"))
    if theta_depth != "as written":
        recipe["theta_reference"]["am_depth_percent"] = int(theta_depth)
    return recipe


def exempt_rows():
    rows = VECTORS["scan_exempt"]
    cases = {(c["fixture"], c["theta_depth"]) for c in scan_constants()["exempt_cases"]}
    assert {(r["fixture"], r["theta_depth"]) for r in rows} == cases
    return rows


def exempt_case_ids():
    return sorted({(c["fixture"], c["theta_depth"], fs) for c in VECTORS["scan_constants"]["exempt_cases"]
                   for fs in SAMPLE_RATES})


def vector_intervals(fixture, theta_depth, fs):
    out = {}
    for r in exempt_rows():
        if r["fixture"] == fixture and r["theta_depth"] == theta_depth and r["fs"] == fs:
            ivs = [(int(a), int(b)) for a, b in r["intervals"]]
            assert len(ivs) == r["interval_count"], r
            assert sum(b - a for a, b in ivs) == int(r["exempt_frames"]), r
            out[r["ear"]] = (int(r["end_frame"]), ivs)
    assert set(out) == set(EARS), (fixture, theta_depth, fs)
    assert out["left"][0] == out["right"][0]
    return out["left"][0], [out[e][1] for e in EARS]


@pytest.mark.parametrize("fixture, theta_depth, fs", exempt_case_ids())
def test_exempt_intervals_equal_every_scan_exempt_vector(fixture, theta_depth, fs):
    n, want = vector_intervals(fixture, theta_depth, fs)
    got = scan().exempt_intervals(exempt_recipe(fixture, theta_depth), fs, 0, n)
    assert len(got) == 2
    assert [[(int(s), int(e)) for s, e in ear] for ear in got] == want


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_the_8h_fixture_has_no_exempt_frame(fs):
    assert FIXTURE_8H in {c["fixture"] for c in scan_constants()["exempt_cases"]}
    n = int(DRIFT["frames"][str(fs)]["end_frame"])
    recipe = exempt_recipe(FIXTURE_8H, "as written")
    assert scan().exempt_intervals(recipe, fs, 0, n) == [[], []]
    for start in (0, n // 2, n - 4096):
        assert not scan().exempt(recipe, fs, start, 4096).any(), start


def membership(intervals, start, count):
    m = np.zeros(count, dtype=bool)
    for a, b in intervals:
        lo, hi = max(a, start), min(b, start + count)
        if lo < hi:
            m[lo - start:hi - start] = True
    return m


@pytest.mark.parametrize("fixture, theta_depth, fs", [c for c in exempt_case_ids() if c[0] != FIXTURE_8H])
def test_exempt_agrees_with_exempt_intervals_on_windows(fixture, theta_depth, fs):
    n, want = vector_intervals(fixture, theta_depth, fs)
    recipe = exempt_recipe(fixture, theta_depth)
    edges = [0, n - 1]
    for ivs in want:
        if ivs:
            edges += [ivs[0][0], ivs[0][1], ivs[-1][0], ivs[-1][1]]
    count = 3000
    for edge in sorted(set(edges)):
        start = min(max(edge - count // 2, 0), max(n - count, 0))
        frames = min(count, n - start)
        got = scan().exempt(recipe, fs, start, frames)
        assert got.shape == (frames, 2) and got.dtype == np.bool_, (got.shape, got.dtype)
        for c in (0, 1):
            assert np.array_equal(got[:, c], membership(want[c], start, frames)), (fixture, fs, start, EARS[c])
        sub = scan().exempt_intervals(recipe, fs, start, frames)
        for c in (0, 1):
            assert np.array_equal(membership([(int(a), int(b)) for a, b in sub[c]], start, frames),
                                  membership(want[c], start, frames)), (fixture, fs, start, EARS[c])


# Master gain schedules on harness copies of gain-master-fade.json for the three
# exempt branches no fixture has: a hold at 0 before a delayed ramp, a ramp from
# 0 to 0, and the hold at 0 between a fade to 0 and a later ramp up from 0.
MASTER_ZERO_CASES = {
    "hold before a delayed ramp": {"initial": 0, "ramps": [{"start_s": 60, "duration_s": 10, "to": 1}]},
    "ramp from 0 to 0": {"initial": 0, "ramps": [{"start_s": 0, "duration_s": 30, "to": 0},
                                                 {"start_s": 30, "duration_s": 10, "to": 1}]},
    "hold between fade and ramp up": {"initial": 1, "ramps": [{"start_s": 120, "duration_s": 60, "to": 0},
                                                              {"start_s": 240, "duration_s": 30, "to": 1}]},
}


def master_zero_recipe(case):
    recipe = exempt_recipe(FADE_FIXTURE, "as written")
    recipe["master"]["gain"] = copy.deepcopy(MASTER_ZERO_CASES[case])
    assert common.generator().gain_compile_error(recipe) is None, case
    return recipe


def master_zero_frames(recipe, fs):
    n = seconds_to_samples(recipe["length_s"], fs)
    want = [(int(a), int(b)) for a, b in common.generator().gain_zero_frames(recipe["master"]["gain"], n, fs)]
    assert want, recipe["master"]["gain"]
    return n, want


@pytest.mark.parametrize("fs", SAMPLE_RATES)
@pytest.mark.parametrize("case", sorted(MASTER_ZERO_CASES))
def test_master_gain_zero_branches_equal_gain_zero_frames(case, fs):
    recipe = master_zero_recipe(case)
    n, want = master_zero_frames(recipe, fs)
    got = scan().exempt_intervals(recipe, fs, 0, n)
    assert [[(int(a), int(b)) for a, b in ear] for ear in got] == [want, want], (case, fs)


@pytest.mark.parametrize("fs", SAMPLE_RATES)
@pytest.mark.parametrize("case", sorted(MASTER_ZERO_CASES))
def test_zeros_just_past_an_exempt_stretch_fail_at_n_plus_1(case, fs):
    recipe = master_zero_recipe(case)
    _, want = master_zero_frames(recipe, fs)
    n = limit(fs)
    for a, e in want:
        start = max(a, e - 2000)
        x = sines(fs, 4000)   # 4000 frames is under 100 ms at both rates: only dropouts are checked
        x = set_run(set_run(x, 0, 0, e - start), 1, 0, e - start)   # zeros inside the exempt stretch
        ok = scan().scan_render("past exempt", fs, set_run(set_run(x, 0, e - start, n), 1, e - start, n),
                                recipe=recipe, first=start)
        assert ok["result"] == "pass", (case, fs, e, ok["failures"])
        bad = scan().scan_render("past exempt", fs,
                                 set_run(set_run(x, 0, e - start, n + 1), 1, e - start, n + 1),
                                 recipe=recipe, first=start)
        for c in (0, 1):
            assert bad["dropouts"][c]["failing"] == [(e, n + 1)], (case, fs, e, EARS[c], bad["dropouts"][c])


# ------------------------------------------------------------ calibration: dropouts


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_a_zero_run_of_n_passes_and_n_plus_1_fails(fs):
    mod = dropouts()
    n = limit(fs)
    x = channel(sines(fs, fs), 0)
    at = fs // 2
    ok = mod.check("run of N", set_run(stereo(x, x), 0, at, n)[0::2], fs)
    assert ok["result"] == "pass" and ok["note"] == "", ok
    assert ok["row"] == "dropout-length" and ok["unit"] == "ms"
    assert ok["threshold"] == dropout_row().value
    assert ok["limit_frames"] == n and ok["longest"] == (at, n) and ok["failing"] == []
    assert ok["measured"] == n * 1000.0 / fs
    y = x.copy()
    y[at:at + n + 1] = 0.0
    bad = mod.check("run of N + 1", y, fs)
    assert bad["result"] == "fail", bad
    assert bad["failing"] == [(at, n + 1)] and bad["longest"] == (at, n + 1)
    assert bad["note"] == f"zero run at frame {at}, {n + 1} samples", bad["note"]
    assert bad["measured"] == (n + 1) * 1000.0 / fs
    # first offsets every frame.
    moved = mod.check("moved", y, fs, first=1000)
    assert moved["failing"] == [(1000 + at, n + 1)]
    assert moved["note"] == f"zero run at frame {1000 + at}, {n + 1} samples"


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_no_zero_run_measures_zero(fs):
    r = dropouts().check("clean", channel(sines(fs, fs), 1), fs)
    assert r["result"] == "pass" and r["measured"] == 0.0 and r["longest"] is None and r["failing"] == []


def test_negative_zero_counts_and_a_subnormal_does_not():
    mod = dropouts()
    fs = SAMPLE_RATES[0]
    n = limit(fs)
    x = channel(sines(fs, fs), 0)
    y = x.copy()
    y[100:100 + n + 1] = -0.0
    assert mod.check("negative zeros", y, fs)["result"] == "fail"
    y = x.copy()
    y[100:100 + n + 1:2] = -0.0
    y[101:100 + n + 1:2] = 0.0
    assert mod.zero_runs(y) == [(100, n + 1)]
    tiny = np.nextafter(0.0, 1.0)  # the smallest subnormal
    assert tiny != 0.0
    y = x.copy()
    y[100:100 + n + 1] = tiny
    r = mod.check("subnormals", y, fs)
    assert r["result"] == "pass" and r["longest"] is None, r
    # One subnormal splits a run in two.
    y = x.copy()
    y[100:100 + 2 * n] = 0.0
    y[100 + n] = -tiny
    assert mod.zero_runs(y) == [(100, n), (101 + n, n - 1)]
    assert mod.check("split", y, fs)["result"] == "pass"


def test_zero_runs_are_maximal_and_in_order():
    mod = dropouts()
    x = np.ones(50)
    x[0:3] = 0.0
    x[10] = 0.0
    x[47:] = 0.0
    assert mod.zero_runs(x) == [(0, 3), (10, 1), (47, 3)]
    assert mod.zero_runs(x, first=5) == [(5, 3), (15, 1), (52, 3)]
    assert mod.zero_runs(np.ones(10)) == []
    assert mod.zero_runs(np.zeros(10)) == [(0, 10)]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_exempt_frames_break_runs(fs):
    mod = dropouts()
    n = limit(fs)
    x = channel(sines(fs, fs), 0)
    exempt = np.zeros(x.size, dtype=bool)
    exempt[1000:2000] = True
    # A run that starts inside the exempt stretch counts only its frames past it.
    y = x.copy()
    y[1500:2000 + n] = 0.0
    r = mod.check("ends N past", y, fs, exempt=exempt)
    assert r["result"] == "pass" and r["longest"] == (2000, n), r
    y = x.copy()
    y[1500:2000 + n + 1] = 0.0
    r = mod.check("ends N + 1 past", y, fs, exempt=exempt)
    assert r["result"] == "fail" and r["failing"] == [(2000, n + 1)], r
    assert mod.zero_runs(y, exempt=exempt) == [(2000, n + 1)]
    # The same zeros with no exempt frame are one long run.
    assert mod.zero_runs(y) == [(1500, 500 + n + 1)]
    # A run that ends inside an exempt stretch counts only its frames before it.
    y = x.copy()
    y[1000 - n - 1:1500] = 0.0
    assert mod.check("before", y, fs, exempt=exempt)["failing"] == [(1000 - n - 1, n + 1)]
    y = x.copy()
    y[1000 - n:1500] = 0.0
    assert mod.check("before N", y, fs, exempt=exempt)["result"] == "pass"
    # One exempt frame inside a run splits it.
    y = x.copy()
    y[5000:5000 + 2 * n] = 0.0
    e = np.zeros(x.size, dtype=bool)
    e[5000 + n] = True
    assert mod.zero_runs(y, exempt=e) == [(5000, n), (5001 + n, n - 1)]
    assert mod.check("split", y, fs, exempt=e)["result"] == "pass"
    assert mod.check("not split", y, fs)["result"] == "fail"


# ------------------------------------------------------------ calibration: invalid samples


def test_invalid_check_names_the_first_invalid_sample():
    mod = invalid()
    fs = SAMPLE_RATES[0]
    x = sines(fs, 1000)
    ok = mod.check("clean", x)
    assert ok["result"] == "pass" and ok["measured"] == 0 and ok["note"] == "", ok
    assert ok["row"] == "invalid-samples" and ok["threshold"] == invalid_row().value
    assert ok["unit"] == invalid_row().unit
    assert ok["frame"] is None and ok["channel"] is None
    for value, text, c in ((math.nan, "nan", 0), (math.inf, "inf", 1), (-math.inf, "-inf", 0)):
        y = x.copy()
        y[2 * 9 + c] = value
        r = mod.check("bad", y)
        assert r["result"] == "fail" and r["measured"] == 1, r
        assert r["frame"] == 9 and r["channel"] == EARS[c], r
        assert r["note"] == f"{text} at frame 9, {EARS[c]}", r["note"]
        moved = mod.check("bad", y, first=100)
        assert moved["frame"] == 109 and moved["note"] == f"{text} at frame 109, {EARS[c]}"
    y = x.copy()
    y[2 * 50 + 1] = math.inf
    y[2 * 20] = math.nan
    y[2 * 20 + 1] = math.nan
    r = mod.check("three", y)
    assert r["measured"] == 3 and r["frame"] == 20 and r["channel"] == "left", r


# ------------------------------------------------------------ calibration: the scan


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_scan_of_a_clean_signal_passes(fs):
    x = smooth_am_stereo(fs, 3.0)
    r = scan().scan_render("clean", fs, x)
    assert r["result"] == "pass" and r["failures"] == [], r
    assert r["name"] == "clean" and r["fs"] == fs and r["first"] == 0 and r["frames"] == x.size // 2
    assert len(r["invalid"]) == 1 and r["invalid"][0]["result"] == "pass"
    assert len(r["clicks"]) == 2 and len(r["dropouts"]) == 2
    for c in (0, 1):
        k = r["clicks"][c]
        assert k["row"] == "click-level" and k["threshold"] == level_row().value and k["unit"] == "dBFS"
        assert k["result"] == "pass" and k["measured"] < level_row().value, k
        assert r["dropouts"][c]["result"] == "pass" and r["dropouts"][c]["row"] == "dropout-length"


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_the_calibrated_step_fails_clicks_and_names_channel_and_frame(fs):
    at = 2 * fs + 123
    x = add_step(smooth_am_stereo(fs, 4.0), 1, at)
    r = scan().scan_render("step", fs, x)
    assert r["result"] == "fail", r
    assert r["clicks"][0]["result"] == "pass", r["clicks"][0]
    k = r["clicks"][1]
    assert k["result"] == "fail" and k["measured"] >= level_row().value, k
    assert abs(k["frame"] - at) <= 2, (k["frame"], at)
    lines = failure_lines(r, "step", f"{fs} Hz", "click", "right", f"frame {k['frame']}")
    assert len(lines) == 1 and len(r["failures"]) == 1, r["failures"]
    assert r["dropouts"][0]["result"] == "pass" and r["dropouts"][1]["result"] == "pass"


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_a_step_inside_either_exclusion_passes(fs):
    k = exclusion(fs)
    x = smooth_am_stereo(fs, 2.0)
    frames = x.size // 2
    for at in (k // 2, frames - k // 2):
        r = scan().scan_render("excluded", fs, add_step(x, 0, at))
        assert r["clicks"][0]["result"] == "pass", (at, r["clicks"][0])


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_scan_reports_a_dropout_with_channel_frame_and_length(fs):
    n = limit(fs)
    x = sines(fs, fs)
    at = fs // 3
    r = scan().scan_render("zeros", fs, set_run(x, 1, at, n + 1), first=5000)
    d = r["dropouts"][1]
    assert d["result"] == "fail" and d["failing"] == [(5000 + at, n + 1)], d
    assert r["dropouts"][0]["result"] == "pass"
    assert failure_lines(r, "zeros", f"{fs} Hz", "dropout", "right", f"frame {5000 + at}", f"{n + 1} samples")
    r = scan().scan_render("zeros", fs, set_run(x, 1, at, n))
    assert r["dropouts"][1]["result"] == "pass", r["dropouts"][1]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_scan_exempt_array_and_recipe(fs):
    n = limit(fs)
    frames = fs // 2
    zeros = np.zeros(2 * frames)
    assert scan().scan_render("silence", fs, zeros)["result"] == "fail"
    every = np.ones((frames, 2), dtype=bool)
    r = scan().scan_render("silence", fs, zeros, exempt=every)
    assert r["result"] == "pass", r["failures"]
    # A recipe with no layer is silent in both ears: every frame is exempt.
    recipe = json.loads((FIXTURES_VALID / "minimal-no-layers.json").read_text(encoding="utf-8"))
    r = scan().scan_render("no layers", fs, zeros, recipe=recipe, first=12345)
    assert r["result"] == "pass", r["failures"]
    # Left exempt only: the right ear's zeros fail.
    half = np.zeros((frames, 2), dtype=bool)
    half[:, 0] = True
    r = scan().scan_render("left exempt", fs, zeros, exempt=half)
    assert r["dropouts"][0]["result"] == "pass" and r["dropouts"][1]["result"] == "fail"
    assert r["dropouts"][1]["failing"] == [(0, frames)]
    assert frames > n + 1


@pytest.mark.parametrize("fs", SAMPLE_RATES)
@pytest.mark.parametrize("where", ["output", "tap"])
@pytest.mark.parametrize("value, text", [(math.nan, "nan"), (math.inf, "inf"), (-math.inf, "-inf")])
def test_one_invalid_sample_fails_first_and_the_rest_is_not_checked(fs, where, value, text):
    x = add_step(smooth_am_stereo(fs, 1.0), 0, fs // 2)  # a click, which must not be reported
    x = set_run(x, 1, fs // 4, limit(fs) + 5)  # a dropout, which must not be reported
    taps = {s: sines(fs, x.size // 2, amplitude=0.25) for s in scan().STREAMS[1:]}
    at = 777
    stream = "output" if where == "output" else "theta"
    if where == "output":
        x[2 * at] = value
    else:
        taps["theta"][2 * at] = value
    r = scan().scan_render("bad", fs, x, taps=taps, first=10)
    assert r["result"] == "fail", r
    assert len(r["invalid"]) == len(scan().STREAMS)
    bad = [e for e in r["invalid"] if e["result"] == "fail"]
    assert len(bad) == 1 and bad[0]["frame"] == 10 + at and bad[0]["channel"] == "left", r["invalid"]
    order = [e for e in r["invalid"]]
    assert order.index(bad[0]) == scan().STREAMS.index(stream)
    for entry in r["clicks"] + r["dropouts"]:
        assert entry["result"] == "not checked" and entry["note"] == "not checked: invalid samples", entry
    assert len(r["failures"]) == 1, r["failures"]
    assert failure_lines(r, "bad", f"{fs} Hz", "invalid sample", stream, f"frame {10 + at}", "left", text)


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_a_render_of_100_ms_or_shorter_has_nothing_to_check_for_clicks(fs):
    k = exclusion(fs)
    n = limit(fs)
    for frames in (2 * k, k, 1):
        x = add_step(smooth_am_stereo(fs, 1.0)[:2 * frames], 0, frames // 2)
        r = scan().scan_render("short", fs, x)
        for entry in r["clicks"]:
            assert entry["result"] == "pass" and entry["note"] == "nothing to check", entry
            assert entry["measured"] is None and entry["frame"] is None
        assert r["result"] == "pass", r["failures"]
    # Dropouts and invalid samples are still checked.
    x = set_run(sines(fs, 2 * k), 0, k // 2, n + 1)
    r = scan().scan_render("short zeros", fs, x)
    assert r["result"] == "fail" and r["dropouts"][0]["result"] == "fail", r
    assert r["clicks"][0]["note"] == "nothing to check"
    y = sines(fs, 2 * k)
    y[3] = math.nan
    r = scan().scan_render("short nan", fs, y)
    assert r["result"] == "fail" and r["invalid"][0]["result"] == "fail"
    # One frame more than 2 k is checked.
    r = scan().scan_render("checked", fs, smooth_am_stereo(fs, 1.0)[:2 * (2 * k + 1)])
    assert r["clicks"][0]["note"] != "nothing to check" and r["clicks"][0]["measured"] is not None


# ------------------------------------------------------------ calibration: the stream scanner


def stream_report(name, fs, x, splits, recipe=None, first=0):
    """StreamScanner fed x cut at the given frame offsets."""
    frames = x.size // 2
    s = scan().StreamScanner(name, fs, frames, recipe=recipe, first=first)
    edges = [0] + sorted(splits) + [frames]
    for a, b in zip(edges[:-1], edges[1:]):
        if b > a:
            s.feed(x[2 * a:2 * b])
    return s.finish()


def assert_same_report(name, fs, x, splits, recipe=None, first=0):
    whole = scan().scan_render(name, fs, x, recipe=recipe, first=first)
    streamed = stream_report(name, fs, x, splits, recipe=recipe, first=first)
    assert report_without_name(streamed) == report_without_name(whole), (splits, streamed, whole)
    return whole


def test_stream_scanner_one_frame_at_a_time_equals_the_whole_scan():
    fs = SAMPLE_RATES[0]
    n = limit(fs)
    k = exclusion(fs)
    x = smooth_am_stereo(fs, 0.3)
    frames = x.size // 2
    x = set_run(x, 0, 3 * k, n + 1)
    r = assert_same_report("one frame", fs, x, list(range(1, frames)))
    assert r["result"] == "fail" and r["dropouts"][0]["failing"] == [(3 * k, n + 1)]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_stream_scanner_splits_at_chunk_boundaries_equal_the_whole_scan(fs):
    mod = clicks()
    x = smooth_am_stereo(fs, 45.0)
    frames = x.size // 2
    k = mod.exclude_frames(fs)
    length = mod.chunk_frames(fs, frames)
    starts = mod.click_chunks(frames, length, k)
    assert len(starts) >= 3
    r = assert_same_report("chunks", fs, x, starts[1:] + [length - k, length])
    assert r["result"] == "pass", r["failures"]
    assert_same_report("odd", fs, x, list(range(9973, frames, 65537)))


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_a_step_on_a_click_chunk_boundary_fails_in_the_stream(fs):
    mod = clicks()
    x = smooth_am_stereo(fs, 45.0)
    frames = x.size // 2
    k = mod.exclude_frames(fs)
    length = mod.chunk_frames(fs, frames)
    s1 = mod.click_chunks(frames, length, k)[1]
    # length - k: where chunk 0's checked part ends and chunk 1's begins; s1: chunk 1's first frame.
    for at in (length - k, s1, s1 + length):
        y = add_step(x, 0, at)
        for splits in ([at], [s1, length], list(range(65536, frames, 65536))):
            r = assert_same_report("boundary step", fs, y, splits)
            assert r["clicks"][0]["result"] == "fail", (at, r["clicks"][0])
            assert abs(r["clicks"][0]["frame"] - at) <= 2, (at, r["clicks"][0])


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_a_step_in_the_last_chunk_overlap_is_listed_once(fs):
    mod = clicks()
    x = smooth_am_stereo(fs, 45.0)
    frames = x.size // 2
    k = mod.exclude_frames(fs)
    length = mod.chunk_frames(fs, frames)
    starts = mod.click_chunks(frames, length, k)
    prev, last = starts[-2], starts[-1]
    assert last == frames - length and last + k < prev + length - k, (prev, last)
    # Inside both the last chunk's checked part and the one before it.
    at = (last + k + prev + length - k) // 2
    r = scan().scan_render("overlap step", fs, add_step(x, 0, at))
    assert r["clicks"][0]["result"] == "fail", r["clicks"][0]
    lines = failure_lines(r, "overlap step", "click", "left")
    assert len(lines) == 1 and len(r["failures"]) == 1, r["failures"]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_a_zero_run_split_across_two_feeds(fs):
    n = limit(fs)
    x = sines(fs, fs)
    at = 10_000
    bad = set_run(x, 1, at, n + 1)
    for split in (at + 1, at + n // 2, at + n):
        r = assert_same_report("split run", fs, bad, [split], first=7)
        assert r["dropouts"][1]["result"] == "fail" and r["dropouts"][1]["failing"] == [(7 + at, n + 1)], split
        assert failure_lines(r, "split run", f"{fs} Hz", "dropout", "right", f"frame {7 + at}", f"{n + 1} samples")
    good = set_run(x, 1, at, n)
    for split in (at + 1, at + n // 2, at + n - 1):
        r = assert_same_report("split run", fs, good, [split])
        assert r["dropouts"][1]["result"] == "pass", split


def test_stream_scanner_with_a_recipe_and_invalid_samples():
    fs = SAMPLE_RATES[-1]
    recipe = json.loads((FIXTURES_VALID / "minimal-no-layers.json").read_text(encoding="utf-8"))
    zeros = np.zeros(2 * fs)
    r = assert_same_report("no layers", fs, zeros, [100, 5000, 5001], recipe=recipe, first=fs)
    assert r["result"] == "pass", r["failures"]
    assert assert_same_report("no recipe", fs, zeros, [100])["result"] == "fail"
    x = sines(fs, fs)
    x[2 * 4000 + 1] = math.inf
    r = assert_same_report("inf", fs, x, [3999, 4000, 4001])
    assert len(r["invalid"]) == 1 and r["invalid"][0]["frame"] == 4000 and r["invalid"][0]["channel"] == "right"
    assert all(e["result"] == "not checked" for e in r["clicks"] + r["dropouts"])


def test_stream_scanner_short_render_has_nothing_to_check():
    fs = SAMPLE_RATES[0]
    k = exclusion(fs)
    x = add_step(smooth_am_stereo(fs, 1.0)[:4 * k], 0, k)
    r = assert_same_report("short", fs, x, [1, k, k + 1])
    assert r["clicks"][0]["note"] == "nothing to check" and r["result"] == "pass"


def test_stream_scanner_rejects_too_many_or_too_few_frames():
    fs = SAMPLE_RATES[0]
    x = sines(fs, 1000)
    s = scan().StreamScanner("count", fs, 1000)
    s.feed(x[:1000])
    s.feed(x[1000:])
    with pytest.raises(ValueError):
        s.feed(x[:2])
    s = scan().StreamScanner("count", fs, 1000)
    with pytest.raises(ValueError):
        s.feed(np.concatenate([x, x[:2]]))
    s = scan().StreamScanner("count", fs, 1000)
    s.feed(x[:1998])
    with pytest.raises(ValueError):
        s.finish()


# ------------------------------------------------------------ binaries


@pytest.fixture(scope="module")
def tapdump():
    return common.build("arcani-tapdump", common.TAPDUMP)


@pytest.fixture(scope="module")
def longrun():
    return common.build("arcani-longrun", LONGRUN)


def run_bytes(exe, args, timeout=600):
    """Runs a binary with binary stdout; skips only when Windows application control blocks it."""
    try:
        return subprocess.run([str(exe), *[str(a) for a in args]], capture_output=True, timeout=timeout)
    except OSError as e:
        if sys.platform == "win32" and getattr(e, "winerror", None) in (4551, 1260):
            pytest.skip(f"Windows application control blocked {Path(exe).name} (winerror {e.winerror})")
        raise


def stderr_lines(result):
    return result.stderr.decode("utf-8", "replace").splitlines()


def compile_frames(tapdump, path, fs, out_dir):
    """N of a compile-accepted recipe at fs, or None when rejected
    (`arcani-tapdump RECIPE RATE OUT_DIR --output-only 0`, which renders nothing)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    r = common.run(tapdump, [path, fs, out_dir, "--output-only", 0], timeout=120)
    assert r.returncode in (0, 1), (path, r.returncode, r.stdout + r.stderr)
    gc.unlink(out_dir / "out.f64")
    if r.returncode != 0:
        return None
    m = re.search(r"arcani-tapdump: frames (\d+) total 0", r.stdout)
    assert m, r.stdout
    return int(m[1])


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def output_only(tapdump, path, fs, frames, out_dir):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    r = common.run(tapdump, [path, fs, out_dir, "--output-only", frames], timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    data = (out_dir / "out.f64").read_bytes()
    gc.unlink(out_dir / "out.f64")
    assert len(data) == 16 * frames
    return data


def window_scan(tapdump, path, fs, start, frames, out_dir, name, recipe):
    """`--window START FRAMES`: each tap is read, checked for invalid samples, and deleted in turn;
    then the output is scanned. Returns (scan report, tap invalid entries, output array)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    r = common.run(tapdump, [path, fs, out_dir, "--window", start, frames], timeout=900)
    assert r.returncode == 0, r.stdout + r.stderr
    assert f"start {start} total {frames}" in r.stdout, r.stdout
    mod = scan()
    taps = []
    for stream in mod.STREAMS[1:]:
        f = out_dir / f"{mod.TAP_FILES[stream]}.f64"
        assert f.is_file(), f"arcani-tapdump wrote no {f.name}"
        arr = np.fromfile(f, dtype="<f8").astype(np.float64)
        gc.unlink(f)
        assert arr.size == 2 * frames, (stream, arr.size)
        taps.append(invalid().check(f"{name} {stream}", arr, first=start))
        del arr
    f = out_dir / f"{mod.TAP_FILES['output']}.f64"
    out = np.fromfile(f, dtype="<f8").astype(np.float64)
    gc.unlink(f)
    assert out.size == 2 * frames
    report = mod.scan_render(name, fs, out, recipe=recipe, first=start)
    return report, taps, out


def all_taps(tapdump, path, fs, start, frames, out_dir):
    """{stream: interleaved array} of the output and the eleven taps of a short window."""
    d = gc.dump_window(tapdump, path, fs, start, frames, out_dir)
    return {s: d[s] for s in scan().STREAMS}


# ------------------------------------------------------------ the fast sweep


def recipe_files():
    return sorted(p for p in RECIPES.rglob("*.json") if p.is_file())


def recipe_id(path):
    return path.relative_to(RECIPES).as_posix()


RECIPE_PARAMS = [(recipe_id(p), fs) for p in recipe_files() for fs in SAMPLE_RATES]


@pytest.mark.parametrize("rel, fs", RECIPE_PARAMS)
def test_fast_sweep_every_compile_accepted_recipe_passes_the_scan(request, tapdump, tmp_path, rel, fs):
    if scan_tier(request.config) != "fast":
        pytest.skip("the fast sweep runs at --scan-tier fast")
    path = RECIPES / rel
    n = compile_frames(tapdump, path, fs, tmp_path / "compile")
    if n is None:
        assert not must_compile(rel) and path.name != FIXTURE_8H, (rel, fs)
        return
    frames = min(n, seconds_to_samples(float(scan_constants()["fast_s"]), fs))
    if frames == 0:
        return
    report, taps, _ = window_scan(tapdump, path, fs, 0, frames, tmp_path / "dump", path.name, load(path))
    bad = [t for t in taps if t["result"] != "pass"]
    assert not bad, (rel, fs, bad)
    assert report["result"] == "pass", (rel, fs, report["failures"])
    assert report["frames"] == frames


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_the_sweep_includes_the_starters_and_the_on_off_fixtures(tapdump, tmp_path, fs):
    names = {p.name for p in recipe_files()}
    for name in STARTERS + ON_OFF_FIXTURES + (FADE_FIXTURE, FIXTURE_8H):
        assert name in names, name
        assert compile_frames(tapdump, FIXTURES_VALID / name, fs, tmp_path / name) is not None, (name, fs)


# ------------------------------------------------------------ must-fail and must-pass on real renders


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_real_render_passes_and_the_calibrated_step_fails(tapdump, tmp_path, fs):
    path = FIXTURES_VALID / SHORT_FIXTURE
    recipe = load(path)
    frames = compile_frames(tapdump, path, fs, tmp_path / "c")
    taps = all_taps(tapdump, path, fs, 0, frames, tmp_path / "d")
    out = taps.pop("output")
    clean = scan().scan_render(SHORT_FIXTURE, fs, out, taps=taps, recipe=recipe)
    assert clean["result"] == "pass", clean["failures"]
    assert len(clean["invalid"]) == len(scan().STREAMS)
    k = exclusion(fs)
    at = frames // 2 + 17
    assert k < at < frames - k
    for c in (0, 1):
        assert abs(out[2 * at + c]) > 0.0
        r = scan().scan_render(SHORT_FIXTURE, fs, add_step(out, c, at), recipe=recipe)
        assert r["result"] == "fail" and r["clicks"][c]["result"] == "fail", r
        assert abs(r["clicks"][c]["frame"] - at) <= 2, r["clicks"][c]
        assert failure_lines(r, SHORT_FIXTURE, f"{fs} Hz", "click", EARS[c], f"frame {r['clicks'][c]['frame']}"), \
            r["failures"]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_real_render_zero_runs_n_passes_and_n_plus_1_fails(tapdump, tmp_path, fs):
    path = FIXTURES_VALID / SHORT_FIXTURE
    recipe = load(path)
    frames = compile_frames(tapdump, path, fs, tmp_path / "c")
    out = all_taps(tapdump, path, fs, 0, frames, tmp_path / "d")["output"]
    assert not scan().exempt(recipe, fs, 0, frames).any()
    n = limit(fs)
    at = frames // 3
    for c in (0, 1):
        r = scan().scan_render(SHORT_FIXTURE, fs, set_run(out, c, at, n), recipe=recipe)
        assert r["dropouts"][c]["result"] == "pass", r["dropouts"][c]
        r = scan().scan_render(SHORT_FIXTURE, fs, set_run(out, c, at, n + 1), recipe=recipe)
        assert r["dropouts"][c]["result"] == "fail" and r["dropouts"][c]["failing"] == [(at, n + 1)], r
        assert failure_lines(r, SHORT_FIXTURE, f"{fs} Hz", "dropout", EARS[c], f"frame {at}", f"{n + 1} samples")


@pytest.mark.parametrize("fs", SAMPLE_RATES)
@pytest.mark.parametrize("stream", ["output", "theta", "limiter_gain"])
@pytest.mark.parametrize("value, text", [(math.nan, "nan"), (math.inf, "inf")])
def test_real_render_nan_or_inf_in_a_tap_or_the_output_fails(tapdump, tmp_path, fs, stream, value, text):
    path = FIXTURES_VALID / SHORT_FIXTURE
    recipe = load(path)
    frames = compile_frames(tapdump, path, fs, tmp_path / "c")
    taps = all_taps(tapdump, path, fs, 0, frames, tmp_path / "d")
    at = frames // 2
    taps[stream][2 * at + 1] = value
    out = taps.pop("output")
    r = scan().scan_render(SHORT_FIXTURE, fs, out, taps=taps, recipe=recipe)
    assert r["result"] == "fail", r
    assert len(r["failures"]) == 1, r["failures"]
    assert failure_lines(r, SHORT_FIXTURE, f"{fs} Hz", "invalid sample", stream, f"frame {at}", "right", text)
    assert all(e["note"] == "not checked: invalid samples" for e in r["clicks"] + r["dropouts"])


def on_off_copy(fixture, tmp_path):
    recipe = load(FIXTURES_VALID / fixture)
    assert recipe["theta_reference"]["shape"] == "smoothed_on_off", fixture
    recipe = copy.deepcopy(recipe)
    recipe["theta_reference"]["am_depth_percent"] = 100
    path = tmp_path / fixture.replace(".json", "-depth-100.json")
    path.write_text(json.dumps(recipe, indent=2), encoding="utf-8")
    return path, recipe


@pytest.mark.parametrize("fs", SAMPLE_RATES)
@pytest.mark.parametrize("fixture", ON_OFF_FIXTURES)
def test_on_off_at_100_percent_depth_passes_with_its_off_share_exempt(tapdump, tmp_path, fixture, fs):
    path, recipe = on_off_copy(fixture, tmp_path)
    n = compile_frames(tapdump, path, fs, tmp_path / "c")
    assert n is not None, (fixture, fs)
    frames = min(n, seconds_to_samples(float(scan_constants()["fast_s"]), fs))
    report, taps, out = window_scan(tapdump, path, fs, 0, frames, tmp_path / "dump", path.name, recipe)
    assert all(t["result"] == "pass" for t in taps), taps
    assert report["result"] == "pass", report["failures"]
    ivs = scan().exempt_intervals(recipe, fs, 0, frames)
    if "gamma_pac" in recipe or "binaural" in recipe:
        # The gamma carrier always plays (decision 9): no frame is exempt and no designed silence exists.
        assert ivs == [[], []], ivs
        none = scan().scan_render(path.name, fs, out, exempt=np.zeros((frames, 2), dtype=bool))
        assert none["result"] == "pass", none["failures"]
        return
    assert ivs[0] and ivs[0] == ivs[1], ivs
    # The same render with no exempt frame fails dropouts: the off-share zeros exist.
    none = scan().scan_render(path.name, fs, out, exempt=np.zeros((frames, 2), dtype=bool))
    assert none["result"] == "fail", none
    assert none["dropouts"][0]["result"] == "fail" and none["dropouts"][1]["result"] == "fail"
    # A zero run inside a sounding pulse still fails.
    a, b = int(ivs[0][0][1]), int(ivs[0][1][0])  # the pulse between the first two off shares
    at = (a + b) // 2
    nd = limit(fs)
    assert b - a > 4 * nd
    for c in (0, 1):
        assert out[2 * at + c] != 0.0
        r = scan().scan_render(path.name, fs, set_run(out, c, at, nd + 1), recipe=recipe)
        assert r["dropouts"][c]["result"] == "fail" and r["dropouts"][c]["failing"] == [(at, nd + 1)], r["dropouts"]


def fade_end(fs):
    ramps = [r for r in VECTORS["gain_fixture_ramps"]
             if r["fixture"] == FADE_FIXTURE and r["fs"] == fs and r["schedule"] == "master"]
    assert len(ramps) == 1 and float(ramps[0]["to"]) == 0.0, ramps
    return int(ramps[0]["end_frame"])


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_fade_to_silence_passes_with_a_carrier_zero_adjoining_the_silence(tapdump, tmp_path, fs):
    path = FIXTURES_VALID / FADE_FIXTURE
    recipe = load(path)
    n1 = fade_end(fs)
    start, frames = n1 - fs, 2 * fs
    report, taps, out = window_scan(tapdump, path, fs, start, frames, tmp_path / "dump", FADE_FIXTURE, recipe)
    assert all(t["result"] == "pass" for t in taps), taps
    assert report["result"] == "pass", report["failures"]
    ex = scan().exempt(recipe, fs, start, frames)
    assert ex[:, 0].sum() == ex[:, 1].sum() == start + frames - n1
    assert not ex[:n1 - start].any() and ex[n1 - start:].all()
    assert np.all(out[2 * (n1 - start):] == 0.0)
    nd = limit(fs)
    last = n1 - start  # index of frame n1 in the window
    assert np.all(out[2 * (last - nd - 2):2 * last] != 0.0)

    def doctored(count):
        y = out.copy()
        y[2 * (last - count):2 * last] = 0.0  # both ears
        return y

    # One carrier zero at n1 - 1, adjoining the silence: passes.
    r = scan().scan_render(FADE_FIXTURE, fs, doctored(1), recipe=recipe, first=start)
    assert r["result"] == "pass", r["failures"]
    # N zeros ending at n1: passes. N + 1: fails, the run starting at n1 - N - 1.
    r = scan().scan_render(FADE_FIXTURE, fs, doctored(nd), recipe=recipe, first=start)
    assert r["result"] == "pass", r["failures"]
    r = scan().scan_render(FADE_FIXTURE, fs, doctored(nd + 1), recipe=recipe, first=start)
    assert r["result"] == "fail", r
    for c in (0, 1):
        assert r["dropouts"][c]["failing"] == [(n1 - nd - 1, nd + 1)], r["dropouts"][c]
    assert failure_lines(r, FADE_FIXTURE, f"{fs} Hz", "dropout", "left", f"frame {n1 - nd - 1}", f"{nd + 1} samples")
    # The stream scanner, fed in odd parts across n1, gives the same reports.
    for count in (nd, nd + 1):
        y = doctored(count)
        assert report_without_name(stream_report(FADE_FIXTURE, fs, y, [last - 1, last, last + 3, 9973],
                                                 recipe=recipe, first=start)) == \
            report_without_name(scan().scan_render(FADE_FIXTURE, fs, y, recipe=recipe, first=start))


# ------------------------------------------------------------ C++: streamed tap dump


def stream_args(path, fs, *extra):
    return [path, fs, "-", "--stream", *extra]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_streamed_output_equals_output_only_bytes(tapdump, tmp_path, fs):
    path = FIXTURES_VALID / STREAM_FIXTURE
    n = compile_frames(tapdump, path, fs, tmp_path / "c")
    assert n > 3 * CALL_FRAMES
    want = output_only(tapdump, path, fs, n, tmp_path / "o")
    for extra, total in (([], n), ([n], n), ([1000], 1000), ([n + 10], n + 10)):
        r = run_bytes(tapdump, stream_args(path, fs, *extra))
        assert r.returncode == 0, (extra, r.returncode, r.stderr)
        assert f"arcani-tapdump: frames {n} total {total}" in stderr_lines(r), r.stderr
        if total <= n:
            assert r.stdout == want[:16 * total], extra
        else:
            assert r.stdout[:16 * n] == want
            past = np.frombuffer(r.stdout[16 * n:], dtype="<f8")
            assert past.size == 2 * (total - n) and np.all(past == 0.0)
            assert not np.signbit(past).any()


@pytest.mark.parametrize("fs", SAMPLE_RATES)
@pytest.mark.parametrize("stream", ["out", "theta", "limiter_gain"])
def test_streamed_doctor_nonfinite_exits_4_naming_stream_and_frame(tapdump, tmp_path, fs, stream):
    path = FIXTURES_VALID / STREAM_FIXTURE
    n = compile_frames(tapdump, path, fs, tmp_path / "c")
    want = output_only(tapdump, path, fs, n, tmp_path / "o")
    for frame in (9, CALL_FRAMES + 4464):
        r = run_bytes(tapdump, stream_args(path, fs, "--doctor-nonfinite", stream, frame))
        assert r.returncode == 4, (stream, frame, r.returncode, r.stderr)
        line = f"arcani-tapdump: invalid sample: stream={stream} frame={frame} channel=left value=nan"
        assert line in stderr_lines(r), r.stderr
        # That call's output is not written; earlier calls' output is.
        done = (frame // CALL_FRAMES) * CALL_FRAMES
        assert r.stdout == want[:16 * done], (stream, frame, len(r.stdout))


USAGE_CASES = {
    "unknown stream": (["-", "--stream", "--doctor-nonfinite", "sideband", 10]),
    "frame not a number": (["-", "--stream", "--doctor-nonfinite", "theta", "ten"]),
    "negative frame": (["-", "--stream", "--doctor-nonfinite", "theta", -1]),
    "doctor without stream": (["OUT", "--window", 0, 100, "--doctor-nonfinite", "theta", 10]),
    "doctor with output-only": (["OUT", "--output-only", 100, "--doctor-nonfinite", "out", 10]),
    "stream to a directory": (["OUT", "--stream"]),
}


@pytest.mark.parametrize("case", sorted(USAGE_CASES))
def test_streamed_usage_errors_exit_2(tapdump, tmp_path, case):
    args = [tmp_path / "o" if a == "OUT" else a for a in USAGE_CASES[case]]
    (tmp_path / "o").mkdir()
    r = run_bytes(tapdump, [FIXTURES_VALID / STREAM_FIXTURE, SAMPLE_RATES[0], *args])
    assert r.returncode == 2, (case, r.returncode, r.stderr)
    assert r.stdout == b"", case


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_streamed_real_render_into_the_stream_scanner(tapdump, tmp_path, fs):
    """A real render read in pipe-sized parts: passes; with the calibrated step on a click chunk
    boundary, or N + 1 zeros across a pipe read, doctored as it is read, fails."""
    path = FIXTURES_VALID / "theta-cycle-smoothed-on-off.json"  # 120 s at 75 percent depth: sounding throughout
    recipe = load(path)
    n = compile_frames(tapdump, path, fs, tmp_path / "c")
    frames = seconds_to_samples(45.0, fs)  # three click chunks
    assert frames < n
    r = run_bytes(tapdump, stream_args(path, fs, frames))
    assert r.returncode == 0, r.stderr
    assert f"arcani-tapdump: frames {n} total {frames}" in stderr_lines(r), r.stderr
    data = np.frombuffer(r.stdout, dtype="<f8").astype(np.float64)
    del r
    assert data.size == 2 * frames
    mod = clicks()
    k = mod.exclude_frames(fs)
    length = mod.chunk_frames(fs, frames)
    boundary = length - k
    nd = limit(fs)
    split_run = 2 * PIPE_READ_FRAMES - nd // 2  # N + 1 zeros across the second pipe read's end

    def scanned(x):
        s = scan().StreamScanner(path.name, fs, frames, recipe=recipe)
        for a in range(0, frames, PIPE_READ_FRAMES):
            s.feed(x[2 * a:2 * min(a + PIPE_READ_FRAMES, frames)])
        return s.finish()

    assert scanned(data)["result"] == "pass"
    rep = scanned(add_step(data, 0, boundary))
    assert rep["clicks"][0]["result"] == "fail" and abs(rep["clicks"][0]["frame"] - boundary) <= 2, rep["clicks"][0]
    assert failure_lines(rep, path.name, f"{fs} Hz", "click", "left")
    rep = scanned(set_run(data, 1, split_run, nd + 1))
    assert rep["dropouts"][1]["failing"] == [(split_run, nd + 1)], rep["dropouts"][1]
    assert failure_lines(rep, path.name, f"{fs} Hz", "dropout", "right", f"frame {split_run}", f"{nd + 1} samples")


# ------------------------------------------------------------ C++: long-run tool


LONG_SPAN_S = 4
LONG_SEGMENT_S = 2
LONG_8H = FIXTURES_VALID / FIXTURE_8H
SEGMENT_RE = re.compile(r"^segment \d+ \d+ \d+ [0-9a-f]{64} [0-9a-f]{64}$")
RANGE_RE = re.compile(r"^range \d+ \d+ [0-9a-f]{64} [0-9a-f]{64}$")
SUMMARY_RE = re.compile(r"^arcani-longrun: rate \d+ frames \d+ seconds \S+ times_real_time \S+ seek (yes|no)$")


def hash_lines(text):
    """The segment and range lines (the summary carries timings, so it is left out)."""
    return [line for line in text.splitlines() if SEGMENT_RE.match(line) or RANGE_RE.match(line)]


def longrun_args(fs, start_s, end_s, *extra):
    return [LONG_8H, "--rate", fs, "--start-s", start_s, "--end-s", end_s, "--segment-s", LONG_SEGMENT_S, *extra]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_longrun_finite_check_and_pipe_out_keep_every_hash(longrun, tapdump, tmp_path, fs):
    plain = run_bytes(longrun, longrun_args(fs, 0, LONG_SPAN_S))
    assert plain.returncode == 0, plain.stderr
    want = hash_lines(plain.stdout.decode("utf-8"))
    assert len(want) == LONG_SPAN_S // LONG_SEGMENT_S + 1
    checked = run_bytes(longrun, longrun_args(fs, 0, LONG_SPAN_S, "--finite-check"))
    assert checked.returncode == 0, checked.stderr
    assert hash_lines(checked.stdout.decode("utf-8")) == want
    frames = seconds_to_samples(LONG_SPAN_S, fs)
    out = output_only(tapdump, LONG_8H, fs, 2 * frames, tmp_path / "o")
    for extra in (["--pipe-out"], ["--finite-check", "--pipe-out"]):
        piped = run_bytes(longrun, longrun_args(fs, 0, LONG_SPAN_S, *extra))
        assert piped.returncode == 0, (extra, piped.stderr)
        assert piped.stdout == out[:16 * frames], extra
        err = piped.stderr.decode("utf-8")
        assert hash_lines(err) == want, (extra, err)
        assert any(SUMMARY_RE.match(line) for line in err.splitlines()), err
    # A seeked shard pipes its own frames.
    shard = run_bytes(longrun, longrun_args(fs, LONG_SPAN_S, 2 * LONG_SPAN_S, "--finite-check", "--pipe-out"))
    assert shard.returncode == 0, shard.stderr
    assert shard.stdout == out[16 * frames:]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_longrun_manifest_is_unchanged_by_the_finite_check(longrun, tmp_path, fs):
    a, b = tmp_path / "plain.json", tmp_path / "checked.json"
    assert run_bytes(longrun, longrun_args(fs, 0, LONG_SPAN_S, "--manifest", a, "--job", "j")).returncode == 0
    r = run_bytes(longrun, longrun_args(fs, 0, LONG_SPAN_S, "--manifest", b, "--job", "j", "--finite-check",
                                        "--pipe-out"))
    assert r.returncode == 0, r.stderr
    ma, mb = (json.loads(p.read_text(encoding="utf-8")) for p in (a, b))
    for m in (ma, mb):
        m.pop("seconds")
        m.pop("times_real_time")
    assert ma == mb


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_longrun_doctor_nonfinite_exits_4_and_writes_no_manifest(longrun, tmp_path, fs):
    manifest = tmp_path / "m.json"
    frame = seconds_to_samples(1.5, fs)
    r = run_bytes(longrun, longrun_args(fs, 0, LONG_SPAN_S, "--finite-check", "--doctor-nonfinite", "theta", frame,
                                        "--manifest", manifest))
    assert r.returncode == 4, (r.returncode, r.stderr)
    line = f"invalid sample: stream=theta frame={frame} channel=left value=nan"
    assert any(x.endswith(line) for x in stderr_lines(r)), r.stderr
    assert not manifest.exists()
    # The doctor needs --finite-check.
    r = run_bytes(longrun, longrun_args(fs, 0, LONG_SPAN_S, "--doctor-nonfinite", "theta", frame))
    assert r.returncode == 2 and b"usage" in r.stderr, (r.returncode, r.stderr)


# ------------------------------------------------------------ tools/scan_stream.py


def scan_stream(args, timeout=900):
    assert SCAN_STREAM.is_file(), f"missing {SCAN_STREAM} (Story 5.2)"
    return subprocess.run([sys.executable, str(SCAN_STREAM), *[str(a) for a in args]], capture_output=True,
                          text=True, timeout=timeout, cwd=REPO_ROOT)


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_scan_stream_passes_a_clean_render_and_fails_a_doctored_one(tapdump, tmp_path, fs):
    path = FIXTURES_VALID / STREAM_FIXTURE
    n = compile_frames(tapdump, path, fs, tmp_path / "c")
    cmd = [common.TAPDUMP, path, fs, "-", "--stream"]
    r = scan_stream(["--recipe", path, "--rate", fs, "--", *cmd])
    assert r.returncode == 0, r.stdout + r.stderr
    assert any(line.startswith(f"scan: {STREAM_FIXTURE} at {fs} Hz: pass") for line in r.stdout.splitlines()), \
        r.stdout
    assert f"arcani-tapdump: frames {n} total {n}" in r.stderr
    r = scan_stream(["--recipe", path, "--rate", fs, "--frames", n, "--name", "named", "--", *cmd])
    assert r.returncode == 0 and r.stdout.startswith(f"scan: named at {fs} Hz: pass"), r.stdout + r.stderr
    # A doctored NaN in a tap: exit 1, the invalid sample reported, clicks and dropouts not checked.
    r = scan_stream(["--recipe", path, "--rate", fs, "--", *cmd, "--doctor-nonfinite", "theta", 100])
    assert r.returncode == 1, r.stdout + r.stderr
    fails = [line for line in r.stdout.splitlines() if line.startswith("scan: FAIL")]
    assert any("invalid sample" in line and "stream=theta frame=100" in line for line in fails), r.stdout
    assert any("clicks and dropouts not checked: invalid samples" in line for line in fails), r.stdout
    # A frame count other than F fails.
    r = scan_stream(["--recipe", path, "--rate", fs, "--frames", n + 1, "--", *cmd])
    assert r.returncode == 1 and any(line.startswith("scan: FAIL") for line in r.stdout.splitlines()), r.stdout


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_scan_stream_over_the_long_run_tool_as_in_the_continuous_jobs(longrun, fs):
    frames = seconds_to_samples(LONG_SPAN_S, fs)
    cmd = [LONGRUN, *longrun_args(fs, 0, LONG_SPAN_S, "--no-seek", "--finite-check", "--pipe-out")]
    r = scan_stream(["--recipe", LONG_8H, "--rate", fs, "--frames", frames, "--", *cmd])
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.startswith(f"scan: {FIXTURE_8H} at {fs} Hz: pass"), r.stdout
    assert hash_lines(r.stderr), r.stderr
    cmd = [LONGRUN, *longrun_args(fs, 0, LONG_SPAN_S, "--no-seek", "--finite-check", "--pipe-out",
                                  "--doctor-nonfinite", "out", 5)]
    r = scan_stream(["--recipe", LONG_8H, "--rate", fs, "--frames", frames, "--", *cmd])
    assert r.returncode == 1 and "invalid sample" in r.stdout, r.stdout + r.stderr


# ------------------------------------------------------------ the full sweep


def must_compile(rel):
    """Recipes the sweeps may never skip as compile-rejected: the real starters, and the fixtures named here."""
    return rel in REAL_STARTERS or Path(rel).name in STARTERS + ON_OFF_FIXTURES + (FADE_FIXTURE,)


def test_the_full_sweep_names_every_real_starter_and_may_not_skip_one():
    for rel in REAL_STARTERS:
        assert must_compile(rel), rel
        assert {(rel, fs) for fs in SAMPLE_RATES} <= set(FULL_PARAMS), rel
    rejected = [rel for rel, _ in FULL_PARAMS if not must_compile(rel)]
    assert rejected, "every recipe is required"
    assert not must_compile("fixtures/invalid/focus.json")


FULL_PARAMS = [(rel, fs) for rel, fs in RECIPE_PARAMS if Path(rel).name != FIXTURE_8H]


@pytest.mark.parametrize("rel, fs", FULL_PARAMS)
def test_full_sweep_every_recipe_at_full_length_passes_the_stream_scan(request, tapdump, tmp_path, rel, fs):
    if scan_tier(request.config) != "full":
        pytest.skip("the full sweep runs at --scan-tier full")
    path = RECIPES / rel
    n = compile_frames(tapdump, path, fs, tmp_path / "compile")
    if n is None:
        assert not must_compile(rel), (rel, fs)
        return
    s = scan().StreamScanner(path.name, fs, n, recipe=load(path))
    try:
        proc = subprocess.Popen([str(tapdump), str(path), str(fs), "-", "--stream"], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
    except OSError as e:
        if sys.platform == "win32" and getattr(e, "winerror", None) in (4551, 1260):
            pytest.skip(f"Windows application control blocked {Path(tapdump).name} (winerror {e.winerror})")
        raise
    got = 0
    with proc:
        while True:
            chunk = proc.stdout.read(16 * PIPE_READ_FRAMES)
            if not chunk:
                break
            assert len(chunk) % 16 == 0
            s.feed(np.frombuffer(chunk, dtype="<f8").astype(np.float64))
            got += len(chunk) // 16
        err = proc.stderr.read().decode("utf-8", "replace")
        code = proc.wait()
    assert code == 0, (rel, fs, code, err)
    assert f"arcani-tapdump: frames {n} total {n}" in err.splitlines(), err
    assert got == n
    report = s.finish()
    assert report["result"] == "pass", (rel, fs, report["failures"])
