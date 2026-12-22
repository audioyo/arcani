"""The Story 6.2 result file, its template, and the structure-only checker
(SPEC-6-2 CAP-4; companion `listening-checklist.md`, Result file).

The structure is pinned in listening_common: field lines `- <field>:` for
recipe, rate, listener, date, equipment, coverage, verdict, proposed
changes, and one answers table row per checklist item. The test reads the
companion's Result file table and checks its fields are FIELDS plus
`answers`.

Contract with `docs/listening-results/TEMPLATE.md`: every field line once,
every item row once, a table header with Answer, Note, and Time; with only
recipe and rate filled in and saved as `<stem>-<rate>.md` it passes the
checker; it passes the wording check (no listed term, no em dash).

Contract with `tools/check_listening_result.py FILE [FILE ...] [--recipe
PATH --rate 44100|48000]` (standard library only):

- exit 0 when every file is whole: each field line once, each item row
  once, the file named `<stem>-<rate>.md` with rate 44100 or 48000, its
  recipe value's stem and its rate value equal to that name, and equal to
  `--recipe` and `--rate` when given. Answers and other values are free
  text, so a blank file passes.
- exit 1 with one line per problem naming the file and the field or item:
  a missing field or item (says `missing`), a field or item there more than
  once, a recipe or rate mismatch (names `recipe` or `rate`), a file name
  that is not `<stem>-<rate>.md`. Other files given in the same run that
  are whole are not named.
- exit 2 on a usage error: no file, a file that does not exist (named),
  `--recipe` without `--rate` or the reverse, a rate other than 44100 or
  48000.

Repo layout: result files live only in `docs/listening-results/` (never
under `golden/`); every `.md` file there other than `TEMPLATE.md` is a
result file that passes the checker. Must-fails are doctored in temp files.
"""

import re

import pytest

import listening_common as lc

RECIPE = "recipes/fixtures/valid/stub-chain-1s-beat-6.json"
OTHER = "recipes/fixtures/valid/stub-chain-1s-beat-0.json"
STEM = lc.stem_of(RECIPE)
DOUBLED = ("more than once", "twice", "repeated", "doubled", "duplicate")


def write(tmp_path, text, name=None, rate=48000):
    path = tmp_path / (name or f"{STEM}-{rate}.md")
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def passes(r):
    assert r.returncode == 0, lc.output(r)


def fails(r, path, *needles):
    assert r.returncode == 1, lc.output(r)
    out = lc.output(r)
    named = [line for line in out.splitlines() if path.name in line]
    assert named, out
    for n in needles:
        assert any(n.lower() in line.lower() for line in named), (n, out)
    return named


# ------------------------------------------------------------ the spec the tests read


def test_companion_result_fields_are_the_pinned_fields():
    text = lc.COMPANION.read_text(encoding="utf-8")
    names = []
    for cell in lc.md_table(text, "Result file"):
        names += [n.strip() for n in cell.split(",")]
    assert sorted(names) == sorted(lc.FIELDS + ("answers",)), names


def test_harness_result_text_has_every_field_and_item_once():
    text = lc.result_text(RECIPE, 48000)
    for f in lc.FIELDS:
        assert len(lc.field_lines(text, f)) == 1, f
    for item in lc.ITEMS:
        assert len(lc.item_rows(text, item)) == 1, item


# ------------------------------------------------------------ template


def test_template_has_every_field_once():
    text = lc.template_text()
    counts = {f: len(lc.field_lines(text, f)) for f in lc.FIELDS}
    assert all(n == 1 for n in counts.values()), counts


def test_template_has_every_item_row_once():
    text = lc.template_text()
    counts = {item: len(lc.item_rows(text, item)) for item in lc.ITEMS}
    assert all(n == 1 for n in counts.values()), counts


def test_template_answers_table_has_answer_note_and_time():
    headers = [line for line in lc.template_text().splitlines()
               if line.startswith("|") and all(w in line.lower() for w in ("answer", "note", "time"))]
    assert headers, "no answers table header with Answer, Note, and Time"


