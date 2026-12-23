"""tools/transition_list.py: the transition list a 44.1 kHz spot check
covers (Story 6.2, CAP-6 and CAP-7; spec
_bmad-output/specs/spec-6-2-listening-checklist/, listening-checklist.md,
Transition list entries; docs/signal-spec.md, Loop, Frames and Gain ramps,
Ramp frames).

Contract:

    uv run python tools/transition_list.py RECIPE [--json]

- Standard library only; it reads the recipe JSON and the spot check window
  row `spot-check-window` (tests/tables/thresholds.tsv, unit s; Audio,
  2026-12-19: 10 s before to 10 s after each entry). It never runs the
  engine or the renderer.
- Default stdout: a readable table, one line per entry in list order, each
  line holding the entry's kind, its source (when not empty), its seconds,
  and its frames at 44100 and 48000 Hz as decimal integers. A ramp line of a
  layer names the layer by carrier, modulation type, and rate read from the
  recipe (CLAUDE.md rule 5). The table has a header row; its `Seconds` column
  holds the entry's seconds, its `Frame at 44100 Hz` and `Frame at 48000 Hz`
  columns hold frame_44100 and frame_48000, and its `Spot check (s)` column
  holds `<window_start_s> to <window_end_s>`, the same numbers as --json. The
  `Layer that ramps` cell of a master ramp says `every layer` and names no
  single layer.
- The line that heads that table starts `Transitions (spot check: <W> s before
  to <W> s after`, W the row value (window_s of --json).
- Before the transitions (the line starting `Transitions`), a line `Layers:`
  heads a table with exactly one row per layer the recipe has, whether or not
  the layer has a gain ramp: the layer (theta reference, gamma PAC, binaural)
  in the first cell, its name in the second, every value from the recipe:
    theta reference  `<carrier_hz> Hz`, AM, `<rate_hz> Hz`, the envelope
                     shape, `<am_depth_percent> percent`
    gamma PAC        the same with the coupling in place of the shape:
                     `uncoupled`; or `smooth swell` with
                     `phase <coupling_phase_deg> degrees`; or
                     `<burst-width> ms bursts` (range row `burst-width`)
                     with the same phase text
    binaural         `<carrier_left_hz> Hz`, no modulation, beat rate
                     `<beat_rate_hz> Hz`
  A rate that follows a cycle also has `<rate - swing> to <rate + swing> Hz`
  and `every <period_s> s`; a fixed rate does not mention a cycle.
- `--json`: one JSON object on stdout with at least `recipe` (RECIPE as
  given), `length_s`, `window_s` (the row value), and `entries`, a list of
  objects with exactly the keys `kind`, `source`, `seconds`, `frame_44100`,
  `frame_48000`, `window_start_s`, `window_end_s`.
- Kinds and sources (JSON Pointers into the recipe):
    opening      ""                  0 s, frame 0
    opening_end  "/loop/opening_s"   looping recipes only, also when opening_s is 0;
                                     frame O = seconds_to_samples(opening_s, fs)
    seam         "/loop/body_s"      k = 1 to M: seconds opening_s + k * body_s,
                                     frame O + k * B (equals report loop.seam_frames)
    ramp_start   "/<s>/gain/ramps/<i>"  seconds start_s, frame n0 = seconds_to_samples(start_s, fs)
    ramp_end     "/<s>/gain/ramps/<i>"  seconds start_s + duration_s (one binary64 sum),
                                     frame n0 + L, L = seconds_to_samples(duration_s, fs)
    ending       "/length_s"         seconds length_s, frame N
  with <s> each of theta_reference, gamma_pac, binaural, master that has a
  `gain` member. Rate cycles are not entries.
- Order: by seconds; entries at the same time are all kept, ordered opening,
  then ramp entries (schedule order theta_reference, gamma_pac, binaural,
  master; then ramp index; a ramp's start before its end), then opening_end,
  then seams, then ending.
- Window: window_start_s = max(0, seconds - W), window_end_s =
  min(length_s, seconds + W), W the row value.
- Exit codes: 0 listed; 1 a recipe the tool cannot read (missing file, not
  JSON, not an object, a needed field missing or not a number, a loop body
  not above 0, a gain member not of its shape) or whose list would be wrong
  (a ramp start below 0 s, a loop opening or body that is not a multiple of
  0.25 s, a ramp ending after length_s, a length_s that gives different seam
  counts at 44100 and 48000 Hz), with one stderr line starting
  `transition_list: ` and nothing on stdout; 2 a usage error.

Independent truth: the fixture's list is written here by hand from the
spec's expected list; its seam frames are checked against arcani-render's
own report (`--preview`, both rates, about 570 s of audio each, a few
seconds of CPU); the ramp and loop frames of the gain and loop fixtures are
checked against the pinned vectors (tests/data/signal_spec_vectors.json,
`gain_fixture_ramps` and `loop_frames`).

The fixture lives at tests/fixtures/transition_list/transition-list-learn.json,
outside recipes/fixtures/, so the recipe hash vectors and the fixture folder
verdict are unchanged.

Must-fails, doctored here: the tool's own list with a seam dropped, a seam
one frame late, two tied entries swapped, and a window not clipped, and a
report with a seam one frame late, each caught. Each recipe rejected because
its list would be wrong has a twin that differs only in the bad value and is
listed, so no other defect can explain the rejection.

The render tests skip only when cmake is not on PATH, or when Windows
application control blocks a binary.
"""

