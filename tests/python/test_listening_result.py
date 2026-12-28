"""The Story 6.2 result file, its template, and the structure-only checker
(SPEC-6-2 CAP-4; companion `listening-checklist.md`, Result file).

The structure is pinned in listening_common: field lines `- <field>:` for
recipe, rate, listener, date, equipment, coverage, verdict, proposed
changes, and `wav sha256` (Story 6.7), and one answers table row per
checklist item. The test reads the
companion's Result file table and checks its fields are FIELDS plus
`answers`.

Contract with `docs/listening-results/TEMPLATE.md`: every field line once,
every item row once, a table header with Answer, Note, and Time; with only
recipe and rate filled in and saved as `<stem>-<rate>.md` it passes the
checker; its coverage example is a JSON list of ranges and it asks whether
RX was used (Story 6.7); it passes the wording check (no listed term, no em
dash).

Contract with `tools/check_listening_result.py FILE [FILE ...] [--recipe
PATH --rate 44100|48000]` (standard library only):

- exit 0 when every file is whole: each field line once, each item row
  once, the file named `<stem>-<rate>.md` with rate 44100 or 48000, its
  recipe value's stem and its rate value equal to that name, and equal to
  `--recipe` and `--rate` when given. `--recipe` is compared as the whole
  path, folder included, and may be given with Windows backslashes. Answers
  and other values are free text, so a blank file passes.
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

Stored links: the `listening_result` of every record in `golden/records/`
names a file that exists and is tracked by git. The golden check reads the
link's form only and sign-off accepts an untracked file, so this is what
fails when a linked file was never committed or was deleted later. There
may be no record yet, so the rule is proved on doctored temp git repos: a
tracked file passes; a missing file, an untracked file, a file deleted but
still in the index, and a record without the link each fail.
"""

import json
import os
import re
import subprocess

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


def json_ranges(text):
    """Every `[[a, b], ...]` in a text that parses as a list of ranges."""
    return [m.group(0) for m in re.finditer(r"\[\[[\d., \[\]]+\]\]", text)
            if all(len(x) == 2 and x[0] < x[1] for x in json.loads(m.group(0)))]


@pytest.mark.parametrize("path", [lc.TEMPLATE, lc.CHECKLIST, lc.COMPANION], ids=lambda p: p.name)
def test_the_coverage_example_is_json_ranges(path):
    # The sign-off tool parses the field, so the example must be the form it reads.
    assert json_ranges(path.read_text(encoding="utf-8")), path


def test_template_asks_whether_rx_was_used():
    # RX is needed only for a suspected click, and the equipment field says so (Story 6.7).
    assert re.search(r"\bRX\b", lc.template_text())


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


# ------------------------------------------------------------ stored record links


def git(root, *args):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8",
                       timeout=60, env=env)
    assert r.returncode == 0, (args, r.stdout, r.stderr)
    return r.stdout


def stored_link_problems(root):
    """One line per golden/records/*.json under root whose listening_result is
    absent, names no file, or names a file git does not track."""
    records = sorted((root / "golden" / "records").glob("*.json"))
    if not records:
        return []
    tracked = set(git(root, "ls-files", "-z").split("\0"))
    p = []
    for path in records:
        link = json.loads(path.read_text(encoding="utf-8")).get("listening_result")
        if not isinstance(link, str) or not link:
            p.append(f"{path.name}: no listening_result")
        elif not (root / link).is_file():
            p.append(f"{path.name}: {link} does not exist")
        elif link not in tracked:
            p.append(f"{path.name}: {link} is not tracked by git")
    return p


def linked_repo(root, link=True):
    """A temp git repo with one record at each rate, each linked to a tracked result file."""
    git(root, "init", "-q")
    records = root / "golden" / "records"
    records.mkdir(parents=True)
    for rate in lc.RATES:
        lc.write_result(root, RECIPE, rate)
        data = {"recipe": RECIPE, "rate": rate, "listening_result": lc.result_rel(RECIPE, rate)}
        if not link:
            del data["listening_result"]
        (records / f"{STEM}-{rate}.json").write_text(json.dumps(data), encoding="utf-8")
    git(root, "add", "-A")
    return root


def test_every_stored_record_links_a_tracked_result_file():
    assert not stored_link_problems(lc.REPO_ROOT), stored_link_problems(lc.REPO_ROOT)


