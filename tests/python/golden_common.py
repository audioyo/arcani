"""Shared harness of the Story 6.1 golden record tests (not a test file).

docs/signal-spec.md, Golden records, is the contract (with Story 6.2's
`listening_result` record field, SPEC-6-2 CAP-5). Everything here builds
synthetic inputs in a temp directory: golden directories (manifest, records,
48 kHz LFS pointers), artifact trees `ROOT/golden-<platform>/manifest.json`
as `tools/golden_check.py render` writes them, small 24-bit stereo PCM WAVs,
doctored copies of `sprint-status.yaml`, and doctored tolerance files. No
stored file is ever changed; every must-fail case is doctored in a copy.

The tools are run as subprocesses through their command lines only, so the
implementation is free; no tool function is imported. Each subcommand
option (`--golden-dir`, `--repo-root`, and the mode's own options) is given
after the subcommand name. The environment of every run has `CI` and
`GITHUB_ACTIONS` removed unless a test sets them, so a run under CI (which
sets `CI=true`) behaves as on the dev PC.

No threshold is written here as a literal: the tolerance bound is read from
ci/hash_tolerance.json.
"""

import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECK = REPO_ROOT / "tools" / "golden_check.py"
SIGNOFF = REPO_ROOT / "tools" / "golden_signoff.py"
GOLDEN = REPO_ROOT / "golden"
SELFTEST = REPO_ROOT / "tests" / "data" / "golden-selftest"
DESIGN_LOG = REPO_ROOT / "docs" / "design-log.md"
TOLERANCE = REPO_ROOT / "ci" / "hash_tolerance.json"
SPRINT_STATUS = REPO_ROOT / "_bmad-output" / "implementation-artifacts" / "sprint-status.yaml"
FIXTURES_VALID = REPO_ROOT / "recipes" / "fixtures" / "valid"

PLATFORMS = ["windows-x64", "windows-arm64", "macos-arm64", "android-arm64"]
REFERENCE = "windows-x64"
RATES = (44100, 48000)
GATE_KEY = "6-7-provisional-sign-off-session-and-v0-1-gate-report"
SELF_RECIPE = "recipes/fixtures/valid/stub-chain-1s-beat-6.json"
SELF_STEM = "stub-chain-1s-beat-6"
OTHER_RECIPE = "recipes/fixtures/valid/stub-chain-1s-beat-0.json"
OTHER_STEM = "stub-chain-1s-beat-0"
MMM_CITE = "2026-12-15 (mmm)"
# Record keys in the sign-off tool's order (Story 6.2 places listening_result
# after coverage). The golden check requires all of them, except that the
# records in tests/data/golden-selftest/ of the checkout the tool lives in (the
# 6.1 pins, no listening sign-off) may lack listening_result (Audio,
# 2026-12-22). REQUIRED_RECORD_KEYS are the keys required there too.
RECORD_KEYS = ("recipe", "rate", "stage", "signer", "date", "sha256", "coverage", "listening_result",
               "determinism_key", "audio", "commit")
REQUIRED_RECORD_KEYS = tuple(k for k in RECORD_KEYS if k != "listening_result")
DRAFT_KEYS = ("stage", "signer", "date", "coverage", "listening_result")
RESULTS_REL = "docs/listening-results"
POINTER_VERSION = "version https://git-lfs.github.com/spec/v1"
POINTER_RE = re.compile(rb"\Aversion https://git-lfs\.github\.com/spec/v1\r?\n"
                        rb"oid sha256:([0-9a-f]{64})\r?\n"
                        rb"size ([0-9]+)\r?\n\Z")
HEX64 = re.compile(r"\A[0-9a-f]{64}\Z")
HEX40 = re.compile(r"\A[0-9a-f]{40}\Z")


# ------------------------------------------------------------ small helpers


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def sha256_file(path):
    return sha256_bytes(Path(path).read_bytes())


def stem_of(recipe):
    return Path(recipe).name[:-len(".json")]


def fake_sha(stem, rate, salt=""):
    return sha256_bytes(f"golden {stem} {rate} {salt}".encode())


def det_key(stem, rate, engine="0.0.1"):
    return {"recipe_hash": sha256_bytes(f"recipe {stem}".encode()), "asset_hashes": [],
            "engine_version": engine, "sample_rate": rate}


COMMIT = hashlib.sha1(b"golden test commit").hexdigest()


def result_rel(recipe, rate):
    """The repo-relative result file path a record links (Story 6.2, CAP-5)."""
    return f"{RESULTS_REL}/{stem_of(recipe)}-{rate}.md"


def record(recipe, rate, sha, stage="provisional", coverage="full", listening_result=True):
    """A record as the sign-off tool writes it; listening_result=False gives
    the 6.1 form without the link (the self-test pins)."""
    data = {"recipe": recipe, "rate": rate, "stage": stage, "signer": "Audio", "date": "2026-12-15",
            "sha256": sha, "coverage": coverage, "listening_result": result_rel(recipe, rate),
            "determinism_key": det_key(stem_of(recipe), rate),
            "audio": "lfs" if rate == 48000 else "local-backup", "commit": COMMIT}
    if not listening_result:
        del data["listening_result"]
    return data


