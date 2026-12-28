"""The golden check on synthetic inputs (Story 6.1; docs/signal-spec.md,
Golden records).

Contract with tools/golden_check.py (standard library plus
tools/hash_compare.py; exit 0 on pass, 1 on any failure with one line per
failure, 2 on a usage error). Every mode takes `--golden-dir DIR`
(repeatable, default `golden`) and `--repo-root DIR` (default the repo),
given after the mode name here; recipe paths are read against the repo
root.

- `compare ROOT [--platforms] [--reference] [--tolerance FILE]
  [--design-log FILE] [--sprint-status FILE] [--strict-pointers]` reads
  `ROOT/golden-<platform>/manifest.json` for windows-x64, windows-arm64,
  macos-arm64, and android-arm64 (`{"platform": P, "renders": [{"recipe",
  "rate", "exit_code", "sha256", "determinism_key"}]}`) and applies the
  verdict table: signed (pass, stage shown), carried over (pass, says
  `carried over`), changed (fail naming recipe, rate, platform), unsigned
  (fail, says `unsigned`, names the record), missing (no record or no 48 kHz
  file: fail naming the entry), render failed (non-zero exit or no render on
  a platform: fail naming the exit code and platform), pending (pass, says
  `pending`, names entry and story, while the 6-7 key is not `done`),
  pending late (fail once it is `done`); a pending entry whose story key or
  the 6-7 key is absent from `development_status` fails.
- A pending entry with a recipe (Story 6.3) is rendered on every platform
  and has no record: compare fails, naming the recipe, rate, and platform,
  when a platform's hash is not the windows-x64 one, and names the platform
  and exit code when a render is missing, has no hash, or exited non-zero;
  a tolerance pair is compared by samples instead. A render whose
  determinism key is missing or malformed fails as `render failed`, naming
  recipe, rate, and platform, as for a signed entry. When only the
  windows-x64 hash is missing or malformed, only windows-x64 is blamed. When
  all is equal it passes and still reports the entry pending. A pending late
  failure stays. An unreadable --sprint-status fails naming the file, and
  the pending renders are still compared in the same run.
- Manifest: exactly the signed keys {name, recipe, rates, mode} or the
  pending keys {name, status, story}, or the pending keys with all of
  recipe, rates, and mode (some of them fails naming the entry). A pending
  entry without a recipe whose file `recipes/<name>.json` exists under the
  repo root fails naming the entry and the file, in render mode too, and so
  does a pending entry that lists another recipe while that file exists. For
  every entry with a recipe, an unknown recipe, a rate outside
  44100 and 48000, an empty or repeated rate, a mode other than `final`, an
  extra key, an empty name, or a name or recipe repeated in the manifest or
  in another golden directory of the run fails naming the entry. A record
  matching no signed entry and rate, or a WAV matching no 48 kHz signed
  entry, is an orphan and fails naming the file.
- Record: the twelve keys recipe, rate, stage, signer, date, sha256,
  coverage, listening_result, listening_result_sha256, determinism_key,
  audio, commit, each within its rule. `listening_result` (Story 6.2,
  SPEC-6-2 CAP-5) is exactly `docs/listening-results/<stem>-<rate>.md` for
  the record's own recipe and rate (repo-relative, `/` separators).
  `listening_result_sha256` (Story 6.7) is the SHA-256, 64 lowercase hex, of
  that file under the repo root with its line endings read as LF: compare
  fails, naming the result file, when the file is missing or its text has
  another hash. A record without either key fails, naming the record and the
  key (Audio, 2026-12-22). The only exemption is the directory
  `tests/data/golden-selftest/` of the checkout the tool lives in (the 6.1
  pins), matched by exact path: `--repo-root` does not move it, a copy
  elsewhere is not exempt, and a key that is present there is still checked;
  the file is read only when the hash key is present. Any violation fails
  naming the record file.
- Strict LFS pointer (three lines, LF or CRLF): with `--strict-pointers`, or
  `CI` or `GITHUB_ACTIONS` set and not empty, anything else in `wav/` fails
  naming the file; without either, a file starting with `RIFF` is hashed.
- Tolerance mode: a (platform, `golden-<stem>-<rate>`) pair in the
  tolerance file skips the golden hash on that platform and compares its
  WAV `ROOT/golden-<platform>/<stem>-<rate>.wav` with the windows-x64 one,
  decoded as 24-bit signed samples over 2^23, passing only strictly below
  `bound_dbfs`; non-24-bit, unequal counts, or a missing WAV fail.
- `pointers [--max-bytes 1023]`: every file in each `wav/` is a strict
  pointer of at most that many bytes; an empty or missing `wav/` passes.
- `unchanged`: `git status --porcelain --untracked-files=all` on each golden
  directory prints nothing (exit 0), else exit 1; exit 2 on a git error.
- The real golden/manifest.json lists exactly four entries, Focus, Learn,
  Relax, and Sleep, each with its own recipe at 44100 and 48000 in mode
  final, and each either pending (against 6-3-focus-starter,
  6-4-learn-starter, 6-5-relax-starter, or 6-6-sleep-starter) or signed.
  golden/records and golden/wav hold exactly the files of the signed
  entries. Every test of the real golden directory holds before, during, and
  after the sign-off session, on the dev PC too, where golden/wav holds real
  WAVs; each is proved here on a doctored copy with all four signed (Story
  6.7).

Every must-fail input is doctored in a temp copy, never in a stored file.
No threshold is a literal: the tolerance bound is read from
ci/hash_tolerance.json.
"""

import os
import re
import shutil
import subprocess

import pytest

import golden_common as g
from golden_common import OTHER_RECIPE, OTHER_STEM, PLATFORMS, SELF_RECIPE, SELF_STEM, Tree

ENTRY = "selftest-entry"
RESULT48 = g.result_rel(SELF_RECIPE, 48000)
REC48 = f"{SELF_STEM}-48000.json"
REC44 = f"{SELF_STEM}-44100.json"
WAV48 = f"{SELF_STEM}-48000.wav"
GIT = shutil.which("git")


def fails(r):
    assert r.returncode == 1, g.output(r)


def passes(r):
    assert r.returncode == 0, g.output(r)


# ------------------------------------------------------------ the tool


def test_check_tool_is_standard_library_only():
    assert g.CHECK.is_file(), f"missing {g.CHECK} (Story 6.1)"
    text = g.CHECK.read_text(encoding="utf-8")
    for module in ("yaml", "numpy", "pytest", "requests"):
        assert f"import {module}" not in text and f"from {module}" not in text, module


@pytest.mark.parametrize("mode", ["render", "compare", "pointers", "unchanged"])
def test_every_mode_has_help(mode):
    r = g.check([mode, "--help"])
    passes(r)
    assert "--golden-dir" in g.output(r) and "--repo-root" in g.output(r), g.output(r)


def test_unknown_mode_is_a_usage_error():
    r = g.check(["sign"])
    assert r.returncode == 2, g.output(r)


# ------------------------------------------------------------ verdicts


def test_signed_passes_and_shows_the_stage(tmp_path):
    t = Tree(tmp_path)
    r = t.compare()
    passes(r)
    for rate in g.RATES:
        assert g.line_with(r, SELF_STEM, str(rate), "provisional"), g.output(r)
    # A matching determinism key is "signed", never "carried over" (review EC1 / VG).
    assert "carried over" not in g.output(r), g.output(r)
    assert g.line_with(r, SELF_STEM, "signed"), g.output(r)


def test_full_stage_is_shown(tmp_path):
    r = Tree(tmp_path, stage="full").compare()
    passes(r)
    assert g.line_with(r, SELF_STEM, "full"), g.output(r)


def test_carried_over_passes_and_says_so(tmp_path):
    t = Tree(tmp_path)
    for platform in PLATFORMS:
        for rate in g.RATES:
            t.edit_render(platform, SELF_RECIPE, rate,
                          lambda x, rate=rate: x.update(determinism_key=g.det_key(SELF_STEM, rate, engine="0.0.2")))
    r = t.compare()
    passes(r)
    assert g.line_with(r, SELF_STEM, "carried over"), g.output(r)


@pytest.mark.parametrize("key", [None, {}, "0.0.1"])
def test_render_without_a_determinism_key_fails(tmp_path, key):
    # A broken or missing report must not pass as a re-key (review EC1).
    t = Tree(tmp_path)
    t.edit_render(PLATFORMS[1], SELF_RECIPE, 48000, lambda x: x.update(determinism_key=key))
    r = t.compare()
    fails(r)
    assert g.line_with(r, "render failed", "48000", PLATFORMS[1], "determinism key"), g.output(r)


