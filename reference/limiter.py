"""Reference stereo-linked limiter (docs/signal-spec.md, Limiter; Story 4.5).

Implemented from the signal spec only, never from engine code, engine
binaries, or engine output (AD-16, AD-19).

- CEILING: C, the binary64 nearest 10^(-1/20) (-1 dBFS sample peak), the
  final-mode ceiling, from the spec's hex constant.
- apply(left, right, final): the two limiter input channels (float64 arrays
  of equal length) to (out_left, out_right, r). Per frame, in the spec's
  order: p = max(|left|, |right|); where p > C (final mode only) r = C / p,
  one binary64 division, else r = 1.0 exactly; each channel times the same
  r, one binary64 multiply. With final False, r is 1.0 on every frame (the
  measure-mode ceiling is +infinity) and the outputs equal the inputs.

NumPy and the standard library only.
"""

import numpy as np

CEILING = float.fromhex("0x1.c8520affa0a4bp-1")


def apply(left, right, final):
    left = np.asarray(left, dtype=np.float64)
    right = np.asarray(right, dtype=np.float64)
    if left.shape != right.shape:
        raise ValueError(f"limiter: channel shapes differ: {left.shape} and {right.shape}")
    p = np.maximum(np.abs(left), np.abs(right))
    r = np.ones(left.shape, dtype=np.float64)
    if final:
        acts = p > CEILING
        r[acts] = CEILING / p[acts]
    return left * r, right * r, r
