"""The one render scan (Story 5.2; docs/signal-spec.md, Render scans).

Every engine render in a sweep passes through it: NaN or infinite values in
the output and every tap it is given (row `invalid-samples`), clicks over the
whole render in overlapping chunks (rows `click-level`, `click-highpass`,
the Story 2.1 tool unchanged), and dropouts with the designed silences
exempt (row `dropout-length`). Invalid samples are checked first: a render
with one reports it, and its clicks and dropouts as `not checked: invalid
samples` (decision 11).

- STREAMS: the output and the eleven taps, in check order; TAP_FILES the
  tap dump file stem of each.
- exempt(recipe, fs, start, count): bool array (count, 2), column 0 left,
  1 right: the exempt frames of [start, start + count) (Render scans,
  Exempt frames). Gain zero frames by exact integer intervals; the theta
  on-off off share at 100 percent depth from the envelope phase of the
  Python reference (reference/theta.py, reference/rate_curve.py).
- exempt_intervals(recipe, fs, start, count): [left, right], each merged
  (s, e) intervals of absolute frames.
- scan_render(name, fs, output, taps=None, recipe=None, first=0,
  exempt=None): the scan of one whole interleaved output (and any taps).
- StreamScanner(name, fs, frames, recipe=None, first=0): the same scan fed
  in parts (`feed`, then `finish`); it keeps the open zero run and the click
  chunk overlap between reads, so its report equals scan_render's.

Report: {"name", "fs", "first", "frames", "result", "invalid": [...],
"clicks": [left, right], "dropouts": [left, right], "failures": [str]}.

NumPy, the standard library, and reference/ (for the on-off off share only).
"""

from __future__ import annotations

import importlib
import math
import sys
from pathlib import Path

import numpy as np

from . import clicks, dropouts, invalid, row

STREAMS = ("output", "theta", "gamma", "bus", "join", "master", "theta_gained", "gamma_gained", "binaural",
           "binaural_gained", "master_gained", "limiter_gain")
TAP_FILES = {s: ("out" if s == "output" else s) for s in STREAMS}
CHANNELS = ("left", "right")
FAST_S = 60.05
NOT_CHECKED = "not checked: invalid samples"
NOTHING = "nothing to check"
_TWO_64 = 2 ** 64
_HALF = 2 ** 63


def seconds_to_samples(t_s, fs) -> int:
    """Core, Seconds-to-samples rule: binary64 t_s * fs, then the nearest integer, ties to even."""
    t = float(t_s)
    if not (t >= 0.0) or math.isinf(t):
        return 0
    x = t * float(fs)
    if x >= 2.0 ** 64:
        return 0
    return int(round(x))


def session_frames(recipe, fs) -> int:
    return seconds_to_samples(recipe["length_s"], fs)


def fast_frames(recipe, fs) -> int:
    """The fast-tier render length: min(N, seconds_to_samples(60.05, fs))."""
    return min(session_frames(recipe, fs), seconds_to_samples(FAST_S, fs))


# ------------------------------------------------------------ exempt frames


def _reference(name):
    root = str(Path(__file__).resolve().parents[2])
    if root not in sys.path:
        sys.path.insert(0, root)
    return importlib.import_module(f"reference.{name}")


def _merge(intervals):
    merged = []
    for s, e in sorted(intervals):
        if s >= e:
            continue
        if merged and s <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def _intersect(a, b):
    out = []
    i = j = 0
    while i < len(a) and j < len(b):
        s, e = max(a[i][0], b[j][0]), min(a[i][1], b[j][1])
        if s < e:
            out.append((s, e))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return out


def gain_zero_intervals(gain, fs, end):
    """The zero frames of one gain schedule in [0, end) (Gain ramps, Silent theta reference), merged."""
    if gain is None:
        return []
    out = []
    t = 0
    value = float(gain["initial"])
    for ramp in gain.get("ramps", []):
        n0 = seconds_to_samples(ramp["start_s"], fs)
        n1 = n0 + seconds_to_samples(ramp["duration_s"], fs)
        a, b = value, float(ramp["to"])
        if value == 0.0 and n0 > t:
            out.append((t, n0))           # a hold at 0 before the ramp
        if a == 0.0 and b == 0.0:
            out.append((n0, n1))          # a ramp from 0 to 0
        elif a == 0.0:
            out.append((n0, n0 + 1))      # the first frame of a ramp from 0
        t, value = n1, b
    if value == 0.0:
        out.append((t, end))              # a hold at 0 after the last ramp
    return [(s, min(e, end)) for s, e in _merge(out) if s < end]