import ast
import copy
import json
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

import preview_common as common
from assertions import row as table_row

REPO_ROOT = common.REPO_ROOT
TOOL = REPO_ROOT / "tools" / "transition_list.py"
FIXTURE = REPO_ROOT / "tests" / "fixtures" / "transition_list" / "transition-list-learn.json"
FIXTURE_ARG = FIXTURE.relative_to(REPO_ROOT).as_posix()
WINDOW_ROW = "spot-check-window"
SAMPLE_RATES = (44100, 48000)
KINDS = ("opening", "opening_end", "seam", "ramp_start", "ramp_end", "ending")
ENTRY_KEYS = {"kind", "source", "seconds", "frame_44100", "frame_48000", "window_start_s", "window_end_s"}
SCHEDULES = ("theta_reference", "gamma_pac", "binaural", "master")
GAIN_FIXTURES = ("gain-ramp-in-loop.json", "gain-layer-ramp-10min.json", "gain-master-fade.json",
                 "gain-end-fade-loop.json")
LOOP_FIXTURES = ("loop-swell-theta-cycle.json", "loop-bursts-theta-cycle.json", "loop-focus-no-cycle.json")

LAYER_LABELS = {"theta_reference": "theta reference", "gamma_pac": "gamma PAC", "binaural": "binaural"}
SHAPES = {"sine": "sine", "sawtooth": "sawtooth", "reverse_saw": "reverse saw", "smoothed_on_off": "smoothed on off"}

THETA = "/theta_reference/gain/ramps/0"
GAMMA = "/gamma_pac/gain/ramps/0"
MASTER = "/master/gain/ramps/0"

# The spec's expected list for the fixture (listening-checklist.md, Test
# fixture), in time order: (seconds, kind, source).
FIXTURE_EXPECTED = [
    (0, "opening", ""),
    (0, "ramp_start", THETA),
    (60, "ramp_start", GAMMA),
    (240, "ramp_end", GAMMA),
    (300, "ramp_end", THETA),
    (300, "opening_end", "/loop/opening_s"),
    (540, "seam", "/loop/body_s"),
    (780, "seam", "/loop/body_s"),
    (900, "ramp_start", MASTER),
    (1020, "seam", "/loop/body_s"),
    (1200, "ramp_end", MASTER),
    (1200, "ending", "/length_s"),
]


# ------------------------------------------------------------ helpers


def tool(args, timeout=60):
    assert TOOL.is_file(), f"missing {TOOL} (Story 6.2 transition list tool)"
    return subprocess.run([sys.executable, str(TOOL), *[str(a) for a in args]], cwd=REPO_ROOT,
                          capture_output=True, text=True, timeout=timeout)


def listed(recipe):
    r = tool([recipe, "--json"])
    assert r.returncode == 0, f"exit {r.returncode}: {r.stderr}"
    return json.loads(r.stdout)


def window_s():
    r = table_row(WINDOW_ROW)
    assert r.kind == "thresholds" and r.unit == "s", r
    assert r.value > 0, r
    return r.value


def s2s(t, fs):
    """docs/signal-spec.md, Core, Seconds-to-samples rule: t * fs in binary64,
    then the nearest integer, ties to even (Python round on a float)."""
    x = float(t) * fs
    return round(x)


def valid(name):
    return common.FIXTURES_VALID / name


def vectors():
    return json.loads(common.VECTORS.read_text(encoding="utf-8"))


def fixture_want():
    return [{"kind": k, "source": src, "seconds": float(t),
             "frame_44100": s2s(t, 44100), "frame_48000": s2s(t, 48000)} for t, k, src in FIXTURE_EXPECTED]


def list_problems(entries, want):
    """Differences between the tool's entries and a wanted list of
    {kind, source, seconds, frame_44100, frame_48000}, in order."""
    p = []
    if len(entries) != len(want):
        p.append(f"{len(entries)} entries, want {len(want)}")
    for i, (got, w) in enumerate(zip(entries, want)):
        for key, value in w.items():
            if got.get(key) != value or type(got.get(key)) is bool:
                p.append(f"entry {i} {key}: {got.get(key)!r}, want {value!r}")
    return p


def window_problems(doc):
    w = window_s()
    length = float(doc["length_s"])
    p = []
    for i, e in enumerate(doc["entries"]):
        want = (max(0.0, e["seconds"] - w), min(length, e["seconds"] + w))
        if (e["window_start_s"], e["window_end_s"]) != want:
            p.append(f"entry {i} window ({e['window_start_s']}, {e['window_end_s']}), want {want}")
    return p


def report_problems(report, entries, fs):
    loop = report["loop"]
    by_kind = {k: [e[f"frame_{fs}"] for e in entries if e["kind"] == k] for k in KINDS}
    p = []
    if by_kind["opening_end"] != [loop["opening_end_frame"]]:
        p.append(f"opening end {by_kind['opening_end']}, report {loop['opening_end_frame']}")
    if by_kind["seam"] != loop["seam_frames"]:
        p.append(f"seams {by_kind['seam']}, report {loop['seam_frames']}")
    if by_kind["ending"] != [loop["end_frame"]]:
        p.append(f"ending {by_kind['ending']}, report {loop['end_frame']}")
    return p