@pytest.mark.parametrize("rate", lc.RATES)
def test_blank_file_from_the_template_passes(tmp_path, rate):
    path = write(tmp_path, lc.from_template(RECIPE, rate), rate=rate)
    passes(lc.check_result(path))
    passes(lc.check_result(path, "--recipe", RECIPE, "--rate", rate))


def test_template_has_no_em_dash():
    assert chr(0x2014) not in lc.template_text()


def test_result_files_live_only_in_the_results_folder():
    assert lc.RESULTS_DIR.is_dir(), f"missing {lc.RESULTS_DIR}"
    golden_md = sorted(p.relative_to(lc.REPO_ROOT).as_posix() for p in (lc.REPO_ROOT / "golden").rglob("*.md"))
    assert golden_md == ["golden/README.md"], golden_md


def test_every_stored_result_file_passes_the_checker():
    files = [p for p in sorted(lc.RESULTS_DIR.glob("*.md")) if p.name != "TEMPLATE.md"]
    if files:
        passes(lc.check_result(*files))


# ------------------------------------------------------------ checker: whole files


@pytest.mark.parametrize("rate", lc.RATES)
def test_checker_passes_a_whole_file(tmp_path, rate):
    passes(lc.check_result(write(tmp_path, lc.result_text(RECIPE, rate), rate=rate)))


def test_checker_passes_filled_answers(tmp_path):
    text = lc.result_text(RECIPE, 48000, values={"listener": "Audio", "date": "2026-12-22",
                                                 "equipment": "headphones, earbuds, Reaper",
                                                 "coverage": "full", "verdict": "approve",
                                                 "proposed changes": "nothing needs changing"})
    text = text.replace("| Loudness | | | |", "| Loudness | no | level steady | 12:30 |")
    passes(lc.check_result(write(tmp_path, text)))


def test_checker_passes_several_whole_files(tmp_path):
    a = write(tmp_path, lc.result_text(RECIPE, 48000), rate=48000)
    b = write(tmp_path, lc.result_text(RECIPE, 44100), rate=44100)
    passes(lc.check_result(a, b))


# ------------------------------------------------------------ checker: must-fails


@pytest.mark.parametrize("field", lc.FIELDS)
def test_checker_fails_a_missing_field(tmp_path, field):
    path = write(tmp_path, lc.result_text(RECIPE, 48000, drop_field=field))
    fails(lc.check_result(path), path, field, "missing")


@pytest.mark.parametrize("field", lc.FIELDS)
def test_checker_fails_a_doubled_field(tmp_path, field):
    path = write(tmp_path, lc.result_text(RECIPE, 48000, double_field=field))
    named = fails(lc.check_result(path), path, field)
    assert any(any(w in line.lower() for w in DOUBLED) for line in named), named


@pytest.mark.parametrize("item", lc.ITEMS)
def test_checker_fails_a_missing_item(tmp_path, item):
    path = write(tmp_path, lc.result_text(RECIPE, 48000, drop_item=item))
    fails(lc.check_result(path), path, item, "missing")


@pytest.mark.parametrize("item", lc.ITEMS)
def test_checker_fails_a_doubled_item(tmp_path, item):
    path = write(tmp_path, lc.result_text(RECIPE, 48000, double_item=item))
    named = fails(lc.check_result(path), path, item)
    assert any(any(w in line.lower() for w in DOUBLED) for line in named), named


def test_checker_fails_an_indented_field_line(tmp_path):
    text = lc.result_text(RECIPE, 48000).replace("- equipment:", "  - equipment:")
    path = write(tmp_path, text)
    fails(lc.check_result(path), path, "equipment", "missing")


def test_checker_fails_a_recipe_not_matching_the_file_name(tmp_path):
    path = write(tmp_path, lc.result_text(OTHER, 48000), name=f"{STEM}-48000.md")
    fails(lc.check_result(path), path, "recipe")


def test_checker_fails_an_empty_recipe(tmp_path):
    path = write(tmp_path, lc.result_text("", 48000).replace("- recipe: ", "- recipe:"))
    fails(lc.check_result(path), path, "recipe")


