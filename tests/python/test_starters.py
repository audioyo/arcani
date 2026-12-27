"""The v0.1 starter recipes (Story 6.3 Focus, Story 6.4 Learn, Story 6.5
Relax, Story 6.6 Sleep), one row of STARTERS each.

Contract with recipes/<name>.json (spec-6-3-focus-starter.md,
spec-6-4-learn-starter.md, spec-6-5-relax-starter.md,
spec-6-6-sleep-starter.md; starter-recipes.md):

- Focus: theta reference, a 450 Hz sine carrier amplitude-modulated by the
  sine envelope at a fixed 6 Hz theta rate, 75 percent depth; gamma PAC
  layer, a 250 Hz sine carrier amplitude-modulated at 40 Hz in 50 ms bursts
  at coupling phase 0 degrees, 100 percent depth; no binaural layer; 2700 s;
  -36 LUFS-I. Master gain only: silence to full over 0 to 300 s, full to
  silence over 2400 to 2700 s. Loop mode focus, opening 300 s, body 600 s,
  max run time 45 min, so seams at 900, 1500, and 2100 s.
- Learn: theta reference, a 450 Hz sine carrier amplitude-modulated by the
  sine envelope at a fixed 5.5 Hz theta rate, 75 percent depth; gamma PAC
  layer, a 250 Hz sine carrier amplitude-modulated at 40 Hz in a smooth
  swell peaking at coupling phase 0 degrees, 100 percent depth; no binaural
  layer; 1200 s; -36 LUFS-I. Master gain only: silence to full over 0 to
  300 s, full to silence over 1080 to 1200 s. Loop mode learn, opening
  300 s, body 600 s, max run time 20 min, so one seam at 900 s.
- Relax: theta reference, a 450 Hz sine carrier amplitude-modulated by the
  sine envelope at a fixed 6 Hz theta rate, 75 percent depth; gamma PAC
  layer, a 250 Hz sine carrier amplitude-modulated at 40 Hz in a smooth
  swell peaking at coupling phase 0 degrees, 25 percent depth; no binaural
  layer; 1800 s; -36 LUFS-I. Layer gains: theta reference silence to full
  over 0 to 600 s, gamma PAC layer silence to full over 0 to 120 s. Master
  gain: full from the start, full to silence over 1500 to 1800 s. No loop.
- Sleep: theta reference, a 450 Hz sine carrier amplitude-modulated by the
  sine envelope at a fixed 2 Hz theta rate, 75 percent depth; no gamma PAC
  layer; binaural layer, two pure sines, 100 Hz in the left ear and 100 Hz
  plus the beat rate in the right, the beat rate cycling sinusoidally over 0
  to 3 Hz every 60 s from 0 Hz rising (center 1.5 Hz, swing 1.5 Hz, start
  phase 270 degrees); 2700 s; -36 LUFS-I. Master gain only: silence to full
  over 0 to 60 s, full to silence over 2400 to 2700 s. No loop.
- schema_version "1.0"; loudness_gain_db and loudness_hash are stored
  (`arcani-render --store-gain`), the hash equal to tools/recipe_hash.py's.
- when_to_use equals the "When to use" cell of docs/listening-modes.md.
  evidence_strength equals the starter's note in starter-recipes.md, which is
  the text the "Evidence and strength" cell of docs/listening-modes.md ends
  with (the cell also holds the studies).
- rationale cites design log entries as `YYYY-MM-DD (x)`. Every entry cited
  is a heading of docs/design-log.md. For every row of the starter's CITES,
  a cited entry holds the value's text, and the named entry is cited where
  one is named. The loop body of a looping starter comes from an entry the
  starter's own story adds: its heading names that story (S6.3 for Focus,
  S6.4 for Learn) and its text holds "600 s".
- Every recipes/*.json but the schema has a row here, and an entry in
  golden/manifest.json with its recipe, both rates, and mode final.

What is measured:

- Compile in final mode at both rates: the validator passes, and the
  smallest spacing in each ear is the row's (118 Hz for Focus, 149 Hz for
  Learn, 148 Hz for Relax, 348 Hz left and 345 Hz right for Sleep).
  Must-fail: with a gamma layer, the theta reference silent at the start
  under gamma at full level (rule coupling.theta_silent), and its carrier
  40 Hz from the gamma carrier (rule spacing); with a binaural layer, its
  carrier 35 Hz from the top of the right ear's band (rule spacing, naming
  the binaural carrier); and an edited audio field under the stored loudness
  hash.
- Default tier: a window of a few seconds (window_s) at each place of the
  row's windows, both rates, engine
  (`arcani-tapdump --window --final`) and Python reference: reference match,
  coupling timing, carrier and rate accuracy (each ear of the binaural layer
  by the rate and continuity of its phase against its schedule; a constant
  offset and the first and last 0.5 s of the window are covered by the
  reference match), AM depth (the theta reference
  by its envelope, the gamma layer by its side frequencies against the
  component table, since a burst's edges are too wide-band for the envelope
  tool), the gain law and the ramp tool on the master gain and on the gain
  of each layer the recipe has, limiter idle, and clicks. Reference match,
  gain, and clicks read both ears of every starter, and each problem names
  its ear. Without a binaural layer both channels are identical in every tap
  and the binaural taps are +0.0. With one, both ears are identical in the
  theta reference taps and the stereo bus, the ears differ in the binaural
  taps, and the gamma taps are +0.0. Timing, accuracy, and depth read
  the layer taps before the layer and master gains, so each layer is
  measured in every window, whatever its level. The timing tool leaves out
  the first 0.5 s of its input, so the start window is timed a second time
  as three copies end to end (it holds whole cycles), which measures the
  first whole swell or burst too. Must-fail cases are doctored from the
  body window, from the start window for the first swells, the layer ramps,
  and swapped binaural ears, and from the beat top window for the beat rate
  swing. Block-size determinism of the same recipes is
  tests/cpp/test_determinism.cpp (one renderer, every row block-sizes call
  size after a seek).
- `--scan-tier full` (test_full_length_*): the full-length final render at
  each rate with loudness on: exit 0, every report assertion passes, frames
  and seams, a sounding middle and an exactly zero final sample in both
  channels. The CI job
  scan-full-windows-x64 runs `-k test_full_length`.

No threshold is written here as a literal. The
binary tests skip only when cmake is not on PATH, or when Windows application
control blocks a binary (preview_common).
"""

import copy
import importlib
import importlib.util
import json
import re

import numpy as np
import pytest

import components_common as cc
import gain_common as gc
import loudness_common as lc
import preview_common as common
import spacing_common as sp
from assertions import row as table_row