def number_text(x):
    x = float(x)
    return str(int(x)) if x.is_integer() else repr(x)


def hz(x):
    """A regex for `<x> Hz` not preceded by another digit or a point."""
    return re.compile(r"(?<![\d.])" + re.escape(number_text(x)) + r"\s*Hz")


def readable_lines(recipe):
    r = tool([recipe])
    assert r.returncode == 0, f"exit {r.returncode}: {r.stderr}"
    return r.stdout.splitlines()


def transitions_at(lines):
    at = [i for i, line in enumerate(lines) if line.startswith("Transitions")]
    assert len(at) == 1, f"{len(at)} lines start with Transitions"
    return at[0]


def table_cells(lines):
    """(header, rows) of the one table in lines, each a list of cell texts."""
    cells = [[c.strip() for c in line.strip()[1:-1].split("|")] for line in lines if line.startswith("|")]
    assert len(cells) >= 2 and all(re.fullmatch(r"-+", c) for c in cells[1]), f"no table: {lines}"
    assert all(len(row) == len(cells[0]) for row in cells), cells
    return cells[0], cells[2:]


def layer_rows(recipe):
    """[(first cell, second cell)] of the Layers table, between its heading and the transitions."""
    lines = readable_lines(recipe)
    assert lines.count("Layers:") == 1, lines
    start, end = lines.index("Layers:"), transitions_at(lines)
    assert start < end, "the Layers table is not before the transitions"
    return [tuple(row[:2]) for row in table_cells(lines[start + 1:end])[1]]


def layer_text(recipe, layer):
    """The name of one layer in the Layers table."""
    found = [text for label, text in layer_rows(recipe) if label == LAYER_LABELS[layer]]
    assert len(found) == 1, (layer, found)
    return found[0]


def amount(x, unit):
    """A regex for `<x> <unit>` as a whole number and a whole unit."""
    return re.compile(r"(?<![\d.])" + re.escape(number_text(x)) + rf"\s*{unit}\b")


def exact(x):
    """A recipe number as the decimal it is written as, so a sum has no binary64 noise."""
    return Fraction(str(x))


def write_recipe(tmp_path, recipe, name="r.json"):
    path = tmp_path / name
    path.write_text(json.dumps(recipe), encoding="utf-8")
    return path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ------------------------------------------------------------ the tool itself


def test_tool_uses_the_standard_library_only():
    assert TOOL.is_file(), f"missing {TOOL} (Story 6.2 transition list tool)"
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "a relative import"
            names.add(node.module.split(".")[0])
    outside = sorted(n for n in names if n not in sys.stdlib_module_names and n != "__future__")
    assert outside == [], f"imports outside the standard library: {outside}"


def test_spot_check_window_row():
    window_s()
    assert table_row(WINDOW_ROW).source.strip(), "the row cites no source"


# ------------------------------------------------------------ the fixture (CAP-7)


def test_fixture_list_equals_the_spec_expected_list():
    doc = listed(FIXTURE_ARG)
    assert not list_problems(doc["entries"], fixture_want()), list_problems(doc["entries"], fixture_want())


def test_fixture_json_shape():
    doc = listed(FIXTURE_ARG)
    assert {"recipe", "length_s", "window_s", "entries"} <= set(doc), list(doc)
    assert doc["recipe"] == FIXTURE_ARG
    assert doc["length_s"] == 1200
    assert doc["window_s"] == window_s()
    for e in doc["entries"]:
        assert set(e) == ENTRY_KEYS, e
        assert e["kind"] in KINDS, e
        assert isinstance(e["source"], str)
        for fs in SAMPLE_RATES:
            assert type(e[f"frame_{fs}"]) is int, e
        for key in ("seconds", "window_start_s", "window_end_s"):
            assert isinstance(e[key], (int, float)) and not isinstance(e[key], bool), e


def test_fixture_entries_are_in_time_order():
    entries = listed(FIXTURE_ARG)["entries"]
    seconds = [e["seconds"] for e in entries]
    assert seconds == sorted(seconds)
    for fs in SAMPLE_RATES:
        frames = [e[f"frame_{fs}"] for e in entries]
        assert frames == sorted(frames), fs


def test_fixture_ties_are_all_kept_in_the_pinned_order():
    entries = listed(FIXTURE_ARG)["entries"]
    at = {}
    for e in entries:
        at.setdefault(e["seconds"], []).append((e["kind"], e["source"]))
    assert at[0] == [("opening", ""), ("ramp_start", THETA)]
    assert at[300] == [("ramp_end", THETA), ("opening_end", "/loop/opening_s")]
    assert at[1200] == [("ramp_end", MASTER), ("ending", "/length_s")]


def test_fixture_windows_are_clipped_to_the_render():
    doc = listed(FIXTURE_ARG)
    assert not window_problems(doc), window_problems(doc)
    w = window_s()
    first, last = doc["entries"][0], doc["entries"][-1]
    assert (first["window_start_s"], first["window_end_s"]) == (0.0, w)
    assert (last["window_start_s"], last["window_end_s"]) == (1200 - w, 1200)
    seam = next(e for e in doc["entries"] if e["kind"] == "seam")
    assert seam["window_end_s"] - seam["window_start_s"] == 2 * w


