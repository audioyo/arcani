"""Analytic whole-session drift in exact arithmetic, and the 8 h session
length through the CLI (Story 5.1, decisions 3 and 4; docs/signal-spec.md,
Drift and Vectors: drift).

Drift, exact `Fraction` arithmetic, written here independently of
tools/signal_spec_vectors.py. For a frequency f (binary64) at fs the
increment is the Core rule, harness copy: q = (f * 2^64) / fs in binary64
(the multiply exact, the division rounded once), rounded to the nearest
integer, ties to even; 0 outside 0 <= f < fs / 2. The played error is
e(f) = |inc * fs / 2^64 - f|; the run T is length_s read as an exact
rational. Signals, in the order of the drift vectors:

- theta carrier, gamma carrier, binaural left carrier, and the binaural
  right carrier at the center rate (f_C = f_L + r, one binary64 addition):
  tau = e(f) * T / f, 0 at f = 0;
- theta rate, gamma rate: tau = (e(r) * T + s * P * e_P * T) / r;
- beat rate: tau = (|(inc_C - inc_L) * fs / 2^64 - r| * T + s * P * e_P * T) / r,
  0 at r = 0;
- each rate cycle: tau_P = e_P * T * P with e_P = |inc_P * fs / 2^64 - 1 / P|
  (exact 1 / P), inc_P from the binary64 q_P = 1.0 / P.

Without a cycle the s * P * e_P * T term is 0. The recipe drift is the
largest tau. The three drift fixtures equal the drift vectors exactly (every
increment, error, and timing error as a fraction). Every recipe under
recipes/ (recursively) that compiles in measure mode at a native rate (the
compile check is `arcani-tapdump RECIPE RATE OUT_DIR --output-only 0`, which
renders nothing) has a drift strictly below row drift-8h; the four
starter-*-layers fixtures and the 8 h fixture are among them. Must-fails,
doctored here: an increment offset pushes the 8 h fixture over the row; a
0 Hz signal has no drift.

Session length (range row session-length, decision 4): the 8 h fixture
compiles at both rates; copies with length_s 28800 + 1/44100 and
28800 + 1/48000 (binary64, written as Python repr text) are rejected by
arcani-render with exit 1, nothing written, and the stderr line
`rejected: parameter=/length_s value=<text> rule=range.max limit=<= 28800 s
(row session-length)`.

Tiny center beat rate (Story 6.1, decision 9; Epic 5 retro F11, Audio
option A): the `drift_tiny_beat` vectors equal this module's exact drift of
the inline recipe {length_s 28800, binaural carrier_left_hz 400,
beat_rate_hz 1e-8} at both rates (each signal's f, increment, played error,
phase error e(f) * T in cycles, and timing error, as exact fractions), and
each row's result is pass or fail against row drift-8h, read as above: the
beat rate fails (a phase error far below one cycle divided by a center rate
near 0 Hz) and both carriers pass. The case is inline, not a fixture: no
recipe under recipes/ has a beat rate strictly between 0 and 1e-6 Hz, where
the all-recipes test would fail on it. Row drift-8h is unchanged (1 ms).

The bound comes from row drift-8h and the length from row session-length;
no threshold or range is written here as a literal. The binary tests skip
only when cmake is not on PATH, or when Windows application control blocks
a binary.
"""

import json
import math
from fractions import Fraction
from pathlib import Path

import pytest

import preview_common as common
from assertions import row as table_row
from assertions.tables import load_tables

REPO_ROOT = common.REPO_ROOT
RECIPES = REPO_ROOT / "recipes"
VECTORS = json.loads(common.VECTORS.read_text(encoding="utf-8"))
DRIFT = VECTORS["drift_constants"]
FIXTURE_8H = DRIFT["fixture_8h"]
SAMPLE_RATES = [int(v) for v in load_tables()["sample-rates"].values]
STARTERS = ("starter-focus-layers.json", "starter-learn-layers.json", "starter-relax-layers.json",
            "starter-sleep-layers.json")
TWO_64 = 2 ** 64


def drift_bound_s():
    r = table_row("drift-8h")
    assert r.kind == "thresholds" and r.unit == "ms", r
    return Fraction(r.value_text) / 1000


def session_s():
    r = table_row("session-length")
    assert r.kind == "ranges" and r.unit == "h", r
    return float(r.max) * 3600.0


# ------------------------------------------------------------ exact drift


def increment(f, fs):
    """Core, Phase increment rule (harness copy)."""
    f = float(f)
    if not (0.0 <= f < fs / 2.0):
        return 0
    return round(f * 2.0 ** 64 / float(fs))


