// Renderer over a compiled plan (Story 1.2; docs/signal-spec.md, Internal
// block size and Stub chain).
//
// Renders in internal blocks of kBlockFrames frames, buffered to any host
// request length. Every sample is a pure function of the plan and its sample
// index: each oscillator phase (the theta and gamma envelope accumulators
// included) at frame n is n * inc mod 2^64 (each rate cycle phase
// P0 + n * inc_P, and a curved envelope phase adds its closed-form U),
// so seek sets it directly and reads no earlier output. render() and seek()
// never allocate, throw, or do I/O; the constructor holds every buffer.

#ifndef ARCANI_RENDER_RENDERER_HPP
#define ARCANI_RENDER_RENDERER_HPP

#include <array>
#include <cstddef>
#include <cstdint>

#include "plan/plan.hpp"

namespace arcani::render {

// Internal block size in frames (docs/signal-spec.md, Internal block size).
inline constexpr std::size_t kBlockFrames = 64;

// Optional outputs of one render call; each null or 2 * frames doubles,
// interleaved left, right.
struct Taps {
  double* theta_reference = nullptr;
  double* gamma_pac = nullptr;
  double* stereo_bus = nullptr;
  double* binaural_join = nullptr;
  double* master = nullptr;
  // Story 4.4 (docs/signal-spec.md, Gain ramps, Taps).
  double* theta_reference_gained = nullptr;
  double* gamma_pac_gained = nullptr;
  double* binaural = nullptr;
  double* binaural_gained = nullptr;
  // Story 4.5 (docs/signal-spec.md, Limiter, Taps).
  double* master_gained = nullptr;  // the limiter input
  double* limiter_gain = nullptr;   // r, the same in both channels; 1.0 past the session end
};

class Renderer {
 public:
  explicit Renderer(const plan::Plan& plan) noexcept;

  // Writes `frames` frames to `out` and to each non-null tap.
  void render(double* out, std::size_t frames, Taps taps) noexcept;

  // The next rendered frame is `frame`.
  void seek(std::uint64_t frame) noexcept;

 private:
  using Block = std::array<double, 2 * kBlockFrames>;

  // Renders frames [position_, position_ + count) of one internal block into
  // the block buffers; count <= kBlockFrames.
  void render_block(std::size_t count) noexcept;

  const plan::Plan& plan_;
  std::uint64_t position_ = 0;
  std::uint64_t theta_phase_ = 0;     // carrier phase
  std::uint64_t envelope_phase_ = 0;  // theta envelope phase
  std::uint64_t gamma_phase_ = 0;     // gamma carrier phase
  std::uint64_t gamma_envelope_phase_ = 0;  // gamma envelope phase
  std::array<std::uint64_t, 2> phase_{0, 0};  // phase_L, phase_C (binaural)
  std::uint64_t cycle_phase_ = 0;              // beat rate cycle phase p_P (P0 at n = 0)
  std::uint64_t theta_cycle_phase_ = 0;        // theta rate cycle phase (Story 2.6)
  std::uint64_t gamma_cycle_phase_ = 0;        // gamma rate cycle phase (Story 2.6)
  Block theta_{};
  Block gamma_{};
  Block bus_{};
  Block join_{};
  Block master_{};
  Block theta_gained_{};     // Story 4.4
  Block gamma_gained_{};
  Block binaural_{};
  Block binaural_gained_{};
  Block master_gained_{};  // Story 4.5: the limiter input
  Block limiter_gain_{};   // Story 4.5: r
};

}  // namespace arcani::render

#endif  // ARCANI_RENDER_RENDERER_HPP