def test_fixture_readable_table_matches_the_json():
    entries = listed(FIXTURE_ARG)["entries"]
    r = tool([FIXTURE_ARG])
    assert r.returncode == 0, r.stderr
    assert chr(0x2014) not in r.stdout, "em dash in the table"
    lines = r.stdout.splitlines()
    pos = -1
    for e in entries:
        found = None
        for i in range(pos + 1, len(lines)):
            line = lines[i]
            tokens = set(re.findall(r"[^\s|,]+", line))
            if (e["kind"] in tokens and (not e["source"] or e["source"] in line)
                    and str(e["frame_44100"]) in tokens and str(e["frame_48000"]) in tokens):
                found = i
                break
        assert found is not None, f"no table line after line {pos} for {e}"
        pos = found


@pytest.mark.parametrize("recipe", [FIXTURE, valid("gain-master-fade.json"), valid("loop-focus-no-cycle.json")],
                         ids=lambda p: p.stem)
def test_readable_seconds_and_spot_checks_equal_the_json(recipe):
    """By column, so a frame or a layer name cannot stand in for a time. The
    three recipes give whole, 0.01 s, and 0.25 s times."""
    doc = listed(recipe)
    lines = readable_lines(recipe)
    header, rows = table_cells(lines[transitions_at(lines) + 1:])
    seconds, spot = header.index("Seconds"), header.index("Spot check (s)")
    assert not window_problems(doc), window_problems(doc)
    assert len(rows) == len(doc["entries"])
    for row, e in zip(rows, doc["entries"]):
        assert float(row[seconds]) == e["seconds"], (row, e)
        ends = row[spot].split(" to ")
        assert len(ends) == 2, row
        assert [float(x) for x in ends] == [e["window_start_s"], e["window_end_s"]], (row, e)


@pytest.mark.parametrize("recipe", [FIXTURE, valid("gain-master-fade.json")], ids=lambda p: p.stem)
def test_readable_frame_columns_equal_the_json(recipe):
    """By column, so the frames of the two rates cannot trade places."""
    entries = listed(recipe)["entries"]
    lines = readable_lines(recipe)
    header, rows = table_cells(lines[transitions_at(lines) + 1:])
    for fs in SAMPLE_RATES:
        assert header.count(f"Frame at {fs} Hz") == 1, header
        column = header.index(f"Frame at {fs} Hz")
        assert [row[column] for row in rows] == [str(e[f"frame_{fs}"]) for e in entries], fs


def heading_window(lines):
    """(before, after) seconds of the line that heads the transitions table."""
    line = lines[transitions_at(lines)]
    m = re.match(r"Transitions \(spot check: ([\d.]+) s before to ([\d.]+) s after\b", line)
    assert m, line
    return float(m[1]), float(m[2])


def test_readable_heading_states_the_window():
    w = listed(FIXTURE_ARG)["window_s"]
    assert heading_window(readable_lines(FIXTURE_ARG)) == (w, w)


def test_readable_heading_follows_the_window_row(tmp_path):
    """A copy of the tool beside a table with another window, so a number typed into the heading is caught."""
    other = window_s() + 2.5
    copied = tmp_path / "tools" / TOOL.name
    copied.parent.mkdir()
    shutil.copyfile(TOOL, copied)
    tables = tmp_path / "tests" / "tables"
    shutil.copytree(REPO_ROOT / "tests" / "tables", tables)
    path = tables / "thresholds.tsv"
    text, n = re.subn(rf"^{WINDOW_ROW}\t[^\t]+", f"{WINDOW_ROW}\t{other}", path.read_text(encoding="utf-8"), flags=re.M)
    assert n == 1, n
    path.write_text(text, encoding="utf-8", newline="\n")
    out = []
    for flags in ([], ["--json"]):
        r = subprocess.run([sys.executable, str(copied), str(FIXTURE), *flags], capture_output=True, text=True,
                           timeout=60)
        assert r.returncode == 0, r.stderr
        out.append(r.stdout)
    assert json.loads(out[1])["window_s"] == other
    assert heading_window(out[0].splitlines()) == (other, other)


# ------------------------------------------------------------ the Layers table


@pytest.mark.parametrize("recipe", [FIXTURE, valid("gain-master-fade.json"), valid("drift-8h-all-layers.json"),
                                    valid("binaural-only.json")], ids=lambda p: p.stem)
def test_layers_table_has_one_row_per_layer(recipe):
    """gain-master-fade.json: a theta reference with no gain ramp and a binaural
    layer. drift-8h-all-layers.json: all three layers, none with a ramp."""
    data = load(recipe)
    present = [layer for layer in LAYER_LABELS if layer in data]
    assert present, "the case has no layer"
    labels = [label for label, _ in layer_rows(recipe)]
    assert sorted(labels) == sorted(LAYER_LABELS[layer] for layer in present), labels
    for layer in present:
        text = layer_text(recipe, layer)
        if layer == "binaural":
            assert hz(data[layer]["carrier_left_hz"]).search(text), text
            assert "no modulation" in text and "AM" not in text, text
            assert re.search(r"beat rate " + hz(data[layer]["beat_rate_hz"]).pattern, text), text
        else:
            assert re.search(hz(data[layer]["carrier_hz"]).pattern + " carrier", text), text
            assert re.search(r"\bAM at " + hz(data[layer]["rate_hz"]).pattern, text), text


