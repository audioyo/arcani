// Cross-platform hash probe (Story 0.1 part 3, Story 0.2, AD-9). Test-only:
// not part of engine/ and not shipped.
//
// Usage: arcani-hashprobe OUT_DIR
//
// Writes one raw little-endian float32 file per component into OUT_DIR
// (probe-arith.f32, sine-44100.f32, sine-48000.f32, stub-chain-44100.f32,
// stub-chain-48000.f32, stub-chain-final-44100.f32, stub-chain-final-48000.f32,
// stub-chain-blocks-44100.f32,
// stub-chain-blocks-48000.f32, theta-envelopes-44100.f32,
// theta-envelopes-48000.f32, gamma-uncoupled-44100.f32,
// gamma-uncoupled-48000.f32, gamma-swell-44100.f32, gamma-swell-48000.f32,
// binaural-cycle-44100.f32, binaural-cycle-48000.f32, gamma-bursts-44100.f32,
// gamma-bursts-48000.f32, and the later components listed below).
// No hashing here:
// tools/hash_manifest.py hashes the files on the host.
//
// Component probe-arith: a fixed sequence of float32 multiplies and adds whose
// bits change if multiply-add contraction or fast-math is on. Its float32
// reference is tools/probe_reference.py, which uses the same operation order:
//
//   s = 0.3125                       (seed, read through a volatile)
//   repeat 4096 times:
//     t = R * s                      (R = 3.8984375)
//     s = t - t * s                  (contractable: one fused multiply-subtract)
//     out = s * A + B                (A = 0.7109375, B = 0.1015625; contractable)
//
// Every constant is exact in float32 and in decimal, so both sides start from
// the same bits. s stays inside (0, 1) (a logistic map), so a single rounding
// difference spreads to almost every later sample.
//
// Components sine-44100 and sine-48000 (Story 0.2): the engine sine
// (arcani::core::sine, docs/signal-spec.md, Sine), unmodulated, 1 s each of a
// 1 Hz, a 450 Hz, and a 1000 Hz carrier at that sample rate, in that order.
// Each segment starts at phase 0 and steps by the spec's increment rule; each
// sample is the binary64 engine sine converted to float32. The sine is
// computed inside the engine library, so ARCANI_HASHPROBE_EXTRA_FLAGS (which
// reaches this file only) does not change these components. Their ideal
// reference is reference/ideal.py (tests/python/test_probe_sine.py); across
// platforms they are compared exactly against windows-x64.
//
// Components stub-chain-44100 and stub-chain-48000 (Story 1.2): the embedded
// recipe kStubChainRecipe (1 s, a 300 Hz unmodulated theta reference sine in
// both channels (Story 1.5; since Story 2.1 the theta reference at 0 percent
// AM depth, the same bits), a 400 Hz unmodulated binaural sine in the left ear
// and a 406 Hz unmodulated binaural sine in the right ear) compiled in measure mode and
// rendered through the public C API (arc_compile, arc_render) in one call,
// interleaved stereo (left, right per frame), each binary64 sample converted
// to float32 (docs/signal-spec.md, Stub chain). Like the sine components they
// are compared per run against windows-x64, and ci/hash_expected.json pins
// them (Story 1.6, scope engine).
//
// Components stub-chain-blocks-44100 and stub-chain-blocks-48000 (Story 1.6):
// the same recipe compiled the same way, rendered in successive arc_render
// calls whose frame counts cycle through kBlockSizes (the members of threshold
// row block-sizes, in order; the last call is shortened to the frames left).
// Block-size invariance means they equal stub-chain-<fs> byte for byte. Android
// runs no ctest, so this carries the proof to every platform.
// tests/python/test_probe_determinism.py checks kBlockSizes against the row.
//
// Components theta-envelopes-44100 and theta-envelopes-48000 (Story 2.1):
// the eight theta fixtures (recipes/fixtures/valid/theta-<shape>-<rate>hz.json,
// docs/signal-spec.md, Vectors: theta fixtures, in that order: sine,
// smoothed_on_off, sawtooth, reverse_saw, each at 1 Hz then 6 Hz), each a
// 450 Hz carrier amplitude-modulated at the theta rate by that shape at
// 75 percent AM depth, 10 s, theta reference only. The recipes are embedded
// (kThetaFixtures; the probe reads no file), with the fixtures' values. Each
// is compiled in measure mode at that rate and rendered in one call,
// interleaved stereo, each binary64 sample converted to float32, one fixture
// after another. Android runs no ctest, so this carries the theta reference
// to every platform. tests/python/test_probe_theta.py checks each segment
// against reference/theta.py.
//
// Components gamma-uncoupled-44100 and gamma-uncoupled-48000 (Story 2.2):
// the five gamma fixtures (docs/signal-spec.md, Vectors: gamma fixtures, in
// that order: recipes/fixtures/valid/gamma-uncoupled-40hz-25pct.json,
// -40hz-100pct, -60hz-25pct, -60hz-100pct, each a 250 Hz sine carrier
// amplitude-modulated at the gamma rate with a constant AM depth, gamma PAC
// layer only, then theta-gamma-uncoupled.json, that 40 Hz, 100 percent layer
// plus a theta reference: 450 Hz carrier amplitude-modulated at 6 Hz by the
// sine envelope, 75 percent depth), each 10 s. Embedded (kGammaFixtures) with
// the fixtures' values, compiled in measure mode, rendered in one call,
// interleaved stereo, each binary64 sample converted to float32, one fixture
// after another. tests/python/test_probe_gamma.py checks each segment against
// reference/stub_chain.py.
//
// Components gamma-swell-44100 and gamma-swell-48000 (Story 2.3): the four
// committed smooth-swell fixtures (docs/signal-spec.md, Vectors: swell
// fixtures, in that order: recipes/fixtures/valid/swell-sine-0deg-100pct.json,
// swell-sawtooth-90deg-25pct, swell-smoothed-on-off-180deg-100pct,
// swell-reverse-saw-270deg-25pct), each a 250 Hz sine carrier
// amplitude-modulated at 40 Hz with its AM depth a smooth swell at that
// coupling phase and peak depth, plus a theta reference (450 Hz carrier
// amplitude-modulated at 6 Hz by that shape, 75 percent depth), 5 s.
// Embedded (kSwellFixtures) with the fixtures' values, compiled in measure
// mode, rendered in one call, interleaved stereo, each binary64 sample
// converted to float32, one fixture after another.
// tests/python/test_probe_swell.py checks each segment against
// reference/stub_chain.py.
//
// Components gamma-bursts-44100 and gamma-bursts-48000 (Story 2.4): the three
// committed burst fixtures (docs/signal-spec.md, Vectors: burst fixtures, in
// that order: recipes/fixtures/valid/bursts-40hz.json, bursts-45hz,
// bursts-60hz), each a 250 Hz sine carrier amplitude-modulated at that gamma
// rate with its AM depth opening to 100 percent for 50 ms bursts at the 0
// degree coupling phase, plus a theta reference (450 Hz carrier
// amplitude-modulated at 6 Hz by the sine shape, 75 percent depth), 5 s.
// Embedded (kBurstRates) with the fixtures' values, compiled in measure mode,
// rendered in one call, interleaved stereo, each binary64 sample converted
// to float32, one fixture after another. tests/python/test_probe_bursts.py
// checks each segment against reference/stub_chain.py.
//
// Components binaural-cycle-44100 and binaural-cycle-48000 (Story 2.5): the
// fixture recipes/fixtures/valid/binaural-cycle-sleep.json (docs/signal-spec.md,
// Vectors: binaural fixtures), a 100 Hz pure sine in the left ear and a pure
// sine in the right ear whose beat rate cycles over 0 to 3 Hz every 60 s
// from 0 Hz rising, 120 s, binaural only. Embedded (kBinauralCycleRecipe)
// with the fixture's values, compiled in measure mode, then 5 s rendered
// from frame 0 and, after arc_seek to frame seconds_to_samples(55, fs),
// 5 s more, interleaved stereo, each binary64 sample converted to float32,
// the two parts in that order. The seek lands mid-cycle, so the component
// carries both the closed-form phase and seek to every platform.
// tests/python/test_probe_binaural.py checks each part against
// reference/binaural.py.
//
// Components rate-curves-44100 and rate-curves-48000 (Story 2.6): the
// fixtures recipes/fixtures/valid/gamma-cycle-swell-theta-cycle.json and
// bursts-theta-cycle.json (docs/signal-spec.md, Vectors: theta and gamma rate
// cycles), in that order. Each has a theta reference whose rate cycles over
// 2 to 6 Hz every 60 s (450 Hz carrier, sine envelope, 75 percent depth); the
// first adds a 250 Hz gamma layer whose rate cycles over 30 to 60 Hz with a
// smooth swell at 0 degrees, the second a 250 Hz gamma layer at 40 Hz with
// bursts at 0 degrees; 120 s. Embedded (kRateCurveRecipes) with the
// fixtures' values, each compiled in measure mode, 5 s rendered from frame 0
// and, after arc_seek to frame seconds_to_samples(55, fs), 5 s more,
// interleaved stereo float32, fixture after fixture.
// tests/python/test_probe_rate_curves.py checks each part.
//
// Components loop-44100 and loop-48000 (Story 2.7): the fixture
// recipes/fixtures/valid/loop-swell-theta-cycle.json (docs/signal-spec.md,
// Loop, Fixtures), embedded (kLoopSwellRecipe) with the fixture's values: the
// swell layers of rate-curves with a 40 Hz gamma rate, looping in learn mode
// (opening 60 s, body 120 s, 20 min cap). Compiled in measure mode, 5 s
// rendered from frame 0, then, after arc_seek to seam 9 (from arc_plan_loop)
// minus seconds_to_samples(2.5, fs), 5 s more centered on that seam,
// interleaved stereo float32. tests/python/test_probe_loop.py checks each
// part.
//
// Components drift-8h-44100 and drift-8h-48000 (Story 5.1): the 8 h fixture
// recipes/fixtures/valid/drift-8h-all-layers.json (docs/signal-spec.md,
// Drift), embedded (kDrift8hRecipe) with the fixture's values: the swell
// layers of rate-curves (450 Hz theta carrier on a 4 +- 2 Hz, 60 s theta rate
// cycle; 250 Hz gamma carrier amplitude-modulated at 45 +- 15 Hz, 60 s, smooth
// swell at 0 degrees) plus the Sleep binaural cycle (100 Hz left carrier,
// beat rate 1.5 +- 1.5 Hz, 60 s, from 0 Hz rising), 28800 s. Compiled in
// measure mode; for each probe window start of the drift vectors
// (drift_constants probe_starts: frame 0, seconds_to_samples(14400, fs), and
// the last second, N - seconds_to_samples(1, fs)), arc_seek then one
// arc_render of seconds_to_samples(1, fs) frames, output only, interleaved
// stereo float32, windows in that order. The seeks carry hour four and hour
// eight of the 8 h render to every platform without rendering it.
// tests/python/test_probe_drift.py checks each window.
//
// Component components (Story 3.1): the component table (docs/signal-spec.md,
// Components) carries no sample, so the probe hashes its bits. For each of
// the six probe cases of the signal spec vectors (component_constants
// .probe_cases, in order; each recipe text embedded in kComponentRecipes as
// the vectors write it), compiled at 48000 Hz with no muted ear through the
// public C API (arc_plan_component): one float32 holding the row count, then
// per row 21 float32 values: layer, ear, gamma_mult, theta_mult, beat_mult as
// their integer values, then center_hz, low_hz, high_hz, and level, each as
// the four 16-bit words of its binary64 pattern, most significant first (each
// word exact in float32). 6600 samples. tests/python/test_probe_components.py
// decodes it.

