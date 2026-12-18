"""Source tree, Git LFS routing for golden files, and CLAUDE.md commands.

Golden routing (Story 6.1, decisions 1 and 2): `.gitattributes` routes
`golden/wav/**` through `filter=lfs`, and no line routes `golden/**` as a
whole (the golden/README.md negation line is gone); `git check-attr filter`
reports lfs for golden/wav/x.wav and not for golden/manifest.json,
golden/records/x.json, golden/README.md, or the self-test files under
tests/data/golden-selftest/. `.lfsconfig` sets `lfs.fetchexclude` to
`golden/**`. Every blob `git ls-files -s golden/wav` lists is a strict LFS
pointer (three lines, LF or CRLF). The git tests skip without git.
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
GIT = shutil.which("git")

SPINE_DIRS = ["engine", "cli", "reference", "tests", "recipes", "golden", "docs"]


@pytest.mark.parametrize("name", SPINE_DIRS)
def test_spine_directory_exists(name):
    assert (REPO_ROOT / name).is_dir(), f"missing directory {name}/"


def attribute_lines():
    attrs = REPO_ROOT / ".gitattributes"
    assert attrs.is_file(), "missing .gitattributes"
    return [
        line.strip()
        for line in attrs.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


def test_golden_wav_routed_to_lfs():
    """Story 6.1, decision 1: only golden/wav/** goes to Git LFS."""
    matches = [
        line for line in attribute_lines()
        if line.split()[0] == "golden/wav/**" and "filter=lfs" in line.split()[1:]
    ]
    assert matches, "no .gitattributes line routes golden/wav/** through filter=lfs"


def test_golden_is_not_routed_to_lfs_as_a_whole():
    lines = attribute_lines()
    assert not [line for line in lines if line.split()[0] in ("golden/**", "golden/*", "golden")], lines
    assert not [line for line in lines if line.split()[0] == "golden/README.md"], (
        "the golden/README.md negation line is no longer needed")


def git(*args):
    if GIT is None:
        pytest.skip("git is not on PATH")
    r = subprocess.run([GIT, *args], cwd=REPO_ROOT, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def filter_attr(path):
    out = git("check-attr", "filter", "--", path).strip()
    prefix = f"{path}: filter: "
    assert out.startswith(prefix), out
    return out[len(prefix):]


def test_check_attr_routes_only_golden_wavs_to_lfs():
    assert filter_attr("golden/wav/x.wav") == "lfs"
    for path in ("golden/manifest.json", "golden/records/x.json", "golden/README.md",
                 "tests/data/golden-selftest/wav/x.wav", "tests/data/golden-selftest/manifest.json"):
        assert filter_attr(path) != "lfs", path


def test_lfsconfig_excludes_golden_from_fetch():
    """Story 6.1, decision 2: a plain clone fetches no golden."""
    path = REPO_ROOT / ".lfsconfig"
    assert path.is_file(), "missing .lfsconfig"
    assert git("config", "-f", ".lfsconfig", "lfs.fetchexclude").strip() == "golden/**"


# One pointer rule, the tool's (review BH12): tools/golden_check.py POINTER
# and its 1023-byte cap. Blobs are sized first and read as bytes, so a real
# WAV committed by mistake fails with the message below, not a decode error.
sys.path.insert(0, str(REPO_ROOT / "tools"))
from golden_check import POINTER_MAX_BYTES, parse_pointer  # noqa: E402


def git_bytes(*args):
    if GIT is None:
        pytest.skip("git is not on PATH")
    r = subprocess.run([GIT, *args], cwd=REPO_ROOT, capture_output=True, timeout=120)
    assert r.returncode == 0, (r.stdout + r.stderr).decode("utf-8", "replace")
    return r.stdout


def test_every_indexed_golden_wav_is_an_lfs_pointer():
    for line in git("ls-files", "-s", "--", "golden/wav").splitlines():
        meta, path = line.split("\t", 1)
        blob = meta.split()[1]
        size = int(git("cat-file", "-s", blob).strip())
        assert size <= POINTER_MAX_BYTES, f"{path} is indexed as a {size}-byte blob, not an LFS pointer"
        data = git_bytes("cat-file", "blob", blob)
        assert parse_pointer(data) is not None, f"{path} is indexed as {data[:80]!r}, not an LFS pointer"


def test_pointer_rule_catches_a_real_wav_and_passes_a_pointer():
    good = b"version https://git-lfs.github.com/spec/v1\noid sha256:" + b"0" * 64 + b"\nsize 288044\n"
    assert parse_pointer(good)
    assert parse_pointer(good.replace(b"\n", b"\r\n"))
    assert parse_pointer(b"RIFF....WAVEfmt ") is None
    assert parse_pointer(good.replace(b"0" * 64, b"A" * 64)) is None
    assert parse_pointer(good + b"extra\n") is None
    assert parse_pointer(good.replace(b"size 288044", b"size 0288044")) is None


def commands_block():
    text = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Commands"))
    block = [lines[start]]
    seen_item = False
    for line in lines[start + 1:]:
        if line.startswith("- "):
            seen_item = True
            block.append(line)
        elif line.strip() == "" and not seen_item:
            continue
        else:
            break
    return block


def test_claude_md_commands_have_no_tbd():
    block = commands_block()
    assert len(block) > 1, "CLAUDE.md Commands block has no entries"
    assert not any("TBD" in line for line in block), "\n".join(block)


@pytest.mark.parametrize("label", ["Build", "C++ tests", "Render a recipe"])
def test_claude_md_command_is_filled(label):
    block = commands_block()
    entry = next((line for line in block if line.startswith(f"- {label}:")), None)
    assert entry is not None, f"CLAUDE.md Commands block has no '{label}' entry"
    command = re.search(r"`([^`]+)`", entry)
    assert command and command.group(1).strip() and command.group(1) != "TBD", entry
