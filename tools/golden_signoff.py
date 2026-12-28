"""Golden sign-off tool, dev PC only (Story 6.1; docs/signal-spec.md, Golden records).

Usage:
  python tools/golden_signoff.py --recipe PATH --rate 44100|48000 --heard WAV --record DRAFT
                                 [--renderer EXE] [--golden-dir DIR] [--repo-root DIR]
  python tools/golden_signoff.py --new-result --recipe PATH --rate 44100|48000 --heard WAV
                                 [--repo-root DIR]
  python tools/golden_signoff.py --status [--golden-dir DIR] [--repo-root DIR]

Sign-off binds a listener's approval to the exact bytes heard. DRAFT is a JSON
object with exactly stage (provisional or full), signer, date (YYYY-MM-DD),
coverage ("full", or a list of heard [start_s, end_s] ranges; always "full"
at 48 kHz), and listening_result, the render's listening result file
docs/listening-results/<stem>-<rate>.md (Story 6.2). The tool has no hash
argument: it renders the recipe itself (`arcani-render RECIPE --rate R --mode
final`), refuses unless the heard WAV is byte-identical to that render, and
writes
GOLDEN/records/<stem>-<rate>.json with the SHA-256 it computed, the SHA-256
of the result file (line endings read as LF), the
render's determinism key, audio (lfs at 48 kHz, local-backup at 44.1 kHz),
and `git rev-parse HEAD` as commit. At 48 kHz it copies the heard WAV to
GOLDEN/wav/<stem>-48000.wav (routed to Git LFS). It never edits the
manifest.

It refuses (exit 1, naming the cause), in this order: when CI or
GITHUB_ACTIONS is set; when the draft is missing, invalid, or carries any
computed field (sha256, determinism_key, audio, commit); when the recipe has
no stored gain (loudness_gain_db); when listening_result is not the path of
this render's result file, or that file is missing, not whole, or not
complete and approving (tools/check_listening_result.py), or its listener,
date, or coverage is not the draft's, or (at 44.1 kHz) the heard ranges,
merged, miss a window of the transition list (tools/transition_list.py); when
`git status --porcelain` lists a path under engine/, cli/, or the recipe; when
the result file's `wav sha256` is not the heard WAV's; when its render exits
non-zero, or when the heard WAV differs from the render; or (at 48 kHz) when
`git lfs version` fails or `git check-attr filter` does not route the target
WAV to lfs, so a 0.78 GB WAV never lands in history as a plain blob.

--new-result starts a listen: it writes the result file from
docs/listening-results/TEMPLATE.md with recipe, rate, and the SHA-256 of the
WAV filled in. It refuses under CI, when the WAV is not named
<stem>-<rate>.wav for that recipe and rate, when the recipe is outside the
repo, and when the file is there with content that is not committed.

--status writes nothing: for each render of the golden manifest it prints one
line `<stem> <rate>: <state>`, then what was heard, what remains, and what is
unanswered. The states are in `render_status`.

Exit 2 on a usage error. No CI job runs it.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_listening_result import (  # noqa: E402
    APPROVE,
    ITEMS,
    answer_of,
    completeness_problems,
    parse_coverage,
    text_problems,
    values_of,
    word,
)
from golden_check import (  # noqa: E402
    LFS_RATE,
    RATES,
    audio_for,
    draft_problems,
    entry_problems,
    file_sha256,
    is_number,
    lf_sha256,
    link_problems,
    record_problems,
    render_one,
    result_path,
    stem_of,
)
from transition_list import (  # noqa: E402
    WINDOW_ROW,
    Unreadable,
    load_recipe,
    number_text,
    table_number,
    transition_list,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DRAFT_KEYS = {"stage", "signer", "date", "coverage", "listening_result"}
COMPUTED_KEYS = ("sha256", "determinism_key", "audio", "commit")
RECORD_ORDER = ("recipe", "rate", "stage", "signer", "date", "sha256", "coverage", "listening_result",
                "listening_result_sha256", "determinism_key", "audio", "commit")
TEMPLATE = "docs/listening-results/TEMPLATE.md"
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
        draft = json.loads(Path(path).read_text(encoding="utf-8-sig"))  # PowerShell 5.1 writes a BOM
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


# ------------------------------------------------------------ heard ranges


def merged(ranges):
    """The ranges in time order, with those that overlap or adjoin joined."""
    out = []
    for start, end in sorted(ranges):
        if out and start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return out


def uncovered(windows, heard):
    """The [start, end, ...] windows that no merged heard range holds whole."""
    return [w for w in windows if not any(lo <= w[0] and w[1] <= hi for lo, hi in heard)]


def spot_checks(recipe_data):
    """[window start, window end, entry] of every transition-list entry. Raises Unreadable."""
    window_s = table_number("thresholds.tsv", WINDOW_ROW, "value", "s")
    return [[e["window_start_s"], e["window_end_s"], e] for e in transition_list(recipe_data, window_s)]


def coverage_gaps(recipe_data, coverage, rate):
    """One text per transition-list entry a 44.1 kHz spot check missed; none at 48 kHz, where only full counts."""
    if rate == LFS_RATE or coverage == "full":
        return []
    return [f"{e['kind']} at {number_text(e['seconds'])} s (spot check {number_text(lo)} to {number_text(hi)} s"
            f"{', ' + e['source'] if e['source'] else ''})"
            for lo, hi, e in uncovered(spot_checks(recipe_data), merged(coverage))]


# ------------------------------------------------------------ result file


def result_text(data):
    """The text of a result file's bytes, line endings read as LF."""
    return data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def signable_problems(values, answers, recipe_data, rate):
    """Every reason a whole result file cannot be signed, before the draft and the WAV are compared."""
    problems = completeness_problems(values, answers, rate)
    coverage = parse_coverage(values["coverage"])
    if coverage is not None:
        try:
            missed = coverage_gaps(recipe_data, coverage, rate)
        except Unreadable as exc:
            return problems + [f"the recipe's transition list cannot be read: {exc}"]
        if missed:
            problems.append("field coverage misses " + "; ".join(missed))
        length_s = recipe_data.get("length_s")
        past = [r for r in coverage if r[1] > length_s] if coverage != "full" and is_number(length_s) else []
        if past:
            problems.append(f"field coverage has {ranges_text(past)} s, past the end of the render, which is "
                            f"{number_text(length_s)} s long")
    return problems