@pytest.mark.parametrize("rate", g.RATES)
def test_changed_fails_naming_recipe_rate_and_platform(tmp_path, rate):
    t = Tree(tmp_path)
    t.edit_render("windows-arm64", SELF_RECIPE, rate, lambda x: x.update(sha256=g.fake_sha(SELF_STEM, rate, "x")))
    r = t.compare()
    fails(r)
    assert g.line_with(r, SELF_STEM, str(rate), "windows-arm64"), g.output(r)


def test_changed_on_every_platform_still_fails(tmp_path):
    t = Tree(tmp_path)
    for platform in PLATFORMS:
        t.edit_render(platform, SELF_RECIPE, 44100, lambda x: x.update(sha256=g.fake_sha(SELF_STEM, 44100, "x")))
    fails(t.compare())


def test_unsigned_fails_and_names_the_record(tmp_path):
    t = Tree(tmp_path, stage="full")
    t.write_pointer(SELF_STEM, g.fake_sha(SELF_STEM, 48000, "one byte changed"))
    r = t.compare()
    fails(r)
    assert g.line_with(r, "unsigned", REC48), g.output(r)


def test_unsigned_fails_at_the_provisional_stage_too(tmp_path):
    t = Tree(tmp_path)
    t.write_pointer(SELF_STEM, g.fake_sha(SELF_STEM, 48000, "one byte changed"))
    r = t.compare()
    fails(r)
    assert g.line_with(r, "unsigned", REC48), g.output(r)


@pytest.mark.parametrize("rate", g.RATES)
def test_missing_record_fails_naming_the_entry(tmp_path, rate):
    t = Tree(tmp_path)
    t.record_path(SELF_STEM, rate).unlink()
    r = t.compare()
    fails(r)
    assert g.line_with(r, ENTRY), g.output(r)


def test_missing_48k_pointer_fails_naming_the_entry(tmp_path):
    t = Tree(tmp_path)
    t.pointer_path(SELF_STEM).unlink()
    r = t.compare()
    fails(r)
    assert g.line_with(r, ENTRY), g.output(r)


def test_a_44k_only_entry_needs_no_wav(tmp_path):
    passes(Tree(tmp_path, signed=((ENTRY, SELF_RECIPE, [44100]),)).compare())


def test_render_exit_4_fails_naming_the_exit_code_and_platform(tmp_path):
    t = Tree(tmp_path)
    t.edit_render("windows-arm64", SELF_RECIPE, 48000, lambda x: x.update(exit_code=4))
    r = t.compare()
    fails(r)
    hits = [line for line in g.line_with(r, "windows-arm64")
            if "exit" in line.lower() and re.search(r"(?<![\d.])4(?![\d.])", line)]
    assert hits, g.output(r)


def test_platform_without_the_render_fails_naming_the_platform(tmp_path):
    t = Tree(tmp_path)
    t.drop_render("macos-arm64", SELF_RECIPE, 44100)
    r = t.compare()
    fails(r)
    assert g.line_with(r, "macos-arm64"), g.output(r)


def test_missing_platform_manifest_fails_naming_the_platform(tmp_path):
    t = Tree(tmp_path)
    shutil.rmtree(t.platform_manifest("android-arm64").parent)
    r = t.compare()
    fails(r)
    assert g.line_with(r, "android-arm64"), g.output(r)


# ------------------------------------------------------------ pending


# A name with no recipes/<name>.json in the repo.
UNBUILT = "starter-without-recipe"


def pending_tree(tmp_path, story="6-3-focus-starter"):
    return Tree(tmp_path, pending=((UNBUILT, story),))


def test_pending_passes_while_6_7_is_not_done(tmp_path):
    t = pending_tree(tmp_path)
    r = t.compare()
    passes(r)
    assert g.line_with(r, "pending", UNBUILT, "6-3-focus-starter"), g.output(r)


@pytest.mark.parametrize("status", ["backlog", "in-progress", "review"])
def test_pending_passes_for_every_status_but_done(tmp_path, status):
    t = pending_tree(tmp_path)
    passes(t.compare(sprint=g.sprint_copy(tmp_path / "s.yaml", status)))


def test_pending_late_fails_once_6_7_is_done(tmp_path):
    t = pending_tree(tmp_path)
    r = t.compare(sprint=g.sprint_copy(tmp_path / "s.yaml", "done"))
    fails(r)
    assert g.line_with(r, UNBUILT, "6-3-focus-starter"), g.output(r)


def test_pending_fails_when_the_6_7_key_is_absent(tmp_path):
    t = pending_tree(tmp_path)
    r = t.compare(sprint=g.sprint_copy(tmp_path / "s.yaml", drop_gate=True))
    fails(r)
    assert g.line_with(r, UNBUILT), g.output(r)


def test_pending_fails_for_an_unknown_story_key(tmp_path):
    t = pending_tree(tmp_path, story="6-9-no-such-story")
    r = t.compare()
    fails(r)
    assert g.line_with(r, UNBUILT, "6-9-no-such-story"), g.output(r)


def test_pending_ignores_comments_in_sprint_status(tmp_path):
    t = pending_tree(tmp_path)
    s = g.sprint_copy(tmp_path / "s.yaml")
    text = s.read_text(encoding="utf-8")
    text = text.replace(f"  {g.GATE_KEY}:", f"  # {g.GATE_KEY}: done\n\n  {g.GATE_KEY}:")
    s.write_text(text, encoding="utf-8", newline="\n")
    passes(t.compare(sprint=s))


# ------------------------------------------------------------ pending with a recipe (Story 6.3)


LISTED = "listed-starter"


def listed_tree(tmp_path, rates=(44100, 48000), signed=(), **kw):
    """A pending entry with a recipe, rendered alike on all four platforms."""
    return Tree(tmp_path, signed=signed, pending=((LISTED, "6-3-focus-starter", OTHER_RECIPE, rates),), **kw)


def test_pending_with_a_recipe_passes_on_equal_hashes_and_stays_pending(tmp_path):
    r = listed_tree(tmp_path).compare()
    passes(r)
    assert g.line_with(r, "pending", LISTED, "6-3-focus-starter"), g.output(r)
    # Beside a signed entry, each keeps its own verdict.
    r = listed_tree(tmp_path / "b", signed=((ENTRY, SELF_RECIPE, [44100, 48000]),)).compare()
    passes(r)
    assert g.line_with(r, "pending", LISTED) and g.line_with(r, SELF_STEM, "signed"), g.output(r)


def test_pending_with_a_recipe_needs_no_record_when_the_audio_changes_everywhere(tmp_path):
    t = listed_tree(tmp_path)
    for platform in PLATFORMS:
        t.edit_render(platform, OTHER_RECIPE, 44100, lambda x: x.update(sha256=g.fake_sha(OTHER_STEM, 44100, "new")))
    r = t.compare()
    passes(r)
    assert g.line_with(r, "pending", LISTED), g.output(r)


@pytest.mark.parametrize("rate", g.RATES)
@pytest.mark.parametrize("platform", PLATFORMS[1:])
def test_pending_hash_unlike_windows_x64_fails_naming_recipe_rate_and_platform(tmp_path, platform, rate):
    t = listed_tree(tmp_path)
    t.edit_render(platform, OTHER_RECIPE, rate, lambda x: x.update(sha256=g.fake_sha(OTHER_STEM, rate, "x")))
    r = t.compare()
    fails(r)
    assert g.line_with(r, OTHER_RECIPE, str(rate), platform), g.output(r)
    others = [p for p in PLATFORMS[1:] if p != platform]
    assert not [line for p in others for line in g.line_with(r, OTHER_RECIPE, f"on {p}")], g.output(r)


def test_pending_reference_hash_unlike_the_others_fails(tmp_path):
    t = listed_tree(tmp_path)
    t.edit_render(g.REFERENCE, OTHER_RECIPE, 48000, lambda x: x.update(sha256=g.fake_sha(OTHER_STEM, 48000, "x")))
    r = t.compare()
    fails(r)
    assert g.line_with(r, OTHER_RECIPE, "48000"), g.output(r)


@pytest.mark.parametrize("platform", PLATFORMS)
def test_pending_render_missing_fails_naming_the_platform(tmp_path, platform):
    t = listed_tree(tmp_path)
    t.drop_render(platform, OTHER_RECIPE, 48000)
    r = t.compare()
    fails(r)
    assert g.line_with(r, OTHER_RECIPE, "48000", platform), g.output(r)


