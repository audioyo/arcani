"""Limiter (Story 4.5; docs/signal-spec.md, Limiter): the Python assertion
`limiter_idle`, the reference limiter, and the engine against the reference
on the must-fail render.

Contract with tests/assertions/limiter.py (NumPy and the standard library):
`ROW = "limiter-idle"`; `reduced_samples(output, master_gained,
limiter_gain)` counts the channel samples k with `limiter_gain[k] != 1.0`
or the bits of `output[k]` not equal to those of `master_gained[k]`
(compared as uint64, so -0.0 against +0.0 counts);
`check_limiter_idle(output, master_gained, limiter_gain)` returns the
assertion dict (name `limiter_idle`, row, threshold the row's value, unit
the row's unit, measured the count as an int, result `pass` when the count
is at most the threshold, note ""). Inputs are 1-D interleaved float64
arrays; different lengths or an odd length raise ValueError; empty arrays
pass with 0.

Contract with reference/limiter.py: `CEILING =
float.fromhex("0x1.c8520affa0a4bp-1")`; `apply(left, right, final)` takes
the two limiter input channels (float64 arrays of equal length) and returns
`(out_left, out_right, r)`, with r = 1.0 everywhere when `final` is false.
reference/stub_chain.py `render(..., mode=...)` returns twelve keys, KEYS
after Story 4.4 plus `master_gained` (the limiter input) and
`limiter_gain` (r); `master` and `output` are the limiter output;
`limiter_gain` is 1.0 at or past the session end.

Contract with arcani-tapdump: every form that writes taps writes twelve
files, the ten of Story 4.4 plus master_gained.f64 and limiter_gain.f64;
`--final` compiles in final mode.

Must-fail (decision 6): stub-chain-1s-beat-6.json with loudness_gain_db
replaced in a temp copy by 0.00 (limiter_constants.must_fail_gain): its
limiter input peaks near +6 dBFS, so the limiter acts and the assertion
fails. The committed fixture (-10.00 dB) is idle and passes. Rows
limiter-idle, true-peak, loudness-gain, reference-match through the
assertion call; the vector constants are cross-checked against them.
"""

import importlib
import json
import math
import struct
from fractions import Fraction
from pathlib import Path

import numpy as np
import pytest

import gain_common as gc
import preview_common as common
from assertions import row as table_row

LIMITER_ROW = "limiter-idle"
MATCH_ROW = "reference-match"
SAMPLE_RATES = gc.sample_rates()
MATCHED = ("output", "master", "master_gained", "limiter_gain")
REPORT_KEYS = ["name", "row", "threshold", "unit", "measured", "result", "note"]


def constants():
    return gc.vectors()["limiter_constants"]


def cases():
    return gc.vectors()["limiter_cases"]


def bits(x):
    return struct.unpack("<Q", struct.pack("<d", float(x)))[0]


def from_hex(text):
    return float.fromhex(text)


def ceiling():
    return from_hex(constants()["ceiling_hex"])


def assertion():
    try:
        return importlib.import_module("assertions.limiter")
    except ModuleNotFoundError as e:
        pytest.fail(f"tests/assertions/limiter.py does not exist (Story 4.5): {e}")


def reference_limiter():
    gc._repo_on_path()
    try:
        return importlib.import_module("reference.limiter")
    except ModuleNotFoundError as e:
        pytest.fail(f"reference/limiter.py does not exist (Story 4.5): {e}")


def with_gain_text(src, dst, text):
    """A copy of recipe src with the value text of loudness_gain_db replaced, other bytes kept."""
    raw = Path(src).read_bytes().decode("utf-8")
    key = '"loudness_gain_db": '
    at = raw.find(key)
    assert at >= 0, src
    start = at + len(key)
    end = start
    while raw[end] not in ",\r\n}":
        end += 1
    Path(dst).write_bytes((raw[:start] + text + raw[end:]).encode("utf-8"))
    return Path(dst)


def must_fail_copy(tmp_path):
    c = constants()
    return with_gain_text(gc.FIXTURES_VALID / c["must_fail_fixture"], Path(tmp_path) / c["must_fail_fixture"],
                          c["must_fail_gain"])


def harness_law(m_l, m_r, c):
    """Limiter, Law, harness copy: (p, acts, r, out_l, out_r), one binary64 operation per line."""
    a_l, a_r = abs(m_l), abs(m_r)
    p = a_l if a_l >= a_r else a_r
    acts = p > c
    r = c / p if acts else 1.0
    return p, acts, r, m_l * r, m_r * r


def harness_frames(gained, c):
    """The law on an interleaved limiter input: r per channel sample and the output."""
    left, right = gained[0::2], gained[1::2]
    p = np.maximum(np.abs(left), np.abs(right))
    acts = p > c
    r = np.ones_like(p)
    r[acts] = c / p[acts]
    rr = np.repeat(r, 2)
    return rr, gained * rr