def test_stored_links_to_tracked_files_pass(tmp_path):
    assert stored_link_problems(linked_repo(tmp_path)) == []


def test_stored_link_to_a_missing_file_fails(tmp_path):
    root = linked_repo(tmp_path)
    git(root, "rm", "-q", "-f", "--", lc.result_rel(RECIPE, 48000))
    problems = stored_link_problems(root)
    assert len(problems) == 1 and f"{STEM}-48000.json" in problems[0] and "does not exist" in problems[0], problems


def test_stored_link_to_a_deleted_file_still_in_the_index_fails(tmp_path):
    root = linked_repo(tmp_path)
    (root / lc.result_rel(RECIPE, 44100)).unlink()
    problems = stored_link_problems(root)
    assert len(problems) == 1 and f"{STEM}-44100.json" in problems[0] and "does not exist" in problems[0], problems


def test_stored_link_to_an_untracked_file_fails(tmp_path):
    root = linked_repo(tmp_path)
    git(root, "rm", "-q", "--cached", "--", lc.result_rel(RECIPE, 48000))
    assert (root / lc.result_rel(RECIPE, 48000)).is_file()
    problems = stored_link_problems(root)
    assert len(problems) == 1 and f"{STEM}-48000.json" in problems[0] and "not tracked" in problems[0], problems


def test_stored_record_without_a_link_fails(tmp_path):
    problems = stored_link_problems(linked_repo(tmp_path, link=False))
    assert len(problems) == len(lc.RATES) and all("no listening_result" in p for p in problems), problems


# ------------------------------------------------------------ checker: whole files


@pytest.mark.parametrize("rate", lc.RATES)
def test_checker_passes_a_whole_file(tmp_path, rate):
    passes(lc.check_result(write(tmp_path, lc.result_text(RECIPE, rate), rate=rate)))


def test_checker_accepts_a_given_recipe_with_backslashes(tmp_path):
    path = write(tmp_path, lc.result_text(RECIPE, 48000))
    passes(lc.check_result(path, "--recipe", RECIPE.replace("/", "\\"), "--rate", 48000))


def test_checker_passes_filled_answers(tmp_path):
    text = lc.result_text(RECIPE, 48000, answers={"Loudness": ("no", "level steady")})
    assert "| Loudness | no | level steady | |" in text
    passes(lc.check_result(write(tmp_path, text)))


@pytest.mark.parametrize("change", [{"blank": True}, {"answers": {"Loudness": ""}}, {"values": {"verdict": ""}},
                                    {"values": {"coverage": "[[0, 1200]]"}}, {"values": {"verdict": "REJECT"}},
                                    {"answers": {"Loudness": "yes"}}],
                         ids=["blank", "one-item", "no-verdict", "partly-heard", "reject", "yes-without-a-note"])
def test_checker_passes_a_half_filled_file(tmp_path, change):
    # Structure only, so a file passes at any point of a session; completeness is the sign-off tool's (Story 6.7).
    passes(lc.check_result(write(tmp_path, lc.result_text(RECIPE, 48000, **change))))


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


def test_checker_fails_against_the_same_stem_in_another_folder(tmp_path):
    elsewhere = f"recipes/{STEM}.json"
    assert elsewhere != RECIPE
    path = write(tmp_path, lc.result_text(elsewhere, 48000))
    passes(lc.check_result(path))   # whole on its own, so only the folder can fail it
    fails(lc.check_result(path, "--recipe", RECIPE, "--rate", 48000), path, "recipe", elsewhere)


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
    assert re.search(r"^\| `listening_result_sha256` \|", body, re.M), "no listening_result_sha256 row (Story 6.7)"
    assert "docs/listening-results/<stem>-<rate>.md" in body
    signoff = re.search(r"\*\*Sign-off tool\.\*\*(.*?)(?=\n\*\*|\Z)", body, flags=re.S)
    assert signoff and "listening_result" in signoff.group(1), "the Sign-off tool paragraph does not name listening_result"


def test_a_row_that_starts_with_two_pipes_is_a_missing_item(tmp_path):
    # Its first cell is empty, so the reader of the answers would not find it either.
    text = lc.result_text("recipes/focus.json", 48000).replace("| Loudness", "|| Loudness")
    path = lc.write_result(tmp_path, "recipes/focus.json", 48000, text=text)
    r = lc.check_result(path)
    assert r.returncode == 1 and "item Loudness is missing" in lc.output(r), lc.output(r)