@pytest.mark.parametrize("platform", PLATFORMS)
def test_pending_platform_manifest_missing_fails_naming_the_platform(tmp_path, platform):
    t = listed_tree(tmp_path)
    shutil.rmtree(t.platform_manifest(platform).parent)
    r = t.compare()
    fails(r)
    assert g.line_with(r, platform), g.output(r)


@pytest.mark.parametrize("platform", PLATFORMS)
def test_pending_render_exit_4_fails_naming_the_platform_and_exit_code(tmp_path, platform):
    # The hash is still equal, so only the exit code can fail it.
    t = listed_tree(tmp_path)
    t.edit_render(platform, OTHER_RECIPE, 44100, lambda x: x.update(exit_code=4))
    r = t.compare()
    fails(r)
    hits = [line for line in g.line_with(r, OTHER_RECIPE, platform) if re.search(r"exit code 4(?!\d)", line)]
    assert hits, g.output(r)


def test_pending_renders_without_a_hash_fail_even_when_alike(tmp_path):
    t = listed_tree(tmp_path)
    for platform in PLATFORMS:
        t.edit_render(platform, OTHER_RECIPE, 44100, lambda x: x.update(sha256=None))
    r = t.compare()
    fails(r)
    assert g.line_with(r, OTHER_RECIPE, "44100"), g.output(r)


@pytest.mark.parametrize("rate", g.RATES)
@pytest.mark.parametrize("sha", [None, "not a hash", "0" * 63], ids=["null", "text", "short"])
def test_pending_bad_reference_hash_blames_only_windows_x64(tmp_path, sha, rate):
    t = listed_tree(tmp_path)
    t.edit_render(g.REFERENCE, OTHER_RECIPE, rate, lambda x: x.update(sha256=sha))
    r = t.compare()
    fails(r)
    assert g.line_with(r, "render failed", OTHER_RECIPE, f"{rate} Hz", f"on {g.REFERENCE}"), g.output(r)
    # The other rate is sound, so its passing line may name every platform.
    sound = next(x for x in g.RATES if x != rate)
    blamed = [line for p in PLATFORMS if p != g.REFERENCE for line in g.line_with(r, p) if f"{sound} Hz" not in line]
    assert blamed == [], g.output(r)


def without(name):
    return lambda key: {k: v for k, v in key.items() if k != name}


BAD_DETERMINISM_KEYS = {
    "null": lambda key: None,
    "empty": lambda key: {},
    "text": lambda key: "0.0.1",
    "no recipe_hash": without("recipe_hash"),
    "bad recipe_hash": lambda key: {**key, "recipe_hash": "not a hash"},
    "other rate": lambda key: {**key, "sample_rate": 22050},
}


@pytest.mark.parametrize("platform", [g.REFERENCE, "macos-arm64"])
@pytest.mark.parametrize("bad", BAD_DETERMINISM_KEYS)
def test_pending_render_without_a_sound_determinism_key_fails(tmp_path, bad, platform):
    # The hashes are equal, so only the key can fail it.
    t = listed_tree(tmp_path)
    t.edit_render(platform, OTHER_RECIPE, 48000,
                  lambda x: x.update(determinism_key=BAD_DETERMINISM_KEYS[bad](x["determinism_key"])))
    r = t.compare()
    fails(r)
    assert g.line_with(r, "render failed", OTHER_RECIPE, "48000 Hz", f"on {platform}", "determinism key"), g.output(r)


def test_pending_render_with_the_determinism_key_dropped_fails(tmp_path):
    t = listed_tree(tmp_path)
    t.edit_render("macos-arm64", OTHER_RECIPE, 48000, lambda x: x.pop("determinism_key"))
    r = t.compare()
    fails(r)
    assert g.line_with(r, "render failed", OTHER_RECIPE, "48000 Hz", "on macos-arm64", "determinism key"), g.output(r)


def test_pending_difference_is_reported_beside_an_unreadable_sprint_status(tmp_path):
    t = listed_tree(tmp_path)
    missing = tmp_path / "no-such-sprint-status.yaml"
    r = t.compare(sprint=missing)
    fails(r)
    assert g.line_with(r, missing.name), g.output(r)
    t.edit_render("macos-arm64", OTHER_RECIPE, 48000, lambda x: x.update(sha256=g.fake_sha(OTHER_STEM, 48000, "x")))
    r = t.compare(sprint=missing)
    fails(r)
    assert g.line_with(r, missing.name), g.output(r)
    assert g.line_with(r, OTHER_RECIPE, "48000 Hz", "on macos-arm64"), g.output(r)


def test_pending_with_a_recipe_is_late_once_6_7_is_done(tmp_path):
    t = listed_tree(tmp_path)
    r = t.compare(sprint=g.sprint_copy(tmp_path / "s.yaml", "done"))
    fails(r)
    assert g.line_with(r, "pending late", LISTED), g.output(r)


def test_a_record_or_wav_of_a_pending_entry_is_an_orphan(tmp_path):
    t = listed_tree(tmp_path)
    g.write_json(t.record_path(OTHER_STEM, 44100), g.record(OTHER_RECIPE, 44100, g.fake_sha(OTHER_STEM, 44100)))
    t.write_pointer(OTHER_STEM, g.fake_sha(OTHER_STEM, 48000))
    r = t.compare()
    fails(r)
    for name in (f"{OTHER_STEM}-44100.json", f"{OTHER_STEM}-48000.wav"):
        assert g.line_with(r, "orphan", name), g.output(r)


@pytest.mark.parametrize("keys", [("recipe",), ("rates",), ("mode",), ("recipe", "rates"), ("recipe", "mode"),
                                  ("rates", "mode")], ids="-".join)
def test_pending_with_only_some_of_the_render_keys_fails_naming_the_entry(tmp_path, keys):
    t = listed_tree(tmp_path)

    def keep(data):
        entry = data["entries"][0]
        for key in {"recipe", "rates", "mode"} - set(keys):
            del entry[key]

    t.edit_manifest(keep)
    r = t.compare()
    fails(r)
    assert g.line_with(r, "manifest", LISTED), g.output(r)


@pytest.mark.parametrize("change", [{"recipe": "recipes/no-such-recipe.json"}, {"rates": [22050]}, {"rates": []},
                                    {"rates": [48000, 48000]}, {"mode": "measure"}, {"note": "extra"},
                                    {"status": "signed"}], ids=str)
def test_pending_with_a_recipe_and_a_bad_value_fails_naming_the_entry(tmp_path, change):
    t = listed_tree(tmp_path)
    t.edit_manifest(lambda d: d["entries"][0].update(change))
    r = t.compare()
    fails(r)
    assert g.line_with(r, "manifest", LISTED), g.output(r)


def test_pending_recipe_repeated_by_a_signed_entry_fails(tmp_path):
    t = listed_tree(tmp_path, signed=((ENTRY, OTHER_RECIPE, [44100, 48000]),))
    r = t.compare()
    fails(r)
    assert g.line_with(r, "duplicate", OTHER_RECIPE), g.output(r)


def test_a_pending_entry_listing_another_recipe_than_its_own_file_fails_naming_both(tmp_path):
    repo, own = tmp_path / "root", f"recipes/{UNBUILT}.json"
    (repo / "recipes").mkdir(parents=True)
    (repo / OTHER_RECIPE).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(g.REPO_ROOT / OTHER_RECIPE, repo / OTHER_RECIPE)

    def compare(recipe):
        t = Tree(tmp_path / g.stem_of(recipe), signed=(),
                 pending=((UNBUILT, "6-3-focus-starter", recipe, (44100, 48000)),))
        return t.compare(repo_root=repo)

    passes(compare(OTHER_RECIPE))  # recipes/NAME.json does not exist yet
    shutil.copyfile(g.REPO_ROOT / SELF_RECIPE, repo / own)
    passes(compare(own))
    r = compare(OTHER_RECIPE)
    fails(r)
    assert g.line_with(r, "manifest", UNBUILT, own), g.output(r)


@pytest.mark.parametrize("mode", ["compare", "render"])
def test_a_recipe_file_the_pending_entry_does_not_list_fails_naming_both(tmp_path, mode):
    repo = tmp_path / "root"
    (repo / "recipes").mkdir(parents=True)
    t = Tree(tmp_path, signed=(), pending=((UNBUILT, "6-3-focus-starter"),))

    def run():
        if mode == "compare":
            return t.compare(repo_root=repo)
        # No render starts, so any path does for the renderer.
        return g.check(["render", "--renderer", tmp_path / "no-renderer", "--platform", "windows-x64",
                        "--out", tmp_path / "out", "--golden-dir", t.golden, "--repo-root", repo,
                        "--tolerance", t.tolerance, "--design-log", g.DESIGN_LOG])

    passes(run())
    shutil.copyfile(g.REPO_ROOT / SELF_RECIPE, repo / "recipes" / f"{UNBUILT}.json")
    r = run()
    fails(r)
    assert g.line_with(r, "manifest", UNBUILT, f"recipes/{UNBUILT}.json"), g.output(r)


