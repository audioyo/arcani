"""Scans a render streamed over a pipe (Story 5.2; docs/signal-spec.md, Render scans).

Usage:
  python tools/scan_stream.py --recipe RECIPE --rate FS [--frames F] [--name NAME] -- COMMAND [ARGS...]

Runs COMMAND, reads its stdout as little-endian binary64, interleaved stereo,
in parts, and scans it with `assertions.scan.StreamScanner` (clicks and
dropouts, with the recipe's exempt frames, and invalid samples of the
output). F is the recipe's frame count N by default, NAME its file name.
COMMAND's stderr is passed through to stderr line by line. COMMAND is meant
to be `arcani-tapdump RECIPE FS - --stream` or `arcani-longrun ...
--finite-check --pipe-out`, whose finite check covers every tap.

Prints `scan: NAME at FS Hz: pass ...` and exits 0 when the scan passes,
COMMAND exits 0, and exactly F frames arrived. Otherwise prints one
`scan: FAIL ...` line per problem and exits 1. When COMMAND fails with a
stderr line containing `invalid sample:`, the report names that line and
says `clicks and dropouts not checked: invalid samples`. Usage errors exit 2.

Needs NumPy: run with `uv run --locked python tools/scan_stream.py`.
"""

import argparse
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tests"))

from assertions import scan  # noqa: E402

READ_FRAMES = 1 << 18   # 4 MiB of output per pipe read


def parse(argv):
    if "--" not in argv:
        return None, None
    split = argv.index("--")
    parser = argparse.ArgumentParser(description="Scan a render streamed on a command's stdout.")
    parser.add_argument("--recipe", required=True, type=Path)
    parser.add_argument("--rate", required=True, type=int, choices=(44100, 48000))
    parser.add_argument("--frames", type=int)
    parser.add_argument("--name")
    args = parser.parse_args(argv[:split])
    command = argv[split + 1:]
    if not command:
        return None, None
    return args, command


def run(args, command, out=sys.stdout, err=sys.stderr):
    recipe = json.loads(args.recipe.read_text(encoding="utf-8"))
    frames = args.frames if args.frames is not None else scan.session_frames(recipe, args.rate)
    name = args.name or args.recipe.name
    scanner = scan.StreamScanner(name, args.rate, frames, recipe=recipe)
    lines = []

    def pump(stream):
        for raw in iter(stream.readline, b""):
            text = raw.decode("utf-8", "replace").rstrip("\r\n")
            lines.append(text)
            print(text, file=err, flush=True)

    # A relative program path with forward slashes (as the workflows write it)
    # is not found by CreateProcess on Windows, so resolve it first.
    program = Path(command[0])
    if program.is_file():
        command = [str(program.resolve())] + list(command[1:])
    elif shutil.which(command[0]):
        command = [shutil.which(command[0])] + list(command[1:])
    proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    reader = threading.Thread(target=pump, args=(proc.stderr,), daemon=True)
    reader.start()
    problems = []
    got = 0
    rest = b""
    too_many = False
    while True:
        chunk = proc.stdout.read(16 * READ_FRAMES)
        if not chunk:
            break
        data = rest + chunk
        whole = len(data) // 16 * 16
        rest = data[whole:]
        if whole == 0:
            continue
        n = whole // 16
        if too_many or got + n > frames:
            too_many = True
            got += n
            continue
        scanner.feed(np.frombuffer(data[:whole], dtype="<f8"))
        got += n
    code = proc.wait()
    reader.join()
    invalid_lines = [t for t in lines if "invalid sample:" in t]
    where = f"{name} at {args.rate} Hz"
    if code != 0:
        if invalid_lines:
            problems.append(f"{where}: invalid sample ({Path(command[0]).name} exit {code}): {invalid_lines[0]}")
            problems.append(f"{where}: clicks and dropouts not checked: invalid samples")
        else:
            problems.append(f"{where}: {Path(command[0]).name} exited {code}")
    elif rest or got != frames:
        problems.append(f"{where}: {got} frames arrived, expected {frames}"
                        + (f" (and {len(rest)} stray bytes)" if rest else ""))
    if problems:
        for p in problems:
            print(f"scan: FAIL {p}", file=out, flush=True)
        return 1
    report = scanner.finish()
    if report["result"] != "pass":
        for f in report["failures"]:
            print(f"scan: FAIL {f}", file=out, flush=True)
        return 1
    worst = max((c["measured"] for c in report["clicks"] if c["measured"] is not None), default=None)
    longest = max((d["longest"][1] for d in report["dropouts"] if d["longest"] is not None), default=0)
    worst_text = "nothing to check" if worst is None else f"worst {worst:.1f} dBFS"
    print(f"scan: {where}: pass (frames {frames}, clicks {worst_text}, longest non-exempt zero run {longest} "
          f"samples)", file=out, flush=True)
    return 0


def main(argv):
    args, command = parse(argv[1:])
    if args is None:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    return run(args, command)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
