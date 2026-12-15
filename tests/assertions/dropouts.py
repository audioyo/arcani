"""Dropout tool (Story 5.2; docs/signal-spec.md, Render scans, Dropouts).

A dropout is a run of more than N consecutive non-exempt zero samples in one
output channel, N = seconds_to_samples(row `dropout-length` / 1000.0, fs):
44 at 44.1 kHz, 48 at 48 kHz. A zero is `x == 0.0`, so +0.0 and -0.0 both
count; a subnormal or any other nonzero value does not. Exempt frames (the
designed silences, `assertions.scan.exempt`) end a run, so a run that starts
or ends in an exempt stretch counts only its frames outside it.

- limit_frames(fs): N, read from row `dropout-length` (unit ms).
- zero_runs(x, exempt=None, first=0): the maximal runs of non-exempt zeros
  of the 1-D array x as (first + start index, length), in order.
- check(name, x, fs, exempt=None, first=0): the Story 1.4 report shape with
  measured the longest run in ms (0.0 without a run), pass when the longest
  run is at most N; also `limit_frames`, `longest` ((start, length) or
  None), and `failing` (every run longer than N).

Calibrated on Python-synthesized zero runs (tests/python/test_render_scan.py)
before it judges an engine render. NumPy and the standard library only.
"""

from __future__ import annotations

import numpy as np

from . import row

ROW = "dropout-length"


def limit_frames(fs) -> int:
    r = row(ROW)
    if r.unit != "ms":
        raise ValueError(f"row {ROW} unit is {r.unit}, expected ms")
    x = (r.value / 1000.0) * float(fs)   # binary64: one rounding each, then ties to even
    return int(round(x))


def _runs_of(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Starts and lengths of the True runs of a 1-D bool array."""
    if mask.size == 0:
        return np.zeros(0, dtype=np.int64), np.zeros(0, dtype=np.int64)
    edges = np.diff(np.concatenate(([0], mask.astype(np.int8), [0])))
    starts = np.flatnonzero(edges == 1)
    ends = np.flatnonzero(edges == -1)
    return starts.astype(np.int64), (ends - starts).astype(np.int64)


def zero_mask(x, exempt=None) -> np.ndarray:
    a = np.asarray(x, dtype=np.float64)
    if a.ndim != 1:
        raise ValueError(f"need one channel, got shape {a.shape}")
    z = a == 0.0
    if exempt is not None:
        e = np.asarray(exempt, dtype=bool)
        if e.shape != z.shape:
            raise ValueError(f"exempt shape {e.shape} differs from the signal's {z.shape}")
        z &= ~e
    return z


def zero_runs(x, exempt=None, first=0) -> list[tuple[int, int]]:
    starts, lengths = _runs_of(zero_mask(x, exempt))
    return [(int(first) + int(s), int(n)) for s, n in zip(starts, lengths)]


def result(name, fs, runs) -> dict:
    """The report entry for a channel's zero runs (shared with the stream scanner)."""
    level = row(ROW)
    limit = limit_frames(fs)
    longest = None
    for s, n in runs:
        if longest is None or n > longest[1]:
            longest = (s, n)
    failing = [(s, n) for s, n in runs if n > limit]
    measured = 0.0 if longest is None else longest[1] * 1000.0 / float(fs)
    out = {"name": name, "row": ROW, "threshold": level.value, "unit": level.unit, "measured": measured,
           "result": "fail" if failing else "pass", "note": "", "limit_frames": limit,
           "longest": longest, "failing": failing}
    if failing:
        s, n = failing[0]
        out["note"] = f"zero run at frame {s}, {n} samples"
    return out


def check(name, x, fs, exempt=None, first=0) -> dict:
    return result(name, fs, zero_runs(x, exempt, first))
