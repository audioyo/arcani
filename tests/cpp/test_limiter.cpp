// Limiter (Story 4.5; docs/signal-spec.md, Limiter, and its edits to Stub
// chain, Gain ramps, Loudness gain, and True peak).
//
// Contracts (spec Implementation Notes):
// - engine/src/core/limiter.hpp, namespace arcani::core:
//     double limiter_gain(double m_l, double m_r, double ceiling) noexcept;
//   a_L = |m_l|, a_R = |m_r|, p = a_L >= a_R ? a_L : a_R; p > ceiling ?
//   ceiling / p : 1.0 exactly (no division); ceiling = +infinity gives 1.0.
// - engine/src/plan/plan.hpp, namespace arcani::plan:
//     inline constexpr double kLimiterCeiling = 0x1.c8520affa0a4bp-1;
//   the plan holds it in final mode and +infinity in measure mode.
// - arcani/arcani.h: arc_taps gains, after binaural_gained and in this
//   order, master_gained (the limiter input, (join * g) * gM) and
//   limiter_gain (r, the same value in both channels); master still equals
//   the render output. Past the session end every tap and the output are
//   +0.0 except limiter_gain, which is 1.0.
// - cli/report.hpp (arcani_cli_core), namespace arcani::cli:
//     std::uint64_t limiter_reduced_samples(std::span<const double> out,
//         std::span<const double> master_gained, std::span<const double> limiter_gain) noexcept;
//     Assertion limiter_idle_assertion(const arcani::test::tables::Row& row, std::uint64_t count);
//
// Vectors from the generated spec_tables.hpp (kLimiter_*, kLimiterCases);
// rows limiter-idle and true-peak through the assertion call. The vector
// constants are cross-checked against the rows, never used in their place.
// The harness copy of the law runs now and must give every vector bit for
// bit; every engine part is reached through __has_include or compile-time
// detection, so the suite builds before it exists and the missing parts
// fail as test cases.
//
// Must-fail render (decision 6): kLimiter_must_fail_fixture with
// loudness_gain_db replaced in the harness by kLimiter_must_fail_gain
// (0.00 dB); its limiter input peaks near +6 dBFS, so the limiter acts.

#include <arcani/arcani.h>

#include <catch2/catch_test_macros.hpp>

#ifdef ARC_ERROR_FIELD_BYTES

#include "api_helpers.hpp"
#include "loudness_gain_helpers.hpp"
#include "spec_helpers.hpp"
#include "spec_tables.hpp"
#include "tables.hpp"

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <limits>
#include <span>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>

#if __has_include("core/limiter.hpp")
#include "core/limiter.hpp"
#include "plan/plan.hpp"
#define ARCANI_TEST_HAVE_LIMITER_CORE 1
#endif

#if defined(ARCANI_HAVE_CLI_CORE) && __has_include("report.hpp")
#include "report.hpp"
#define ARCANI_TEST_HAVE_CLI_REPORT 1
#endif

namespace api = arcani::test::api;
namespace spec = arcani::test::spec;
namespace tables = arcani::test::tables;
namespace lg = arcani::test::loudness;