# ------------------------------------------------------------ the real manifest


STARTERS = {"focus": "6-3-focus-starter", "learn": "6-4-learn-starter", "relax": "6-5-relax-starter",
            "sleep": "6-6-sleep-starter"}
# The render keys of each starter (Stories 6.3 to 6.6).
LISTED_RECIPES = {"focus": {"recipe": "recipes/focus.json", "rates": [44100, 48000], "mode": "final"},
                  "learn": {"recipe": "recipes/learn.json", "rates": [44100, 48000], "mode": "final"},
                  "relax": {"recipe": "recipes/relax.json", "rates": [44100, 48000], "mode": "final"},
                  "sleep": {"recipe": "recipes/sleep.json", "rates": [44100, 48000], "mode": "final"}}


def manifest_problems(data):
    """Problems of golden/manifest.json, whose four entries are each pending or signed."""
    p = [] if set(data) == {"source", "entries"} else [f"keys {sorted(data)}"]
    if not (isinstance(data.get("source"), str) and data["source"].strip()):
        p.append("no source")
    names = [e.get("name") for e in data["entries"]]
    if sorted(names) != sorted(STARTERS):
        p.append(f"entries {names}")
    for e in data["entries"]:
        name = e.get("name")
        listed = {"name": name, **LISTED_RECIPES.get(name, {})}
        if e not in (listed, {**listed, "status": "pending", "story": STARTERS.get(name)}):
            p.append(f"{name}: neither the pending nor the signed entry: {e}")
    return p


def test_real_manifest_lists_the_four_starters_pending_or_signed(tmp_path):
    path = g.GOLDEN / "manifest.json"
    assert path.is_file(), f"missing {path}"
    assert manifest_problems(g.read_json(path)) == []
    signed = g.read_json(g.signed_copy(tmp_path, g.fake_renders()) / "manifest.json")
    assert not [e for e in signed["entries"] if "status" in e]
    assert manifest_problems(signed) == []
    # Must fail: one starter gone, one twice, a lost rate, another recipe, a half-pending entry.
    first, *rest = signed["entries"]
    for entries in (rest, [first, first, *rest], [{**first, "rates": [48000]}, *rest],
                    [{**first, "recipe": "recipes/sleep.json"}, *rest], [{**first, "status": "pending"}, *rest]):
        assert manifest_problems({**signed, "entries": entries}) != [], entries


def compare_rows(golden_dir):
    """What every platform renders: a signed render as its record pins it, a pending one with a made-up hash."""
    rows = []
    for entry in g.read_json(golden_dir / "manifest.json")["entries"]:
        for rate in entry["rates"]:
            stem = g.stem_of(entry["recipe"])
            pinned = {"sha256": g.fake_sha(stem, rate), "determinism_key": g.det_key(stem, rate)}
            if "status" not in entry:
                pinned = g.read_json(golden_dir / "records" / f"{stem}-{rate}.json")
            rows.append({"recipe": entry["recipe"], "rate": rate, "exit_code": 0, "sha256": pinned["sha256"],
                         "determinism_key": pinned["determinism_key"]})
    return rows


def pointer_twin(golden_dir, out):
    """A copy of a golden directory whose WAVs are pointers with their record's hash, so that the runs after the
    first do not hash 2.3 GiB again."""
    out.mkdir(parents=True)
    shutil.copyfile(golden_dir / "manifest.json", out / "manifest.json")
    if (golden_dir / "records").is_dir():
        shutil.copytree(golden_dir / "records", out / "records")
    for path in (golden_dir / "wav").glob("*.wav"):
        sha = g.read_json(golden_dir / "records" / f"{path.stem}.json")["sha256"]
        (out / "wav").mkdir(exist_ok=True)
        (out / "wav" / path.name).write_bytes(g.pointer_text(sha, 288044).encode("ascii"))
    return out


@pytest.mark.parametrize("which", ["real", "signed"])
def test_real_manifest_validates_and_reports_each_entry(tmp_path, which):
    # The real directory against the real repo root, and the same once all four are signed.
    if which == "real":
        golden, repo = g.GOLDEN, g.REPO_ROOT
    else:
        repo = tmp_path / "signed-root"
        golden = g.signed_copy(repo, g.fake_renders())
        assert (golden / "wav" / "focus-48000.wav").read_bytes()[:4] == b"RIFF"
    root = tmp_path / "artifacts"
    rows = compare_rows(golden)
    for p in PLATFORMS:
        g.write_json(root / f"golden-{p}" / "manifest.json", {"platform": p, "renders": rows})

    def compare(directory):
        return g.check(["compare", root, "--golden-dir", directory, "--repo-root", repo, "--sprint-status",
                        g.sprint_copy(tmp_path / "s.yaml"), "--design-log", g.DESIGN_LOG])

    r = compare(golden)
    passes(r)
    for e in g.read_json(golden / "manifest.json")["entries"]:
        if "status" in e:
            assert g.line_with(r, "pending", e["name"], e["story"]), g.output(r)
        else:
            for rate in e["rates"]:
                assert g.line_with(r, e["recipe"], str(rate), "signed", "provisional"), g.output(r)
    assert which == "real" or "pending" not in g.output(r), g.output(r)
    # Each starter is compared, not only listed: without its renders on one platform it fails.
    twin = pointer_twin(golden, tmp_path / "twin")
    for want in LISTED_RECIPES.values():
        recipe = want["recipe"]
        assert {(recipe, rate) for rate in want["rates"]} <= {(x["recipe"], x["rate"]) for x in rows}, rows
        g.write_json(root / "golden-android-arm64" / "manifest.json",
                     {"platform": "android-arm64", "renders": [x for x in rows if x["recipe"] != recipe]})
        r = compare(twin)
        fails(r)
        for rate in want["rates"]:
            assert g.line_with(r, recipe, str(rate), "render failed", "android-arm64"), g.output(r)
        # Only that starter is blamed: every other one still agrees at both rates.
        for other in LISTED_RECIPES.values():
            if other is not want:
                for rate in other["rates"]:
                    assert (g.line_with(r, other["recipe"], str(rate), "renders agree")
                            or g.line_with(r, other["recipe"], str(rate), "android-arm64 signed")), g.output(r)


def stored_problems(golden_dir):
    """Records and WAVs that are not exactly those of the signed entries."""
    signed = [e for e in g.read_json(golden_dir / "manifest.json")["entries"] if "status" not in e]
    want = {f"records/{g.stem_of(e['recipe'])}-{rate}.json" for e in signed for rate in e["rates"]}
    want |= {f"wav/{g.stem_of(e['recipe'])}-48000.wav" for e in signed if 48000 in e["rates"]}
    found = {f"{sub}/{p.name}" for sub in ("records", "wav") if (golden_dir / sub).is_dir()
             for p in (golden_dir / sub).iterdir()}
    return sorted(want ^ found)


def test_real_golden_dir_holds_exactly_the_records_and_wavs_of_signed_entries(tmp_path):
    assert stored_problems(g.GOLDEN) == []
    golden = g.signed_copy(tmp_path, g.fake_renders())
    assert len(list((golden / "records").iterdir())) == 8 and len(list((golden / "wav").iterdir())) == 4
    assert stored_problems(golden) == []
    # Must fail: a lost record, a stored 44.1 kHz WAV, and a record of an entry that is still pending.
    (golden / "records" / "learn-44100.json").unlink()
    (golden / "wav" / "learn-44100.wav").write_bytes(b"RIFF")
    assert stored_problems(golden) == ["records/learn-44100.json", "wav/learn-44100.wav"]
    pending = g.signed_copy(tmp_path / "pending", g.fake_renders())
    data = g.read_json(pending / "manifest.json")
    data["entries"][0].update(status="pending", story=STARTERS["focus"])
    g.write_json(pending / "manifest.json", data)
    assert stored_problems(pending) == ["records/focus-44100.json", "records/focus-48000.json", "wav/focus-48000.wav"]


# ------------------------------------------------------------ manifest must-fails


