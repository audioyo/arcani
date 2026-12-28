"""The Story 6.2 listening checklist (SPEC-6-2 CAP-1 to CAP-3; companion
`listening-checklist.md`, Checklist items and Setup and coverage).

Contract with `docs/listening-checklist.md`:

- CAP-1: each of the seven items of the companion table (the test reads the
  table and checks it equals listening_common.ITEMS) has its own `### `
  heading that starts with the item name; the S0.4 wording check
  (`tools/check_wording.py`) passes on the checklist and on
  `docs/listening-results/`.
- CAP-2: each item section asks a question (holds a `?`), says what to
  listen for (`listen for`), and uses no feeling or outcome word
  (FEELING_WORDS); the checklist says items take a yes or no answer with an
  optional note and the time heard.
- CAP-3: it names Reaper (full-length playback) and RX spectral view
  (clicks); one line states the full 48 kHz listen on headphones; one line
  states earbuds for the 44.1 kHz spot check; the carrier audibility item
  names earbuds; one line states the spot check window as `<W> s before`
  and `<W> s after` each transition-list entry, where W is the value of
  threshold row `spot-check-window` (Audio, 2026-12-19), never a
  literal here; one line asks that each layer be named by carrier,
  modulation type, and rate read from the recipe (CLAUDE.md rules 2 and 5).
- Result file section: a heading holding `Result file` that names
  `docs/listening-results/<stem>-<rate>.md`, `TEMPLATE.md`, the record field
  `listening_result`, the checker `tools/check_listening_result.py`, and
  (Story 6.7) `--new-result`, `--status`, and the field `wav sha256`; the
  checklist no longer says that no tool reads the answers, the verdict, or
  the draft's agreement with the file. The plan's v0.1 "Done when" line asks
  for RX only for a suspected click.

Must-fails, doctored here: a checklist text missing one item, an item asking
about a feeling, and a window line with another number, each caught by the
same helpers the real checks use.
"""

import re

import pytest

import listening_common as lc
from assertions import row

# Feeling and outcome words an item must not use (CAP-2). The wording check
# covers claim terms; these cover what a plain listener might be asked about
# besides the sound.
FEELING_WORDS = (
    "feel", "feels", "feeling", "feelings", "felt", "mood", "calm", "calmer", "calming", "relaxed", "relaxing",
    "relaxation", "sleepy", "drowsy", "asleep", "focused", "concentration", "concentrate", "energized", "alert",
    "anxious", "anxiety", "stress", "stressed", "emotion", "emotional", "help", "helps", "helped", "improve",
    "improves", "improved", "benefit", "benefits", "effect", "effects", "brain", "wellbeing", "heal", "healing",
)
FEELING_RE = re.compile(r"\b(" + "|".join(FEELING_WORDS) + r")\b", re.IGNORECASE)


def checklist_text():
    assert lc.CHECKLIST.is_file(), f"missing {lc.CHECKLIST} (Story 6.2, CAP-1)"
    return lc.CHECKLIST.read_text(encoding="utf-8")


def sections(text):
    """[(heading, body)] of every `### ` section, body up to the next heading of any level."""
    out = []
    parts = re.split(r"^(#{1,6} .+)$", text, flags=re.M)
    for i in range(1, len(parts), 2):
        if parts[i].startswith("### "):
            out.append((parts[i][4:].strip(), parts[i + 1]))
    return out


def item_sections(text):
    """{item: [bodies]} of `### ` sections whose heading starts with the item name."""
    found = {item: [] for item in lc.ITEMS}
    for heading, body in sections(text):
        for item in lc.ITEMS:
            if heading.lower().startswith(item.lower()):
                found[item].append(body)
    return found


def missing_items(text):
    return [item for item, bodies in item_sections(text).items() if len(bodies) != 1]


def feeling_hits(text):
    return {item: sorted({m.group(0).lower() for b in bodies for m in FEELING_RE.finditer(b)})
            for item, bodies in item_sections(text).items() if any(FEELING_RE.search(b) for b in bodies)}


def paragraphs(text):
    """Lines and list items, joined when wrapped: each blank-line or bullet separated block."""
    blocks = re.split(r"\n\s*\n|\n(?=\s*[-*] )|\n(?=\|)", text)
    return [" ".join(b.split()) for b in blocks if b.strip()]


def number_text(x):
    x = float(x)
    return str(int(x)) if x == int(x) else repr(x)


def window_lines(text, w):
    w = re.escape(number_text(w))
    return [p for p in paragraphs(text)
            if re.search(rf"\b{w} s before\b", p) and re.search(rf"\b{w} s after\b", p)
            and "transition" in p.lower()]


# ------------------------------------------------------------ the spec the tests read


def test_companion_items_are_the_pinned_seven():
    text = lc.COMPANION.read_text(encoding="utf-8")
    assert tuple(lc.md_table(text, "Checklist items")) == lc.ITEMS


# ------------------------------------------------------------ CAP-1


def test_checklist_has_each_item_once():
    text = checklist_text()
    assert missing_items(text) == [], (missing_items(text), [h for h, _ in sections(text)])


def test_wording_check_passes_on_checklist_and_results():
    assert lc.RESULTS_DIR.is_dir(), f"missing {lc.RESULTS_DIR} (Story 6.2, CAP-4)"
    r = lc.run(lc.WORDING, [lc.CHECKLIST, lc.RESULTS_DIR])
    assert r.returncode == 0, lc.output(r)


def test_checklist_has_no_em_dash():
    assert chr(0x2014) not in checklist_text()


