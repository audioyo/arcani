// Story 5.1: analytic whole-session drift of every compile-accepted recipe
// (docs/signal-spec.md, Drift) and the 8 h session-length bound (range row
// session-length, decision 4).
//
// Drift, binary64: for every *.json under recipes/ (recursively) that
// compiles in measure mode at a native rate, every increment-driven signal
// of the recipe gets its timing error over the run T = length_s from the
// engine's own increments (core/phase.hpp, phase_increment): a carrier
// e(f) * T / f; a theta or gamma rate (e(r) * T + s * P * e_P * T) / r; the
// beat rate (|(inc_C - inc_L) * fs / 2^64 - r| * T + s * P * e_P * T) / r;
// every rate cycle tau_P = e_P * T * P, e_P = |inc_P * fs / 2^64 - 1 / P| with
// inc_P from q_P = 1.0 / P. At f = 0 or r = 0 the timing error is 0. The
// recipe drift is the largest of them and must be strictly below row
// drift-8h. Measuring e(f) in binary64 adds a few units in the last place of
// f (Core, Frequency error); the exact Fraction twin is
// tests/python/test_drift_analytic.py. The four starters are required by name
// at both rates, one section each named like focus.json@44100 (Story 6.7).
//
// The integer increments are cross-checked against the drift vectors
// (tests/data/signal_spec_vectors.json, key drift), read at run time with the
// engine's JSON parser. Must-fails, doctored here and never in engine/: an
// offset added to one increment pushes the drift fixture over the row.
//
// No threshold or range is written here as a literal: the bound comes from
// row drift-8h and the session length from row session-length.

#include "api_helpers.hpp"
#include "core/phase.hpp"
#include "json/value.hpp"
#include "spec_helpers.hpp"

#include <catch2/catch_test_macros.hpp>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <optional>
#include <string>
#include <vector>

#ifndef ARCANI_TEST_DATA_DIR
#error "ARCANI_TEST_DATA_DIR must name tests/data/"
#endif

namespace spec = arcani::test::spec;
using arcani::core::phase_increment;