#include <arcani/arcani.h>

#include "core/phase.hpp"
#include "core/sine.hpp"

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

namespace {

constexpr int kProbeArithSamples = 4096;

std::vector<float> probe_arith() {
  volatile float seed = 0.3125f;
  const float r = 3.8984375f;
  const float a = 0.7109375f;
  const float b = 0.1015625f;
  float s = seed;
  std::vector<float> out(kProbeArithSamples);
  for (int i = 0; i < kProbeArithSamples; ++i) {
    const float t = r * s;
    s = t - t * s;
    out[static_cast<std::size_t>(i)] = s * a + b;
  }
  return out;
}

constexpr double kSineCarriersHz[] = {1.0, 450.0, 1000.0};

std::vector<float> probe_sine(std::uint32_t fs) {
  std::vector<float> out;
  out.reserve(static_cast<std::size_t>(fs) * (sizeof kSineCarriersHz / sizeof kSineCarriersHz[0]));
  for (double carrier_hz : kSineCarriersHz) {
    arcani::core::SineOscillator osc(arcani::core::phase_increment(carrier_hz, fs));
    for (std::uint32_t n = 0; n < fs; ++n) {
      out.push_back(static_cast<float>(osc.next()));
    }
  }
  return out;
}

constexpr char kStubChainRecipe[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-11-04",
  "rationale": "Hash probe stub chain component (Stories 1.2 and 1.5): 300 Hz unmodulated theta reference sine in both channels (0 percent AM depth), 400 Hz unmodulated sine in the left ear, 406 Hz unmodulated sine in the right ear, 1 s.",
  "length_s": 1,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 300,
    "rate_hz": 6,
    "am_depth_percent": 0,
    "shape": "sine"
  },
  "binaural": {
    "carrier_left_hz": 400,
    "beat_rate_hz": 6
  }
})";

