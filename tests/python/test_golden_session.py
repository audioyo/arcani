"""The listening session commands of the sign-off tool (Story 6.7, Command
Contracts): `--new-result` and `--status`.

Contract with `tools/golden_signoff.py --new-result --recipe R --rate N
--heard WAV [--repo-root DIR]`:

- Writes `docs/listening-results/<stem>-<rate>.md` under the repo root: the
  template with recipe (`/` separators), rate, and `wav sha256`, the hash of
  the heard WAV, filled in and nothing else. A committed, unchanged file is
  replaced (every new listen starts from a fresh copy).
- Refuses, exit 1, naming the file and leaving its bytes alone, when the file
  has uncommitted content: modified, staged, or untracked. Refuses, exit 1,
  when the WAV cannot be read. Writes nothing under `golden/`.
- Refuses, exit 1, when the WAV is not named `<stem>-<rate>.wav` for the
  recipe and rate given, naming both, and when the recipe is outside the
  repo. The recipe is written repo-relative, with `/` and its true case,
  however it was given.
- `--recipe`, `--rate`, and `--heard` are required: without one, exit 2. So
  they are for a sign-off (`--record`).

Contract with `tools/golden_signoff.py --status [--golden-dir DIR]
[--repo-root DIR]`:

- One line `<stem> <rate>: <state>` on stdout for each rate of each golden
  manifest entry with a recipe, then its indented lines, each starting with
  `heard`, `remaining`, or `unanswered` (a longer list may go on in lines
  indented further). It needs no renderer, writes nothing, and exits 0.
- The current bytes are `build/<stem>-<rate>.wav` under the repo root; when
  absent, the state line adds "current render not found".
- States, first match wins: `unreadable` (the block names the problem),
  `needs a new listen` (the current WAV's hash is not the notes' or the
  record's), `notes changed` (the record holds another hash of the result
  file), `signed`, `rejected`, `ready to sign` (would pass every result file
  check), `heard, answers missing`, `partly heard`, `not started`.
- Ranges read `A to B` in seconds. `heard` ends `of <length> s`. At 48 kHz
  what remains is the rest of the render; at 44.1 kHz it is every
  transition-list window that the merged heard ranges do not cover. No heard
  entry is listed as remaining and no unheard one as heard. `unanswered`
  names every item without a yes or no.

Every case runs in a temp git repo with the real recipes and manifest, and
small WAVs in place of the renders. No test needs a build. The git tests skip
without git.
"""

import json
import os
import re
import shutil
import subprocess
import sys

import pytest

import golden_common as g
import listening_common as lc

GIT = shutil.which("git")
FOCUS = "recipes/focus.json"
RESULT48 = g.result_rel(FOCUS, 48000)
RESULT44 = g.result_rel(FOCUS, 44100)
STEMS = ("focus", "learn", "relax", "sleep")
# The transition-list windows of Focus (length 2700 s), each once.
WINDOWS = [[0, 10], [290, 310], [890, 910], [1490, 1510], [2090, 2110], [2390, 2410], [2690, 2700]]

pytestmark = pytest.mark.skipif(GIT is None, reason="git is not on PATH")