def played(inc, fs):
    return Fraction(inc * fs, TWO_64)


class Signal:
    def __init__(self, name, f, inc, error, tau, period_inc=None, period_error=None):
        self.name = name
        self.f = f
        self.inc = inc
        self.error = error
        self.tau = tau
        self.period_inc = period_inc
        self.period_error = period_error


def signals(recipe, fs, doctor=None):
    """Every increment-driven signal of a recipe dict at fs, in vector order.
    doctor = (signal name, offset in phase units) adds the offset to that
    signal's increment (a harness fault)."""
    def inc_of(name, f):
        i = increment(f, fs)
        if doctor is not None and doctor[0] == name:
            i += doctor[1]
        return i

    t_run = Fraction(recipe["length_s"])
    out = []

    def cycle(name, c):
        if c is None:
            return None
        p = float(c["period_s"])
        q = 1.0 / p
        ip = inc_of(name, q)
        ep = abs(played(ip, fs) - 1 / Fraction(p))
        return {"q": q, "inc": ip, "error": ep, "swing": Fraction(c["swing_hz"]), "period": Fraction(p),
                "tau": ep * t_run * Fraction(p)}

    def carrier(name, f):
        f = float(f)
        i = inc_of(name, f)
        e = abs(played(i, fs) - Fraction(f))
        tau = Fraction(0) if f == 0.0 else e * t_run / Fraction(f)
        out.append(Signal(name, f, i, e, tau))

    def with_cycle(name, r, i, center, c):
        term = Fraction(0) if c is None else c["swing"] * c["period"] * c["error"] * t_run
        tau = Fraction(0) if r == 0.0 else (center * t_run + term) / Fraction(r)
        out.append(Signal(name, r, i, center, tau, None if c is None else c["inc"],
                          None if c is None else c["error"]))
        if c is not None:
            out.append(Signal(f"{name} cycle", c["q"], c["inc"], c["error"], c["tau"], c["inc"], c["error"]))

    for layer, prefix in (("theta_reference", "theta"), ("gamma_pac", "gamma")):
        node = recipe.get(layer)
        if node is None:
            continue
        carrier(f"{prefix} carrier", node["carrier_hz"])
        r = float(node["rate_hz"])
        c = cycle(f"{prefix} rate cycle", node.get("rate_cycle"))
        i = inc_of(f"{prefix} rate", r)
        with_cycle(f"{prefix} rate", r, i, abs(played(i, fs) - Fraction(r)), c)
    b = recipe.get("binaural")
    if b is not None:
        f_l = float(b["carrier_left_hz"])
        r = float(b["beat_rate_hz"])
        f_c = f_l + r
        carrier("binaural left carrier", f_l)
        carrier("binaural right carrier at the center rate", f_c)
        inc_l = out[-2].inc
        inc_c = out[-1].inc
        c = cycle("beat rate cycle", b.get("beat_rate_cycle"))
        with_cycle("beat rate", r, inc_c - inc_l, abs(played(inc_c - inc_l, fs) - Fraction(r)), c)
    return out


def recipe_drift(sigs):
    """(worst tau, name of the first signal reaching it); (0, None) without a signal."""
    worst, name = Fraction(0), None
    for s in sigs:
        if s.tau > worst:
            worst, name = s.tau, s.name
    return worst, name


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fixture(name):
    return load(common.FIXTURES_VALID / name)


def none_or(value, convert):
    return "none" if value is None else convert(value)


# ------------------------------------------------------------ without a binary