namespace {

std::uint64_t bits(double x) { return api::bits(x); }

constexpr double kInf = std::numeric_limits<double>::infinity();

// The harness copy of Limiter, Law: one binary64 operation per line.
struct Frame {
  double p = 0.0;
  bool acts = false;
  double r = 1.0;
  double out_l = 0.0;
  double out_r = 0.0;
};

Frame harness_law(double m_l, double m_r, double c) {
  Frame f;
  const double a_l = std::fabs(m_l);
  const double a_r = std::fabs(m_r);
  f.p = a_l >= a_r ? a_l : a_r;
  f.acts = f.p > c;
  f.r = f.acts ? c / f.p : 1.0;
  f.out_l = m_l * f.r;
  f.out_r = m_r * f.r;
  return f;
}

double case_ceiling(const spec::LimiterCaseVector& v) { return v.final_mode ? spec::kLimiter_ceiling : kInf; }

// The harness count of Limiter, Assertion: channel samples with r not
// exactly 1.0 or the output not bit for bit the limiter input.
std::size_t harness_reduced(const std::vector<double>& out, const std::vector<double>& master_gained,
                            const std::vector<double>& limiter_gain) {
  std::size_t count = 0;
  for (std::size_t k = 0; k < out.size(); ++k) {
    count += (bits(limiter_gain[k]) != bits(1.0) || bits(out[k]) != bits(master_gained[k])) ? 1 : 0;
  }
  return count;
}

void require_limiter_taps() {
  if (!api::HasLimiterTaps<arc_taps>) {
    FAIL(api::kNoLimiterTaps);
  }
}

// The must-fail copy: the fixture with its stored gain replaced (decision 6).
std::string must_fail_text() {
  std::string text = api::valid(spec::kLimiter_must_fail_fixture);
  REQUIRE(lg::replace_member_value(text, "loudness_gain_db", spec::kLimiter_must_fail_gain));
  return text;
}

struct Render {
  std::uint64_t frames = 0;  // the session length N
  std::vector<double> out;
  api::TapBuffers taps{0};
};

// The whole session plus `extra` frames, with every tap; `start` > 0 seeks
// first and renders [start, N + extra).
Render render_all(const std::string& text, arc_mode mode, std::uint32_t fs, std::uint64_t extra = 0,
                  std::uint64_t start = 0, arc_mute_ear mute = ARC_MUTE_NONE) {
  api::PlanPtr plan = api::compile_ok(text, api::options(mode, fs, mute));
  Render r;
  r.frames = arc_plan_frame_count(plan.get());
  REQUIRE(r.frames > start);
  const auto total = static_cast<std::size_t>(r.frames + extra - start);
  r.taps = api::TapBuffers(total);
  api::RendererPtr renderer = api::renderer(plan.get());
  if (start > 0) {
    api::seek(renderer.get(), start);
  }
  const arc_taps t = r.taps.taps();
  r.out = api::render(renderer.get(), total, &t);
  return r;
}

// Idle: out == master_gained == master bit for bit and r exactly 1.0.
std::size_t idle_mismatches(const Render& r) {
  std::size_t bad = harness_reduced(r.out, r.taps.master_gained, r.taps.limiter_gain);
  for (std::size_t k = 0; k < r.out.size(); ++k) {
    bad += bits(r.taps.master[k]) != bits(r.out[k]);
  }
  return bad;
}

// The law on every frame of a render, against the limiter input tap and
// ceiling c. Counts each mismatching channel sample of r, out, and master.
std::size_t law_mismatches(const Render& r, double c) {
  std::size_t bad = 0;
  for (std::size_t n = 0; 2 * n + 1 < r.out.size(); ++n) {
    const Frame f = harness_law(r.taps.master_gained[2 * n], r.taps.master_gained[2 * n + 1], c);
    bad += bits(r.taps.limiter_gain[2 * n]) != bits(f.r);
    bad += bits(r.taps.limiter_gain[2 * n + 1]) != bits(f.r);
    bad += bits(r.out[2 * n]) != bits(f.out_l);
    bad += bits(r.out[2 * n + 1]) != bits(f.out_r);
    bad += bits(r.taps.master[2 * n]) != bits(r.out[2 * n]);
    bad += bits(r.taps.master[2 * n + 1]) != bits(r.out[2 * n + 1]);
  }
  return bad;
}

std::size_t frames_acting(const Render& r) {
  std::size_t count = 0;
  for (std::size_t n = 0; 2 * n < r.taps.limiter_gain.size(); ++n) {
    count += r.taps.limiter_gain[2 * n] < 1.0 ? 1 : 0;
  }
  return count;
}

std::size_t channels_differ(const Render& r) {
  std::size_t count = 0;
  for (std::size_t n = 0; 2 * n + 1 < r.taps.limiter_gain.size(); ++n) {
    count += bits(r.taps.limiter_gain[2 * n]) != bits(r.taps.limiter_gain[2 * n + 1]) ? 1 : 0;
  }
  return count;
}

double peak(const std::vector<double>& x) {
  double p = 0.0;
  for (const double v : x) {
    p = std::fmax(p, std::fabs(v));
  }
  return p;
}

// Arc_taps member offsets in order; empty before the Story 4.5 taps exist.
template <class T>
std::vector<std::ptrdiff_t> tap_offsets() {
  if constexpr (api::HasLimiterTaps<T> && api::HasGainTaps<T>) {
    T t{};
    const auto at = [&](const void* p) { return static_cast<const char*>(p) - reinterpret_cast<const char*>(&t); };
    return {at(&t.theta_reference),        at(&t.gamma_pac),        at(&t.stereo_bus),
            at(&t.binaural_join),          at(&t.master),           at(&t.theta_reference_gained),
            at(&t.gamma_pac_gained),       at(&t.binaural),         at(&t.binaural_gained),
            at(&t.master_gained),          at(&t.limiter_gain)};
  } else {
    return {};
  }
}

}  // namespace

