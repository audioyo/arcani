"""Seek windows of the 8 h drift fixture at minute one, hour four, and hour
eight (Story 5.1, decisions 2 and 8; docs/signal-spec.md, Drift, Measured
drift).

Fixture: recipes/fixtures/valid/drift-8h-all-layers.json (28800 s): a
450 Hz carrier amplitude-modulated by the sine envelope at a theta rate of
4 +- 2 Hz cycling every 60 s, 75 percent depth; a 250 Hz sine carrier
amplitude-modulated at a gamma rate of 45 +- 15 Hz cycling every 60 s, its
depth a smooth swell peaking at the 0 degree coupling phase, 100 percent;
a 100 Hz pure sine in the left ear and a pure sine in the right ear whose
binaural beat rate cycles over 0 to 3 Hz every 60 s (start phase 270
degrees).

Windows (drift_constants in tests/data/signal_spec_vectors.json, read here,
never written as literals): frames[fs].window_starts, each
frames[fs].window_frames long (60 s), ending at 60 s, 4 h + 60 s, and 8 h.
Each is rendered by `arcani-tapdump RECIPE RATE OUT_DIR --window START
FRAMES` (measure mode, arc_seek then one render, every tap) once per rate
and window (a module fixture), and the measurement tools get the window's
own samples with the absolute start passed in (they treat sample 0 as
t = 0). The window starts are multiples of 60 s, so the ideal theta, gamma,
and beat phases are whole cycles there and every cycle is at its start
phase.

Checks per window, both rates:

- theta 0 degree times (coupling_timing.zero_degree_times on the left
  theta tap) against the absolute closed form, the time where
  frequency.curve_phase(start / fs + t) is the nearest integer: the largest
  error strictly below row drift-8h;
- coupling timing (coupling_timing.check, gamma against theta, with the
  theta cycle) within row coupling-timing;
- frequency (tests/assertions/frequency.py) within row frequency-accuracy:
  the theta carrier, the theta rate by envelope phase mode (sine shape),
  the gamma carrier, the binaural left carrier (carrier and phase mode),
  and the right ear in phase mode against f_L t + curve_phase(t, r, cycle)
  at absolute time. The gamma rate along its curve is covered by the
  reference match and the coupling timing (the frequency tool's envelope
  phase mode needs an uncoupled gamma tap);
- the first frames[fs].reference_slice_frames (10 s) of the window match
  reference.stub_chain.render(recipe, fs, frames=..., start=START) on the
  output and every tap (the twelve dump files) below row reference-match
  (the match assertion where both sides are above row
  reference-match-min-level).

Must-fails, doctored here and never in engine/: the coupling timing, the
theta rate, and the right ear judged without their cycles fail; the
reference slice one frame late fails. Decision 8:
the theta tap loses one sample per frames[fs].mustfail_drop_every_frames
(60 s) counted from session frame 0, the samples at session frames
k * D - 1 for k >= 1 (one by the end of minute one, 480 by the end of hour
eight). The doctored window is built from the dumped window: its samples
at doctored positions START onward are the undropped session frames in
order, so the content arrives early by the samples lost before it; the
window ends where the dump does. The theta check fails at hour eight (and
hour four) and passes at minute one.

The dump tests skip only when cmake is not on PATH, or when Windows
application control blocks the binary.
"""

import importlib
import json
import math
import shutil

import numpy as np
import pytest

import gain_common as gc
import preview_common as common
from assertions import row as table_row
from assertions.tables import load_tables

VECTORS = json.loads(common.VECTORS.read_text(encoding="utf-8"))
DRIFT = VECTORS["drift_constants"]
FIXTURE = DRIFT["fixture_8h"]
FIXTURE_PATH = common.FIXTURES_VALID / FIXTURE
SAMPLE_RATES = [int(v) for v in load_tables()["sample-rates"].values]
LABELS = ("minute one", "hour four", "hour eight")
CASES = [(fs, i) for fs in SAMPLE_RATES for i in range(len(LABELS))]


def tool(name):
    return importlib.import_module(f"assertions.{name}")


def frames_of(fs):
    return DRIFT["frames"][str(fs)]