def pointer_text(oid, size, eol="\n"):
    return f"{POINTER_VERSION}{eol}oid sha256:{oid}{eol}size {size}{eol}"


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("CI", "GITHUB_ACTIONS")}
    env.update(extra)
    return env


def output(r):
    return r.stdout + r.stderr


def lines(r):
    return [line for line in output(r).splitlines() if line.strip()]


def line_with(r, *needles):
    """The output lines containing every needle (case-sensitive)."""
    return [line for line in lines(r) if all(n in line for n in needles)]


def run_tool(tool, args, env=None, cwd=None, timeout=300):
    assert tool.is_file(), f"missing {tool} (Story 6.1)"
    return subprocess.run([sys.executable, str(tool), *[str(a) for a in args]], capture_output=True, text=True,
                          timeout=timeout, env=clean_env() if env is None else env,
                          cwd=str(cwd or REPO_ROOT))


def check(args, env=None, cwd=None, timeout=300):
    return run_tool(CHECK, args, env=env, cwd=cwd, timeout=timeout)


def signoff(args, env=None, cwd=None, timeout=300):
    return run_tool(SIGNOFF, args, env=env, cwd=cwd, timeout=timeout)


# ------------------------------------------------------------ WAV


def wav_bytes(samples, rate=44100, bits=24, channels=2):
    """A RIFF PCM WAV of interleaved integer samples (24-bit little-endian
    two's complement by default)."""
    width = bits // 8
    data = bytearray()
    for s in samples:
        data += int(s & ((1 << bits) - 1)).to_bytes(width, "little")
    fmt = struct.pack("<HHIIHH", 1, channels, rate, rate * channels * width, channels * width, bits)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(data)) + bytes(data)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def base_samples(frames=64):
    """A deterministic small stereo signal, interleaved."""
    return [((i * 37) % 2001) - 1000 for i in range(2 * frames)]


def tolerance_bound():
    """bound_dbfs of ci/hash_tolerance.json (the bound is never a literal here)."""
    bound = read_json(TOLERANCE)["bound_dbfs"]
    assert isinstance(bound, (int, float)) and math.isfinite(bound), bound
    return bound


def lsb_steps_around_bound():
    """(k_below, k_above): a difference of k_below LSB of 24-bit full scale is
    strictly below the bound, k_above = k_below + 1 is above it."""
    bound = tolerance_bound()
    k = math.floor(10.0 ** (bound / 20.0) * 2 ** 23)
    below, above = k, k + 1
    assert 20.0 * math.log10(below / 2 ** 23) < bound < 20.0 * math.log10(above / 2 ** 23), (below, above, bound)
    return below, above


def write_tolerance(path, entries):
    data = read_json(TOLERANCE)
    data["entries"] = entries
    write_json(path, data)
    return path


def tolerance_entry(platform, stem, rate, cite=MMM_CITE):
    return {"platform": platform, "component": f"golden-{stem}-{rate}", "design_log": cite,
            "reason": "Story 6.1 harness: doctored tolerance entry"}


# ------------------------------------------------------------ sprint status


def sprint_copy(path, gate_status="backlog", drop_gate=False, extra=None):
    """A copy of sprint-status.yaml with the 6-7 key set to gate_status, or
    removed; extra maps more development_status keys to values to set."""
    text = SPRINT_STATUS.read_text(encoding="utf-8")
    pattern = re.compile(rf"^(  {re.escape(GATE_KEY)}:)[ \t]*\S+[ \t]*$", re.MULTILINE)
    assert len(pattern.findall(text)) == 1, "sprint-status.yaml has no single 6-7 line"
    if drop_gate:
        text = pattern.sub("", text)
    else:
        text = pattern.sub(rf"\g<1> {gate_status}", text)
    for key, value in (extra or {}).items():
        p = re.compile(rf"^(  {re.escape(key)}:)[ \t]*\S+[ \t]*$", re.MULTILINE)
        assert len(p.findall(text)) == 1, key
        text = p.sub(rf"\g<1> {value}", text)
    Path(path).write_text(text, encoding="utf-8", newline="\n")
    return Path(path)


# ------------------------------------------------------------ synthetic trees