@pytest.mark.parametrize("name", ["swell-sine-0deg-100pct.json", "swell-sawtooth-90deg-25pct.json",
                                  "swell-smoothed-on-off-180deg-100pct.json", "swell-reverse-saw-270deg-25pct.json",
                                  "bursts-40hz.json", "gamma-uncoupled-40hz-25pct.json", "theta-gamma-uncoupled.json"])
def test_layer_name_states_the_coupling(name):
    gamma = load(valid(name))["gamma_pac"]
    text = layer_text(valid(name), "gamma_pac")
    width = table_row("burst-width")
    assert width.unit == "ms" and width.min == width.max, width
    wanted = {"smooth_swell": re.compile(r"\bsmooth swell\b"), "uncoupled": re.compile(r"\buncoupled\b"),
              "bursts": re.compile(amount(width.max, "ms").pattern + r" bursts\b")}
    said = [coupling for coupling, pattern in wanted.items() if pattern.search(text)]
    assert said == [gamma["coupling"]], text
    if gamma["coupling"] == "uncoupled":
        assert "phase" not in text, text
    else:
        assert re.search(r"\bphase " + amount(gamma["coupling_phase_deg"], "degrees").pattern, text), text


@pytest.mark.parametrize("name", ["theta-sine-6hz.json", "theta-sawtooth-6hz.json", "theta-reverse-saw-6hz.json",
                                  "theta-smoothed-on-off-6hz.json"])
def test_layer_name_states_the_theta_envelope_shape(name):
    shape = load(valid(name))["theta_reference"]["shape"]
    text = layer_text(valid(name), "theta_reference").replace("-", " ")
    said = [s for s, words in SHAPES.items() if re.search(rf"\b{words}\b", text)]
    assert said == [shape], text


@pytest.mark.parametrize("name", ["swell-sawtooth-90deg-25pct.json", "swell-theta-depth-0.json",
                                  "swell-gamma-depth-0-no-theta.json"])
def test_layer_name_states_the_am_depth(name):
    """Depths of 75 and 25, 0 and 100, and 0 percent, theta reference and gamma PAC."""
    recipe = load(valid(name))
    for layer in ("theta_reference", "gamma_pac"):
        if layer in recipe:
            text = layer_text(valid(name), layer)
            assert re.findall(r"([\d.]+)\s*percent", text) == [number_text(recipe[layer]["am_depth_percent"])], text


@pytest.mark.parametrize("name, layer", [("theta-cycle-sine.json", "theta_reference"),
                                         ("swell-theta-cycle.json", "theta_reference"),
                                         ("gamma-cycle-uncoupled.json", "gamma_pac"),
                                         ("binaural-cycle-sleep.json", "binaural"),
                                         ("theta-cycle-above-6.json", "theta_reference")])
def test_layer_name_states_the_rate_cycle(name, layer):
    """Low end, high end, and period. theta-cycle-above-6.json is out of the
    safe range (a render rejects it) and gives ends that are not whole."""
    data = load(valid(name))[layer]
    rate, cycle = ((data["beat_rate_hz"], data["beat_rate_cycle"]) if layer == "binaural"
                   else (data["rate_hz"], data["rate_cycle"]))
    low, high = (number_text(exact(rate) + sign * exact(cycle["swing_hz"])) for sign in (-1, 1))
    text = layer_text(valid(name), layer)
    assert re.findall(r"([\d.]+) to ([\d.]+)\s*Hz", text) == [(low, high)], text
    assert re.search(r"\bevery " + amount(cycle["period_s"], "s").pattern, text), text


@pytest.mark.parametrize("name", ["theta-gamma-uncoupled.json", "binaural-only.json"])
def test_layer_name_of_a_fixed_rate_has_no_cycle(name):
    for _, text in layer_rows(valid(name)):
        assert "cycle" not in text and " to " not in text, text


def test_fixture_ramp_lines_name_each_layer_by_carrier_modulation_and_rate():
    """CLAUDE.md rule 5, values read from the recipe (rule 2)."""
    recipe = load(FIXTURE)
    r = tool([FIXTURE_ARG])
    assert r.returncode == 0, r.stderr
    for layer in ("theta_reference", "gamma_pac"):
        src = f"/{layer}/gain/ramps/0"
        lines = [line for line in r.stdout.splitlines() if src in line]
        assert len(lines) == 2, (src, lines)
        for line in lines:
            assert hz(recipe[layer]["carrier_hz"]).search(line), line
            assert hz(recipe[layer]["rate_hz"]).search(line), line
            assert "AM" in line, line


def test_binaural_ramp_lines_name_the_carrier_and_beat_rate():
    recipe = load(valid("gain-master-fade.json"))
    r = tool([valid("gain-master-fade.json")])
    assert r.returncode == 0, r.stderr
    lines = [line for line in r.stdout.splitlines() if "/binaural/gain/ramps/0" in line]
    assert len(lines) == 2, lines
    for line in lines:
        assert hz(recipe["binaural"]["carrier_left_hz"]).search(line), line
        assert hz(recipe["binaural"]["beat_rate_hz"]).search(line), line


