"""Recipe schema: field list, names, units, and tags (Story 1.1).

Contract with recipes/recipe.schema.json (JSON Schema draft 2020-12):

- `"$schema"` is `https://json-schema.org/draft/2020-12/schema` and the file
  is a valid schema of that draft.
- Every object (the root and each layer) is `"type": "object"` with
  `"additionalProperties": false`. Layers are fixed top-level keys
  (`theta_reference`, `binaural`), never an array. Local `$ref` into `$defs`
  is allowed; the walk below resolves it.
- Every property carries exactly one `x-arcani-tag`, a string, one of
  `hash-excluded`, `loudness-relevant`, `none`.
- Property names are snake_case. A property of type `number` holds a quantity
  and ends in a unit suffix (`_hz`, `_deg`, `_db`, `_lufs`, `_s`, `_percent`).
  `seed` (integer) is a count, not a quantity.
- Story 2.1: `theta_reference` requires `carrier_hz`, `rate_hz`,
  `am_depth_percent` (numbers, loudness-relevant) and `shape`, a string
  whose `enum` is exactly ["sine", "smoothed_on_off", "sawtooth",
  "reverse_saw", "custom"] in that order (`custom` is schema-valid so compile
  can reject it with a named rule; any other text fails the schema with the
  `enum` keyword).
- Story 2.2: `gamma_pac` (an optional object, the property right after
  `theta_reference`, tag `loudness-relevant`, additionalProperties false)
  requires, in this order, `carrier_hz`, `rate_hz`, `am_depth_percent`
  (numbers), `carrier_wave`, a string whose `enum` is exactly ["sine",
  "triangle", "softened_square"] (triangle and softened square are
  schema-valid so compile rejects them by name), and `coupling`, a string
  whose `enum` is exactly ["uncoupled"]. Every gamma property is
  `loudness-relevant`. `coupling` names the gamma depth setting; it is not a
  coupling target (no field may name a coupling target or a routing).
- Story 2.3: the `coupling` enum is exactly ["uncoupled", "smooth_swell"],
  and `gamma_pac` gains the optional `coupling_phase_deg` (number,
  `loudness-relevant`, not required), the property right after `coupling`.
  It is a setting of the gamma depth (where in the theta cycle the swell
  peaks), not a coupling target; phase text fails the schema with the `type`
  keyword. Its locked range (row coupling-phase) lives in the tables.
- Story 2.4: the `coupling` enum is exactly ["uncoupled", "smooth_swell",
  "bursts"]; bursts takes `coupling_phase_deg` as smooth_swell does.
- Story 2.5: `binaural` gains, in this order after `beat_rate_hz`, the
  optional `beat_rate_cycle` (an object, additionalProperties false, that
  requires `swing_hz`, `period_s`, and `start_phase_deg`, each a number) and
  the optional `waveform`, a string whose `enum` is exactly ["sine",
  "triangle"] (triangle is schema-valid so compile rejects it by name; absent
  means sine). Every new property is `loudness-relevant`. The cycle's locked
  ranges (rows rate-cycle-period and rate-cycle-start-phase) and its
  worst-case rate checks live in the tables and the validator, not the schema.
- Story 2.6: `theta_reference` gains the optional `rate_cycle` after `shape`,
  and `gamma_pac` the optional `rate_cycle` after `coupling_phase_deg`: each
  an object, additionalProperties false, that requires `swing_hz`,
  `period_s`, and `start_phase_deg`, each a number, the same shape as
  `binaural.beat_rate_cycle`. Every new property is `loudness-relevant`. Its
  locked ranges and worst-case checks live in the tables and the validator.
  A missing member is a `required` fault (invalid fixture
  theta-cycle-missing-start-phase.json).
- Story 2.7: the optional top-level `loop`, the property right after
  `binaural` (the last one): an object, additionalProperties false, that
  requires `mode`, a string whose `enum` is exactly ["focus", "learn"] (the
  mode names its max run time row), and `opening_s`, `body_s`, and
  `max_run_time_min`, each a number. Every loop property, `loop` itself
  included, is `loudness-relevant`. `_min` (minutes) joins the unit
  suffixes. The max run time rows and the loop rules live in the tables and
  the validator, not the schema.
- Story 4.4 (docs/signal-spec.md, Gain ramps, Recipe fields):
  `theta_reference`, `gamma_pac`, and `binaural` each gain an optional
  `gain` as their last property, and the root gains an optional `master`
  after `loop` (the last root property), an object whose only property is
  an optional `gain`. A `gain` object (additionalProperties false) requires
  `initial` (number) and has the optional `ramps`, an array whose items are
  objects (additionalProperties false) that require `start_s`,
  `duration_s`, and `to` (numbers). No maxItems: the count is the compile
  check on row gain-ramp-count. Every new property is `loudness-relevant`.
  Gains are linear ratios, so `initial` and `to` are the only numbers
  without a unit suffix (Story 4.4 decision 1). Array items are walked
  under the path segment `*`, as the engine field table lists them; the
  items object itself is no property.
- The schema holds structure and types only. The only numeric bounds allowed
  are the seed bounds 0 and 2^53 - 1; locked ranges live in
  tests/tables/ranges.tsv (Story 1.3).

- Story 6.3: the optional top-level `when_to_use` and `evidence_strength`,
  in this order right after `rationale`: strings, tag `hash-excluded`, not
  required (every fixture stays valid; test_starters.py requires them of the
  starters). A number fails with the `type` keyword. The schema version
  stays 1.0: `schema_version` accepts what it accepted.

Contract with tools/recipe_hash.py (loaded by path, standard library only):

- `load_schema() -> dict` reads recipes/recipe.schema.json.
- `load_tags(schema: dict) -> dict[str, str]` maps the JSON Pointer of every
  property (for example `/binaural/beat_rate_hz`) to its tag.

The expected field list, types, and tags are the spec's decisions
(spec-1-1-minimal-recipe-schema-and-recipe-hash.md, Intent). Object
properties (the layers) carry a valid tag, but its value is not fixed here.
"""

