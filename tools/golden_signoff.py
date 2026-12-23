"""Golden sign-off tool, dev PC only (Story 6.1; docs/signal-spec.md, Golden records).

Usage:
  python tools/golden_signoff.py --recipe PATH --rate 44100|48000 --heard WAV --record DRAFT
                                 [--renderer EXE] [--golden-dir DIR] [--repo-root DIR]

Binds a listener's approval to the exact bytes heard. DRAFT is a JSON object
with exactly stage (provisional or full), signer, date (YYYY-MM-DD),
coverage ("full", or a list of heard [start_s, end_s] ranges; always "full"
at 48 kHz), and listening_result, the render's listening result file
docs/listening-results/<stem>-<rate>.md (Story 6.2). The tool has no hash
argument: it renders the recipe itself (`arcani-render RECIPE --rate R --mode
final`), refuses unless the heard WAV is byte-identical to that render, and
writes
GOLDEN/records/<stem>-<rate>.json with the SHA-256 it computed, the
render's determinism key, audio (lfs at 48 kHz, local-backup at 44.1 kHz),
and `git rev-parse HEAD` as commit. At 48 kHz it copies the heard WAV to
GOLDEN/wav/<stem>-48000.wav (routed to Git LFS). It never edits the
manifest.

It refuses (exit 1, naming the cause) when CI or GITHUB_ACTIONS is set,
when the draft is missing, invalid, or carries any computed field (sha256,
determinism_key, audio, commit), when the recipe has no stored gain
(loudness_gain_db), when listening_result is not the path of this render's
result file, or that file is missing or not whole
(tools/check_listening_result.py), when `git status --porcelain` lists a path
under engine/, cli/, or the recipe, when its render exits non-zero, or when the
heard WAV differs from the render, or (at 48 kHz) when `git lfs version`
fails or `git check-attr filter` does not route the target WAV to lfs, so
a 0.78 GB WAV never lands in history as a plain blob. Exit 2 on a usage
error. No CI job runs
it.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_listening_result import result_problems  # noqa: E402
from golden_check import (  # noqa: E402
    LFS_RATE,
    RATES,
    audio_for,
    draft_problems,
    link_problems,
    record_problems,
    render_one,
    stem_of,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DRAFT_KEYS = {"stage", "signer", "date", "coverage", "listening_result"}
COMPUTED_KEYS = ("sha256", "determinism_key", "audio", "commit")
RECORD_ORDER = ("recipe", "rate", "stage", "signer", "date", "sha256", "coverage", "listening_result",
                "determinism_key", "audio", "commit")
EXE = ".exe" if sys.platform == "win32" else ""


def default_renderer(repo_root):
    if sys.platform == "win32":
        preset = "windows-clang-cl"
    elif sys.platform == "darwin":
        preset = "macos-appleclang"
    else:
        preset = "linux-clang"
    return repo_root / "build" / preset / "cli" / f"arcani-render{EXE}"


class Refused(Exception):
    pass


def git(repo_root, *args):
    try:
        result = subprocess.run(["git", "-C", str(repo_root), *args], capture_output=True, text=True)
    except OSError as exc:
        raise Refused(f"cannot run git: {exc}") from exc
    if result.returncode != 0:
        raise Refused(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def load_draft(path, rate):
    if path is None:
        raise Refused("no sign-off record: pass --record DRAFT (stage, signer, date, coverage, "
                      "listening_result)")
    try:
        draft = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise Refused(f"no sign-off record: cannot read {path}: {exc}") from exc
    except ValueError as exc:
        raise Refused(f"sign-off record {path} is not JSON: {exc}") from exc
    if not isinstance(draft, dict):
        raise Refused(f"sign-off record {path} is not a JSON object")
    supplied = [k for k in COMPUTED_KEYS if k in draft]
    if supplied:
        raise Refused(f"sign-off record {path} supplies {', '.join(supplied)}; the tool computes these itself "
                      "and never accepts a supplied hash")
    if set(draft) != DRAFT_KEYS:
        raise Refused(f"sign-off record {path} must have exactly {', '.join(sorted(DRAFT_KEYS))}, found "
                      f"{', '.join(sorted(draft))}")
    problems = draft_problems(draft, rate)
    if problems:
        raise Refused(f"sign-off record {path}: {'; '.join(problems)}")
    return draft


def check_result_file(repo_root, link, recipe, rate):
    """Refuses unless link is this render's own result file and that file is whole."""
    problems = link_problems(link, recipe, rate)
    if problems:
        raise Refused("; ".join(problems))
    path = repo_root / link
    if not path.is_file():
        raise Refused(f"listening_result {link}: no such file under {repo_root}; "
                      "make it from docs/listening-results/TEMPLATE.md")
    problems = result_problems(path, recipe, rate)
    if problems:
        raise Refused(f"listening_result {link}: {'; '.join(problems)}")