namespace {

namespace fsys = std::filesystem;

const char* const kDriftFixture = "drift-8h-all-layers.json";
const char* const kLayerFixtures[] = {"starter-focus-layers.json", "starter-learn-layers.json",
                                      "starter-relax-layers.json", "starter-sleep-layers.json"};

struct Signal {
  std::string name;
  double tau = 0.0;              // timing error, seconds
  std::uint64_t inc = 0;         // the signal's increment (beat rate: inc_C - inc_L)
  std::uint64_t period_inc = 0;  // the cycle increment where a cycle applies
  bool has_period = false;
};

// A harness fault: `offset` phase units added to the named signal's
// increment ("theta carrier", "theta rate cycle", ...). Never in engine/.
struct Doctor {
  std::string signal;
  std::uint64_t offset = 0;
};

std::uint64_t doctored(std::uint64_t inc, const std::string& name, const Doctor& d) {
  return d.signal == name ? inc + d.offset : inc;
}

double played_hz(std::uint64_t inc, std::uint32_t fs) {
  return static_cast<double>(inc) * static_cast<double>(fs) / 0x1p64;
}

std::optional<double> number(const arcani::json::Value& obj, const char* key) {
  const arcani::json::Value* v = obj.find(key);
  if (v == nullptr || v->kind() != arcani::json::Kind::Number) {
    return std::nullopt;
  }
  return v->number();
}

double carrier_tau(double f, std::uint64_t inc, std::uint32_t fs, double run_s) {
  if (f == 0.0) {
    return 0.0;
  }
  return std::fabs(played_hz(inc, fs) - f) * run_s / f;
}

struct Cycle {
  bool present = false;
  double swing = 0.0;
  double period = 0.0;
  std::uint64_t inc = 0;
  double error_hz = 0.0;
  double tau = 0.0;
};

Cycle cycle_of(const arcani::json::Value* node, const std::string& name, std::uint32_t fs, double run_s,
               const Doctor& d) {
  Cycle c;
  if (node == nullptr || node->kind() != arcani::json::Kind::Object) {
    return c;
  }
  c.present = true;
  c.swing = number(*node, "swing_hz").value_or(0.0);
  c.period = number(*node, "period_s").value_or(0.0);
  const double q = 1.0 / c.period;
  c.inc = doctored(phase_increment(q, fs), name, d);
  c.error_hz = std::fabs(played_hz(c.inc, fs) - 1.0 / c.period);
  c.tau = c.error_hz * run_s * c.period;
  return c;
}

// Every signal of a recipe at one native rate, in the order of the drift
// vectors. Empty for a recipe without a layer.
std::vector<Signal> signals(const arcani::json::Value& recipe, std::uint32_t fs, const Doctor& d = {}) {
  std::vector<Signal> out;
  const double run_s = number(recipe, "length_s").value_or(0.0);
  const auto rate_signal = [&](const std::string& prefix, const arcani::json::Value& layer) {
    const double r = number(layer, "rate_hz").value_or(0.0);
    const std::uint64_t inc = doctored(phase_increment(r, fs), prefix + " rate", d);
    const Cycle c = cycle_of(layer.find("rate_cycle"), prefix + " rate cycle", fs, run_s, d);
    const double center = std::fabs(played_hz(inc, fs) - r) * run_s;
    const double term = c.present ? c.swing * c.period * c.error_hz * run_s : 0.0;
    out.push_back({prefix + " rate", r == 0.0 ? 0.0 : (center + term) / r, inc, c.inc, c.present});
    if (c.present) {
      out.push_back({prefix + " rate cycle", c.tau, c.inc, c.inc, true});
    }
  };
  if (const arcani::json::Value* theta = recipe.find("theta_reference")) {
    const double f = number(*theta, "carrier_hz").value_or(0.0);
    const std::uint64_t inc = doctored(phase_increment(f, fs), "theta carrier", d);
    out.push_back({"theta carrier", carrier_tau(f, inc, fs, run_s), inc, 0, false});
    rate_signal("theta", *theta);
  }
  if (const arcani::json::Value* gamma = recipe.find("gamma_pac")) {
    const double f = number(*gamma, "carrier_hz").value_or(0.0);
    const std::uint64_t inc = doctored(phase_increment(f, fs), "gamma carrier", d);
    out.push_back({"gamma carrier", carrier_tau(f, inc, fs, run_s), inc, 0, false});
    rate_signal("gamma", *gamma);
  }
  if (const arcani::json::Value* b = recipe.find("binaural")) {
    const double f_l = number(*b, "carrier_left_hz").value_or(0.0);
    const double r = number(*b, "beat_rate_hz").value_or(0.0);
    const double f_c = f_l + r;  // one binary64 addition (Binaural layer, Oscillators)
    const std::uint64_t inc_l = doctored(phase_increment(f_l, fs), "binaural left carrier", d);
    const std::uint64_t inc_c =
        doctored(phase_increment(f_c, fs), "binaural right carrier at the center rate", d);
    out.push_back({"binaural left carrier", carrier_tau(f_l, inc_l, fs, run_s), inc_l, 0, false});
    out.push_back(
        {"binaural right carrier at the center rate", carrier_tau(f_c, inc_c, fs, run_s), inc_c, 0, false});
    const Cycle c = cycle_of(b->find("beat_rate_cycle"), "beat rate cycle", fs, run_s, d);
    const std::uint64_t beat_inc = inc_c - inc_l;
    const double center = std::fabs(played_hz(beat_inc, fs) - r) * run_s;
    const double term = c.present ? c.swing * c.period * c.error_hz * run_s : 0.0;
    out.push_back({"beat rate", r == 0.0 ? 0.0 : (center + term) / r, beat_inc, c.inc, c.present});
    if (c.present) {
      out.push_back({"beat rate cycle", c.tau, c.inc, c.inc, true});
    }
  }
  return out;
}

double recipe_drift(const std::vector<Signal>& s) {
  double worst = 0.0;
  for (const Signal& x : s) {
    worst = std::max(worst, x.tau);
  }
  return worst;
}

arcani::json::Value parse_or_fail(const std::string& text, const std::string& what) {
  arcani::json::ParseResult p = arcani::json::parse(text);
  INFO(what << ": " << p.error.rule << " at byte " << p.error.offset);
  REQUIRE(p.value.has_value());
  return *p.value;
}

std::vector<fsys::path> recipe_files() {
  std::vector<fsys::path> out;
  for (const auto& e : fsys::recursive_directory_iterator(fsys::path(ARCANI_RECIPES_DIR))) {
    if (e.is_regular_file() && e.path().extension() == ".json") {
      out.push_back(e.path());
    }
  }
  std::sort(out.begin(), out.end());
  return out;
}

bool compiles(const std::string& text, std::uint32_t fs) {
  const arc_compile_options o = arcani::test::api::options(ARC_MODE_MEASURE, fs);
  arc_plan* raw = nullptr;
  arc_error e;
  arcani::test::api::poison(e);
  const arc_status s = arc_compile(text.data(), text.size(), &o, &raw, &e);
  if (s == ARC_OK) {
    arc_plan_release(raw);
    return true;
  }
  return false;
}

std::string fixture_text(const char* name) { return arcani::test::api::valid(name); }

// Phase units of an error of err_hz at fs, rounded up.
std::uint64_t units_of(double err_hz, std::uint32_t fs) {
  return static_cast<std::uint64_t>(std::ceil(err_hz * 0x1p64 / static_cast<double>(fs)));
}

// The shortest fixed-notation %g text that reads back as x (the digits of
// Python repr for these values, without its ".0" on whole numbers).
std::string shortest(double x) {
  char buf[64];
  for (int p = 1; p <= 17; ++p) {
    std::snprintf(buf, sizeof buf, "%.*g", p, x);
    if (std::string(buf).find('e') == std::string::npos && std::strtod(buf, nullptr) == x) {
      return buf;
    }
  }
  return buf;
}

double fraction_value(const std::string& text) {
  const std::size_t slash = text.find('/');
  if (slash == std::string::npos) {
    return std::strtod(text.c_str(), nullptr);
  }
  return std::strtod(text.substr(0, slash).c_str(), nullptr) / std::strtod(text.substr(slash + 1).c_str(), nullptr);
}

const std::string& str(const arcani::json::Value& obj, const char* key) {
  static const std::string empty;
  const arcani::json::Value* v = obj.find(key);
  return v == nullptr ? empty : v->string();
}

}  // namespace

