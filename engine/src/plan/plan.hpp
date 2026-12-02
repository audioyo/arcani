// Plan compile and the fixed stage list (Story 1.2; docs/signal-spec.md,
// Stub chain).
//
// compile() turns recipe text into an immutable Plan, or one blocking error
// naming parameter, value, rule, and limit. The plan holds everything the
// renderer needs (session length, theta reference carrier and envelope
// increments, depth, and edge lengths, gamma PAC carrier and envelope
// increments and depth, binaural increments and amplitudes, and the beat
// rate cycle constants), so render does no lookup and has no test branch: a
// muted ear is increment 0 and amplitude 0.0 in the plan.
//
// The stage order is fixed and is not a recipe field. Every stage writes
// channel c only from channel c of its inputs; the master chain limiter alone
// reads both channels, and only to derive one linked gain.

#ifndef ARCANI_PLAN_PLAN_HPP
#define ARCANI_PLAN_PLAN_HPP

#include <array>
#include <cstddef>
#include <cstdint>
#include <limits>
#include <optional>
#include <span>
#include <string>
#include <string_view>
#include <vector>

#include "core/envelope.hpp"
#include "recipe/recipe.hpp"
#include "validate/components.hpp"
#include "validate/spacing.hpp"

namespace arcani::plan {

// Values equal arc_stage_kind in arcani/arcani.h.
enum class StageKind : int {
  ThetaReference = 0,
  GammaPac = 1,
  StereoBus = 2,
  BinauralJoin = 3,
  MasterChain = 4
};

enum class ChannelUse {
  PerChannel,  // output channel c depends only on input channel c
  LinkedGain   // reads both channels only to derive one gain applied to each
};

struct StageDescriptor {
  StageKind kind;
  ChannelUse channel_use;
  std::array<int, 2> input_channel;  // output channel c reads input channel input_channel[c]
};

// The fixed stage list, in stage order. This table is the declared channel
// contract; it does not drive the renderer. The renderer's output is held to
// it by the muted-ear tests and the stub chain vector tests
// (tests/cpp/test_stages.cpp, tests/cpp/test_isolation.cpp).
std::span<const StageDescriptor> stage_descriptors() noexcept;

enum class Mode { Measure, Final };
enum class MuteEar { None, Left, Right };

// Largest recipe text compile accepts, in bytes (1 MiB).
inline constexpr std::size_t kMaxInputBytes = 1048576;

// Theta reference (docs/signal-spec.md, Theta reference): a carrier
// amplitude-modulated at the theta rate by one envelope shape, the same value
// in both channels. Carrier and envelope phases are each 0 at n = 0. Per
// sample: e = envelope(shape, phase_E, edge_units, half_on_units),
// a = 1.0 - depth * (1.0 - e), theta = a * sine(phase_T). Without a
// theta_reference field, present is false and theta is +0.0.
struct ThetaOscillator {
  bool present = false;
  std::uint64_t increment = 0;           // carrier: phase increment rule (carrier_hz, fs)
  std::uint64_t envelope_increment = 0;  // envelope: phase increment rule (rate_hz, fs)
  double depth = 0.0;                    // d = am_depth_percent / 100.0
  core::EnvelopeShape shape = core::EnvelopeShape::Sine;
  std::uint64_t edge_units = 0;     // W at rate_hz (the center rate with a rate cycle)
  std::uint64_t half_on_units = 0;  // H
  // Story 2.6 (Rate curve): with theta_reference.rate_cycle the envelope
  // phase is n * envelope_increment + rate_cycle_offset(p_P[n], cycle_k,
  // cycle_c0) mod 2^64, p_P[n] = cycle_start + n * cycle_increment mod 2^64.
  // Without one, cycle is false and every field below is 0.
  bool cycle = false;
  std::uint64_t cycle_start = 0;      // P0, coupling phase rule (start_phase_deg)
  std::uint64_t cycle_increment = 0;  // inc_P, phase increment rule (1.0 / period_s, fs)
  double cycle_k = 0.0;               // K = (swing_hz * period_s) * kInvTwoPi
  double cycle_c0 = 0.0;              // c0 = cycle_cosine(P0)
};

// Gamma PAC layer (docs/signal-spec.md, Gamma PAC layer, Coupling, and
// Bursts): a sine carrier amplitude-modulated at the gamma rate by the sine
// envelope, the same value in both channels. Carrier and envelope phases are
// each 0 at n = 0, and the envelope runs free for every coupling. Per sample:
// e = sine_envelope(phase_M); uncoupled, a = 1.0 - depth * (1.0 - e), a depth
// constant for the render; smooth swell, s = swell(phase_E,
// coupling_phase_units) and a = 1.0 - (depth * s) * (1.0 - e); bursts,
// g = burst(phase_E, coupling_phase_units, burst_half_width_units,
// burst_edge_units) and a = 1.0 - (depth * g) * (1.0 - e). The coupled factor
// reads the theta reference's envelope phase phase_E alone. Then
// gamma = a * sine(phase_G). Without a gamma_pac field, present is false and
// gamma is +0.0.
struct GammaOscillator {
  bool present = false;
  std::uint64_t increment = 0;           // carrier: phase increment rule (carrier_hz, fs)
  std::uint64_t envelope_increment = 0;  // envelope: phase increment rule (rate_hz, fs)
  double depth = 0.0;                    // d = am_depth_percent / 100.0
  recipe::GammaCoupling coupling = recipe::GammaCoupling::Uncoupled;  // the coupling kind
  bool coupled = false;                      // smooth_swell or bursts
  std::uint64_t coupling_phase_units = 0;    // C, coupling phase rule (coupled only)
  std::uint64_t burst_half_width_units = 0;  // Hb at the theta rate (bursts only)
  std::uint64_t burst_edge_units = 0;        // Wb at the theta rate (bursts only)
  // Story 2.6 (Rate curve): with gamma_pac.rate_cycle the gamma envelope
  // phase is n * envelope_increment + rate_cycle_offset(p_P[n], cycle_k,
  // cycle_c0) mod 2^64. Without one, cycle is false and every field below is 0.
  bool cycle = false;
  std::uint64_t cycle_start = 0;      // P0
  std::uint64_t cycle_increment = 0;  // inc_P
  double cycle_k = 0.0;               // K
  double cycle_c0 = 0.0;              // c0
};

// Binaural layer (docs/signal-spec.md, Binaural layer and Rate curve): a pure
// sine per ear, both phases 0 at n = 0. The left ear plays carrier_left_hz;
// the right ear plays f_C = carrier_left_hz + beat_rate_hz and, with a beat
// rate cycle, adds U[n] = rate_cycle_offset(p_P[n], cycle_k, cycle_c0) to
// its phase, p_P[n] = cycle_start + n * cycle_increment mod 2^64. Without a
// cycle, or with the right ear muted, cycle is false and the right phase is
// n * increment[1] mod 2^64, the stub's bits.
struct BinauralEars {
  std::array<std::uint64_t, 2> increment{0, 0};  // inc_L, inc_C
  std::array<double, 2> amplitude{0.0, 0.0};     // 1.0, or 0.0 when absent or muted
  bool cycle = false;                  // beat_rate_cycle present and the right ear not muted
  std::uint64_t cycle_start = 0;       // P0, coupling phase rule (start_phase_deg)
  std::uint64_t cycle_increment = 0;   // inc_P, phase increment rule (1.0 / period_s, fs)
  double cycle_k = 0.0;                // K = (swing_hz * period_s) * kInvTwoPi
  double cycle_c0 = 0.0;               // c0 = cycle_cosine(P0)
};

// Loop frames (docs/signal-spec.md, Loop, Frames; Story 2.7): the opening
// covers [0, opening_end_frame), body pass k starts at opening_end_frame +
// k * body_frames, and seam k (1 to seam_count) is that start for k >= 1,
// every seam below frame_count. The renderer never reads these: every sample
// is a function of its frame alone, so a seam is only a frame number. Without
// a loop field, present is false and every field is 0.
struct LoopFrames {
  bool present = false;
  std::uint64_t opening_end_frame = 0;  // O = seconds_to_samples(opening_s, fs)
  std::uint64_t body_frames = 0;        // B = seconds_to_samples(body_s, fs)
  std::uint64_t seam_count = 0;         // M = (N - O - 1) / B
};

// Gain schedule (docs/signal-spec.md, Gain ramps; Story 4.4): an initial
// gain and up to kMaxGainRamps ramps in time order, in frames. A default
// schedule (no gain member) is 1.0 on every frame.
inline constexpr std::size_t kMaxGainRamps = 8;  // row gain-ramp-count

struct GainRamp {
  std::uint64_t start_frame = 0;    // n0 = seconds_to_samples(start_s, fs)
  std::uint64_t length_frames = 0;  // L = seconds_to_samples(duration_s, fs)
  std::uint64_t end_frame = 0;      // n1 = n0 + L
  double from = 1.0;                // a: the gain before the ramp
  double to = 1.0;                  // b: the gain from n1 on
};

struct GainSchedule {
  double initial = 1.0;
  std::size_t count = 0;
  std::array<GainRamp, kMaxGainRamps> ramps{};
};

// Limiter, Ceiling (Story 4.5): C, the binary64 nearest 10^(-1/20), -1 dBFS
// sample peak, the -1 of row true-peak; tests cross-check it against the row.
inline constexpr double kLimiterCeiling = 0x1.c8520affa0a4bp-1;

// Gain ramps, Law: the gain at frame n, by exact integer comparisons.
double gain_at(const GainSchedule& s, std::uint64_t n) noexcept;

struct Plan {
  std::uint32_t sample_rate = 0;
  std::uint64_t frame_count = 0;  // seconds_to_samples(length_s, fs)
  std::string recipe_hash;        // from parse, 64 lowercase hex digits
  std::uint64_t seed = 0;         // the recipe seed
  ThetaOscillator theta;
  GammaOscillator gamma;
  BinauralEars binaural;
  LoopFrames loop;  // Story 2.7
  // Story 3.1 (docs/signal-spec.md, Components): the component table, left
  // ear rows first. The renderer never reads it; Story 3.2's spacing rule does.
  std::vector<validate::Component> components;
  // Story 3.2 (docs/signal-spec.md, Spacing, Margins): per ear the worst
  // spacing pair, empty with fewer than two layers in that ear.
  std::array<std::optional<validate::SpacingPair>, 2> spacing{};
  std::array<StageKind, 5> stages{};
  std::vector<recipe::Error> warnings;  // non-blocking; empty in v0.1
  // Story 4.2 (docs/signal-spec.md, Loudness gain): the recipe's loudness
  // hash (both modes), and the master chain's per-channel gain g: 1.0 in
  // measure mode, the stored gain's linear gain in final mode.
  std::string loudness_hash;
  double master_gain = 1.0;
  // Story 4.4 (docs/signal-spec.md, Gain ramps): the layer schedules and the
  // master ramp schedule (after master_gain).
  GainSchedule theta_gain;
  GainSchedule gamma_gain;
  GainSchedule binaural_gain;
  GainSchedule master_ramp;
  // Story 4.5 (docs/signal-spec.md, Limiter): the limiter ceiling C,
  // kLimiterCeiling in final mode and +infinity in measure mode, so the
  // render path has no mode branch.
  double limiter_ceiling = std::numeric_limits<double>::infinity();
};

struct CompileResult {
  std::optional<Plan> plan;  // empty on error
  recipe::Error error;
};

// Sample rates the engine renders natively (row sample-rates).
inline constexpr std::string_view kSampleRatesText = "44100 48000";

// Compiles recipe text. The caller has already checked the enum options.
// Throws only std::bad_alloc.
CompileResult compile(std::string_view utf8, Mode mode, std::uint32_t sample_rate, MuteEar mute);

}  // namespace arcani::plan

#endif  // ARCANI_PLAN_PLAN_HPP