def recipe():
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def drift_bound_s():
    r = table_row("drift-8h")
    assert r.kind == "thresholds" and r.unit == "ms", r
    return r.value / 1000.0


def channel(x, c):
    return np.ascontiguousarray(np.asarray(x)[c::2])


def phase_at(t, rate, cycle):
    return float(tool("frequency").curve_phase(t, rate, cycle))


def local_rate(t, rate, cycle):
    return rate + float(cycle["swing_hz"]) * math.sin(
        2.0 * math.pi * t / float(cycle["period_s"]) + math.radians(float(cycle["start_phase_deg"])))


def moved_cycle(cycle, start, fs):
    out = dict(cycle)
    out["start_phase_deg"] = (float(cycle["start_phase_deg"]) + 360.0 * (start / fs) / float(cycle["period_s"])) % 360.0
    return out


def theta_errors(theta_left, fs, start, rate, cycle):
    """(0 degree times in the window, errors against the absolute closed form), seconds."""
    z = tool("coupling_timing").zero_degree_times(theta_left, fs, rate, "sine", cycle=moved_cycle(cycle, start, fs))
    t0 = start / fs
    errors = []
    for t in z:
        a = t0 + float(t)
        k = round(phase_at(a, rate, cycle))
        s = a
        for _ in range(6):
            s -= (phase_at(s, rate, cycle) - k) / local_rate(s, rate, cycle)
        errors.append(a - s)
    return np.asarray(z), np.asarray(errors)


def theta_check(theta_left, fs, start, rate, cycle):
    z, errors = theta_errors(theta_left, fs, start, rate, cycle)
    worst = float(np.max(np.abs(errors))) if errors.size else math.inf
    return {"count": int(errors.size), "worst_s": worst, "pass": errors.size > 0 and worst < drift_bound_s()}


def match_problems(name, eng, ref, keys=gc.TAP_KEYS):
    """Every key within row reference-match: the max difference always, the
    match assertion where both sides are above the silent floor."""
    mod = tool("reference_match")
    threshold = table_row("reference-match").value
    floor = table_row("reference-match-min-level").value
    p = []
    for key in keys:
        e, r = eng[key], ref[key]
        if e.shape != r.shape:
            p.append(f"{name} {key}: shape {e.shape} vs {r.shape}")
            continue
        if not (np.all(np.isfinite(e)) and np.all(np.isfinite(r))):
            p.append(f"{name} {key}: not finite")
            continue
        d = mod.difference_dbfs(e, r)
        if not d < threshold:
            p.append(f"{name} {key}: difference {d} dBFS")
        for c, side in ((0, "left"), (1, "right")):
            ec, rc = channel(e, c), channel(r, c)
            if mod.level_dbfs(ec) >= floor and mod.level_dbfs(rc) >= floor:
                a = mod.match(f"{name} {key} {side}", ec, rc)
                if a["result"] != "pass":
                    p.append(str(a))
    return p


def doctored_theta(theta_left, start, drop_every):
    """Decision 8: the theta tap with the samples at session frames k * D - 1
    (k >= 1) dropped, at doctored positions start onward; returns (samples,
    dropped before the window end)."""
    n = theta_left.size
    idx = np.arange(start, start + n, dtype=np.int64)
    keep = (idx + 1) % drop_every != 0
    position = idx[keep] - idx[keep] // drop_every
    values = theta_left[keep][position >= start]
    return np.ascontiguousarray(values), (start + n) // drop_every


# ------------------------------------------------------------ without the engine