def bad_entry(tmp_path, change, name=ENTRY):
    t = Tree(tmp_path)

    def edit(data):
        change(data["entries"][0])

    t.edit_manifest(edit)
    r = t.compare()
    fails(r)
    assert g.line_with(r, name), g.output(r)
    return r


def test_manifest_unknown_recipe_fails(tmp_path):
    bad_entry(tmp_path, lambda e: e.update(recipe="recipes/fixtures/valid/no-such-recipe.json"))


@pytest.mark.parametrize("rates", [[22050], [44100, 96000], [], [48000, 48000], ["48000"]])
def test_manifest_bad_rates_fail(tmp_path, rates):
    bad_entry(tmp_path, lambda e: e.update(rates=rates))


@pytest.mark.parametrize("mode", ["measure", "", None])
def test_manifest_mode_not_final_fails(tmp_path, mode):
    bad_entry(tmp_path, lambda e: e.update(mode=mode))


def test_manifest_missing_mode_fails(tmp_path):
    bad_entry(tmp_path, lambda e: e.pop("mode"))


def test_manifest_extra_key_fails(tmp_path):
    bad_entry(tmp_path, lambda e: e.update(note="extra"))


def test_manifest_pending_extra_key_fails(tmp_path):
    t = pending_tree(tmp_path)
    t.edit_manifest(lambda d: d["entries"][1].update(note="extra"))
    r = t.compare()
    fails(r)
    assert g.line_with(r, UNBUILT), g.output(r)


def test_manifest_empty_name_fails(tmp_path):
    t = Tree(tmp_path)
    t.edit_manifest(lambda d: d["entries"][0].update(name=""))
    fails(t.compare())


def test_manifest_duplicate_name_fails(tmp_path):
    t = Tree(tmp_path, signed=((ENTRY, SELF_RECIPE, [44100]), (ENTRY, OTHER_RECIPE, [44100])))
    r = t.compare()
    fails(r)
    assert g.line_with(r, ENTRY), g.output(r)


def test_manifest_duplicate_recipe_fails(tmp_path):
    t = Tree(tmp_path, signed=((ENTRY, SELF_RECIPE, [44100]), ("second-entry", SELF_RECIPE, [48000])))
    r = t.compare()
    fails(r)
    assert g.line_with(r, ENTRY) or g.line_with(r, "second-entry"), g.output(r)


def test_two_distinct_entries_pass(tmp_path):
    passes(Tree(tmp_path, signed=((ENTRY, SELF_RECIPE, [44100, 48000]), ("other-entry", OTHER_RECIPE, [44100]))
                ).compare())


def test_duplicate_across_two_golden_dirs_fails(tmp_path):
    a = Tree(tmp_path / "a", signed=((ENTRY, SELF_RECIPE, [44100]),))
    b = Tree(tmp_path / "b", signed=(("dir-b-entry", SELF_RECIPE, [44100]),))
    passes(a.compare())
    passes(b.compare())
    r = a.compare(golden_dirs=[a.golden, b.golden])
    fails(r)
    assert g.line_with(r, ENTRY) or g.line_with(r, "dir-b-entry"), g.output(r)


def test_same_name_across_two_golden_dirs_fails(tmp_path):
    a = Tree(tmp_path / "a", signed=((ENTRY, SELF_RECIPE, [44100]),))
    b = Tree(tmp_path / "b", signed=((ENTRY, OTHER_RECIPE, [44100]),))
    # b's artifacts would hold b's renders; give a's artifact tree both.
    for p in PLATFORMS:
        data = g.read_json(a.platform_manifest(p))
        data["renders"] += g.read_json(b.platform_manifest(p))["renders"]
        g.write_json(a.platform_manifest(p), data)
    r = a.compare(golden_dirs=[a.golden, b.golden])
    fails(r)
    assert g.line_with(r, ENTRY), g.output(r)


def test_orphan_record_fails_naming_the_file(tmp_path):
    t = Tree(tmp_path, signed=((ENTRY, SELF_RECIPE, [48000]),))
    g.write_json(t.record_path(SELF_STEM, 44100), g.record(SELF_RECIPE, 44100, g.fake_sha(SELF_STEM, 44100)))
    r = t.compare()
    fails(r)
    assert g.line_with(r, REC44), g.output(r)


def test_orphan_record_of_another_recipe_fails(tmp_path):
    t = Tree(tmp_path)
    g.write_json(t.record_path(OTHER_STEM, 44100), g.record(OTHER_RECIPE, 44100, g.fake_sha(OTHER_STEM, 44100)))
    r = t.compare()
    fails(r)
    assert g.line_with(r, f"{OTHER_STEM}-44100.json"), g.output(r)


def test_orphan_wav_fails_naming_the_file(tmp_path):
    t = Tree(tmp_path)
    path = t.golden / "wav" / f"{OTHER_STEM}-48000.wav"
    path.write_bytes(g.pointer_text(g.fake_sha(OTHER_STEM, 48000), 100).encode())
    r = t.compare()
    fails(r)
    assert g.line_with(r, f"{OTHER_STEM}-48000.wav"), g.output(r)


def test_wav_for_a_44k_only_entry_is_an_orphan(tmp_path):
    t = Tree(tmp_path, signed=((ENTRY, SELF_RECIPE, [44100]),))
    t.write_pointer(SELF_STEM, g.fake_sha(SELF_STEM, 48000))
    r = t.compare()
    fails(r)
    assert g.line_with(r, WAV48), g.output(r)


# ------------------------------------------------------------ record schema


def test_complete_records_pass(tmp_path):
    passes(Tree(tmp_path).compare())


def test_44k_record_with_heard_ranges_passes(tmp_path):
    t = Tree(tmp_path)
    t.edit_record(SELF_STEM, 44100, lambda d: d.update(coverage=[[0, 0.25], [0.5, 1.0]]))
    passes(t.compare())


def bad_record(tmp_path, rate, change):
    t = Tree(tmp_path)
    t.edit_record(SELF_STEM, rate, change)
    r = t.compare()
    fails(r)
    assert g.line_with(r, f"{SELF_STEM}-{rate}.json"), g.output(r)


@pytest.mark.parametrize("key", g.REQUIRED_RECORD_KEYS)
@pytest.mark.parametrize("rate", g.RATES)
def test_record_missing_key_fails(tmp_path, key, rate):
    bad_record(tmp_path, rate, lambda d: d.pop(key))


# ------------------------------------------------------------ listening_result (Story 6.2, CAP-5)


@pytest.mark.parametrize("rate", g.RATES)
def test_record_with_listening_result_passes(tmp_path, rate):
    t = Tree(tmp_path)
    rec = g.read_json(t.record_path(SELF_STEM, rate))
    assert rec["listening_result"] == f"docs/listening-results/{SELF_STEM}-{rate}.md", rec
    assert list(rec) == list(g.RECORD_KEYS), list(rec)
    passes(t.compare())


def test_record_whose_result_file_is_missing_fails_naming_it(tmp_path):
    # Story 6.7 reverses the 6.2 form-only check: the linked file is read under the repo root.
    t = Tree(tmp_path)
    passes(t.compare())
    t.result_path(SELF_STEM, 48000).unlink()
    r = t.compare()
    fails(r)
    assert g.line_with(r, RESULT48), g.output(r)
    assert not g.line_with(r, g.result_rel(SELF_RECIPE, 44100)), g.output(r)


@pytest.mark.parametrize("rate", g.RATES)
def test_record_whose_result_file_was_changed_fails_naming_it(tmp_path, rate):
    t = Tree(tmp_path)
    path = t.result_path(SELF_STEM, rate)
    text = path.read_text(encoding="utf-8")
    assert text.count("nothing needs changing") == 1
    path.write_text(text.replace("nothing needs changing", "nothing needs a change"), encoding="utf-8", newline="\n")
    r = t.compare()
    fails(r)
    assert g.line_with(r, g.result_rel(SELF_RECIPE, rate)), g.output(r)
    other = next(x for x in g.RATES if x != rate)
    assert not g.line_with(r, g.result_rel(SELF_RECIPE, other)), g.output(r)


def test_result_file_hash_reads_line_endings_as_lf(tmp_path):
    t = Tree(tmp_path)
    for rate in g.RATES:
        path = t.result_path(SELF_STEM, rate)
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
        assert b"\r\n" in path.read_bytes()
    passes(t.compare())