def _theta_off_share(theta) -> bool:
    return (theta is not None and theta.get("shape") == "smoothed_on_off"
            and float(theta["am_depth_percent"]) == 100.0)


def _theta_off_mask(theta, fs, start, count) -> np.ndarray:
    """Frames of [start, start + count) in the on-off off share, m >= H, by the reference envelope phase."""
    ideal = _reference("ideal")
    rate_curve = _reference("rate_curve")
    theta_ref = _reference("theta")
    n = np.arange(start, start + count, dtype=np.uint64)
    inc_e = np.uint64(ideal.phase_increment(float(theta["rate_hz"]), fs))
    p = n * inc_e + rate_curve.offset_units(theta.get("rate_cycle"), fs, n)   # wraps modulo 2^64
    m = np.where(p < np.uint64(_HALF), p, np.uint64(0) - p)
    return m >= np.uint64(theta_ref.half_on_units())


def _silent_intervals(recipe, layer, fs, end):
    """The frames of [0, end) where a layer is silent by its gain alone (an absent layer everywhere)."""
    holder = recipe.get(layer)
    if holder is None:
        return [(0, end)]
    return gain_zero_intervals(holder.get("gain"), fs, end)


def _closed_form(recipe, fs, end):
    """(the layers' common silence without the theta off share, the master zero frames) in [0, end)."""
    theta = _silent_intervals(recipe, "theta_reference", fs, end)
    layers = _intersect(_intersect(theta, _silent_intervals(recipe, "gamma_pac", fs, end)),
                        _silent_intervals(recipe, "binaural", fs, end))
    master = gain_zero_intervals((recipe.get("master") or {}).get("gain"), fs, end)
    return layers, master


def _mask(intervals, start, count):
    m = np.zeros(count, dtype=bool)
    for s, e in intervals:
        lo, hi = max(s, start), min(e, start + count)
        if lo < hi:
            m[lo - start:hi - start] = True
    return m


def exempt(recipe, fs, start, count) -> np.ndarray:
    """The exempt frames of [start, start + count), shape (count, 2): left, right."""
    start, count = int(start), int(count)
    end = max(session_frames(recipe, fs), start + count)
    theta = recipe.get("theta_reference")
    if _theta_off_share(theta):
        silent_theta = (_mask(_silent_intervals(recipe, "theta_reference", fs, end), start, count)
                        | _theta_off_mask(theta, fs, start, count))
        others = _intersect(_silent_intervals(recipe, "gamma_pac", fs, end),
                            _silent_intervals(recipe, "binaural", fs, end))
        ear = silent_theta & _mask(others, start, count)
        master = gain_zero_intervals((recipe.get("master") or {}).get("gain"), fs, end)
        ear |= _mask(master, start, count)
    else:
        layers, master = _closed_form(recipe, fs, end)
        ear = _mask(_merge(layers + master), start, count)
    # The binaural layer reaches each ear with one gain for both, so both ears match.
    return np.stack([ear, ear], axis=1)


def _intervals_of(mask, start):
    edges = np.diff(np.concatenate(([0], mask.astype(np.int8), [0])))
    starts = np.flatnonzero(edges == 1)
    ends = np.flatnonzero(edges == -1)
    return [(int(start) + int(s), int(start) + int(e)) for s, e in zip(starts, ends)]


def exempt_intervals(recipe, fs, start, count, chunk=1 << 20):
    """[left, right] exempt intervals of absolute frames in [start, start + count), merged."""
    start, count = int(start), int(count)
    stop = start + count
    if not _theta_off_share(recipe.get("theta_reference")):
        end = max(session_frames(recipe, fs), stop)
        layers, master = _closed_form(recipe, fs, end)
        ear = [(max(s, start), min(e, stop)) for s, e in _merge(layers + master) if s < stop and e > start]
        return [list(ear), list(ear)]
    ear = []
    for at in range(start, stop, chunk):
        n = min(chunk, stop - at)
        ear = _merge(ear + _intervals_of(exempt(recipe, fs, at, n)[:, 0], at))
    return [list(ear), list(ear)]


# ------------------------------------------------------------ the scan