// Components stub-chain-final-44100 and stub-chain-final-48000 (Story 4.2;
// docs/signal-spec.md, Loudness gain, Applied gain): the recipe of
// recipes/fixtures/valid/stub-chain-1s-beat-6.json (the stub chain recipe
// above with its stored gain -10.00 dB, Story 4.3 decision 3, and its
// loudness hash), compiled in
// final mode (ARC_MODE_FINAL) and rendered in one call, interleaved stereo,
// each binary64 sample converted to float32: 2 * fs samples. The master and
// the output are the binaural join times g of k = -1000.
constexpr char kStubChainFinalRecipe[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-11-25",
  "rationale": "Hash probe final-mode stub chain component (Story 4.2): the stub chain recipe with its stored loudness gain -10.00 dB (Story 4.3), compiled in final mode.",
  "length_s": 1,
  "loudness_target_lufs": -36,
  "loudness_gain_db": -10.00,
  "loudness_hash": "f75875bb4e8157d5519b7369467d6362f2f4aaf97056f25fc04500bcc0a04f34",
  "theta_reference": {
    "carrier_hz": 300,
    "rate_hz": 6,
    "am_depth_percent": 0,
    "shape": "sine"
  },
  "binaural": {
    "carrier_left_hz": 400,
    "beat_rate_hz": 6
  }
})";

constexpr std::size_t kBlockSizes[] = {1, 64, 512, 4096, 997};

// Theta fixtures in probe order: shape, theta rate in Hz (as JSON text).
struct ThetaFixture {
  const char* shape;
  const char* rate_hz;
};
constexpr ThetaFixture kThetaFixtures[] = {
    {"sine", "1"},     {"sine", "6"},     {"smoothed_on_off", "1"}, {"smoothed_on_off", "6"},
    {"sawtooth", "1"}, {"sawtooth", "6"}, {"reverse_saw", "1"},     {"reverse_saw", "6"},
};

// The recipe of one theta fixture, with the fixture file's values.
std::string theta_recipe(const ThetaFixture& f) {
  return std::string(R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-11-06",
  "rationale": "Hash probe theta envelope component (Story 2.1): 450 Hz carrier amplitude-modulated at the theta rate, 75 percent AM depth, 10 s.",
  "length_s": 10,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": )") +
         f.rate_hz + R"(,
    "am_depth_percent": 75,
    "shape": ")" + f.shape + R"("
  }
})";
}

// Gamma fixtures in probe order: gamma rate and AM depth (as JSON text), and
// whether the fixture also has the theta reference.
struct GammaFixture {
  const char* rate_hz;
  const char* depth_percent;
  bool with_theta;
};
constexpr GammaFixture kGammaFixtures[] = {
    {"40", "25", false}, {"40", "100", false}, {"60", "25", false},
    {"60", "100", false}, {"40", "100", true},
};

// The recipe of one gamma fixture, with the fixture file's values.
std::string gamma_recipe(const GammaFixture& f) {
  std::string theta;
  if (f.with_theta) {
    theta = R"(
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 6,
    "am_depth_percent": 75,
    "shape": "sine"
  },)";
  }
  return std::string(R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-11-07",
  "rationale": "Hash probe gamma PAC component (Story 2.2): 250 Hz sine carrier amplitude-modulated at the gamma rate with a constant AM depth (uncoupled), 10 s.",
  "length_s": 10,
  "loudness_target_lufs": -36,)") +
         theta + R"(
  "gamma_pac": {
    "carrier_hz": 250,
    "rate_hz": )" + f.rate_hz + R"(,
    "am_depth_percent": )" + f.depth_percent + R"(,
    "carrier_wave": "sine",
    "coupling": "uncoupled"
  }
})";
}

// Smooth-swell fixtures in probe order: theta shape, coupling phase, and gamma
// AM depth (as JSON text).
struct SwellFixture {
  const char* shape;
  const char* phase_deg;
  const char* depth_percent;
};
constexpr SwellFixture kSwellFixtures[] = {
    {"sine", "0", "100"},
    {"sawtooth", "90", "25"},
    {"smoothed_on_off", "180", "100"},
    {"reverse_saw", "270", "25"},
};

// The recipe of one smooth-swell fixture, with the fixture file's values.
std::string swell_recipe(const SwellFixture& f) {
  return std::string(R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-11-10",
  "rationale": "Hash probe smooth-swell component (Story 2.3): 250 Hz sine carrier amplitude-modulated at 40 Hz, its AM depth a smooth swell at the coupling phase of a 450 Hz theta reference amplitude-modulated at 6 Hz, 75 percent depth, 5 s.",
  "length_s": 5,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 6,
    "am_depth_percent": 75,
    "shape": ")") +
         f.shape + R"("
  },
  "gamma_pac": {
    "carrier_hz": 250,
    "rate_hz": 40,
    "am_depth_percent": )" + f.depth_percent + R"(,
    "carrier_wave": "sine",
    "coupling": "smooth_swell",
    "coupling_phase_deg": )" + f.phase_deg + R"(
  }
})";
}

// Burst fixtures in probe order: the gamma rate (as JSON text).
constexpr const char* kBurstRates[] = {"40", "45", "60"};

// The recipe of one burst fixture (bursts-<rate>hz), with the fixture file's
// values.
std::string bursts_recipe(const char* rate_hz) {
  return std::string(R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-11-13",
  "rationale": "Hash probe burst component (Story 2.4): 250 Hz sine carrier amplitude-modulated at the gamma rate, its AM depth opening to 100 percent for 50 ms bursts at the 0 degree coupling phase of a 450 Hz theta reference amplitude-modulated at 6 Hz by the sine envelope, 75 percent depth, 5 s.",
  "length_s": 5,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 6,
    "am_depth_percent": 75,
    "shape": "sine"
  },
  "gamma_pac": {
    "carrier_hz": 250,
    "rate_hz": )") +
         rate_hz + R"(,
    "am_depth_percent": 100,
    "carrier_wave": "sine",
    "coupling": "bursts",
    "coupling_phase_deg": 0
  }
})";
}

constexpr char kBinauralCycleRecipe[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-11-12",
  "rationale": "Hash probe binaural cycle component (Story 2.5): 100 Hz pure sine in the left ear, a pure sine in the right ear whose beat rate cycles over 0 to 3 Hz every 60 s from 0 Hz rising, 120 s.",
  "length_s": 120,
  "loudness_target_lufs": -36,
  "binaural": {
    "carrier_left_hz": 100,
    "beat_rate_hz": 1.5,
    "beat_rate_cycle": {
      "swing_hz": 1.5,
      "period_s": 60,
      "start_phase_deg": 270
    }
  }
})";