def test_windows_follow_the_drift_constants():
    r = recipe()
    assert float(r["length_s"]) == float(table_row("session-length").max) * 3600.0
    for fs in SAMPLE_RATES:
        f = frames_of(fs)
        n = gc.seconds_to_samples(float(r["length_s"]), fs)
        assert int(f["end_frame"]) == n
        w = int(f["window_frames"])
        assert w == gc.seconds_to_samples(float(DRIFT["window_s"]), fs)
        assert int(f["reference_slice_frames"]) == gc.seconds_to_samples(float(DRIFT["reference_slice_s"]), fs)
        assert int(f["mustfail_drop_every_frames"]) == gc.seconds_to_samples(float(DRIFT["mustfail_drop_every_s"]), fs)
        starts = [int(s) for s in f["window_starts"]]
        ends = [gc.seconds_to_samples(float(e), fs) for e in DRIFT["window_ends_s"]]
        assert len(starts) == len(LABELS) == len(ends)
        assert [s + w for s in starts] == ends, fs
        assert ends[-1] == n, fs
        # Every period of the fixture divides each start: whole cycles there.
        for layer, key in (("theta_reference", "rate_cycle"), ("gamma_pac", "rate_cycle"),
                           ("binaural", "beat_rate_cycle")):
            p = gc.seconds_to_samples(float(r[layer][key]["period_s"]), fs)
            assert all(s % p == 0 for s in starts), (fs, layer)
        theta = r["theta_reference"]
        for s in starts:
            phi = phase_at(s / fs, float(theta["rate_hz"]), theta["rate_cycle"])
            assert abs(phi - round(phi)) < 1e-6, (fs, s, phi)


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_doctored_theta_loses_one_sample_per_minute(fs):
    f = frames_of(fs)
    d = int(f["mustfail_drop_every_frames"])
    w = int(f["window_frames"])
    starts = [int(s) for s in f["window_starts"]]
    lost = {}
    for label, s in zip(LABELS, starts):
        probe = np.arange(s, s + w, dtype=np.float64)
        values, dropped = doctored_theta(probe, s, d)
        lost[label] = dropped
        # Content at doctored position p is session frame p + (frames lost before it).
        before = s // d
        assert values[0] == s + before, label
        assert np.all(np.diff(values) >= 1.0), label
        assert values.size == w - dropped, label
    assert lost["minute one"] == 1
    assert lost["hour eight"] == int(f["end_frame"]) // d


# ------------------------------------------------------------ engine windows


@pytest.fixture(scope="module")
def tapdump():
    return common.build("arcani-tapdump", common.TAPDUMP)


class Window:
    pass


@pytest.fixture(scope="module", params=CASES, ids=[f"fs{fs}-{LABELS[i].replace(' ', '-')}" for fs, i in CASES])
def window(request, tapdump, tmp_path_factory):
    """One window's taps: the left theta and gamma taps and both binaural ears
    whole, every tap over the reference slice; the dump files are deleted as
    they are read."""
    fs, i = request.param
    f = frames_of(fs)
    out_dir = tmp_path_factory.mktemp(f"drift-{fs}-{i}")
    w = Window()
    w.fs, w.label = fs, LABELS[i]
    w.start = int(f["window_starts"][i])
    w.frames = int(f["window_frames"])
    w.slice_frames = int(f["reference_slice_frames"])
    eng = gc.dump_window(tapdump, FIXTURE_PATH, fs, w.start, w.frames, out_dir)
    shutil.rmtree(out_dir, ignore_errors=True)
    w.theta = channel(eng["theta"], 0)
    w.gamma = channel(eng["gamma"], 0)
    w.left = channel(eng["binaural"], 0)
    w.right = channel(eng["binaural"], 1)
    w.slice = {k: np.ascontiguousarray(eng[k][:2 * w.slice_frames]) for k in gc.TAP_KEYS}
    w.late = {k: np.ascontiguousarray(eng[k][2:2 * w.slice_frames + 2]) for k in ("output", "theta")}
    del eng
    w.t_abs = (w.start + np.arange(w.frames, dtype=np.float64)) / fs
    w.where = (FIXTURE, fs, w.label, w.start)
    return w


def test_theta_0_degree_times_hold_the_absolute_closed_form(window):
    w = window
    theta = recipe()["theta_reference"]
    assert theta["shape"] == "sine"
    rate = float(theta["rate_hz"])
    result = theta_check(w.theta, w.fs, w.start, rate, theta["rate_cycle"])
    assert result["pass"], (w.where, result)
    # About one 0 degree point per theta cycle (the center rate over the window), less the trims.
    assert result["count"] >= rate * float(DRIFT["window_s"]) / 2.0, (w.where, result)


