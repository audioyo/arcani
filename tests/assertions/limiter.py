"""Limiter idle assertion (Story 4.5; docs/signal-spec.md, Limiter, Assertion).

- ROW: limiter-idle (0 samples with gain reduction).
- reduced_samples(output, master_gained, limiter_gain): over every channel
  sample k of three 1-D interleaved float64 arrays, the count of k where
  limiter_gain[k] is not exactly 1.0 or the bits of output[k] differ from
  the bits of master_gained[k] (so -0.0 against +0.0 counts). Arrays of
  different lengths or of an odd length raise ValueError; empty arrays
  give 0.
- check_limiter_idle(output, master_gained, limiter_gain): the report
  assertion shape (Story 1.4): name limiter_idle, row limiter-idle,
  threshold and unit from the row, measured the count as an int, pass when
  the count is at most the threshold, note "".

NumPy and the standard library only.
"""

from __future__ import annotations

import numpy as np

from . import row

ROW = "limiter-idle"
NAME = "limiter_idle"


def _array(x, what):
    a = np.ascontiguousarray(np.asarray(x, dtype=np.float64))
    if a.ndim != 1:
        raise ValueError(f"limiter idle: {what} is not 1-D (shape {a.shape})")
    return a


def reduced_samples(output, master_gained, limiter_gain) -> int:
    out = _array(output, "output")
    gained = _array(master_gained, "master_gained")
    gain = _array(limiter_gain, "limiter_gain")
    if not (out.size == gained.size == gain.size):
        raise ValueError(f"limiter idle: lengths differ: {out.size}, {gained.size}, {gain.size}")
    if out.size % 2 != 0:
        raise ValueError(f"limiter idle: odd sample count {out.size} (interleaved stereo)")
    bad = (gain != 1.0) | (out.view(np.uint64) != gained.view(np.uint64))
    return int(np.count_nonzero(bad))


def check_limiter_idle(output, master_gained, limiter_gain) -> dict:
    r = row(ROW)
    count = reduced_samples(output, master_gained, limiter_gain)
    return {"name": NAME, "row": ROW, "threshold": r.value, "unit": r.unit, "measured": count,
            "result": "pass" if count <= r.value else "fail", "note": ""}
