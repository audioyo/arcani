// Streaming finite check of the test-only tools (Story 5.2; docs/signal-spec.md,
// Render scans, Finite check). Header only, public C API header only. Used by
// arcani-tapdump (--stream) and arcani-longrun (--finite-check); never by
// engine/ or the command-line renderer.
//
// The tools request every tap with every render call (TapBuffers), then
// check the output and the eleven taps for NaN and infinity (first_invalid).
// The first invalid sample is the one at the lowest frame; within a frame the
// streams go in kStreamNames order (the output first), left before right.
// A test-only doctor (Doctor) sets one left-channel sample of one stream to a
// quiet NaN before the check, so a test can prove the check fails.

#ifndef ARCANI_TESTS_SCAN_FINITE_HPP
#define ARCANI_TESTS_SCAN_FINITE_HPP

#include <arcani/arcani.h>

#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <optional>
#include <string>
#include <vector>

namespace arcani::scan {

// The output and the eleven taps, in check order. "out" is the render output;
// the rest are the tap names of the tap dump files.
inline constexpr std::size_t kStreamCount = 12;
inline constexpr const char* kStreamNames[kStreamCount] = {
    "out",          "theta",    "gamma",           "bus",           "join",          "master",
    "theta_gained", "gamma_gained", "binaural", "binaural_gained", "master_gained", "limiter_gain"};

// The index of a stream name in kStreamNames, or nullopt.
inline std::optional<std::size_t> stream_index(const char* name) {
  for (std::size_t i = 0; i < kStreamCount; ++i) {
    if (std::strcmp(name, kStreamNames[i]) == 0) {
      return i;
    }
  }
  return std::nullopt;
}

// Buffers for the eleven taps, `frames` frames each (2 * frames doubles,
// interleaved), and an arc_taps that points every tap at them.
class TapBuffers {
 public:
  explicit TapBuffers(std::size_t frames) : frames_(frames) {
    for (std::vector<double>& b : buffers_) {
      b.assign(2 * frames, 0.0);
    }
    attach(taps_);
  }
  TapBuffers(const TapBuffers&) = delete;
  TapBuffers& operator=(const TapBuffers&) = delete;

  // Points every tap of `taps` at these buffers.
  void attach(arc_taps& taps) {
    taps.theta_reference = buffers_[0].data();
    taps.gamma_pac = buffers_[1].data();
    taps.stereo_bus = buffers_[2].data();
    taps.binaural_join = buffers_[3].data();
    taps.master = buffers_[4].data();
    taps.theta_reference_gained = buffers_[5].data();
    taps.gamma_pac_gained = buffers_[6].data();
    taps.binaural = buffers_[7].data();
    taps.binaural_gained = buffers_[8].data();
    taps.master_gained = buffers_[9].data();
    taps.limiter_gain = buffers_[10].data();
  }

  const arc_taps* taps() const { return &taps_; }
  std::size_t frames() const { return frames_; }
  // Tap `stream` (1 to 11 in kStreamNames order).
  double* tap(std::size_t stream) { return buffers_[stream - 1].data(); }
  const double* tap(std::size_t stream) const { return buffers_[stream - 1].data(); }

 private:
  std::size_t frames_;
  std::vector<double> buffers_[kStreamCount - 1];
  arc_taps taps_{};
};

// One invalid sample: its stream (index into kStreamNames), session frame,
// channel (0 left, 1 right), and value.
struct Invalid {
  std::size_t stream = 0;
  std::uint64_t frame = 0;
  int channel = 0;
  double value = 0.0;
};

// The first invalid sample of frames [first, first + n): `out` holds the
// output (2 * n doubles), `taps` the eleven taps of the same frames.
inline std::optional<Invalid> first_invalid(std::uint64_t first, std::size_t n, const double* out,
                                            const TapBuffers& taps) {
  // Fast pass: most blocks are clean, so scan each stream once and keep the
  // lowest sample index; only then order by frame, stream, and channel.
  std::size_t best_index = 2 * n;
  std::size_t best_stream = 0;
  for (std::size_t s = 0; s < kStreamCount; ++s) {
    const double* p = s == 0 ? out : taps.tap(s);
    const std::size_t limit = best_index < 2 * n ? (best_index / 2) * 2 + 2 : 2 * n;
    for (std::size_t i = 0; i < limit; ++i) {
      if (!std::isfinite(p[i])) {
        // Same frame as the best so far: an earlier stream wins (s > best_stream
        // only replaces it at a lower frame, or the same frame with a lower
        // channel inside the same stream, which the scan order gives already).
        if (i / 2 < best_index / 2 || best_index == 2 * n) {
          best_index = i;
          best_stream = s;
        }
        break;
      }
    }
  }
  if (best_index == 2 * n) {
    return std::nullopt;
  }
  const double* p = best_stream == 0 ? out : taps.tap(best_stream);
  Invalid bad;
  bad.stream = best_stream;
  bad.frame = first + best_index / 2;
  bad.channel = static_cast<int>(best_index % 2);
  bad.value = p[best_index];
  return bad;
}

// "stream=NAME frame=F channel=left|right value=nan|inf|-inf"
inline std::string describe(const Invalid& bad) {
  const char* value = std::isnan(bad.value) ? "nan" : (bad.value > 0 ? "inf" : "-inf");
  char line[256];
  std::snprintf(line, sizeof line, "stream=%s frame=%llu channel=%s value=%s", kStreamNames[bad.stream],
                static_cast<unsigned long long>(bad.frame), bad.channel == 0 ? "left" : "right", value);
  return line;
}

// The test-only doctor: one stream and one session frame, set to a quiet NaN
// in the left channel before the check.
struct Doctor {
  bool active = false;
  std::size_t stream = 0;
  std::uint64_t frame = 0;

  // Parses STREAM FRAME (decimal digits); false on an unknown stream or a bad frame.
  bool parse(const char* stream_name, const char* frame_text) {
    const std::optional<std::size_t> s = stream_index(stream_name);
    if (!s || frame_text == nullptr || *frame_text == '\0') {
      return false;
    }
    std::uint64_t v = 0;
    for (const char* p = frame_text; *p != '\0'; ++p) {
      if (*p < '0' || *p > '9') {
        return false;
      }
      const std::uint64_t d = static_cast<std::uint64_t>(*p - '0');
      if (v > (UINT64_MAX - d) / 10) {
        return false;
      }
      v = v * 10 + d;
    }
    active = true;
    stream = *s;
    frame = v;
    return true;
  }

  // Applies the doctor to frames [first, first + n) when its frame is there.
  void apply(std::uint64_t first, std::size_t n, double* out, TapBuffers& taps) const {
    if (!active || frame < first || frame - first >= n) {
      return;
    }
    double* p = stream == 0 ? out : taps.tap(stream);
    p[2 * static_cast<std::size_t>(frame - first)] = std::numeric_limits<double>::quiet_NaN();
  }
};

}  // namespace arcani::scan

#endif  // ARCANI_TESTS_SCAN_FINITE_HPP