def _chunk_peak(core, c, x, s):
    """Filters one chunk of channel c starting at render frame s; records its peak outside the k ends."""
    k = core.k
    y = clicks.highpass(x, core.fs)
    part = np.abs(y[k:y.size - k])
    i = int(np.argmax(part))
    peak = float(part[i])
    db = -math.inf if peak == 0.0 else 20.0 * math.log10(peak)
    frame = core.first + s + k + i
    if core.worst[c] is None or db > core.worst[c][0]:
        core.worst[c] = (db, frame)
    # The last chunk start F - L overlaps the previous chunk's checked part, so a
    # click there can be found twice: record each failing frame once per channel.
    if not db < core.level.value and all(f != frame for f, _ in core.click_failures[c]):
        core.click_failures[c].append((frame, db))


class _Scanner:
    """The scan state of one output stream: invalid samples, click chunks, zero runs."""

    def __init__(self, name, fs, frames, first, exempt_fn):
        self.name = name
        self.fs = int(fs)
        self.frames = int(frames)
        self.first = int(first)
        self.exempt_fn = exempt_fn
        self.fed = 0
        # Invalid samples of the output.
        self.bad_count = 0
        self.bad_index = None
        self.bad_value = None
        # Clicks: chunk starts in render frames, the next one, the buffered frames.
        self.k = clicks.exclude_frames(self.fs)
        self.length = clicks.chunk_frames(self.fs, self.frames)
        self.nothing = self.frames <= 2 * self.k
        self.starts = [] if self.nothing else clicks.click_chunks(self.frames, self.length, self.k)
        self.next_chunk = 0
        self.buf = np.zeros((0, 2), dtype=np.float64)
        self.buf_start = 0
        self.worst = [None, None]        # (dBFS, frame) per channel
        self.click_failures = [[], []]   # (frame, dBFS) of each chunk over the row
        self.level = row(clicks.LEVEL_ROW)
        # Zero runs: the closed runs and the open run (start, length) per channel.
        self.runs = [[], []]
        self.open = [None, None]

    def feed(self, samples):
        a = np.asarray(samples, dtype=np.float64).ravel()
        if a.size % 2 != 0:
            raise ValueError(f"need whole stereo frames, got {a.size} samples")
        n = a.size // 2
        if self.fed + n > self.frames:
            raise ValueError(f"fed {self.fed + n} frames, more than the render's {self.frames}")
        if n == 0:
            return
        index, count = invalid.first_bad(a)
        if count:
            if self.bad_index is None:
                self.bad_index = 2 * self.fed + index
                self.bad_value = a[index]
            self.bad_count += count
        if self.bad_count == 0:
            block = a.reshape(n, 2)
            ex = self.exempt_fn(self.first + self.fed, n) if self.exempt_fn is not None else None
            self._zero_runs(block, ex)
            self._clicks(block)
        self.fed += n

    def _zero_runs(self, block, ex):
        n = block.shape[0]
        for c in (0, 1):
            z = block[:, c] == 0.0
            if ex is not None:
                z &= ~ex[:, c]
            starts, lengths = dropouts._runs_of(z)
            runs = [(self.first + self.fed + int(s), int(m)) for s, m in zip(starts, lengths)]
            if self.open[c] is not None:
                if runs and runs[0][0] == self.first + self.fed:
                    s0, m0 = self.open[c]
                    runs[0] = (s0, m0 + runs[0][1])
                else:
                    self.runs[c].append(self.open[c])
                self.open[c] = None
            if runs and runs[-1][0] + runs[-1][1] == self.first + self.fed + n:
                self.open[c] = runs.pop()
            self.runs[c].extend(runs)

    def _clicks(self, block):
        if self.nothing:
            return
        self.buf = np.concatenate((self.buf, block)) if self.buf.size else block.copy()
        while self.next_chunk < len(self.starts):
            s = self.starts[self.next_chunk]
            if self.buf_start + self.buf.shape[0] < s + self.length:
                break
            part = self.buf[s - self.buf_start:s - self.buf_start + self.length]
            for c in (0, 1):
                _chunk_peak(self, c, np.ascontiguousarray(part[:, c]), s)
            self.next_chunk += 1
        keep_from = (self.starts[self.next_chunk] if self.next_chunk < len(self.starts)
                     else self.buf_start + self.buf.shape[0])
        drop = keep_from - self.buf_start
        if drop > 0:
            self.buf = self.buf[drop:]
            self.buf_start = keep_from

    def finish(self):
        if self.fed != self.frames:
            raise ValueError(f"finished after {self.fed} of {self.frames} frames")
        for c in (0, 1):
            if self.open[c] is not None:
                self.runs[c].append(self.open[c])
                self.open[c] = None

    def report(self, tap_results=()):
        self.finish()
        name, fs = self.name, self.fs
        out_inv = invalid.result("output", self.bad_count, self.bad_index, self.bad_value, self.first)
        inv = [out_inv] + list(tap_results)
        failures = []
        for r in inv:
            if r["result"] != "pass":
                failures.append(f"{name} at {fs} Hz: invalid sample in {r['name']} at frame {r['frame']}, "
                                f"{r['channel']}: {r['value']} ({r['measured']} in all)")
        click_entries, drop_entries = [], []
        if failures:
            for c, side in enumerate(CHANNELS):
                click_entries.append(self._click_entry(side, "not checked", NOT_CHECKED, None, None))
                d = dropouts.result(f"{name} dropouts {side}", fs, [])
                d.update({"result": "not checked", "note": NOT_CHECKED, "measured": None})
                drop_entries.append(d)
        else:
            for c, side in enumerate(CHANNELS):
                if self.nothing:
                    click_entries.append(self._click_entry(side, "pass", NOTHING, None, None))
                else:
                    db, frame = self.worst[c]
                    fails = self.click_failures[c]
                    if fails:
                        f_frame, f_db = max(fails, key=lambda t: t[1])
                        click_entries.append(self._click_entry(side, "fail", f"click at frame {f_frame}", db, frame))
                        for f_frame, f_db in fails:
                            failures.append(f"{name} at {fs} Hz: click in {side} at frame {f_frame} ({f_db:.1f} dBFS)")
                    else:
                        click_entries.append(self._click_entry(side, "pass", "", db, frame))
                d = dropouts.result(f"{name} dropouts {side}", fs, self.runs[c])
                drop_entries.append(d)
                for s, m in d["failing"]:
                    failures.append(f"{name} at {fs} Hz: dropout in {side} at frame {s}, {m} samples")
        return {"name": name, "fs": fs, "first": self.first, "frames": self.frames,
                "result": "fail" if failures else "pass", "invalid": inv, "clicks": click_entries,
                "dropouts": drop_entries, "failures": failures}

    def _click_entry(self, side, result, note, measured, frame):
        return {"name": f"{self.name} clicks {side}", "row": clicks.LEVEL_ROW, "threshold": self.level.value,
                "unit": self.level.unit, "measured": measured, "result": result, "note": note, "frame": frame}