constexpr double kBinauralPartSeconds = 5.0;
constexpr double kBinauralSeekSeconds = 55.0;
constexpr double kLoopHalfPartSeconds = 2.5;  // half of kBinauralPartSeconds
constexpr std::uint64_t kLoopProbeSeam = 9;   // signal spec, loop_constants probe_seam

// loop-swell-theta-cycle.json (Story 2.7): the rate-curves swell fixture's
// theta reference with a 40 Hz smooth swell, looping in learn mode.
constexpr char kLoopSwellRecipe[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-11-14",
  "rationale": "Hash probe loop component (Story 2.7): loop-swell-theta-cycle.json.",
  "length_s": 1200,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 4,
    "am_depth_percent": 75,
    "shape": "sine",
    "rate_cycle": {
      "swing_hz": 2,
      "period_s": 60,
      "start_phase_deg": 0
    }
  },
  "gamma_pac": {
    "carrier_hz": 250,
    "rate_hz": 40,
    "am_depth_percent": 100,
    "carrier_wave": "sine",
    "coupling": "smooth_swell",
    "coupling_phase_deg": 0
  },
  "loop": {
    "mode": "learn",
    "opening_s": 60,
    "body_s": 120,
    "max_run_time_min": 20
  }
})";

constexpr char kRateCurveSwellRecipe[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-11-14",
  "rationale": "Hash probe rate-curves component (Story 2.6): gamma-cycle-swell-theta-cycle.json.",
  "length_s": 120,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 4,
    "am_depth_percent": 75,
    "shape": "sine",
    "rate_cycle": {
      "swing_hz": 2,
      "period_s": 60,
      "start_phase_deg": 0
    }
  },
  "gamma_pac": {
    "carrier_hz": 250,
    "rate_hz": 45,
    "am_depth_percent": 100,
    "carrier_wave": "sine",
    "coupling": "smooth_swell",
    "coupling_phase_deg": 0,
    "rate_cycle": {
      "swing_hz": 15,
      "period_s": 60,
      "start_phase_deg": 0
    }
  }
})";

constexpr char kRateCurveBurstsRecipe[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-11-14",
  "rationale": "Hash probe rate-curves component (Story 2.6): bursts-theta-cycle.json.",
  "length_s": 120,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 4,
    "am_depth_percent": 75,
    "shape": "sine",
    "rate_cycle": {
      "swing_hz": 2,
      "period_s": 60,
      "start_phase_deg": 0
    }
  },
  "gamma_pac": {
    "carrier_hz": 250,
    "rate_hz": 40,
    "am_depth_percent": 100,
    "carrier_wave": "sine",
    "coupling": "bursts",
    "coupling_phase_deg": 0
  }
})";

// Empty on any API failure (main reports it). With cycle_block_sizes false the
// whole recipe renders in one call; with it true, in calls cycling through
// kBlockSizes.
std::vector<float> render_recipe(const std::string& recipe, std::uint32_t fs, bool cycle_block_sizes,
                                 arc_mode mode = ARC_MODE_MEASURE) {
  arc_compile_options options;
  std::memset(&options, 0, sizeof options);
  options.mode = mode;
  options.sample_rate = fs;
  options.mute_binaural_ear = ARC_MUTE_NONE;
  arc_error error;
  arc_plan* plan = nullptr;
  if (arc_compile(recipe.data(), recipe.size(), &options, &plan, &error) != ARC_OK) {
    std::fprintf(stderr, "arcani-hashprobe: compile failed: %s %s %s %s\n", error.parameter, error.value,
                 error.rule, error.limit);
    return {};
  }
  const auto frames = static_cast<std::size_t>(arc_plan_frame_count(plan));
  arc_renderer* renderer = nullptr;
  std::vector<double> stereo(2 * frames);
  bool ok = arc_renderer_create(plan, &renderer, &error) == ARC_OK;
  if (ok && !cycle_block_sizes) {
    ok = arc_render(renderer, stereo.data(), frames, nullptr, &error) == ARC_OK;
  }
  if (ok && cycle_block_sizes) {
    constexpr std::size_t kCount = sizeof kBlockSizes / sizeof kBlockSizes[0];
    std::size_t done = 0;
    for (std::size_t call = 0; ok && done < frames; ++call) {
      std::size_t n = kBlockSizes[call % kCount];
      if (n > frames - done) {
        n = frames - done;
      }
      ok = arc_render(renderer, stereo.data() + 2 * done, n, nullptr, &error) == ARC_OK;
      done += n;
    }
  }
  arc_renderer_destroy(renderer);
  arc_plan_release(plan);
  if (!ok) {
    std::fprintf(stderr, "arcani-hashprobe: render failed: %s\n", error.rule);
    return {};
  }
  std::vector<float> out(stereo.size());
  for (std::size_t i = 0; i < stereo.size(); ++i) {
    out[i] = static_cast<float>(stereo[i]);
  }
  return out;
}

std::vector<float> probe_stub_chain(std::uint32_t fs, bool cycle_block_sizes) {
  return render_recipe(std::string(kStubChainRecipe, sizeof kStubChainRecipe - 1), fs, cycle_block_sizes);
}

std::vector<float> probe_stub_chain_final(std::uint32_t fs) {
  return render_recipe(std::string(kStubChainFinalRecipe, sizeof kStubChainFinalRecipe - 1), fs, false,
                       ARC_MODE_FINAL);
}

// The theta fixtures in turn; empty if any one fails.
std::vector<float> probe_theta(std::uint32_t fs) {
  std::vector<float> out;
  for (const ThetaFixture& f : kThetaFixtures) {
    const std::vector<float> part = render_recipe(theta_recipe(f), fs, false);
    if (part.empty()) {
      return {};
    }
    out.insert(out.end(), part.begin(), part.end());
  }
  return out;
}

// The gamma fixtures in turn; empty if any one fails.
std::vector<float> probe_gamma(std::uint32_t fs) {
  std::vector<float> out;
  for (const GammaFixture& f : kGammaFixtures) {
    const std::vector<float> part = render_recipe(gamma_recipe(f), fs, false);
    if (part.empty()) {
      return {};
    }
    out.insert(out.end(), part.begin(), part.end());
  }
  return out;
}

// The smooth-swell fixtures in turn; empty if any one fails.
std::vector<float> probe_swell(std::uint32_t fs) {
  std::vector<float> out;
  for (const SwellFixture& f : kSwellFixtures) {
    const std::vector<float> part = render_recipe(swell_recipe(f), fs, false);
    if (part.empty()) {
      return {};
    }
    out.insert(out.end(), part.begin(), part.end());
  }
  return out;
}

