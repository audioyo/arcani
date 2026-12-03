// The one block-render loop of the command-line renderer (Story 5.1, Epic 4
// retrospective action 3). Every pass over the engine output in
// arcani-render (the store window, the store true-peak step, the WAV pass,
// and the extra loudness window passes) and the test-only long-run tool
// (tests/longrun) calls render_blocks, so the block size, the limiter tap
// setup, and the error handling live in one place.

#ifndef ARCANI_CLI_BLOCK_RENDER_HPP
#define ARCANI_CLI_BLOCK_RENDER_HPP

#include <arcani/arcani.h>

#include <cstddef>
#include <cstdint>
#include <functional>
#include <optional>
#include <span>
#include <string>
#include <vector>

namespace arcani::cli {

// Frames per arc_render call (a member of row block-sizes; the engine output
// does not depend on it).
inline constexpr std::size_t kBlockFrames = 4096;

// The limiter input (master_gained) and limiter gain taps of one block
// (Story 4.5), kBlockFrames frames each. Both are filled with every block, so
// a pass meters the unlimited signal and counts gain reduction the same way.
struct LimiterTaps {
  std::vector<double> input = std::vector<double>(kBlockFrames * 2);
  std::vector<double> gain = std::vector<double>(kBlockFrames * 2);
  arc_taps taps{};

  LimiterTaps();
  LimiterTaps(const LimiterTaps&) = delete;
  LimiterTaps& operator=(const LimiterTaps&) = delete;
};

// One rendered block: frames [first, first + frames) of the session, the
// output (2 * frames doubles, interleaved, writable so a caller can scale
// it in place), and, when the pass has them, the limiter taps of the same
// frames.
struct Block {
  std::uint64_t first = 0;
  std::size_t frames = 0;
  std::span<double> out;
  std::span<const double> limiter_input;  // empty without limiter taps
  std::span<const double> limiter_gain;   // empty without limiter taps
};

// Called once per block, in frame order. Returning false stops the pass.
using BlockCallback = std::function<bool(const Block&)>;

enum class RenderStatus {
  ok,             // every frame rendered and every callback returned true
  seek_failed,    // arc_seek failed; error holds the engine's error
  render_failed,  // arc_render failed; error holds the engine's error
  stopped,        // a callback returned false
};

// Brackets every arc_render call of a pass, so a caller can time the engine
// alone. arcani_cli_core reads no clock (tools/check_engine_symbols.py), so
// the clock lives with the caller.
class RenderTimer {
 public:
  virtual ~RenderTimer() = default;
  virtual void before_render() = 0;
  virtual void after_render() = 0;
};

struct RenderOptions {
  // Seek to this frame before the first block; without it the pass starts
  // wherever the renderer is (frame 0 for a new renderer).
  std::optional<std::uint64_t> seek_to;
  // Request the limiter taps with every block.
  LimiterTaps* limiter = nullptr;
  // When set, called around every arc_render call.
  RenderTimer* timer = nullptr;
};

// Renders `frames` frames in blocks of kBlockFrames (the last one shorter)
// and calls on_block after each. `first` is the session frame of the first
// block, reported in Block::first; with options.seek_to it is the seek
// frame. `buffer` holds at least 2 * kBlockFrames doubles.
RenderStatus render_blocks(arc_renderer* renderer, std::uint64_t first, std::uint64_t frames,
                           std::span<double> buffer, const RenderOptions& options,
                           const BlockCallback& on_block, arc_error& error);

// The file-error text of a failed pass ("seek failed: rule=..." or "render
// failed: rule=..."); empty for ok and stopped.
std::string render_failure(RenderStatus status, const arc_error& error);

}  // namespace arcani::cli

#endif  // ARCANI_CLI_BLOCK_RENDER_HPP