import importlib.util
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA = REPO_ROOT / "recipes" / "recipe.schema.json"
TOOL = REPO_ROOT / "tools" / "recipe_hash.py"

TAGS = {"hash-excluded", "loudness-relevant", "none"}
UNIT_SUFFIXES = ("_hz", "_deg", "_db", "_lufs", "_s", "_percent", "_min")  # Story 2.7 adds _min
SNAKE = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
ANY_TAG = object()
SEED_MAX = 2**53 - 1

# JSON Pointer -> (type, tag, required within its parent object).
FIELDS = {
    "/schema_version": ("string", "none", True),
    "/engine_version": ("string", "none", True),
    "/seed": ("integer", "none", True),
    "/author": ("string", "hash-excluded", True),
    "/date": ("string", "hash-excluded", True),
    "/rationale": ("string", "hash-excluded", True),
    "/when_to_use": ("string", "hash-excluded", False),                               # Story 6.3
    "/evidence_strength": ("string", "hash-excluded", False),
    "/length_s": ("number", "loudness-relevant", True),
    "/loudness_target_lufs": ("number", "loudness-relevant", True),
    "/loudness_gain_db": ("number", "hash-excluded", False),
    "/loudness_hash": ("string", "hash-excluded", False),
    "/theta_reference": ("object", ANY_TAG, False),
    "/theta_reference/carrier_hz": ("number", "loudness-relevant", True),
    "/theta_reference/rate_hz": ("number", "loudness-relevant", True),
    "/theta_reference/am_depth_percent": ("number", "loudness-relevant", True),
    "/theta_reference/shape": ("string", "loudness-relevant", True),
    "/theta_reference/rate_cycle": ("object", "loudness-relevant", False),             # Story 2.6
    "/theta_reference/rate_cycle/swing_hz": ("number", "loudness-relevant", True),
    "/theta_reference/rate_cycle/period_s": ("number", "loudness-relevant", True),
    "/theta_reference/rate_cycle/start_phase_deg": ("number", "loudness-relevant", True),
    "/gamma_pac": ("object", ANY_TAG, False),                              # Story 2.2
    "/gamma_pac/carrier_hz": ("number", "loudness-relevant", True),
    "/gamma_pac/rate_hz": ("number", "loudness-relevant", True),
    "/gamma_pac/am_depth_percent": ("number", "loudness-relevant", True),
    "/gamma_pac/carrier_wave": ("string", "loudness-relevant", True),
    "/gamma_pac/coupling": ("string", "loudness-relevant", True),
    "/gamma_pac/coupling_phase_deg": ("number", "loudness-relevant", False),  # Story 2.3
    "/gamma_pac/rate_cycle": ("object", "loudness-relevant", False),                   # Story 2.6
    "/gamma_pac/rate_cycle/swing_hz": ("number", "loudness-relevant", True),
    "/gamma_pac/rate_cycle/period_s": ("number", "loudness-relevant", True),
    "/gamma_pac/rate_cycle/start_phase_deg": ("number", "loudness-relevant", True),
    "/binaural": ("object", ANY_TAG, False),
    "/binaural/carrier_left_hz": ("number", "loudness-relevant", True),
    "/binaural/beat_rate_hz": ("number", "loudness-relevant", True),
    "/binaural/beat_rate_cycle": ("object", "loudness-relevant", False),             # Story 2.5
    "/binaural/beat_rate_cycle/swing_hz": ("number", "loudness-relevant", True),
    "/binaural/beat_rate_cycle/period_s": ("number", "loudness-relevant", True),
    "/binaural/beat_rate_cycle/start_phase_deg": ("number", "loudness-relevant", True),
    "/binaural/waveform": ("string", "loudness-relevant", False),                    # Story 2.5
    "/loop": ("object", "loudness-relevant", False),                                  # Story 2.7
    "/loop/mode": ("string", "loudness-relevant", True),
    "/loop/opening_s": ("number", "loudness-relevant", True),
    "/loop/body_s": ("number", "loudness-relevant", True),
    "/loop/max_run_time_min": ("number", "loudness-relevant", True),
    "/master": ("object", "loudness-relevant", False),                                # Story 4.4
}

# Story 4.4: the six rows of a gain member under each schedule, in order.
GAIN_ROWS = (
    ("/gain", ("object", "loudness-relevant", False)),
    ("/gain/initial", ("number", "loudness-relevant", True)),
    ("/gain/ramps", ("array", "loudness-relevant", False)),
    ("/gain/ramps/*/start_s", ("number", "loudness-relevant", True)),
    ("/gain/ramps/*/duration_s", ("number", "loudness-relevant", True)),
    ("/gain/ramps/*/to", ("number", "loudness-relevant", True)),
)
GAIN_SCHEDULES = ("/theta_reference", "/gamma_pac", "/binaural", "/master")
for _schedule in GAIN_SCHEDULES:
    for _suffix, _value in GAIN_ROWS:
        FIELDS[_schedule + _suffix] = _value
# The linear gains (Story 4.4 decision 1): ratios, no unit suffix.
RATIO_FIELDS = {s + suffix for s in GAIN_SCHEDULES for suffix in ("/gain/initial", "/gain/ramps/*/to")}


def _no_duplicates(pairs):
    keys = [k for k, _ in pairs]
    dup = {k for k in keys if keys.count(k) > 1}
    assert not dup, f"recipe.schema.json repeats keys {sorted(dup)} in one object"
    return dict(pairs)


def load_schema_strict():
    assert SCHEMA.is_file(), f"missing {SCHEMA}"
    return json.loads(SCHEMA.read_bytes().decode("utf-8"), object_pairs_hook=_no_duplicates)