// The burst fixtures in turn; empty if any one fails.
std::vector<float> probe_bursts(std::uint32_t fs) {
  std::vector<float> out;
  for (const char* rate : kBurstRates) {
    const std::vector<float> part = render_recipe(bursts_recipe(rate), fs, false);
    if (part.empty()) {
      return {};
    }
    out.insert(out.end(), part.begin(), part.end());
  }
  return out;
}

// One recipe: 5 s from frame 0, then 5 s after a seek to 55 s, or (Story 2.7)
// with loop_seam above 0 to seam loop_seam minus 2.5 s, so the second part is
// centered on that seam (seam k = opening_end_frame + k * body_frames, from
// arc_plan_loop); empty on any API failure.
std::vector<float> render_with_seek(const std::string& recipe, std::uint32_t fs, std::uint64_t loop_seam = 0) {
  arc_compile_options options;
  std::memset(&options, 0, sizeof options);
  options.mode = ARC_MODE_MEASURE;
  options.sample_rate = fs;
  options.mute_binaural_ear = ARC_MUTE_NONE;
  arc_error error;
  arc_plan* plan = nullptr;
  if (arc_compile(recipe.data(), recipe.size(), &options, &plan, &error) != ARC_OK) {
    std::fprintf(stderr, "arcani-hashprobe: compile failed: %s %s %s %s\n", error.parameter, error.value,
                 error.rule, error.limit);
    return {};
  }
  const auto part = static_cast<std::size_t>(arcani::core::seconds_to_samples(kBinauralPartSeconds, fs));
  std::uint64_t seek = arcani::core::seconds_to_samples(kBinauralSeekSeconds, fs);
  if (loop_seam > 0) {
    arc_loop_frames loop;
    std::memset(&loop, 0, sizeof loop);
    if (arc_plan_loop(plan, &loop, &error) != ARC_OK || loop.looping == 0 || loop_seam > loop.seam_count) {
      std::fprintf(stderr, "arcani-hashprobe: no loop seam %llu\n", static_cast<unsigned long long>(loop_seam));
      arc_plan_release(plan);
      return {};
    }
    seek = loop.opening_end_frame + loop_seam * loop.body_frames -
           arcani::core::seconds_to_samples(kLoopHalfPartSeconds, fs);
  }
  arc_renderer* renderer = nullptr;
  std::vector<double> stereo(4 * part);
  bool ok = arc_renderer_create(plan, &renderer, &error) == ARC_OK;
  ok = ok && arc_render(renderer, stereo.data(), part, nullptr, &error) == ARC_OK;
  ok = ok && arc_seek(renderer, seek, &error) == ARC_OK;
  ok = ok && arc_render(renderer, stereo.data() + 2 * part, part, nullptr, &error) == ARC_OK;
  arc_renderer_destroy(renderer);
  arc_plan_release(plan);
  if (!ok) {
    std::fprintf(stderr, "arcani-hashprobe: render failed: %s\n", error.rule);
    return {};
  }
  std::vector<float> out(stereo.size());
  for (std::size_t i = 0; i < stereo.size(); ++i) {
    out[i] = static_cast<float>(stereo[i]);
  }
  return out;
}

// The binaural cycle fixture: 5 s from frame 0, then 5 s after a seek to 55 s.
std::vector<float> probe_binaural_cycle(std::uint32_t fs) {
  return render_with_seek(std::string(kBinauralCycleRecipe, sizeof kBinauralCycleRecipe - 1), fs);
}

// The two rate-curve fixtures in turn, each with the seek; empty if any one fails.
std::vector<float> probe_rate_curves(std::uint32_t fs) {
  std::vector<float> out;
  for (const std::string& recipe : {std::string(kRateCurveSwellRecipe, sizeof kRateCurveSwellRecipe - 1),
                                   std::string(kRateCurveBurstsRecipe, sizeof kRateCurveBurstsRecipe - 1)}) {
    const std::vector<float> part = render_with_seek(recipe, fs);
    if (part.empty()) {
      return {};
    }
    out.insert(out.end(), part.begin(), part.end());
  }
  return out;
}

// The looping swell fixture: 5 s from frame 0, then 5 s centered on seam 9.
std::vector<float> probe_loop(std::uint32_t fs) {
  return render_with_seek(std::string(kLoopSwellRecipe, sizeof kLoopSwellRecipe - 1), fs, kLoopProbeSeam);
}

constexpr char kDrift8hRecipe[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani hash probe",
  "date": "2026-12-02",
  "rationale": "Hash probe drift component (Story 5.1): the 8 h drift fixture, theta and gamma layers on 60 s rate cycles and the Sleep binaural cycle, 28800 s.",
  "length_s": 28800,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 4,
    "am_depth_percent": 75,
    "shape": "sine",
    "rate_cycle": {
      "swing_hz": 2,
      "period_s": 60,
      "start_phase_deg": 0
    }
  },
  "gamma_pac": {
    "carrier_hz": 250,
    "rate_hz": 45,
    "am_depth_percent": 100,
    "carrier_wave": "sine",
    "coupling": "smooth_swell",
    "coupling_phase_deg": 0,
    "rate_cycle": {
      "swing_hz": 15,
      "period_s": 60,
      "start_phase_deg": 0
    }
  },
  "binaural": {
    "carrier_left_hz": 100,
    "beat_rate_hz": 1.5,
    "beat_rate_cycle": {
      "swing_hz": 1.5,
      "period_s": 60,
      "start_phase_deg": 270
    }
  }
})";

constexpr double kDriftProbeWindowSeconds = 1.0;  // drift_constants probe_window_s
constexpr double kDriftProbeHourFour = 14400.0;   // drift_constants probe_starts_s[1]