def u64(x):
    return np.ascontiguousarray(x, dtype=np.float64).view(np.uint64)


# ------------------------------------------------------------ rows and constants (run now)


def test_row_limiter_idle_agrees_with_the_constants():
    r = table_row(LIMITER_ROW)
    c = constants()
    assert r.kind == "thresholds" and r.value == 0.0, r
    assert c["row"] == LIMITER_ROW
    assert c["unit"] == r.unit
    assert c["assertion"] == "limiter_idle"
    assert c["new_taps"] == ["master_gained", "limiter_gain"]
    # The must-fail gain is legal (row loudness-gain) and hash-excluded.
    g = table_row("loudness-gain")
    assert g.min <= float(c["must_fail_gain"]) <= g.max
    assert c["must_fail_fixture"] == gc.vectors()["true_peak_constants"]["final_fixture"]
    assert c["final_fixture_gain"] == gc.vectors()["true_peak_constants"]["final_fixture_gain"]
    text = (gc.FIXTURES_VALID / c["must_fail_fixture"]).read_text(encoding="utf-8")
    assert text.count(f'"loudness_gain_db": {c["final_fixture_gain"]},') == 1


def test_ceiling_is_the_binary64_nearest_the_true_peak_row():
    c = constants()
    v = table_row(c["ceiling_row"]).value
    assert c["ceiling_row"] == "true-peak"
    assert float(c["ceiling_db"]) == v
    C = ceiling()
    assert bits(C) == int(c["ceiling_bits"], 16)
    assert c["measure_ceiling"] == "inf"
    # Nearest: the exact value 10^(v/20) (25 digits in the vectors) is within
    # half an ulp of C, closer than either neighbour.
    ideal = Fraction(c["ceiling_ideal"])
    assert abs(Fraction(10.0 ** (v / 20.0)) - ideal) < Fraction(1, 10**15)
    here = abs(Fraction(C) - ideal)
    assert here < abs(Fraction(math.nextafter(C, 0.0)) - ideal)
    assert here < abs(Fraction(math.nextafter(C, 2.0)) - ideal)
    assert here <= Fraction(math.ulp(C)) / 2
    assert abs(C - math.pow(10.0, v / 20.0)) <= math.ulp(C)


def test_harness_law_gives_every_vector_case():
    C = ceiling()
    acting = 0
    for v in cases():
        c = C if v["mode"] == "final" else math.inf
        assert v["c_hex"] == (constants()["ceiling_hex"] if v["mode"] == "final" else "inf"), v["case"]
        m_l, m_r = from_hex(v["m_l_hex"]), from_hex(v["m_r_hex"])
        p, acts, r, out_l, out_r = harness_law(m_l, m_r, c)
        assert bits(p) == bits(from_hex(v["p_hex"])), v["case"]
        assert acts == (v["acts"] == "yes"), v["case"]
        assert bits(r) == int(v["r_bits"], 16) == bits(from_hex(v["r_hex"])), v["case"]
        assert bits(out_l) == int(v["out_l_bits"], 16) == bits(from_hex(v["out_l_hex"])), v["case"]
        assert bits(out_r) == int(v["out_r_bits"], 16) == bits(from_hex(v["out_r_hex"])), v["case"]
        peak = max(abs(out_l), abs(out_r))
        want = {"below": peak < C, "equal": peak == C, "above": peak > C,
                "above by 1 ulp": peak == math.nextafter(C, 2.0)}[v["peak_vs_c"]]
        assert want, v["case"]
        acting += acts
    assert acting == 5
    assert len(cases()) == 12
    # Must-fail for the harness: a law reading the left channel alone misses
    # clamp_right.
    row = [v for v in cases() if v["case"] == "clamp_right"][0]
    assert bits(harness_law(from_hex(row["m_l_hex"]), 0.0, C)[2]) != int(row["r_bits"], 16)


# ------------------------------------------------------------ tests/assertions/limiter.py


def test_assertion_passes_identical_arrays_with_measured_0():
    mod = assertion()
    r = table_row(LIMITER_ROW)
    assert mod.ROW == LIMITER_ROW
    gained = np.array([0.25, -0.5, 0.0, -0.0, 0.875, 0.125, -0.75, 0.5])
    ones = np.ones_like(gained)
    assert mod.reduced_samples(gained, gained.copy(), ones) == 0
    a = mod.check_limiter_idle(gained, gained.copy(), ones)
    assert list(a) == REPORT_KEYS, a
    assert a["name"] == constants()["assertion"]
    assert a["row"] == r.id and a["threshold"] == r.value and a["unit"] == r.unit
    assert a["measured"] == 0 and isinstance(a["measured"], int) and not isinstance(a["measured"], bool)
    assert a["result"] == "pass" and a["note"] == ""