def load_tool():
    assert TOOL.is_file(), f"missing {TOOL}"
    spec = importlib.util.spec_from_file_location("recipe_hash", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def resolve(schema, node):
    while "$ref" in node:
        ref = node["$ref"]
        assert ref.startswith("#/"), f"only local $ref is allowed, got {ref}"
        target = schema
        for part in ref[2:].split("/"):
            target = target[part.replace("~1", "/").replace("~0", "~")]
        node = target
    return node


def walk(schema):
    """Yields (pointer, property node, required) for every property; an
    array's item properties are under the segment `*` (Story 4.4)."""
    def objects(node, prefix):
        node = resolve(schema, node)
        required = set(node.get("required", []))
        for name, prop in node.get("properties", {}).items():
            pointer = f"{prefix}/{name}"
            yield pointer, prop, name in required
            target = resolve(schema, prop)
            if target.get("type") == "object":
                yield from objects(prop, pointer)
            elif target.get("type") == "array":
                yield from objects(target["items"], pointer + "/*")
    yield from objects(schema, "")


def prop_type(schema, prop):
    t = resolve(schema, prop).get("type", prop.get("type"))
    assert isinstance(t, str), f"each property has one type string, got {t!r}"
    return t


def all_objects(schema):
    seen = [schema]
    for _, prop, _ in walk(schema):
        node = resolve(schema, prop)
        if node.get("type") == "object":
            seen.append(node)
    return seen


def test_schema_is_draft_2020_12_and_valid():
    import jsonschema  # dev dependency added by Story 1.1

    schema = load_schema_strict()
    assert schema.get("$schema") == "https://json-schema.org/draft/2020-12/schema"
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema.get("type") == "object"


def test_every_property_is_snake_case_rejects_a_unitless_quantity_outside_the_gains():
    # Must-fail for the rule above: a number named like a gain outside a
    # gain member has no exemption.
    assert "/theta_reference/initial" not in RATIO_FIELDS
    assert "/master/gain/ramps/*/to" in RATIO_FIELDS
    assert not "initial".endswith(UNIT_SUFFIXES)


def test_every_object_rejects_unknown_properties():
    schema = load_schema_strict()
    for node in all_objects(schema):
        assert node.get("additionalProperties") is False, node
        assert "patternProperties" not in node
        assert "unevaluatedProperties" not in node or node["unevaluatedProperties"] is False


def test_field_list_types_and_required_match_the_spec():
    schema = load_schema_strict()
    got = {pointer: (prop_type(schema, prop), required) for pointer, prop, required in walk(schema)}
    want = {pointer: (t, required) for pointer, (t, _, required) in FIELDS.items()}
    assert got == want


def test_root_required_list_is_exact():
    schema = load_schema_strict()
    want = sorted(p[1:] for p, (_, _, req) in FIELDS.items() if req and p.count("/") == 1)
    assert sorted(schema.get("required", [])) == want


def test_every_property_is_snake_case_with_unit_suffix_for_quantities():
    schema = load_schema_strict()
    for pointer, prop, _ in walk(schema):
        name = pointer.rsplit("/", 1)[1]
        assert SNAKE.fullmatch(name), f"{pointer}: not snake_case"
        if pointer in RATIO_FIELDS:
            # Story 4.4: a linear gain is a ratio, not a quantity with a unit.
            assert prop_type(schema, prop) == "number", pointer
            assert not name.endswith(UNIT_SUFFIXES), pointer
        elif prop_type(schema, prop) == "number":
            assert name.endswith(UNIT_SUFFIXES), f"{pointer}: quantity without a unit suffix"


def test_every_property_carries_exactly_one_valid_tag():
    schema = load_schema_strict()
    count = 0
    for pointer, prop, _ in walk(schema):
        assert "x-arcani-tag" in prop, f"{pointer}: no x-arcani-tag"
        tag = prop["x-arcani-tag"]
        assert isinstance(tag, str), f"{pointer}: x-arcani-tag must be one string, got {tag!r}"
        assert tag in TAGS, f"{pointer}: unknown tag {tag!r}"
        count += 1
    assert count == len(FIELDS)


def test_tags_match_the_spec_decisions():
    schema = load_schema_strict()
    got = {pointer: prop["x-arcani-tag"] for pointer, prop, _ in walk(schema)}
    for pointer, (_, tag, _) in FIELDS.items():
        if tag is not ANY_TAG:
            assert got.get(pointer) == tag, f"{pointer}: tag {got.get(pointer)!r}, want {tag!r}"


def test_engine_version_stays_in_the_hash():
    schema = load_schema_strict()
    got = {pointer: prop["x-arcani-tag"] for pointer, prop, _ in walk(schema)}
    assert got["/engine_version"] != "hash-excluded"


# Story 2.2: the gamma depth setting is the one field whose name holds
# "coupling"; it selects how the gamma depth moves, never what it couples to.
# Story 2.3 adds its phase setting, where in the theta cycle the swell peaks.
# Neither names a coupling target.
COUPLING_SETTINGS = ("/gamma_pac/coupling", "/gamma_pac/coupling_phase_deg")


def test_no_routing_or_coupling_target_field_anywhere():
    schema = load_schema_strict()
    for pointer, _, _ in walk(schema):
        name = pointer.rsplit("/", 1)[1]
        assert "routing" not in name, f"{pointer}: field is outside the decided list"
        assert "target" not in name or name == "loudness_target_lufs", f"{pointer}: a target field"
        if pointer not in COUPLING_SETTINGS:
            assert "coupling" not in name, f"{pointer}: field is outside the decided list"


def _numbers_with_keys(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                yield f"{path}/{k}", k, v
            yield from _numbers_with_keys(v, f"{path}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _numbers_with_keys(v, f"{path}/{i}")


def test_schema_holds_no_locked_range_numbers():
    schema = load_schema_strict()
    bound_keys = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"}
    for path, key, value in _numbers_with_keys(schema):
        if key in bound_keys:
            assert path.startswith("/properties/seed/"), f"{path}: numeric bound outside seed"
            assert value in (0, SEED_MAX), f"{path}: seed bound {value} is not 0 or 2^53 - 1"


def test_tool_reads_the_same_tags_from_the_schema():
    tool = load_tool()
    schema = tool.load_schema()
    assert schema == load_schema_strict()
    got = tool.load_tags(schema)
    # The tool walks objects only; the ramp members inside the gain arrays
    # (Story 4.4) are read with their array, which carries the same tag.
    want = {pointer: prop["x-arcani-tag"] for pointer, prop, _ in walk(schema) if "/*/" not in pointer}
    assert got == want


# ------------------------------------------------- theta shape (Story 2.1)

THETA_SHAPE_ENUM = ["sine", "smoothed_on_off", "sawtooth", "reverse_saw", "custom"]


def theta_recipe(shape):
    return {
        "schema_version": "1.0", "engine_version": "0.0.1", "seed": 42,
        "author": "Arcani test", "date": "2026-11-06", "rationale": "Schema enum test.",
        "length_s": 1, "loudness_target_lufs": -36,
        "theta_reference": {"carrier_hz": 450, "rate_hz": 6, "am_depth_percent": 75,
                            "shape": shape},
    }


def test_theta_shape_enum_is_exact():
    schema = load_schema_strict()
    node = resolve(schema, schema["properties"]["theta_reference"])
    shape = resolve(schema, node["properties"]["shape"])
    assert shape.get("type") == "string"
    assert shape.get("enum") == THETA_SHAPE_ENUM


def test_theta_shape_enum_accepts_custom_and_rejects_other_text():
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_schema_strict())
    for shape in THETA_SHAPE_ENUM:
        assert not list(validator.iter_errors(theta_recipe(shape))), shape
    for shape in ("square", "Sine", "", "smoothed-on-off"):
        errors = list(validator.iter_errors(theta_recipe(shape)))
        assert errors, shape
        assert {e.validator for e in errors} == {"enum"}, (shape, [e.message for e in errors])


# ------------------------------------------------- gamma PAC layer (Story 2.2)

GAMMA_REQUIRED = ["carrier_hz", "rate_hz", "am_depth_percent", "carrier_wave", "coupling"]
# Story 2.3: coupling_phase_deg optional, after coupling; Story 2.6: rate_cycle optional, last.
GAMMA_PROPERTIES = GAMMA_REQUIRED + ["coupling_phase_deg", "rate_cycle", "gain"]  # Story 4.4 adds gain, last
GAMMA_CARRIER_WAVE_ENUM = ["sine", "triangle", "softened_square"]
GAMMA_COUPLING_ENUM = ["uncoupled", "smooth_swell", "bursts"]  # Story 2.3 adds smooth_swell, 2.4 bursts


def gamma_recipe(carrier_wave="sine", coupling="uncoupled"):
    return {
        "schema_version": "1.0", "engine_version": "0.0.1", "seed": 42,
        "author": "Arcani test", "date": "2026-11-07", "rationale": "Schema enum test.",
        "length_s": 1, "loudness_target_lufs": -36,
        "gamma_pac": {"carrier_hz": 250, "rate_hz": 40, "am_depth_percent": 25,
                      "carrier_wave": carrier_wave, "coupling": coupling},
    }


def gamma_node(schema):
    assert "gamma_pac" in schema["properties"], "no gamma_pac property (Story 2.2)"
    return resolve(schema, schema["properties"]["gamma_pac"])


def test_gamma_pac_follows_theta_reference():
    schema = load_schema_strict()
    names = list(schema["properties"])
    assert "gamma_pac" in names, names
    assert names.index("gamma_pac") == names.index("theta_reference") + 1, names
    assert "gamma_pac" not in schema.get("required", [])


def test_gamma_pac_shape_tags_and_required():
    schema = load_schema_strict()
    node = gamma_node(schema)
    assert schema["properties"]["gamma_pac"].get("x-arcani-tag") == "loudness-relevant"
    assert node.get("type") == "object"
    assert node.get("additionalProperties") is False
    assert list(node["properties"]) == GAMMA_PROPERTIES
    assert sorted(node.get("required", [])) == sorted(GAMMA_REQUIRED)
    for name in GAMMA_PROPERTIES:
        assert node["properties"][name].get("x-arcani-tag") == "loudness-relevant", name


def test_gamma_enums_are_exact():
    schema = load_schema_strict()
    node = gamma_node(schema)
    wave = resolve(schema, node["properties"]["carrier_wave"])
    coupling = resolve(schema, node["properties"]["coupling"])
    assert wave.get("type") == "string" and wave.get("enum") == GAMMA_CARRIER_WAVE_ENUM
    assert coupling.get("type") == "string" and coupling.get("enum") == GAMMA_COUPLING_ENUM
    for name in ("carrier_hz", "rate_hz", "am_depth_percent"):
        assert resolve(schema, node["properties"][name]).get("type") == "number", name


def test_gamma_enums_accept_their_members_and_reject_other_text():
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_schema_strict())
    for wave in GAMMA_CARRIER_WAVE_ENUM:
        assert not list(validator.iter_errors(gamma_recipe(carrier_wave=wave))), wave
    for wave in ("square", "Sine", "", "softened-square"):
        errors = list(validator.iter_errors(gamma_recipe(carrier_wave=wave)))
        assert errors, wave
        assert {e.validator for e in errors} == {"enum"}, (wave, [e.message for e in errors])
    for coupling in GAMMA_COUPLING_ENUM:
        assert not list(validator.iter_errors(gamma_recipe(coupling=coupling))), coupling
    for coupling in ("swell", "Uncoupled", "", "smooth-swell", "Smooth_swell", "Bursts", "burst"):
        errors = list(validator.iter_errors(gamma_recipe(coupling=coupling)))
        assert errors, coupling
        assert {e.validator for e in errors} == {"enum"}, (coupling, [e.message for e in errors])
    extra = gamma_recipe()
    extra["gamma_pac"]["coupling_target"] = "theta_reference"
    errors = list(validator.iter_errors(extra))
    assert {e.validator for e in errors} == {"additionalProperties"}, [e.message for e in errors]


# ------------------------------------------- coupled smooth swell (Story 2.3)


def test_coupling_phase_is_an_optional_number_after_coupling():
    schema = load_schema_strict()
    node = gamma_node(schema)
    names = list(node["properties"])
    assert "coupling_phase_deg" in names, names
    assert names.index("coupling_phase_deg") == names.index("coupling") + 1, names
    assert "coupling_phase_deg" not in node.get("required", [])
    phase = resolve(schema, node["properties"]["coupling_phase_deg"])
    assert phase.get("type") == "number"
    assert node["properties"]["coupling_phase_deg"].get("x-arcani-tag") == "loudness-relevant"
    assert not {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"} & set(phase)


def test_coupling_phase_accepts_numbers_and_rejects_text():
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_schema_strict())
    for coupling in GAMMA_COUPLING_ENUM:
        for phase in (0, 90, 359.99, 360):
            r = gamma_recipe(coupling=coupling)
            r["gamma_pac"]["coupling_phase_deg"] = phase
            # Schema-valid either way: compile, not the schema, pairs the
            # phase with the coupling and checks the locked range.
            assert not list(validator.iter_errors(r)), (coupling, phase)
    # Out of the locked range is still schema-valid (the range lives in the tables).
    for phase in (-0.01, 360.01):
        r = gamma_recipe(coupling="smooth_swell")
        r["gamma_pac"]["coupling_phase_deg"] = phase
        assert not list(validator.iter_errors(r)), phase
    for bad in ("90", True, None, [90]):
        r = gamma_recipe(coupling="smooth_swell")
        r["gamma_pac"]["coupling_phase_deg"] = bad
        errors = list(validator.iter_errors(r))
        assert errors, bad
        assert {e.validator for e in errors} == {"type"}, (bad, [e.message for e in errors])
        assert {"/".join(str(p) for p in e.absolute_path) for e in errors} == {
            "gamma_pac/coupling_phase_deg"}, bad


# ------------------------------------------- binaural layer (Story 2.5)

BINAURAL_PROPERTIES = ["carrier_left_hz", "beat_rate_hz", "beat_rate_cycle", "waveform", "gain"]  # Story 4.4
CYCLE_PROPERTIES = ["swing_hz", "period_s", "start_phase_deg"]
BINAURAL_WAVEFORM_ENUM = ["sine", "triangle"]


def binaural_recipe(cycle=None, waveform=None):
    b = {"carrier_left_hz": 100, "beat_rate_hz": 1.5}
    if cycle is not None:
        b["beat_rate_cycle"] = cycle
    if waveform is not None:
        b["waveform"] = waveform
    return {
        "schema_version": "1.0", "engine_version": "0.0.1", "seed": 42,
        "author": "Arcani test", "date": "2026-11-12", "rationale": "Schema binaural test.",
        "length_s": 1, "loudness_target_lufs": -36, "binaural": b,
    }


def binaural_node(schema):
    return resolve(schema, schema["properties"]["binaural"])


def test_binaural_gains_the_cycle_and_the_waveform_in_order():
    schema = load_schema_strict()
    node = binaural_node(schema)
    assert list(node["properties"]) == BINAURAL_PROPERTIES
    assert sorted(node.get("required", [])) == ["beat_rate_hz", "carrier_left_hz"]
    for name in ("beat_rate_cycle", "waveform", "gain"):
        assert node["properties"][name].get("x-arcani-tag") == "loudness-relevant", name
    cycle = resolve(schema, node["properties"]["beat_rate_cycle"])
    assert cycle.get("type") == "object"
    assert cycle.get("additionalProperties") is False
    assert list(cycle["properties"]) == CYCLE_PROPERTIES
    assert sorted(cycle.get("required", [])) == sorted(CYCLE_PROPERTIES)
    for name in CYCLE_PROPERTIES:
        prop = cycle["properties"][name]
        assert prop.get("x-arcani-tag") == "loudness-relevant", name
        assert resolve(schema, prop).get("type") == "number", name
        assert not {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"} & set(resolve(schema, prop))
    wave = resolve(schema, node["properties"]["waveform"])
    assert wave.get("type") == "string" and wave.get("enum") == BINAURAL_WAVEFORM_ENUM


def test_binaural_cycle_and_waveform_accept_and_reject():
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_schema_strict())
    sleep = {"swing_hz": 1.5, "period_s": 60, "start_phase_deg": 270}
    assert not list(validator.iter_errors(binaural_recipe())), "no cycle, no waveform"
    assert not list(validator.iter_errors(binaural_recipe(cycle=sleep)))
    for wave in BINAURAL_WAVEFORM_ENUM:
        assert not list(validator.iter_errors(binaural_recipe(cycle=sleep, waveform=wave))), wave
    # Out of the locked ranges is still schema-valid (the ranges live in the tables).
    for cycle in ({"swing_hz": -1, "period_s": 59.99, "start_phase_deg": 360.01},
                  {"swing_hz": 1.51, "period_s": 60.01, "start_phase_deg": -0.01}):
        assert not list(validator.iter_errors(binaural_recipe(cycle=cycle))), cycle
    for wave in ("square", "Sine", "", "triangle_wave"):
        errors = list(validator.iter_errors(binaural_recipe(waveform=wave)))
        assert {e.validator for e in errors} == {"enum"}, (wave, [e.message for e in errors])
    errors = list(validator.iter_errors(binaural_recipe(waveform=1)))
    # jsonschema also reports enum for a non-string, as for gamma_pac.carrier_wave.
    assert "type" in {e.validator for e in errors}, [e.message for e in errors]
    for name in CYCLE_PROPERTIES:
        missing = {k: v for k, v in sleep.items() if k != name}
        errors = list(validator.iter_errors(binaural_recipe(cycle=missing)))
        assert {e.validator for e in errors} == {"required"}, (name, [e.message for e in errors])
        text = dict(sleep, **{name: "1"})
        errors = list(validator.iter_errors(binaural_recipe(cycle=text)))
        assert {e.validator for e in errors} == {"type"}, (name, [e.message for e in errors])
        assert {"/".join(str(p) for p in e.absolute_path) for e in errors} == {
            f"binaural/beat_rate_cycle/{name}"}, name
    extra = dict(sleep, curve="linear")
    errors = list(validator.iter_errors(binaural_recipe(cycle=extra)))
    assert {e.validator for e in errors} == {"additionalProperties"}, [e.message for e in errors]
    errors = list(validator.iter_errors(binaural_recipe(cycle=[1.5, 60, 270])))
    assert {e.validator for e in errors} == {"type"}, [e.message for e in errors]


# ------------------------------------------- rate curves on theta and gamma (Story 2.6)

THETA_PROPERTIES = ["carrier_hz", "rate_hz", "am_depth_percent", "shape", "rate_cycle", "gain"]  # Story 4.4
THETA_CYCLE = {"swing_hz": 2.5, "period_s": 60, "start_phase_deg": 0}
GAMMA_CYCLE = {"swing_hz": 15, "period_s": 60, "start_phase_deg": 0}
REPO_FIXTURES = REPO_ROOT / "recipes" / "fixtures"
MISSING_START = "theta-cycle-missing-start-phase.json"


def cycle_recipe(theta_cycle=None, gamma_cycle=None):
    r = {
        "schema_version": "1.0", "engine_version": "0.0.1", "seed": 42,
        "author": "Arcani test", "date": "2026-11-14", "rationale": "Schema rate curve test.",
        "length_s": 1, "loudness_target_lufs": -36,
        "theta_reference": {"carrier_hz": 450, "rate_hz": 3.5, "am_depth_percent": 75, "shape": "sine"},
        "gamma_pac": {"carrier_hz": 250, "rate_hz": 45, "am_depth_percent": 100, "carrier_wave": "sine",
                      "coupling": "smooth_swell", "coupling_phase_deg": 0},
    }
    if theta_cycle is not None:
        r["theta_reference"]["rate_cycle"] = theta_cycle
    if gamma_cycle is not None:
        r["gamma_pac"]["rate_cycle"] = gamma_cycle
    return r


def layer_cycle_node(schema, layer):
    node = resolve(schema, schema["properties"][layer])
    assert "rate_cycle" in node["properties"], f"no {layer}.rate_cycle property (Story 2.6)"
    return node, resolve(schema, node["properties"]["rate_cycle"])


def test_theta_and_gamma_gain_a_rate_cycle_shaped_like_the_beat_rate_cycle():
    schema = load_schema_strict()
    theta = resolve(schema, schema["properties"]["theta_reference"])
    assert list(theta["properties"]) == THETA_PROPERTIES
    assert sorted(theta.get("required", [])) == sorted(THETA_PROPERTIES[:4])
    assert list(gamma_node(schema)["properties"]) == GAMMA_PROPERTIES
    beat = resolve(schema, binaural_node(schema)["properties"]["beat_rate_cycle"])
    for layer in ("theta_reference", "gamma_pac"):
        node, cycle = layer_cycle_node(schema, layer)
        assert "rate_cycle" not in node.get("required", []), layer
        assert node["properties"]["rate_cycle"].get("x-arcani-tag") == "loudness-relevant", layer
        assert cycle.get("type") == "object", layer
        assert cycle.get("additionalProperties") is False, layer
        assert list(cycle["properties"]) == CYCLE_PROPERTIES, layer
        assert sorted(cycle.get("required", [])) == sorted(CYCLE_PROPERTIES), layer
        for name in CYCLE_PROPERTIES:
            prop = cycle["properties"][name]
            assert prop.get("x-arcani-tag") == "loudness-relevant", (layer, name)
            assert resolve(schema, prop).get("type") == "number", (layer, name)
            assert not {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"} & set(resolve(schema, prop))
        # The same members, types, and required list as the beat rate cycle.
        assert list(cycle["properties"]) == list(beat["properties"]), layer
        assert sorted(cycle["required"]) == sorted(beat["required"]), layer


def test_theta_and_gamma_rate_cycles_accept_and_reject():
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_schema_strict())
    assert not list(validator.iter_errors(cycle_recipe())), "no cycle"
    assert not list(validator.iter_errors(cycle_recipe(THETA_CYCLE))), "theta cycle"
    assert not list(validator.iter_errors(cycle_recipe(None, GAMMA_CYCLE))), "gamma cycle"
    assert not list(validator.iter_errors(cycle_recipe(THETA_CYCLE, GAMMA_CYCLE))), "both"
    # Out of the locked ranges is still schema-valid (the ranges live in the tables).
    for bad_range in ({"swing_hz": -1, "period_s": 59.99, "start_phase_deg": 360.01},
                      {"swing_hz": 30, "period_s": 60.01, "start_phase_deg": -0.01}):
        assert not list(validator.iter_errors(cycle_recipe(bad_range, bad_range))), bad_range
    for layer, base in (("theta_reference", THETA_CYCLE), ("gamma_pac", GAMMA_CYCLE)):
        def with_cycle(cycle, layer=layer):
            return cycle_recipe(cycle, None) if layer == "theta_reference" else cycle_recipe(None, cycle)

        for name in CYCLE_PROPERTIES:
            missing = {k: v for k, v in base.items() if k != name}
            errors = list(validator.iter_errors(with_cycle(missing)))
            assert {e.validator for e in errors} == {"required"}, (layer, name, [e.message for e in errors])
            text = dict(base, **{name: "1"})
            errors = list(validator.iter_errors(with_cycle(text)))
            assert {e.validator for e in errors} == {"type"}, (layer, name, [e.message for e in errors])
            assert {"/".join(str(p) for p in e.absolute_path) for e in errors} == {
                f"{layer}/rate_cycle/{name}"}, (layer, name)
        errors = list(validator.iter_errors(with_cycle(dict(base, curve="linear"))))
        assert {e.validator for e in errors} == {"additionalProperties"}, (layer, [e.message for e in errors])
        errors = list(validator.iter_errors(with_cycle([2.5, 60, 0])))
        assert {e.validator for e in errors} == {"type"}, (layer, [e.message for e in errors])


def test_missing_start_phase_fixture_fails_the_schema_with_required():
    import jsonschema

    path = REPO_FIXTURES / "invalid" / MISSING_START
    assert path.is_file(), f"missing fixture {path} (Story 2.6)"
    recipe = json.loads(path.read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(load_schema_strict())
    errors = list(validator.iter_errors(recipe))
    assert {e.validator for e in errors} == {"required"}, [e.message for e in errors]
    assert {"/".join(str(p) for p in e.absolute_path) for e in errors} == {"theta_reference/rate_cycle"}
    expected = json.loads((REPO_FIXTURES / "invalid-expected.json").read_text(encoding="utf-8"))["fixtures"]
    assert expected.get(MISSING_START) == {"parameter": "/theta_reference/rate_cycle/start_phase_deg",
                                           "rule": "required", "schema_keyword": "required"}


# ------------------------------------------------- loop (Story 2.7)

LOOP_PROPERTIES = ["mode", "opening_s", "body_s", "max_run_time_min"]
LOOP_MODE_ENUM = ["focus", "learn"]
LOOP = {"mode": "learn", "opening_s": 60, "body_s": 120, "max_run_time_min": 21}


def loop_recipe(loop):
    r = {
        "schema_version": "1.0", "engine_version": "0.0.1", "seed": 42,
        "author": "Arcani test", "date": "2026-11-14", "rationale": "Schema loop test.",
        "length_s": 1200, "loudness_target_lufs": -36,
        "theta_reference": {"carrier_hz": 450, "rate_hz": 4, "am_depth_percent": 75, "shape": "sine"},
    }
    if loop is not None:
        r["loop"] = loop
    return r


def test_loop_follows_binaural_an_object_with_four_required_members():
    schema = load_schema_strict()
    names = list(schema["properties"])
    # Story 4.4: master follows loop and is the last root property.
    assert names[-3:] == ["binaural", "loop", "master"], names
    assert "loop" not in schema.get("required", [])
    prop = schema["properties"]["loop"]
    assert prop.get("x-arcani-tag") == "loudness-relevant"
    node = resolve(schema, prop)
    assert node.get("type") == "object"
    assert node.get("additionalProperties") is False
    assert list(node["properties"]) == LOOP_PROPERTIES
    assert sorted(node.get("required", [])) == sorted(LOOP_PROPERTIES)
    for name in LOOP_PROPERTIES:
        member = node["properties"][name]
        assert member.get("x-arcani-tag") == "loudness-relevant", name
        want = "string" if name == "mode" else "number"
        assert resolve(schema, member).get("type") == want, name
        assert not {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"} & set(
            resolve(schema, member)), name
    assert resolve(schema, node["properties"]["mode"]).get("enum") == LOOP_MODE_ENUM


def test_loop_accepts_both_modes_and_rejects_by_schema_keyword():
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_schema_strict())
    assert not list(validator.iter_errors(loop_recipe(None))), "no loop"
    for mode in LOOP_MODE_ENUM:
        assert not list(validator.iter_errors(loop_recipe(dict(LOOP, mode=mode)))), mode
    # Off the max run time rows, negative, zero, and not whole samples are
    # still schema-valid: the loop rules live in the validator.
    for values in ({"max_run_time_min": 46}, {"opening_s": -60}, {"body_s": 0}, {"opening_s": 60.1},
                   {"body_s": 90}):
        assert not list(validator.iter_errors(loop_recipe(dict(LOOP, **values)))), values

    def keywords(loop):
        errors = list(validator.iter_errors(loop_recipe(loop)))
        return {e.validator for e in errors}, {"/".join(str(p) for p in e.absolute_path) for e in errors}

    for name in LOOP_PROPERTIES:
        missing = {k: v for k, v in LOOP.items() if k != name}
        assert keywords(missing) == ({"required"}, {"loop"}), name
        text = dict(LOOP, **{name: 1 if name == "mode" else "1"})
        found, where = keywords(text)
        # A non-string mode also fails the enum (jsonschema reports every
        # keyword); type must be among them, on the member itself.
        assert where == {f"loop/{name}"} and "type" in found, (name, found)
        assert found == ({"type", "enum"} if name == "mode" else {"type"}), (name, found)
    for mode in ("sleep", "Learn", "focus "):
        assert keywords(dict(LOOP, mode=mode)) == ({"enum"}, {"loop/mode"}), mode
    assert keywords(dict(LOOP, fade_s=5)) == ({"additionalProperties"}, {"loop"})
    assert keywords([60, 120]) == ({"type"}, {"loop"})


def test_invalid_loop_fixtures_fail_the_schema_with_their_keyword():
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_schema_strict())
    cases = {
        "loop-missing-max-run-time.json": ("required", "loop"),
        "loop-missing-mode.json": ("required", "loop"),
        "loop-mode-not-in-enum.json": ("enum", "loop/mode"),
        "loop-opening-as-string.json": ("type", "loop/opening_s"),
        "loop-unknown-property.json": ("additionalProperties", "loop"),
    }
    for name, (keyword, where) in cases.items():
        path = REPO_FIXTURES / "invalid" / name
        assert path.is_file(), f"missing fixture {path} (Story 2.7)"
        errors = list(validator.iter_errors(json.loads(path.read_text(encoding="utf-8"))))
        assert {e.validator for e in errors} == {keyword}, (name, [e.message for e in errors])
        assert {"/".join(str(p) for p in e.absolute_path) for e in errors} == {where}, name


