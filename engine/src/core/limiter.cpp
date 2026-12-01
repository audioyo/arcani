// Stereo-linked limiter law (docs/signal-spec.md, Limiter, Law).

#include "core/limiter.hpp"

#include <cmath>

namespace arcani::core {

double limiter_gain(double m_l, double m_r, double ceiling) noexcept {
  const double a_l = std::fabs(m_l);
  const double a_r = std::fabs(m_r);
  const double p = a_l >= a_r ? a_l : a_r;
  if (p > ceiling) {
    return ceiling / p;
  }
  return 1.0;
}

}  // namespace arcani::core