@pytest.mark.parametrize("key", g.LISTENING_KEYS)
@pytest.mark.parametrize("rate", g.RATES)
def test_record_without_a_listening_key_fails(tmp_path, rate, key):
    t = Tree(tmp_path)
    t.edit_record(SELF_STEM, rate, lambda d: d.pop(key))
    r = t.compare()
    fails(r)
    assert [x for x in g.line_with(r, f"{SELF_STEM}-{rate}.json") if re.search(rf"\b{key}\b", x)], g.output(r)
    # The other rate's record keeps both keys and is not named, so the missing key is the only cause.
    other = REC44 if rate == 48000 else REC48
    assert not g.line_with(r, other), g.output(r)


@pytest.mark.parametrize("value", [None, 7, "", "a" * 63, "g" * 64, "upper"], ids=repr)
def test_record_bad_listening_result_hash_fails(tmp_path, value):
    t = Tree(tmp_path)
    t.edit_record(SELF_STEM, 48000, lambda d: d.update(
        listening_result_sha256=d["listening_result_sha256"].upper() if value == "upper" else value))
    r = t.compare()
    fails(r)
    assert g.line_with(r, REC48, "listening_result_sha256"), g.output(r)


SELFTEST_REL = g.SELFTEST.relative_to(g.REPO_ROOT)


def compare_selftest(tmp_path, golden_dir, repo_root=g.REPO_ROOT, tool=g.CHECK):
    """Compare mode on a self-test directory (the stored one or a copy), with
    every platform rendering what the stored records pin."""
    root = tmp_path / "artifacts"
    renders = []
    for rate in g.RATES:
        rec = g.read_json(g.SELFTEST / "records" / f"{SELF_STEM}-{rate}.json")
        assert not set(g.LISTENING_KEYS) & set(rec), rec
        renders.append({"recipe": SELF_RECIPE, "rate": rate, "exit_code": 0, "sha256": rec["sha256"],
                        "determinism_key": rec["determinism_key"]})
    for p in PLATFORMS:
        g.write_json(root / f"golden-{p}" / "manifest.json", {"platform": p, "renders": renders})
    return g.run_tool(tool, ["compare", root, "--golden-dir", golden_dir, "--repo-root", repo_root,
                             "--strict-pointers", "--tolerance", g.TOLERANCE, "--design-log", g.DESIGN_LOG,
                             "--sprint-status", g.sprint_copy(tmp_path / "sprint-status.yaml")])


def other_root(tmp_path):
    """A temp repo root holding the entry's recipe and a copy of the self-test
    directory at the same relative path."""
    root = tmp_path / "other-root"
    (root / SELF_RECIPE).parent.mkdir(parents=True)
    shutil.copyfile(g.REPO_ROOT / SELF_RECIPE, root / SELF_RECIPE)
    shutil.copytree(g.SELFTEST, root / SELFTEST_REL)
    return root


def fails_without_link(r):
    fails(r)
    for rec in (REC44, REC48):
        for key in g.LISTENING_KEYS:
            assert [x for x in g.line_with(r, rec) if re.search(rf"\b{key}\b", x)], g.output(r)


@pytest.mark.parametrize("golden_dir", [g.SELFTEST, SELFTEST_REL], ids=["absolute", "relative"])
def test_selftest_records_are_exempt_from_listening_result(tmp_path, golden_dir):
    # The relative form is how CI names it, from the repo root.
    passes(compare_selftest(tmp_path, golden_dir))


def test_selftest_exemption_does_not_move_with_repo_root(tmp_path):
    root = other_root(tmp_path)
    fails_without_link(compare_selftest(tmp_path, root / SELFTEST_REL, repo_root=root))
    passes(compare_selftest(tmp_path, g.SELFTEST, repo_root=root))


def test_selftest_exemption_is_of_the_checkout_the_tool_lives_in(tmp_path):
    # The tool copied into another checkout exempts that checkout's directory, not this one's.
    root = other_root(tmp_path)
    (root / "tools").mkdir()
    for name in ("golden_check.py", "hash_compare.py"):
        shutil.copyfile(g.REPO_ROOT / "tools" / name, root / "tools" / name)
    tool = root / "tools" / "golden_check.py"
    passes(compare_selftest(tmp_path, root / SELFTEST_REL, repo_root=root, tool=tool))
    fails_without_link(compare_selftest(tmp_path, g.SELFTEST, repo_root=root, tool=tool))
    # Exempt from having the link, not from its form: a good one passes, the other rate's fails.
    path = root / SELFTEST_REL / "records" / REC44
    rec = g.read_json(path)
    g.write_json(path, {**rec, "listening_result": g.result_rel(SELF_RECIPE, 44100)})
    passes(compare_selftest(tmp_path, root / SELFTEST_REL, repo_root=root, tool=tool))
    g.write_json(path, {**rec, "listening_result": g.result_rel(SELF_RECIPE, 48000)})
    r = compare_selftest(tmp_path, root / SELFTEST_REL, repo_root=root, tool=tool)
    fails(r)
    assert g.line_with(r, REC44, "listening_result"), g.output(r)
    assert not g.line_with(r, REC48), g.output(r)
    # The hash key alone makes the check read the file: missing and changed fail, the right text passes.
    text = g.listened(SELF_RECIPE, 44100, rec["sha256"])
    linked = {**rec, "listening_result": g.result_rel(SELF_RECIPE, 44100),
              "listening_result_sha256": g.sha256_bytes(text.encode("utf-8"))}
    g.write_json(path, linked)
    for written, ok in ((None, False), (text + "changed\n", False), (text, True)):
        if written is not None:
            g.lc.write_result(root, SELF_RECIPE, 44100, text=written)
        r = compare_selftest(tmp_path, root / SELFTEST_REL, repo_root=root, tool=tool)
        assert r.returncode == (0 if ok else 1), g.output(r)
        assert ok or g.line_with(r, g.result_rel(SELF_RECIPE, 44100)), g.output(r)


BAD_RESULT_44K = [
    7,
    None,
    "",
    f"/docs/listening-results/{SELF_STEM}-44100.md",
    f"C:/docs/listening-results/{SELF_STEM}-44100.md",
    f"docs\\listening-results\\{SELF_STEM}-44100.md",
    f"./docs/listening-results/{SELF_STEM}-44100.md",
    f"docs/listening-results/../listening-results/{SELF_STEM}-44100.md",
    f"golden/records/{SELF_STEM}-44100.md",
    f"golden/listening-results/{SELF_STEM}-44100.md",
    f"docs/{SELF_STEM}-44100.md",
    f"docs/listening-results/sub/{SELF_STEM}-44100.md",
    f"docs/listening-results/{SELF_STEM}-48000.md",
    f"docs/listening-results/{OTHER_STEM}-44100.md",
    f"docs/listening-results/{SELF_STEM}-44100.json",
    f"docs/listening-results/{SELF_STEM}-44100.MD",
    "docs/listening-results/TEMPLATE.md",
    [f"docs/listening-results/{SELF_STEM}-44100.md"],
]


@pytest.mark.parametrize("value", BAD_RESULT_44K, ids=[repr(v) for v in BAD_RESULT_44K])
def test_record_44k_bad_listening_result_fails(tmp_path, value):
    bad_record(tmp_path, 44100, lambda d: d.update(listening_result=value))


def test_record_48k_listening_result_of_the_other_rate_fails(tmp_path):
    bad_record(tmp_path, 48000, lambda d: d.update(listening_result=g.result_rel(SELF_RECIPE, 44100)))


@pytest.mark.parametrize("rate", g.RATES)
def test_record_extra_key_fails(tmp_path, rate):
    bad_record(tmp_path, rate, lambda d: d.update(note="extra"))


BAD_VALUES = [
    ("stage", "draft"),
    ("stage", "Provisional"),
    ("signer", ""),
    ("signer", 7),
    ("date", "2026-02-30"),
    ("date", "15-12-2026"),
    ("date", "2026-12-15T10:00:00"),
    ("sha256", "A" * 64),
    ("sha256", "a" * 63),
    ("sha256", "g" * 64),
    ("commit", "a" * 39),
    ("commit", "A" * 40),
    ("recipe", OTHER_RECIPE),
    ("rate", 48000),
    ("coverage", []),
    ("coverage", "partial"),
    ("coverage", [[0.5, 0.5]]),
    ("coverage", [[0.75, 0.25]]),
    ("coverage", [[-0.1, 0.5]]),
    ("coverage", [["0", 1]]),
    ("coverage", [[0, True]]),
    ("coverage", [[0, 0.5, 1]]),
    ("audio", "lfs"),
    ("audio", "none"),
]


@pytest.mark.parametrize("key, value", BAD_VALUES, ids=[f"{k}={v!r}" for k, v in BAD_VALUES])
def test_record_44k_bad_value_fails(tmp_path, key, value):
    bad_record(tmp_path, 44100, lambda d: d.update({key: value}))


