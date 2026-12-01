// Stereo-linked limiter law (docs/signal-spec.md, Limiter, Law; Story 4.5).

#ifndef ARCANI_CORE_LIMITER_HPP
#define ARCANI_CORE_LIMITER_HPP

namespace arcani::core {

// The limiter gain r of one frame: a_L = |m_l|, a_R = |m_r|, p the larger
// (a_L when equal); p > ceiling gives ceiling / p (one rounding), else 1.0
// exactly, with no division. A ceiling of +infinity (measure mode) gives
// 1.0 on every frame. Both channels are then multiplied by the same r.
double limiter_gain(double m_l, double m_r, double ceiling) noexcept;

}  // namespace arcani::core

#endif  // ARCANI_CORE_LIMITER_HPP
