"""The transition list tool (Story 6.2, CAP-6 and CAP-7; spec kernel
`_bmad-output/specs/spec-6-2-listening-checklist/`, companion
`listening-checklist.md`, Transition list entries; design log 2026-11-01 (v)).

Contract with `tools/transition_list.py RECIPE [--json]`:

- It reads the recipe and lists every time a spot check must cover: the
  opening (the render start, 0 s), the opening end of a looping recipe (the
  join into the first body pass, `opening_s`), every loop seam k = 1 to M
  (`O + k * B`, docs/signal-spec.md, Loop, Frames), every gain ramp start
  and end of every schedule (theta_reference, gamma_pac, binaural, master;
  ramps in array order), and the ending (`length_s`). Rate cycles are not
  entries. Entries at the same time are all kept.
- `--json` prints one JSON object to stdout with exactly the keys
  `recipe` (the path as given), `length_s`, `window_s` (the row
  `spot-check-window`), `layers`, and `entries`. Each entry has exactly
  `kind` (`opening`, `opening_end`, `seam`, `ramp_start`, `ramp_end`,
  `ending`), `source` (`start`; `/loop/opening_s`; `/loop/body_s`;
  `/<schedule>/gain/ramps/<i>`; `/length_s`), `seconds` (the time in the
  recipe's binary64 arithmetic: a ramp end is `start_s + duration_s`),
  `frames` (`{"44100": n, "48000": n}`, the engine's frame at each native
  rate), and `window` (`[max(0, seconds - w), min(length_s, seconds + w)]`,
  w the row value; Audio, 2026-12-19), plus `seam` (k) on a seam entry.
  Entries are in time order.
- `layers` names each layer of the recipe, in the order theta_reference,
  gamma_pac, binaural, as `{"layer": ..., "name": ...}`, the name giving
  the carrier, the modulation type, and the rate (CLAUDE.md rule 5), read
  from the recipe.
- Without `--json` it prints a readable table: every entry on its own line
  with its kind and its time as `<seconds> s`, and every layer name.
- Exit 0 on success; 1 when the recipe file is missing or is not a JSON
  object with `length_s`, naming the file; 2 on a usage error.

Frames are checked against the pinned vectors (`loop_frames`,
`gain_fixture_ramps`, tests/data/signal_spec_vectors.json) and, for the
Story 6.2 fixture, against the CLI report's `loop` member from a preview
render. The window half-width is read from the row, never written here.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

import preview_common as common
from assertions import row as table_row

REPO_ROOT = Path(__file__).resolve().parents[2]
TOOL = REPO_ROOT / "tools" / "transition_list.py"
FIXTURE = REPO_ROOT / "tests" / "data" / "transition-list" / "ramps-fades-three-seams.json"
VALID = REPO_ROOT / "recipes" / "fixtures" / "valid"
RATES = (44100, 48000)
WINDOW_ROW = "spot-check-window"
TOP_KEYS = {"recipe", "length_s", "window_s", "layers", "entries"}
ENTRY_KEYS = {"kind", "source", "seconds", "frames", "window"}
KINDS = {"opening", "opening_end", "seam", "ramp_start", "ramp_end", "ending"}

# The Story 6.2 fixture: (kind, source, seconds, seam k or None), as a set
# because entries at one time may come in any order.
FIXTURE_EXPECTED = {
    ("opening", "start", 0.0, None),
    ("ramp_start", "/master/gain/ramps/0", 0.0, None),
    ("ramp_start", "/gamma_pac/gain/ramps/0", 60.0, None),
    ("ramp_end", "/gamma_pac/gain/ramps/0", 180.0, None),
    ("ramp_end", "/master/gain/ramps/0", 300.0, None),
    ("opening_end", "/loop/opening_s", 300.0, None),
    ("seam", "/loop/body_s", 540.0, 1),
    ("seam", "/loop/body_s", 780.0, 2),
    ("seam", "/loop/body_s", 1020.0, 3),
    ("ramp_start", "/master/gain/ramps/1", 900.0, None),
    ("ramp_end", "/master/gain/ramps/1", 1200.0, None),
    ("ending", "/length_s", 1200.0, None),
}


def window_s():
    r = table_row(WINDOW_ROW)
    assert r.kind == "thresholds" and r.unit == "s", r
    return r.value


def run_tool(*args, timeout=120):
    assert TOOL.is_file(), f"missing {TOOL} (Story 6.2)"
    return subprocess.run([sys.executable, str(TOOL), *[str(a) for a in args]], capture_output=True, text=True,
                          timeout=timeout, cwd=str(REPO_ROOT))


def listing(recipe):
    r = run_tool(recipe, "--json")
    assert r.returncode == 0, r.stdout + r.stderr
    return json.loads(r.stdout)


def vectors():
    return json.loads(common.VECTORS.read_text(encoding="utf-8"))


def seconds_text(x):
    x = float(x)
    return str(int(x)) if x == int(x) else repr(x)


def keyed(data):
    return {(e["kind"], e["source"], float(e["seconds"]), e.get("seam")) for e in data["entries"]}


# ------------------------------------------------------------ shape


def test_tool_is_standard_library_only():
    assert TOOL.is_file(), f"missing {TOOL} (Story 6.2)"
    text = TOOL.read_text(encoding="utf-8")
    for module in ("yaml", "numpy", "pytest", "requests"):
        assert f"import {module}" not in text and f"from {module}" not in text, module


def test_json_shape():
    data = listing(FIXTURE)
    assert set(data) == TOP_KEYS, sorted(data)
    assert data["recipe"] == str(FIXTURE)
    assert data["length_s"] == 1200
    assert data["window_s"] == window_s()
    for e in data["entries"]:
        want = ENTRY_KEYS | ({"seam"} if e.get("kind") == "seam" else set())
        assert set(e) == want, e
        assert e["kind"] in KINDS, e
        assert set(e["frames"]) == {str(fs) for fs in RATES}, e
        for n in e["frames"].values():
            assert isinstance(n, int) and not isinstance(n, bool) and n >= 0, e
        assert isinstance(e["window"], list) and len(e["window"]) == 2, e


# ------------------------------------------------------------ the Story 6.2 fixture (CAP-7)


def test_fixture_lists_every_transition():
    data = listing(FIXTURE)
    assert len(data["entries"]) == len(FIXTURE_EXPECTED), data["entries"]
    assert keyed(data) == FIXTURE_EXPECTED, sorted(keyed(data) ^ FIXTURE_EXPECTED, key=str)


def test_entries_are_in_time_order():
    times = [float(e["seconds"]) for e in listing(FIXTURE)["entries"]]
    assert times == sorted(times), times


def test_fixture_frames_are_seconds_times_rate():
    for e in listing(FIXTURE)["entries"]:
        for fs in RATES:
            assert e["frames"][str(fs)] == int(e["seconds"]) * fs, e


def test_windows_follow_the_row_and_clip_to_the_render():
    data = listing(FIXTURE)
    w = window_s()
    for e in data["entries"]:
        s = float(e["seconds"])
        assert e["window"] == [max(0.0, s - w), min(float(data["length_s"]), s + w)], e
    first = next(e for e in data["entries"] if e["kind"] == "opening")
    last = next(e for e in data["entries"] if e["kind"] == "ending")
    assert first["window"][0] == 0 and last["window"][1] == data["length_s"]


def test_must_fail_a_dropped_seam_is_caught():
    data = listing(FIXTURE)
    data["entries"] = [e for e in data["entries"] if not (e["kind"] == "seam" and e["seam"] == 2)]
    assert keyed(data) != FIXTURE_EXPECTED


@pytest.fixture(scope="module")
def render():
    return common.build("arcani-render", common.RENDER)


@pytest.mark.parametrize("fs", RATES)
@pytest.mark.parametrize("recipe", [FIXTURE, VALID / "loop-focus-no-cycle.json"], ids=lambda p: Path(p).stem)
def test_seams_match_the_cli_report(render, tmp_path, recipe, fs):
    wav, report = tmp_path / "preview.wav", tmp_path / "preview.report.json"
    r = common.run(render, [recipe, "--out", wav, "--report", report, "--rate", fs, "--preview"])
    assert r.returncode == 0, r.stdout + r.stderr
    loop = json.loads(report.read_text(encoding="utf-8"))["loop"]
    entries = listing(recipe)["entries"]
    seams = [e["frames"][str(fs)] for e in entries if e["kind"] == "seam"]
    assert seams == loop["seam_frames"], (seams, loop["seam_frames"])
    assert [e["seam"] for e in entries if e["kind"] == "seam"] == list(range(1, len(seams) + 1))
    (join,) = [e for e in entries if e["kind"] == "opening_end"]
    (end,) = [e for e in entries if e["kind"] == "ending"]
    assert join["frames"][str(fs)] == loop["opening_end_frame"]
    assert end["frames"][str(fs)] == loop["end_frame"]


# ------------------------------------------------------------ pinned vectors


LOOP_FIXTURES = sorted({r["fixture"] for r in vectors()["loop_frames"]})
GAIN_FIXTURES = sorted({r["fixture"] for r in vectors()["gain_fixture_ramps"]})


@pytest.mark.parametrize("fixture", LOOP_FIXTURES)
def test_loop_frames_match_the_vectors(fixture):
    entries = listing(VALID / fixture)["entries"]
    for v in (r for r in vectors()["loop_frames"] if r["fixture"] == fixture):
        fs = str(v["fs"])
        assert [str(e["frames"][fs]) for e in entries if e["kind"] == "seam"] == v["seam_frames"], (fixture, fs)
        (join,) = [e for e in entries if e["kind"] == "opening_end"]
        (end,) = [e for e in entries if e["kind"] == "ending"]
        assert str(join["frames"][fs]) == v["opening_end_frame"], (fixture, fs)
        assert str(end["frames"][fs]) == v["end_frame"], (fixture, fs)


@pytest.mark.parametrize("fixture", GAIN_FIXTURES)
def test_ramp_frames_match_the_vectors(fixture):
    entries = listing(VALID / fixture)["entries"]
    rows = [r for r in vectors()["gain_fixture_ramps"] if r["fixture"] == fixture]
    sources = {f"/{r['schedule']}/gain/ramps/{r['ramp']}" for r in rows}
    assert {e["source"] for e in entries if e["kind"].startswith("ramp_")} == sources, fixture
    for v in rows:
        fs = str(v["fs"])
        source = f"/{v['schedule']}/gain/ramps/{v['ramp']}"
        (start,) = [e for e in entries if e["kind"] == "ramp_start" and e["source"] == source]
        (end,) = [e for e in entries if e["kind"] == "ramp_end" and e["source"] == source]
        assert str(start["frames"][fs]) == v["start_frame"], (fixture, source, fs)
        assert str(end["frames"][fs]) == v["end_frame"], (fixture, source, fs)
        assert float(start["seconds"]) == float(v["start_s"])
        assert float(end["seconds"]) == float(v["start_s"]) + float(v["duration_s"])


def test_a_looping_recipe_with_no_opening_keeps_the_join_at_zero():
    entries = listing(VALID / "gain-end-fade-loop.json")["entries"]
    (join,) = [e for e in entries if e["kind"] == "opening_end"]
    assert float(join["seconds"]) == 0 and join["frames"] == {"44100": 0, "48000": 0}


def test_a_recipe_without_loop_or_ramps_lists_only_opening_and_ending():
    data = listing(VALID / "stub-chain-1s-beat-6.json")
    assert keyed(data) == {("opening", "start", 0.0, None), ("ending", "/length_s", float(data["length_s"]), None)}


def test_a_recipe_without_loop_has_no_join_or_seams():
    data = listing(VALID / "gain-master-fade.json")
    assert keyed(data) == {
        ("opening", "start", 0.0, None),
        ("ramp_start", "/binaural/gain/ramps/0", 0.0, None),
        ("ramp_end", "/binaural/gain/ramps/0", 0.01, None),
        ("ramp_start", "/master/gain/ramps/0", 120.0, None),
        ("ramp_end", "/master/gain/ramps/0", 420.0, None),
        ("ending", "/length_s", 480.0, None),
    }


STARTER_LAYERS = sorted(p.name for p in VALID.glob("starter-*-layers.json"))


@pytest.mark.parametrize("fixture", STARTER_LAYERS + ["loop-swell-theta-cycle.json", "binaural-cycle-sleep.json"])
def test_runs_on_rate_cycles_and_starter_layers(fixture):
    data = listing(VALID / fixture)
    kinds = [e["kind"] for e in data["entries"]]
    assert kinds[0] == "opening" and kinds[-1] == "ending", kinds
    assert all(e["kind"] in KINDS for e in data["entries"])
    assert len(data["layers"]) >= 1


# ------------------------------------------------------------ layer names (CLAUDE.md rules 2 and 5)


def names(recipe):
    layers = listing(recipe)["layers"]
    for item in layers:
        assert set(item) == {"layer", "name"} and isinstance(item["name"], str) and item["name"], item
    return [(item["layer"], item["name"]) for item in layers]


def test_layer_names_give_carrier_modulation_and_rate():
    got = names(FIXTURE)
    assert [layer for layer, _ in got] == ["theta_reference", "gamma_pac"], got
    theta, gamma = got[0][1], got[1][1]
    assert "450 Hz" in theta and "AM" in theta and "4 Hz" in theta, theta
    assert "250 Hz" in gamma and "AM" in gamma and "40 Hz" in gamma, gamma


def test_binaural_name_gives_both_carriers_and_the_beat_rate():
    got = dict(names(VALID / "gain-master-fade.json"))
    assert list(got) == ["theta_reference", "binaural"], got
    b = got["binaural"]
    assert "100 Hz" in b and "102 Hz" in b and "binaural beat" in b and "2 Hz" in b, b


def test_layer_names_follow_the_recipe_not_a_fixed_text():
    a = dict(names(FIXTURE))["theta_reference"]
    b = dict(names(VALID / "gain-master-fade.json"))["theta_reference"]
    assert "4 Hz" in a and "2 Hz" in b and a != b, (a, b)


# ------------------------------------------------------------ readable output and errors


def test_readable_output_lists_every_entry_and_layer():
    data = listing(FIXTURE)
    r = run_tool(FIXTURE)
    assert r.returncode == 0, r.stdout + r.stderr
    lines = r.stdout.splitlines()
    for e in data["entries"]:
        want = f"{seconds_text(e['seconds'])} s"
        assert any(e["kind"] in line and want in line for line in lines), (e["kind"], want, r.stdout)
    for item in data["layers"]:
        assert item["name"] in r.stdout, item


def test_missing_recipe_exits_1_naming_it(tmp_path):
    path = tmp_path / "no-such-recipe.json"
    r = run_tool(path, "--json")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "no-such-recipe.json" in r.stdout + r.stderr


def test_not_a_recipe_exits_1(tmp_path):
    for i, text in enumerate(("{length_s", "[]", '{"schema_version": "1.0"}')):
        path = tmp_path / f"bad-{i}.json"
        path.write_text(text, encoding="utf-8")
        r = run_tool(path, "--json")
        assert r.returncode == 1, (text, r.stdout + r.stderr)
        assert path.name in r.stdout + r.stderr


def test_usage_error_exits_2():
    r = run_tool()
    assert r.returncode == 2, r.stdout + r.stderr
