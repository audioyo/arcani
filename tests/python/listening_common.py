"""Shared harness of the Story 6.2 listening tests (not a test file).

The contract is `_bmad-output/specs/spec-6-2-listening-checklist/SPEC.md`
and its companion `listening-checklist.md` (CAP-1 to CAP-5). This module
pins the result file structure every test builds on:

- One result file per render at `docs/listening-results/<stem>-<rate>.md`,
  made from `docs/listening-results/TEMPLATE.md`. `<stem>` is the recipe file
  name without `.json`, `<rate>` is 44100 or 48000.
- A field is one line at the start of a line, `- <field>:` followed by its
  value (empty in a blank file), for each of FIELDS: recipe, rate, listener,
  date, equipment, coverage, verdict, proposed changes. The companion's
  `answers` field is the answers table: one table row per checklist item
  whose first cell is the item name (ITEMS), with Answer, Note, and Time
  columns.
- `recipe` holds the repo-relative recipe path, `rate` holds 44100 or 48000.

The structure-only checker is `tools/check_listening_result.py FILE [FILE ...]
[--recipe PATH --rate 44100|48000]`: exit 0 when every file is whole, 1 with
one line per problem naming the file and the field or item (missing, or
there more than once; recipe or rate not matching the file name or the
given --recipe and --rate), 2 on a usage error (no file, a file that does
not exist, --recipe without --rate or the reverse, a rate other than 44100
or 48000). Answers, verdict, and the other values are free text: a blank
file made from the template, with only recipe and rate filled in, is whole.

Every must-fail input is doctored in a temp copy here, never in a stored
file. Tools run as subprocesses through their command lines only.
"""

import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CHECKLIST = REPO_ROOT / "docs" / "listening-checklist.md"
RESULTS_REL = "docs/listening-results"
RESULTS_DIR = REPO_ROOT / RESULTS_REL
TEMPLATE = RESULTS_DIR / "TEMPLATE.md"
CHECKER = REPO_ROOT / "tools" / "check_listening_result.py"
WORDING = REPO_ROOT / "tools" / "check_wording.py"
SPEC_DIR = REPO_ROOT / "_bmad-output" / "specs" / "spec-6-2-listening-checklist"
SPEC = SPEC_DIR / "SPEC.md"
COMPANION = SPEC_DIR / "listening-checklist.md"
SIGNAL_SPEC = REPO_ROOT / "docs" / "signal-spec.md"

WINDOW_ROW = "spot-check-window"
RATES = (44100, 48000)
FIELDS = ("recipe", "rate", "listener", "date", "equipment", "coverage", "verdict", "proposed changes")
ITEMS = ("Clicks and seams", "Roughness of the gamma AM", "Comfort over the full length",
         "Carrier audibility on earbuds", "Loudness", "One ear louder", "Unevenness over time")


def stem_of(recipe):
    return Path(recipe).name[:-len(".json")]


def result_rel(recipe, rate):
    """The repo-relative result file path of a render."""
    return f"{RESULTS_REL}/{stem_of(recipe)}-{rate}.md"


def field_re(field):
    return re.compile(rf"^- {re.escape(field)}:(.*)$", re.M)


def field_lines(text, field):
    return field_re(field).findall(text)


def item_rows(text, item):
    """Table rows whose first cell is the item name."""
    out = []
    for line in text.splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if cells and cells[0] == item:
                out.append(line)
    return out


def result_text(recipe, rate, drop_field=None, double_field=None, drop_item=None, double_item=None,
                values=None):
    """A blank result file in the pinned structure, optionally doctored."""
    values = {"recipe": recipe, "rate": str(rate), **(values or {})}
    fields = [f for f in FIELDS if f != drop_field]
    head = [f for f in fields if f not in ("verdict", "proposed changes")]
    tail = [f for f in fields if f in ("verdict", "proposed changes")]

    def field_line(f):
        v = values.get(f, "")
        return f"- {f}: {v}".rstrip() if v else f"- {f}:"

    out = ["# Listening result", ""]
    for f in head:
        out.append(field_line(f))
        if f == double_field:
            out.append(field_line(f))
    out += ["", "## Answers", "", "| Item | Answer | Note | Time |", "| --- | --- | --- | --- |"]
    for item in ITEMS:
        if item == drop_item:
            continue
        out.append(f"| {item} | | | |")
        if item == double_item:
            out.append(f"| {item} | | | |")
    out.append("")
    for f in tail:
        out.append(field_line(f))
        if f == double_field:
            out.append(field_line(f))
    return "\n".join(out) + "\n"


def write_result(root, recipe, rate, text=None, rel=None):
    path = Path(root) / (rel or result_rel(recipe, rate))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result_text(recipe, rate) if text is None else text, encoding="utf-8", newline="\n")
    return path


def template_text():
    assert TEMPLATE.is_file(), f"missing {TEMPLATE} (Story 6.2, CAP-4)"
    return TEMPLATE.read_text(encoding="utf-8")


def from_template(recipe, rate):
    """The template with only its recipe and rate lines filled in."""
    text = template_text()
    for field, value in (("recipe", recipe), ("rate", str(rate))):
        text, n = field_re(field).subn(f"- {field}: {value}", text)
        assert n == 1, f"the template has {n} `- {field}:` lines, expected 1"
    return text


def run(tool, args, timeout=120):
    assert Path(tool).is_file(), f"missing {tool} (Story 6.2)"
    return subprocess.run([sys.executable, str(tool), *[str(a) for a in args]], capture_output=True, text=True,
                          timeout=timeout, cwd=str(REPO_ROOT))


def check_result(*args):
    return run(CHECKER, args)


def output(r):
    return r.stdout + r.stderr


def md_table(text, heading):
    """First-column cells of the first table under a `## ` or `### ` heading starting with `heading`."""
    m = re.search(rf"^#+ {re.escape(heading)}.*?$(.*?)(?=^#+ |\Z)", text, flags=re.M | re.S)
    assert m, f"no section {heading!r}"
    cells = []
    for line in m.group(1).splitlines():
        if line.startswith("|"):
            cells.append([c.strip() for c in line.strip().strip("|").split("|")])
    assert len(cells) >= 3, f"no table under {heading!r}"
    return [row[0] for row in cells[2:]]