def _exempt_from_array(ex, first):
    ex = np.asarray(ex, dtype=bool)

    def fn(start, count):
        return ex[start - first:start - first + count]
    return fn


def _exempt_from_recipe(recipe, fs):
    if recipe is None:
        return None

    def fn(start, count):
        return exempt(recipe, fs, start, count)
    return fn


def scan_render(name, fs, output, taps=None, recipe=None, first=0, exempt=None) -> dict:
    """The scan of one whole render: `output` interleaved stereo of frames [first, first + F)."""
    out = np.asarray(output, dtype=np.float64).ravel()
    if out.size % 2 != 0:
        raise ValueError(f"need interleaved stereo, got {out.size} samples")
    frames = out.size // 2
    if exempt is not None:
        ex = np.asarray(exempt, dtype=bool)
        if ex.shape != (frames, 2):
            raise ValueError(f"exempt shape {ex.shape}, expected {(frames, 2)}")
        fn = _exempt_from_array(ex, first)
    else:
        fn = _exempt_from_recipe(recipe, fs)
    core = _Scanner(name, fs, frames, first, fn)
    core.feed(out)
    tap_results = []
    for s in STREAMS[1:]:
        if taps is not None and s in taps:
            tap_results.append(invalid.check(s, taps[s], first))
    return core.report(tap_results)


class StreamScanner:
    """The scan of a render read in parts: feed interleaved whole frames in order, then finish."""

    def __init__(self, name, fs, frames, recipe=None, first=0):
        self._core = _Scanner(name, fs, frames, first, _exempt_from_recipe(recipe, fs))

    @property
    def fed(self):
        return self._core.fed

    def feed(self, samples):
        self._core.feed(samples)

    def finish(self) -> dict:
        return self._core.report()
