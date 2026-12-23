"""Transition list of a recipe: what a 44.1 kHz spot check covers (Story 6.2).

Usage:
  python tools/transition_list.py RECIPE [--json]

Lists the opening, the opening end, every loop seam, every gain ramp or fade
start and end, and the ending, in time order (docs/listening-checklist.md;
docs/signal-spec.md, Loop, Frames and Gain ramps, Ramp frames). Rate cycles are
not entries: the full listen covers them. It reads the recipe JSON, the spot
check window (threshold row `spot-check-window`), and the burst width (range
row `burst-width`), and never runs the engine or the renderer.

- Default: a table naming each layer by carrier, modulation type, and rate,
  read from the recipe, then one line per entry with its kind, source,
  seconds, frames at 44100 and 48000 Hz, and spot check window.
- --json: one object with recipe, length_s, window_s, and entries, each with
  kind, source (a JSON Pointer into the recipe), seconds, frame_44100,
  frame_48000, window_start_s, and window_end_s.

Entries at the same time are all kept, in this order: opening, ramps (theta
reference, gamma PAC, binaural, master; ramp index; start before end), opening
end, seams, ending. Every window is clipped to the render.

It is not the validator: it rejects only what would make the list wrong.
Exit 0 when listed; 1 when the recipe cannot be read, with one line on stderr
and nothing on stdout; 2 on a usage error. Standard library only.
"""

import argparse
import json
import math
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TABLES = REPO_ROOT / "tests" / "tables"
WINDOW_ROW = "spot-check-window"
BURST_ROW = "burst-width"
RATES = (44100, 48000)
LAYERS = ("theta_reference", "gamma_pac", "binaural")
SCHEDULES = (*LAYERS, "master")
LAYER_LABELS = {"theta_reference": "theta reference", "gamma_pac": "gamma PAC", "binaural": "binaural"}
# Order of entries at the same time.
TIE_ORDER = {"opening": 0, "ramp_start": 1, "ramp_end": 1, "opening_end": 2, "seam": 3, "ending": 4}


class Unreadable(Exception):
    pass


# ------------------------------------------------------------ reading


def table_row(file_name, row_id):
    """{column: text} of one row of a tests/tables file."""
    path = TABLES / file_name
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError) as exc:
        raise Unreadable(f"cannot read {path}: {exc}") from exc
    header = lines[0].split("\t") if lines else []
    for line in lines[1:]:
        row = dict(zip(header, line.split("\t")))
        if row.get("id") == row_id:
            return row
    raise Unreadable(f"{path} has no row {row_id}")


def table_number(file_name, row_id, column, unit):
    row = table_row(file_name, row_id)
    try:
        value = float(row.get(column, ""))
    except ValueError:
        value = math.nan
    if row.get("unit") != unit or not (math.isfinite(value) and value > 0):
        raise Unreadable(f"{TABLES / file_name} row {row_id}: expected a {column} above 0 {unit}, "
                         f"found {row.get(column)!r} {row.get('unit')!r}")
    return value


def member(parent, pointer, key):
    if key not in parent:
        raise Unreadable(f"{pointer}/{key} is missing")
    return parent[key]


def number(parent, pointer, key):
    """A finite JSON number as a binary64."""
    value = member(parent, pointer, key)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        try:
            value = float(value)
        except OverflowError:
            value = math.inf
        if math.isfinite(value):
            return value
    raise Unreadable(f"{pointer}/{key} is not a finite number")


def time_s(parent, pointer, key):
    value = number(parent, pointer, key)
    if value < 0:
        raise Unreadable(f"{pointer}/{key} is below 0 s")
    return value


def text(parent, pointer, key):
    value = member(parent, pointer, key)
    if not isinstance(value, str):
        raise Unreadable(f"{pointer}/{key} is not a string")
    return value


def obj(value, pointer):
    if not isinstance(value, dict):
        raise Unreadable(f"{pointer or 'the recipe'} is not an object")
    return value


def load_recipe(path):
    try:
        return obj(json.loads(Path(path).read_text(encoding="utf-8")), "")
    except OSError as exc:
        raise Unreadable(f"cannot read the file: {exc.strerror or exc}") from exc
    except (ValueError, RecursionError) as exc:
        raise Unreadable(f"not JSON: {exc}") from exc


# ------------------------------------------------------------ entries