REPO_ROOT = common.REPO_ROOT
RECIPES = REPO_ROOT / "recipes"
DESIGN_LOG = REPO_ROOT / "docs" / "design-log.md"
MODES_DOC = REPO_ROOT / "docs" / "listening-modes.md"
NOTES_DOC = REPO_ROOT / "_bmad-output" / "specs" / "spec-arcani-v0-1" / "starter-recipes.md"
MANIFEST = REPO_ROOT / "golden" / "manifest.json"
HASH_TOOL = REPO_ROOT / "tools" / "recipe_hash.py"

# One row per starter. `recipe` holds every signal member, exactly.
# `windows` are (place, center in seconds); "start" and "end" are clamped to
# the session. `cites` are (value, text a cited entry holds, entry that must
# be cited, or None). `window_s` holds whole cycles of every rate, so the FFT
# tools see a periodic signal, and is long enough for the spectrum tool to
# part the gamma lines (more than 8 over their spacing in Hz: Focus has lines
# 2 Hz apart, Learn 5.5 Hz apart). Learn needs an even number of seconds for
# whole 5.5 Hz cycles: 6 s holds 33 theta cycles (Focus's 5 s holds 30), and
# 4 s would hold 22. `spacing_hz` is (left ear, right ear).
STARTERS = {
    "focus": {
        "story": "S6.3",
        "mode_name": "Focus",
        "recipe": {
            "length_s": 2700,
            "loudness_target_lufs": -36,
            "theta_reference": {"carrier_hz": 450, "rate_hz": 6, "am_depth_percent": 75, "shape": "sine"},
            "gamma_pac": {"carrier_hz": 250, "rate_hz": 40, "am_depth_percent": 100, "carrier_wave": "sine",
                          "coupling": "bursts", "coupling_phase_deg": 0},
            "loop": {"mode": "focus", "opening_s": 300, "body_s": 600, "max_run_time_min": 45},
            "master": {"gain": {"initial": 0, "ramps": [{"start_s": 0, "duration_s": 300, "to": 1},
                                                        {"start_s": 2400, "duration_s": 300, "to": 0}]}},
        },
        "seams_s": (900, 1500, 2100),
        "spacing_hz": (118, 118),
        "window_s": 5,
        "windows": (("start", 0), ("ramp-in", 150), ("full level", 300), ("body", 600), ("seam", 900),
                    ("fade start", 2400), ("fade", 2550), ("end", 2700)),
        "cites": (
            ("theta reference carrier", "450 Hz", "2026-10-27 (g)"),
            ("theta rate", "sine AM at 6 Hz", "2026-10-27 (m)"),
            ("theta depth", "75 percent", "2026-10-29 (s)"),
            ("gamma carrier", "250 Hz carrier", "2026-10-27 (m)"),
            ("gamma rate", "40 Hz", "2026-10-27 (a)"),
            ("gamma depth", "depth 100 percent", "2026-10-27 (m)"),
            ("bursts", "50 ms", "2026-10-28 (o)"),
            ("coupling phase", "0 degrees", "2026-10-27 (b)"),
            ("length and max run time", "Focus 45 min", "2026-10-27 (m)"),
            ("ramp-in", "5 min ramp-in", "2026-10-27 (m)"),
            ("end fade", "last 5 min", "2026-11-26 (eee)"),
            ("loudness target", "-36 LUFS-I", "2026-10-27 (m)"),
            ("seed", "recipe seed", "2026-10-27 (l)"),
            ("loop body", "600 s", None),
        ),
    },
    "learn": {
        "story": "S6.4",
        "mode_name": "Learn",
        "recipe": {
            "length_s": 1200,
            "loudness_target_lufs": -36,
            "theta_reference": {"carrier_hz": 450, "rate_hz": 5.5, "am_depth_percent": 75, "shape": "sine"},
            "gamma_pac": {"carrier_hz": 250, "rate_hz": 40, "am_depth_percent": 100, "carrier_wave": "sine",
                          "coupling": "smooth_swell", "coupling_phase_deg": 0},
            "loop": {"mode": "learn", "opening_s": 300, "body_s": 600, "max_run_time_min": 20},
            "master": {"gain": {"initial": 0, "ramps": [{"start_s": 0, "duration_s": 300, "to": 1},
                                                        {"start_s": 1080, "duration_s": 120, "to": 0}]}},
        },
        "seams_s": (900,),
        "spacing_hz": (149, 149),
        "window_s": 6,
        "windows": (("start", 0), ("ramp-in", 150), ("full level", 300), ("body", 600), ("seam", 900),
                    ("fade start", 1080), ("fade", 1140), ("end", 1200)),
        "cites": (
            ("theta reference carrier", "450 Hz", "2026-10-27 (g)"),
            ("theta rate", "sine AM at 5.5 Hz", "2026-10-27 (m)"),
            ("theta depth", "75 percent", "2026-10-29 (s)"),
            ("gamma carrier", "250 Hz carrier", "2026-10-27 (m)"),
            ("gamma rate", "40 Hz", "2026-10-27 (a)"),
            ("gamma depth", "depth 100 percent", "2026-10-27 (m)"),
            # Entry (d) sets where the swell peaks; the words "smooth swell" are in (m), which refers to (d).
            ("swell", "smooth swell at 0 degrees (entry (d))", "2026-10-27 (m)"),
            ("swell peak and coupling phase", "peaks at 0 degrees", "2026-10-27 (d)"),
            ("length and max run time", "Learn 20 min", "2026-10-27 (m)"),
            ("ramp-in", "5 min ramp-in", "2026-10-27 (m)"),
            ("end fade", "2 min instead of 5", "2026-12-22 (rrr)"),
            ("loudness target", "-36 LUFS-I", "2026-10-27 (m)"),
            ("seed", "recipe seed", "2026-10-27 (l)"),
            ("loop body", "600 s", None),
        ),
    },
    "relax": {
        "story": "S6.5",
        "mode_name": "Relax",
        "recipe": {
            "length_s": 1800,
            "loudness_target_lufs": -36,
            "theta_reference": {"carrier_hz": 450, "rate_hz": 6, "am_depth_percent": 75, "shape": "sine",
                                "gain": {"initial": 0, "ramps": [{"start_s": 0, "duration_s": 600, "to": 1}]}},
            "gamma_pac": {"carrier_hz": 250, "rate_hz": 40, "am_depth_percent": 25, "carrier_wave": "sine",
                          "coupling": "smooth_swell", "coupling_phase_deg": 0,
                          "gain": {"initial": 0, "ramps": [{"start_s": 0, "duration_s": 120, "to": 1}]}},
            "master": {"gain": {"initial": 1, "ramps": [{"start_s": 1500, "duration_s": 300, "to": 0}]}},
        },
        "seams_s": (),
        "spacing_hz": (148, 148),
        "window_s": 5,
        "windows": (("start", 0), ("gamma ramp", 60), ("gamma full", 120), ("theta ramp", 300), ("full level", 600),
                    ("body", 1050), ("fade start", 1500), ("fade", 1650), ("end", 1800)),
        "cites": (
            ("theta reference carrier", "450 Hz", "2026-10-27 (g)"),
            ("theta rate", "sine AM at 6 Hz", "2026-10-27 (m)"),
            ("theta depth", "75 percent", "2026-10-29 (s)"),
            ("theta ramp", "from silence to full level over the first 10 minutes", "2026-10-29 (r)"),
            ("gamma carrier", "250 Hz carrier", "2026-10-27 (m)"),
            ("gamma rate", "40 Hz", "2026-10-27 (a)"),
            ("gamma depth", "depth 25 percent", "2026-10-27 (m)"),
            ("swell", "smooth swell at 0 degrees", "2026-10-27 (m)"),
            ("coupling phase", "0 degrees", "2026-10-27 (b)"),
            ("gamma ramp", "from silence to full over the first 2 minutes", "2026-11-01 (t)"),
            ("length", "30 min", "2026-10-27 (m)"),
            ("end fade", "last 5 min of its 30", "2026-12-22 (rrr)"),
            ("loudness target", "-36 LUFS-I", "2026-10-27 (m)"),
            ("seed", "recipe seed", "2026-10-27 (l)"),
        ),
    },
    "sleep": {
        "story": "S6.6",
        "mode_name": "Sleep",
        "recipe": {
            "length_s": 2700,
            "loudness_target_lufs": -36,
            "theta_reference": {"carrier_hz": 450, "rate_hz": 2, "am_depth_percent": 75, "shape": "sine"},
            "binaural": {"carrier_left_hz": 100, "beat_rate_hz": 1.5,
                         "beat_rate_cycle": {"swing_hz": 1.5, "period_s": 60, "start_phase_deg": 270}},
            "master": {"gain": {"initial": 0, "ramps": [{"start_s": 0, "duration_s": 60, "to": 1},
                                                        {"start_s": 2400, "duration_s": 300, "to": 0}]}},
        },
        "seams_s": (),
        "spacing_hz": (348, 345),
        "window_s": 5,
        # Beat top is also the middle of the fade-in, and full level the end of the first beat rate cycle.
        # The body window is where the beat rate changes fastest.
        "windows": (("start", 0), ("beat rising", 15), ("beat top", 30), ("beat falling", 45), ("full level", 60),
                    ("body", 1215), ("fade start", 2400), ("fade", 2550), ("end", 2700)),
        "cites": (
            ("theta reference carrier", "450 Hz", "2026-10-27 (g)"),
            ("theta rate", "steady 2 Hz delta rate", "2026-10-27 (n)"),
            ("theta depth", "75 percent", "2026-10-29 (s)"),
            ("left carrier", "100 Hz left carrier", "2026-10-27 (n)"),
            ("beat rate cycle", "cycles over 0 to 3 Hz every 60 s", "2026-10-27 (n)"),
            ("beat rate start phase", "start phase 270 degrees", "2026-11-12 (pp)"),
            ("length", "45 min", "2026-10-27 (m)"),
            ("end fade", "the last 5 min a fade to silence", "2026-10-27 (m)"),
            ("loudness target", "-36 LUFS-I", "2026-10-27 (m)"),
            ("seed", "recipe seed", "2026-10-27 (l)"),
            ("fade-in", "from silence to full over the first 60 s", "2026-12-25 (www)"),
            # The same entry again: its heading names this story.
            ("fade-in, added by this story", "from silence to full over the first 60 s", None),
        ),
    },
}
# Places every looping starter is measured at (the acceptance criteria).
PLACES = {"ramp-in", "body", "seam", "fade", "end"}
SIGNAL_MEMBERS = ("length_s", "loudness_target_lufs", "theta_reference", "gamma_pac", "binaural", "loop", "master")
TEXT_FIELDS = ("when_to_use", "evidence_strength")
REPORT_ASSERTIONS = ["render speed", "limiter_idle", "loudness", "loudness_whole", "true_peak"]
SAMPLE_RATES = gc.sample_rates()
CITE = re.compile(r"\b(\d{4}-\d{2}-\d{2} \([a-z]+\))")

