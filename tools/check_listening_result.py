"""Structure check of listening result files (Story 6.2; docs/listening-checklist.md, Result file).

Usage:
  python tools/check_listening_result.py FILE [FILE ...] [--recipe PATH --rate 44100|48000]

A result file is docs/listening-results/<stem>-<rate>.md, made from TEMPLATE.md
in that folder. It is whole when:

- its name is <stem>-<rate>.md, with rate 44100 or 48000;
- every field is there once, as a line `- <field>:` at the start of a line:
  recipe, rate, wav sha256, listener, date, equipment, coverage, verdict, proposed changes;
- every checklist item is there once, as a table row whose first cell is the
  item name;
- its recipe value is a recipe path whose stem is the one in the file name, its
  rate value is the rate in the file name, and both equal --recipe and --rate
  when given.

Only structure is checked here: the answers and the other values are free
text, so a blank or half-filled file is whole at any point of a session.
tools/golden_signoff.py runs the same check on the file a sign-off draft
links, and then `completeness_problems` below (Story 6.7): every field filled
in, every item answered yes or no, a note on every yes, a coverage it can
read, and the verdict approve.

Exit 0 when every file is whole; 1 with one line per problem, naming the file
and the field or item; 2 on a usage error (no file, a file that does not
exist, --recipe without --rate or the reverse, another rate). Standard library
only.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from golden_check import HEX64, RATES, coverage_problems, stem_of, valid_date  # noqa: E402

FIELDS = ("recipe", "rate", "wav sha256", "listener", "date", "equipment", "coverage", "verdict", "proposed changes")
ITEMS = ("Clicks and seams", "Roughness of the gamma AM", "Comfort over the full length",
         "Carrier audibility on earbuds", "Loudness", "One ear louder", "Unevenness over time")
APPROVE = "approve"
ANSWERS = ("yes", "no")
FILE_NAME = re.compile(rf"(.+)-({'|'.join(map(str, RATES))})\.md")


def field_values(text, field):
    return [v.strip() for v in re.findall(rf"^- {re.escape(field)}:(.*)$", text, flags=re.M)]


def table_rows(text):
    """The cells of every table row; a note may hold an escaped pipe."""
    return [[c.strip() for c in re.split(r"(?<!\\)\|", line.strip()[1:])]
            for line in text.splitlines() if line.startswith("|")]


def first_cells(text):
    return [cells[0] for cells in table_rows(text)]


def word(text):
    """A listener's word as it is compared: case and outer spaces do not count."""
    return text.strip().lower()


def answer_rows(text):
    """{item: cells after the name} of the item rows."""
    rows = {}
    for name, *rest in table_rows(text):
        if name in ITEMS:
            rows[name] = rest[:-1] if rest and not rest[-1] else rest
    return rows


def values_of(text):
    """({field: value}, {item: cells}) of a whole result file."""
    return {f: field_values(text, f)[0] for f in FIELDS}, answer_rows(text)


def cell(cells, index):
    return cells[index] if index < len(cells) else ""


def answer_of(cells):
    """`yes` or `no`, or None when the item is not answered."""
    found = word(cell(cells, 0))
    return found if found in ANSWERS else None


def parse_coverage(text):
    """`full`, or the heard ranges as a list; None when it is neither."""
    if word(text) == "full":
        return "full"
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return None
    # The lower rate takes ranges, so this is the form check alone.
    return value if isinstance(value, list) and not coverage_problems(value, min(RATES)) else None


def completeness_problems(values, answers, rate):
    """What a whole result file still needs before a sign-off (Story 6.7)."""
    problems = [f"field {f} is empty" for f, v in values.items() if not v]
    for item in ITEMS:
        cells = answers[item]
        if len(cells) > 3:
            problems.append(f"item {item} has more than an answer, a note, and a time (write a | in a note as \\|)")
        elif answer_of(cells) is None:
            problems.append(f"item {item} is not answered yes or no, found {cell(cells, 0)!r}")
        elif answer_of(cells) == "yes" and not cell(cells, 1):
            problems.append(f"item {item} is yes without a note that says why it is acceptable")
    if values["wav sha256"] and not HEX64.fullmatch(values["wav sha256"]):
        problems.append(f"field wav sha256 is not 64 lowercase hex digits, found {values['wav sha256']!r}")
    if values["date"] and not valid_date(values["date"]):
        problems.append(f"field date is not a date YYYY-MM-DD that exists, found {values['date']!r}")
    if values["coverage"]:
        coverage = parse_coverage(values["coverage"])
        if coverage is None:
            problems.append("field coverage is neither full nor a JSON list of heard ranges such as "
                            f"[[0, 10], [290, 310]], found {values['coverage']!r}")
        else:
            problems += [f"field {p}" for p in coverage_problems(coverage, rate)]
    if values["verdict"] and word(values["verdict"]) != APPROVE:
        problems.append(f"field verdict is {values['verdict']!r}, not {APPROVE}")
    return problems


def count_problem(what, count):
    if count == 0:
        return [f"{what} is missing"]
    if count > 1:
        return [f"{what} is there more than once ({count} times)"]
    return []


def result_problems(path, recipe=None, rate=None):
    """Structure problems of one result file; recipe and rate, when given, must match."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        return [f"cannot read: {exc}"]
    return text_problems(text, path.name, recipe, rate)


def text_problems(text, file_name, recipe=None, rate=None):
    problems = []
    name = FILE_NAME.fullmatch(file_name)
    if not name:
        problems.append("the file name is not <stem>-<rate>.md with rate " + " or ".join(map(str, RATES)))
    values = {f: field_values(text, f) for f in FIELDS}
    for field, found in values.items():
        problems += count_problem(f"field {field}", len(found))
    cells = first_cells(text)
    for item in ITEMS:
        problems += count_problem(f"item {item}", cells.count(item))
    if len(values["recipe"]) == 1:
        found = values["recipe"][0]
        if not found.endswith(".json"):
            problems.append(f"field recipe must be a recipe path ending in .json, found {found!r}")
        elif name and stem_of(found) != name[1]:
            problems.append(f"field recipe {found!r} does not match the file name stem {name[1]!r}")
        if recipe is not None and found != recipe:
            problems.append(f"field recipe {found!r} is not the recipe {recipe!r}")
    if len(values["rate"]) == 1:
        found = values["rate"][0]
        if found not in map(str, RATES):
            problems.append(f"field rate must be {' or '.join(map(str, RATES))}, found {found!r}")
        elif name and found != name[2]:
            problems.append(f"field rate {found} does not match the file name rate {name[2]}")
        if rate is not None and found != str(rate):
            problems.append(f"field rate {found!r} is not the rate {rate}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check the structure of listening result files (Story 6.2).")
    parser.add_argument("files", nargs="+", type=Path, metavar="FILE")
    parser.add_argument("--recipe", help="the recipe heard, relative to the repo root")
    parser.add_argument("--rate", type=int, choices=RATES)
    args = parser.parse_args(argv)
    if (args.recipe is None) != (args.rate is None):
        parser.error("--recipe and --rate go together")
    for path in args.files:
        if not path.is_file():
            parser.error(f"no such file: {path}")
    recipe = args.recipe.replace("\\", "/") if args.recipe is not None else None
    failed = False
    for path in args.files:
        for problem in result_problems(path, recipe, args.rate):
            failed = True
            print(f"{path}: {problem}")
    if failed:
        return 1
    print(f"check_listening_result: {len(args.files)} file(s) whole")
    return 0


if __name__ == "__main__":
    sys.exit(main())