def seconds_to_samples(t_s, fs):
    """docs/signal-spec.md, Seconds-to-samples rule: nearest integer of the binary64 product, ties to even."""
    return round(t_s * fs)


def entry(kind, source, seconds, frames):
    return {"kind": kind, "source": source, "seconds": seconds,
            **{f"frame_{fs}": frame for fs, frame in zip(RATES, frames)}}


def ramp_entries(recipe):
    out = []
    for name in SCHEDULES:
        if name not in recipe:
            continue
        owner = obj(recipe[name], f"/{name}")
        if "gain" not in owner:
            continue
        pointer = f"/{name}/gain"
        gain = obj(owner["gain"], pointer)
        number(gain, pointer, "initial")
        ramps = gain.get("ramps", [])
        if not isinstance(ramps, list):
            raise Unreadable(f"{pointer}/ramps is not an array")
        for i, ramp in enumerate(ramps):
            source = f"{pointer}/ramps/{i}"
            obj(ramp, source)
            start, duration = time_s(ramp, source, "start_s"), time_s(ramp, source, "duration_s")
            number(ramp, source, "to")
            n0 = [seconds_to_samples(start, fs) for fs in RATES]
            # The length converts on its own, so a ramp lasts the same frames wherever it starts.
            n1 = [n + seconds_to_samples(duration, fs) for n, fs in zip(n0, RATES)]
            out.append(entry("ramp_start", source, start, n0))
            out.append(entry("ramp_end", source, start + duration, n1))
    return out