// ------------------------------------------------------------ rows and vectors (run now)

TEST_CASE("limiter: row limiter-idle agrees with the vector constants", "[limiter][rows]") {
  const tables::Row& idle = tables::row(spec::kLimiter_row);
  CHECK(idle.id == "limiter-idle");
  CHECK(idle.kind == "thresholds");
  CHECK(idle.value() == 0.0);
  CHECK(idle.unit == spec::kLimiter_unit);
  CHECK(std::string(spec::kLimiter_assertion) == "limiter_idle");
  REQUIRE(std::size(spec::kLimiter_new_taps) == 2);
  CHECK(std::string(spec::kLimiter_new_taps[0]) == "master_gained");
  CHECK(std::string(spec::kLimiter_new_taps[1]) == "limiter_gain");
  // The must-fail gain is legal (row loudness-gain) and the fixture is the
  // final fixture of Story 4.3, whose stored gain is the vector's.
  const tables::Row& gain = tables::row(spec::kLoudnessGain_row);
  const double g = std::strtod(spec::kLimiter_must_fail_gain, nullptr);
  CHECK(g >= gain.min);
  CHECK(g <= gain.max);
  CHECK(std::string(spec::kLimiter_must_fail_fixture) == spec::kTruePeak_final_fixture);
  CHECK(std::string(spec::kLimiter_raised_gain) == "-6.50");
  CHECK(std::string(spec::kLimiter_final_fixture_gain) == spec::kTruePeak_final_fixture_gain);
  CHECK(lg::member_value(api::valid(spec::kLimiter_must_fail_fixture), "loudness_gain_db") ==
        spec::kLimiter_final_fixture_gain);
}

TEST_CASE("limiter: the ceiling is the binary64 nearest 10^(v / 20) of row true-peak", "[limiter][rows]") {
  const tables::Row& tp = tables::row(spec::kLimiter_ceiling_row);
  CHECK(tp.id == "true-peak");
  CHECK(tp.kind == "thresholds");
  const double v = tp.value();
  CHECK(spec::kLimiter_ceiling_db == v);
  CHECK(bits(spec::kLimiter_ceiling) == spec::kLimiter_ceiling_bits);
  const double approx = std::pow(10.0, v / 20.0);
  INFO("pow " << approx << ", ceiling " << spec::kLimiter_ceiling);
  CHECK((spec::kLimiter_ceiling == approx || spec::kLimiter_ceiling == std::nextafter(approx, 0.0) ||
         spec::kLimiter_ceiling == std::nextafter(approx, 2.0)));
  // Must-fail: the -1.00 dB stored-gain vector (an approximation of the same
  // value through the gain law) is not the ceiling.
  for (const auto& gv : spec::kLoudnessGainValues) {
    if (std::string(gv.text) == "-1.00") {
      CHECK(gv.g_bits != spec::kLimiter_ceiling_bits);
    }
  }
}

TEST_CASE("limiter: the engine ceiling constant is the vector's", "[limiter][rows]") {
#ifdef ARCANI_TEST_HAVE_LIMITER_CORE
  CHECK(bits(arcani::plan::kLimiterCeiling) == spec::kLimiter_ceiling_bits);
  CHECK(arcani::plan::kLimiterCeiling == spec::kLimiter_ceiling);
#else
  FAIL("not implemented: engine/src/core/limiter.hpp and plan::kLimiterCeiling (Story 4.5)");
#endif
}