def draft_mismatches(values, draft, name="draft"):
    """The fields of a draft, or of the record made from one, that say something else than the result file."""
    out = []
    for field, key in (("listener", "signer"), ("date", "date")):
        if values[field] and values[field] != draft[key]:
            out.append(f"field {field} {values[field]!r} is not the {name}'s {key} {draft[key]!r}")
    coverage = parse_coverage(values["coverage"])
    if coverage is not None and coverage != draft["coverage"]:
        out.append(f"field coverage {values['coverage']!r} is not the {name}'s coverage "
                   f"{json.dumps(draft['coverage'])}")
    return out


def check_result_file(repo_root, draft, recipe, rate, recipe_data):
    """Refuses unless the draft links this render's own result file and that file is whole, complete, approving,
    and says what the draft says. Returns (its wav sha256 field, the SHA-256 of the file)."""
    link = draft["listening_result"]
    problems = link_problems(link, recipe, rate)
    if problems:
        raise Refused("; ".join(problems))
    path = repo_root / link
    if not path.is_file():
        raise Refused(f"listening_result {link}: no such file under {repo_root}; start it with --new-result")
    try:
        data = path.read_bytes()
        text = result_text(data)
    except (OSError, ValueError) as exc:
        raise Refused(f"listening_result {link}: cannot read: {exc}") from exc
    problems = text_problems(text, path.name, recipe, rate)
    if not problems:
        values, answers = values_of(text)
        problems = signable_problems(values, answers, recipe_data, rate) + draft_mismatches(values, draft)
    if problems:
        raise Refused(f"listening_result {link}: {'; '.join(problems)}")
    return values["wav sha256"], lf_sha256(data)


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