// The 8 h fixture: 1 s windows at frame 0, at hour four, and the last second,
// each by arc_seek and one arc_render, output only, float32; empty on any API
// failure.
std::vector<float> probe_drift(std::uint32_t fs) {
  const std::string recipe(kDrift8hRecipe, sizeof kDrift8hRecipe - 1);
  arc_compile_options options;
  std::memset(&options, 0, sizeof options);
  options.mode = ARC_MODE_MEASURE;
  options.sample_rate = fs;
  options.mute_binaural_ear = ARC_MUTE_NONE;
  arc_error error;
  arc_plan* plan = nullptr;
  if (arc_compile(recipe.data(), recipe.size(), &options, &plan, &error) != ARC_OK) {
    std::fprintf(stderr, "arcani-hashprobe: compile failed: %s %s %s %s\n", error.parameter, error.value,
                 error.rule, error.limit);
    return {};
  }
  const std::uint64_t end = arc_plan_frame_count(plan);
  const std::uint64_t one = arcani::core::seconds_to_samples(kDriftProbeWindowSeconds, fs);
  const std::uint64_t starts[] = {0, arcani::core::seconds_to_samples(kDriftProbeHourFour, fs), end - one};
  arc_renderer* renderer = nullptr;
  bool ok = arc_renderer_create(plan, &renderer, &error) == ARC_OK;
  std::vector<double> stereo(2 * one * (sizeof starts / sizeof starts[0]));
  for (std::size_t w = 0; w < sizeof starts / sizeof starts[0] && ok; ++w) {
    ok = arc_seek(renderer, starts[w], &error) == ARC_OK &&
         arc_render(renderer, stereo.data() + 2 * one * w, static_cast<std::size_t>(one), nullptr, &error) == ARC_OK;
  }
  arc_renderer_destroy(renderer);
  arc_plan_release(plan);
  if (!ok) {
    std::fprintf(stderr, "arcani-hashprobe: drift render failed: %s\n", error.rule);
    return {};
  }
  std::vector<float> out(stereo.size());
  for (std::size_t i = 0; i < stereo.size(); ++i) {
    out[i] = static_cast<float>(stereo[i]);
  }
  return out;
}

// The probe cases of the component vectors, in probe order (Story 3.1).
constexpr const char* kComponentRecipes[] = {
    // theta-smoothed-on-off-1hz
    R"({"schema_version":"1.0","engine_version":"0.0.1","seed":42,"author":"Arcani test fixtures","date":"2026-11-16","rationale":"Component vector case theta-smoothed-on-off-1hz (Story 3.1). A test recipe, not for listening.","length_s":10,"loudness_target_lufs":-36,"theta_reference":{"carrier_hz":450,"rate_hz":1,"am_depth_percent":75,"shape":"smoothed_on_off"}})",
    // theta-sawtooth-6hz
    R"({"schema_version":"1.0","engine_version":"0.0.1","seed":42,"author":"Arcani test fixtures","date":"2026-11-16","rationale":"Component vector case theta-sawtooth-6hz (Story 3.1). A test recipe, not for listening.","length_s":10,"loudness_target_lufs":-36,"theta_reference":{"carrier_hz":450,"rate_hz":6,"am_depth_percent":75,"shape":"sawtooth"}})",
    // bursts-45hz
    R"({"schema_version":"1.0","engine_version":"0.0.1","seed":42,"author":"Arcani test fixtures","date":"2026-11-16","rationale":"Component vector case bursts-45hz (Story 3.1). A test recipe, not for listening.","length_s":10,"loudness_target_lufs":-36,"theta_reference":{"carrier_hz":450,"rate_hz":6,"am_depth_percent":75,"shape":"sine"},"gamma_pac":{"carrier_hz":250,"rate_hz":45,"am_depth_percent":100,"carrier_wave":"sine","coupling":"bursts","coupling_phase_deg":0}})",
    // bursts-60hz
    R"({"schema_version":"1.0","engine_version":"0.0.1","seed":42,"author":"Arcani test fixtures","date":"2026-11-16","rationale":"Component vector case bursts-60hz (Story 3.1). A test recipe, not for listening.","length_s":10,"loudness_target_lufs":-36,"theta_reference":{"carrier_hz":450,"rate_hz":6,"am_depth_percent":75,"shape":"sine"},"gamma_pac":{"carrier_hz":250,"rate_hz":60,"am_depth_percent":100,"carrier_wave":"sine","coupling":"bursts","coupling_phase_deg":0}})",
    // gamma-cycle-swell-theta-cycle
    R"({"schema_version":"1.0","engine_version":"0.0.1","seed":42,"author":"Arcani test fixtures","date":"2026-11-16","rationale":"Component vector case gamma-cycle-swell-theta-cycle (Story 3.1). A test recipe, not for listening.","length_s":10,"loudness_target_lufs":-36,"theta_reference":{"carrier_hz":450,"rate_hz":4,"am_depth_percent":75,"shape":"sine","rate_cycle":{"swing_hz":2,"period_s":60,"start_phase_deg":0}},"gamma_pac":{"carrier_hz":250,"rate_hz":45,"am_depth_percent":100,"carrier_wave":"sine","coupling":"smooth_swell","coupling_phase_deg":0,"rate_cycle":{"swing_hz":15,"period_s":60,"start_phase_deg":0}}})",
    // binaural-cycle-sleep
    R"({"schema_version":"1.0","engine_version":"0.0.1","seed":42,"author":"Arcani test fixtures","date":"2026-11-16","rationale":"Component vector case binaural-cycle-sleep (Story 3.1). A test recipe, not for listening.","length_s":10,"loudness_target_lufs":-36,"binaural":{"carrier_left_hz":100,"beat_rate_hz":1.5,"beat_rate_cycle":{"swing_hz":1.5,"period_s":60,"start_phase_deg":270}}})",
};

// The component tables of kComponentRecipes at 48000 Hz; empty on any API failure.
std::vector<float> probe_components() {
  std::vector<float> out;
  for (const char* text : kComponentRecipes) {
    const std::string recipe(text);
    arc_compile_options options;
    std::memset(&options, 0, sizeof options);
    options.mode = ARC_MODE_MEASURE;
    options.sample_rate = 48000;
    options.mute_binaural_ear = ARC_MUTE_NONE;
    arc_error error;
    arc_plan* plan = nullptr;
    if (arc_compile(recipe.data(), recipe.size(), &options, &plan, &error) != ARC_OK) {
      std::fprintf(stderr, "arcani-hashprobe: compile failed: %s %s %s %s\n", error.parameter, error.value,
                   error.rule, error.limit);
      return {};
    }
    const std::size_t count = arc_plan_component_count(plan);
    out.push_back(static_cast<float>(count));
    for (std::size_t i = 0; i < count; ++i) {
      arc_component c;
      if (arc_plan_component(plan, i, &c, &error) != ARC_OK) {
        std::fprintf(stderr, "arcani-hashprobe: component %zu failed: %s\n", i, error.rule);
        arc_plan_release(plan);
        return {};
      }
      out.push_back(static_cast<float>(static_cast<int>(c.layer)));
      out.push_back(static_cast<float>(static_cast<int>(c.ear)));
      out.push_back(static_cast<float>(c.gamma_mult));
      out.push_back(static_cast<float>(c.theta_mult));
      out.push_back(static_cast<float>(c.beat_mult));
      for (const double v : {c.center_hz, c.low_hz, c.high_hz, c.level}) {
        std::uint64_t bits = 0;
        std::memcpy(&bits, &v, sizeof bits);
        for (const int shift : {48, 32, 16, 0}) {
          out.push_back(static_cast<float>((bits >> shift) & 0xFFFFu));
        }
      }
    }
    arc_plan_release(plan);
  }
  return out;
}