TEST_CASE("limiter: the harness law gives every kLimiterCases row bit for bit", "[limiter][vectors]") {
  std::size_t final_rows = 0;
  std::size_t measure_rows = 0;
  std::size_t acting = 0;
  for (const auto& v : spec::kLimiterCases) {
    INFO("case " << v.name);
    const Frame f = harness_law(v.m_l, v.m_r, case_ceiling(v));
    CHECK(bits(f.p) == bits(v.p));
    CHECK(f.acts == v.acts);
    CHECK(bits(f.r) == v.r_bits);
    CHECK(bits(v.r) == v.r_bits);
    CHECK(bits(f.out_l) == v.out_l_bits);
    CHECK(bits(f.out_r) == v.out_r_bits);
    if (v.acts) {
      ++acting;
      CHECK(f.r < 1.0);
      CHECK(f.r > 0.0);
      // The peak of the output is at most one ulp above C.
      CHECK(std::fmax(std::fabs(f.out_l), std::fabs(f.out_r)) <= std::nextafter(spec::kLimiter_ceiling, 2.0));
    } else {
      CHECK(bits(f.r) == bits(1.0));
      CHECK(bits(f.out_l) == bits(v.m_l));
      CHECK(bits(f.out_r) == bits(v.m_r));
    }
    (v.final_mode ? final_rows : measure_rows) += 1;
  }
  CHECK(final_rows == 10);
  CHECK(measure_rows == 2);
  CHECK(acting == 5);
  // Must-fails for the harness: a law that reads the left channel alone
  // misses clamp_right; a law that scales only the peak channel misses
  // clamp_left's right output.
  for (const auto& v : spec::kLimiterCases) {
    const std::string name = v.name;
    if (name == "clamp_right") {
      const Frame left_only = harness_law(v.m_l, 0.0, case_ceiling(v));
      CHECK(bits(left_only.r) != v.r_bits);
    }
    if (name == "clamp_left") {
      CHECK(bits(v.m_r) != v.out_r_bits);
    }
  }
}

TEST_CASE("limiter: core::limiter_gain gives every kLimiterCases row bit for bit", "[limiter][vectors]") {
#ifdef ARCANI_TEST_HAVE_LIMITER_CORE
  for (const auto& v : spec::kLimiterCases) {
    INFO("case " << v.name);
    const double c = v.final_mode ? arcani::plan::kLimiterCeiling : kInf;
    const double r = arcani::core::limiter_gain(v.m_l, v.m_r, c);
    CHECK(bits(r) == v.r_bits);
    CHECK(bits(v.m_l * r) == v.out_l_bits);
    CHECK(bits(v.m_r * r) == v.out_r_bits);
  }
  // Silence and +infinity give 1.0 with no division.
  CHECK(bits(arcani::core::limiter_gain(0.0, -0.0, spec::kLimiter_ceiling)) == bits(1.0));
  CHECK(bits(arcani::core::limiter_gain(4.0, -4.0, kInf)) == bits(1.0));
#else
  FAIL("not implemented: engine/src/core/limiter.hpp, core::limiter_gain (Story 4.5)");
#endif
}

// ------------------------------------------------------------ the C API: taps and renders

TEST_CASE("arc_taps: master_gained and limiter_gain follow binaural_gained in order", "[limiter][api][taps]") {
  require_limiter_taps();
  const auto off = tap_offsets<arc_taps>();
  REQUIRE(off.size() == 11);
  for (std::size_t i = 1; i < off.size(); ++i) {
    CHECK(off[i] == off[i - 1] + static_cast<std::ptrdiff_t>(sizeof(double*)));
  }
  CHECK(sizeof(arc_taps) == 11 * sizeof(double*));
}