BAD_48K = [
    ("coverage", [[0, 1]]),
    ("audio", "local-backup"),
    ("rate", 44100),
]


@pytest.mark.parametrize("key, value", BAD_48K, ids=[f"{k}={v!r}" for k, v in BAD_48K])
def test_record_48k_bad_value_fails(tmp_path, key, value):
    bad_record(tmp_path, 48000, lambda d: d.update({key: value}))


BAD_KEYS = [
    ("sample_rate", 44100),
    ("recipe_hash", "F" * 64),
    ("recipe_hash", None),
    ("asset_hashes", "none"),
    ("engine_version", 1),
]


@pytest.mark.parametrize("field, value", BAD_KEYS, ids=[f"{k}={v!r}" for k, v in BAD_KEYS])
def test_record_bad_determinism_key_fails(tmp_path, field, value):
    bad_record(tmp_path, 48000, lambda d: d["determinism_key"].update({field: value}))


def test_record_determinism_key_extra_or_missing_field_fails(tmp_path):
    bad_record(tmp_path, 48000, lambda d: d["determinism_key"].pop("engine_version"))


def test_record_that_is_not_json_fails(tmp_path):
    t = Tree(tmp_path)
    t.record_path(SELF_STEM, 44100).write_text("{not json", encoding="utf-8")
    r = t.compare()
    fails(r)
    assert g.line_with(r, REC44), g.output(r)


# ------------------------------------------------------------ strict pointers


def riff_tree(tmp_path):
    """A tree whose 48 kHz file is a real RIFF WAV with the record hash."""
    data = g.wav_bytes(g.base_samples(), rate=48000)
    sha = g.sha256_bytes(data)
    t = Tree(tmp_path, sha=lambda stem, rate: sha if rate == 48000 else g.fake_sha(stem, rate))
    t.pointer_path(SELF_STEM).write_bytes(data)
    return t, data


def test_real_wav_is_hashed_off_ci(tmp_path):
    t, _ = riff_tree(tmp_path)
    passes(t.compare())


def test_real_wav_with_another_hash_is_unsigned_off_ci(tmp_path):
    t, data = riff_tree(tmp_path)
    t.pointer_path(SELF_STEM).write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    r = t.compare()
    fails(r)
    assert g.line_with(r, "unsigned", REC48), g.output(r)


def test_real_wav_fails_with_strict_pointers(tmp_path):
    t, _ = riff_tree(tmp_path)
    r = t.compare("--strict-pointers")
    fails(r)
    assert g.line_with(r, WAV48), g.output(r)


@pytest.mark.parametrize("var", ["CI", "GITHUB_ACTIONS"])
def test_real_wav_fails_under_ci(tmp_path, var):
    t, _ = riff_tree(tmp_path)
    r = t.compare(env=g.clean_env(**{var: "true"}))
    fails(r)
    assert g.line_with(r, WAV48), g.output(r)


@pytest.mark.parametrize("eol", ["\n", "\r\n"], ids=["LF", "CRLF"])
def test_lf_and_crlf_pointers_pass_strict(tmp_path, eol):
    t = Tree(tmp_path)
    t.write_pointer(SELF_STEM, g.fake_sha(SELF_STEM, 48000), eol=eol)
    passes(t.compare("--strict-pointers"))
    passes(t.compare(env=g.clean_env(CI="true")))


def malformed(oid):
    good = g.pointer_text(oid, 288044)
    return {
        "bad version line": good.replace("spec/v1", "spec/v2"),
        "uppercase hex": good.replace(oid, oid.upper()),
        "short oid": good.replace(oid, oid[:-1]),
        "extra line": good + "ext-0-x sha256:" + oid + "\n",
        "missing size": "\n".join(good.split("\n")[:2]) + "\n",
        "no final newline": good[:-1],
        "lines out of order": "\n".join([good.split("\n")[1], good.split("\n")[0], good.split("\n")[2]]) + "\n",
        "md5 oid": good.replace("sha256:", "md5:"),
        "leading space": " " + good,
    }


@pytest.mark.parametrize("case", list(malformed("0" * 64)))
def test_malformed_pointer_fails_strict_naming_the_file(tmp_path, case):
    t = Tree(tmp_path)
    oid = g.fake_sha(SELF_STEM, 48000)
    t.pointer_path(SELF_STEM).write_bytes(malformed(oid)[case].encode("ascii"))
    r = t.compare("--strict-pointers")
    fails(r)
    assert g.line_with(r, WAV48), g.output(r)


# ------------------------------------------------------------ tolerance mode


def tolerance_tree(tmp_path, k, listed=True, frames=64, arm_bits=24, arm_frames=None, pending=False):
    """An entry at 44100 Hz; windows-arm64's WAV differs from windows-x64's
    by -k LSB in one sample (so its hash differs from the record)."""
    a = g.base_samples(frames)
    b = list(g.base_samples(arm_frames or frames))
    b[5] -= k
    wav_a = g.wav_bytes(a, rate=44100)
    wav_b = g.wav_bytes(b, rate=44100, bits=arm_bits)
    sha_a = g.sha256_bytes(wav_a)
    if pending:
        t = Tree(tmp_path, signed=(), pending=((LISTED, "6-3-focus-starter", SELF_RECIPE, [44100]),),
                 sha=lambda stem, rate: sha_a)
    else:
        t = Tree(tmp_path, signed=((ENTRY, SELF_RECIPE, [44100]),), sha=lambda stem, rate: sha_a)
    (t.root / "golden-windows-x64" / f"{SELF_STEM}-44100.wav").write_bytes(wav_a)
    (t.root / "golden-windows-arm64" / f"{SELF_STEM}-44100.wav").write_bytes(wav_b)
    t.edit_render("windows-arm64", SELF_RECIPE, 44100, lambda x: x.update(sha256=g.sha256_bytes(wav_b)))
    if listed:
        g.write_tolerance(t.tolerance, [g.tolerance_entry("windows-arm64", SELF_STEM, 44100)])
    return t


def test_tolerance_skips_the_golden_hash_below_the_bound(tmp_path):
    below, _ = g.lsb_steps_around_bound()
    passes(tolerance_tree(tmp_path, below).compare())


def test_tolerance_passes_identical_wavs(tmp_path):
    passes(tolerance_tree(tmp_path, 0).compare())


def test_tolerance_fails_just_above_the_bound_naming_the_platform(tmp_path):
    _, above = g.lsb_steps_around_bound()
    r = tolerance_tree(tmp_path, above).compare()
    fails(r)
    assert g.line_with(r, "windows-arm64"), g.output(r)


def test_without_a_tolerance_entry_the_same_difference_is_changed(tmp_path):
    below, _ = g.lsb_steps_around_bound()
    r = tolerance_tree(tmp_path, below, listed=False).compare()
    fails(r)
    assert g.line_with(r, SELF_STEM, "44100", "windows-arm64"), g.output(r)


@pytest.mark.parametrize("platform", ["windows-arm64", "windows-x64"])
def test_tolerance_fails_when_a_wav_is_missing(tmp_path, platform):
    below, _ = g.lsb_steps_around_bound()
    t = tolerance_tree(tmp_path, below)
    (t.root / f"golden-{platform}" / f"{SELF_STEM}-44100.wav").unlink()
    r = t.compare()
    fails(r)
    assert g.line_with(r, "windows-arm64") or g.line_with(r, platform), g.output(r)


def test_tolerance_fails_on_unequal_sample_counts(tmp_path):
    fails(tolerance_tree(tmp_path, 0, arm_frames=65).compare())


def test_tolerance_fails_on_a_16_bit_wav(tmp_path):
    fails(tolerance_tree(tmp_path, 0, arm_bits=16).compare())


def test_tolerance_mode_of_a_pending_entry(tmp_path):
    """Story 6.3: the sample comparison replaces the hash, strictly below the bound."""
    below, above = g.lsb_steps_around_bound()
    r = tolerance_tree(tmp_path / "below", below, pending=True).compare()
    passes(r)
    assert g.line_with(r, "pending", LISTED), g.output(r)
    for name, tree in (("above", dict(k=above)), ("unlisted", dict(k=below, listed=False)),
                       ("count", dict(k=0, arm_frames=65))):
        r = tolerance_tree(tmp_path / name, pending=True, **tree).compare()
        fails(r)
        assert g.line_with(r, SELF_RECIPE, "44100", "windows-arm64"), (name, g.output(r))
    t = tolerance_tree(tmp_path / "missing", below, pending=True)
    (t.root / "golden-windows-arm64" / f"{SELF_STEM}-44100.wav").unlink()
    fails(t.compare())
    # The tolerance never hides a failed render.
    t = tolerance_tree(tmp_path / "exit", below, pending=True)
    t.edit_render("windows-arm64", SELF_RECIPE, 44100, lambda x: x.update(exit_code=4))
    fails(t.compare())


