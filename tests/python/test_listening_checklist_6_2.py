"""The Story 6.2 listening checklist, its result file template, and the
result file check (CAP-1 to CAP-4; spec kernel
`_bmad-output/specs/spec-6-2-listening-checklist/`, companion
`listening-checklist.md`; design log 2026-11-01 (v); Audio 2026-12-19).

`docs/listening-checklist.md` must hold:

- `## Items`: a table with one row per item, its first cell the item id in
  backticks, each row a plain-word question (a `?`) about the sound, with no
  feeling or outcome word. The seven ids are ITEM_IDS below.
- `## Setup`: Reaper for full-length playback, RX spectral view for clicks,
  earbuds and headphones.
- `## Coverage`: the 48 kHz render heard in full on headphones; the 44.1 kHz
  render spot-checked on earbuds at every entry of its transition list
  (`tools/transition_list.py`); the spot check window from the row
  `spot-check-window` (its id and its value in seconds); earbuds also for
  the carrier audibility item.
- `## Result file`: one file per render at
  `docs/listening-results/<stem>-<rate>.md` from
  `docs/listening-results/TEMPLATE.md`, checked by
  `tools/listening_result.py`, linked from the sign-off record's
  `listening_result`.

The result file format (TEMPLATE.md and every result file):

- one line each `- recipe:`, `- rate:`, `- listener:`, `- date:`,
  `- equipment:`, `- coverage:`, `- verdict:` (a value may be empty);
- `## Layers` (the layer names `tools/transition_list.py` prints);
- `## Answers`: a table with header `Item | Answer | Note | Time` and
  exactly one row per item id (the id in backticks or bare), no other id;
- `## Proposed changes`.

Contract with `tools/listening_result.py FILE [--recipe PATH] [--rate R]`:
exit 0 when the structure is complete; exit 1 listing each problem, naming
the missing or extra field label, item id, or section, or the recipe or
rate value that differs from `--recipe` or `--rate`; exit 2 on a usage
error. It checks structure only: blank answers pass, so a blank result file
made from the template passes.

All three files pass the S0.4 wording check (`tools/check_wording.py`).
Must-fails are doctored copies in a temp directory.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

from assertions import row as table_row

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECKLIST = REPO_ROOT / "docs" / "listening-checklist.md"
RESULTS = REPO_ROOT / "docs" / "listening-results"
TEMPLATE = RESULTS / "TEMPLATE.md"
CHECKER = REPO_ROOT / "tools" / "listening_result.py"
WORDING = REPO_ROOT / "tools" / "check_wording.py"
SIGNAL_SPEC = REPO_ROOT / "docs" / "signal-spec.md"
WINDOW_ROW = "spot-check-window"

ITEM_IDS = (
    "clicks-and-seams",
    "gamma-am-roughness",
    "comfort-full-length",
    "carrier-audibility-earbuds",
    "loudness",
    "ear-balance",
    "unevenness-over-time",
)
FIELDS = ("recipe", "rate", "listener", "date", "equipment", "coverage", "verdict")
SECTIONS = ("Layers", "Answers", "Proposed changes")
ANSWER_HEADER = ["Item", "Answer", "Note", "Time"]
# Words that ask about the listener instead of the sound (CAP-2).
FEELING = re.compile(r"\b(feel\w*|mood|emotion\w*|calm\w*|relax\w*|stress\w*|anxi\w*|sleep\w*|focus\w*|"
                     r"improv\w*|benefit\w*|effect\w*|help\w*|better)\b", re.I)

RECIPE = "recipes/fixtures/valid/stub-chain-1s-beat-6.json"


def read(path):
    assert path.is_file(), f"missing {path.relative_to(REPO_ROOT)} (Story 6.2)"
    return path.read_text(encoding="utf-8")


def section(text, name):
    m = re.search(rf"^## {re.escape(name)}\s*$(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
    return m.group(1) if m else None


def table_rows(body):
    rows = []
    for line in body.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-+:?", c) for c in cells):
                continue
            rows.append(cells)
        elif rows:
            break
    return rows


def window_s():
    r = table_row(WINDOW_ROW)
    assert r.kind == "thresholds" and r.unit == "s", r
    return r.value


def seconds_text(x):
    x = float(x)
    return str(int(x)) if x == int(x) else repr(x)


# ------------------------------------------------------------ checklist (CAP-1, CAP-2)


def items_table():
    body = section(read(CHECKLIST), "Items")
    assert body is not None, "no ## Items section"
    rows = table_rows(body)
    assert rows, "no table in ## Items"
    return rows[1:]


def test_checklist_has_every_item_once():
    ids = [re.sub(r"`", "", r[0]) for r in items_table()]
    assert sorted(ids) == sorted(ITEM_IDS), ids
    for r in items_table():
        assert r[0].startswith("`") and r[0].endswith("`"), r


def test_every_item_is_a_question_about_the_sound():
    for r in items_table():
        text = " | ".join(r[1:])
        assert "?" in text, r
        m = FEELING.search(text)
        assert m is None, (r[0], m and m.group(0))


def test_must_fail_a_feeling_question_is_caught():
    assert FEELING.search("Do you feel calmer by the end?")
    assert FEELING.search("Does it help you focus?")
    assert not FEELING.search("Is one ear louder than the other?")


# ------------------------------------------------------------ setup and coverage (CAP-3)


def test_setup_names_the_tools_and_both_devices():
    body = section(read(CHECKLIST), "Setup")
    assert body is not None, "no ## Setup section"
    for word in ("Reaper", "RX", "spectral", "earbuds", "headphones"):
        assert word.lower() in body.lower(), word


def test_coverage_states_the_full_listen_and_the_spot_check():
    body = section(read(CHECKLIST), "Coverage")
    assert body is not None, "no ## Coverage section"
    lines = body.splitlines()
    assert any("48 kHz" in l and "headphones" in l.lower() and "full" in l.lower() for l in lines), body
    assert any("44.1 kHz" in l and "earbuds" in l.lower() for l in lines), body
    assert any("carrier-audibility-earbuds" in l or "carrier audibility" in l.lower() for l in lines
               if "earbuds" in l.lower()), body
    assert "tools/transition_list.py" in body
    assert "transition list" in body.lower()


def test_coverage_names_the_window_row_and_its_value():
    body = section(read(CHECKLIST), "Coverage")
    assert body is not None, "no ## Coverage section"
    assert f"`{WINDOW_ROW}`" in body
    assert f"{seconds_text(window_s())} s" in body


# ------------------------------------------------------------ result file (CAP-4)


def test_checklist_points_to_the_result_files():
    body = section(read(CHECKLIST), "Result file")
    assert body is not None, "no ## Result file section"
    for needle in ("docs/listening-results/", "TEMPLATE.md", "listening_result", "tools/listening_result.py",
                   "<stem>-<rate>.md"):
        assert needle in body, needle


def test_template_holds_every_field_section_and_item():
    text = read(TEMPLATE)
    for f in FIELDS:
        assert len(re.findall(rf"^- {f}:", text, flags=re.M)) == 1, f
    for s in SECTIONS:
        assert section(text, s) is not None, s
    rows = table_rows(section(text, "Answers"))
    assert rows[0] == ANSWER_HEADER, rows[0]
    assert sorted(re.sub(r"`", "", r[0]) for r in rows[1:]) == sorted(ITEM_IDS)


def test_template_answers_are_blank():
    rows = table_rows(section(read(TEMPLATE), "Answers"))
    for r in rows[1:]:
        assert r[1:] == ["", "", ""], r


def check(path, *extra):
    assert CHECKER.is_file(), f"missing {CHECKER} (Story 6.2)"
    return subprocess.run([sys.executable, str(CHECKER), str(path), *[str(a) for a in extra]], capture_output=True,
                          text=True, timeout=60, cwd=str(REPO_ROOT))


def filled(recipe=RECIPE, rate=48000):
    """A blank result file made from the template for one render."""
    text = read(TEMPLATE)
    text = re.sub(r"^- recipe:.*$", f"- recipe: {recipe}", text, count=1, flags=re.M)
    return re.sub(r"^- rate:.*$", f"- rate: {rate}", text, count=1, flags=re.M)


def write(tmp_path, text, name="result.md"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def test_checker_is_standard_library_only():
    assert CHECKER.is_file(), f"missing {CHECKER} (Story 6.2)"
    text = CHECKER.read_text(encoding="utf-8")
    for module in ("yaml", "numpy", "pytest", "requests"):
        assert f"import {module}" not in text and f"from {module}" not in text, module


def test_template_passes_the_checker():
    r = check(TEMPLATE)
    assert r.returncode == 0, r.stdout + r.stderr


def test_a_blank_result_for_a_render_passes(tmp_path):
    for rate in (44100, 48000):
        r = check(write(tmp_path, filled(rate=rate), f"r-{rate}.md"), "--recipe", RECIPE, "--rate", rate)
        assert r.returncode == 0, r.stdout + r.stderr


def test_a_filled_in_result_passes(tmp_path):
    text = filled()
    for item in ITEM_IDS:
        text = re.sub(rf"^\| `?{re.escape(item)}`? \|.*$", f"| `{item}` | no | nothing heard | 0 to 60 s |", text,
                      count=1, flags=re.M)
    text = re.sub(r"^- verdict:.*$", "- verdict: approve, nothing needs changing", text, count=1, flags=re.M)
    r = check(write(tmp_path, text), "--recipe", RECIPE, "--rate", 48000)
    assert r.returncode == 0, r.stdout + r.stderr


def fails_naming(r, needle):
    assert r.returncode == 1, r.stdout + r.stderr
    assert needle in r.stdout + r.stderr, (needle, r.stdout + r.stderr)


@pytest.mark.parametrize("field", FIELDS)
def test_must_fail_a_missing_field(tmp_path, field):
    text = re.sub(rf"^- {field}:.*\n", "", filled(), count=1, flags=re.M)
    fails_naming(check(write(tmp_path, text)), field)


@pytest.mark.parametrize("field", ["listener", "verdict"])
def test_must_fail_a_doubled_field(tmp_path, field):
    text = re.sub(rf"^(- {field}:.*)$", r"\1\n\1", filled(), count=1, flags=re.M)
    fails_naming(check(write(tmp_path, text)), field)


@pytest.mark.parametrize("item", ITEM_IDS)
def test_must_fail_a_missing_item(tmp_path, item):
    text = re.sub(rf"^\| `?{re.escape(item)}`? \|.*\n", "", filled(), count=1, flags=re.M)
    fails_naming(check(write(tmp_path, text)), item)


def test_must_fail_a_doubled_item(tmp_path):
    text = re.sub(r"^(\| `?loudness`? \|.*)$", r"\1\n\1", filled(), count=1, flags=re.M)
    fails_naming(check(write(tmp_path, text)), "loudness")


def test_must_fail_an_unknown_item(tmp_path):
    text = re.sub(r"^(\| `?loudness`? \|.*)$", r"\1\n| `sparkle` |  |  |  |", filled(), count=1, flags=re.M)
    fails_naming(check(write(tmp_path, text)), "sparkle")


@pytest.mark.parametrize("name", SECTIONS)
def test_must_fail_a_missing_section(tmp_path, name):
    text = filled().replace(f"## {name}", f"## Gone {name.lower()}")
    fails_naming(check(write(tmp_path, text)), name)


def test_must_fail_a_wrong_answer_header(tmp_path):
    text = filled().replace("| Item | Answer | Note | Time |", "| Item | Answer | Note |")
    assert check(write(tmp_path, text)).returncode == 1


def test_must_fail_another_recipe(tmp_path):
    r = check(write(tmp_path, filled()), "--recipe", "recipes/fixtures/valid/stub-chain-1s-beat-0.json",
              "--rate", 48000)
    fails_naming(r, "recipe")


def test_must_fail_another_rate(tmp_path):
    r = check(write(tmp_path, filled(rate=44100)), "--recipe", RECIPE, "--rate", 48000)
    fails_naming(r, "rate")


def test_missing_file_exits_1(tmp_path):
    r = check(tmp_path / "no-such-result.md")
    fails_naming(r, "no-such-result.md")


def test_usage_error_exits_2():
    assert CHECKER.is_file(), f"missing {CHECKER} (Story 6.2)"
    r = subprocess.run([sys.executable, str(CHECKER)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 2, r.stdout + r.stderr


# ------------------------------------------------------------ wording and contract


def test_checklist_and_template_pass_the_wording_check():
    r = subprocess.run([sys.executable, str(WORDING), str(CHECKLIST), str(RESULTS)], capture_output=True, text=True,
                       timeout=120, cwd=str(REPO_ROOT))
    assert r.returncode == 0, r.stdout + r.stderr


def test_signal_spec_golden_records_names_the_link():
    text = read(SIGNAL_SPEC)
    m = re.search(r"^## Golden records\s*$(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
    assert m, "no Golden records section"
    assert "`listening_result`" in m.group(1)