TEST_CASE("drift: every compile-accepted recipe is under row drift-8h at both rates", "[drift][analytic]") {
  const double bound = spec::drift_bound_seconds();
  const std::vector<std::uint32_t> rates = spec::sample_rates();
  REQUIRE(rates.size() >= 2);
  const std::vector<fsys::path> files = recipe_files();
  REQUIRE(!files.empty());
  std::vector<std::string> accepted;
  for (const fsys::path& path : files) {
    const std::string text = arcani::test::api::read_file(path.string());
    for (const std::uint32_t fs : rates) {
      if (!compiles(text, fs)) {
        continue;
      }
      const arcani::json::Value recipe = parse_or_fail(text, path.string());
      const std::vector<Signal> s = signals(recipe, fs);
      const double drift = recipe_drift(s);
      INFO(path.filename().string() << " at " << fs << " Hz: " << s.size() << " signals, drift " << drift
                                    << " s, row drift-8h " << bound << " s");
      CHECK(std::isfinite(drift));
      CHECK(drift < bound);
      accepted.push_back(path.filename().string() + "@" + std::to_string(fs));
    }
  }
  for (const std::uint32_t fs : rates) {
    for (const char* name : kLayerFixtures) {
      INFO(name << " at " << fs);
      CHECK(std::find(accepted.begin(), accepted.end(), std::string(name) + "@" + std::to_string(fs)) !=
            accepted.end());
    }
    INFO(kDriftFixture << " at " << fs);
    CHECK(std::find(accepted.begin(), accepted.end(), std::string(kDriftFixture) + "@" + std::to_string(fs)) !=
          accepted.end());
  }
  // The four starters by name (Story 6.7): one that is missing or does not compile fails, never a skip.
  for (const char* name : arcani::test::api::kStarterRecipes) {
    for (const std::uint32_t fs : rates) {
      DYNAMIC_SECTION(name << "@" << fs) {
        const std::string text = arcani::test::api::read_file(std::string(ARCANI_RECIPES_DIR) + "/" + name);
        REQUIRE(compiles(text, fs));
        const std::vector<Signal> s = signals(parse_or_fail(text, name), fs);
        REQUIRE_FALSE(s.empty());
        const double drift = recipe_drift(s);
        INFO("drift " << drift << " s, row drift-8h " << bound << " s");
        CHECK(std::isfinite(drift));
        CHECK(drift < bound);
      }
    }
  }
}