def loop_entries(recipe, length_s):
    if "loop" not in recipe:
        return []
    loop = obj(recipe["loop"], "/loop")
    opening, body = time_s(loop, "/loop", "opening_s"), time_s(loop, "/loop", "body_s")
    if body == 0:
        raise Unreadable("/loop/body_s is not above 0 s")
    for key, value in (("opening_s", opening), ("body_s", body)):
        # Loop, Whole-sample rule: otherwise the seams differ between the two rates.
        if not (value * 4).is_integer():
            raise Unreadable(f"/loop/{key} is not a multiple of 0.25 s (whole samples at 44100 and 48000 Hz)")
    o = [seconds_to_samples(opening, fs) for fs in RATES]
    b = [seconds_to_samples(body, fs) for fs in RATES]
    counts = {(seconds_to_samples(length_s, fs) - o[i] - 1) // b[i] for i, fs in enumerate(RATES)}
    if len(counts) != 1:
        raise Unreadable("/length_s gives a different seam count at 44100 and 48000 Hz")
    out = [entry("opening_end", "/loop/opening_s", opening, o)]
    for k in range(1, counts.pop() + 1):
        out.append(entry("seam", "/loop/body_s", opening + k * body, [oi + k * bi for oi, bi in zip(o, b)]))
    return out


def transition_list(recipe, window_s):
    """The entries of a recipe object, in list order, with their windows."""
    length_s = time_s(recipe, "", "length_s")
    entries = [entry("opening", "", 0.0, [0, 0]), *ramp_entries(recipe), *loop_entries(recipe, length_s),
               entry("ending", "/length_s", length_s, [seconds_to_samples(length_s, fs) for fs in RATES])]
    for e in entries:
        if e["seconds"] > length_s:
            raise Unreadable(f"{e['source']} puts a {e['kind']} at {number_text(e['seconds'])} s, after the session "
                             f"end at {number_text(length_s)} s")
        e["window_start_s"] = max(0.0, e["seconds"] - window_s)
        e["window_end_s"] = min(length_s, e["seconds"] + window_s)
    # Stable: ramps at the same time keep the schedule and index order they were built in.
    return sorted(entries, key=lambda e: (e["seconds"], TIE_ORDER[e["kind"]]))


# ------------------------------------------------------------ layer names


def number_text(x):
    return str(int(x)) if x.is_integer() else repr(x)


def rate_text(layer, pointer, rate_key, cycle_key):
    """`<rate> Hz`, with the span and period when the rate follows a cycle."""
    rate = number(layer, pointer, rate_key)
    out = f"{number_text(rate)} Hz"
    if cycle_key in layer:
        where = f"{pointer}/{cycle_key}"
        cycle = obj(layer[cycle_key], where)
        swing, period = number(cycle, where, "swing_hz"), number(cycle, where, "period_s")
        # Ten digits hide the last-place noise of the sum and the difference.
        out += f" (center; cycles over {rate - swing:.10g} to {rate + swing:.10g} Hz every {number_text(period)} s)"
    return out


def coupling_text(layer, pointer):
    coupling = text(layer, pointer, "coupling")
    if coupling == "uncoupled":
        return "uncoupled"
    if coupling not in ("smooth_swell", "bursts"):
        raise Unreadable(f"{pointer}/coupling is not uncoupled, smooth_swell, or bursts")
    phase = number_text(number(layer, pointer, "coupling_phase_deg"))
    if coupling == "smooth_swell":
        return f"smooth swell peaking at coupling phase {phase} degrees"
    width = number_text(table_number("ranges.tsv", BURST_ROW, "max", "ms"))
    return f"{width} ms bursts at coupling phase {phase} degrees"


def layer_name(name, layer):
    """A layer by carrier, modulation type, and rate, every value from the recipe."""
    pointer = f"/{name}"
    if name == "binaural":
        carrier = number_text(number(layer, pointer, "carrier_left_hz"))
        waveform = text(layer, pointer, "waveform") if "waveform" in layer else "sine"
        beat = rate_text(layer, pointer, "beat_rate_hz", "beat_rate_cycle")
        return f"{carrier} Hz left carrier, no modulation, one {waveform} per ear, binaural beat rate {beat}"
    carrier = number_text(number(layer, pointer, "carrier_hz"))
    depth = number_text(number(layer, pointer, "am_depth_percent"))
    if name == "theta_reference":
        shape = text(layer, pointer, "shape").replace("on_off", "on-off").replace("_", " ")
        kind = f"{shape} envelope"
    else:
        kind = coupling_text(layer, pointer)
    return f"{carrier} Hz carrier, AM at {rate_text(layer, pointer, 'rate_hz', 'rate_cycle')}, {kind}, {depth} percent depth"


def layer_names(recipe):
    return {name: layer_name(name, obj(recipe[name], f"/{name}")) for name in LAYERS if name in recipe}


# ------------------------------------------------------------ output


def table(header, rows):
    widths = [max(len(row[i]) for row in [header, *rows]) for i in range(len(header))]
    lines = [header, ["-" * w for w in widths], *rows]
    return ["| " + " | ".join(cell.ljust(w) for cell, w in zip(line, widths)) + " |" for line in lines]


def readable(recipe_arg, length_s, window_s, entries, names):
    rows = []
    for e in entries:
        layer = ""
        if e["kind"] in ("ramp_start", "ramp_end"):
            layer = names.get(e["source"].split("/")[1], "master gain, every layer")
        rows.append([e["kind"], e["source"], number_text(e["seconds"]), str(e["frame_44100"]), str(e["frame_48000"]),
                     f"{number_text(e['window_start_s'])} to {number_text(e['window_end_s'])}", layer])
    return "\n".join([
        f"Recipe: {recipe_arg} ({number_text(length_s)} s)",
        "",
        "Layers:",
        *table(["Layer", "Carrier, modulation type, and rate"],
               [[LAYER_LABELS[k], v] for k, v in names.items()] or [["none", ""]]),
        "",
        f"Transitions (spot check: {number_text(window_s)} s before to {number_text(window_s)} s after each, "
        "clipped to the render):",
        *table(["Kind", "Source", "Seconds", "Frame at 44100 Hz", "Frame at 48000 Hz", "Spot check (s)",
                "Layer that ramps"], rows),
    ])


def main(argv=None):
    parser = argparse.ArgumentParser(description="List a recipe's transitions for a spot check (Story 6.2).")
    parser.add_argument("recipe", help="recipe JSON file")
    parser.add_argument("--json", action="store_true", help="print the list as JSON")
    args = parser.parse_args(argv)
    try:
        window_s = table_number("thresholds.tsv", WINDOW_ROW, "value", "s")
        recipe = load_recipe(args.recipe)
        entries = transition_list(recipe, window_s)
        names = layer_names(recipe)
    except Unreadable as exc:
        print(f"transition_list: {args.recipe}: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"recipe": args.recipe, "length_s": recipe["length_s"], "window_s": window_s,
                          "entries": entries}, indent=2))
    else:
        print(readable(args.recipe, float(recipe["length_s"]), window_s, entries, names))
    return 0


if __name__ == "__main__":
    sys.exit(main())