def refuse_ci():
    for var in ("CI", "GITHUB_ACTIONS"):
        if os.environ.get(var):
            raise Refused(f"{var} is set: the sign-off tool runs on the dev PC only, never in CI")


def signoff(args):
    refuse_ci()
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
    noted_sha, notes_sha = check_result_file(repo_root, draft, recipe, args.rate, recipe_data)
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
    sha = hashlib.sha256(heard_bytes).hexdigest()
    if noted_sha != sha:
        raise Refused(f"listening_result {draft['listening_result']} is about other bytes: its wav sha256 is "
                      f"{noted_sha}, the heard WAV {heard} has {sha}; notes of older bytes need a new listen")
    renderer = args.renderer or default_renderer(repo_root)
    with tempfile.TemporaryDirectory(prefix="golden-signoff-") as tmp:
        row, wav = render_one(renderer, recipe_path, args.rate, Path(tmp))
        if row.get("exit_code") != 0 or wav is None:
            raise Refused(f"the golden render of {recipe} at {args.rate} Hz failed: arcani-render exit code "
                          f"{row.get('exit_code')} {row.get('stderr') or row.get('error', '')}".rstrip())
        if wav.read_bytes() != heard_bytes:
            raise Refused(f"the heard WAV {heard} is not byte-identical to a fresh render of {recipe} at "
                          f"{args.rate} Hz in final mode; sign off only the bytes heard")
    record = {"recipe": recipe, "rate": args.rate, **draft, "sha256": sha, "listening_result_sha256": notes_sha,
              "determinism_key": row["determinism_key"], "audio": audio_for(args.rate), "commit": commit}
    record = {k: record[k] for k in RECORD_ORDER}
    problems = record_problems(record, recipe, args.rate)
    if problems:
        raise Refused(f"the record would be invalid: {'; '.join(problems)}")
    golden = repo_root / args.golden_dir  # an absolute --golden-dir stays as it is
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


# ------------------------------------------------------------ --new-result


def new_result(args):
    refuse_ci()
    repo_root = args.repo_root.resolve()
    # resolve() also gives the true letter case on Windows, so the notes hold one spelling of the path.
    recipe_path = (repo_root / args.recipe.replace("\\", "/")).resolve()
    if not recipe_path.is_relative_to(repo_root):
        raise Refused(f"recipe {args.recipe!r} is outside the repo {repo_root}")
    recipe = recipe_path.relative_to(repo_root).as_posix()
    if not recipe.endswith(".json") or not recipe_path.is_file():
        raise Refused(f"unknown recipe {recipe!r}: no such .json file under {repo_root}")
    expected = f"{stem_of(recipe)}-{args.rate}.wav"
    if Path(args.heard).name != expected:
        raise Refused(f"the WAV {args.heard} is not named {expected}, the render of {recipe} at {args.rate} Hz; "
                      "check that it is the one you are about to hear")
    rel = result_path(recipe, args.rate)
    path = repo_root / rel
    if path.exists():
        changed = git(repo_root, "status", "--porcelain", "--untracked-files=all", "--ignored", "--", rel).strip()
        if changed:
            raise Refused(f"{rel} has content that is not committed ({changed}); commit it or move it away first, so "
                          "no notes are lost")
    try:
        sha = file_sha256(args.heard)
    except OSError as exc:
        raise Refused(f"cannot read the WAV {args.heard}: {exc}") from exc
    try:
        text = (repo_root / TEMPLATE).read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        raise Refused(f"cannot read {TEMPLATE}: {exc}") from exc
    for field, value in (("recipe", recipe), ("rate", str(args.rate)), ("wav sha256", sha)):
        text, count = re.subn(rf"^- {field}:.*$", lambda _: f"- {field}: {value}", text, flags=re.M)
        if count != 1:
            raise Refused(f"{TEMPLATE} has {count} lines `- {field}:`, expected 1")
    path.write_text(text, encoding="utf-8", newline="\n")
    print(f"new result file: {path} (wav sha256 {sha})")
    return 0