TEST_CASE("limiter idle: the final fixture and the measure renders keep out == master_gained == master, r 1.0",
          "[limiter][api]") {
  require_limiter_taps();
  for (const std::uint32_t fs : spec::sample_rates()) {
    INFO("fs " << fs);
    const Render f = render_all(api::valid(spec::kLimiter_must_fail_fixture), ARC_MODE_FINAL, fs);
    CHECK(idle_mismatches(f) == 0);
    CHECK(peak(f.taps.master_gained) <= spec::kLimiter_ceiling);
    for (const char* fixture : {api::kBeat0, api::kBeat6, api::kNoGain, api::kNoLayers}) {
      INFO(fixture);
      const Render m = render_all(api::valid(fixture), ARC_MODE_MEASURE, fs);
      CHECK(idle_mismatches(m) == 0);
    }
    // Must-fail for the idle check: one r of 0.5, and one output sample
    // -0.0 against +0.0, each count.
    Render doctored = f;
    doctored.taps.limiter_gain[100] = 0.5;
    CHECK(idle_mismatches(doctored) == 1);
    Render zero = render_all(api::valid(api::kNoLayers), ARC_MODE_FINAL, fs);
    REQUIRE(bits(zero.out[0]) == 0);
    zero.out[0] = -0.0;
    zero.taps.master[0] = -0.0;
    CHECK(idle_mismatches(zero) == 1);
  }
}

TEST_CASE("limiter must-fail: at 0.00 dB the limiter acts, r is one per frame, out == master_gained * r",
          "[limiter][api][mustfail]") {
  require_limiter_taps();
  const std::string text = must_fail_text();
  const double c = spec::kLimiter_ceiling;
  for (const std::uint32_t fs : spec::sample_rates()) {
    INFO("fs " << fs);
    const Render f = render_all(text, ARC_MODE_FINAL, fs);
    // Its limiter input is the join at unit gain and peaks near +6 dBFS.
    CHECK(api::same_bytes(f.taps.master_gained, f.taps.binaural_join));
    CHECK(peak(f.taps.master_gained) > 1.8);
    CHECK(frames_acting(f) > 0);
    CHECK(frames_acting(f) < static_cast<std::size_t>(f.frames));
    CHECK(channels_differ(f) == 0);
    CHECK(law_mismatches(f, c) == 0);
    CHECK(peak(f.out) <= std::nextafter(c, 2.0));
    CHECK(harness_reduced(f.out, f.taps.master_gained, f.taps.limiter_gain) > 0);
    // r == C / p exactly where p > C and 1.0 elsewhere.
    std::size_t bad = 0;
    for (std::size_t n = 0; n < static_cast<std::size_t>(f.frames); ++n) {
      const double p = std::fmax(std::fabs(f.taps.master_gained[2 * n]), std::fabs(f.taps.master_gained[2 * n + 1]));
      const double want = p > c ? c / p : 1.0;
      bad += bits(f.taps.limiter_gain[2 * n]) != bits(want) ? 1 : 0;
    }
    CHECK(bad == 0);
    // Must-fail for the law check: the ceiling one ulp off.
    CHECK(law_mismatches(f, std::nextafter(c, 2.0)) > 0);
    // In measure mode the same copy is idle (C = +infinity).
    const Render m = render_all(text, ARC_MODE_MEASURE, fs);
    CHECK(idle_mismatches(m) == 0);
    CHECK(api::same_bytes(m.taps.master_gained, f.taps.master_gained));
    CHECK(peak(m.out) > 1.8);
  }
}

TEST_CASE("limiter must-fail: past the session end every tap and the output are +0.0 and limiter_gain is 1.0",
          "[limiter][api]") {
  require_limiter_taps();
  constexpr std::uint64_t kExtra = 500;
  const std::string text = must_fail_text();
  for (const std::uint32_t fs : spec::sample_rates()) {
    INFO("fs " << fs);
    const Render f = render_all(text, ARC_MODE_FINAL, fs, kExtra);
    const auto end = static_cast<std::size_t>(2 * f.frames);
    REQUIRE(f.out.size() == end + 2 * kExtra);
    const auto& t = f.taps;
    for (const std::vector<double>* x : {&f.out, &t.theta_reference, &t.gamma_pac, &t.stereo_bus, &t.binaural_join,
                                         &t.master, &t.theta_gained, &t.gamma_gained, &t.binaural, &t.binaural_gained,
                                         &t.master_gained}) {
      CHECK(api::all_exact_zero(x->data() + end, 2 * kExtra));
    }
    std::size_t not_one = 0;
    for (std::size_t k = end; k < t.limiter_gain.size(); ++k) {
      not_one += bits(t.limiter_gain[k]) != bits(1.0) ? 1 : 0;
    }
    CHECK(not_one == 0);
    CHECK(frames_acting(f) > 0);
  }
}