# ------------------------------------------------- describe-the-sound text (Story 6.3)

TEXT_FIELDS = ["when_to_use", "evidence_strength"]


def test_text_fields_follow_rationale():
    names = list(load_schema_strict()["properties"])
    at = names.index("rationale")
    assert names[at + 1:at + 4] == TEXT_FIELDS + ["length_s"], names


def test_text_fields_are_optional_text():
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_schema_strict())
    base = json.loads((REPO_FIXTURES / "valid" / "both-layers.json").read_text(encoding="utf-8"))
    assert base["schema_version"] == "1.0"

    def faults(**members):
        return [(e.validator, list(e.absolute_path)) for e in validator.iter_errors(dict(base, **members))]

    assert faults() == []
    assert faults(when_to_use="Before a task") == faults(evidence_strength="Weak") == []
    assert faults(when_to_use="Before a task", evidence_strength="Weak") == []
    for name in TEXT_FIELDS:
        for bad in (6, True, None, ["Weak"]):
            assert faults(**{name: bad}) == [("type", [name])], (name, bad)


# ------------------------------------------------- gain schedules (Story 4.4)

GAIN_PROPERTIES = ["initial", "ramps"]
RAMP_PROPERTIES = ["start_s", "duration_s", "to"]
NO_BOUNDS = {"minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf", "maxItems", "minItems"}


