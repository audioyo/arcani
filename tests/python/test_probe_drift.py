"""Hash probe drift components (Story 5.1, decision 1: the 8 h fixture joins
the four-platform hash check through windowed probe components at both
rates; docs/signal-spec.md, Drift).

Contract with the probe (tests/hashprobe/main.cpp, target arcani-hashprobe):

- `arcani-hashprobe OUT_DIR` also writes OUT_DIR/drift-8h-44100.f32 and
  OUT_DIR/drift-8h-48000.f32: recipes/fixtures/valid/drift-8h-all-layers.json
  embedded in the probe (it reads no file) with the values of the fixture
  file, compiled in measure mode at that rate; for each of drift_constants
  frames[fs].probe_starts in order, arc_seek to it and one arc_render of
  frames[fs].probe_window_frames frames, output only, interleaved stereo,
  each binary64 sample converted to float32, windows one after another
  (2 * 3 * probe_window_frames samples).
- Each window matches the Python reference output
  (reference.stub_chain.render of the fixture file with start and frames)
  below row reference-match: its largest difference everywhere, and the
  match assertion per channel where both sides are above row
  reference-match-min-level.
- The earlier components keep their bytes: every other component the probe
  writes equals its ci/hash_expected.json entry.
- The expected entries `drift-8h-44100` and `drift-8h-48000` (scope
  `engine`) are pinned from the dev PC probe and confirmed by the next full
  run; until then that test fails.

The real build follows tests/python/test_probe_gain_ramps.py and skips only
when cmake is not on PATH, or when Windows application control blocks the
probe binary (winerror 4551 or 1260).
"""

import hashlib
import json
import os
import subprocess
import sys

import numpy as np
import pytest

import gain_common as gc
import preview_common as common
from assertions import row as table_row
from assertions.tables import load_tables

REPO_ROOT = common.REPO_ROOT
PROBE_SOURCE = REPO_ROOT / "tests" / "hashprobe" / "main.cpp"
EXPECTED = REPO_ROOT / "ci" / "hash_expected.json"
VECTORS = json.loads(common.VECTORS.read_text(encoding="utf-8"))
DRIFT = VECTORS["drift_constants"]
FIXTURE = DRIFT["fixture_8h"]
SAMPLE_RATES = [int(v) for v in load_tables()["sample-rates"].values]
NEW = tuple(f"drift-8h-{fs}" for fs in SAMPLE_RATES)


def windows(fs):
    f = DRIFT["frames"][str(fs)]
    return [(int(s), int(f["probe_window_frames"])) for s in f["probe_starts"]]


def component_samples(fs):
    return sum(2 * frames for _, frames in windows(fs))


# ------------------------------------------------- without a build


def test_probe_windows_follow_the_drift_constants():
    for fs in SAMPLE_RATES:
        f = DRIFT["frames"][str(fs)]
        n = int(f["end_frame"])
        w = int(f["probe_window_frames"])
        assert w == gc.seconds_to_samples(float(DRIFT["probe_window_s"]), fs)
        starts = [s for s, _ in windows(fs)]
        assert starts == [gc.seconds_to_samples(float(s), fs) for s in DRIFT["probe_starts_s"]]
        assert starts[0] == 0 and starts[-1] + w == n, (fs, starts)
        assert component_samples(fs) == 2 * 3 * w


def test_probe_source_names_the_drift_components():
    text = PROBE_SOURCE.read_text(encoding="utf-8")
    for name in NEW:
        assert name in text, name
    assert "arc_seek" in text
    # The fixture is embedded: its 8 h length appears in the source.
    assert "28800" in text


def test_expected_entries_name_the_drift_components():
    components = json.loads(EXPECTED.read_text(encoding="utf-8"))["components"]
    for fs in SAMPLE_RATES:
        entry = components.get(f"drift-8h-{fs}")
        assert entry is not None, f"no ci/hash_expected.json entry drift-8h-{fs} (pin from the dev PC probe)"
        assert entry.get("scope") == "engine", entry
        assert entry.get("samples") == component_samples(fs), entry
    assert components[NEW[0]]["sha256"] != components[NEW[1]]["sha256"]