TEST_CASE("limiter must-fail: a seek into the render equals the continuous render", "[limiter][api][seek]") {
  require_limiter_taps();
  const std::string text = must_fail_text();
  for (const std::uint32_t fs : spec::sample_rates()) {
    INFO("fs " << fs);
    const Render whole = render_all(text, ARC_MODE_FINAL, fs);
    // A start inside a clamped stretch and one at a frame chosen by rate.
    std::uint64_t acting = 0;
    for (std::size_t n = static_cast<std::size_t>(fs) / 3; n < static_cast<std::size_t>(whole.frames); ++n) {
      if (whole.taps.limiter_gain[2 * n] < 1.0) {
        acting = n;
        break;
      }
    }
    REQUIRE(acting > 0);
    for (const std::uint64_t start : {acting, static_cast<std::uint64_t>(fs / 7)}) {
      INFO("seek to " << start);
      const Render tail = render_all(text, ARC_MODE_FINAL, fs, 0, start);
      const auto at = static_cast<std::size_t>(2 * start);
      REQUIRE(tail.out.size() == whole.out.size() - at);
      CHECK(api::same_bytes(tail.out.data(), whole.out.data() + at, tail.out.size()));
      CHECK(api::same_bytes(tail.taps.master_gained.data(), whole.taps.master_gained.data() + at, tail.out.size()));
      CHECK(api::same_bytes(tail.taps.limiter_gain.data(), whole.taps.limiter_gain.data() + at, tail.out.size()));
      CHECK(api::same_bytes(tail.taps.master.data(), whole.taps.master.data() + at, tail.out.size()));
    }
  }
}

// ------------------------------------------------------------ the command-line assertion

#ifdef ARCANI_TEST_HAVE_CLI_REPORT

// Lookup probe: inside arcani::cli_limiter_probe, the using-directive for
// arcani::cli makes its names visible as members of arcani, which
// unqualified lookup reaches before the global fallbacks; a real
// limiter_reduced_samples or limiter_idle_assertion hides its fallback.
namespace limiter_cli_fallback {
struct Missing {};
struct MissingCall {
  template <class... A>
  Missing operator()(A&&...) const {
    return {};
  }
};
inline constexpr MissingCall limiter_reduced_samples{};
inline constexpr MissingCall limiter_idle_assertion{};
}  // namespace limiter_cli_fallback

namespace arcani::cli_limiter_probe {
using namespace ::limiter_cli_fallback;
using namespace arcani::cli;
// Templates, so a call is checked only where it is used.
template <class S>
auto call_reduced(S out, S gained, S r) {
  return limiter_reduced_samples(out, gained, r);
}
template <class R>
auto call_assertion(const R& row, std::uint64_t count) {
  return limiter_idle_assertion(row, count);
}
inline constexpr bool kDeclared =
    !std::is_same_v<decltype(call_reduced(std::span<const double>{}, std::span<const double>{},
                                          std::span<const double>{})),
                    ::limiter_cli_fallback::Missing> &&
    !std::is_same_v<decltype(call_assertion(std::declval<const arcani::test::tables::Row&>(), std::uint64_t{0})),
                    ::limiter_cli_fallback::Missing>;
}  // namespace arcani::cli_limiter_probe

