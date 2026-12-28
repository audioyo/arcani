"""Golden records check (Story 6.1; docs/signal-spec.md, Golden records).

Usage:
  python tools/golden_check.py render --renderer EXE --platform P --out DIR
                               [--tolerance FILE] [--design-log FILE] [common]
  python tools/golden_check.py compare ROOT [--platforms a,b,c,d] [--reference windows-x64]
                               [--tolerance FILE] [--design-log FILE]
                               [--sprint-status FILE] [--strict-pointers] [common]
  python tools/golden_check.py pointers [--max-bytes 1023] [common]
  python tools/golden_check.py unchanged [common]

Common options: --golden-dir DIR (repeatable, default golden/) and
--repo-root DIR (default the repo), against which recipe paths are read.

A golden directory holds manifest.json, records/<stem>-<rate>.json, and
wav/<stem>-48000.wav (a Git LFS pointer in CI). Lookup is by recipe and
rate; the record holds the determinism key at sign-off, so a re-key with
unchanged bytes is "carried over". Every record links its listening result
file (listening_result, Story 6.2) and holds that file's SHA-256, line endings
read as LF (listening_result_sha256, Story 6.7): compare fails when the file
under the repo root is missing or changed. The one exemption is
tests/data/golden-selftest/ of this checkout, by exact path, whose records may
lack both keys.

- render: in each platform job, renders every rate of every signed entry, and
  of every pending entry that lists a recipe (Story 6.3),
  with `arcani-render RECIPE --out WAV --report REPORT --rate R --mode final`
  and writes DIR/manifest.json with each render's exit code, the SHA-256 of
  the whole WAV file, and the report's determinism key. Where a (platform,
  golden-<stem>-<rate>) pair is in tolerance mode it copies the WAV to
  DIR/<stem>-<rate>.wav; the reference platform copies its own for every
  entry any platform runs in tolerance mode. Exit 1, after writing the
  manifest, when any render exits non-zero.
- compare: in hash-compare, reads ROOT/golden-<platform>/manifest.json and
  applies the verdict table (signed, carried over, changed, unsigned,
  missing, render failed, pending, pending late, platforms differ). A
  pending entry with a recipe has no record: its renders are held to the
  reference platform's.
- pointers: every file in each wav/ is a strict LFS pointer of at most
  --max-bytes bytes.
- unchanged: `git status --porcelain --untracked-files=all` on each golden
  directory prints nothing (no CI job writes a golden or a record).

Exit 0 on pass, 1 on any failure (one line each), 2 on a usage or git
error. Standard library plus tools/hash_compare.py (load_tolerance), so
hash-compare runs it with `uv run --no-project`.
"""