class Tree:
    """A golden directory and an artifact tree for compare mode.

    signed: list of (name, recipe, rates); pending: list of (name, story),
    or of (name, story, recipe, rates) for a pending entry with a recipe
    (Story 6.3), which every platform renders and which has no record.
    sha(stem, rate) gives the record hash; every platform renders it with
    exit 0 and the record's determinism key, and a 48 kHz entry gets a
    strict LF pointer with that oid.
    """

    def __init__(self, tmp, signed=(("selftest-entry", SELF_RECIPE, [44100, 48000]),), pending=(),
                 sha=None, stage="provisional", golden_name="golden-a"):
        self.tmp = Path(tmp)
        self.golden = self.tmp / golden_name
        self.root = self.tmp / "artifacts"
        self.signed = [(n, r, list(rates)) for n, r, rates in signed]
        self.pending = list(pending)
        self.sha = sha or (lambda stem, rate: fake_sha(stem, rate))
        self.stage = stage
        self.tolerance = write_tolerance(self.tmp / "tolerance.json", [])
        self.sprint = sprint_copy(self.tmp / "sprint-status.yaml")
        self.write()

    # paths
    def record_path(self, stem, rate):
        return self.golden / "records" / f"{stem}-{rate}.json"

    def pointer_path(self, stem):
        return self.golden / "wav" / f"{stem}-48000.wav"

    def platform_manifest(self, platform):
        return self.root / f"golden-{platform}" / "manifest.json"

    def manifest_path(self):
        return self.golden / "manifest.json"

    # writing
    def entries(self):
        out = [{"name": n, "recipe": r, "rates": rates, "mode": "final"} for n, r, rates in self.signed]
        for n, s, *listed in self.pending:
            entry = {"name": n, "status": "pending", "story": s}
            if listed:
                entry.update(recipe=listed[0], rates=list(listed[1]), mode="final")
            out.append(entry)
        return out

    def write(self):
        write_json(self.manifest_path(), {"source": "Story 6.1 harness", "entries": self.entries()})
        (self.golden / "records").mkdir(parents=True, exist_ok=True)
        for _, recipe, rates in self.signed:
            stem = stem_of(recipe)
            for rate in rates:
                write_json(self.record_path(stem, rate), record(recipe, rate, self.sha(stem, rate), self.stage))
                if rate == 48000:
                    self.write_pointer(stem, self.sha(stem, rate))
        for platform in PLATFORMS:
            write_json(self.platform_manifest(platform), {"platform": platform, "renders": self.renders()})

    def renders(self):
        out = []
        for recipe, rates in [e[1:] for e in self.signed] + [e[2:] for e in self.pending if len(e) > 2]:
            stem = stem_of(recipe)
            for rate in rates:
                out.append({"recipe": recipe, "rate": rate, "exit_code": 0, "sha256": self.sha(stem, rate),
                            "determinism_key": det_key(stem, rate)})
        return out

    def write_pointer(self, stem, oid, size=288044, eol="\n"):
        path = self.pointer_path(stem)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(pointer_text(oid, size, eol).encode("ascii"))
        return path

    # doctoring
    def edit_record(self, stem, rate, change):
        path = self.record_path(stem, rate)
        data = read_json(path)
        change(data)
        write_json(path, data)
        return path

    def edit_render(self, platform, recipe, rate, change):
        path = self.platform_manifest(platform)
        data = read_json(path)
        found = [r for r in data["renders"] if r["recipe"] == recipe and r["rate"] == rate]
        assert len(found) == 1, (platform, recipe, rate)
        change(found[0])
        write_json(path, data)

    def drop_render(self, platform, recipe, rate):
        path = self.platform_manifest(platform)
        data = read_json(path)
        data["renders"] = [r for r in data["renders"] if not (r["recipe"] == recipe and r["rate"] == rate)]
        write_json(path, data)

    def edit_manifest(self, change):
        data = read_json(self.manifest_path())
        change(data)
        write_json(self.manifest_path(), data)

    # running
    def compare_args(self, *extra, golden_dirs=None, sprint=None, tolerance=None, repo_root=REPO_ROOT):
        args = ["compare", self.root, "--repo-root", repo_root, "--tolerance", tolerance or self.tolerance,
                "--design-log", DESIGN_LOG, "--sprint-status", sprint or self.sprint]
        for d in golden_dirs or [self.golden]:
            args += ["--golden-dir", d]
        return args + list(extra)

    def compare(self, *extra, env=None, **kw):
        return check(self.compare_args(*extra, **kw), env=env)


def manifest_recipes(golden_dir):
    """[(recipe, rate)] of every entry of a golden manifest that lists a recipe, signed or pending."""
    return [(e["recipe"], rate) for e in read_json(Path(golden_dir) / "manifest.json")["entries"] if "recipe" in e
            for rate in e["rates"]]


def short_root(root, *golden_dirs):
    """A repo root for render mode where every recipe the manifests list is
    1 s long: a fixture is copied as it is, a starter's path holds the
    self-test fixture, so no test renders a whole session."""
    for golden_dir in golden_dirs:
        for recipe, _ in manifest_recipes(golden_dir):
            source = REPO_ROOT / (recipe if recipe.startswith("recipes/fixtures/") else SELF_RECIPE)
            path = Path(root) / recipe
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, path)
    return Path(root)


def copy_artifact_for_platforms(out_dir, root, platforms=PLATFORMS):
    """Copies one render-mode output directory to ROOT/golden-<platform>/ for
    each platform, rewriting the manifest's platform field."""
    for platform in platforms:
        dest = Path(root) / f"golden-{platform}"
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(out_dir, dest)
        data = read_json(dest / "manifest.json")
        data["platform"] = platform
        write_json(dest / "manifest.json", data)
