// Renderer: the stub chain with the real theta reference, gamma PAC layer, and
// binaural layer, per sample in the spec's operation order (docs/signal-spec.md,
// Stub chain, Theta reference, Gamma PAC layer, Coupling, Bursts, Binaural
// layer, and Rate curve, Per sample).

#include "render/renderer.hpp"

#include <algorithm>
#include <array>
#include <cstring>
#include <initializer_list>
#include <limits>

#include "core/envelope.hpp"
#include "core/limiter.hpp"
#include "core/rate_cycle.hpp"
#include "core/sine.hpp"

namespace arcani::render {

namespace {

void copy_out(double* dest, const double* block, std::size_t count) noexcept {
  if (dest != nullptr) {
    std::memcpy(dest, block, 2 * count * sizeof(double));
  }
}

}  // namespace

Renderer::Renderer(const plan::Plan& plan) noexcept
    : plan_(plan),
      cycle_phase_(plan.binaural.cycle_start),
      theta_cycle_phase_(plan.theta.cycle_start),
      gamma_cycle_phase_(plan.gamma.cycle_start) {}

void Renderer::seek(std::uint64_t frame) noexcept {
  position_ = frame;
  theta_phase_ = frame * plan_.theta.increment;              // mod 2^64 (unsigned wraparound)
  envelope_phase_ = frame * plan_.theta.envelope_increment;  // mod 2^64 (unsigned wraparound)
  gamma_phase_ = frame * plan_.gamma.increment;                       // mod 2^64 (unsigned wraparound)
  gamma_envelope_phase_ = frame * plan_.gamma.envelope_increment;     // mod 2^64 (unsigned wraparound)
  for (std::size_t c = 0; c < 2; ++c) {
    phase_[c] = frame * plan_.binaural.increment[c];  // mod 2^64 (unsigned wraparound)
  }
  cycle_phase_ = plan_.binaural.cycle_start + frame * plan_.binaural.cycle_increment;  // mod 2^64
  theta_cycle_phase_ = plan_.theta.cycle_start + frame * plan_.theta.cycle_increment;  // mod 2^64
  gamma_cycle_phase_ = plan_.gamma.cycle_start + frame * plan_.gamma.cycle_increment;  // mod 2^64
}

void Renderer::render_block(std::size_t count) noexcept {
  const std::uint64_t end = plan_.frame_count;
  const std::uint64_t live_left = position_ < end ? end - position_ : 0;
  const std::size_t live = static_cast<std::size_t>(std::min<std::uint64_t>(live_left, count));
  const auto& ears = plan_.binaural;
  const auto& osc = plan_.theta;
  const auto& gam = plan_.gamma;
  for (std::size_t i = 0; i < count; ++i) {
    // Rate curve (Story 2.6): a curved envelope phase is the accumulator plus
    // U of its own rate cycle; without a cycle U is 0 and the phase is the
    // accumulator's. The theta envelope, the swell, and the burst gate all
    // read the curved theta envelope phase.
    std::uint64_t theta_envelope = envelope_phase_;
    std::uint64_t gamma_envelope = gamma_envelope_phase_;
    if (i < live && osc.cycle) {
      theta_envelope += core::rate_cycle_offset(theta_cycle_phase_, osc.cycle_k, osc.cycle_c0);  // mod 2^64
    }
    if (i < live && gam.cycle) {
      gamma_envelope += core::rate_cycle_offset(gamma_cycle_phase_, gam.cycle_k, gam.cycle_c0);  // mod 2^64
    }
    double theta_sample = 0.0;
    if (i < live && osc.present) {
      // Theta reference, Per sample: depth law, then the carrier.
      const double e = core::envelope(osc.shape, theta_envelope, osc.edge_units, osc.half_on_units);
      const double a = 1.0 - osc.depth * (1.0 - e);
      theta_sample = a * core::sine(theta_phase_);
    }
    double gamma_sample = 0.0;
    if (i < live && gam.present) {
      // Gamma PAC layer, Per sample: the sine envelope at the gamma rate, the
      // depth (constant when uncoupled; Coupling: scaled by the swell; Bursts:
      // gated by the burst gate; each of the theta envelope phase, the only
      // signal they read), then the carrier.
      const double e = core::sine_envelope(gamma_envelope);
      double a = 0.0;
      if (gam.coupling == recipe::GammaCoupling::Bursts) {
        const double g = core::burst(theta_envelope, gam.coupling_phase_units, gam.burst_half_width_units,
                                     gam.burst_edge_units);
        a = 1.0 - (gam.depth * g) * (1.0 - e);
      } else if (gam.coupled) {
        const double s = core::swell(theta_envelope, gam.coupling_phase_units);
        a = 1.0 - (gam.depth * s) * (1.0 - e);
      } else {
        a = 1.0 - gam.depth * (1.0 - e);
      }
      gamma_sample = a * core::sine(gamma_phase_);
    }
    // Binaural layer: the right ear's phase is phase_C + U mod 2^64 (Rate
    // curve, Engine); U reads only the beat rate cycle phase. Without a
    // cycle U is 0 and the right phase is the stub's.
    std::uint64_t right_offset = 0;
    if (i < live && ears.cycle) {
      right_offset = core::rate_cycle_offset(cycle_phase_, ears.cycle_k, ears.cycle_c0);
    }
    const std::array<std::uint64_t, 2> ear_phase{phase_[0], phase_[1] + right_offset};  // mod 2^64
    // Gain ramps (Story 4.4): one gain per schedule and frame, the same in
    // both channels; 1.0 without a gain member.
    double g_theta = 1.0;
    double g_gamma = 1.0;
    double g_binaural = 1.0;
    double g_master = 1.0;
    if (i < live) {
      const std::uint64_t n = position_ + i;
      g_theta = plan::gain_at(plan_.theta_gain, n);
      g_gamma = plan::gain_at(plan_.gamma_gain, n);
      g_binaural = plan::gain_at(plan_.binaural_gain, n);
      g_master = plan::gain_at(plan_.master_ramp, n);
    }
    for (std::size_t c = 0; c < 2; ++c) {
      const std::size_t k = 2 * i + c;
      if (i < live) {
        const double theta = theta_sample;                       // theta reference before gain, same in both channels
        const double theta_g = theta * g_theta;                  // after gain
        const double gamma = gamma_sample;                       // gamma PAC layer before gain, same in both channels
        const double gamma_g = gamma * g_gamma;                  // after gain
        const double bus = theta_g + gamma_g;                    // stereo bus, within channel c
        const double bin = ears.amplitude[c] * core::sine(ear_phase[c]);  // binaural ear c before gain, a pure sine
        const double bin_g = bin * g_binaural;                   // after gain: one gain for both ears
        const double join = bus + bin_g;                         // binaural join, ear c to channel c only
        const double master_g = (join * plan_.master_gain) * g_master;  // loudness gain (Story 4.2), then the master gain
        theta_[k] = theta;
        theta_gained_[k] = theta_g;
        gamma_[k] = gamma;
        gamma_gained_[k] = gamma_g;
        bus_[k] = bus;
        binaural_[k] = bin;
        binaural_gained_[k] = bin_g;
        join_[k] = join;
        master_gained_[k] = master_g;  // the limiter input (Story 4.5)
      } else {
        theta_[k] = 0.0;
        theta_gained_[k] = 0.0;
        gamma_[k] = 0.0;
        gamma_gained_[k] = 0.0;
        bus_[k] = 0.0;
        binaural_[k] = 0.0;
        binaural_gained_[k] = 0.0;
        join_[k] = 0.0;
        master_gained_[k] = 0.0;
      }
      phase_[c] += ears.increment[c];
    }
    // Stereo-linked limiter (Story 4.5; Limiter, Law): one r from both
    // channels' limiter inputs, applied to each channel alone. Past the
    // session end the input is +0.0, so r = 1.0 and the output +0.0.
    const std::size_t left = 2 * i;
    const double r = core::limiter_gain(master_gained_[left], master_gained_[left + 1], plan_.limiter_ceiling);
    for (std::size_t c = 0; c < 2; ++c) {
      limiter_gain_[left + c] = r;
      master_[left + c] = master_gained_[left + c] * r;
    }
    theta_phase_ += osc.increment;
    envelope_phase_ += osc.envelope_increment;
    gamma_phase_ += gam.increment;
    gamma_envelope_phase_ += gam.envelope_increment;
    cycle_phase_ += ears.cycle_increment;
    theta_cycle_phase_ += osc.cycle_increment;
    gamma_cycle_phase_ += gam.cycle_increment;
  }
}

void Renderer::render(double* out, std::size_t frames, Taps taps) noexcept {
  constexpr std::uint64_t kMax = std::numeric_limits<std::uint64_t>::max();
  while (frames > 0) {
    const std::size_t in_block = kBlockFrames - static_cast<std::size_t>(position_ % kBlockFrames);
    const std::size_t count = std::min(frames, in_block);
    render_block(count);
    copy_out(out, master_.data(), count);
    copy_out(taps.theta_reference, theta_.data(), count);
    copy_out(taps.gamma_pac, gamma_.data(), count);
    copy_out(taps.stereo_bus, bus_.data(), count);
    copy_out(taps.binaural_join, join_.data(), count);
    copy_out(taps.master, master_.data(), count);
    copy_out(taps.theta_reference_gained, theta_gained_.data(), count);
    copy_out(taps.gamma_pac_gained, gamma_gained_.data(), count);
    copy_out(taps.binaural, binaural_.data(), count);
    copy_out(taps.binaural_gained, binaural_gained_.data(), count);
    copy_out(taps.master_gained, master_gained_.data(), count);
    copy_out(taps.limiter_gain, limiter_gain_.data(), count);
    out += 2 * count;
    for (double** tap : {&taps.theta_reference, &taps.gamma_pac, &taps.stereo_bus, &taps.binaural_join,
                         &taps.master, &taps.theta_reference_gained, &taps.gamma_pac_gained, &taps.binaural,
                         &taps.binaural_gained, &taps.master_gained, &taps.limiter_gain}) {
      if (*tap != nullptr) {
        *tap += 2 * count;
      }
    }
    position_ = position_ > kMax - count ? kMax : position_ + count;
    frames -= count;
  }
}

}  // namespace arcani::render