def gain_nodes(schema):
    """{schedule: (holder node, gain property)} for the four schedules."""
    out = {}
    for name in ("theta_reference", "gamma_pac", "binaural", "master"):
        holder = resolve(schema, schema["properties"][name])
        assert "gain" in holder["properties"], f"no {name}.gain property (Story 4.4)"
        out[name] = (holder, holder["properties"]["gain"])
    return out


def test_master_is_the_last_root_property_an_object_with_only_a_gain():
    schema = load_schema_strict()
    names = list(schema["properties"])
    assert names[-1] == "master", names
    assert "master" not in schema.get("required", [])
    prop = schema["properties"]["master"]
    assert prop.get("x-arcani-tag") == "loudness-relevant"
    node = resolve(schema, prop)
    assert node.get("type") == "object"
    assert node.get("additionalProperties") is False
    assert list(node["properties"]) == ["gain"]
    assert node.get("required", []) == []


def test_every_gain_member_is_last_and_shaped_exactly():
    schema = load_schema_strict()
    for name, (holder, prop) in gain_nodes(schema).items():
        assert list(holder["properties"])[-1] == "gain", name
        assert "gain" not in holder.get("required", []), name
        assert prop.get("x-arcani-tag") == "loudness-relevant", name
        gain = resolve(schema, prop)
        assert gain.get("type") == "object", name
        assert gain.get("additionalProperties") is False, name
        assert list(gain["properties"]) == GAIN_PROPERTIES, name
        assert gain.get("required") == ["initial"], name
        initial = gain["properties"]["initial"]
        assert initial.get("x-arcani-tag") == "loudness-relevant", name
        assert resolve(schema, initial).get("type") == "number", name
        assert not NO_BOUNDS & set(resolve(schema, initial)), name
        ramps_prop = gain["properties"]["ramps"]
        assert ramps_prop.get("x-arcani-tag") == "loudness-relevant", name
        ramps = resolve(schema, ramps_prop)
        assert ramps.get("type") == "array", name
        assert not NO_BOUNDS & set(ramps), name  # the count is the compile check, row gain-ramp-count
        item = resolve(schema, ramps["items"])
        assert item.get("type") == "object", name
        assert item.get("additionalProperties") is False, name
        assert list(item["properties"]) == RAMP_PROPERTIES, name
        assert sorted(item.get("required", [])) == sorted(RAMP_PROPERTIES), name
        for member in RAMP_PROPERTIES:
            m = item["properties"][member]
            assert m.get("x-arcani-tag") == "loudness-relevant", (name, member)
            assert resolve(schema, m).get("type") == "number", (name, member)
            assert not NO_BOUNDS & set(resolve(schema, m)), (name, member)


