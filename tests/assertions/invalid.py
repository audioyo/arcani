"""Invalid-sample tool (Story 5.2; docs/signal-spec.md, Render scans, Invalid samples).

A sample is invalid when it is a NaN or an infinity (either sign). Row
`invalid-samples` is 0, so any invalid sample in the output or in any tap
fails the render.

- check(name, x, first=0): x is one stream, interleaved stereo (2 * frames
  samples) of frames [first, ...). The Story 1.4 report shape with measured
  the count of invalid samples, pass when it is at most the row; also
  `frame` and `channel` (`left` or `right`) of the first invalid sample,
  None on pass, `value` (`nan`, `inf`, or `-inf`), and the note
  "<value> at frame F, <channel>".
- first_bad(x): (index, count) of the first invalid sample of an
  interleaved array, index None when there is none.

NumPy and the standard library only.
"""

from __future__ import annotations

import math

import numpy as np

from . import row

ROW = "invalid-samples"
CHANNELS = ("left", "right")


def value_text(v) -> str:
    v = float(v)
    if math.isnan(v):
        return "nan"
    return "inf" if v > 0 else "-inf"


def first_bad(x) -> tuple[int | None, int]:
    a = np.asarray(x, dtype=np.float64).ravel()
    bad = ~np.isfinite(a)
    count = int(np.count_nonzero(bad))
    if count == 0:
        return None, 0
    return int(np.argmax(bad)), count


def result(name, count, first_index=None, value=None, first=0) -> dict:
    """The report entry for `count` invalid samples, the first at interleaved index first_index."""
    level = row(ROW)
    out = {"name": name, "row": ROW, "threshold": level.value, "unit": level.unit, "measured": int(count),
           "result": "pass" if count <= level.value else "fail", "note": "", "frame": None, "channel": None,
           "value": None}
    if count > 0 and first_index is not None:
        out["frame"] = int(first) + first_index // 2
        out["channel"] = CHANNELS[first_index % 2]
        out["value"] = value_text(value)
        out["note"] = f"{out['value']} at frame {out['frame']}, {out['channel']}"
    return out


def check(name, x, first=0) -> dict:
    a = np.asarray(x, dtype=np.float64).ravel()
    if a.size % 2 != 0:
        raise ValueError(f"need interleaved stereo, got {a.size} samples")
    index, count = first_bad(a)
    return result(name, count, index, None if index is None else a[index], first)