# ------------------------------------------------------------ --status


def manifest_entries(golden):
    path = golden / "manifest.json"
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))["entries"]
        if not isinstance(entries, list):
            raise ValueError("entries is not a list")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise Refused(f"cannot read the golden manifest {path}: {exc!r}") from exc
    return entries


def read_record(golden, recipe, rate):
    """(record or None, problems) of a render's sign-off record."""
    path = golden / "records" / f"{stem_of(recipe)}-{rate}.json"
    if not path.is_file():
        return None, []
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, [f"record {path.name} cannot be read: {exc}"]
    return record, [f"record {path.name}: {p}" for p in record_problems(record, recipe, rate)]


def ranges_text(ranges):
    return ", ".join(f"{number_text(float(lo))} to {number_text(float(hi))}" for lo, hi in ranges)


def heard_and_remaining(heard, length_s, checks, rate):
    """(heard text, [remaining text]): at 48 kHz the rest of the render, at 44.1 kHz each whole spot check that the
    heard ranges do not cover."""
    heard = [[lo, min(hi, length_s)] for lo, hi in heard if lo < length_s]
    heard_text = f"{ranges_text(heard) or 'nothing'} of {number_text(length_s)} s"
    if rate == LFS_RATE:
        edges = [0.0, *(x for r in heard for x in r), length_s]
        rest = [[lo, hi] for lo, hi in zip(edges[::2], edges[1::2]) if lo < hi]
        return heard_text, [f"{ranges_text([r])} s" for r in rest]
    rest = {}
    for lo, hi, e in uncovered(checks, heard):
        rest.setdefault((lo, hi), []).append(e["kind"])
    return heard_text, [f"{ranges_text([r])} s ({', '.join(dict.fromkeys(kinds))})" for r, kinds in rest.items()]


def render_status(repo_root, golden, recipe, rate):
    """(state, extra text for its line, indented lines) of one render. The first state that matches wins:

    unreadable              the recipe, the notes, or the record cannot be used; the lines name the problem
    needs a new listen      the current WAV's hash is not the notes' or the record's
    notes changed           the record holds another hash of the result file
    signed                  a record binds the current notes
    rejected                a verdict that is not approve
    ready to sign           the notes pass every result file check of a sign-off
    heard, answers missing  everything is heard, but a sign-off would refuse the notes
    partly heard            some of it is heard
    not started             nothing is heard
    """
    wav = repo_root / "build" / f"{stem_of(recipe)}-{rate}.wav"
    current = file_sha256(wav) if wav.is_file() else None
    extra = "" if current else " (current render not found)"
    problems = []
    try:
        recipe_data = load_recipe(repo_root / recipe)
        checks = spot_checks(recipe_data)
        length_s = float(recipe_data["length_s"])
    except Unreadable as exc:
        problems.append(f"recipe {recipe}: {exc}")
    record, found = read_record(golden, recipe, rate)
    problems += found
    rel = result_path(recipe, rate)
    path = repo_root / rel
    values, answers, notes_sha = None, {i: [] for i in ITEMS}, None
    if path.exists():
        try:
            data = path.read_bytes()
            text = result_text(data)
            found = text_problems(text, path.name, recipe, rate)
        except (OSError, ValueError) as exc:
            found = [f"cannot read: {exc}"]
        if not found:
            values, answers = values_of(text)
            notes_sha = lf_sha256(data)
            if values["coverage"] and parse_coverage(values["coverage"]) is None:
                found = [f"field coverage is neither full nor a JSON list of heard ranges: {values['coverage']!r}"]
        problems += [f"{rel}: {p}" for p in found]
    elif record is not None:
        problems.append(f"{rel}: the record links it, but there is no such file")
    if problems:
        return "unreadable", extra, problems

    coverage = parse_coverage(values["coverage"]) if values and values["coverage"] else []
    started = bool(values) and (bool(coverage or values["verdict"]) or any(answer_of(c) for c in answers.values()))
    # Notes with content but no hash are of unknown bytes, so they count as notes of other bytes.
    stale_notes = bool(current and values and (values["wav sha256"] or started) and values["wav sha256"] != current)
    if stale_notes:
        coverage, answers = [], {i: [] for i in ITEMS}  # nothing of the current bytes is heard yet
    heard = [[0.0, length_s]] if coverage == "full" else merged(coverage)
    heard_text, remaining = heard_and_remaining(heard, length_s, checks, rate)
    unanswered = [i for i in ITEMS if answer_of(answers[i]) is None]
    lines = [f"heard {heard_text}", f"remaining {'; '.join(remaining) or 'nothing'}",
             f"unanswered {', '.join(unanswered) or 'nothing'}"]

    if stale_notes or (current and record is not None and record["sha256"] != current):
        return "needs a new listen", extra, lines
    if record is not None:
        return ("signed" if record["listening_result_sha256"] == notes_sha else "notes changed"), extra, lines
    if values and values["verdict"] and word(values["verdict"]) != APPROVE:
        return "rejected", extra, lines
    if values:
        blocked = signable_problems(values, answers, recipe_data, rate)
        if not blocked:
            return "ready to sign", extra, lines
        if not remaining:
            # What else a sign-off would refuse; the unanswered items are named already.
            also = [p for p in blocked if not any(p.startswith(f"item {i} is not answered") for i in unanswered)]
            return "heard, answers missing", extra, lines + [f"  {p}" for p in also]
        if heard:
            return "partly heard", extra, lines
    return "not started", extra, lines