def test_drift_constants_name_the_three_fixtures():
    assert DRIFT["fixture_8h"] == "drift-8h-all-layers.json"
    assert DRIFT["fixture_8h"] in DRIFT["fixtures"]
    assert len(DRIFT["fixtures"]) == 3
    for name in DRIFT["fixtures"]:
        assert (common.FIXTURES_VALID / name).is_file(), name
    assert float(fixture(FIXTURE_8H)["length_s"]) == session_s()


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_exact_drift_equals_every_drift_vector(fs):
    rows = [r for r in VECTORS["drift"] if r["fs"] == fs]
    assert rows
    by_fixture = {}
    for r in rows:
        by_fixture.setdefault(r["fixture"], []).append(r)
    assert set(by_fixture) == set(DRIFT["fixtures"]), sorted(by_fixture)
    for name, want in by_fixture.items():
        recipe = fixture(name)
        got = signals(recipe, fs)
        assert [s.name for s in got] == [r["signal"] for r in want], name
        for s, r in zip(got, want):
            w = (name, fs, s.name)
            assert Fraction(r["run_s"]) == Fraction(recipe["length_s"]), w
            assert float.fromhex(r["f_hex"]) == s.f, w
            assert int(r["inc"]) == s.inc, w
            assert Fraction(r["error_exact"]) == s.error, w
            assert r["period_inc"] == none_or(s.period_inc, str), w
            assert r["period_error_exact"] == none_or(s.period_error, str), w
            assert Fraction(r["timing_exact"]) == s.tau, w
            assert math.isclose(float(r["timing_s"]), float(s.tau), rel_tol=1e-5, abs_tol=0.0) or s.tau == 0, w


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_exact_worst_signal_equals_the_drift_worst_vectors(fs):
    rows = [r for r in VECTORS["drift_worst"] if r["fs"] == fs]
    assert {r["fixture"] for r in rows} == set(DRIFT["fixtures"])
    for r in rows:
        sigs = signals(fixture(r["fixture"]), fs)
        worst, name = recipe_drift(sigs)
        assert len(sigs) == r["signals"], r["fixture"]
        assert name == r["worst_signal"], (r["fixture"], name)
        assert worst == Fraction(r["timing_exact"]), r["fixture"]
        assert worst < drift_bound_s(), r["fixture"]


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_a_0_hz_signal_has_no_drift(fs):
    assert increment(0.0, fs) == 0
    sigs = signals(fixture("binaural-beat-0.json"), fs)
    beat = [s for s in sigs if s.name == "beat rate"]
    assert len(beat) == 1 and beat[0].inc == 0 and beat[0].tau == 0, [(s.name, s.inc, s.tau) for s in sigs]
    # A 0 Hz binaural left carrier (row binaural-carrier allows 0): no drift.
    copy = fixture("binaural-beat-0.json")
    copy["binaural"]["carrier_left_hz"] = 0
    copy["binaural"]["beat_rate_hz"] = 0
    zero = [s for s in signals(copy, fs) if s.name == "binaural left carrier"]
    assert len(zero) == 1 and zero[0].inc == 0 and zero[0].tau == 0
    # A recipe without a layer has no signal and no drift.
    assert recipe_drift(signals({"length_s": 1}, fs)) == (Fraction(0), None)


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_must_fail_a_doctored_increment_pushes_the_8h_fixture_over_the_row(fs):
    bound = drift_bound_s()
    recipe = fixture(FIXTURE_8H)
    t_run = Fraction(recipe["length_s"])
    assert recipe_drift(signals(recipe, fs))[0] < bound
    theta = recipe["theta_reference"]
    # A carrier error of twice the bound over the run, in phase units.
    err = 2 * bound * Fraction(theta["carrier_hz"]) / t_run
    offset = math.ceil(err * TWO_64 / fs)
    worst, name = recipe_drift(signals(recipe, fs, ("theta carrier", offset)))
    assert worst >= bound and name == "theta carrier", (worst, name)
    # A cycle increment error that moves the theta curve by twice the bound.
    p = Fraction(theta["rate_cycle"]["period_s"])
    offset = math.ceil(2 * bound / (t_run * p) * TWO_64 / fs)
    worst, name = recipe_drift(signals(recipe, fs, ("theta rate cycle", offset)))
    assert worst >= bound, (worst, name)


# ------------------------------------------------------------ tiny center beat rate (Story 6.1)

TINY_BEAT_RECIPE = {"length_s": 28800, "binaural": {"carrier_left_hz": 400, "beat_rate_hz": 1e-8}}


