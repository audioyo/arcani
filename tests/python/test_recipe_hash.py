"""Recipe hash in Python, and the shared hash vectors file (Story 1.1).

Definition (spec Design Notes): remove every hash-excluded path (tag
`hash-excluded` in recipes/recipe.schema.json) from the parsed recipe,
canonicalize the rest with RFC 8785, SHA-256 the UTF-8 bytes, write lowercase
hex. `engine_version` stays in the hash.

Contract with tools/recipe_hash.py (loaded by path, standard library only, no
engine code, no jsonschema):

- `hash_value(value: dict, schema: dict | None = None) -> str`: the recipe
  hash of a parsed recipe (schema defaults to `load_schema()`).
- `hash_bytes(data: bytes, schema: dict | None = None) -> str`:
  `hash_value(strict_loads(data), schema)`.
- `compute_vectors() -> dict[str, str]`: valid fixture file name (for example
  `both-layers.json`) to its hash, for every recipes/fixtures/valid/*.json.
- `python tools/recipe_hash.py --write-vectors` writes compute_vectors() to
  tests/data/recipe_hash_vectors.json as one JSON object, file name to hash.
  `--help` exits 0 and names `--write-vectors`.

tests/data/recipe_hash_vectors.json is written by that tool after the
implementation lands; until then the vectors tests fail on its absence.
tests/cpp/test_recipe.cpp checks the engine hash against the same file.

Matrix rows covered: reformatted (same hash), metadata edit (same hash),
audio edit (different hash), integer form (7.0 hashes as 7).

Story 6.3: `/when_to_use` and `/evidence_strength` are hash-excluded too; an
edit or a removal changes neither the recipe hash nor the loudness hash
(`loudness_hash_value`). No fixture has them, so the base recipe gets them
here; with them it keeps its pinned hash.
"""

import ast
import copy
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
VALID = REPO_ROOT / "recipes" / "fixtures" / "valid"
SCHEMA = REPO_ROOT / "recipes" / "recipe.schema.json"
TOOL = REPO_ROOT / "tools" / "recipe_hash.py"
VECTORS = REPO_ROOT / "tests" / "data" / "recipe_hash_vectors.json"
HEX64 = re.compile(r"[0-9a-f]{64}")

BASE = "both-layers.json"
SAME_AS_BASE = [
    "both-layers-reformatted.json",
    "both-layers-metadata-edited.json",
    "both-layers-without-loudness-fields.json",
]
DIFFERENT_FROM_BASE = [
    "both-layers-seed-changed.json",
    "both-layers-engine-version-changed.json",
    "both-layers-schema-minor-changed.json",
    "both-layers-length-changed.json",
    "both-layers-loudness-target-changed.json",
    "both-layers-theta-carrier-changed.json",
    "both-layers-binaural-carrier-left-changed.json",
    "both-layers-beat-rate-changed.json",
    "theta-reference-only.json",
    "binaural-only.json",
]
SAME_PAIRS = [("minimal-seed-7.json", "minimal-seed-7-0.json")]

TEXT_FIELDS = {"/when_to_use": "Before a task", "/evidence_strength": "Weak"}  # Story 6.3
HASH_EXCLUDED = ["/author", "/date", "/rationale", *TEXT_FIELDS, "/loudness_gain_db", "/loudness_hash"]
IN_HASH = ["/schema_version", "/engine_version", "/seed", "/length_s", "/loudness_target_lufs",
           "/theta_reference/carrier_hz", "/theta_reference/rate_hz",
           "/theta_reference/am_depth_percent", "/theta_reference/shape",
           "/binaural/carrier_left_hz", "/binaural/beat_rate_hz"]
# Story 2.2: every gamma_pac field is in the hash. Checked against a gamma
# fixture, since the base recipe has no gamma layer.
GAMMA_BASE = "gamma-uncoupled-40hz-25pct.json"
GAMMA_IN_HASH = ["/gamma_pac/carrier_hz", "/gamma_pac/rate_hz", "/gamma_pac/am_depth_percent",
                 "/gamma_pac/carrier_wave", "/gamma_pac/coupling"]
GAMMA_FIXTURES = ["gamma-uncoupled-40hz-25pct.json", "gamma-uncoupled-40hz-100pct.json",
                  "gamma-uncoupled-60hz-25pct.json", "gamma-uncoupled-60hz-100pct.json",
                  "theta-gamma-uncoupled.json", "gamma-carrier-rule-200hz-60hz.json",
                  "gamma-carrier-wave-triangle.json", "gamma-carrier-wave-softened-square.json"]