# ------------------------------------------------------------- real build


def cmake_command(args):
    if sys.platform == "win32":
        return ["powershell", "-NoProfile", "-File", str(REPO_ROOT / "tools" / "dev.ps1"), "cmake", *args]
    return [common.CMAKE, *args]


def run_cmake(args):
    result = subprocess.run(cmake_command(args), cwd=REPO_ROOT, capture_output=True, text=True,
                            timeout=600, env=os.environ.copy())
    return result.returncode, result.stdout + result.stderr


@pytest.fixture(scope="module")
def probe_output(tmp_path_factory):
    if common.CMAKE is None:
        pytest.skip("cmake is not on PATH")
    build = tmp_path_factory.mktemp("hashprobe-drift") / "build"
    code, out = run_cmake(["--preset", common.PRESET, "-B", str(build), "-DARCANI_BUILD_TESTS=OFF"])
    if code == 0:
        code2, out2 = run_cmake(["--build", str(build), "--target", "arcani-hashprobe"])
        code, out = code2, out + out2
    assert code == 0, out
    exe = build / "tests" / "hashprobe" / f"arcani-hashprobe{common.EXE}"
    assert exe.is_file(), f"probe binary not at {exe}"
    out_dir = tmp_path_factory.mktemp("hashprobe-drift-out")
    try:
        result = subprocess.run([str(exe), str(out_dir)], capture_output=True, text=True, timeout=600)
    except OSError as e:
        if sys.platform == "win32" and getattr(e, "winerror", None) in (4551, 1260):
            pytest.skip(f"Windows application control blocked the probe (winerror {e.winerror})")
        raise
    assert result.returncode == 0, result.stdout + result.stderr
    return out_dir


@pytest.mark.parametrize("fs", SAMPLE_RATES)
def test_drift_component_windows_match_the_reference(probe_output, fs):
    sc = gc.stub_chain()
    match = gc.reference_match()
    threshold = table_row("reference-match").value
    floor = table_row("reference-match-min-level").value
    path = probe_output / f"drift-8h-{fs}.f32"
    assert path.is_file(), sorted(p.name for p in probe_output.iterdir())
    data = np.fromfile(path, dtype="<f4").astype(np.float64)
    assert data.size == component_samples(fs), data.size
    failed = []
    at = 0
    for start, frames in windows(fs):
        segment = data[at:at + 2 * frames]
        at += 2 * frames
        want = sc.render(common.FIXTURES_VALID / FIXTURE, fs, start=start, frames=frames)["output"]
        name = f"{FIXTURE} {fs} from {start}"
        if not match.difference_dbfs(segment, want) < threshold:
            failed.append(f"{name}: difference {match.difference_dbfs(segment, want)} dBFS")
        for c in (0, 1):
            e, r = segment[c::2], want[c::2]
            if match.level_dbfs(e) >= floor and match.level_dbfs(r) >= floor:
                a = match.match(f"{name} {c}", e, r)
                if a["result"] != "pass":
                    failed.append(str(a))
        # Must fail: the reference one frame late does not match this window.
        late = sc.render(common.FIXTURES_VALID / FIXTURE, fs, start=start + 1, frames=frames)["output"]
        if match.difference_dbfs(segment, late) < threshold:
            failed.append(f"{name}: the window also matches the reference one frame late")
    assert not failed, failed


def test_earlier_components_keep_their_bytes(probe_output):
    expected = json.loads(EXPECTED.read_text(encoding="utf-8"))["components"]
    written = {p.stem: p for p in probe_output.iterdir() if p.suffix == ".f32"}
    differing = []
    for name, entry in expected.items():
        if name in NEW:
            continue
        assert name in written, (name, sorted(written))
        data = written[name].read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["sha256"] or len(data) // 4 != entry["samples"]:
            differing.append(name)
    assert not differing, differing
    for name in NEW:
        assert name in written, (name, sorted(written))