def status(args):
    repo_root = args.repo_root.resolve()
    golden = repo_root / args.golden_dir
    entries = manifest_entries(golden)
    for index, entry in enumerate(entries):
        problems = entry_problems(entry, index, golden / "manifest.json", repo_root)
        if problems:
            raise Refused("; ".join(problems))
    for entry in entries:
        if "recipe" not in entry:
            continue
        for rate in entry["rates"]:
            state, extra, lines = render_status(repo_root, golden, entry["recipe"], rate)
            print(f"{stem_of(entry['recipe'])} {rate}: {state}{extra}")
            for line in lines:
                print(f"  {line}")
    return 0


# ------------------------------------------------------------ main


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(errors="backslashreplace")  # a note may hold a character the console cannot print
    parser = argparse.ArgumentParser(description="Sign off a golden render (dev PC only, Stories 6.1 and 6.7).")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--new-result", action="store_true", help="start a listen: write its blank result file")
    mode.add_argument("--status", action="store_true", help="show what is heard, left, and signed; writes nothing")
    parser.add_argument("--recipe", help="recipe path relative to the repo root")
    parser.add_argument("--rate", type=int, choices=RATES)
    parser.add_argument("--heard", help="the WAV the listener heard, or is about to hear with --new-result")
    parser.add_argument("--record", help="draft JSON: stage, signer, date, coverage, listening_result")
    parser.add_argument("--renderer", type=Path)
    parser.add_argument("--golden-dir", type=Path, default=Path("golden"))
    parser.add_argument("--repo-root", type=Path, default=REPO_ROOT)
    args = parser.parse_args(argv)
    render_options = {"--recipe": args.recipe, "--rate": args.rate, "--heard": args.heard}
    given = [name for name, value in {**render_options, "--record": args.record}.items() if value is not None]
    if args.status and given:
        parser.error(f"--status reads every render, so it takes no {', '.join(given)}")
    if not args.status:
        missing = [name for name, value in render_options.items() if value is None]
        if missing:
            parser.error(f"the following arguments are required: {', '.join(missing)}")
    if args.new_result and args.record is not None:
        parser.error("--new-result takes no --record")
    try:
        return status(args) if args.status else new_result(args) if args.new_result else signoff(args)
    except Refused as exc:
        print(f"golden sign-off refused: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