import argparse
import datetime
import hashlib
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hash_compare import (  # noqa: E402
    DEFAULT_DESIGN_LOG,
    DEFAULT_PLATFORMS,
    DEFAULT_REFERENCE,
    DEFAULT_TOLERANCE,
    load_tolerance,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SPRINT_STATUS = REPO_ROOT / "_bmad-output" / "implementation-artifacts" / "sprint-status.yaml"
GATE_STORY = "6-7-provisional-sign-off-session-and-v0-1-gate-report"
RATES = (44100, 48000)
LFS_RATE = 48000
STAGES = ("provisional", "full")
MODE = "final"
SIGNED_KEYS = {"name", "recipe", "rates", "mode"}
PENDING_KEYS = {"name", "status", "story"}
RENDER_KEYS = {"recipe", "rates", "mode"}  # a pending entry has all of them or none (Story 6.3)
HASH_CHUNK_BYTES = 1 << 20
LISTENING_KEYS = {"listening_result", "listening_result_sha256"}
RECORD_KEYS = {"recipe", "rate", "stage", "signer", "date", "sha256", "coverage", "determinism_key", "audio",
               "commit"} | LISTENING_KEYS
RESULTS_DIR = "docs/listening-results"
# The Story 6.1 self-test records are pins, not a listening sign-off: the only
# ones that may lack the listening keys (Audio, 2026-12-22). It is the directory
# of this checkout, whatever --repo-root says; a copy elsewhere is not exempt.
NO_LINK_DIR = REPO_ROOT / "tests" / "data" / "golden-selftest"
KEY_KEYS = {"recipe_hash", "asset_hashes", "engine_version", "sample_rate"}
HEX64 = re.compile(r"[0-9a-f]{64}")
HEX40 = re.compile(r"[0-9a-f]{40}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
POINTER = re.compile(
    rb"version https://git-lfs\.github\.com/spec/v1\r?\n"
    rb"oid sha256:([0-9a-f]{64})\r?\n"
    rb"size (0|[1-9][0-9]*)\r?\n")
POINTER_MAX_BYTES = 1023


# ------------------------------------------------------------ shared rules


def audio_for(rate):
    return "lfs" if rate == LFS_RATE else "local-backup"


def stem_of(recipe):
    name = recipe.rsplit("/", 1)[-1]
    return name[:-5] if name.endswith(".json") else name


def component(stem, rate):
    """The ci/hash_tolerance.json component name of a golden entry and rate."""
    return f"golden-{stem}-{rate}"


def result_path(recipe, rate):
    """The repo-relative listening result file of a render."""
    return f"{RESULTS_DIR}/{stem_of(recipe)}-{rate}.md"


def lf_sha256(data):
    """SHA-256 of a text file's bytes with its line endings read as LF, so a checkout with CRLF hashes the same."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def is_rate(value):
    return isinstance(value, int) and not isinstance(value, bool) and value in RATES


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def valid_date(text):
    if not isinstance(text, str) or not DATE.fullmatch(text):
        return False
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def coverage_problems(coverage, rate):
    if coverage == "full":
        return []
    if rate == LFS_RATE:
        return [f"coverage must be \"full\" at {LFS_RATE} Hz (heard in full), found {coverage!r}"]
    if not isinstance(coverage, list) or not coverage:
        return [f"coverage must be \"full\" or a non-empty list of [start_s, end_s] ranges, found {coverage!r}"]
    for item in coverage:
        if (not isinstance(item, list) or len(item) != 2 or not all(is_number(x) for x in item)
                or not 0 <= item[0] < item[1]):
            return [f"coverage range {item!r} is not [start_s, end_s] with 0 <= start_s < end_s"]
    return []


def draft_problems(draft, rate):
    """Problems in the listener-supplied fields but the link (stage, signer, date, coverage)."""
    problems = []
    if draft.get("stage") not in STAGES:
        problems.append(f"stage must be one of {', '.join(STAGES)}, found {draft.get('stage')!r}")
    signer = draft.get("signer")
    if not isinstance(signer, str) or not signer.strip():
        problems.append(f"signer must be a non-empty name, found {signer!r}")
    if not valid_date(draft.get("date")):
        problems.append(f"date must be an ISO date YYYY-MM-DD that exists, found {draft.get('date')!r}")
    problems += coverage_problems(draft.get("coverage"), rate)
    return problems


def link_problems(link, recipe, rate):
    """Form problems of a listening_result link; the file itself is not read."""
    want = result_path(recipe, rate)
    return [] if link == want else [f"listening_result must be {want!r}, found {link!r}"]


def result_file_problems(repo_root, record):
    """Problems of the result file a valid record holds the hash of: missing, or changed since sign-off."""
    want = record.get("listening_result_sha256")
    if want is None:
        return []
    rel = result_path(record["recipe"], record["rate"])
    try:
        found = lf_sha256((repo_root / rel).read_bytes())
    except OSError as exc:
        return [f"listening result {rel} cannot be read: {exc.strerror or exc}"]
    if found != want:
        return [f"listening result {rel} changed after sign-off: sha256 {found}, the record has {want}"]
    return []


def determinism_key_problems(key, rate):
    if not isinstance(key, dict) or set(key) != KEY_KEYS:
        return [f"determinism_key must have exactly {', '.join(sorted(KEY_KEYS))}, found {key!r}"]
    problems = []
    if not isinstance(key["recipe_hash"], str) or not HEX64.fullmatch(key["recipe_hash"]):
        problems.append(f"determinism_key recipe_hash is not 64 lowercase hex: {key['recipe_hash']!r}")
    if not isinstance(key["asset_hashes"], list):
        problems.append(f"determinism_key asset_hashes is not a list: {key['asset_hashes']!r}")
    if not isinstance(key["engine_version"], str) or not key["engine_version"]:
        problems.append(f"determinism_key engine_version is not text: {key['engine_version']!r}")
    if key["sample_rate"] != rate or isinstance(key["sample_rate"], bool):
        problems.append(f"determinism_key sample_rate {key['sample_rate']!r} does not equal rate {rate}")
    return problems


def record_problems(record, recipe=None, rate=None, link_required=True):
    """Schema problems of one record; recipe and rate, when given, must match.
    link_required=False accepts a record without the listening keys; one that is there is still checked."""
    if not isinstance(record, dict):
        return ["record is not a JSON object"]
    problems = []
    required = RECORD_KEYS if link_required else RECORD_KEYS - LISTENING_KEYS
    missing = sorted(required - set(record))
    extra = sorted(set(record) - RECORD_KEYS)
    if missing:
        problems.append(f"missing key(s) {', '.join(missing)}")
    if extra:
        problems.append(f"unknown key(s) {', '.join(extra)}")
    if missing:
        return problems
    rec_rate = record["rate"]
    if not is_rate(rec_rate):
        problems.append(f"rate must be 44100 or 48000, found {rec_rate!r}")
        rec_rate = None
    elif rate is not None and rec_rate != rate:
        problems.append(f"rate {rec_rate} does not match the file name rate {rate}")
    if not isinstance(record["recipe"], str) or not record["recipe"]:
        problems.append(f"recipe must be a path, found {record['recipe']!r}")
    elif recipe is not None and record["recipe"] != recipe:
        problems.append(f"recipe {record['recipe']!r} does not match the entry recipe {recipe!r}")
    elif rec_rate is not None and "listening_result" in record:
        problems += link_problems(record["listening_result"], record["recipe"], rec_rate)
    problems += draft_problems(record, rec_rate)
    for key in ("sha256", "listening_result_sha256"):
        if key in record and (not isinstance(record[key], str) or not HEX64.fullmatch(record[key])):
            problems.append(f"{key} must be 64 lowercase hex digits, found {record[key]!r}")
    if rec_rate is not None:
        problems += determinism_key_problems(record["determinism_key"], rec_rate)
        if record["audio"] != audio_for(rec_rate):
            problems.append(f"audio must be {audio_for(rec_rate)!r} at {rec_rate} Hz, found {record['audio']!r}")
    if not isinstance(record["commit"], str) or not HEX40.fullmatch(record["commit"]):
        problems.append(f"commit must be 40 lowercase hex digits, found {record['commit']!r}")
    return problems


def parse_pointer(data):
    """The oid of a strict LFS pointer (bytes), or None."""
    m = POINTER.fullmatch(data)
    return m.group(1).decode("ascii") if m else None


def strict_pointers_from_env(flag):
    return bool(flag) or bool(os.environ.get("CI")) or bool(os.environ.get("GITHUB_ACTIONS"))


def stored_hash(path, strict):
    """(hash, problem) for a stored 48 kHz golden: the pointer oid, or a real WAV's SHA-256 off CI."""
    try:
        data = path.read_bytes()
    except OSError as exc:
        return None, f"cannot read {path}: {exc}"
    oid = parse_pointer(data)
    if oid is not None:
        return oid, None
    if not strict and data[:4] == b"RIFF":
        return hashlib.sha256(data).hexdigest(), None
    return None, f"{path}: not a strict Git LFS pointer (version, oid sha256:<64 hex>, size)"


# ------------------------------------------------------------ manifests


class Entry:
    def __init__(self, golden_dir, data):
        self.golden_dir = golden_dir
        self.name = data.get("name")
        self.pending = data.get("status") == "pending"
        self.story = data.get("story")
        self.recipe = data.get("recipe")
        self.rates = data.get("rates") or []
        self.stem = stem_of(self.recipe) if isinstance(self.recipe, str) else None

    def label(self):
        return f"{self.golden_dir.name}/{self.name}"

    def record_path(self, rate):
        return self.golden_dir / "records" / f"{self.stem}-{rate}.json"

    def wav_path(self, rate):
        return self.golden_dir / "wav" / f"{self.stem}-{rate}.wav"


def entry_problems(data, index, where, repo_root):
    label = f"{where}: entry {index} ({data.get('name') if isinstance(data, dict) else data!r})"
    if not isinstance(data, dict):
        return [f"{label}: not an object"]
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        return [f"{label}: name must be non-empty text"]
    if "status" in data:
        if set(data) not in (PENDING_KEYS, PENDING_KEYS | RENDER_KEYS):
            return [f"{label}: a pending entry has exactly the keys {', '.join(sorted(PENDING_KEYS))}, "
                    f"with all of {', '.join(sorted(RENDER_KEYS))} once its recipe exists, "
                    f"found {', '.join(sorted(data))}"]
        problems = []
        if data["status"] != "pending":
            problems.append(f"{label}: status must be \"pending\", found {data['status']!r}")
        if not isinstance(data["story"], str) or not data["story"].strip():
            problems.append(f"{label}: story must be a sprint-status key, found {data['story']!r}")
        own = f"recipes/{name}.json"
        if data.get("recipe") != own and (repo_root / own).is_file():
            problems.append(f"{label}: {own} exists, so the pending entry must list it with its rates and mode")
        if "recipe" in data:
            problems += render_key_problems(data, label, repo_root)
        return problems
    if set(data) != SIGNED_KEYS:
        return [f"{label}: a signed entry has exactly the keys {', '.join(sorted(SIGNED_KEYS))}, "
                f"found {', '.join(sorted(data))}"]
    return render_key_problems(data, label, repo_root)


def render_key_problems(data, label, repo_root):
    """Problems of recipe, rates, and mode, which signed and pending entries share."""
    problems = []
    recipe = data["recipe"]
    if not isinstance(recipe, str) or not recipe or "\\" in recipe or not (repo_root / recipe).is_file():
        problems.append(f"{label}: unknown recipe {recipe!r} (no such file under {repo_root})")
    rates = data["rates"]
    if not isinstance(rates, list) or not rates:
        problems.append(f"{label}: rates must be a non-empty list of 44100 and 48000, found {rates!r}")
    else:
        for rate in rates:
            if not is_rate(rate):
                problems.append(f"{label}: rate {rate!r} is outside 44100 and 48000")
        if len(set(map(str, rates))) != len(rates):
            problems.append(f"{label}: rates repeat: {rates!r}")
    if data["mode"] != MODE:
        problems.append(f"{label}: mode must be \"{MODE}\", found {data['mode']!r}")
    return problems


def load_manifests(golden_dirs, repo_root, problems):
    """[Entry] over every golden directory; problems for bad entries, duplicates, orphans."""
    entries = []
    names, recipes = {}, {}
    for golden_dir in golden_dirs:
        path = golden_dir / "manifest.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            problems.append(f"manifest: cannot read {path}: {exc}")
            continue
        if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
            problems.append(f"manifest: {path}: entries must be a list")
            continue
        if not isinstance(data.get("source"), str) or not data["source"].strip():
            problems.append(f"manifest: {path}: source must say where the entries come from")
        for index, item in enumerate(data["entries"]):
            found = entry_problems(item, index, path, repo_root)
            if found:
                problems.extend(f"manifest: {line}" for line in found)
                continue
            entry = Entry(golden_dir, item)
            if entry.name in names:
                problems.append(f"manifest: {path}: entry {entry.name!r}: duplicate entry name "
                                f"(also in {names[entry.name]})")
                continue
            if entry.recipe is not None and entry.recipe in recipes:
                problems.append(f"manifest: {path}: entry {entry.name!r}: duplicate entry for recipe "
                                f"{entry.recipe} (also in {recipes[entry.recipe]})")
                continue
            names[entry.name] = path
            if entry.recipe is not None:
                recipes[entry.recipe] = path
            entries.append(entry)
        signed = [e for e in entries if e.golden_dir == golden_dir and not e.pending]
        want_records = {f"{e.stem}-{r}.json" for e in signed for r in e.rates}
        want_wavs = {f"{e.stem}-{LFS_RATE}.wav" for e in signed if LFS_RATE in e.rates}
        for sub, want, what in (("records", want_records, "record"), ("wav", want_wavs, "WAV")):
            folder = golden_dir / sub
            if not folder.is_dir():
                continue
            for item in sorted(folder.iterdir()):
                if item.name not in want:
                    problems.append(f"manifest: orphan {what} {item}: no signed entry and rate matches it")
    return entries


# ------------------------------------------------------------ sprint status


def development_status(path):
    """{key: value} of the top-level development_status mapping (standard library only)."""
    statuses = {}
    inside = False
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        if not line[0].isspace():
            inside = line.strip() == "development_status:"
            continue
        if inside:
            key, sep, value = line.strip().partition(":")
            if sep:
                statuses[key.strip()] = value.strip().strip("'\"")
    return statuses


# ------------------------------------------------------------ WAV data


WAV_CHUNK_SAMPLES = 1 << 20


def wav_data_span(path):
    """(offset, length) of the 24-bit PCM data chunk, read from the chunk headers only."""
    with open(path, "rb") as f:
        head = f.read(12)
        if head[:4] != b"RIFF" or head[8:12] != b"WAVE":
            raise ValueError(f"{path} is not a RIFF WAVE file")
        at, fmt, span = 12, None, None
        while True:
            f.seek(at)
            header = f.read(8)
            if len(header) < 8:
                break
            cid, size = header[:4], struct.unpack("<I", header[4:])[0]
            if cid == b"fmt ":
                body = f.read(size)
                if len(body) < 16:
                    raise ValueError(f"{path} fmt chunk is shorter than 16 bytes")
                fmt = struct.unpack_from("<HHIIHH", body)
            elif cid == b"data":
                span = (at + 8, size)
            at += 8 + size + (size & 1)
    if fmt is None or span is None:
        raise ValueError(f"{path} has no fmt or data chunk")
    if fmt[0] != 1 or fmt[5] != 24:
        raise ValueError(f"{path} is not 24-bit PCM (format {fmt[0]}, {fmt[5]} bits)")
    if span[1] % 3:
        raise ValueError(f"{path} data chunk is not whole 24-bit samples")
    return span


def wav_sample_chunks(path, span):
    """Integer 24-bit samples of the data chunk, in chunks of at most WAV_CHUNK_SAMPLES."""
    offset, length = span
    with open(path, "rb") as f:
        f.seek(offset)
        left = length
        while left:
            raw = f.read(min(left, 3 * WAV_CHUNK_SAMPLES))
            if not raw:
                raise ValueError(f"{path} data chunk is truncated")
            left -= len(raw)
            # Sign-extend each 3-byte sample to 4 bytes, then unpack little-endian int32.
            wide = bytearray(len(raw) // 3 * 4)
            wide[0::4], wide[1::4], wide[2::4] = raw[0::3], raw[1::3], raw[2::3]
            wide[3::4] = bytes(0xFF if b & 0x80 else 0 for b in raw[2::3])
            yield struct.unpack(f"<{len(raw) // 3}i", wide)


def measured_dbfs_wavs(ref, mine):
    """(dBFS, None) for 20*log10(max|a-b| / 2^23) over two 24-bit WAVs, streamed;
    -inf when equal. (None, (count_ref, count_mine)) when the sample counts differ."""
    span_a, span_b = wav_data_span(ref), wav_data_span(mine)
    if span_a[1] != span_b[1]:
        return None, (span_a[1] // 3, span_b[1] // 3)
    peak = 0
    for a, b in zip(wav_sample_chunks(ref, span_a), wav_sample_chunks(mine, span_b)):
        peak = max(peak, max((abs(x - y) for x, y in zip(a, b)), default=0))
    return (-math.inf if peak == 0 else 20.0 * math.log10(peak / 8388608.0)), None


# ------------------------------------------------------------ render


def file_sha256(path):
    """SHA-256 of a whole file, read in chunks (a 45 min WAV is about 780 MB)."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(HASH_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def render_one(renderer, recipe_path, rate, workdir):
    wav = workdir / f"render-{rate}.wav"
    report = workdir / f"render-{rate}.report.json"
    cmd = [str(renderer), str(recipe_path), "--out", str(wav), "--report", str(report),
           "--rate", str(rate), "--mode", MODE]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
    except OSError as exc:
        return {"exit_code": None, "error": str(exc)}, None
    out = {"exit_code": result.returncode, "sha256": None, "determinism_key": None}
    if wav.is_file():
        out["sha256"] = file_sha256(wav)
    try:
        out["determinism_key"] = json.loads(report.read_text(encoding="utf-8"))["determinism_key"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    if result.returncode != 0:
        out["stderr"] = (result.stderr or result.stdout).strip()[-500:]
    return out, wav if wav.is_file() else None


def tolerance_table(args, problems):
    bound, table = load_tolerance(args.tolerance, args.design_log, args.reference, problems)
    return bound, table


def cmd_render(args):
    problems = []
    entries = load_manifests(args.golden_dirs, args.repo_root, problems)
    _, tolerance = tolerance_table(args, problems)
    for line in problems:
        print(line)
    if problems:
        return 1
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    renders, failed = [], []
    with tempfile.TemporaryDirectory(prefix="golden-render-") as tmp:
        for entry in entries:
            if entry.recipe is None:
                continue
            for rate in entry.rates:
                comp = component(entry.stem, rate)
                work = Path(tmp) / f"{entry.stem}-{rate}"
                work.mkdir()
                row, wav = render_one(args.renderer, args.repo_root / entry.recipe, rate, work)
                row = {"recipe": entry.recipe, "rate": rate, **row}
                renders.append(row)
                if row["exit_code"] != 0:
                    failed.append(f"{entry.recipe} at {rate} Hz on {args.platform}: arcani-render exit code "
                                  f"{row['exit_code']}: {row.get('stderr') or row.get('error', '')}")
                keep = (args.platform, comp) in tolerance or (
                    args.platform == args.reference and any(c == comp for _, c in tolerance))
                if keep and wav is not None:
                    shutil.copyfile(wav, out_dir / f"{entry.stem}-{rate}.wav")
                if wav is not None:
                    wav.unlink()  # one WAV on disk at a time
    manifest = {"platform": args.platform, "renders": renders}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    for line in failed:
        print(line)
    if failed:
        return 1
    print(f"golden render: {len(renders)} render(s) on {args.platform} written to {out_dir / 'manifest.json'}")
    return 0


# ------------------------------------------------------------ compare


def load_platform_renders(root, platform, problems):
    path = root / f"golden-{platform}" / "manifest.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        renders = data["renders"]
        if not isinstance(renders, list):
            raise ValueError("renders is not a list")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        problems.append(f"{platform}: cannot read golden render manifest {path}: {exc}")
        return None
    if data.get("platform") != platform:
        problems.append(f"{platform}: golden render manifest platform is {data.get('platform')!r} ({path})")
    table = {}
    for row in renders:
        if isinstance(row, dict):
            table[(row.get("recipe"), row.get("rate"))] = row
    return table


def render_row(entry, rate, platform, renders, problems):
    """The platform's render of a recipe and rate, or None after naming why it cannot be compared."""
    where = f"{entry.recipe} at {rate} Hz"
    table = renders.get(platform)
    if table is None:
        return None
    row = table.get((entry.recipe, rate))
    if row is None:
        problems.append(f"render failed: {where} on {platform}: no render in golden-{platform}")
        return None
    if row.get("exit_code") != 0:
        problems.append(f"render failed: {where} on {platform}: arcani-render exit code {row.get('exit_code')}")
        return None
    return row


def compare_tolerance(entry, rate, platform, args, bound, tolerance, problems):
    """The state text of a (platform, component) pair in tolerance mode, or None after naming the failure."""
    where = f"{entry.recipe} at {rate} Hz"
    mine = args.root / f"golden-{platform}" / f"{entry.stem}-{rate}.wav"
    ref = args.root / f"golden-{args.reference}" / f"{entry.stem}-{rate}.wav"
    try:
        level, mismatch = measured_dbfs_wavs(ref, mine)
    except (OSError, ValueError, struct.error) as exc:
        problems.append(f"tolerance mode: {where} on {platform}: {exc}")
        return None
    if mismatch:
        problems.append(f"tolerance mode: {where} on {platform}: sample counts differ: {mismatch[0]} on "
                        f"{args.reference}, {mismatch[1]} on {platform}")
        return None
    if bound is None or not level < bound:
        problems.append(f"tolerance mode: {where} on {platform}: measured {level:.4f} dBFS against "
                        f"{args.reference}, bound {bound} dBFS (must be strictly below; "
                        f"{tolerance[(platform, component(entry.stem, rate))].get('design_log')})")
        return None
    return f"{platform} tolerance ({level:.1f} dBFS)"


def compare_pending(entry, rate, args, platforms, renders, bound, tolerance, problems, lines):
    """Story 6.3: a starter that waits for sign-off has no record, so its renders are
    held to the reference platform's of the same run."""
    where = f"{entry.recipe} at {rate} Hz"
    rows = {p: render_row(entry, rate, p, renders, problems) for p in platforms}
    want = (rows.get(args.reference) or {}).get("sha256")
    if not isinstance(want, str) or not HEX64.fullmatch(want):
        want = None  # the reference is blamed below, never the platforms held to it
    states = []
    for platform, row in rows.items():
        if row is None:
            continue
        found = row.get("sha256")
        if not isinstance(found, str) or not HEX64.fullmatch(found):
            problems.append(f"render failed: {where} on {platform}: no WAV hash in golden-{platform} "
                            f"(found {found!r})")
            continue
        key = row.get("determinism_key")
        if determinism_key_problems(key, rate):
            problems.append(f"render failed: {where} on {platform}: no determinism key in the render report "
                            f"(found {key!r})")
            continue
        if (platform, component(entry.stem, rate)) in tolerance:
            state = compare_tolerance(entry, rate, platform, args, bound, tolerance, problems)
            if state:
                states.append(state)
            continue
        if want is not None and found != want:
            problems.append(f"platforms differ: {where} on {platform}: render sha256 {found} differs from "
                            f"{args.reference} sha256 {want}")
            continue
        states.append(platform)
    if len(states) == len(platforms):
        lines.append(f"golden: {entry.label()} ({where}): not signed yet, renders agree: {', '.join(states)}")


def compare_signed(entry, rate, args, platforms, renders, bound, tolerance, strict, problems, lines):
    where = f"{entry.recipe} at {rate} Hz"
    record_path = entry.record_path(rate)
    if not record_path.is_file():
        problems.append(f"missing: {entry.label()} ({where}): no record {record_path}")
        return
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        problems.append(f"record {record_path}: cannot read: {exc}")
        return
    bad = record_problems(record, entry.recipe, rate, link_required=entry.golden_dir != NO_LINK_DIR)
    if bad:
        problems.extend(f"record {record_path}: {line}" for line in bad)
        return
    problems.extend(f"record {record_path}: {line}" for line in result_file_problems(args.repo_root, record))
    want = record["sha256"]
    if rate == LFS_RATE:
        wav = entry.wav_path(rate)
        if not wav.is_file():
            problems.append(f"missing: {entry.label()} ({where}): no 48 kHz golden {wav}")
            return
        found, problem = stored_hash(wav, strict)
        if problem:
            problems.append(f"not a pointer: {problem}")
            return
        if found != want:
            problems.append(f"unsigned: {entry.label()} ({where}): stored golden {wav} hash {found} differs from "
                            f"record {record_path} sha256 {want} (stage {record['stage']})")
            return
    comp = component(entry.stem, rate)
    states = []
    for platform in platforms:
        row = render_row(entry, rate, platform, renders, problems)
        if row is None:
            continue
        if (platform, comp) in tolerance:
            state = compare_tolerance(entry, rate, platform, args, bound, tolerance, problems)
            if state:
                states.append(state)
            continue
        if row.get("sha256") != want:
            problems.append(f"changed: {where} on {platform}: render sha256 {row.get('sha256')} differs from "
                            f"record {record_path} sha256 {want}")
            continue
        key = row.get("determinism_key")
        if determinism_key_problems(key, rate):
            problems.append(f"render failed: {where} on {platform}: no determinism key in the render report "
                            f"(found {key!r})")
            continue
        states.append(f"{platform} {'signed' if key == record['determinism_key'] else 'carried over'}")
    if states:
        lines.append(f"golden: {entry.label()} ({where}): stage {record['stage']}: {', '.join(states)}")


def cmd_compare(args):
    problems, lines = [], []
    platforms = [p.strip() for p in args.platforms.split(",") if p.strip()]
    if args.reference not in platforms:
        problems.append(f"reference platform {args.reference} is not in the platform list {platforms}")
    entries = load_manifests(args.golden_dirs, args.repo_root, problems)
    bound, tolerance = tolerance_table(args, problems)
    strict = strict_pointers_from_env(args.strict_pointers)
    statuses = None
    if any(e.pending for e in entries):
        try:
            statuses = development_status(args.sprint_status)
        except OSError as exc:
            problems.append(f"pending: cannot read {args.sprint_status}: {exc}")
    renders = {}
    if any(e.recipe is not None for e in entries):
        for platform in platforms:
            table = load_platform_renders(args.root, platform, problems)
            if table is not None:
                renders[platform] = table
    for entry in entries:
        if entry.pending:
            gate = None if statuses is None else statuses.get(GATE_STORY)
            if statuses is None:
                pass  # reported above; the renders are still compared
            elif gate is None:
                problems.append(f"pending: {entry.label()} (story {entry.story}): {GATE_STORY} is not in "
                                f"{args.sprint_status}")
            elif entry.story not in statuses:
                problems.append(f"pending: {entry.label()} (story {entry.story}): the story key is not in "
                                f"{args.sprint_status}")
            elif gate == "done":
                problems.append(f"pending late: {entry.label()} (story {entry.story}, {statuses[entry.story]}): "
                                f"{GATE_STORY} is done, so every entry must be signed")
            else:
                lines.append(f"golden: {entry.label()}: pending (story {entry.story}, {statuses[entry.story]})")
            for rate in entry.rates:
                compare_pending(entry, rate, args, platforms, renders, bound, tolerance, problems, lines)
            continue
        for rate in entry.rates:
            compare_signed(entry, rate, args, platforms, renders, bound, tolerance, strict, problems, lines)
    for line in lines:
        print(line)
    for line in problems:
        print(line)
    if problems:
        return 1
    print(f"golden compare: {len(entries)} entr{'y' if len(entries) == 1 else 'ies'} pass on "
          f"{len(platforms)} platform(s)")
    return 0


# ------------------------------------------------------------ pointers, unchanged


def cmd_pointers(args):
    problems, count = [], 0
    for golden_dir in args.golden_dirs:
        folder = golden_dir / "wav"
        if not folder.is_dir():
            continue
        for path in sorted(p for p in folder.rglob("*") if p.is_file()):
            count += 1
            size = path.stat().st_size
            if size > args.max_bytes:
                problems.append(f"{path}: {size} bytes, more than {args.max_bytes}: a golden WAV, not a Git LFS "
                                "pointer (no CI job fetches LFS)")
                continue
            if parse_pointer(path.read_bytes()) is None:
                problems.append(f"{path}: not a strict Git LFS pointer (version, oid sha256:<64 hex>, size)")
    for line in problems:
        print(line)
    if problems:
        return 1
    print(f"golden pointers: {count} file(s), each a Git LFS pointer of at most {args.max_bytes} bytes")
    return 0


def cmd_unchanged(args):
    problems = []
    for golden_dir in args.golden_dirs:
        try:
            result = subprocess.run(
                ["git", "-C", str(args.repo_root), "status", "--porcelain", "--untracked-files=all", "--",
                 str(golden_dir)], capture_output=True)
        except OSError as exc:
            print(f"golden unchanged: cannot run git: {exc}", file=sys.stderr)
            return 2
        if result.returncode != 0:
            err = result.stderr.decode("utf-8", "replace").strip() or f"git exit {result.returncode}"
            print(f"golden unchanged: git error: {err}", file=sys.stderr)
            return 2
        for line in result.stdout.decode("utf-8", "replace").splitlines():
            if line.strip():
                problems.append(f"golden unchanged: golden file changed during the run ({line[:2].strip()}): "
                                f"{line[3:]}")
    for line in problems:
        print(line)
    return 1 if problems else 0


# ------------------------------------------------------------ main


def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--golden-dir", dest="golden_dirs", type=Path, action="append",
                        help="a golden directory (repeatable; default golden/)")
    common.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    tol = argparse.ArgumentParser(add_help=False)
    tol.add_argument("--tolerance", type=Path, default=DEFAULT_TOLERANCE)
    tol.add_argument("--design-log", type=Path, default=DEFAULT_DESIGN_LOG)
    tol.add_argument("--reference", default=DEFAULT_REFERENCE)

    parser = argparse.ArgumentParser(description="Golden records check (Story 6.1).")
    sub = parser.add_subparsers(dest="mode", required=True)
    p = sub.add_parser("render", parents=[common, tol], help="render every signed entry on this platform")
    p.add_argument("--renderer", type=Path, required=True)
    p.add_argument("--platform", required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("compare", parents=[common, tol], help="apply the verdict table in hash-compare")
    p.add_argument("root", type=Path)
    p.add_argument("--platforms", default=",".join(DEFAULT_PLATFORMS))
    p.add_argument("--sprint-status", type=Path, default=DEFAULT_SPRINT_STATUS)
    p.add_argument("--strict-pointers", action="store_true")
    p = sub.add_parser("pointers", parents=[common], help="every stored golden is a small LFS pointer")
    p.add_argument("--max-bytes", type=int, default=POINTER_MAX_BYTES)
    sub.add_parser("unchanged", parents=[common], help="no golden file changed during the run")
    args = parser.parse_args(argv)
    args.repo_root = args.repo_root.resolve()
    # Default: <repo root>/golden; a relative --golden-dir is read from the
    # working directory, as every CI step runs from the repo root.
    args.golden_dirs = [d.resolve() for d in (args.golden_dirs or [args.repo_root / "golden"])]
    return {"render": cmd_render, "compare": cmd_compare, "pointers": cmd_pointers,
            "unchanged": cmd_unchanged}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