def git(repo, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "Arcani test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
           "GIT_COMMITTER_NAME": "Arcani test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}
    r = subprocess.run([GIT, *args], cwd=repo, capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout


def commit(repo):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", "step")


def wav(repo, stem, rate, salt=0):
    """The current render of a starter, stood in for by a small WAV. Returns (path, hash)."""
    path = repo / "build" / f"{stem}-{rate}.wav"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(g.wav_bytes([x + salt + len(stem) for x in g.base_samples()], rate=rate))
    return path, g.sha256_file(path)


@pytest.fixture
def repo(tmp_path):
    """The four starters pending, their eight renders in build/, the template, and no result file."""
    root = tmp_path / "repo"
    (root / "docs" / "listening-results").mkdir(parents=True)
    (root / "recipes").mkdir()
    (root / "golden").mkdir()
    for stem in STEMS:
        shutil.copyfile(g.REPO_ROOT / "recipes" / f"{stem}.json", root / "recipes" / f"{stem}.json")
        for rate in g.RATES:
            wav(root, stem, rate)
    g.write_json(root / "golden" / "manifest.json", {"source": "temp repo", "entries": [
        {"name": s, "status": "pending", "story": f"6-{i}-{s}-starter", "recipe": f"recipes/{s}.json",
         "rates": [44100, 48000], "mode": "final"} for i, s in enumerate(STEMS, start=3)]})
    shutil.copyfile(lc.TEMPLATE, root / lc.RESULTS_REL / "TEMPLATE.md")
    (root / ".gitignore").write_text("build/\n", encoding="utf-8")
    git(root, "init", "-q")
    git(root, "config", "core.autocrlf", "false")
    commit(root)
    return root


# ------------------------------------------------------------ --new-result


def new_result(repo, rate=48000, recipe=FOCUS, heard=None, drop=None):
    options = {"--recipe": recipe, "--rate": rate, "--heard": heard or repo / "build" / f"focus-{rate}.wav"}
    options.pop(drop, None)
    return g.signoff(["--new-result", "--repo-root", repo, *[x for kv in options.items() for x in kv]], cwd=repo)


def golden_untouched(repo):
    assert [p.name for p in (repo / "golden").rglob("*")] == ["manifest.json"]


@pytest.mark.parametrize("rate", g.RATES)
def test_new_result_fills_in_recipe_rate_and_hash_only(repo, rate):
    r = new_result(repo, rate)
    assert r.returncode == 0, g.output(r)
    path = repo / g.result_rel(FOCUS, rate)
    sha = g.sha256_file(repo / "build" / f"focus-{rate}.wav")
    assert path.read_bytes().replace(b"\r\n", b"\n").decode("utf-8") == lc.from_template(FOCUS, rate, sha)
    whole = lc.check_result(path, "--recipe", FOCUS, "--rate", rate)
    assert whole.returncode == 0, lc.output(whole)
    golden_untouched(repo)


def test_new_result_accepts_a_recipe_with_backslashes(repo):
    r = new_result(repo, recipe=FOCUS.replace("/", "\\"))
    assert r.returncode == 0, g.output(r)
    assert lc.field_lines((repo / RESULT48).read_text(encoding="utf-8"), "recipe") == [f" {FOCUS}"]


def test_new_result_replaces_a_committed_file(repo):
    lc.write_result(repo, FOCUS, 48000)
    commit(repo)
    r = new_result(repo)
    assert r.returncode == 0, g.output(r)
    text = (repo / RESULT48).read_text(encoding="utf-8")
    assert text == lc.from_template(FOCUS, 48000, g.sha256_file(repo / "build" / "focus-48000.wav"))


@pytest.mark.parametrize("state", ["untracked", "staged", "modified", "modified and staged"])
def test_new_result_never_overwrites_uncommitted_notes(repo, state):
    if state.startswith("modified"):
        lc.write_result(repo, FOCUS, 48000)
        commit(repo)
    notes = lc.result_text(FOCUS, 48000, blank=True, answers={"Loudness": ("no", "my only copy")})
    path = lc.write_result(repo, FOCUS, 48000, text=notes)
    if state.endswith("staged"):
        git(repo, "add", "-A")
    before = path.read_bytes()
    r = new_result(repo)
    assert r.returncode == 1 and "Traceback" not in g.output(r), g.output(r)
    assert "focus-48000.md" in g.output(r), g.output(r)
    assert path.read_bytes() == before
    # Uncommitted notes of the other rate are no reason to refuse.
    assert new_result(repo, 44100).returncode == 0


def test_new_result_refuses_a_wav_that_cannot_be_read(repo):
    r = new_result(repo, heard=repo / "no-such" / "focus-48000.wav")
    assert r.returncode == 1 and "Traceback" not in g.output(r), g.output(r)
    assert "cannot read" in g.output(r) and "no-such" in g.output(r), g.output(r)
    assert not (repo / RESULT48).exists()


@pytest.mark.parametrize("name", ["sleep-48000.wav", "focus-44100.wav", "take-1.wav"])
def test_new_result_refuses_another_renders_wav(repo, name):
    path = repo / "build" / name
    if not path.exists():
        shutil.copyfile(repo / "build" / "focus-48000.wav", path)
    r = new_result(repo, heard=path)
    assert r.returncode == 1 and "Traceback" not in g.output(r), g.output(r)
    assert name in g.output(r) and "focus-48000.wav" in g.output(r), g.output(r)
    assert not (repo / RESULT48).exists()


SPELLINGS = {
    "dot": lambda repo: f"./{FOCUS}",
    "up-and-back": lambda repo: "docs/../recipes/focus.json",
    "absolute": lambda repo: str(repo / "recipes" / "focus.json"),
    "case": lambda repo: "Recipes/FOCUS.JSON",
}


@pytest.mark.parametrize("how", list(SPELLINGS))
def test_new_result_writes_the_recipe_path_of_the_repo(repo, how):
    if how == "case" and sys.platform != "win32":
        # The tool runs on the Windows dev PC only; path resolution gives the true case there, not on macOS or Linux.
        pytest.skip("only Windows resolves a path to its true letter case")
    r = new_result(repo, recipe=SPELLINGS[how](repo))
    assert r.returncode == 0, g.output(r)
    assert [p.name for p in (repo / lc.RESULTS_REL).iterdir() if p.name != "TEMPLATE.md"] == ["focus-48000.md"]
    assert lc.field_lines((repo / RESULT48).read_text(encoding="utf-8"), "recipe") == [f" {FOCUS}"]


@pytest.mark.parametrize("absolute", [True, False])
def test_new_result_refuses_a_recipe_outside_the_repo(repo, absolute):
    outside = repo.parent / "focus.json"
    shutil.copyfile(repo / FOCUS, outside)
    r = new_result(repo, recipe=outside if absolute else "../focus.json")
    assert r.returncode == 1 and "Traceback" not in g.output(r), g.output(r)
    assert "outside" in g.output(r), g.output(r)
    assert not (repo / RESULT48).exists()


def test_new_result_refuses_an_unknown_recipe(repo):
    r = new_result(repo, recipe="recipes/no-such.json")
    assert r.returncode == 1 and "Traceback" not in g.output(r), g.output(r)
    assert "recipes/no-such.json" in g.output(r), g.output(r)


def test_new_result_with_a_draft_is_a_usage_error(repo):
    r = g.signoff(["--new-result", "--recipe", FOCUS, "--rate", 48000, "--heard", repo / "build" / "focus-48000.wav",
                   "--record", "draft.json", "--repo-root", repo], cwd=repo)
    assert r.returncode == 2 and "--record" in g.output(r), g.output(r)
    assert not (repo / RESULT48).exists()


def test_new_result_never_overwrites_git_ignored_notes(repo):
    (repo / ".gitignore").write_text("build/\ndocs/listening-results/focus-*.md\n", encoding="utf-8")
    commit(repo)
    path = lc.write_result(repo, FOCUS, 48000)
    before = path.read_bytes()
    assert git(repo, "status", "--porcelain") == ""
    r = new_result(repo)
    assert r.returncode == 1 and "focus-48000.md" in g.output(r), g.output(r)
    assert path.read_bytes() == before


@pytest.mark.parametrize("var", ["CI", "GITHUB_ACTIONS"])
def test_new_result_is_refused_under_ci_and_status_is_not(repo, var):
    env = g.clean_env(**{var: "true"})
    r = g.signoff(["--new-result", "--recipe", FOCUS, "--rate", 48000, "--heard", repo / "build" / "focus-48000.wav",
                   "--repo-root", repo], cwd=repo, env=env)
    assert r.returncode == 1 and var in g.output(r), g.output(r)
    assert not (repo / RESULT48).exists()
    r = g.signoff(["--status", "--repo-root", repo], cwd=repo, env=env)
    assert r.returncode == 0 and len(parse_status(r.stdout)) == 8, g.output(r)


@pytest.mark.parametrize("extra", [["--new-result", "--recipe", FOCUS, "--rate", "48000", "--heard", "x.wav"],
                                   ["--recipe", FOCUS], ["--record", "draft.json"]],
                         ids=["new-result", "recipe", "record"])
def test_status_with_another_modes_option_is_a_usage_error(repo, extra):
    r = g.signoff(["--status", *extra, "--repo-root", repo], cwd=repo)
    assert r.returncode == 2 and "--status" in g.output(r), g.output(r)
    assert not (repo / RESULT48).exists()


@pytest.mark.parametrize("option", ["--recipe", "--rate", "--heard"])
def test_new_result_and_signoff_without_a_required_option_are_usage_errors(repo, option):
    r = new_result(repo, drop=option)
    assert r.returncode == 2 and option in g.output(r), g.output(r)
    assert "unrecognized arguments" not in g.output(r), g.output(r)
    assert not (repo / RESULT48).exists()
    options = {"--recipe": FOCUS, "--rate": 48000, "--heard": repo / "build" / "focus-48000.wav",
               "--record": repo / "draft.json", "--repo-root": repo}
    del options[option]
    r = g.signoff([x for kv in options.items() for x in kv], cwd=repo)
    assert r.returncode == 2 and option in g.output(r), g.output(r)
    golden_untouched(repo)


# ------------------------------------------------------------ --status


STATE = re.compile(r"^(\S+) (44100|48000): (" + "|".join(lc.STATES) + r")(?![\w])(.*)$")
RANGE = re.compile(r"(\d+(?:\.\d+)?) to (\d+(?:\.\d+)?)")


class Block:
    """One render's part of the status: its state, the rest of that line, and the indented text by keyword."""

    def __init__(self, state, rest):
        self.state, self.rest = state, rest
        self.parts = {"heard": "", "remaining": "", "unanswered": ""}
        self.text = rest

    def ranges(self, word):
        return [(float(a), float(b)) for a, b in RANGE.findall(self.parts[word])]


def parse_status(out):
    blocks, block, word = {}, None, None
    for line in out.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            m = STATE.match(line)
            assert m, f"not a status line: {line!r}"
            key = (m[1], int(m[2]))
            assert key not in blocks, f"{key} twice:\n{out}"
            block, word = Block(m[3], m[4]), None
            blocks[key] = block
            continue
        assert block is not None, out
        first = re.match(r"\s+(heard|remaining|unanswered)\b", line)
        word = first[1] if first else word
        if word:
            block.parts[word] += line + "\n"
        block.text += "\n" + line
    return blocks


def status(repo):
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts}
    r = g.signoff(["--status", "--golden-dir", repo / "golden", "--repo-root", repo], cwd=repo)
    assert r.returncode == 0, g.output(r)
    assert before == {p: p.read_bytes() for p in repo.rglob("*") if p.is_file() and ".git" not in p.parts}
    return parse_status(r.stdout)


def notes(repo, rate=48000, sha=None, stem="focus", **change):
    """A result file for the current render; the values given go over a complete file, or a blank one."""
    recipe = f"recipes/{stem}.json"
    current = repo / "build" / f"{stem}-{rate}.wav"
    values = {"wav sha256": sha or g.sha256_file(current), **change.pop("values", {})}
    if not change.get("blank") and rate == 44100:
        values.setdefault("coverage", json.dumps(WINDOWS))
    return lc.write_result(repo, recipe, rate, text=lc.result_text(recipe, rate, values=values, **change))


def record(repo, rate=48000, sha=None):
    """A record for the focus result file as it is now."""
    rec = g.record(FOCUS, rate, sha or g.sha256_file(repo / "build" / f"focus-{rate}.wav"),
                   coverage="full" if rate == 48000 else WINDOWS)
    rec["listening_result_sha256"] = g.lf_sha256(repo / g.result_rel(FOCUS, rate))
    g.write_json(repo / "golden" / "records" / f"focus-{rate}.json", rec)


def test_status_lists_eight_renders_not_started(repo):
    found = status(repo)
    assert set(found) == {(s, rate) for s in STEMS for rate in g.RATES}
    assert {b.state for b in found.values()} == {"not started"}
    assert not [b for b in found.values() if "current render not found" in b.rest]
    # A new, blank result file is not a start either.
    notes(repo, blank=True)
    b = status(repo)[("focus", 48000)]
    assert b.state == "not started" and b.ranges("heard") == [], b.text


def test_status_says_when_the_current_render_is_not_there(repo):
    (repo / "build" / "focus-48000.wav").unlink()
    (repo / "build" / "learn-44100.wav").unlink()
    lc.write_result(repo, FOCUS, 48000, text=lc.result_text(FOCUS, 48000, values={"coverage": "[[0, 1200]]"}))
    found = status(repo)
    missing = {k for k, b in found.items() if "current render not found" in b.rest}
    assert missing == {("focus", 48000), ("learn", 44100)}, missing
    assert found[("focus", 48000)].state == "partly heard" and found[("learn", 44100)].state == "not started"


def test_status_of_a_partly_heard_48k_render(repo):
    notes(repo, blank=True, values={"coverage": "[[0, 1200]]"}, answers={"Clicks and seams": "no", "Loudness": "No"})
    b = status(repo)[("focus", 48000)]
    assert b.state == "partly heard", b.text
    assert "0 to 1200 of 2700 s" in b.parts["heard"], b.text
    assert b.ranges("remaining") == [(1200, 2700)], b.text
    named = [i for i in lc.ITEMS if i in b.parts["unanswered"]]
    assert named == [i for i in lc.ITEMS if i not in ("Clicks and seams", "Loudness")], b.text


def test_status_merges_48k_ranges_and_lists_every_rest(repo):
    notes(repo, blank=True, values={"coverage": "[[600, 900], [0, 300], [300, 400], [2000, 2700]]"})
    b = status(repo)[("focus", 48000)]
    assert b.state == "partly heard" and b.ranges("remaining") == [(400, 600), (900, 2000)], b.text


def covered(ranges, a, b):
    """[a, b] lies inside the union of the ranges."""
    at = a
    for lo, hi in sorted(ranges):
        if lo <= at < hi:
            at = hi
    return at >= b


@pytest.mark.parametrize("coverage", [
    [[0, 10], [290, 310]],
    [[0, 5], [5, 10], [895, 910], [1490, 1510]],
    [[2690, 2700], [880, 1520]],
], ids=["two-heard", "adjoining-and-half", "out-of-order-and-wide"])
def test_status_at_44k_lists_exactly_the_unheard_entries_as_remaining(repo, coverage):
    notes(repo, 44100, blank=True, values={"coverage": json.dumps(coverage)})
    b = status(repo)[("focus", 44100)]
    assert b.state == "partly heard", b.text
    left = b.ranges("remaining")
    for lo, hi in WINDOWS:
        if covered(coverage, lo, hi):
            assert not [x for x in left if x[0] < hi and x[1] > lo], (lo, hi, b.text)
        else:
            gaps = [(p, q) for p, q in ((lo, (lo + hi) / 2), ((lo + hi) / 2, hi)) if not covered(coverage, p, q)]
            assert gaps and all([x for x in left if x[0] < q and x[1] > p] for p, q in gaps), (lo, hi, b.text)
    # Nothing unheard is listed as heard.
    for lo, hi in b.ranges("heard"):
        assert covered(coverage, lo, hi), (lo, hi, b.text)
    assert b.ranges("heard"), b.text


@pytest.mark.parametrize("rate", g.RATES)
def test_status_heard_with_answers_missing(repo, rate):
    notes(repo, rate, answers={"One ear louder": ""})
    b = status(repo)[("focus", rate)]
    assert b.state == "heard, answers missing", b.text
    assert b.ranges("remaining") == [], b.text
    assert [i for i in lc.ITEMS if i in b.parts["unanswered"]] == ["One ear louder"], b.text


@pytest.mark.parametrize("change, needle", [
    ({"values": {"equipment": ""}}, "field equipment"), ({"values": {"verdict": ""}}, "field verdict"),
    ({"answers": {"Loudness": "yes"}}, "item Loudness"),
], ids=["no-equipment", "no-verdict", "yes-without-a-note"])
def test_status_is_not_ready_to_sign_when_sign_off_would_refuse(repo, change, needle):
    notes(repo, **change)
    b = status(repo)[("focus", 48000)]
    assert b.state == "heard, answers missing" and needle in b.text, b.text


@pytest.mark.parametrize("rate", g.RATES)
def test_status_clips_heard_ranges_past_the_end(repo, rate):
    notes(repo, rate, values={"coverage": "[[0, 999999]]"})
    b = status(repo)[("focus", rate)]
    assert b.state == "heard, answers missing", b.text
    assert "0 to 2700 of 2700 s" in b.parts["heard"] and b.ranges("remaining") == [], b.text
    if rate == 44100:  # what blocks the sign-off
        assert "0 to 999999" in b.text, b.text


@pytest.mark.parametrize("rate", g.RATES)
def test_status_ready_to_sign(repo, rate):
    notes(repo, rate, answers={"Loudness": ("yes", "a little quiet, fine for this mode")})
    found = status(repo)
    b = found[("focus", rate)]
    assert b.state == "ready to sign", b.text
    assert b.ranges("remaining") == [] and not [i for i in lc.ITEMS if i in b.parts["unanswered"]], b.text
    assert {x.state for k, x in found.items() if k != ("focus", rate)} == {"not started"}


@pytest.mark.parametrize("verdict", ["REJECT", "Clicks and seams, Loudness"])
def test_status_rejected(repo, verdict):
    notes(repo, values={"verdict": verdict})
    assert status(repo)[("focus", 48000)].state == "rejected"
    # Before the states of an unfinished listen.
    notes(repo, blank=True, values={"verdict": verdict, "coverage": "[[0, 1200]]"})
    assert status(repo)[("focus", 48000)].state == "rejected"


@pytest.mark.parametrize("rate", g.RATES)
def test_status_signed_then_notes_changed(repo, rate):
    path = notes(repo, rate)
    record(repo, rate)
    assert status(repo)[("focus", rate)].state == "signed"
    # The record's hash reads line endings as LF.
    text = path.read_bytes()
    path.write_bytes(text.replace(b"\n", b"\r\n"))
    assert status(repo)[("focus", rate)].state == "signed"
    path.write_bytes(text.replace(b"nothing needs changing", b"nothing needs a change"))
    assert status(repo)[("focus", rate)].state == "notes changed"
    # Also when the change is to the verdict: what was signed is not what the file says.
    path.write_bytes(text.replace(b"approve", b"REJECT"))
    assert status(repo)[("focus", rate)].state == "notes changed"


def test_status_needs_a_new_listen_after_a_new_render(repo):
    path = notes(repo)
    assert status(repo)[("focus", 48000)].state == "ready to sign"
    wav(repo, "focus", 48000, salt=1)
    assert status(repo)[("focus", 48000)].state == "needs a new listen"
    # Half-filled and rejecting notes too, and before "notes changed" and "signed".
    notes(repo, sha=lc.ANY_SHA, blank=True, values={"coverage": "[[0, 1200]]"})
    assert status(repo)[("focus", 48000)].state == "needs a new listen"
    notes(repo, sha=lc.ANY_SHA)
    record(repo, sha=lc.ANY_SHA)
    assert status(repo)[("focus", 48000)].state == "needs a new listen"
    path.write_text(path.read_text(encoding="utf-8").replace("RX not used", "no RX"), encoding="utf-8", newline="\n")
    assert status(repo)[("focus", 48000)].state == "needs a new listen"
    # The notes are of the current WAV, but the record is of older bytes.
    notes(repo)
    record(repo, sha=lc.ANY_SHA)
    assert status(repo)[("focus", 48000)].state == "needs a new listen"


@pytest.mark.parametrize("sha", ["older bytes", "no hash"])
@pytest.mark.parametrize("rate", g.RATES)
def test_status_of_notes_about_other_bytes_counts_nothing_as_heard(repo, rate, sha):
    path = notes(repo, rate)
    if sha == "older bytes":
        wav(repo, "focus", rate, salt=1)
    else:
        path.write_text(re.sub(r"^- wav sha256:.*$", "- wav sha256:", path.read_text(encoding="utf-8"), flags=re.M),
                        encoding="utf-8", newline="\n")
    b = status(repo)[("focus", rate)]
    assert b.state == "needs a new listen", b.text
    assert "nothing" in b.parts["heard"] and b.ranges("heard") == [], b.text
    assert b.ranges("remaining") == ([(0, 2700)] if rate == 48000 else [tuple(w) for w in WINDOWS]), b.text
    assert [i for i in lc.ITEMS if i in b.parts["unanswered"]] == list(lc.ITEMS), b.text


BROKEN_NOTES = {
    "missing-field": ({"drop_field": "verdict"}, "verdict"),
    "doubled-item": ({"double_item": "Loudness"}, "Loudness"),
    "doubled-pipe": ({}, "Loudness"),
    "coverage": ({"values": {"coverage": "the first half"}}, "coverage"),
}


@pytest.mark.parametrize("case", list(BROKEN_NOTES))
def test_status_unreadable_names_the_problem(repo, case):
    change, needle = BROKEN_NOTES[case]
    # Unreadable wins over an older render.
    path = notes(repo, sha=lc.ANY_SHA, **change)
    if case == "doubled-pipe":
        path.write_text(path.read_text(encoding="utf-8").replace("| Loudness", "|| Loudness"), encoding="utf-8",
                        newline="\n")
    found = status(repo)
    b = found[("focus", 48000)]
    assert b.state == "unreadable" and needle in b.text, b.text
    assert {x.state for k, x in found.items() if k != ("focus", 48000)} == {"not started"}


def test_status_unreadable_record(repo):
    notes(repo)
    record(repo)
    (repo / "golden" / "records" / "focus-48000.json").write_text("{not json", encoding="utf-8")
    b = status(repo)[("focus", 48000)]
    assert b.state == "unreadable" and "record" in b.text, b.text


def test_status_names_what_is_wrong_with_a_record_that_parses(repo):
    notes(repo)
    record(repo)
    path = repo / "golden" / "records" / "focus-48000.json"
    g.write_json(path, {k: v for k, v in g.read_json(path).items() if k != "signer"})
    b = status(repo)[("focus", 48000)]
    assert b.state == "unreadable" and "focus-48000.json" in b.text and "signer" in b.text, b.text


def test_status_names_the_lost_result_file_of_a_record(repo):
    path = notes(repo)
    record(repo)
    path.unlink()
    b = status(repo)[("focus", 48000)]
    assert b.state == "unreadable" and RESULT48 in b.text, b.text


def test_status_refuses_a_bad_manifest_entry(repo):
    path = repo / "golden" / "manifest.json"
    data = g.read_json(path)
    data["entries"][1]["rates"] = [96000]
    g.write_json(path, data)
    r = g.signoff(["--status", "--repo-root", repo], cwd=repo)
    assert r.returncode == 1 and "Traceback" not in g.output(r), g.output(r)
    assert "learn" in g.output(r) and "96000" in g.output(r), g.output(r)


def test_status_through_a_session_that_stops_and_resumes(repo):
    """The state of one render from --new-result to ready to sign, one break at a time."""
    seen = [status(repo)[("focus", 44100)].state]
    assert new_result(repo, 44100).returncode == 0
    path = repo / RESULT44
    blank = path.read_text(encoding="utf-8")
    seen.append(status(repo)[("focus", 44100)].state)
    for n in range(1, len(WINDOWS) + 1):
        path.write_text(re.sub(r"^- coverage:.*$", f"- coverage: {json.dumps(WINDOWS[:n])}", blank, flags=re.M),
                        encoding="utf-8", newline="\n")
        b = status(repo)[("focus", 44100)]
        seen.append(b.state)
        for lo, hi in WINDOWS[:n]:
            assert not [x for x in b.ranges("remaining") if x[0] < hi and x[1] > lo], b.text
        for lo, hi in WINDOWS[n:]:
            assert [x for x in b.ranges("remaining") if x[0] < hi and x[1] > lo], b.text
            assert not [x for x in b.ranges("heard") if x[0] < hi and x[1] > lo], b.text
    notes(repo, 44100)
    seen.append(status(repo)[("focus", 44100)].state)
    assert seen == ["not started"] * 2 + ["partly heard"] * (len(WINDOWS) - 1) + ["heard, answers missing",
                                                                                   "ready to sign"]