@pytest.mark.parametrize("recipe", [FIXTURE, valid("gain-master-fade.json")], ids=lambda p: p.stem)
def test_master_ramp_lines_apply_to_every_layer_and_name_none(recipe):
    lines = readable_lines(recipe)
    header, rows = table_cells(lines[transitions_at(lines) + 1:])
    source, layer = header.index("Source"), header.index("Layer that ramps")
    cells = [row[layer] for row in rows if row[source] == MASTER]
    assert len(cells) == 2, rows
    names = [text for _, text in layer_rows(recipe)]
    assert names, "the case has no layer"
    for cell in cells:
        assert "every layer" in cell, cell
        assert not [n for n in (*names, *LAYER_LABELS, *LAYER_LABELS.values()) if n.lower() in cell.lower()], cell
        assert "Hz" not in cell, cell


def test_output_is_deterministic():
    a, b = tool([FIXTURE_ARG, "--json"]), tool([FIXTURE_ARG, "--json"])
    assert a.returncode == 0 and a.stdout == b.stdout
    a, b = tool([FIXTURE_ARG]), tool([FIXTURE_ARG])
    assert a.returncode == 0 and a.stdout == b.stdout


# ------------------------------------------------------------ against the renderer's report


@pytest.fixture(scope="module")
def reports(tmp_path_factory):
    """arcani-render --preview on the fixture at both rates: the report's loop
    block is the plan's own (every seam up to N). The WAV is deleted once read."""
    render = common.build("arcani-render", common.RENDER)
    out = {}
    for fs in SAMPLE_RATES:
        d = tmp_path_factory.mktemp(f"transition-{fs}")
        wav = d / "x.wav"
        r = common.run(render, [FIXTURE, "--out", wav, "--rate", fs, "--preview"])
        assert r.returncode == 0, f"the fixture does not render at {fs} Hz: {r.stdout}{r.stderr}"
        out[fs] = json.loads((d / "x.report.json").read_text(encoding="utf-8"))
        wav.unlink()
    return out


def test_fixture_renders_with_three_seams(reports):
    for fs in SAMPLE_RATES:
        loop = reports[fs]["loop"]
        assert len(loop["seam_frames"]) == 3, (fs, loop)
        assert loop["end_frame"] == s2s(1200, fs)


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_fixture_seams_equal_the_report(reports, fs):
    entries = listed(FIXTURE_ARG)["entries"]
    assert not report_problems(reports[fs], entries, fs), report_problems(reports[fs], entries, fs)


# ------------------------------------------------------------ against the pinned vectors


@pytest.mark.parametrize("fixture", GAIN_FIXTURES)
def test_ramp_frames_equal_the_gain_vectors(fixture):
    entries = listed(valid(fixture))["entries"]
    rows = [r for r in vectors()["gain_fixture_ramps"] if r["fixture"] == fixture]
    assert rows, fixture
    ramps = sum(1 for r in rows if r["fs"] == SAMPLE_RATES[0])
    assert sum(1 for e in entries if e["kind"] == "ramp_start") == ramps
    assert sum(1 for e in entries if e["kind"] == "ramp_end") == ramps
    for r in rows:
        src = f"/{r['schedule']}/gain/ramps/{r['ramp']}"
        start = [e for e in entries if e["kind"] == "ramp_start" and e["source"] == src]
        end = [e for e in entries if e["kind"] == "ramp_end" and e["source"] == src]
        assert len(start) == 1 and len(end) == 1, (fixture, src)
        fs = r["fs"]
        assert start[0][f"frame_{fs}"] == int(r["start_frame"]), (fixture, src, fs)
        assert end[0][f"frame_{fs}"] == int(r["end_frame"]), (fixture, src, fs)
        assert start[0]["seconds"] == float(r["start_s"])
        assert end[0]["seconds"] == float(r["start_s"]) + float(r["duration_s"])


@pytest.mark.parametrize("fixture", LOOP_FIXTURES)
def test_loop_frames_equal_the_loop_vectors(fixture):
    doc = listed(valid(fixture))
    recipe = load(valid(fixture))
    rows = [r for r in vectors()["loop_frames"] if r["fixture"] == fixture]
    assert {r["fs"] for r in rows} == set(SAMPLE_RATES), fixture
    for r in rows:
        report = {"loop": {"opening_end_frame": int(r["opening_end_frame"]),
                           "seam_frames": [int(s) for s in r["seam_frames"]],
                           "end_frame": int(r["end_frame"])}}
        assert not report_problems(report, doc["entries"], r["fs"]), report_problems(report, doc["entries"], r["fs"])
    seams = [e for e in doc["entries"] if e["kind"] == "seam"]
    opening, body = float(recipe["loop"]["opening_s"]), float(recipe["loop"]["body_s"])
    assert [e["seconds"] for e in seams] == [opening + k * body for k in range(1, len(seams) + 1)]
    assert all(e["source"] == "/loop/body_s" for e in seams)


def test_rate_cycles_are_not_entries():
    """loop-swell-theta-cycle.json has a theta rate cycle and no gain: opening, opening end, 9 seams, ending."""
    entries = listed(valid("loop-swell-theta-cycle.json"))["entries"]
    kinds = [e["kind"] for e in entries]
    assert kinds == ["opening", "opening_end"] + ["seam"] * 9 + ["ending"], kinds