def test_checker_fails_a_rate_not_matching_the_file_name(tmp_path):
    path = write(tmp_path, lc.result_text(RECIPE, 44100), name=f"{STEM}-48000.md")
    fails(lc.check_result(path), path, "rate")


def test_checker_fails_against_another_given_recipe(tmp_path):
    path = write(tmp_path, lc.result_text(RECIPE, 48000))
    fails(lc.check_result(path, "--recipe", OTHER, "--rate", 48000), path, "recipe")


def test_checker_fails_against_another_given_rate(tmp_path):
    path = write(tmp_path, lc.result_text(RECIPE, 48000))
    fails(lc.check_result(path, "--recipe", RECIPE, "--rate", 44100), path, "rate")


@pytest.mark.parametrize("name", ["result.md", "TEMPLATE.md", f"{STEM}-22050.md", f"{STEM}-48000.txt", f"{STEM}.md"])
def test_checker_fails_a_file_not_named_stem_rate(tmp_path, name):
    path = write(tmp_path, lc.result_text(RECIPE, 48000), name=name)
    fails(lc.check_result(path), path)


def test_checker_names_only_the_bad_file(tmp_path):
    good = write(tmp_path, lc.result_text(RECIPE, 44100), rate=44100)
    bad = write(tmp_path, lc.result_text(RECIPE, 48000, drop_item="Loudness"), rate=48000)
    r = lc.check_result(good, bad)
    fails(r, bad, "Loudness")
    assert not [line for line in lc.output(r).splitlines() if good.name in line], lc.output(r)


def test_checker_reports_every_problem_of_a_file(tmp_path):
    text = lc.result_text(RECIPE, 48000, drop_field="verdict", drop_item="Loudness")
    path = write(tmp_path, text)
    fails(lc.check_result(path), path, "verdict", "Loudness")


# ------------------------------------------------------------ checker: usage


def test_checker_without_a_file_is_a_usage_error():
    r = lc.check_result()
    assert r.returncode == 2, lc.output(r)


def test_checker_with_a_missing_file_is_a_usage_error(tmp_path):
    r = lc.check_result(tmp_path / f"{STEM}-48000.md")
    assert r.returncode == 2, lc.output(r)
    assert f"{STEM}-48000.md" in lc.output(r)


@pytest.mark.parametrize("args", [("--recipe", RECIPE), ("--rate", "48000"), ("--recipe", RECIPE, "--rate", "22050")],
                         ids=["recipe-only", "rate-only", "rate-22050"])
def test_checker_option_misuse_is_a_usage_error(tmp_path, args):
    path = write(tmp_path, lc.result_text(RECIPE, 48000))
    r = lc.check_result(path, *args)
    assert r.returncode == 2, lc.output(r)


def test_checker_is_standard_library_only():
    assert lc.CHECKER.is_file(), f"missing {lc.CHECKER} (Story 6.2, CAP-4)"
    text = lc.CHECKER.read_text(encoding="utf-8")
    for module in ("yaml", "numpy", "pytest", "requests"):
        assert not re.search(rf"^\s*(import|from) {module}\b", text, re.M), module


# ------------------------------------------------------------ signal spec (CAP-5)


def test_signal_spec_golden_records_names_the_listening_result_field():
    # docs/signal-spec.md, Golden records, is the golden tools' contract; its record
    # table and sign-off draft must carry the Story 6.2 field.
    text = lc.SIGNAL_SPEC.read_text(encoding="utf-8")
    m = re.search(r"^## Golden records$(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
    assert m, "no Golden records section"
    body = m.group(1)
    assert re.search(r"^\| `listening_result` \|", body, re.M), "no listening_result row in the record table"
    assert "docs/listening-results/<stem>-<rate>.md" in body
    signoff = re.search(r"\*\*Sign-off tool\.\*\*(.*?)(?=\n\*\*|\Z)", body, flags=re.S)
    assert signoff and "listening_result" in signoff.group(1), "the Sign-off tool paragraph does not name listening_result"