# ------------------------------------------------------------ CAP-2


def test_each_item_asks_a_question_and_says_what_to_listen_for():
    found = item_sections(checklist_text())
    for item, bodies in found.items():
        assert len(bodies) == 1, item
        assert "?" in bodies[0], f"{item}: no question"
        assert "listen for" in bodies[0].lower(), f"{item}: does not say what to listen for"


def test_no_item_asks_about_feelings_or_outcomes():
    assert feeling_hits(checklist_text()) == {}


def test_checklist_says_how_an_item_is_answered():
    text = " ".join(checklist_text().split()).lower()
    assert "yes or no" in text
    assert "note" in text and "time" in text


# ------------------------------------------------------------ CAP-3


def test_checklist_names_the_tools():
    text = checklist_text()
    assert "Reaper" in text
    assert re.search(r"\bRX\b", text) and "spectral" in text.lower()
    reaper = [p for p in paragraphs(text) if "Reaper" in p and ("full length" in p.lower() or "full-length" in p.lower())]
    assert reaper, "no line names Reaper for full-length playback"
    rx = [p for p in paragraphs(text) if re.search(r"\bRX\b", p) and "click" in p.lower()]
    assert rx, "no line names RX spectral view for clicks"


def test_full_48k_listen_is_on_headphones():
    lines = [p for p in paragraphs(checklist_text())
             if "headphones" in p.lower() and "48 kHz" in p and "full" in p.lower()]
    assert lines, "no line states the full 48 kHz listen on headphones"


def test_44k_spot_check_is_on_earbuds():
    lines = [p for p in paragraphs(checklist_text())
             if "earbuds" in p.lower() and "44.1 kHz" in p and "spot check" in p.lower()]
    assert lines, "no line states earbuds for the 44.1 kHz spot check"


def test_carrier_audibility_item_names_earbuds():
    bodies = item_sections(checklist_text())["Carrier audibility on earbuds"]
    assert len(bodies) == 1 and "earbuds" in bodies[0].lower()


def test_spot_check_window_comes_from_the_threshold_row():
    r = row(lc.WINDOW_ROW)
    assert r.kind == "thresholds" and r.unit == "s", r
    assert r.value > 0, r
    assert window_lines(checklist_text(), r.value), \
        f"no line states the spot check from {number_text(r.value)} s before to {number_text(r.value)} s after each transition-list entry"


def test_spot_check_covers_every_transition_list_entry():
    text = " ".join(checklist_text().split()).lower()
    assert "transition list" in text or "transition-list" in text
    assert re.search(r"every (transition-list |transition list )?entry", text) or "each transition" in text


def test_layers_are_named_by_carrier_modulation_and_rate_from_the_recipe():
    lines = [p for p in paragraphs(checklist_text())
             if all(w in p.lower() for w in ("carrier", "modulation type", "rate", "recipe"))]
    assert lines, "no line asks that each layer be named by carrier, modulation type, and rate from the recipe"


# ------------------------------------------------------------ result file section


def test_checklist_has_a_result_file_section():
    text = checklist_text()
    m = re.search(r"^#+ [^\n]*Result file[^\n]*$(.*?)(?=^## |\Z)", text, flags=re.M | re.S)
    assert m, "no Result file heading"
    body = m.group(1)
    for needle in ("docs/listening-results/<stem>-<rate>.md", "TEMPLATE.md", "listening_result",
                   "tools/check_listening_result.py", "--new-result", "--status", "wav sha256"):
        assert needle in body, needle


def test_the_plan_asks_for_rx_only_for_a_suspected_click():
    # Audio's decision for the sign-off session (Story 6.7): it narrows the plan's v0.1 "Done when" line.
    plan = (lc.REPO_ROOT / "docs" / "project-plan.md").read_text(encoding="utf-8")
    lines = [line for line in plan.splitlines() if line.startswith("Done when:") and "golden files" in line]
    assert len(lines) == 1 and re.search(r"\bRX\b", lines[0]), lines
    assert re.search(r"suspected click", lines[0]), lines


def test_checklist_drops_what_the_sign_off_tool_now_checks():
    text = " ".join(checklist_text().split())
    for stale in ("No tool reads the answers or the verdict", "no tool compares them",
                  "does not notice a result file that was changed"):
        assert stale not in text, stale


# ------------------------------------------------------------ must-fails, doctored here


GOOD = "\n".join(
    f"### {item}\n\nListen for: something in the sound. Do you hear it?\n" for item in lc.ITEMS)


def test_doctored_checklist_missing_an_item_is_caught():
    assert missing_items(GOOD) == []
    doctored = GOOD.replace("### One ear louder", "### Something else")
    assert missing_items(doctored) == ["One ear louder"]


@pytest.mark.parametrize("word", ["feel", "Relaxed", "focused", "helps"])
def test_doctored_feeling_question_is_caught(word):
    assert feeling_hits(GOOD) == {}
    doctored = GOOD.replace("Do you hear it?", f"Do you hear it? Does it leave you {word}?", 1)
    assert feeling_hits(doctored) == {lc.ITEMS[0]: [word.lower()]}


def test_doctored_window_with_another_number_is_caught():
    # 7 and 3 are arbitrary helper inputs, not the window (read from the row above).
    good = "A spot check plays from 7 s before to 7 s after each transition-list entry."
    assert window_lines(good, 7)
    assert not window_lines(good.replace("7 s after", "3 s after"), 7)
    assert not window_lines(good, 3)