// Writes samples as little-endian float32 regardless of host byte order.
bool write_f32(const std::string& path, const std::vector<float>& samples) {
  std::vector<unsigned char> bytes;
  bytes.reserve(samples.size() * 4);
  for (float v : samples) {
    std::uint32_t word = 0;
    std::memcpy(&word, &v, sizeof word);
    for (int k = 0; k < 4; ++k) {
      bytes.push_back(static_cast<unsigned char>((word >> (8 * k)) & 0xFFu));
    }
  }
  std::FILE* f = std::fopen(path.c_str(), "wb");
  if (f == nullptr) {
    return false;
  }
  const std::size_t written = std::fwrite(bytes.data(), 1, bytes.size(), f);
  const bool closed = std::fclose(f) == 0;
  return written == bytes.size() && closed;
}

// Story 4.4 (docs/signal-spec.md, Gain ramps, Vectors: gain fixtures): the
// four gain ramp render fixtures, embedded with the fixture files' text.
// gain-ramp-in-loop.json, as committed.
constexpr char kGainFixture0[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani test fixtures",
  "date": "2026-11-26",
  "rationale": "Gain ramp fixture (Story 4.4): learn mode, max run time 20 min, length 1200 s, opening 300 s, body 120 s. Theta reference: a 450 Hz carrier amplitude-modulated by the sine envelope at a fixed 4 Hz theta rate, 75 percent AM depth; gamma PAC layer: a 250 Hz sine carrier amplitude-modulated at 40 Hz with a smooth swell peaking at the 0 degree coupling phase, 100 percent AM depth. Both layers ramp in from silence over the first 5 min (a raised cosine from 0 s for 300 s, gain 0 to 1), inside the opening, so the opening differs from the body. Values are placeholders, not starter defaults. A test fixture, not for listening.",
  "length_s": 1200,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 4,
    "am_depth_percent": 75,
    "shape": "sine",
    "gain": {
      "initial": 0,
      "ramps": [
        {
          "start_s": 0,
          "duration_s": 300,
          "to": 1
        }
      ]
    }
  },
  "gamma_pac": {
    "carrier_hz": 250,
    "rate_hz": 40,
    "am_depth_percent": 100,
    "carrier_wave": "sine",
    "coupling": "smooth_swell",
    "coupling_phase_deg": 0,
    "gain": {
      "initial": 0,
      "ramps": [
        {
          "start_s": 0,
          "duration_s": 300,
          "to": 1
        }
      ]
    }
  },
  "loop": {
    "mode": "learn",
    "opening_s": 300,
    "body_s": 120,
    "max_run_time_min": 20
  }
}
)";

// gain-layer-ramp-10min.json, as committed.
constexpr char kGainFixture1[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani test fixtures",
  "date": "2026-11-26",
  "rationale": "Gain ramp fixture (Story 4.4): no loop, length 720 s. Theta reference: a 450 Hz carrier amplitude-modulated by the sine envelope at a fixed 4 Hz theta rate, 75 percent AM depth, ramped in from silence over the first 10 min (a raised cosine from 0 s for 600 s, gain 0 to 1); gamma PAC layer: a 250 Hz sine carrier amplitude-modulated at 40 Hz, uncoupled, 25 percent AM depth, ramped in from silence over the first 2 min. Steady from 600 s. Values are placeholders, not starter defaults. A test fixture, not for listening.",
  "length_s": 720,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 4,
    "am_depth_percent": 75,
    "shape": "sine",
    "gain": {
      "initial": 0,
      "ramps": [
        {
          "start_s": 0,
          "duration_s": 600,
          "to": 1
        }
      ]
    }
  },
  "gamma_pac": {
    "carrier_hz": 250,
    "rate_hz": 40,
    "am_depth_percent": 25,
    "carrier_wave": "sine",
    "coupling": "uncoupled",
    "gain": {
      "initial": 0,
      "ramps": [
        {
          "start_s": 0,
          "duration_s": 120,
          "to": 1
        }
      ]
    }
  }
}
)";

// gain-master-fade.json, as committed.
constexpr char kGainFixture2[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani test fixtures",
  "date": "2026-11-26",
  "rationale": "Gain ramp fixture (Story 4.4): no loop, length 480 s. Theta reference: a 450 Hz carrier amplitude-modulated by the sine envelope at a fixed 2 Hz theta rate, 75 percent AM depth; binaural layer: a 100 Hz pure sine in the left ear and a 102 Hz pure sine in the right ear (a 2 Hz binaural beat), ramped in from silence over exactly 10 ms at 0 s. The master gain fades from 1 to silence over 5 min from 120 s, so the output is exact zeros from 420 s. Values are placeholders, not starter defaults. A test fixture, not for listening.",
  "length_s": 480,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 2,
    "am_depth_percent": 75,
    "shape": "sine"
  },
  "binaural": {
    "carrier_left_hz": 100,
    "beat_rate_hz": 2,
    "gain": {
      "initial": 0,
      "ramps": [
        {
          "start_s": 0,
          "duration_s": 0.01,
          "to": 1
        }
      ]
    }
  },
  "master": {
    "gain": {
      "initial": 1,
      "ramps": [
        {
          "start_s": 120,
          "duration_s": 300,
          "to": 0
        }
      ]
    }
  }
}
)";

// gain-end-fade-loop.json, as committed.
constexpr char kGainFixture3[] = R"({
  "schema_version": "1.0",
  "engine_version": "0.0.1",
  "seed": 42,
  "author": "Arcani test fixtures",
  "date": "2026-11-26",
  "rationale": "Gain ramp fixture (Story 4.4): learn mode, max run time 20 min, length 1200 s, opening 0 s, body 120 s. Theta reference: a 450 Hz carrier amplitude-modulated by the sine envelope at a fixed 4 Hz theta rate, 75 percent AM depth; gamma PAC layer: a 250 Hz sine carrier amplitude-modulated at 40 Hz with its AM depth opening to 100 percent for 50 ms bursts at the 0 degree coupling phase. The master gain fades from 1 to silence over the last 5 min before the cap (a raised cosine from 900 s for 300 s, ending at 1200 s). Values are placeholders, not starter defaults. A test fixture, not for listening.",
  "length_s": 1200,
  "loudness_target_lufs": -36,
  "theta_reference": {
    "carrier_hz": 450,
    "rate_hz": 4,
    "am_depth_percent": 75,
    "shape": "sine"
  },
  "gamma_pac": {
    "carrier_hz": 250,
    "rate_hz": 40,
    "am_depth_percent": 100,
    "carrier_wave": "sine",
    "coupling": "bursts",
    "coupling_phase_deg": 0
  },
  "loop": {
    "mode": "learn",
    "opening_s": 0,
    "body_s": 120,
    "max_run_time_min": 20
  },
  "master": {
    "gain": {
      "initial": 1,
      "ramps": [
        {
          "start_s": 900,
          "duration_s": 300,
          "to": 0
        }
      ]
    }
  }
}
)";

