"""Structure check of listening result files (Story 6.2; docs/listening-checklist.md, Result file).

Usage:
  python tools/check_listening_result.py FILE [FILE ...] [--recipe PATH --rate 44100|48000]

A result file is docs/listening-results/<stem>-<rate>.md, made from TEMPLATE.md
in that folder. It is whole when:

- its name is <stem>-<rate>.md, with rate 44100 or 48000;
- every field is there once, as a line `- <field>:` at the start of a line:
  recipe, rate, listener, date, equipment, coverage, verdict, proposed changes;
- every checklist item is there once, as a table row whose first cell is the
  item name;
- its recipe value is a recipe path whose stem is the one in the file name, its
  rate value is the rate in the file name, and both equal --recipe and --rate
  when given.

Answers and the other values are free text, so a blank file with only recipe
and rate filled in is whole. tools/golden_signoff.py runs the same check on
the file a sign-off draft links.

Exit 0 when every file is whole; 1 with one line per problem, naming the file
and the field or item; 2 on a usage error (no file, a file that does not
exist, --recipe without --rate or the reverse, another rate). Standard library
only.
"""

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from golden_check import RATES, stem_of  # noqa: E402

FIELDS = ("recipe", "rate", "listener", "date", "equipment", "coverage", "verdict", "proposed changes")
ITEMS = ("Clicks and seams", "Roughness of the gamma AM", "Comfort over the full length",
         "Carrier audibility on earbuds", "Loudness", "One ear louder", "Unevenness over time")
FILE_NAME = re.compile(rf"(.+)-({'|'.join(map(str, RATES))})\.md")


def field_values(text, field):
    return [v.strip() for v in re.findall(rf"^- {re.escape(field)}:(.*)$", text, flags=re.M)]


def first_cells(text):
    return [line.strip("|").split("|")[0].strip() for line in text.splitlines() if line.startswith("|")]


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
    problems = []
    name = FILE_NAME.fullmatch(path.name)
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