namespace {

namespace cli = arcani::cli;
namespace probe = arcani::cli_limiter_probe;

template <class T>
std::uint64_t cli_count(const std::vector<T>& out, const std::vector<T>& gained, const std::vector<T>& r) {
  if constexpr (probe::kDeclared) {
    return static_cast<std::uint64_t>(
        probe::call_reduced(std::span<const T>(out), std::span<const T>(gained), std::span<const T>(r)));
  } else {
    (void)out;
    (void)gained;
    (void)r;
    return UINT64_MAX;
  }
}

template <class R>
cli::Assertion cli_assertion(const R& row, std::uint64_t count) {
  if constexpr (probe::kDeclared) {
    return probe::call_assertion(row, count);
  } else {
    (void)row;
    (void)count;
    return {};
  }
}

}  // namespace

TEST_CASE("limiter_idle: cli::limiter_reduced_samples and cli::limiter_idle_assertion on harness spans",
          "[limiter][report][cli]") {
  if (!probe::kDeclared) {
    FAIL("not implemented: cli::limiter_reduced_samples and cli::limiter_idle_assertion (Story 4.5)");
  }
  const tables::Row& row = tables::row(spec::kLimiter_row);
  // Four frames of a harness render, idle.
  const std::vector<double> gained = {0.25, -0.5, 0.0, -0.0, 0.875, 0.125, -0.75, 0.5};
  const std::vector<double> ones(gained.size(), 1.0);
  const std::uint64_t idle = cli_count(gained, gained, ones);
  CHECK(idle == 0);
  CHECK(idle == harness_reduced(gained, gained, ones));
  const cli::Assertion pass = cli_assertion(row, idle);
  CHECK(pass.name == spec::kLimiter_assertion);
  CHECK(pass.row == row.id);
  CHECK(pass.threshold == row.value());
  CHECK(pass.unit == row.unit);
  REQUIRE(pass.measured.has_value());
  CHECK(*pass.measured == 0.0);
  CHECK(pass.result == cli::Result::pass);
  CHECK(pass.note.empty());
  // One r of 0.5 fails with 1.
  std::vector<double> r = ones;
  r[3] = 0.5;
  const std::uint64_t one_r = cli_count(gained, gained, r);
  CHECK(one_r == 1);
  const cli::Assertion fail = cli_assertion(row, one_r);
  CHECK(fail.result == cli::Result::fail);
  REQUIRE(fail.measured.has_value());
  CHECK(*fail.measured == 1.0);
  CHECK(fail.note.empty());
  // One -0.0 against +0.0 fails with 1.
  std::vector<double> out = gained;
  REQUIRE(bits(out[2]) == 0);
  out[2] = -0.0;
  CHECK(cli_count(out, gained, ones) == 1);
  // Both channels of one frame fail with 2.
  std::vector<double> scaled = gained;
  std::vector<double> frame_r = ones;
  const Frame f = harness_law(4.0 * gained[4], 4.0 * gained[5], spec::kLimiter_ceiling);
  REQUIRE(f.acts);
  scaled[4] = 4.0 * gained[4];
  scaled[5] = 4.0 * gained[5];
  out = scaled;
  out[4] = f.out_l;
  out[5] = f.out_r;
  frame_r[4] = f.r;
  frame_r[5] = f.r;
  CHECK(cli_count(out, scaled, frame_r) == 2);
  CHECK(cli_count(out, scaled, frame_r) == harness_reduced(out, scaled, frame_r));
  CHECK(cli_assertion(row, 2).result == cli::Result::fail);
  // An empty render passes with 0.
  const std::vector<double> none;
  CHECK(cli_count(none, none, none) == 0);
}

#else  // ARCANI_TEST_HAVE_CLI_REPORT

TEST_CASE("limiter_idle: cli::limiter_reduced_samples and cli::limiter_idle_assertion on harness spans",
          "[limiter][report][cli]") {
  FAIL("arcani_cli_core with cli/report.hpp does not exist");
}

#endif  // ARCANI_TEST_HAVE_CLI_REPORT

#else  // ARC_ERROR_FIELD_BYTES

TEST_CASE("limiter: the C API", "[limiter]") {
  FAIL("arcani/arcani.h does not declare the Story 1.2 C API yet (no ARC_ERROR_FIELD_BYTES)");
}

#endif  // ARC_ERROR_FIELD_BYTES