# Story 2.3: the coupling phase is in the hash too. Checked against a coupled
# fixture, since no uncoupled fixture has the field.
SWELL_BASE = "swell-sawtooth-90deg-25pct.json"
SWELL_IN_HASH = ["/gamma_pac/coupling_phase_deg", "/gamma_pac/coupling", "/gamma_pac/am_depth_percent"]
SWELL_FIXTURES = ["swell-sine-0deg-100pct.json", "swell-sawtooth-90deg-25pct.json",
                  "swell-smoothed-on-off-180deg-100pct.json", "swell-reverse-saw-270deg-25pct.json",
                  "swell-gamma-depth-0-no-theta.json", "swell-no-theta.json", "swell-theta-depth-0.json",
                  "swell-no-coupling-phase.json", "uncoupled-with-coupling-phase.json"]
# Story 2.5: the beat rate cycle and the waveform are in the hash too.
# Checked against the cycle fixture, since no earlier fixture has them.
BINAURAL_BASE = "binaural-cycle-sleep.json"
BINAURAL_IN_HASH = ["/binaural/beat_rate_cycle/swing_hz", "/binaural/beat_rate_cycle/period_s",
                    "/binaural/beat_rate_cycle/start_phase_deg", "/binaural/waveform"]
BINAURAL_FIXTURES = ["binaural-beat-0.json", "binaural-beat-6.json", "binaural-beat-29.json",
                     "binaural-cycle-sleep.json", "binaural-waveform-triangle.json",
                     "binaural-cycle-below-0.json", "binaural-cycle-above-30.json"]
# Story 2.6: the theta and gamma rate cycles are in the hash too. Checked
# against the fixture that curves both layers.
RATE_CYCLE_BASE = "gamma-cycle-swell-theta-cycle.json"
RATE_CYCLE_IN_HASH = ["/theta_reference/rate_cycle/swing_hz", "/theta_reference/rate_cycle/period_s",
                      "/theta_reference/rate_cycle/start_phase_deg", "/gamma_pac/rate_cycle/swing_hz",
                      "/gamma_pac/rate_cycle/period_s", "/gamma_pac/rate_cycle/start_phase_deg"]
RATE_CYCLE_FIXTURES = ["theta-cycle-sine.json", "theta-cycle-smoothed-on-off.json", "gamma-cycle-uncoupled.json",
                       "swell-theta-cycle.json", "bursts-theta-cycle.json", "gamma-cycle-swell-theta-cycle.json",
                       "theta-cycle-below-1.json", "theta-cycle-above-6.json", "gamma-cycle-below-30.json",
                       "gamma-cycle-above-60.json", "gamma-cycle-carrier-rule.json"]
# Story 2.7: the loop members are in the hash too, checked against the
# looping swell fixture; a recipe without loop keeps its hash (PINNED_HASHES).
LOOP_BASE = "loop-swell-theta-cycle.json"
LOOP_IN_HASH = ["/loop/mode", "/loop/opening_s", "/loop/body_s", "/loop/max_run_time_min"]
# Story 4.4: every gain member is in the hash (docs/signal-spec.md, Gain
# ramps, Recipe fields), checked against the fixture that carries it; the
# tool reads each ramps array as one leaf.
GAIN_IN_HASH = {
    "/theta_reference/gain/initial": "gain-ramp-in-loop.json",
    "/theta_reference/gain/ramps": "gain-ramp-in-loop.json",
    "/gamma_pac/gain/initial": "gain-ramp-in-loop.json",
    "/gamma_pac/gain/ramps": "gain-ramp-in-loop.json",
    "/binaural/gain/initial": "gain-master-fade.json",
    "/binaural/gain/ramps": "gain-master-fade.json",
    "/master/gain/initial": "gain-master-fade.json",
    "/master/gain/ramps": "gain-master-fade.json",
}
GAIN_OBJECTS = ("/theta_reference/gain", "/gamma_pac/gain", "/binaural/gain", "/master", "/master/gain")
# Hashes committed before Story 2.6 (tests/data/recipe_hash_vectors.json at
# the story's baseline): a recipe without a rate_cycle keeps its hash.
PINNED_HASHES = {
    "both-layers.json": "fd3e0508393b78386fa9a6f62e6b6282ca0e268648661eececa4fac3430a8a4c",
    "binaural-cycle-sleep.json": "4000f530933fe86e0b6c41b912a3631fdefeec04605876b43b2cb2c3a9a08ccd",
    "bursts-40hz.json": "aea05ab7cdb13eb5c50fd646fc52c54cef3427360732ba7171302acbbbbacf00",
    "swell-sine-0deg-100pct.json": "0be4174c011e80bff161296afc12759a05b26f6725d7126aa47b61c9c963df91",
    "theta-sine-6hz.json": "04ed6231e6adf1a9d7c142b3db9f1544470dc3ae6a5deaddd2d00317d022b454",
    "gamma-uncoupled-40hz-25pct.json": "a6f794f64b5747da245f3fc302153b4b03b0ace6ab5d4d1c6a805ae952f2acc4",
}


