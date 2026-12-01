// Plan compile and the fixed stage list.

#include "plan/plan.hpp"

#include <limits>
#include <optional>
#include <string>
#include <utility>

#include "core/envelope.hpp"
#include "core/gain.hpp"
#include "core/phase.hpp"
#include "core/rate_cycle.hpp"
#include "validate/validate.hpp"

namespace arcani::plan {

namespace {

constexpr StageDescriptor kStages[] = {
    {StageKind::ThetaReference, ChannelUse::PerChannel, {0, 1}},
    {StageKind::GammaPac, ChannelUse::PerChannel, {0, 1}},
    {StageKind::StereoBus, ChannelUse::PerChannel, {0, 1}},
    {StageKind::BinauralJoin, ChannelUse::PerChannel, {0, 1}},
    {StageKind::MasterChain, ChannelUse::LinkedGain, {0, 1}},
};

CompileResult fail(std::string parameter, std::string value, std::string rule, std::string limit) {
  CompileResult r;
  r.error = {std::move(parameter), std::move(value), std::move(rule), std::move(limit)};
  return r;
}

// Loudness gain, Linear gain: the step count k of a stored gain v (range
// checked to -60 to 0 dB), then g = c^|k| by binary exponentiation, 1 / p
// for k < 0. Only multiplication, division, and exact integer steps (AD-9).
constexpr double kGainStep = 0x1.004b7e9b5ce5dp+0;  // the binary64 nearest 10^(1/2000)

double linear_gain(double gain_db) {
  const double x = 100.0 * gain_db;  // one rounding; |x| <= 6000 after the range check
  // k = round(x), a tie away from zero, in exact steps: |x| = n + f with n
  // its truncation (exact) and f the exact remainder.
  const bool negative = x < 0.0;
  const double a = negative ? -x : x;
  auto n = static_cast<std::uint64_t>(a);
  if (a - static_cast<double>(n) >= 0.5) {
    ++n;
  }
  std::uint64_t m = n;  // |k|
  double p = 1.0;
  double b = kGainStep;
  while (m > 0) {
    if (m % 2u == 1u) {
      p = p * b;
    }
    m = m / 2u;
    if (m > 0) {
      b = b * b;
    }
  }
  return negative && n > 0 ? 1.0 / p : p;
}

// The once-per-plan constants of a rate cycle (docs/signal-spec.md, Rate
// curve, Engine), written to the layer's cycle fields.
template <typename Layer>
void set_cycle(Layer& layer, const recipe::RateCycle& cycle, std::uint32_t sample_rate) {
  layer.cycle = true;
  layer.cycle_start = core::coupling_phase_units(cycle.start_phase_deg);
  layer.cycle_increment = core::phase_increment(1.0 / cycle.period_s, sample_rate);
  layer.cycle_k = (cycle.swing_hz * cycle.period_s) * core::kInvTwoPi;
  layer.cycle_c0 = core::cycle_cosine(layer.cycle_start);  // the per-sample function
}

core::EnvelopeShape envelope_shape(recipe::ThetaShape s) noexcept {
  switch (s) {
    case recipe::ThetaShape::SmoothedOnOff:
      return core::EnvelopeShape::SmoothedOnOff;
    case recipe::ThetaShape::Sawtooth:
      return core::EnvelopeShape::Sawtooth;
    case recipe::ThetaShape::ReverseSaw:
      return core::EnvelopeShape::ReverseSaw;
    case recipe::ThetaShape::Sine:
    case recipe::ThetaShape::Custom:  // rejected before the plan is built
      break;
  }
  return core::EnvelopeShape::Sine;
}

// Gain ramps, Ramp frames: a recipe gain member as a schedule at fs. The
// validator has checked the count, the ramp lengths, and the order.
GainSchedule schedule_of(const std::optional<recipe::Gain>& g, std::uint32_t sample_rate) {
  GainSchedule s;
  if (!g) {
    return s;
  }
  s.initial = g->initial;
  s.count = g->ramps.size() < kMaxGainRamps ? g->ramps.size() : kMaxGainRamps;
  double before = g->initial;
  for (std::size_t i = 0; i < s.count; ++i) {
    const recipe::GainRampField& r = g->ramps[i];
    GainRamp& out = s.ramps[i];
    out.start_frame = core::seconds_to_samples(r.start_s, sample_rate);
    out.length_frames = core::seconds_to_samples(r.duration_s, sample_rate);
    out.end_frame = out.start_frame + out.length_frames;
    out.from = before;
    out.to = r.to;
    before = r.to;
  }
  return s;
}

}  // namespace

double gain_at(const GainSchedule& s, std::uint64_t n) noexcept {
  double value = s.initial;
  for (std::size_t i = 0; i < s.count; ++i) {
    const GainRamp& r = s.ramps[i];
    if (n < r.start_frame) {
      return value;
    }
    if (n < r.end_frame) {
      return core::gain_ramp(r.from, r.to, n - r.start_frame, r.length_frames);
    }
    value = r.to;
  }
  return value;
}

std::span<const StageDescriptor> stage_descriptors() noexcept { return kStages; }

CompileResult compile(std::string_view utf8, Mode mode, std::uint32_t sample_rate, MuteEar mute) {
  if (utf8.size() > kMaxInputBytes) {
    return fail("", std::to_string(utf8.size()), "input.max_bytes", std::to_string(kMaxInputBytes));
  }
  if (sample_rate != 44100 && sample_rate != 48000) {
    return fail("sample_rate", std::to_string(sample_rate), "sample_rate", std::string(kSampleRatesText));
  }

  recipe::ParseResult parsed = recipe::parse(utf8);
  if (!parsed.recipe) {
    CompileResult r;
    r.error = std::move(parsed.error);
    return r;
  }
  const recipe::Recipe& rec = *parsed.recipe;

  // Locked ranges (Story 1.3), in both modes, before final.required.
  if (std::optional<recipe::Error> e = validate::check_ranges(rec)) {
    CompileResult r;
    r.error = std::move(*e);
    return r;
  }

  // Carrier rules, theta shape rule (Story 2.1), and gamma carrier wave rule
  // (Story 2.2), after every range check.
  if (std::optional<recipe::Error> e = validate::check_rules(rec)) {
    CompileResult r;
    r.error = std::move(*e);
    return r;
  }

  // Story 3.1: the component table (docs/signal-spec.md, Components). Its own
  // no-model error is unreachable here, since check_rules() has rejected every
  // unmodeled shape with its own text.
  validate::ComponentResult components = validate::build_components(
      rec, mute == MuteEar::Left    ? validate::MutedEar::Left
           : mute == MuteEar::Right ? validate::MutedEar::Right
                                    : validate::MutedEar::None);
  if (components.error) {
    CompileResult r;
    r.error = std::move(*components.error);
    return r;
  }

  // Story 3.2: the spacing rule on the table (docs/signal-spec.md, Spacing),
  // after every earlier rule and before final.required.
  validate::SpacingResult spacing = validate::check_spacing(rec, components.components);
  if (spacing.error) {
    CompileResult r;
    r.error = std::move(*spacing.error);
    return r;
  }

  if (mode == Mode::Final) {
    if (!rec.loudness_gain_db) {
      return fail("/loudness_gain_db", "absent", "final.required", "present in final mode");
    }
    if (!rec.loudness_hash) {
      return fail("/loudness_hash", "absent", "final.required", "present in final mode");
    }
    // Story 4.2: the stored hash must be this recipe's loudness hash.
    if (*rec.loudness_hash != rec.loudness_hash_computed) {
      return fail("/loudness_hash", *rec.loudness_hash, "final.loudness_hash", "= " + rec.loudness_hash_computed);
    }
  }

  Plan p;
  p.sample_rate = sample_rate;
  p.frame_count = core::seconds_to_samples(rec.length_s, sample_rate);
  p.recipe_hash = rec.hash;
  p.loudness_hash = rec.loudness_hash_computed;
  p.master_gain = mode == Mode::Final ? linear_gain(*rec.loudness_gain_db) : 1.0;
  // Story 4.5 (Limiter, Ceiling): C in final mode, +infinity in measure mode.
  p.limiter_ceiling = mode == Mode::Final ? kLimiterCeiling : std::numeric_limits<double>::infinity();
  // Story 4.4: the gain schedules (each 1.0 without its gain member).
  if (rec.theta_reference) {
    p.theta_gain = schedule_of(rec.theta_reference->gain, sample_rate);
  }
  if (rec.gamma_pac) {
    p.gamma_gain = schedule_of(rec.gamma_pac->gain, sample_rate);
  }
  if (rec.binaural) {
    p.binaural_gain = schedule_of(rec.binaural->gain, sample_rate);
  }
  if (rec.master) {
    p.master_ramp = schedule_of(rec.master->gain, sample_rate);
  }
  p.components = std::move(components.components);
  p.spacing = spacing.ears;
  p.seed = rec.seed;
  for (std::size_t i = 0; i < p.stages.size(); ++i) {
    p.stages[i] = kStages[i].kind;
  }

  // Loop frames (Loop, Frames). check_ranges() has checked that the opening
  // and body are whole samples, the body above 0, and O + B <= N, so every
  // value is exact and the seam count is well defined.
  if (rec.loop) {
    p.loop.present = true;
    p.loop.opening_end_frame = core::seconds_to_samples(rec.loop->opening_s, sample_rate);
    p.loop.body_frames = core::seconds_to_samples(rec.loop->body_s, sample_rate);
    p.loop.seam_count = (p.frame_count - p.loop.opening_end_frame - 1) / p.loop.body_frames;
  }

  // Theta reference: the carrier at theta_reference.carrier_hz,
  // amplitude-modulated at rate_hz by the shape's envelope, both phases 0 at
  // n = 0, the same value in both channels. check_rules() has rejected a
  // custom shape. The mute option never touches it.
  if (rec.theta_reference) {
    const recipe::ThetaReference& t = *rec.theta_reference;
    p.theta.present = true;
    p.theta.increment = core::phase_increment(t.carrier_hz, sample_rate);
    p.theta.envelope_increment = core::phase_increment(t.rate_hz, sample_rate);
    p.theta.depth = t.am_depth_percent / 100.0;
    p.theta.shape = envelope_shape(t.shape);
    p.theta.edge_units = core::theta_edge_units(t.rate_hz);
    p.theta.half_on_units = core::theta_half_on_units();
    if (t.rate_cycle) {
      set_cycle(p.theta, *t.rate_cycle, sample_rate);  // W stays at the center rate_hz
    }
  }

  // Gamma PAC layer: the carrier at gamma_pac.carrier_hz, amplitude-modulated
  // at rate_hz by the sine envelope, both phases 0 at n = 0, the same value in
  // both channels; uncoupled with a constant depth, smooth_swell with the depth
  // scaled by the swell of the theta envelope phase about C, bursts with the
  // depth gated by the burst gate of the theta envelope phase about C (Hb and
  // Wb at the theta rate). check_rules() has rejected a non-sine carrier,
  // coupled gamma with depth but no theta reference depth, and a missing or
  // stray coupling phase. The mute option never touches it.
  if (rec.gamma_pac) {
    const recipe::GammaPac& g = *rec.gamma_pac;
    p.gamma.present = true;
    p.gamma.increment = core::phase_increment(g.carrier_hz, sample_rate);
    p.gamma.envelope_increment = core::phase_increment(g.rate_hz, sample_rate);
    p.gamma.depth = g.am_depth_percent / 100.0;
    p.gamma.coupling = g.coupling;
    if (g.coupling != recipe::GammaCoupling::Uncoupled) {
      p.gamma.coupled = true;
      p.gamma.coupling_phase_units = core::coupling_phase_units(*g.coupling_phase_deg);  // checked: present
    }
    if (g.coupling == recipe::GammaCoupling::Bursts) {
      // Without a theta reference (gamma depth 0 only, check_rules()) both
      // stay 0 and the gate scales nothing.
      const double theta_rate = rec.theta_reference ? rec.theta_reference->rate_hz : 0.0;
      p.gamma.burst_half_width_units = core::burst_half_width_units(theta_rate);
      p.gamma.burst_edge_units = core::burst_edge_units(theta_rate);  // Hb and Wb at the center rate
    }
    if (g.rate_cycle) {
      set_cycle(p.gamma, *g.rate_cycle, sample_rate);
    }
  }

  // Binaural layer: a pure sine per ear, the left ear at carrier_left_hz and
  // the right ear at f_C = carrier_left_hz + beat_rate_hz (range row
  // binaural-carrier-right), unit amplitude, phase 0; with a beat rate cycle
  // the right phase adds the closed-form offset U (Rate curve, Engine).
  // check_rules() has rejected a non-sine waveform.
  if (rec.binaural) {
    const recipe::Binaural& b = *rec.binaural;
    const double f_left = b.carrier_left_hz;
    const double f_center = b.carrier_left_hz + b.beat_rate_hz;
    p.binaural.increment = {core::phase_increment(f_left, sample_rate),
                            core::phase_increment(f_center, sample_rate)};
    p.binaural.amplitude = {1.0, 1.0};
    if (b.beat_rate_cycle) {
      set_cycle(p.binaural, *b.beat_rate_cycle, sample_rate);
    }
  }
  if (mute != MuteEar::None) {
    const std::size_t c = mute == MuteEar::Left ? 0 : 1;
    p.binaural.increment[c] = 0;
    p.binaural.amplitude[c] = 0.0;
    if (c == 1) {
      // A muted right ear has no cycle, so it outputs 0.0 * sine(0) = +0.0.
      p.binaural.cycle = false;
      p.binaural.cycle_start = 0;
      p.binaural.cycle_increment = 0;
      p.binaural.cycle_k = 0.0;
      p.binaural.cycle_c0 = 0.0;
    }
  }

  CompileResult r;
  r.plan = std::move(p);
  return r;
}

}  // namespace arcani::plan