constexpr double kGainProbeWindowSeconds = 1.0;  // gain_constants probe_window_s
constexpr double kGainProbeHalfSeconds = 0.5;    // gain_constants probe_half_s

// One gain fixture: for every ramp (arc_plan_gain_ramp order), a window of
// 1 s from max(0, min(edge - 0.5 s, N - 1 s)) at its start and then at its
// end, each by arc_seek and one arc_render, output only, float32; empty on
// any API failure.
std::vector<float> render_gain_windows(const std::string& recipe, std::uint32_t fs) {
  arc_compile_options options;
  std::memset(&options, 0, sizeof options);
  options.mode = ARC_MODE_MEASURE;
  options.sample_rate = fs;
  options.mute_binaural_ear = ARC_MUTE_NONE;
  arc_error error;
  arc_plan* plan = nullptr;
  if (arc_compile(recipe.data(), recipe.size(), &options, &plan, &error) != ARC_OK) {
    std::fprintf(stderr, "arcani-hashprobe: compile failed: %s %s %s %s\n", error.parameter, error.value,
                 error.rule, error.limit);
    return {};
  }
  const std::uint64_t end = arc_plan_frame_count(plan);
  const std::uint64_t one = arcani::core::seconds_to_samples(kGainProbeWindowSeconds, fs);
  const std::uint64_t half = arcani::core::seconds_to_samples(kGainProbeHalfSeconds, fs);
  std::vector<std::uint64_t> starts;
  const std::size_t count = arc_plan_gain_ramp_count(plan);
  bool ok = true;
  for (std::size_t i = 0; i < count && ok; ++i) {
    arc_gain_ramp ramp;
    ok = arc_plan_gain_ramp(plan, i, &ramp, &error) == ARC_OK;
    for (const std::uint64_t edge : {ramp.start_frame, ramp.end_frame}) {
      if (!ok) {
        break;
      }
      const std::uint64_t latest = end - one;
      const std::uint64_t lead = edge > half ? edge - half : 0;
      starts.push_back(lead < latest ? lead : latest);
    }
  }
  arc_renderer* renderer = nullptr;
  ok = ok && arc_renderer_create(plan, &renderer, &error) == ARC_OK;
  std::vector<double> stereo(2 * one * starts.size());
  for (std::size_t w = 0; w < starts.size() && ok; ++w) {
    ok = arc_seek(renderer, starts[w], &error) == ARC_OK &&
         arc_render(renderer, stereo.data() + 2 * one * w, static_cast<std::size_t>(one), nullptr, &error) == ARC_OK;
  }
  arc_renderer_destroy(renderer);
  arc_plan_release(plan);
  if (!ok) {
    std::fprintf(stderr, "arcani-hashprobe: gain render failed: %s\n", error.rule);
    return {};
  }
  std::vector<float> out(stereo.size());
  for (std::size_t i = 0; i < stereo.size(); ++i) {
    out[i] = static_cast<float>(stereo[i]);
  }
  return out;
}

// The four gain fixtures in turn; empty if any one fails.
std::vector<float> probe_gain_ramps(std::uint32_t fs) {
  std::vector<float> out;
  for (const std::string& recipe : {std::string(kGainFixture0, sizeof kGainFixture0 - 1),
                                   std::string(kGainFixture1, sizeof kGainFixture1 - 1),
                                   std::string(kGainFixture2, sizeof kGainFixture2 - 1),
                                   std::string(kGainFixture3, sizeof kGainFixture3 - 1)}) {
    const std::vector<float> part = render_gain_windows(recipe, fs);
    if (part.empty()) {
      return {};
    }
    out.insert(out.end(), part.begin(), part.end());
  }
  return out;
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 2) {
    std::fprintf(stderr, "usage: arcani-hashprobe OUT_DIR\n");
    return 2;
  }
  const std::string out_dir = argv[1];
  struct Component {
    const char* name;
    std::vector<float> samples;
  };
  const Component components[] = {
      {"probe-arith", probe_arith()},
      {"sine-44100", probe_sine(44100)},
      {"sine-48000", probe_sine(48000)},
      {"stub-chain-44100", probe_stub_chain(44100, false)},
      {"stub-chain-48000", probe_stub_chain(48000, false)},
      {"stub-chain-blocks-44100", probe_stub_chain(44100, true)},
      {"stub-chain-blocks-48000", probe_stub_chain(48000, true)},
      {"theta-envelopes-44100", probe_theta(44100)},
      {"theta-envelopes-48000", probe_theta(48000)},
      {"gamma-uncoupled-44100", probe_gamma(44100)},
      {"gamma-uncoupled-48000", probe_gamma(48000)},
      {"gamma-swell-44100", probe_swell(44100)},
      {"gamma-swell-48000", probe_swell(48000)},
      {"binaural-cycle-44100", probe_binaural_cycle(44100)},
      {"binaural-cycle-48000", probe_binaural_cycle(48000)},
      {"gamma-bursts-44100", probe_bursts(44100)},
      {"gamma-bursts-48000", probe_bursts(48000)},
      {"rate-curves-44100", probe_rate_curves(44100)},
      {"rate-curves-48000", probe_rate_curves(48000)},
      {"loop-44100", probe_loop(44100)},
      {"loop-48000", probe_loop(48000)},
      {"components", probe_components()},
      {"stub-chain-final-44100", probe_stub_chain_final(44100)},  // Story 4.2
      {"stub-chain-final-48000", probe_stub_chain_final(48000)},
      {"gain-ramps-44100", probe_gain_ramps(44100)},  // Story 4.4
      {"gain-ramps-48000", probe_gain_ramps(48000)},
      {"drift-8h-44100", probe_drift(44100)},  // Story 5.1
      {"drift-8h-48000", probe_drift(48000)},
  };
  for (const Component& c : components) {
    if (c.samples.empty()) {
      std::fprintf(stderr, "arcani-hashprobe: component %s is empty\n", c.name);
      return 1;
    }
    const std::string path = out_dir + "/" + c.name + ".f32";
    if (!write_f32(path, c.samples)) {
      std::fprintf(stderr, "arcani-hashprobe: cannot write %s\n", path.c_str());
      return 1;
    }
    std::printf("arcani-hashprobe: wrote %s (%zu samples)\n", path.c_str(), c.samples.size());
  }
  return 0;
}