def load_tool():
    assert TOOL.is_file(), f"missing {TOOL}"
    spec = importlib.util.spec_from_file_location("recipe_hash", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fixture(name):
    return (VALID / name).read_bytes()


def base_value():
    return json.loads(fixture(BASE).decode("utf-8"))


def full_value():
    """The base recipe with the Story 6.3 text fields, so it has every hash-excluded field."""
    value = base_value()
    for pointer, text in TEXT_FIELDS.items():
        value = put(value, pointer, text)
    return value


def get(doc, pointer):
    for part in pointer[1:].split("/"):
        doc = doc[part]
    return doc


def put(doc, pointer, value):
    doc = copy.deepcopy(doc)
    parts = pointer[1:].split("/")
    target = doc
    for part in parts[:-1]:
        target = target[part]
    target[parts[-1]] = value
    return doc


def drop(doc, pointer):
    doc = copy.deepcopy(doc)
    parts = pointer[1:].split("/")
    target = doc
    for part in parts[:-1]:
        target = target[part]
    del target[parts[-1]]
    return doc


def changed(value):
    if isinstance(value, bool):
        raise AssertionError("no boolean recipe field")
    if isinstance(value, (int, float)):
        return value + 1
    if value == "1.0":
        return "1.1"
    if re.fullmatch(r"\d+\.\d+\.\d+", value):
        return value[:-1] + str((int(value[-1]) + 1) % 10)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return "2030-01-01"
    if HEX64.fullmatch(value):
        return hashlib.sha256(value.encode()).hexdigest()
    return value + " edited"


def test_hash_is_lowercase_hex_and_follows_the_definition():
    tool = load_tool()
    value = full_value()
    got = tool.hash_value(value)
    assert HEX64.fullmatch(got)
    stripped = value
    for pointer in HASH_EXCLUDED:
        stripped = drop(stripped, pointer)
    assert got == hashlib.sha256(tool.canonicalize(stripped)).hexdigest()
    assert tool.hash_bytes(fixture(BASE)) == got


def test_hash_equals_sha256_of_the_hand_written_canonical_text():
    # Written out by hand from both-layers.json, not by the tool: hash-excluded
    # fields removed, keys sorted, integral numbers without a fraction.
    # tests/cpp/test_recipe.cpp checks the same literal and hex on the engine.
    canonical = (
        '{"binaural":{"beat_rate_hz":6,"carrier_left_hz":400},"engine_version":"0.0.1",'
        '"length_s":600,"loudness_target_lufs":-36,"schema_version":"1.0","seed":42,'
        '"theta_reference":{"am_depth_percent":0,"carrier_hz":200,"rate_hz":6,"shape":"sine"}}'
    ).encode("utf-8")
    want = hashlib.sha256(canonical).hexdigest()
    assert want == "fd3e0508393b78386fa9a6f62e6b6282ca0e268648661eececa4fac3430a8a4c"
    tool = load_tool()
    assert tool.canonicalize(drop(drop(drop(drop(drop(base_value(), "/author"), "/date"),
                                             "/rationale"), "/loudness_gain_db"),
                                  "/loudness_hash")) == canonical
    assert tool.hash_bytes(fixture(BASE)) == want


def test_hash_does_not_mutate_its_input():
    tool = load_tool()
    value = base_value()
    before = copy.deepcopy(value)
    tool.hash_value(value)
    assert value == before


@pytest.mark.parametrize("name", SAME_AS_BASE)
def test_reformatted_or_metadata_only_edit_keeps_the_hash(name):
    tool = load_tool()
    assert tool.hash_bytes(fixture(name)) == tool.hash_bytes(fixture(BASE))


@pytest.mark.parametrize("name", DIFFERENT_FROM_BASE)
def test_audio_edit_changes_the_hash(name):
    tool = load_tool()
    assert tool.hash_bytes(fixture(name)) != tool.hash_bytes(fixture(BASE))


@pytest.mark.parametrize("a, b", SAME_PAIRS)
def test_integer_form_hashes_like_the_integer(a, b):
    tool = load_tool()
    assert tool.hash_bytes(fixture(a)) == tool.hash_bytes(fixture(b))


@pytest.mark.parametrize("pointer", HASH_EXCLUDED)
def test_every_hash_excluded_field_is_ignored(pointer):
    tool = load_tool()
    value = full_value()
    assert tool.hash_value(value) == PINNED_HASHES[BASE]
    for edited in (put(value, pointer, changed(get(value, pointer))), drop(value, pointer)):
        assert tool.hash_value(edited) == tool.hash_value(value)
        assert tool.loudness_hash_value(edited) == tool.loudness_hash_value(base_value())


@pytest.mark.parametrize("pointer", IN_HASH)
def test_every_other_field_changes_the_hash(pointer):
    tool = load_tool()
    value = base_value()
    assert tool.hash_value(put(value, pointer, changed(get(value, pointer)))) != tool.hash_value(value)


def test_excluded_and_in_hash_lists_cover_every_leaf_tag():
    tool = load_tool()
    tags = tool.load_tags(tool.load_schema())
    assert sorted(p for p, t in tags.items() if t == "hash-excluded") == sorted(HASH_EXCLUDED)
    leaves = {p for p in tags if p not in ("/theta_reference", "/gamma_pac", "/binaural",
                                           "/binaural/beat_rate_cycle", "/theta_reference/rate_cycle",
                                           "/gamma_pac/rate_cycle", "/loop") + GAIN_OBJECTS}
    assert leaves == (set(HASH_EXCLUDED) | set(IN_HASH) | set(GAMMA_IN_HASH) | set(SWELL_IN_HASH)
                      | set(BINAURAL_IN_HASH) | set(RATE_CYCLE_IN_HASH) | set(LOOP_IN_HASH) | set(GAIN_IN_HASH))


@pytest.mark.parametrize("pointer", sorted(GAIN_IN_HASH))
def test_every_gain_field_changes_the_hash(pointer):
    tool = load_tool()
    value = json.loads(fixture(GAIN_IN_HASH[pointer]).decode("utf-8"))
    old = get(value, pointer)
    if isinstance(old, list):
        new = [dict(r, to=0.5 if r["to"] != 0.5 else 0.25) for r in old] if old else [{"start_s": 1, "duration_s": 1, "to": 0.5}]
    else:
        new = 0.5 if old != 0.5 else 0.25
    assert tool.hash_value(put(value, pointer, new)) != tool.hash_value(value)
    holder = pointer.rsplit("/gain", 1)[0] + "/gain"
    assert tool.hash_value(drop(value, holder)) != tool.hash_value(value)


@pytest.mark.parametrize("pointer", LOOP_IN_HASH)
def test_every_loop_field_changes_the_hash(pointer):
    tool = load_tool()
    path = VALID / LOOP_BASE
    assert path.is_file(), f"missing fixture {path} (Story 2.7)"
    value = json.loads(path.read_text(encoding="utf-8"))
    new = "focus" if pointer == "/loop/mode" else changed(get(value, pointer))
    assert tool.hash_value(put(value, pointer, new)) != tool.hash_value(value)
    without = drop(value, "/loop")
    assert tool.hash_value(without) != tool.hash_value(value)


@pytest.mark.parametrize("pointer", GAMMA_IN_HASH)
def test_every_gamma_field_changes_the_hash(pointer):
    tool = load_tool()
    path = VALID / GAMMA_BASE
    assert path.is_file(), f"missing fixture {path} (Story 2.2)"
    value = json.loads(path.read_text(encoding="utf-8"))
    assert tool.hash_value(put(value, pointer, changed(get(value, pointer)))) != tool.hash_value(value)


def test_gamma_fixtures_have_distinct_hashes():
    tool = load_tool()
    hashes = {}
    for name in GAMMA_FIXTURES:
        path = VALID / name
        assert path.is_file(), f"missing fixture {path} (Story 2.2)"
        hashes[name] = tool.hash_bytes(path.read_bytes())
    assert len(set(hashes.values())) == len(GAMMA_FIXTURES), hashes


@pytest.mark.parametrize("pointer", SWELL_IN_HASH)
def test_every_swell_field_changes_the_hash(pointer):
    tool = load_tool()
    path = VALID / SWELL_BASE
    assert path.is_file(), f"missing fixture {path} (Story 2.3)"
    value = json.loads(path.read_text(encoding="utf-8"))
    new = changed(get(value, pointer)) if pointer != "/gamma_pac/coupling" else "uncoupled"
    assert tool.hash_value(put(value, pointer, new)) != tool.hash_value(value)
    if pointer == "/gamma_pac/coupling_phase_deg":
        assert tool.hash_value(drop(value, pointer)) != tool.hash_value(value)


def test_swell_fixtures_have_distinct_hashes_from_each_other_and_the_gamma_fixtures():
    tool = load_tool()
    hashes = {}
    for name in SWELL_FIXTURES + GAMMA_FIXTURES:
        path = VALID / name
        assert path.is_file(), f"missing fixture {path}"
        hashes[name] = tool.hash_bytes(path.read_bytes())
    assert len(set(hashes.values())) == len(hashes), hashes


@pytest.mark.parametrize("pointer", BINAURAL_IN_HASH)
def test_every_binaural_cycle_and_waveform_field_changes_the_hash(pointer):
    tool = load_tool()
    path = VALID / BINAURAL_BASE
    assert path.is_file(), f"missing fixture {path} (Story 2.5)"
    value = json.loads(path.read_text(encoding="utf-8"))
    if pointer == "/binaural/waveform":
        # Absent means sine in the engine, but the recipe text differs, so the hash does.
        assert "waveform" not in value["binaural"]
        assert tool.hash_value(put(value, pointer, "sine")) != tool.hash_value(value)
        assert tool.hash_value(put(value, pointer, "triangle")) != tool.hash_value(put(value, pointer, "sine"))
        return
    assert tool.hash_value(put(value, pointer, changed(get(value, pointer)))) != tool.hash_value(value)


def test_binaural_fixtures_have_distinct_hashes():
    tool = load_tool()
    hashes = {}
    for name in BINAURAL_FIXTURES + ["binaural-only.json"]:
        path = VALID / name
        assert path.is_file(), f"missing fixture {path} (Story 2.5)"
        hashes[name] = tool.hash_bytes(path.read_bytes())
    assert len(set(hashes.values())) == len(hashes), hashes


@pytest.mark.parametrize("pointer", RATE_CYCLE_IN_HASH)
def test_every_theta_and_gamma_rate_cycle_field_changes_the_hash(pointer):
    tool = load_tool()
    path = VALID / RATE_CYCLE_BASE
    assert path.is_file(), f"missing fixture {path} (Story 2.6)"
    value = json.loads(path.read_text(encoding="utf-8"))
    assert tool.hash_value(put(value, pointer, changed(get(value, pointer)))) != tool.hash_value(value)
    # Dropping the whole rate_cycle changes it too.
    cycle = pointer.rsplit("/", 1)[0]
    assert tool.hash_value(drop(value, cycle)) != tool.hash_value(value)


def test_rate_cycle_fixtures_have_distinct_hashes_from_each_other_and_earlier_fixtures():
    tool = load_tool()
    hashes = {}
    for name in RATE_CYCLE_FIXTURES + SWELL_FIXTURES + GAMMA_FIXTURES + ["bursts-40hz.json", "theta-sine-6hz.json"]:
        path = VALID / name
        assert path.is_file(), f"missing fixture {path}"
        hashes[name] = tool.hash_bytes(path.read_bytes())
    assert len(set(hashes.values())) == len(hashes), hashes


def test_recipes_without_a_rate_cycle_keep_their_hashes():
    tool = load_tool()
    vectors = json.loads(VECTORS.read_text(encoding="utf-8"))
    for name, want in PINNED_HASHES.items():
        assert tool.hash_bytes(fixture(name)) == want, name
        assert vectors.get(name) == want, name


def test_tool_uses_only_the_standard_library():
    assert TOOL.is_file(), f"missing {TOOL}"
    tree = ast.parse(TOOL.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            mods = [node.module]
        else:
            continue
        for mod in mods:
            assert mod.split(".")[0] in sys.stdlib_module_names, f"non-stdlib import {mod}"


def test_cli_offers_write_vectors():
    assert TOOL.is_file(), f"missing {TOOL}"
    out = subprocess.run([sys.executable, str(TOOL), "--help"], capture_output=True, text=True,
                         cwd=REPO_ROOT, check=False)
    assert out.returncode == 0, out.stderr
    assert "--write-vectors" in out.stdout


def test_hash_vectors_file_exists_and_covers_every_valid_fixture():
    assert VECTORS.is_file(), f"missing {VECTORS}: run python tools/recipe_hash.py --write-vectors"
    data = json.loads(VECTORS.read_text(encoding="utf-8"))
    assert sorted(data) == sorted(p.name for p in VALID.glob("*.json"))
    for name, value in data.items():
        assert HEX64.fullmatch(value), name


def test_hash_vectors_file_is_current():
    tool = load_tool()
    assert VECTORS.is_file(), f"missing {VECTORS}: run python tools/recipe_hash.py --write-vectors"
    assert json.loads(VECTORS.read_text(encoding="utf-8")) == tool.compute_vectors()
