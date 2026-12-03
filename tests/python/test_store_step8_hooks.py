"""Store step 8 end to end through a test-only hook (Story 5.1, decision 7;
Epic 4 retrospective action 1; docs/signal-spec.md, True peak, Store step).

Contract with cli/ (spec Story 5.1, decision 7):

- A second CLI binary, arcani-render-hooks, at
  build/<preset>/cli/arcani-render-hooks(.exe), built only when
  ARCANI_BUILD_TESTS is on, from cli/main.cpp with the compile definition
  ARCANI_CLI_TEST_HOOKS. The product arcani-render is built without it.
- In arcani-render-hooks only, the environment variable
  ARCANI_TEST_STEP8_GAIN_DB (gain text such as "0.00", inside range row
  loudness-gain) replaces the gain that store step 8 (the true-peak check of
  `--store-gain`) compiles and judges; everything else, the stored text
  included, is unchanged. Without the variable it stores exactly as
  arcani-render does.
- The product arcani-render ignores the variable.
- No workflow or preset names the variable (tests/python/test_ci_workflows.py;
  precedent ARCANI_REFERENCE_MACHINE).

Cases, each on a temp copy in its own directory:

- Case A: theta-cycle-sine.json (120 s: a 450 Hz carrier amplitude-modulated
  by the sine envelope at a theta rate of 3.5 +- 2.5 Hz cycling every 60 s,
  75 percent depth) stored by arcani-render-hooks with
  ARCANI_TEST_STEP8_GAIN_DB=0.00: exit 1, a stderr line containing
  rule=true_peak, the recipe bytes unchanged, and no RECIPE.partial (the
  directory holds only the recipe).
- Case B: a hooked gain at which the Python true-peak tool
  (tests/assertions/true_peak.py) reads the clamped final output at or
  below row true-peak but the limiter input above it. The test asserts that
  precondition itself: a copy of theta-cycle-sine-stored.json with that
  gain stored (its loudness_hash still the one tools/recipe_hash.py
  --loudness gives) is rendered by arcani-render in final mode (the WAV's
  24-bit samples) and by `arcani-tapdump ... --window 0 N --final` (the
  master_gained tap, the limiter input, 24-bit rounded). Then the hooked
  store still refuses (exit 1, rule=true_peak, bytes unchanged, no
  .partial).
- The product arcani-render with ARCANI_TEST_STEP8_GAIN_DB=0.00 set stores
  normally, the same bytes as without it.
- compile_commands.json: the arcani-render entry for cli/main.cpp (output
  under arcani-render.dir) has no ARCANI_CLI_TEST_HOOKS; the
  arcani-render-hooks entry (output under arcani-render-hooks.dir) has it.

The tests skip only when cmake is not on PATH, or when Windows application
control blocks a binary.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import gain_common as gc
import loudness_common as lc
import preview_common as common
import true_peak_common as tc
from assertions import row as table_row

REPO_ROOT = common.REPO_ROOT
HOOKS = REPO_ROOT / "build" / common.PRESET / "cli" / f"arcani-render-hooks{common.EXE}"
COMPILE_COMMANDS = REPO_ROOT / "build" / common.PRESET / "compile_commands.json"
HOOK_ENV = "ARCANI_TEST_STEP8_GAIN_DB"
HOOK_DEFINE = "ARCANI_CLI_TEST_HOOKS"
CASE_A_FIXTURE = "theta-cycle-sine.json"
CASE_A_GAIN = "0.00"
STORED_FIXTURE = "theta-cycle-sine-stored.json"
# Case B: a gain where the limiter acts; the precondition test below judges
# whether the clamped output and the limiter input fall on either side of
# row true-peak.
CASE_B_GAIN = "-0.90"
STORE_RATE = 48000  # arcani-render --store-gain without --rate


def gain_row():
    r = table_row("loudness-gain")
    assert r.kind == "ranges" and r.unit == "dB", r
    return r


def in_gain_row(text):
    r = gain_row()
    return r.min <= float(text) <= r.max


def hooked_env(gain_text):
    env = lc.clean_env()
    env[HOOK_ENV] = gain_text
    return env


def plain_env():
    env = lc.clean_env()
    env.pop(HOOK_ENV, None)
    return env


@pytest.fixture(scope="module")
def render():
    return common.build("arcani-render", common.RENDER)


@pytest.fixture(scope="module")
def hooks():
    return common.build("arcani-render-hooks", HOOKS)


@pytest.fixture(scope="module")
def tapdump():
    return common.build("arcani-tapdump", common.TAPDUMP)


def temp_copy(name, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    shutil.copyfile(common.FIXTURES_VALID / name, path)
    return path


def store(exe, recipe, env):
    return common.run(exe, [recipe, "--store-gain"], env=env, timeout=900)


def assert_refused(result, recipe, before):
    assert result.returncode == 1, result.stdout + result.stderr
    assert any("rule=true_peak" in line for line in result.stderr.splitlines()), result.stderr
    assert recipe.read_bytes() == before
    assert sorted(p.name for p in recipe.parent.iterdir()) == [recipe.name], sorted(
        p.name for p in recipe.parent.iterdir())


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
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    Path(dst).write_bytes((raw[:start] + text + raw[end:]).encode("utf-8"))
    return Path(dst)


def loudness_hash(path):
    r = subprocess.run([sys.executable, str(REPO_ROOT / "tools" / "recipe_hash.py"), "--loudness", str(path)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout.split()[0]


# ------------------------------------------------------------ without a binary


def test_hook_gains_are_inside_row_loudness_gain():
    assert in_gain_row(CASE_A_GAIN) and in_gain_row(CASE_B_GAIN)
    # Case B's gain is above the row true-peak ceiling in dB terms, so the
    # limiter acts at it (the precondition test measures both sides).
    assert float(CASE_B_GAIN) > tc.ceiling_dbtp()


def test_compile_commands_keep_the_hook_out_of_the_product():
    assert COMPILE_COMMANDS.is_file(), f"missing {COMPILE_COMMANDS} (configure the {common.PRESET} preset)"
    entries = json.loads(COMPILE_COMMANDS.read_text(encoding="utf-8"))
    mains = [e for e in entries if e["file"].replace("\\", "/").endswith("cli/main.cpp")]

    def command(e):
        return e.get("command") or " ".join(e.get("arguments", []))

    def output(e):
        return str(e.get("output", "")).replace("\\", "/") + " " + command(e).replace("\\", "/")

    product = [e for e in mains if "/arcani-render.dir/" in output(e)]
    hooked = [e for e in mains if "/arcani-render-hooks.dir/" in output(e)]
    assert len(product) == 1, [output(e) for e in mains]
    assert HOOK_DEFINE not in command(product[0]), command(product[0])
    assert len(hooked) == 1, f"no arcani-render-hooks entry for cli/main.cpp: {[output(e) for e in mains]}"
    assert HOOK_DEFINE in command(hooked[0]), command(hooked[0])


# ------------------------------------------------------------ binaries


def test_product_ignores_the_hook_variable(render, tmp_path):
    hooked = temp_copy(CASE_A_FIXTURE, tmp_path / "hooked")
    plain = temp_copy(CASE_A_FIXTURE, tmp_path / "plain")
    r1 = store(render, hooked, hooked_env(CASE_A_GAIN))
    assert r1.returncode == 0, r1.stdout + r1.stderr
    assert r1.stdout.startswith("stored: loudness_gain_db="), r1.stdout
    r2 = store(render, plain, plain_env())
    assert r2.returncode == 0, r2.stdout + r2.stderr
    assert hooked.read_bytes() == plain.read_bytes()
    assert r1.stdout == r2.stdout
    assert sorted(p.name for p in hooked.parent.iterdir()) == [hooked.name]


def test_hooks_binary_without_the_variable_stores_as_the_product(render, hooks, tmp_path):
    a = temp_copy(CASE_A_FIXTURE, tmp_path / "hooks")
    b = temp_copy(CASE_A_FIXTURE, tmp_path / "product")
    ra = store(hooks, a, plain_env())
    rb = store(render, b, plain_env())
    assert ra.returncode == 0 and rb.returncode == 0, ra.stdout + ra.stderr + rb.stdout + rb.stderr
    assert a.read_bytes() == b.read_bytes()
    assert ra.stdout == rb.stdout


def test_case_a_hooked_gain_0_refuses_at_step_8(hooks, tmp_path):
    recipe = temp_copy(CASE_A_FIXTURE, tmp_path / "case-a")
    window = table_row("loudness-window-min")
    assert window.unit == "s", window
    assert float(json.loads(recipe.read_text(encoding="utf-8"))["length_s"]) >= window.value
    before = recipe.read_bytes()
    result = store(hooks, recipe, hooked_env(CASE_A_GAIN))
    assert_refused(result, recipe, before)


def case_b_readings(render, tapdump, tmp_path):
    """(clamped output dBTP, limiter input dBTP) of the stored copy at CASE_B_GAIN, final mode, 48 kHz."""
    copy = with_gain_text(common.FIXTURES_VALID / STORED_FIXTURE, tmp_path / "b-final" / STORED_FIXTURE,
                          CASE_B_GAIN)
    data = json.loads(copy.read_text(encoding="utf-8"))
    assert data["loudness_hash"] == loudness_hash(copy)
    meter = tc.meter()
    out = tmp_path / "b-final" / "out"
    out.mkdir()
    wav = out / "x.wav"
    r = common.run(render, [copy, "--out", wav, "--rate", STORE_RATE, "--mode", "final"], env=plain_env(),
                   timeout=900)
    assert r.returncode in (0, 4), r.stdout + r.stderr
    _, frames, rate = common.wav_layout(wav)
    assert rate == STORE_RATE
    clamped = common.read_frames(wav, 0, frames).reshape(-1, 2)
    gc.unlink(wav)
    taps = gc.dump_window(tapdump, copy, STORE_RATE, 0, frames, tmp_path / "b-dump", final=True)
    limiter_input = common.quantize_24(taps["master_gained"]).reshape(-1, 2)
    del taps
    return tc.dbtp(meter.true_peak(clamped, STORE_RATE)), tc.dbtp(meter.true_peak(limiter_input, STORE_RATE))


def test_case_b_precondition_clamped_output_under_and_limiter_input_over(render, tapdump, tmp_path):
    out_dbtp, in_dbtp = case_b_readings(render, tapdump, tmp_path)
    ceiling = tc.ceiling_dbtp()
    assert in_dbtp > ceiling, (f"limiter input {in_dbtp} dBTP is not above row true-peak {ceiling} at hooked gain "
                               f"{CASE_B_GAIN}")
    assert out_dbtp <= ceiling, (f"clamped output {out_dbtp} dBTP is above row true-peak {ceiling} at hooked gain "
                                 f"{CASE_B_GAIN}: Case B needs a gain where the clamped output reads at or under it")


def test_case_b_hooked_store_still_refuses(hooks, render, tapdump, tmp_path):
    out_dbtp, in_dbtp = case_b_readings(render, tapdump, tmp_path)
    assert in_dbtp > tc.ceiling_dbtp() >= out_dbtp, (out_dbtp, in_dbtp)
    recipe = temp_copy(CASE_A_FIXTURE, tmp_path / "case-b")
    before = recipe.read_bytes()
    result = store(hooks, recipe, hooked_env(CASE_B_GAIN))
    assert_refused(result, recipe, before)


def test_hooked_store_at_a_safe_gain_stores_as_the_product(hooks, render, tmp_path):
    # The hook replaces only step 8's gain: at the bottom of row
    # loudness-gain step 8 passes and the stored bytes are the product's.
    safe = f"{gain_row().min:.2f}"
    assert in_gain_row(safe)
    recipe = temp_copy(CASE_A_FIXTURE, tmp_path / "safe")
    product = temp_copy(CASE_A_FIXTURE, tmp_path / "product")
    result = store(hooks, recipe, hooked_env(safe))
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.startswith("stored: loudness_gain_db="), result.stdout
    r2 = store(render, product, plain_env())
    assert r2.returncode == 0, r2.stdout + r2.stderr
    assert recipe.read_bytes() == product.read_bytes()
    assert sorted(p.name for p in recipe.parent.iterdir()) == [recipe.name]
