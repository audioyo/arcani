#include "block_render.hpp"

#include <cstring>

namespace arcani::cli {

LimiterTaps::LimiterTaps() {
  std::memset(&taps, 0, sizeof taps);
  taps.master_gained = input.data();
  taps.limiter_gain = gain.data();
}

RenderStatus render_blocks(arc_renderer* renderer, std::uint64_t first, std::uint64_t frames,
                           std::span<double> buffer, const RenderOptions& options,
                           const BlockCallback& on_block, arc_error& error) {
  if (options.seek_to && arc_seek(renderer, *options.seek_to, &error) != ARC_OK) {
    return RenderStatus::seek_failed;
  }
  const arc_taps* taps = options.limiter != nullptr ? &options.limiter->taps : nullptr;
  for (std::uint64_t done = 0; done < frames;) {
    const std::uint64_t left = frames - done;
    const std::size_t n = left < kBlockFrames ? static_cast<std::size_t>(left) : kBlockFrames;
    if (options.timer != nullptr) {
      options.timer->before_render();
    }
    const arc_status s = arc_render(renderer, buffer.data(), n, taps, &error);
    if (options.timer != nullptr) {
      options.timer->after_render();
    }
    if (s != ARC_OK) {
      return RenderStatus::render_failed;
    }
    Block block;
    block.first = first + done;
    block.frames = n;
    block.out = buffer.first(n * 2);
    if (options.limiter != nullptr) {
      block.limiter_input = std::span<const double>(options.limiter->input.data(), n * 2);
      block.limiter_gain = std::span<const double>(options.limiter->gain.data(), n * 2);
    }
    if (!on_block(block)) {
      return RenderStatus::stopped;
    }
    done += n;
  }
  return RenderStatus::ok;
}

std::string render_failure(RenderStatus status, const arc_error& error) {
  switch (status) {
    case RenderStatus::seek_failed:
      return std::string("seek failed: rule=") + error.rule;
    case RenderStatus::render_failed:
      return std::string("render failed: rule=") + error.rule;
    case RenderStatus::ok:
    case RenderStatus::stopped:
      break;
  }
  return std::string();
}

}  // namespace arcani::cli