TEST_CASE("drift: increments and timing errors agree with the drift vectors", "[drift][analytic][vectors]") {
  const double bound = spec::drift_bound_seconds();
  const std::string data = arcani::test::api::read_file(std::string(ARCANI_TEST_DATA_DIR) + "/signal_spec_vectors.json");
  const arcani::json::Value vectors = parse_or_fail(data, "signal_spec_vectors.json");
  const arcani::json::Value* rows = vectors.find("drift");
  const arcani::json::Value* worst = vectors.find("drift_worst");
  REQUIRE(rows != nullptr);
  REQUIRE(worst != nullptr);
  REQUIRE(!rows->array().empty());
  std::size_t checked = 0;
  for (const arcani::json::Value& r : rows->array()) {
    const std::string fixture = str(r, "fixture");
    const auto fs = static_cast<std::uint32_t>(number(r, "fs").value_or(0.0));
    const arcani::json::Value recipe = parse_or_fail(fixture_text(fixture.c_str()), fixture);
    const std::vector<Signal> s = signals(recipe, fs);
    const std::string name = str(r, "signal");
    const auto it = std::find_if(s.begin(), s.end(), [&](const Signal& x) { return x.name == name; });
    INFO(fixture << " at " << fs << ": " << name);
    REQUIRE(it != s.end());
    CHECK(it->inc == std::strtoull(str(r, "inc").c_str(), nullptr, 10));
    if (str(r, "period_inc") == "none") {
      CHECK_FALSE(it->has_period);
    } else {
      CHECK(it->has_period);
      CHECK(it->period_inc == std::strtoull(str(r, "period_inc").c_str(), nullptr, 10));
    }
    // binary64 against the exact value: a few units in the last place of f,
    // far under one millionth of the row.
    const double exact = fraction_value(str(r, "timing_exact"));
    INFO("binary64 " << it->tau << " s, exact " << exact << " s");
    CHECK(std::fabs(it->tau - exact) < bound * 1e-6);
    ++checked;
  }
  CHECK(checked == rows->array().size());
  for (const arcani::json::Value& w : worst->array()) {
    const std::string fixture = str(w, "fixture");
    const auto fs = static_cast<std::uint32_t>(number(w, "fs").value_or(0.0));
    const arcani::json::Value recipe = parse_or_fail(fixture_text(fixture.c_str()), fixture);
    INFO(fixture << " at " << fs);
    CHECK(static_cast<double>(signals(recipe, fs).size()) == number(w, "signals").value_or(-1.0));
  }
}

TEST_CASE("drift: a 0 Hz signal has no drift", "[drift][analytic]") {
  for (const std::uint32_t fs : spec::sample_rates()) {
    INFO(fs);
    CHECK(phase_increment(0.0, fs) == 0);
    CHECK(carrier_tau(0.0, 0, fs, spec::session_length_seconds()) == 0.0);
    const arcani::json::Value recipe = parse_or_fail(fixture_text("binaural-beat-0.json"), "binaural-beat-0.json");
    const std::vector<Signal> s = signals(recipe, fs);
    const auto beat = std::find_if(s.begin(), s.end(), [](const Signal& x) { return x.name == "beat rate"; });
    REQUIRE(beat != s.end());
    CHECK(beat->inc == 0);
    CHECK(beat->tau == 0.0);
  }
}

