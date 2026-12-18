"""Writes the Story 6.1 self-test golden entry (docs/signal-spec.md, Golden records).

Usage (dev PC, after a build):
  uv run python tests/python/golden_selftest.py [--renderer EXE]

A test helper, never the sign-off tool and never run in CI: it renders
recipes/fixtures/valid/stub-chain-1s-beat-6.json in final mode at 44100 and
48000 Hz and writes tests/data/golden-selftest/manifest.json, its two test
records, and a hand-built 48 kHz Git LFS pointer. The records pin the dev PC
render like ci/hash_expected.json; tests/python/test_golden_render.py checks
a fresh render against them, and every full-tier platform job renders the
entry for hash-compare.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT = REPO_ROOT / "tests" / "data" / "golden-selftest"
RECIPE = "recipes/fixtures/valid/stub-chain-1s-beat-6.json"
STEM = "stub-chain-1s-beat-6"
RATES = (44100, 48000)
# Fixed test values: the records are pins, not a listener's sign-off.
SIGNER = "Arcani test fixtures (Story 6.1 self-test, not a listening sign-off)"
DATE = "2026-12-15"
COMMIT = "3c46ffa3645bb2acec17f2413503b30e738b0e55"  # Story 6.1 baseline commit
EXE = ".exe" if sys.platform == "win32" else ""
PRESET = {"win32": "windows-clang-cl", "darwin": "macos-appleclang"}.get(sys.platform, "linux-clang")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--renderer", type=Path, default=REPO_ROOT / "build" / PRESET / "cli" / f"arcani-render{EXE}")
    args = parser.parse_args(argv)
    (OUT / "records").mkdir(parents=True, exist_ok=True)
    (OUT / "wav").mkdir(parents=True, exist_ok=True)
    manifest = {
        "source": "Story 6.1 self-test entry (docs/signal-spec.md, Golden records): written by "
                  "tests/python/golden_selftest.py from dev PC renders, not by the sign-off tool.",
        "entries": [{"name": "selftest-stub-chain", "recipe": RECIPE, "rates": list(RATES), "mode": "final"}],
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    with tempfile.TemporaryDirectory() as tmp:
        for rate in RATES:
            wav, report = Path(tmp) / f"{rate}.wav", Path(tmp) / f"{rate}.json"
            subprocess.run([str(args.renderer), str(REPO_ROOT / RECIPE), "--out", str(wav), "--report", str(report),
                            "--rate", str(rate), "--mode", "final"], check=True)
            data = wav.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            record = {
                "recipe": RECIPE, "rate": rate, "stage": "provisional", "signer": SIGNER, "date": DATE,
                "sha256": sha, "coverage": "full",
                "determinism_key": json.loads(report.read_text(encoding="utf-8"))["determinism_key"],
                "audio": "lfs" if rate == 48000 else "local-backup", "commit": COMMIT,
            }
            (OUT / "records" / f"{STEM}-{rate}.json").write_text(json.dumps(record, indent=2) + "\n",
                                                                 encoding="utf-8", newline="\n")
            if rate == 48000:
                pointer = f"version https://git-lfs.github.com/spec/v1\noid sha256:{sha}\nsize {len(data)}\n"
                (OUT / "wav" / f"{STEM}-48000.wav").write_text(pointer, encoding="ascii", newline="\n")
            print(f"{STEM} at {rate} Hz: {sha} ({len(data)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