def test_zero_opening_still_lists_the_join():
    """loop-focus-no-cycle.json: opening_s 0, so the join is at 0, kept after the opening."""
    entries = listed(valid("loop-focus-no-cycle.json"))["entries"]
    assert [(e["kind"], e["seconds"], e["frame_48000"]) for e in entries[:2]] == \
        [("opening", 0, 0), ("opening_end", 0, 0)]


def test_recipe_without_loop_or_gain_lists_opening_and_ending():
    recipe = load(valid("theta-reference-only.json"))
    entries = listed(valid("theta-reference-only.json"))["entries"]
    want = [{"kind": "opening", "source": "", "seconds": 0.0, "frame_44100": 0, "frame_48000": 0},
            {"kind": "ending", "source": "/length_s", "seconds": float(recipe["length_s"]),
             "frame_44100": s2s(recipe["length_s"], 44100), "frame_48000": s2s(recipe["length_s"], 48000)}]
    assert not list_problems(entries, want), list_problems(entries, want)


def test_recipe_without_loop_has_no_join_or_seam():
    """gain-master-fade.json: a 10 ms binaural ramp-in at 0 s and a master fade 120 to 420 s, 480 s, no loop."""
    entries = listed(valid("gain-master-fade.json"))["entries"]
    got = [(e["kind"], e["source"], e["seconds"]) for e in entries]
    assert got == [("opening", "", 0), ("ramp_start", "/binaural/gain/ramps/0", 0),
                   ("ramp_end", "/binaural/gain/ramps/0", 0.01), ("ramp_start", MASTER, 120),
                   ("ramp_end", MASTER, 420), ("ending", "/length_s", 480)], got


def test_ramp_end_frame_is_start_frame_plus_length(tmp_path):
    """Gain ramps, Ramp frames: n1 = n0 + L, each converted on its own, not
    seconds_to_samples(start_s + duration_s). Chosen so the two differ at 44.1 kHz."""
    fs = 44100
    start, duration = 0.5 / fs, 44100.5 / fs
    n0, length = s2s(start, fs), s2s(duration, fs)
    assert n0 + length != s2s(start + duration, fs), "the case does not tell the two rules apart"
    recipe = load(valid("gain-master-fade.json"))
    recipe["master"]["gain"]["ramps"] = [{"start_s": start, "duration_s": duration, "to": 0}]
    entries = listed(write_recipe(tmp_path, recipe))["entries"]
    end = [e for e in entries if e["kind"] == "ramp_end" and e["source"] == MASTER]
    assert len(end) == 1
    assert end[0]["frame_44100"] == n0 + length
    assert end[0]["frame_48000"] == s2s(start, 48000) + s2s(duration, 48000)
    assert end[0]["seconds"] == start + duration


def test_tied_ramp_end_and_next_ramp_start_keep_ramp_order(tmp_path):
    """A ramp may start on the end frame of the one before it (Gain ramps, rule 11): both are kept, end first."""
    recipe = load(valid("gain-master-fade.json"))
    recipe["master"]["gain"]["ramps"] = [{"start_s": 120, "duration_s": 60, "to": 0.5},
                                         {"start_s": 180, "duration_s": 60, "to": 0}]
    entries = listed(write_recipe(tmp_path, recipe))["entries"]
    at180 = [(e["kind"], e["source"]) for e in entries if e["seconds"] == 180]
    assert at180 == [("ramp_end", "/master/gain/ramps/0"), ("ramp_start", "/master/gain/ramps/1")], at180


def test_ramps_tied_at_0_and_on_a_seam_keep_the_pinned_order(tmp_path):
    """Three schedules ramp from 0 s and the theta reference ramps again from the first
    seam, 540 s. The recipe lists its members in reverse, so the order is the tool's own."""
    recipe = load(FIXTURE)
    recipe["theta_reference"]["gain"]["ramps"].append({"start_s": 540, "duration_s": 60, "to": 0.5})
    recipe["gamma_pac"]["gain"]["ramps"][0]["start_s"] = 0
    recipe["master"]["gain"] = {"initial": 0, "ramps": [{"start_s": 0, "duration_s": 30, "to": 1}]}
    recipe = dict(reversed(list(recipe.items())))
    entries = listed(write_recipe(tmp_path, recipe))["entries"]
    at = {t: [(e["kind"], e["source"]) for e in entries if e["seconds"] == t] for t in (0, 540)}
    assert at[0] == [("opening", ""), ("ramp_start", THETA), ("ramp_start", GAMMA), ("ramp_start", MASTER)], at[0]
    assert at[540] == [("ramp_start", "/theta_reference/gain/ramps/1"), ("seam", "/loop/body_s")], at[540]


# ------------------------------------------------------------ must-fails of the comparisons


def test_doctored_lists_are_caught():
    doc = listed(FIXTURE_ARG)
    want = fixture_want()
    assert not list_problems(doc["entries"], want)
    seam = next(i for i, e in enumerate(doc["entries"]) if e["kind"] == "seam")

    dropped = copy.deepcopy(doc["entries"])
    del dropped[seam]
    assert list_problems(dropped, want), "a dropped seam passed"

    late = copy.deepcopy(doc["entries"])
    late[seam]["frame_48000"] += 1
    assert list_problems(late, want), "a seam one frame late passed"

    swapped = copy.deepcopy(doc["entries"])
    swapped[4], swapped[5] = swapped[5], swapped[4]   # the two entries at 300 s
    assert list_problems(swapped, want), "swapped tied entries passed"

    unclipped = copy.deepcopy(doc)
    unclipped["entries"][0]["window_start_s"] = -window_s()
    assert window_problems(unclipped), "an unclipped window passed"