def gain_recipe(where, gain):
    r = {
        "schema_version": "1.0", "engine_version": "0.0.1", "seed": 42,
        "author": "Arcani test", "date": "2026-11-26", "rationale": "Schema gain test.",
        "length_s": 600, "loudness_target_lufs": -36,
        "theta_reference": {"carrier_hz": 450, "rate_hz": 4, "am_depth_percent": 75, "shape": "sine"},
        "gamma_pac": {"carrier_hz": 250, "rate_hz": 40, "am_depth_percent": 100, "carrier_wave": "sine",
                      "coupling": "smooth_swell", "coupling_phase_deg": 0},
        "binaural": {"carrier_left_hz": 100, "beat_rate_hz": 2},
    }
    if where == "master":
        r["master"] = {"gain": gain}
    else:
        r[where]["gain"] = gain
    return r


def test_gains_accept_and_reject_by_schema_keyword():
    import jsonschema

    validator = jsonschema.Draft202012Validator(load_schema_strict())
    ramp = {"start_s": 10, "duration_s": 0.01, "to": 0.5}

    def keywords(where, gain):
        errors = list(validator.iter_errors(gain_recipe(where, gain)))
        return {e.validator for e in errors}, {"/".join(str(p) for p in e.absolute_path) for e in errors}

    for where in ("theta_reference", "gamma_pac", "binaural", "master"):
        for gain in ({"initial": 1}, {"initial": 0, "ramps": []}, {"initial": 1, "ramps": [ramp] * 9},
                     {"initial": 1.5, "ramps": [{"start_s": -1, "duration_s": 0, "to": -2}]}):
            # Out of the rows and the gain rules is still schema-valid.
            assert keywords(where, gain) == (set(), set()), (where, gain)
        assert keywords(where, {}) == ({"required"}, {f"{where}/gain"}), where
        assert keywords(where, {"initial": "1"}) == ({"type"}, {f"{where}/gain/initial"}), where
        assert keywords(where, {"initial": 1, "fade_s": 5}) == ({"additionalProperties"}, {f"{where}/gain"}), where
        assert keywords(where, {"initial": 1, "ramps": {}}) == ({"type"}, {f"{where}/gain/ramps"}), where
        assert keywords(where, {"initial": 1, "ramps": [5]}) == ({"type"}, {f"{where}/gain/ramps/0"}), where
        missing = {"start_s": 10, "duration_s": 1}
        assert keywords(where, {"initial": 1, "ramps": [ramp, missing]}) == (
            {"required"}, {f"{where}/gain/ramps/1"}), where
        extra = dict(ramp, shape="cos")
        assert keywords(where, {"initial": 1, "ramps": [extra]}) == (
            {"additionalProperties"}, {f"{where}/gain/ramps/0"}), where
    errors = list(validator.iter_errors(dict(gain_recipe("master", {"initial": 1}), master={"gain": {"initial": 1},
                                                                                              "fade": 1})))
    assert {e.validator for e in errors} == {"additionalProperties"}, [e.message for e in errors]