def test_must_fail_theta_losing_one_sample_per_minute(window):
    """Decision 8: fails at hour eight (and hour four), passes at minute one."""
    w = window
    theta = recipe()["theta_reference"]
    d = int(frames_of(w.fs)["mustfail_drop_every_frames"])
    doctored, dropped = doctored_theta(w.theta, w.start, d)
    result = theta_check(doctored, w.fs, w.start, float(theta["rate_hz"]), theta["rate_cycle"])
    if w.label == "minute one":
        assert dropped == 1
        assert result["pass"], (w.where, result)
    else:
        assert dropped > 1
        assert not result["pass"], (w.where, dropped, result)
        if w.label == "hour eight":
            assert dropped == int(frames_of(w.fs)["end_frame"]) // d
            assert result["worst_s"] >= drift_bound_s(), result


def test_coupling_timing_holds_in_the_window(window):
    w = window
    r = recipe()
    t, g = r["theta_reference"], r["gamma_pac"]
    ct = tool("coupling_timing")
    args = (w.gamma, w.theta, w.fs, float(t["rate_hz"]), t["shape"], float(g["coupling_phase_deg"]))
    result = ct.check(f"coupling timing {w.label} {w.fs}", *args, coupling=g["coupling"],
                      cycle=moved_cycle(t["rate_cycle"], w.start, w.fs))
    assert result["row"] == "coupling-timing" and result["threshold"] == table_row("coupling-timing").value
    assert result["result"] == "pass", (w.where, result)
    # Must fail: the constant-rate mode cannot time the curved theta.
    flat = ct.check("no cycle", *args, coupling=g["coupling"])
    assert flat["result"] == "fail", (w.where, flat)


def test_every_carrier_and_rate_holds_in_the_window(window):
    w = window
    r = recipe()
    t, g, b = r["theta_reference"], r["gamma_pac"], r["binaural"]
    fr = tool("frequency")
    accuracy = table_row("frequency-accuracy").value
    results = [
        fr.check("theta carrier", fr.carrier_hz(w.theta, w.fs), float(t["carrier_hz"])),
        fr.check_envelope_phase("theta rate", w.theta, w.fs,
                                fr.curve_phase(w.t_abs, float(t["rate_hz"]), t["rate_cycle"])),
        fr.check("gamma carrier", fr.carrier_hz(w.gamma, w.fs), float(g["carrier_hz"])),
        fr.check("binaural left carrier", fr.carrier_hz(w.left, w.fs), float(b["carrier_left_hz"])),
        fr.check_phase("binaural left ear", w.left, w.fs, float(b["carrier_left_hz"]) * w.t_abs),
        fr.check_phase("binaural right ear", w.right, w.fs, float(b["carrier_left_hz"]) * w.t_abs
                       + fr.curve_phase(w.t_abs, float(b["beat_rate_hz"]), b["beat_rate_cycle"])),
    ]
    for res in results:
        assert res["row"] == "frequency-accuracy" and res["threshold"] == accuracy, res
    failed = [res for res in results if res["result"] != "pass"]
    assert not failed, (w.where, failed)
    # Must fail: the right ear and the theta rate judged without their cycles.
    flat_right = fr.check_phase("right ear, no cycle", w.right, w.fs,
                                (float(b["carrier_left_hz"]) + float(b["beat_rate_hz"])) * w.t_abs)
    assert flat_right["result"] == "fail", (w.where, flat_right)
    flat_theta = fr.check_envelope_phase("theta rate, no cycle", w.theta, w.fs,
                                         fr.curve_phase(w.t_abs, float(t["rate_hz"]), None))
    assert flat_theta["result"] == "fail", (w.where, flat_theta)


def test_reference_slice_matches_on_the_output_and_every_tap(window):
    w = window
    ref = gc.stub_chain().render(FIXTURE_PATH, w.fs, frames=w.slice_frames, start=w.start)
    assert set(gc.TAP_KEYS) <= set(ref), sorted(ref)
    problems = match_problems(f"{w.label} {w.fs}", w.slice, ref)
    assert not problems, (w.where, problems)
    # Must fail: the engine slice one frame late.
    late = match_problems(f"{w.label} {w.fs} one frame late", w.late, ref, keys=("output", "theta"))
    assert late, w.where