def test_assertion_fails_one_changed_gain_or_output_bit():
    mod = assertion()
    gained = np.array([0.25, -0.5, 0.0, -0.0, 0.875, 0.125, -0.75, 0.5])
    ones = np.ones_like(gained)
    # One r changed fails with 1.
    r = ones.copy()
    r[3] = 0.5
    assert mod.reduced_samples(gained, gained, r) == 1
    a = mod.check_limiter_idle(gained, gained, r)
    assert a["result"] == "fail" and a["measured"] == 1, a
    # One output bit changed fails with 1.
    out = gained.copy()
    out[4] = math.nextafter(out[4], 2.0)
    assert mod.check_limiter_idle(out, gained, ones)["measured"] == 1
    # -0.0 against +0.0 fails with 1, both ways.
    out = gained.copy()
    out[2] = -0.0
    assert mod.check_limiter_idle(out, gained, ones)["measured"] == 1
    out = gained.copy()
    out[3] = 0.0
    assert mod.check_limiter_idle(out, gained, ones)["result"] == "fail"
    # Both channels of one frame, clamped, fail with 2.
    loud = gained.copy()
    loud[4] = 3.5  # frame 2 (3.5, 0.125) alone peaks above the ceiling
    rr, clamped = harness_frames(loud, ceiling())
    assert int(np.count_nonzero(rr != 1.0)) == 2
    assert mod.reduced_samples(clamped, loud, rr) == 2
    assert mod.check_limiter_idle(clamped, loud, rr)["measured"] == 2


def test_assertion_refuses_mismatched_or_odd_lengths_and_passes_empty():
    mod = assertion()
    x = np.zeros(8)
    with pytest.raises(ValueError):
        mod.check_limiter_idle(x, np.zeros(6), np.ones(8))
    with pytest.raises(ValueError):
        mod.check_limiter_idle(x, x, np.ones(6))
    with pytest.raises(ValueError):
        mod.reduced_samples(np.zeros(7), np.zeros(7), np.ones(7))
    empty = np.zeros(0)
    a = mod.check_limiter_idle(empty, empty, empty)
    assert a["result"] == "pass" and a["measured"] == 0


# ------------------------------------------------------------ reference/limiter.py


def test_reference_limiter_gives_every_vector_case_bit_for_bit():
    lim = reference_limiter()
    assert bits(lim.CEILING) == int(constants()["ceiling_bits"], 16)
    for v in cases():
        left = np.array([from_hex(v["m_l_hex"])])
        right = np.array([from_hex(v["m_r_hex"])])
        out_l, out_r, r = lim.apply(left, right, v["mode"] == "final")
        assert bits(r[0]) == int(v["r_bits"], 16), v["case"]
        assert bits(out_l[0]) == int(v["out_l_bits"], 16), v["case"]
        assert bits(out_r[0]) == int(v["out_r_bits"], 16), v["case"]
    # Every case in one call gives the same bits.
    final = [v for v in cases() if v["mode"] == "final"]
    left = np.array([from_hex(v["m_l_hex"]) for v in final])
    right = np.array([from_hex(v["m_r_hex"]) for v in final])
    out_l, out_r, r = lim.apply(left, right, True)
    assert [bits(x) for x in r] == [int(v["r_bits"], 16) for v in final]
    assert [bits(x) for x in out_l] == [int(v["out_l_bits"], 16) for v in final]
    # Measure mode: r 1.0 everywhere, the input unchanged.
    out_l, out_r, r = lim.apply(left, right, False)
    assert np.all(r == 1.0)
    assert np.array_equal(u64(out_l), u64(left)) and np.array_equal(u64(out_r), u64(right))