def test_row_drift_8h_is_unchanged():
    r = table_row("drift-8h")
    assert r.kind == "thresholds" and r.unit == "ms" and Fraction(r.value_text) == 1, r


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_tiny_center_beat_rate_vectors_equal_the_exact_drift(fs):
    bound = drift_bound_s()
    rows = [r for r in VECTORS["drift_tiny_beat"] if r["fs"] == fs]
    got = signals(TINY_BEAT_RECIPE, fs)
    assert [s.name for s in got] == [r["signal"] for r in rows], [s.name for s in got]
    t_run = Fraction(TINY_BEAT_RECIPE["length_s"])
    for s, r in zip(got, rows):
        w = (fs, s.name)
        assert r["case"] == "tiny center beat rate", w
        assert Fraction(r["run_s"]) == t_run, w
        assert float.fromhex(r["f_hex"]) == s.f, w
        assert int(r["inc"]) == s.inc, w
        assert Fraction(r["error_exact"]) == s.error, w
        assert Fraction(r["phase_exact"]) == s.error * t_run, w
        assert Fraction(r["timing_exact"]) == s.tau, w
        assert math.isclose(float(r["timing_s"]), float(s.tau), rel_tol=1e-5, abs_tol=0.0), w
        assert math.isclose(float(r["phase_cycles"]), float(s.error * t_run), rel_tol=1e-5, abs_tol=0.0), w
        assert r["row"] == "drift-8h", w
        assert r["result"] == ("pass" if s.tau < bound else "fail"), w


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_tiny_center_beat_rate_fails_the_row_and_its_carriers_pass(fs):
    bound = drift_bound_s()
    by_name = {s.name: s for s in signals(TINY_BEAT_RECIPE, fs)}
    beat = by_name["beat rate"]
    assert beat.tau >= bound, float(beat.tau)
    assert beat.error * Fraction(TINY_BEAT_RECIPE["length_s"]) < 1, "the phase error is far below one cycle"
    for name in ("binaural left carrier", "binaural right carrier at the center rate"):
        assert by_name[name].tau < bound, (name, float(by_name[name].tau))
    rows = {r["signal"]: r["result"] for r in VECTORS["drift_tiny_beat"] if r["fs"] == fs}
    assert rows == {"binaural left carrier": "pass", "binaural right carrier at the center rate": "pass",
                    "beat rate": "fail"}, rows


def test_no_recipe_has_a_tiny_nonzero_beat_rate():
    found = []
    for path in sorted(RECIPES.rglob("*.json")):
        try:
            data = load(path)
        except (ValueError, UnicodeDecodeError):
            continue
        b = data.get("binaural") if isinstance(data, dict) else None
        r = b.get("beat_rate_hz") if isinstance(b, dict) else None
        if isinstance(r, (int, float)) and not isinstance(r, bool) and 0 < r < 1e-6:
            found.append(str(path.relative_to(REPO_ROOT)))
    assert found == [], found


# ------------------------------------------------------------ binaries


@pytest.fixture(scope="module")
def tapdump():
    return common.build("arcani-tapdump", common.TAPDUMP)


@pytest.fixture(scope="module")
def render():
    return common.build("arcani-render", common.RENDER)


def compiles(tapdump, path, fs, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    r = common.run(tapdump, [path, fs, out_dir, "--output-only", 0], timeout=120)
    assert r.returncode in (0, 1), (path, r.returncode, r.stdout + r.stderr)
    return r.returncode == 0


def test_every_compile_accepted_recipe_is_under_the_row_at_both_rates(tapdump, tmp_path):
    bound = drift_bound_s()
    files = sorted(p for p in RECIPES.rglob("*.json") if p.is_file())
    assert files
    accepted = set()
    failed = []
    for i, path in enumerate(files):
        for fs in SAMPLE_RATES:
            if not compiles(tapdump, path, fs, tmp_path / f"c{i}-{fs}"):
                continue
            worst, name = recipe_drift(signals(load(path), fs))
            accepted.add((path.name, fs))
            if not worst < bound:
                failed.append(f"{path.relative_to(REPO_ROOT)} at {fs} Hz: {name} {float(worst)} s")
    assert not failed, failed
    for fs in SAMPLE_RATES:
        for name in STARTERS + tuple(DRIFT["fixtures"]):
            assert (name, fs) in accepted, (name, fs)


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_exactly_8_hours_compiles(tapdump, tmp_path, fs):
    assert compiles(tapdump, common.FIXTURES_VALID / FIXTURE_8H, fs, tmp_path / "c")


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_one_sample_longer_than_8_hours_is_rejected_by_the_cli(render, tmp_path, fs):
    r = table_row("session-length")
    limit_s = session_s()
    assert limit_s == int(limit_s)
    longer = limit_s + 1.0 / fs
    assert longer > limit_s
    value = repr(longer)
    source = (common.FIXTURES_VALID / FIXTURE_8H).read_text(encoding="utf-8")
    member = f'"length_s": {int(limit_s)},'
    assert source.count(member) == 1, member
    path = tmp_path / "longer.json"
    path.write_text(source.replace(member, f'"length_s": {value},'), encoding="utf-8", newline="\n")
    assert json.loads(path.read_text(encoding="utf-8"))["length_s"] == longer
    out = tmp_path / "out"
    out.mkdir()
    res = common.run(render, [path, "--out", out / "x.wav", "--rate", fs], timeout=120)
    assert res.returncode == 1, res.stdout + res.stderr
    want = f"rejected: parameter=/length_s value={value} rule=range.max limit=<= {int(limit_s)} s (row {r.id})"
    assert want in res.stderr.splitlines(), res.stderr
    assert list(out.iterdir()) == []