def test_tolerance_entry_without_a_real_design_log_heading_fails(tmp_path):
    below, _ = g.lsb_steps_around_bound()
    t = tolerance_tree(tmp_path, below)
    g.write_tolerance(t.tolerance, [g.tolerance_entry("windows-arm64", SELF_STEM, 44100, cite="2099-01-01 (zzz)")])
    fails(t.compare())


# ------------------------------------------------------------ pointers mode


def pointer_dir(tmp_path):
    d = tmp_path / "gd"
    (d / "wav").mkdir(parents=True)
    g.write_json(d / "manifest.json", {"source": "x", "entries": []})
    return d


def test_pointers_mode_passes_a_strict_pointer(tmp_path):
    d = pointer_dir(tmp_path)
    (d / "wav" / "a-48000.wav").write_bytes(g.pointer_text("0" * 64, 288044).encode())
    (d / "wav" / "b-48000.wav").write_bytes(g.pointer_text("1" * 64, 288044, "\r\n").encode())
    passes(g.check(["pointers", "--golden-dir", d]))


def test_pointers_mode_fails_a_pointer_of_1024_bytes(tmp_path):
    d = pointer_dir(tmp_path)
    head = g.pointer_text("0" * 64, 0)[:-2]
    size = "1" * (1024 - len(head) - 1)
    text = head + size + "\n"
    assert len(text.encode()) == 1024 and g.POINTER_RE.match(text.encode())
    (d / "wav" / "big-48000.wav").write_bytes(text.encode())
    r = g.check(["pointers", "--golden-dir", d])
    fails(r)
    assert g.line_with(r, "big-48000.wav"), g.output(r)
    passes(g.check(["pointers", "--golden-dir", d, "--max-bytes", 1024]))


def test_pointers_mode_honours_max_bytes(tmp_path):
    d = pointer_dir(tmp_path)
    (d / "wav" / "a-48000.wav").write_bytes(g.pointer_text("0" * 64, 288044).encode())
    fails(g.check(["pointers", "--golden-dir", d, "--max-bytes", 100]))


def test_pointers_mode_fails_a_real_wav(tmp_path):
    d = pointer_dir(tmp_path)
    (d / "wav" / "real-48000.wav").write_bytes(g.wav_bytes(g.base_samples(), 48000))
    r = g.check(["pointers", "--golden-dir", d])
    fails(r)
    assert g.line_with(r, "real-48000.wav"), g.output(r)


def test_pointers_mode_is_strict_without_ci(tmp_path):
    d = pointer_dir(tmp_path)
    (d / "wav" / "real-48000.wav").write_bytes(g.wav_bytes(g.base_samples(), 48000))
    fails(g.check(["pointers", "--golden-dir", d], env=g.clean_env()))


def test_pointers_mode_passes_an_empty_or_missing_wav_dir(tmp_path):
    d = pointer_dir(tmp_path)
    passes(g.check(["pointers", "--golden-dir", d]))
    (d / "wav").rmdir()
    passes(g.check(["pointers", "--golden-dir", d]))


# ------------------------------------------------------------ unchanged mode


def git(repo, *args):
    env = os.environ.copy()
    env.update({"GIT_AUTHOR_NAME": "Arcani test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
                "GIT_COMMITTER_NAME": "Arcani test", "GIT_COMMITTER_EMAIL": "test@example.invalid"})
    r = subprocess.run([GIT, *args], cwd=repo, capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def indexed_wavs(root, golden_dir, out):
    """A golden directory holding golden_dir's WAVs as git stores them, which is what CI checks out: a pointer
    where the LFS filter ran, whatever the working tree holds (a real WAV on the dev PC)."""
    (out / "wav").mkdir(parents=True)
    rel = golden_dir.relative_to(root).as_posix()
    for path in git(root, "ls-files", "--", f"{rel}/wav").stdout.splitlines():
        r = subprocess.run([GIT, "cat-file", "blob", f":{path}"], cwd=root, capture_output=True, timeout=120)
        assert r.returncode == 0, r.stderr
        (out / "wav" / path.rsplit("/", 1)[1]).write_bytes(r.stdout)
    return out


@pytest.mark.skipif(GIT is None, reason="git is not on PATH")
def test_pointers_mode_passes_the_real_golden_dirs_as_git_stores_them(tmp_path):
    found = [indexed_wavs(g.REPO_ROOT, d, tmp_path / d.name) for d in (g.GOLDEN, g.SELFTEST)]
    assert list((found[1] / "wav").iterdir()), "the self-test pointer is not tracked"
    passes(g.check(["pointers", "--golden-dir", found[0], "--golden-dir", found[1]]))


@pytest.mark.skipif(GIT is None, reason="git is not on PATH")
def test_pointers_mode_on_a_signed_golden_dir_reads_what_git_stores(tmp_path):
    # Once signed, the dev PC working tree holds real WAVs and git holds pointers.
    renders = g.fake_renders()
    root = tmp_path / "root"
    golden = g.signed_copy(root, {k: (g.sha256_bytes(w), key) for k, (w, key) in renders.items()})
    git(root, "init", "-q")
    git(root, "add", "-A")
    g.signed_copy(root, renders)
    fails(g.check(["pointers", "--golden-dir", golden]))
    stored = indexed_wavs(root, golden, tmp_path / "stored")
    assert len(list((stored / "wav").iterdir())) == 4
    passes(g.check(["pointers", "--golden-dir", stored]))
    # Must fail: a WAV that was committed without the LFS filter.
    git(root, "add", "-A")
    r = g.check(["pointers", "--golden-dir", indexed_wavs(root, golden, tmp_path / "plain")])
    fails(r)
    assert g.line_with(r, "focus-48000.wav"), g.output(r)


@pytest.fixture
def golden_repo(tmp_path):
    if GIT is None:
        pytest.skip("git is not on PATH")
    root = tmp_path / "repo"
    (root / "golden" / "records").mkdir(parents=True)
    git(root, "init", "-q")
    git(root, "config", "core.autocrlf", "false")
    g.write_json(root / "golden" / "manifest.json", {"source": "x", "entries": []})
    (root / "golden" / "records" / "keep.json").write_text("{}\n", encoding="utf-8")
    (root / "README.md").write_text("readme\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "base")
    return root


def unchanged(repo):
    return g.check(["unchanged", "--repo-root", repo, "--golden-dir", repo / "golden"], cwd=repo)


def test_unchanged_clean_passes(golden_repo):
    passes(unchanged(golden_repo))


def test_unchanged_change_outside_golden_passes(golden_repo):
    (golden_repo / "README.md").write_text("changed\n", encoding="utf-8")
    (golden_repo / "new.txt").write_text("new\n", encoding="utf-8")
    passes(unchanged(golden_repo))


def test_unchanged_untracked_file_fails(golden_repo):
    (golden_repo / "golden" / "records" / "x-48000.json").write_text("{}\n", encoding="utf-8")
    r = unchanged(golden_repo)
    fails(r)
    assert g.line_with(r, "x-48000.json"), g.output(r)


def test_unchanged_untracked_wav_in_new_dir_fails(golden_repo):
    (golden_repo / "golden" / "wav").mkdir()
    (golden_repo / "golden" / "wav" / "x-48000.wav").write_bytes(b"RIFF")
    r = unchanged(golden_repo)
    fails(r)
    assert g.line_with(r, "x-48000.wav"), g.output(r)


def test_unchanged_modified_file_fails(golden_repo):
    (golden_repo / "golden" / "manifest.json").write_text('{"source": "y", "entries": []}\n', encoding="utf-8")
    r = unchanged(golden_repo)
    fails(r)
    assert g.line_with(r, "manifest.json"), g.output(r)


def test_unchanged_not_a_git_repo_exits_2(tmp_path):
    plain = tmp_path / "plain"
    (plain / "golden").mkdir(parents=True)
    env = g.clean_env(GIT_CEILING_DIRECTORIES=str(tmp_path))
    r = g.check(["unchanged", "--repo-root", plain, "--golden-dir", plain / "golden"], env=env, cwd=plain)
    assert r.returncode == 2, g.output(r)