def lfs_route_problem(repo_root, wav_path):
    """None when Git LFS is installed and .gitattributes routes wav_path to it."""
    try:
        rel = wav_path.resolve().relative_to(repo_root)
    except ValueError:
        return f"{wav_path} is outside the repo {repo_root}, so Git LFS cannot store it"
    try:
        git(repo_root, "lfs", "version")
    except Refused as exc:
        return f"Git LFS is not installed ({exc}); install it before storing a golden WAV"
    out = git(repo_root, "check-attr", "filter", "--", rel.as_posix()).strip()
    if not out.endswith(": filter: lfs"):
        return (f"{rel.as_posix()} is not routed to Git LFS ({out or 'no filter attribute'}); "
                "check .gitattributes before storing a golden WAV")
    return None


def signoff(args):
    for var in ("CI", "GITHUB_ACTIONS"):
        if os.environ.get(var):
            raise Refused(f"{var} is set: the sign-off tool runs on the dev PC only, never in CI")
    repo_root = args.repo_root.resolve()
    draft = load_draft(args.record, args.rate)
    recipe = args.recipe.replace("\\", "/")
    recipe_path = repo_root / recipe
    try:
        recipe_data = json.loads(recipe_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Refused(f"cannot read recipe {recipe_path}: {exc}") from exc
    if not isinstance(recipe_data, dict) or "loudness_gain_db" not in recipe_data:
        raise Refused(f"recipe {recipe} has no stored gain (loudness_gain_db), so it cannot render in final mode; "
                      "store it first with arcani-render --store-gain")
    check_result_file(repo_root, draft["listening_result"], recipe, args.rate)
    dirty = git(repo_root, "status", "--porcelain", "--untracked-files=all", "--", "engine", "cli", recipe)
    dirty = [line for line in dirty.splitlines() if line.strip()]
    if dirty:
        raise Refused("uncommitted changes under engine/, cli/, or the recipe; commit them first so the record's "
                      "commit names the bytes heard: " + "; ".join(dirty))
    commit = git(repo_root, "rev-parse", "HEAD").strip()
    heard = Path(args.heard)
    try:
        heard_bytes = heard.read_bytes()
    except OSError as exc:
        raise Refused(f"cannot read the heard WAV {heard}: {exc}") from exc
    renderer = args.renderer or default_renderer(repo_root)
    with tempfile.TemporaryDirectory(prefix="golden-signoff-") as tmp:
        row, wav = render_one(renderer, recipe_path, args.rate, Path(tmp))
        if row.get("exit_code") != 0 or wav is None:
            raise Refused(f"the golden render of {recipe} at {args.rate} Hz failed: arcani-render exit code "
                          f"{row.get('exit_code')} {row.get('stderr') or row.get('error', '')}".rstrip())
        if wav.read_bytes() != heard_bytes:
            raise Refused(f"the heard WAV {heard} is not byte-identical to a fresh render of {recipe} at "
                          f"{args.rate} Hz in final mode; sign off only the bytes heard")
    sha = hashlib.sha256(heard_bytes).hexdigest()
    record = {"recipe": recipe, "rate": args.rate, **draft, "sha256": sha,
              "determinism_key": row["determinism_key"], "audio": audio_for(args.rate), "commit": commit}
    record = {k: record[k] for k in RECORD_ORDER}
    problems = record_problems(record, recipe, args.rate)
    if problems:
        raise Refused(f"the record would be invalid: {'; '.join(problems)}")
    golden = args.golden_dir if args.golden_dir.is_absolute() else repo_root / args.golden_dir
    stem = stem_of(recipe)
    wav_path = golden / "wav" / f"{stem}-{LFS_RATE}.wav"
    if args.rate == LFS_RATE:
        problem = lfs_route_problem(repo_root, wav_path)
        if problem:
            raise Refused(problem)
    record_path = golden / "records" / f"{stem}-{args.rate}.json"
    record_path.parent.mkdir(parents=True, exist_ok=True)
    record_path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"signed: {record_path} ({record['stage']}, {record['signer']}, sha256 {sha})")
    if args.rate == LFS_RATE:
        wav_path.parent.mkdir(parents=True, exist_ok=True)
        # The bytes compared above, not the path, which could change meanwhile.
        wav_path.write_bytes(heard_bytes)
        print(f"stored: {wav_path} (Git LFS)")
    else:
        print(f"not stored: the {args.rate} Hz WAV stays in your local backup; the record binds it")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Sign off a golden render (dev PC only, Story 6.1).")
    parser.add_argument("--recipe", required=True, help="recipe path relative to the repo root")
    parser.add_argument("--rate", type=int, choices=RATES, required=True)
    parser.add_argument("--heard", required=True, help="the WAV the listener heard")
    parser.add_argument("--record", help="draft JSON: stage, signer, date, coverage, listening_result")
    parser.add_argument("--renderer", type=Path)
    parser.add_argument("--golden-dir", type=Path, default=Path("golden"))
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    try:
        return signoff(args)
    except Refused as exc:
        print(f"golden sign-off refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