def test_doctored_report_is_caught(reports):
    entries = listed(FIXTURE_ARG)["entries"]
    for fs in SAMPLE_RATES:
        bad = copy.deepcopy(reports[fs])
        bad["loop"]["seam_frames"][1] += 1
        assert report_problems(bad, entries, fs), f"a report seam one frame late passed at {fs} Hz"


# ------------------------------------------------------------ bad input and usage


def _bad_recipes():
    base = load(FIXTURE)

    def edit(fn):
        r = copy.deepcopy(base)
        fn(r)
        return r

    return {
        "top-level array": [base],
        "length_s missing": edit(lambda r: r.pop("length_s")),
        "length_s a string": edit(lambda r: r.update(length_s="1200")),
        "length_s a boolean": edit(lambda r: r.update(length_s=True)),
        "loop body zero": edit(lambda r: r["loop"].update(body_s=0)),
        "loop opening missing": edit(lambda r: r["loop"].pop("opening_s")),
        "ramp start a string": edit(lambda r: r["master"]["gain"]["ramps"][0].update(start_s="900")),
        "ramps not an array": edit(lambda r: r["master"]["gain"].update(ramps={"start_s": 900})),
    }


@pytest.mark.parametrize("case", sorted(_bad_recipes()))
def test_bad_recipe_exits_1(tmp_path, case):
    path = write_recipe(tmp_path, _bad_recipes()[case])
    for args in ([path], [path, "--json"]):
        r = tool(args)
        assert r.returncode == 1, (case, r.returncode, r.stdout, r.stderr)
        assert r.stdout == "", case
        lines = r.stderr.strip().splitlines()
        assert len(lines) == 1 and lines[0].startswith("transition_list: "), (case, r.stderr)


def _wrong_list_recipes():
    """{case: (recipe to reject, twin to list)}: the twin differs only in the bad value."""

    def pair(set_value, bad, good):
        out = []
        for value in (bad, good):
            r = load(FIXTURE)
            r["loop"]["body_s"] = 225   # seams at 525, 750, and 975 s; the next would be at length_s, 1200 s
            set_value(r, value)
            out.append(r)
        return tuple(out)

    def ramp(key):
        return lambda r, v: r["master"]["gain"]["ramps"][0].update({key: v})

    return {
        "ramp start below 0": pair(lambda r, v: r["theta_reference"]["gain"]["ramps"][0].update(start_s=v), -0.5, 0),
        "loop body not a multiple of 0.25 s": pair(lambda r, v: r["loop"].update(body_s=v), 225.1, 225.25),
        "loop opening not a multiple of 0.25 s": pair(lambda r, v: r["loop"].update(opening_s=v), 299.9, 299.75),
        "ramp ends after length_s": pair(ramp("duration_s"), 300.5, 300),
        "seam counts differ between the rates": pair(lambda r, v: r.update(length_s=v), SPLIT_LENGTH_S, 1200),
    }


# Just past 1200 s by 0.48 of a 44.1 kHz frame and 0.52 of a 48 kHz frame: frame
# 1200 s, a seam only when it is before the end, is inside the render at 48 kHz only.
SPLIT_LENGTH_S = 1200 + 0.5 / 46000


def test_split_length_case_splits_the_seam_count():
    assert s2s(SPLIT_LENGTH_S, 44100) == 1200 * 44100
    assert s2s(SPLIT_LENGTH_S, 48000) == 1200 * 48000 + 1


@pytest.mark.parametrize("case", sorted(_wrong_list_recipes()))
def test_recipe_with_a_wrong_list_exits_1(tmp_path, case):
    bad, good = _wrong_list_recipes()[case]
    twin = write_recipe(tmp_path, good, "good.json")
    path = write_recipe(tmp_path, bad, "bad.json")
    for flags in ([], ["--json"]):
        r = tool([twin, *flags])
        assert r.returncode == 0, (case, "the twin is not listed", r.stderr)
        r = tool([path, *flags])
        assert r.returncode == 1, (case, r.returncode, r.stdout, r.stderr)
        assert r.stdout == "", case
        lines = r.stderr.strip().splitlines()
        assert len(lines) == 1 and lines[0].startswith("transition_list: "), (case, r.stderr)


def test_missing_file_and_bad_json_exit_1(tmp_path):
    missing = tmp_path / "no-such-recipe.json"
    broken = tmp_path / "broken.json"
    broken.write_text("{\"length_s\": ", encoding="utf-8")
    for path in (missing, broken):
        r = tool([path, "--json"])
        assert r.returncode == 1, (path, r.returncode, r.stderr)
        assert r.stdout == ""
        assert r.stderr.startswith("transition_list: ") and path.name in r.stderr, r.stderr


@pytest.mark.parametrize("args", [[], ["--json"], [FIXTURE_ARG, FIXTURE_ARG], [FIXTURE_ARG, "--frames"]],
                         ids=["no recipe", "json only", "two recipes", "unknown option"])
def test_usage_errors_exit_2(args):
    r = tool(args)
    assert r.returncode == 2, (args, r.returncode, r.stdout, r.stderr)
    assert r.stdout == ""