TEST_CASE("drift: must fail, a doctored increment pushes the drift fixture over the row",
          "[drift][analytic][mustfail]") {
  const double bound = spec::drift_bound_seconds();
  const arcani::json::Value recipe = parse_or_fail(fixture_text(kDriftFixture), kDriftFixture);
  const double run_s = number(recipe, "length_s").value_or(0.0);
  REQUIRE(run_s > 0.0);
  const double carrier = number(*recipe.find("theta_reference"), "carrier_hz").value_or(0.0);
  const double period = number(*recipe.find("theta_reference")->find("rate_cycle"), "period_s").value_or(0.0);
  REQUIRE(carrier > 0.0);
  REQUIRE(period > 0.0);
  for (const std::uint32_t fs : spec::sample_rates()) {
    // The undoctored fixture passes, so each failure below is the doctoring's.
    REQUIRE(recipe_drift(signals(recipe, fs)) < bound);
    // A carrier error of twice the bound over the run.
    const Doctor carrier_fault{"theta carrier", units_of(2.0 * bound * carrier / run_s, fs)};
    const double d1 = recipe_drift(signals(recipe, fs, carrier_fault));
    INFO(fs << " Hz, theta carrier offset " << carrier_fault.offset << ": drift " << d1);
    CHECK(d1 >= bound);
    // A cycle increment error that moves the curve by twice the bound.
    const Doctor cycle_fault{"theta rate cycle", units_of(2.0 * bound / (run_s * period), fs)};
    const double d2 = recipe_drift(signals(recipe, fs, cycle_fault));
    INFO(fs << " Hz, theta rate cycle offset " << cycle_fault.offset << ": drift " << d2);
    CHECK(d2 >= bound);
  }
}

#ifdef ARC_ERROR_FIELD_BYTES

TEST_CASE("session length: exactly 8 h compiles and one sample longer is rejected", "[drift][session][validate]") {
  const double session = spec::session_length_seconds();
  const std::string fixture = fixture_text(kDriftFixture);
  const arcani::json::Value recipe = parse_or_fail(fixture, kDriftFixture);
  REQUIRE(number(recipe, "length_s").value_or(-1.0) == session);
  const std::string member = "\"length_s\": " + shortest(session) + ",";
  const std::size_t at = fixture.find(member);
  INFO(member);
  REQUIRE(at != std::string::npos);
  const std::string limit = "<= " + shortest(session) + " s (row session-length)";
  for (const std::uint32_t fs : spec::sample_rates()) {
    INFO(fs << " Hz");
    // Exactly 8 h compiles (measure mode: the fixture stores no loudness gain).
    const arcani::test::api::Compiled ok =
        arcani::test::api::compile(fixture, arcani::test::api::options(ARC_MODE_MEASURE, fs));
    INFO(arcani::test::api::describe(ok.error));
    CHECK(ok.status == ARC_OK);
    for (const std::uint32_t one : spec::sample_rates()) {
      const double longer = session + 1.0 / static_cast<double>(one);
      REQUIRE(longer > session);
      const std::string text = shortest(longer);
      std::string doctored_text = fixture;
      doctored_text.replace(at, member.size(), "\"length_s\": " + text + ",");
      const arcani::test::api::Compiled c =
          arcani::test::api::compile(doctored_text, arcani::test::api::options(ARC_MODE_MEASURE, fs));
      INFO("length_s " << text << ": " << arcani::test::api::describe(c.error));
      REQUIRE(c.status == ARC_ERR_REJECTED);
      REQUIRE(arcani::test::api::all_written(c.error));
      CHECK(std::string(c.error.parameter) == "/length_s");
      CHECK(std::string(c.error.value) == text);
      CHECK(std::string(c.error.rule) == "range.max");
      CHECK(std::string(c.error.limit) == limit);
    }
  }
}

#else

TEST_CASE("session length: exactly 8 h compiles and one sample longer is rejected", "[drift][session][validate]") {
  FAIL("not implemented: the C API (arcani/arcani.h) is missing");
}

#endif