def test_reference_must_fail_render_acts_and_fails_the_assertion(tmp_path):
    sc = gc.stub_chain()
    mod = assertion()
    C = ceiling()
    recipe = must_fail_copy(tmp_path)
    fs = SAMPLE_RATES[-1]
    final = sc.render(recipe, fs, mode="final")
    assert tuple(sc.KEYS) == gc.TAP_KEYS
    assert set(final) == set(gc.TAP_KEYS)
    gained, r = final["master_gained"], final["limiter_gain"]
    # At 0.00 dB the limiter input is the join at unit gain.
    assert np.array_equal(u64(gained), u64((final["join"] * 1.0) * 1.0))
    assert np.max(np.abs(gained)) > 1.8
    assert np.array_equal(u64(final["output"]), u64(final["master"]))
    assert np.array_equal(u64(final["output"]), u64(gained * r))
    assert np.array_equal(u64(r[0::2]), u64(r[1::2]))
    want_r, want_out = harness_frames(gained, C)
    assert np.array_equal(u64(r), u64(want_r))
    assert np.array_equal(u64(final["output"]), u64(want_out))
    assert np.any(r < 1.0) and np.any(r == 1.0)
    assert np.max(np.abs(final["output"])) <= math.nextafter(C, 2.0)
    a = mod.check_limiter_idle(final["output"], gained, r)
    assert a["result"] == "fail" and a["measured"] > 0, a
    assert a["measured"] == int(np.count_nonzero((r != 1.0) | (u64(final["output"]) != u64(gained))))
    # In measure mode the same copy is idle.
    measure = sc.render(recipe, fs)
    assert np.all(measure["limiter_gain"] == 1.0)
    assert np.array_equal(u64(measure["output"]), u64(measure["master_gained"]))
    assert mod.check_limiter_idle(measure["output"], measure["master_gained"], measure["limiter_gain"])[
        "result"] == "pass"
    # Past the session end: every key +0.0, limiter_gain 1.0.
    n = gained.size // 2
    padded = sc.render(recipe, fs, frames=n + 64, mode="final")
    for key in gc.TAP_KEYS:
        tail = padded[key][2 * n:]
        if key == "limiter_gain":
            assert np.all(tail == 1.0), key
        else:
            assert not u64(tail).any(), key


def test_reference_final_fixture_is_idle_and_passes_the_assertion():
    sc = gc.stub_chain()
    mod = assertion()
    fs = SAMPLE_RATES[0]
    final = sc.render(gc.FIXTURES_VALID / constants()["must_fail_fixture"], fs, mode="final")
    assert np.all(final["limiter_gain"] == 1.0)
    assert np.array_equal(u64(final["output"]), u64(final["master_gained"]))
    a = mod.check_limiter_idle(final["output"], final["master_gained"], final["limiter_gain"])
    assert a["result"] == "pass" and a["measured"] == 0, a


# ------------------------------------------------------------ the engine against the reference


@pytest.fixture(scope="module")
def tapdump():
    return common.build("arcani-tapdump", common.TAPDUMP)


def dump_final(tapdump_exe, recipe, fs, out_dir):
    """Every tap and the output of `arcani-tapdump RECIPE fs OUT --final`: {key: float64 array}."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    r = common.run(tapdump_exe, [recipe, fs, out_dir, "--final"])
    assert r.returncode == 0, r.stdout + r.stderr
    out = {}
    for key in gc.TAP_KEYS:
        path = out_dir / f"{gc.TAP_FILES[key]}.f64"
        assert path.is_file(), f"arcani-tapdump wrote no {path.name} (Story 4.5: twelve files)"
        out[key] = np.fromfile(path, dtype="<f8").astype(np.float64)
        gc.unlink(path)
    return out


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_engine_must_fail_render_matches_the_reference(tapdump, tmp_path, fs):
    sc = gc.stub_chain()
    match = gc.reference_match()
    mod = assertion()
    table_row(MATCH_ROW)
    recipe = must_fail_copy(tmp_path)
    engine = dump_final(tapdump, recipe, fs, tmp_path / "dump")
    reference = sc.render(recipe, fs, mode="final")
    failed = []
    for key in MATCHED:
        assert engine[key].size == reference[key].size == 2 * fs, (key, engine[key].size)
        failed += [x for x in match.match_stereo(f"limiter {key} {fs}", engine[key], reference[key])
                   if x["result"] != "pass"]
    assert not failed, failed
    # The engine taps: one r per frame, out = master_gained * r, and the
    # Python assertion fails them.
    r = engine["limiter_gain"]
    assert np.array_equal(u64(r[0::2]), u64(r[1::2]))
    assert np.array_equal(u64(engine["output"]), u64(engine["master_gained"] * r))
    assert np.array_equal(u64(engine["output"]), u64(engine["master"]))
    assert np.any(r < 1.0)
    a = mod.check_limiter_idle(engine["output"], engine["master_gained"], r)
    assert a["result"] == "fail" and a["measured"] > 0, a
    # Must-fail for the match: the unlimited input is not the limiter output.
    assert any(x["result"] != "pass" for x in match.match_stereo("input vs output", engine["master_gained"],
                                                                 reference["output"]))


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_engine_final_fixture_taps_pass_the_assertion(tapdump, tmp_path, fs):
    mod = assertion()
    engine = dump_final(tapdump, gc.FIXTURES_VALID / constants()["must_fail_fixture"], fs, tmp_path / "dump")
    a = mod.check_limiter_idle(engine["output"], engine["master_gained"], engine["limiter_gain"])
    assert a["result"] == "pass" and a["measured"] == 0, a
    assert np.all(engine["limiter_gain"] == 1.0)
    assert json.loads((gc.FIXTURES_VALID / constants()["must_fail_fixture"]).read_text(encoding="utf-8"))[
        "loudness_gain_db"] == float(constants()["final_fixture_gain"])