NAMES = [pytest.param(n, id=n) for n in STARTERS]
BEAT_CYCLE_RATES = [pytest.param(n, fs, id=f"{n}-{fs}") for n in STARTERS for fs in SAMPLE_RATES
                    if "beat_rate_cycle" in STARTERS[n]["recipe"].get("binaural", {})]
NAME_RATES = [pytest.param(n, fs, id=f"{n}-{fs}") for n in STARTERS for fs in SAMPLE_RATES]
WINDOW_CASES = [pytest.param(n, fs, place, id=f"{n}-{fs}-{place}")
                for n in STARTERS for fs in SAMPLE_RATES for place, _ in STARTERS[n]["windows"]]


# ------------------------------------------------------------ files


def recipe_path(name):
    path = RECIPES / f"{name}.json"
    assert path.is_file(), f"missing starter recipe recipes/{name}.json (Story {STARTERS[name]['story'][1:]})"
    return path


def load(name):
    return json.loads(recipe_path(name).read_text(encoding="utf-8"))


def hash_tool():
    spec = importlib.util.spec_from_file_location("recipe_hash_for_starters", HASH_TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def assertion(name):
    return importlib.import_module(f"assertions.{name}")


def table_cells(path, header, mode_name):
    """{column: cell} of the row `mode_name` in the Markdown table of `path` whose header has every name of `header`."""
    columns = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            columns = None
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if columns is None:
            columns = cells
        elif set(header) <= set(columns) and cells[0] == mode_name:
            return dict(zip(columns, cells))
    raise AssertionError(f"{path.name} has no table {header} with a row {mode_name}")


def log_entries():
    """{`YYYY-MM-DD (x)`: (heading, whole entry with single spaces)} of the design log."""
    out = {}
    for part in re.split(r"^(?=### )", DESIGN_LOG.read_text(encoding="utf-8"), flags=re.MULTILINE):
        m = re.match(r"### (\d{4}-\d{2}-\d{2} \([a-z]+\)):", part)
        if m:
            out[m.group(1)] = (part.splitlines()[0], " ".join(part.split()))
    return out


@pytest.fixture(scope="module")
def tapdump():
    return common.build("arcani-tapdump", common.TAPDUMP)


@pytest.fixture(scope="module")
def render():
    return common.build("arcani-render", common.RENDER)


# ------------------------------------------------------------ recipe values


def value_problems(recipe, want):
    """Every signal member equal to the row's, none extra, and the schema version."""
    p = [] if recipe.get("schema_version") == "1.0" else [f"schema_version {recipe.get('schema_version')!r}"]
    for key in SIGNAL_MEMBERS:
        if recipe.get(key) != want.get(key):
            p.append(f"{key}: {recipe.get(key)!r}, want {want.get(key)!r}")
    return p


def test_every_recipe_has_a_row_here():
    found = {p.stem for p in RECIPES.glob("*.json") if p.name != "recipe.schema.json"}
    assert found == set(STARTERS), f"recipes/ holds {sorted(found)}, this file has rows for {sorted(STARTERS)}"


@pytest.mark.parametrize("name", NAMES)
def test_the_signal_values_are_the_spec_values(name):
    recipe, want = load(name), STARTERS[name]["recipe"]
    assert value_problems(recipe, want) == []
    # Must-fail: one changed value, one missing member, one added layer (the one the starter does not have).
    layers = {"binaural": {"carrier_left_hz": 100, "beat_rate_hz": 2},
              "gamma_pac": {"carrier_hz": 250, "rate_hz": 40, "am_depth_percent": 25, "carrier_wave": "sine",
                            "coupling": "smooth_swell", "coupling_phase_deg": 0}}
    added = {k: v for k, v in layers.items() if k not in want}
    assert len(added) == 1, added
    for change in (lambda r: r["theta_reference"].update(carrier_hz=451), lambda r: r.pop("master"),
                   lambda r: r.update(added)):
        doctored = copy.deepcopy(recipe)
        change(doctored)
        assert value_problems(doctored, want) != []


@pytest.mark.parametrize("name", NAMES)
def test_the_master_ramps_last_at_least_the_row(name):
    ramps = [r for gain in gc.schedules(load(name)).values() for r in gain.get("ramps", [])]
    assert ramps
    assert all(1000.0 * float(r["duration_s"]) >= gc.ramp_min_ms() for r in ramps), ramps


@pytest.mark.parametrize("name", NAMES)
def test_the_stored_loudness_hash_is_the_recipes(name):
    recipe = load(name)
    assert isinstance(recipe.get("loudness_gain_db"), (int, float)), "no stored gain: arcani-render --store-gain"
    tool = hash_tool()
    assert recipe.get("loudness_hash") == tool.loudness_hash_value(recipe)
    # Must-fail: another length needs another stored gain.
    assert recipe["loudness_hash"] != tool.loudness_hash_value(dict(recipe, length_s=recipe["length_s"] - 60))


@pytest.mark.parametrize("name", NAMES)
def test_the_text_fields_leave_both_hashes_alone(name):
    recipe, tool = load(name), hash_tool()
    for key in TEXT_FIELDS:
        assert key in recipe, f"recipes/{name}.json has no {key}"
        for edited in (dict(recipe, **{key: recipe[key] + " edited"}), {k: v for k, v in recipe.items() if k != key}):
            assert tool.hash_value(edited) == tool.hash_value(recipe), key
            assert tool.loudness_hash_value(edited) == tool.loudness_hash_value(recipe), key


# ------------------------------------------------------------ recipe text


def text_problems(recipe, name):
    mode_name = STARTERS[name]["mode_name"]
    modes = table_cells(MODES_DOC, ("Mode", "When to use", "Evidence and strength"), mode_name)
    notes = table_cells(NOTES_DOC, ("Mode", "When to use", "Evidence strength"), mode_name)
    p = []
    when, strength = recipe.get("when_to_use"), recipe.get("evidence_strength")
    if when != modes["When to use"]:
        p.append(f"when_to_use {when!r}, docs/listening-modes.md has {modes['When to use']!r}")
    if strength != notes["Evidence strength"]:
        p.append(f"evidence_strength {strength!r}, starter-recipes.md has {notes['Evidence strength']!r}")
    cell = modes["Evidence and strength"]
    if not (isinstance(strength, str) and strength and (cell == strength or cell.endswith(". " + strength))):
        p.append(f"docs/listening-modes.md does not end its evidence with evidence_strength {strength!r}")
    return p


def cite_problems(rationale, cites, story):
    log = log_entries()
    cited = CITE.findall(rationale)
    p = [f"cites {c}, which is no design log heading" for c in cited if c not in log]
    known = [c for c in cited if c in log]
    for value, text, entry in cites:
        if entry is None:
            # An entry this story adds.
            if not any(story in log[c][0] and text in log[c][1] for c in known):
                p.append(f"{value}: no cited {story} entry holds {text!r}")
            continue
        assert entry in log, f"this test names {entry}, which is no design log heading"
        assert text in log[entry][1], f"this test expects {text!r} in {entry}"
        if entry not in known:
            p.append(f"{value}: {entry} is not cited")
    return p


@pytest.mark.parametrize("name", NAMES)
def test_the_text_fields_equal_the_docs(name):
    recipe = load(name)
    assert text_problems(recipe, name) == []
    # Must-fail: each field reworded or gone.
    for key in TEXT_FIELDS:
        assert text_problems(dict(recipe, **{key: recipe[key] + "."}), name) != [], key
        assert text_problems({k: v for k, v in recipe.items() if k != key}, name) != [], key


@pytest.mark.parametrize("name", NAMES)
def test_the_rationale_cites_an_existing_entry_for_every_value(name):
    rationale, row = load(name)["rationale"], STARTERS[name]
    assert cite_problems(rationale, row["cites"], row["story"]) == []
    # Must-fail: any one cited entry gone, and a cite of an entry that does not exist.
    for entry in {e for _, _, e in row["cites"] if e is not None}:
        assert cite_problems(rationale.replace(entry, ""), row["cites"], row["story"]) != [], entry
    assert cite_problems(rationale + " 2026-10-27 (zzz)", row["cites"], row["story"]) != []


# ------------------------------------------------------------ golden manifest


@pytest.mark.parametrize("name", NAMES)
def test_the_golden_manifest_lists_the_recipe_at_both_rates(name):
    recipe_path(name)
    found = [e for e in json.loads(MANIFEST.read_text(encoding="utf-8"))["entries"] if e["name"] == name]
    assert len(found) == 1, found
    entry = found[0]
    assert {k: entry.get(k) for k in ("recipe", "rates", "mode")} == {
        "recipe": f"recipes/{name}.json", "rates": SAMPLE_RATES, "mode": "final"}, entry


# ------------------------------------------------------------ compile


def write_recipe(path, recipe):
    path.write_text(json.dumps(recipe, indent=2) + "\n", encoding="utf-8", newline="\n")
    return path


def spacing(tapdump, path, fs, out_dir, *extra):
    """(result, {ear: min_distance_hz}) of arcani-tapdump --spacing."""
    out_dir.mkdir(parents=True, exist_ok=True)
    r = common.run(tapdump, [path, fs, out_dir, "--spacing", *extra])
    if r.returncode != 0:
        return r, None
    lines = [line.split("\t") for line in (out_dir / "spacing.tsv").read_text(encoding="utf-8").splitlines()]
    rows = [dict(zip(lines[0], line)) for line in lines[1:]]
    assert [x["ear"] for x in rows] == ["left", "right"] and all(x["has_pair"] == "1" for x in rows), rows
    return r, {x["ear"]: float(x["min_distance_hz"]) for x in rows}


@pytest.mark.parametrize("name, fs", NAME_RATES)
def test_the_validator_passes_in_final_mode_with_the_expected_spacing(tapdump, tmp_path, name, fs):
    r, found = spacing(tapdump, recipe_path(name), fs, tmp_path, "--final")
    assert r.returncode == 0, r.stdout + r.stderr
    want = dict(zip(common.EARS, STARTERS[name]["spacing_hz"], strict=True))
    assert set(found) == set(want)
    for ear, distance in found.items():
        assert want[ear] >= sp.rule_hz()
        assert abs(distance - want[ear]) <= sp.frequency_error(), (ear, distance, want[ear])


@pytest.mark.parametrize("name, fs", NAME_RATES)
def test_must_fail_compiles_are_rejected_by_rule(tapdump, tmp_path, name, fs):
    recipe = load(name)
    if "gamma_pac" in recipe:
        # The zero-level check: gamma sounds from the first sample, the theta reference does not.
        # A gamma layer that is itself silent at 0 s (Relax) would pass, so its own gain goes too.
        silent = copy.deepcopy(recipe)
        silent["gamma_pac"].pop("gain", None)
        silent["theta_reference"]["gain"] = {"initial": 0, "ramps": [{"start_s": 0, "duration_s": 1, "to": 1}]}
        r, _ = spacing(tapdump, write_recipe(tmp_path / "silent.json", silent), fs, tmp_path / "a")
        assert r.returncode == 1 and "rule=coupling.theta_silent" in r.stderr, r.stderr
        near = copy.deepcopy(recipe)
        near["theta_reference"]["carrier_hz"] = recipe["gamma_pac"]["carrier_hz"] + 40
        r, _ = spacing(tapdump, write_recipe(tmp_path / "near.json", near), fs, tmp_path / "b")
        assert r.returncode == 1 and "rule=spacing" in r.stderr, r.stderr
    if "binaural" in recipe:
        # The lower theta side frequency 35 Hz above the highest frequency of the right ear.
        b, near = recipe["binaural"], copy.deepcopy(recipe)
        top = b["carrier_left_hz"] + b["beat_rate_hz"] + b.get("beat_rate_cycle", {}).get("swing_hz", 0)
        near["theta_reference"]["carrier_hz"] = top + 35 + recipe["theta_reference"]["rate_hz"]
        r, _ = spacing(tapdump, write_recipe(tmp_path / "near-binaural.json", near), fs, tmp_path / "d")
        assert r.returncode == 1 and "rule=spacing" in r.stderr and "binaural" in r.stderr, r.stderr
    # Final mode refuses a stored gain measured on other audio.
    stale = copy.deepcopy(recipe)
    stale["theta_reference"]["am_depth_percent"] = 50
    r, _ = spacing(tapdump, write_recipe(tmp_path / "stale.json", stale), fs, tmp_path / "c", "--final")
    assert r.returncode == 1 and "rule=final.loudness_hash" in r.stderr, r.stderr


# ------------------------------------------------------------ windows


class Window:
    """Engine and reference taps of one place, final mode, cut so that the
    first frame is half a theta cycle from a coupling point: each theta cycle
    then holds one whole burst or swell."""

    def __init__(self, tapdump, name, fs, place, out_dir):
        self.recipe = load(name)
        self.fs = fs
        self.where = f"{name} {place} at {fs} Hz"
        center = dict(STARTERS[name]["windows"])[place]
        end = gc.seconds_to_samples(float(self.recipe["length_s"]), fs)
        length = STARTERS[name]["window_s"] * fs
        rate = float(self.recipe["theta_reference"]["rate_hz"])
        cycle = fs / rate
        first = min(max(0, gc.seconds_to_samples(center, fs) - length // 2), end - length - int(np.ceil(cycle)))
        total = length + int(np.ceil(cycle))
        path = recipe_path(name)
        eng = gc.dump_window(tapdump, path, fs, first, total, out_dir, final=True)
        ref = gc.stub_chain().render(path, fs, frames=total, start=first, mode="final")
        phase = float(self.recipe.get("gamma_pac", {}).get("coupling_phase_deg", 0)) / 360.0 + 0.5
        skip = int(round((np.ceil(first / cycle - phase) + phase) * cycle)) - first
        # The end window keeps the last frames: everything but the depth cut reads the whole dump.
        self.first, self.total, self.end = first, total, end
        self.eng, self.ref = eng, {k: np.asarray(ref[k]) for k in gc.TAP_KEYS}
        self.cut = slice(skip, skip + length)

    def left(self, key):
        return gc.channel(self.eng[key], 0)[self.cut]


def match_problems(w):
    """Each ear of every tap within row reference-match, and the match assertion where both sides are above the silent
    floor."""
    mod = gc.reference_match()
    threshold, floor = table_row("reference-match").value, table_row("reference-match-min-level").value
    p = []
    for key in gc.TAP_KEYS:
        for c, ear in enumerate(common.EARS):
            e, r = gc.channel(w.eng[key], c), gc.channel(w.ref[key], c)
            d = mod.difference_dbfs(e, r)
            if not d < threshold:
                p.append(f"{key} {ear}: {d} dBFS from the reference")
            if mod.level_dbfs(e) >= floor and mod.level_dbfs(r) >= floor:
                a = mod.match(f"{key} {ear}", e, r)
                if a["result"] != "pass":
                    p.append(str(a))
    return p


def frequency_problems(w, recipe=None, binaural=None):
    """Carriers and rates of the modulated layers, and each ear of the binaural
    layer by the rate and continuity of its phase against its schedule in
    absolute session time. A constant offset and the first and last 0.5 s of the
    window are covered by the reference match.
    `binaural` replaces the engine's tap."""
    fr = assertion("frequency")
    recipe = recipe or w.recipe
    t, g = recipe["theta_reference"], recipe.get("gamma_pac")
    results = [fr.check("theta carrier", fr.carrier_hz(w.left("theta"), w.fs), float(t["carrier_hz"])),
               fr.check("theta rate", fr.rate_hz(w.left("theta"), w.fs), float(t["rate_hz"]))]
    if g is not None:
        # A coupled gamma envelope also has lines at the theta rate: read from the gamma range up.
        floor = table_row("gamma-rate").min
        results += [fr.check("gamma carrier", fr.carrier_hz(w.left("gamma"), w.fs), float(g["carrier_hz"])),
                    fr.check("gamma rate", fr.rate_hz(w.left("gamma"), w.fs, min_hz=floor), float(g["rate_hz"]))]
    b = recipe.get("binaural")
    if b is not None:
        tap = w.eng["binaural"] if binaural is None else binaural
        at = np.arange(w.first, w.first + w.total, dtype=np.float64) / w.fs
        left = float(b["carrier_left_hz"]) * at
        cycles = (left, left + fr.curve_phase(at, b["beat_rate_hz"], b.get("beat_rate_cycle")))
        results += [fr.check_phase(f"binaural {ear}", gc.channel(tap, c), w.fs, cycles[c])
                    for c, ear in enumerate(common.EARS)]
    return [str(r) for r in results if r["result"] != "pass"]


def depth_problems(w, recipe=None):
    """Theta depth per theta cycle; the gamma layer's lines and levels against
    the component table of the recipe, whose side frequencies scale with the depth."""
    recipe = recipe or w.recipe
    t = recipe["theta_reference"]
    results = [assertion("am_depth").check("theta depth", w.left("theta"), w.fs, float(t["rate_hz"]),
                                           float(t["am_depth_percent"]))]
    if "gamma_pac" in recipe:
        rows = cc.layer_rows(cc.as_rows(cc.reference_components().component_table(recipe)), "gamma_pac", "left")
        assert len(rows) > 1, rows
        results += assertion("component_check").check_static("gamma depth", w.left("gamma"), w.fs, rows)
    return [str(r) for r in results if r["result"] != "pass"]


def timing_problems(w, gamma=None):
    """Every swell or burst of the cut within row coupling-timing. The tool
    leaves out TRIM_S at each end, so the session's first swells are timed in
    the start cut played three times over: it holds whole cycles, so the
    middle copy measures each of them, the first whole one included."""
    g, t = w.recipe.get("gamma_pac"), w.recipe["theta_reference"]
    if g is None:
        return []
    gamma, theta = w.left("gamma") if gamma is None else gamma, w.left("theta")
    runs = [(w.where, gamma, theta)]
    if w.first == 0:
        runs.append((f"{w.where}, first swells", np.tile(gamma, 3), np.tile(theta, 3)))
    results = [assertion("coupling_timing").check(
        where, gam, the, w.fs, float(t["rate_hz"]), t["shape"], float(g["coupling_phase_deg"]),
        coupling=g["coupling"], gamma_rate_hz=float(g["rate_hz"])) for where, gam, the in runs]
    return [str(r) for r in results if r["result"] != "pass"]


def schedule_problems(w, name, before, after, gain):
    """after / before is the law of the gain member `gain` on every frame, never
    exactly 0 where the law is above 0 (the start of a ramp is below the match
    limit), and the ramp tool finds no change shorter than its row."""
    tool = gc.tool()
    frames = np.arange(w.first, w.first + w.total, dtype=np.uint64)
    want = gc.reference_gain().values(gain, w.fs, frames)
    est = tool.estimate(before, after)
    read = ~np.isnan(est)
    p = []
    if np.count_nonzero(read) < w.total // 2:
        p.append(f"{name} gain is read on only {np.count_nonzero(read)} of {w.total} frames")
    if not np.any(read):
        return p
    worst = float(np.max(np.abs(est[read] - want[read])))
    if not worst < 10.0 ** (table_row("reference-match").value / 20.0):
        p.append(f"{name} gain {worst} off its schedule")
    silent = np.count_nonzero((est[read] == 0.0) & (want[read] > 0.0))
    if silent:
        p.append(f"{name} gain is exactly 0 on {silent} frames where its schedule is above 0")
    r = tool.check(f"{name} ramps", before, after, w.fs)
    if r["result"] != "pass":
        p.append(str(r))
    return p


def gain_problems(w, recipe=None, **doctored):
    """In each ear, the master gain (the output over the join times the stored
    gain) and the gain of each layer the recipe has (its after-gain tap over its
    before-gain tap; 1.0 throughout without a gain member) follow their schedules.
    `doctored` taps replace the engine's."""
    recipe = recipe or w.recipe
    eng = dict(w.eng, **doctored)
    linear = gc.stub_chain().linear_gain(float(recipe["loudness_gain_db"]))
    p = []
    for c, ear in enumerate(common.EARS):
        p += schedule_problems(w, f"master {ear}", gc.channel(eng["join"], c) * linear, gc.channel(eng["output"], c),
                               recipe.get("master", {}).get("gain"))
        for before, after, layer in gc.LAYER_PAIRS:
            if layer in recipe:
                p += schedule_problems(w, f"{layer} {ear}", gc.channel(eng[before], c), gc.channel(eng[after], c),
                                       recipe[layer].get("gain"))
    return p


def limiter_problems(eng):
    r = assertion("limiter").check_limiter_idle(eng["output"], eng["master_gained"], eng["limiter_gain"])
    return [] if r["result"] == "pass" else [str(r)]


def channel_problems(eng, recipe):
    """No binaural layer: left and right hold the same bits in every tap, and the
    binaural taps are +0.0. With one (Sleep, which has no gamma PAC layer): the
    same bits in the theta reference taps and the stereo bus, different ears in
    the binaural taps, and the gamma taps +0.0."""
    def equal(key):
        return np.array_equal(gc.channel(eng[key], 0).view(np.uint64), gc.channel(eng[key], 1).view(np.uint64))

    if "binaural" not in recipe:
        same, different, silent = gc.TAP_KEYS, (), ("binaural", "binaural_gained")
    else:
        assert "gamma_pac" not in recipe, "no starter runs gamma and binaural together"
        same, different = ("theta", "theta_gained", "bus"), ("binaural", "binaural_gained")
        silent = ("gamma", "gamma_gained")
    p = [f"{key}: left and right differ" for key in same if not equal(key)]
    p += [f"{key}: left and right are equal" for key in different if equal(key)]
    p += [f"{key} is not +0.0" for key in silent if not gc.reference_match().all_positive_zero(eng[key])]
    return p


def assert_ears_blamed(problems, name, ears):
    """One problem for each of `ears`, in ear order, each naming `name` and its ear, and no other problem."""
    assert len(problems) == len(ears), problems
    for ear, problem in zip(ears, problems, strict=True):
        assert f"'{name} {ear}'" in problem, problems


def click_problems(eng, fs):
    p = []
    for key in ("theta_gained", "gamma_gained", "binaural_gained", "output"):
        for c, ear in enumerate(common.EARS):
            r = gc.clicks().check(f"{key} {ear}", gc.channel(eng[key], c), fs)
            if r["result"] != "pass":
                p.append(str(r))
    return p


@pytest.mark.parametrize("name", NAMES)
def test_the_windows_cover_every_place_and_whole_cycles(name):
    row = STARTERS[name]
    places = dict(row["windows"])
    assert PLACES <= set(places) or "loop" not in row["recipe"], places
    loop, length = row["recipe"].get("loop"), row["recipe"]["length_s"]
    if loop is not None:
        seams = tuple(range(loop["opening_s"] + loop["body_s"], length, loop["body_s"]))
        assert seams == row["seams_s"] and places["seam"] in seams
    else:
        assert row["seams_s"] == ()
    assert places["end"] == length
    # The start, middle, and end of every gain ramp, of the master and of each layer.
    for schedule, gain in gc.schedules(row["recipe"]).items():
        for ramp in gain["ramps"]:
            want = {ramp["start_s"] + share * ramp["duration_s"] for share in (0, 0.5, 1)}
            assert want <= set(places.values()), (schedule, sorted(want), places)
    # The quarter points of the first beat rate cycle: bottom, rising, top, falling, bottom.
    cycle = row["recipe"].get("binaural", {}).get("beat_rate_cycle")
    if cycle is not None:
        want = {share * cycle["period_s"] for share in (0, 0.25, 0.5, 0.75, 1)}
        assert want <= set(places.values()), (sorted(want), places)
    if "fade start" in places:
        assert places["fade start"] == row["recipe"]["master"]["gain"]["ramps"][-1]["start_s"]
    for layer in ("theta_reference", "gamma_pac"):
        if layer in row["recipe"]:
            cycles = row["window_s"] * row["recipe"][layer]["rate_hz"]
            assert cycles == int(cycles), layer


@pytest.mark.parametrize("name, fs, place", WINDOW_CASES)
def test_the_window_passes_every_signal_check(tapdump, tmp_path, name, fs, place):
    w = Window(tapdump, name, fs, place, tmp_path)
    assert w.cut.start >= 0 and w.cut.stop <= w.total
    problems = (match_problems(w) + timing_problems(w) + frequency_problems(w) + depth_problems(w) + gain_problems(w)
                + limiter_problems(w.eng) + click_problems(w.eng, fs) + channel_problems(w.eng, w.recipe))
    assert problems == [], w.where
    if place == "end":
        assert w.first + w.total == w.end
        assert np.any(w.eng["output"] != 0.0)
        if float(w.recipe["master"]["gain"]["ramps"][-1]["to"]) == 0.0:
            assert np.all(common.quantize_24(w.eng["output"][-2:]) == 0), "the final sample is not zero"


@pytest.mark.parametrize("name, fs", NAME_RATES)
def test_each_window_check_catches_a_doctored_window(tapdump, tmp_path, name, fs):
    w = Window(tapdump, name, fs, "body", tmp_path)
    eng = {k: v.copy() for k, v in w.eng.items()}
    # Coupling: the gamma layer later than the row allows.
    if "gamma_pac" in w.recipe:
        late = gc.seconds_to_samples(2.0 * table_row("coupling-timing").value / 1000.0, fs)
        assert timing_problems(w, np.roll(w.left("gamma"), late)) != []
    # Carrier, rate, and depth: the same signal judged against other values.
    for layer in ("theta_reference", "gamma_pac"):
        if layer not in w.recipe:
            continue
        for key, step in (("carrier_hz", 2.0 * table_row("frequency-accuracy").value),
                          ("rate_hz", 2.0 * table_row("frequency-accuracy").value), ("am_depth_percent", -10)):
            other = copy.deepcopy(w.recipe)
            other[layer][key] += step
            check = depth_problems if key == "am_depth_percent" else frequency_problems
            assert check(w, other) != [], (layer, key)
    # Binaural layer: the left carrier moves both ears, the beat rate and its start phase the right ear only.
    if "binaural" in w.recipe:
        step = 2.0 * table_row("frequency-accuracy").value
        cases = [(("carrier_left_hz",), step, common.EARS), (("beat_rate_hz",), step, ("right",))]
        if "beat_rate_cycle" in w.recipe["binaural"]:
            cases.append((("beat_rate_cycle", "start_phase_deg"), 2, ("right",)))
        for keys, change, ears in cases:
            other = copy.deepcopy(w.recipe)
            holder = other["binaural"]
            for key in keys[:-1]:
                holder = holder[key]
            holder[keys[-1]] += change
            assert_ears_blamed(frequency_problems(w, other), "binaural", ears)
    # Gain: a fade half as long as the shortest allowed, in the middle of the body.
    short = gc.seconds_to_samples(gc.ramp_min_ms() / 2000.0, fs)
    fade = gc.gain_curve(w.total, 1.0, [(w.total // 2, gc.raised_cosine(1.0, 0.5, short), 0.5)])
    after_taps = {"master": "output", **{layer: after for _, after, layer in gc.LAYER_PAIRS if layer in w.recipe}}
    for schedule, tap in after_taps.items():
        for ears in (common.EARS, ("right",)):
            doctored = eng[tap].copy()
            for ear in ears:
                doctored[common.EARS.index(ear)::2] *= fade
            faded = gain_problems(w, **{tap: doctored})
            # Only the faded gain is blamed, in the faded ears only, by its law and by the ramp tool.
            assert len(faded) == 2 * len(ears), faded
            for ear, law, ramps in zip(ears, faded[::2], faded[1::2], strict=True):
                assert law.startswith(f"{schedule} {ear} gain ") and "off its schedule" in law, faded
                assert f"{schedule} {ear} ramps" in ramps and "gain-ramp-min" in ramps, faded
    # A silent join: no frame can be read, which is a problem returned, not an error raised.
    assert gain_problems(w, join=np.zeros_like(eng["join"])) == [
        f"master {ear} gain is read on only 0 of {w.total} frames" for ear in common.EARS]
    # Limiter: one sample reduced. Clicks: one sample of one ear moved. Channels: one left bit.
    at = 2 * (w.total // 2)
    reduced = dict(eng, limiter_gain=eng["limiter_gain"].copy())
    reduced["limiter_gain"][at:at + 2] = 0.5
    assert limiter_problems(reduced) != []
    for tap, ear in (("output", "left"), ("output", "right"), ("binaural_gained", "right")):
        moved = dict(eng, **{tap: eng[tap].copy()})
        moved[tap][at + common.EARS.index(ear)] += 0.1
        assert_ears_blamed(click_problems(moved, fs), tap, (ear,))
    if "binaural" not in w.recipe:
        bit = dict(eng, output=eng["output"].copy())
        bit["output"][at] = np.nextafter(bit["output"][at], 2.0)
        assert channel_problems(bit, w.recipe) == ["output: left and right differ"]
    else:
        # One right-ear bit in theta, one gamma sample not +0.0, the right binaural ear copied from the left.
        for key in ("theta", "theta_gained", "bus"):
            bit = dict(eng, **{key: eng[key].copy()})
            bit[key][at + 1] = np.nextafter(bit[key][at + 1], 2.0)
            assert channel_problems(bit, w.recipe) == [f"{key}: left and right differ"]
        for key in ("gamma", "gamma_gained"):
            sounding = dict(eng, **{key: eng[key].copy()})
            sounding[key][at + 1] = np.nextafter(0.0, 1.0)
            assert channel_problems(sounding, w.recipe) == [f"{key} is not +0.0"]
        for key in ("binaural", "binaural_gained"):
            copied = dict(eng, **{key: np.repeat(gc.channel(eng[key], 0), 2)})
            assert channel_problems(copied, w.recipe) == [f"{key}: left and right are equal"]
    # Reference: a difference of twice the row in both ears, then in the right ear only.
    ref, off = w.ref, 2.0 * 10.0 ** (table_row("reference-match").value / 20.0)
    for ears in (common.EARS, ("right",)):
        moved = ref["output"].copy()
        for ear in ears:
            moved[common.EARS.index(ear)::2] += off
        w.ref = dict(ref, output=moved)
        found = match_problems(w)
        # Each ear by the difference and by the match assertion.
        assert len(found) == 2 * len(ears), found
        for ear, *pair in zip(ears, found[::2], found[1::2], strict=True):
            assert all(f"output {ear}" in x for x in pair), found


@pytest.mark.parametrize("name, fs", NAME_RATES)
def test_the_start_window_checks_catch_late_first_swells_a_wrong_layer_ramp_and_swapped_ears(
        tapdump, tmp_path, name, fs):
    w = Window(tapdump, name, fs, "start", tmp_path)
    assert w.first == 0
    if "gamma_pac" in w.recipe:
        # The gamma layer 20 ms late (ten times the row) in the first 0.45 s of the session only: inside the
        # tool's trim, so only the repeated start cut shows it.
        late = gc.seconds_to_samples(10.0 * table_row("coupling-timing").value / 1000.0, fs)
        until = gc.seconds_to_samples(0.45, fs) - w.cut.start
        gamma = w.left("gamma").copy()
        gamma[:until] = np.roll(gamma, late)[:until]
        found = timing_problems(w, gamma)
        assert len(found) == 1 and "first swells" in found[0], found
    # Each ramped layer silent for the first second, and its ramp judged against one twice as long.
    for _, after, layer in gc.LAYER_PAIRS:
        if "gain" in w.recipe.get(layer, {}):
            zeroed = w.eng[after].copy()
            zeroed[:2 * fs] = 0.0
            found = gain_problems(w, **{after: zeroed})
            for ear in common.EARS:
                assert any(p.startswith(f"{layer} {ear} gain is exactly 0 on ") for p in found), found
            other = copy.deepcopy(w.recipe)
            other[layer]["gain"]["ramps"][0]["duration_s"] *= 2
            found = gain_problems(w, other)
            assert len(found) == len(common.EARS), found
            for ear, problem in zip(common.EARS, found, strict=True):
                assert problem.startswith(f"{layer} {ear} gain ") and "off its schedule" in problem, found
    if "binaural" in w.recipe:
        # The ears swapped, where the beat rate is smallest (Sleep: at most 0.20 Hz in this window).
        swapped = w.eng["binaural"].reshape(-1, 2)[:, ::-1].reshape(-1)
        assert_ears_blamed(frequency_problems(w, binaural=swapped), "binaural", common.EARS)


@pytest.mark.parametrize("name, fs", BEAT_CYCLE_RATES)
def test_the_beat_top_window_catches_a_wrong_swing(tapdump, tmp_path, name, fs):
    """A swing error is largest at the top of the cycle, and below the row where the beat rate crosses its center."""
    w = Window(tapdump, name, fs, "beat top", tmp_path)
    assert frequency_problems(w) == []
    other = copy.deepcopy(w.recipe)
    other["binaural"]["beat_rate_cycle"]["swing_hz"] += 2.0 * table_row("frequency-accuracy").value
    assert_ears_blamed(frequency_problems(w, other), "binaural", ("right",))


# ------------------------------------------------------------ full length (--scan-tier full)


def report_problems(report, recipe, fs, seams_s):
    p = common.limiter_idle_problems(report)
    names = [a["name"] for a in report["assertions"]]
    if names != REPORT_ASSERTIONS:
        p.append(f"assertions {names}, want {REPORT_ASSERTIONS}")
    for a in report["assertions"]:
        # Render speed is judged on the reference machine only (loudness_common.clean_env).
        if a["result"] != ("not_applicable" if a["name"] == "render speed" else "pass"):
            p.append(f"{a['name']}: {a}")
    want = {"sample_rate": fs, "mode": "final", "frames": gc.seconds_to_samples(float(recipe["length_s"]), fs)}
    p += [f"{k} {report[k]!r}, want {v!r}" for k, v in want.items() if report[k] != v]
    seams = [gc.seconds_to_samples(s, fs) for s in seams_s]
    if (report.get("loop") or {}).get("seam_frames", []) != seams:
        p.append(f"loop {report.get('loop')}, want seams {seams}")
    return p


@pytest.mark.parametrize("name, fs", NAME_RATES)
def test_full_length_final_render_passes_every_assertion_and_ends_at_zero(request, render, tmp_path, name, fs):
    if request.config.getoption("--scan-tier") != "full":
        pytest.skip("the full-length starter renders run at --scan-tier full")
    recipe = load(name)
    wav, path = tmp_path / "x.wav", tmp_path / "x.report.json"
    try:
        r = common.run(render, [recipe_path(name), "--out", wav, "--report", path, "--rate", fs, "--mode", "final",
                                "--loudness"], timeout=900, env=lc.clean_env())
        assert r.returncode == 0, r.stdout + r.stderr
        report = json.loads(path.read_text(encoding="utf-8"))
        assert report_problems(report, recipe, fs, STARTERS[name]["seams_s"]) == []
        # Must-fail: one failed assertion, one missing.
        failed = copy.deepcopy(report)
        failed["assertions"][2]["result"] = "fail"
        assert report_problems(failed, recipe, fs, STARTERS[name]["seams_s"]) != []
        assert report_problems(dict(report, assertions=report["assertions"][:-1]), recipe, fs,
                               STARTERS[name]["seams_s"]) != []
        _, frames, rate = common.wav_layout(wav)
        assert (frames, rate) == (report["frames"], fs)
        assert list(common.read_frames(wav, frames - 1, 1)) == [0, 0], "the final sample is not zero"
        # Not a silent file: the middle of the session sounds in both ears.
        middle = common.read_frames(wav, frames // 2, fs // 10).reshape(-1, 2)
        assert np.all(np.any(middle != 0, axis=0))
    finally:
        gc.unlink(wav)
