// The command-line renderer's one block loop, cli/block_render.hpp (Story 5.1,
// Epic 4 retrospective action 3; review 1 finding V1). Every pass of
// arcani-render and the long-run tool goes through render_blocks, and the
// render speed assertion is timed only through its RenderTimer hook, so the
// hook, the block bounds, the seek, the limiter taps, and the stop are
// checked here directly.

#include <arcani/arcani.h>

#include <catch2/catch_test_macros.hpp>

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

#include "api_helpers.hpp"

#if defined(ARCANI_HAVE_CLI_CORE) && __has_include("block_render.hpp")

#include "block_render.hpp"

namespace api = arcani::test::api;
namespace cli = arcani::cli;

namespace {

constexpr std::uint32_t kRate = 48000;

struct CountingTimer : cli::RenderTimer {
  int before = 0;
  int after = 0;
  bool open = false;
  bool nested = false;
  void before_render() override {
    nested = nested || open;
    open = true;
    ++before;
  }
  void after_render() override {
    nested = nested || !open;
    open = false;
    ++after;
  }
};

struct Seen {
  std::vector<std::uint64_t> first;
  std::vector<std::size_t> frames;
  std::vector<double> out;
  bool taps_sized = true;
};

cli::RenderStatus pass(arc_renderer* r, std::uint64_t first, std::uint64_t frames,
                       const cli::RenderOptions& options, Seen& seen, arc_error& error) {
  std::vector<double> buffer(cli::kBlockFrames * 2);
  return cli::render_blocks(
      r, first, frames, buffer, options,
      [&](const cli::Block& b) {
        seen.first.push_back(b.first);
        seen.frames.push_back(b.frames);
        seen.out.insert(seen.out.end(), b.out.begin(), b.out.end());
        const std::size_t want = options.limiter != nullptr ? b.frames * 2 : 0;
        seen.taps_sized = seen.taps_sized && b.out.size() == b.frames * 2 &&
                          b.limiter_input.size() == want && b.limiter_gain.size() == want;
        return true;
      },
      error);
}

}  // namespace

TEST_CASE("render_blocks: blocks of kBlockFrames, the timer once around each render", "[cli][block-render]") {
  const api::PlanPtr plan = api::compile_ok(api::valid(api::kBeat6), api::options(ARC_MODE_MEASURE, kRate));
  const std::uint64_t n = arc_plan_frame_count(plan.get());
  REQUIRE(n > cli::kBlockFrames);
  const api::RendererPtr r = api::renderer(plan.get());
  CountingTimer timer;
  cli::RenderOptions options;
  options.timer = &timer;
  Seen seen;
  arc_error error;
  std::memset(&error, 0, sizeof error);
  REQUIRE(pass(r.get(), 0, n, options, seen, error) == cli::RenderStatus::ok);
  const std::size_t blocks = static_cast<std::size_t>((n + cli::kBlockFrames - 1) / cli::kBlockFrames);
  CHECK(seen.first.size() == blocks);
  CHECK(timer.before == static_cast<int>(blocks));
  CHECK(timer.after == static_cast<int>(blocks));
  CHECK_FALSE(timer.nested);
  CHECK_FALSE(timer.open);
  std::uint64_t at = 0;
  for (std::size_t i = 0; i < seen.first.size(); ++i) {
    INFO("block " << i);
    CHECK(seen.first[i] == at);
    CHECK(seen.frames[i] == (i + 1 < blocks ? cli::kBlockFrames : n - at));
    at += seen.frames[i];
  }
  CHECK(at == n);
  CHECK(seen.taps_sized);
}

TEST_CASE("render_blocks: a seeked pass equals the same frames of a pass from frame 0", "[cli][block-render]") {
  const api::PlanPtr plan = api::compile_ok(api::valid(api::kBeat6), api::options(ARC_MODE_MEASURE, kRate));
  const std::uint64_t n = arc_plan_frame_count(plan.get());
  const std::uint64_t start = cli::kBlockFrames + 1000;  // off a block boundary
  const std::uint64_t frames = 2 * cli::kBlockFrames + 7;
  REQUIRE(start + frames <= n);
  arc_error error;
  std::memset(&error, 0, sizeof error);
  Seen whole;
  const api::RendererPtr a = api::renderer(plan.get());
  REQUIRE(pass(a.get(), 0, start + frames, cli::RenderOptions{}, whole, error) == cli::RenderStatus::ok);
  Seen seeked;
  cli::RenderOptions options;
  options.seek_to = start;
  const api::RendererPtr b = api::renderer(plan.get());
  REQUIRE(pass(b.get(), start, frames, options, seeked, error) == cli::RenderStatus::ok);
  REQUIRE(seeked.first.front() == start);
  const std::vector<double> want(whole.out.begin() + static_cast<std::ptrdiff_t>(2 * start), whole.out.end());
  REQUIRE(seeked.out.size() == want.size());
  CHECK(std::memcmp(seeked.out.data(), want.data(), want.size() * sizeof(double)) == 0);
  // Must fail: one frame later is a different signal.
  CHECK(std::memcmp(seeked.out.data() + 2, want.data(), (want.size() - 2) * sizeof(double)) != 0);
}

TEST_CASE("render_blocks: limiter taps come with every block when requested", "[cli][block-render]") {
  const api::PlanPtr plan = api::compile_ok(api::valid(api::kBeat6), api::options(ARC_MODE_MEASURE, kRate));
  const std::uint64_t n = arc_plan_frame_count(plan.get());
  const api::RendererPtr r = api::renderer(plan.get());
  cli::LimiterTaps taps;
  cli::RenderOptions options;
  options.limiter = &taps;
  Seen seen;
  arc_error error;
  std::memset(&error, 0, sizeof error);
  REQUIRE(pass(r.get(), 0, n, options, seen, error) == cli::RenderStatus::ok);
  CHECK(seen.taps_sized);
}

TEST_CASE("render_blocks: a callback returning false stops the pass", "[cli][block-render]") {
  const api::PlanPtr plan = api::compile_ok(api::valid(api::kBeat6), api::options(ARC_MODE_MEASURE, kRate));
  const std::uint64_t n = arc_plan_frame_count(plan.get());
  REQUIRE(n > 2 * cli::kBlockFrames);
  const api::RendererPtr r = api::renderer(plan.get());
  CountingTimer timer;
  cli::RenderOptions options;
  options.timer = &timer;
  std::vector<double> buffer(cli::kBlockFrames * 2);
  int calls = 0;
  arc_error error;
  std::memset(&error, 0, sizeof error);
  const cli::RenderStatus s = cli::render_blocks(
      r.get(), 0, n, buffer, options, [&](const cli::Block&) { return ++calls < 2; }, error);
  CHECK(s == cli::RenderStatus::stopped);
  CHECK(calls == 2);
  CHECK(timer.before == 2);
  CHECK(timer.after == 2);
  CHECK(cli::render_failure(s, error).empty());
  CHECK(cli::render_failure(cli::RenderStatus::ok, error).empty());
}

#else

TEST_CASE("render_blocks: blocks of kBlockFrames, the timer once around each render", "[cli][block-render]") {
  FAIL("not implemented: arcani_cli_core or cli/block_render.hpp is missing");
}

#endif
