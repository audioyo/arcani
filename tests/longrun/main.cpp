// arcani-longrun: renders a frame range of a recipe, streaming, and hashes it
// segment by segment (Story 5.1; docs/signal-spec.md, Drift, Measured
// drift). Test only: not part of engine/ and not shipped. Nothing is written
// but the optional manifest, so an 8 h render never reaches the disk.
//
//   arcani-longrun RECIPE --rate 44100|48000 --start-s S --end-s E
//                  [--segment-s G] [--no-seek] [--platform NAME] [--job NAME]
//                  [--manifest FILE] [--finite-check] [--pipe-out]
//                  [--doctor-nonfinite STREAM FRAME]
//
// Compiles RECIPE in measure mode at the rate through the public C API. The
// range is frames [start, end), start = seconds_to_samples(S, fs) and end =
// seconds_to_samples(E, fs), with start < end <= N (the frame count). The
// segment length is seconds_to_samples(G, fs) frames (G 3600 by default);
// segment k covers [k * G, (k + 1) * G), cut to the range, and start must be
// a multiple of it. Without --no-seek the renderer seeks to start (arc_seek)
// first; with it, start must be 0 and the render steps from frame 0 with no
// seek, the continuous render the shards are compared with. Rendering goes
// through the command-line renderer's one block loop (cli/block_render.hpp).
//
// Prints, for each segment and then for the whole range,
//   segment INDEX START FRAMES F64_SHA256 PCM24_SHA256
//   range START FRAMES F64_SHA256 PCM24_SHA256
// where F64 is the binary64 output, interleaved, each sample as its 8-byte
// little-endian IEEE 754 pattern, and PCM24 is the same samples by the
// signal spec's 24-bit rounding, 3 bytes little-endian each (the WAV data
// without a header). Then
//   arcani-longrun: rate R frames N seconds T times_real_time X seek yes|no
// With --manifest it also writes those values as JSON (tools/hash_compare.py
// --longrun reads them).
//
// Story 5.2 (docs/signal-spec.md, Render scans; tests/scan/finite.hpp):
//
// --finite-check: requests every tap with every block and checks the output
//   and the eleven taps for NaN and infinity. The first invalid sample
//   (lowest frame; then out, theta, gamma, bus, join, master, theta_gained,
//   gamma_gained, binaural, binaural_gained, master_gained, limiter_gain;
//   left before right) stops the render with the stderr line
//   "invalid sample: stream=NAME frame=F channel=left|right
//   value=nan|inf|-inf", exit 4, and no manifest. The hashes do not change.
// --pipe-out: writes the binary64 output to stdout (little-endian,
//   interleaved, frame order) for a stream scanner (tools/scan_stream.py);
//   every text line above then goes to stderr instead.
// --doctor-nonfinite STREAM FRAME (test only, needs --finite-check): sets
//   the left-channel sample of STREAM (out or a tap name above) at session
//   frame FRAME to a quiet NaN before the check.
//
// Exit codes: 0 rendered; 1 the engine rejected the recipe; 2 usage; 3 file
// or internal error; 4 an invalid sample (--finite-check).

#include <arcani/arcani.h>

#include "block_render.hpp"
#include "preview.hpp"
#include "report.hpp"
#include "scan/finite.hpp"
#include "sha256_stream.hpp"
#include "wav.hpp"

#include <bit>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <optional>
#include <span>
#include <string>
#include <system_error>
#include <thread>
#include <utility>
#include <vector>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

namespace {

namespace cli = arcani::cli;

constexpr int kExitOk = 0;
constexpr int kExitRejected = 1;
constexpr int kExitUsage = 2;
constexpr int kExitFile = 3;
constexpr int kExitInvalid = 4;

const char* const kUsage =
    "usage: arcani-longrun RECIPE --rate 44100|48000 --start-s S --end-s E [--segment-s G] [--no-seek]\n"
    "                      [--platform NAME] [--job NAME] [--manifest FILE] [--finite-check] [--pipe-out]\n"
    "                      [--doctor-nonfinite STREAM FRAME]\n";

int usage(const char* why) {
  if (why != nullptr) {
    std::fprintf(stderr, "arcani-longrun: %s\n", why);
  }
  std::fputs(kUsage, stderr);
  return kExitUsage;
}

struct Args {
  std::string recipe;
  std::uint32_t rate = 0;
  std::optional<double> start_s;
  std::optional<double> end_s;
  double segment_s = 3600.0;
  bool seek = true;
  std::string platform;
  std::string job;
  std::string manifest;
  bool finite_check = false;    // Story 5.2
  bool pipe_out = false;        // Story 5.2
  arcani::scan::Doctor doctor;  // Story 5.2, test only
};

std::optional<double> parse_seconds(const std::string& text) {
  if (text.empty()) {
    return std::nullopt;
  }
  char* end = nullptr;
  const double v = std::strtod(text.c_str(), &end);
  if (end != text.c_str() + text.size() || !(v >= 0.0) || v > 1e9) {
    return std::nullopt;
  }
  return v;
}

std::optional<Args> parse_args(int argc, char** argv) {
  if (argc < 2 || argv[1][0] == '-') {
    return std::nullopt;
  }
  Args a;
  a.recipe = argv[1];
  bool have_segment = false;
  for (int i = 2; i < argc; ++i) {
    const std::string flag = argv[i];
    if (flag == "--no-seek") {
      if (!a.seek) {
        return std::nullopt;
      }
      a.seek = false;
      continue;
    }
    if (flag == "--finite-check" || flag == "--pipe-out") {
      bool& on = flag == "--finite-check" ? a.finite_check : a.pipe_out;
      if (on) {
        return std::nullopt;
      }
      on = true;
      continue;
    }
    if (flag == "--doctor-nonfinite") {
      if (a.doctor.active || i + 2 >= argc || !a.doctor.parse(argv[i + 1], argv[i + 2])) {
        return std::nullopt;
      }
      i += 2;
      continue;
    }
    if (i + 1 >= argc) {
      return std::nullopt;
    }
    const std::string value = argv[++i];
    if (flag == "--rate" && a.rate == 0) {
      if (value == "44100") {
        a.rate = 44100;
      } else if (value == "48000") {
        a.rate = 48000;
      } else {
        return std::nullopt;
      }
    } else if (flag == "--start-s" && !a.start_s) {
      a.start_s = parse_seconds(value);
      if (!a.start_s) {
        return std::nullopt;
      }
    } else if (flag == "--end-s" && !a.end_s) {
      a.end_s = parse_seconds(value);
      if (!a.end_s) {
        return std::nullopt;
      }
    } else if (flag == "--segment-s" && !have_segment) {
      have_segment = true;
      const std::optional<double> g = parse_seconds(value);
      if (!g || !(*g > 0.0)) {
        return std::nullopt;
      }
      a.segment_s = *g;
    } else if (flag == "--platform" && a.platform.empty() && !value.empty()) {
      a.platform = value;
    } else if (flag == "--job" && a.job.empty() && !value.empty()) {
      a.job = value;
    } else if (flag == "--manifest" && a.manifest.empty() && !value.empty()) {
      a.manifest = value;
    } else {
      return std::nullopt;
    }
  }
  if (a.rate == 0 || !a.start_s || !a.end_s) {
    return std::nullopt;
  }
  if (a.doctor.active && !a.finite_check) {
    return std::nullopt;
  }
  return a;
}

std::optional<std::string> read_file(const std::string& path) {
  std::FILE* f = std::fopen(path.c_str(), "rb");
  if (f == nullptr) {
    return std::nullopt;
  }
  std::string text;
  char buffer[65536];
  std::size_t n = 0;
  while ((n = std::fread(buffer, 1, sizeof buffer, f)) > 0) {
    text.append(buffer, n);
  }
  const bool ok = std::ferror(f) == 0;
  std::fclose(f);
  if (!ok) {
    return std::nullopt;
  }
  return text;
}

struct Digest {
  std::uint64_t index = 0;
  std::uint64_t start = 0;
  std::uint64_t frames = 0;
  std::string f64;
  std::string pcm24;
};

// One hash kind (F64 or PCM24) over the range: the running segment hash, the
// whole-range hash, and the closed segment digests. Each kind runs on its own
// thread, so hashing keeps up with the engine.
class Stream {
 public:
  enum class Kind { f64, pcm24 };
  Stream(Kind kind, std::uint64_t start, std::uint64_t segment) : kind_(kind), segment_(segment), at_(start) {}

  // Frames [first, first + samples.size() / 2), the next frames of the range.
  void add(std::uint64_t first, std::span<const double> samples) {
    std::uint64_t at = first;
    const std::uint64_t end = first + samples.size() / 2;
    while (at < end) {
      const std::uint64_t boundary = (at_ / segment_ + 1) * segment_;
      const std::uint64_t upto = boundary < end ? boundary : end;
      const std::span<const double> part =
          samples.subspan(static_cast<std::size_t>(2 * (at - first)), static_cast<std::size_t>(2 * (upto - at)));
      feed(part);
      at_ = upto;
      at = upto;
      if (at_ == boundary) {
        close();
      }
    }
  }

  // Closes a partly filled last segment and returns every segment hash and
  // the whole-range hash.
  void finish() {
    if (at_ > seg_start_) {
      close();
    }
    whole_hex_ = whole_.hex();
  }

  const std::vector<std::pair<std::uint64_t, std::string>>& segments() const { return segments_; }
  const std::string& whole() const { return whole_hex_; }

 private:
  void feed(std::span<const double> part) {
    if (kind_ == Kind::f64) {
      if constexpr (std::endian::native == std::endian::little) {
        const auto* bytes = reinterpret_cast<const std::uint8_t*>(part.data());
        seg_.update(bytes, part.size() * sizeof(double));
        whole_.update(bytes, part.size() * sizeof(double));
        return;
      } else {
        scratch_.clear();
        for (double s : part) {
          std::uint64_t bits = 0;
          std::memcpy(&bits, &s, sizeof bits);
          for (int b = 0; b < 8; ++b) {
            scratch_.push_back(static_cast<std::uint8_t>(bits >> (8 * b)));
          }
        }
      }
    } else {
      scratch_.clear();
      cli::append_samples(scratch_, part);
    }
    seg_.update(scratch_.data(), scratch_.size());
    whole_.update(scratch_.data(), scratch_.size());
  }

  void close() {
    segments_.emplace_back(seg_start_, seg_.hex());
    seg_start_ = at_;
  }

  Kind kind_;
  std::uint64_t segment_;
  std::uint64_t at_;
  std::uint64_t seg_start_ = at_;
  arcani::longrun::Sha256 seg_;
  arcani::longrun::Sha256 whole_;
  std::string whole_hex_;
  std::vector<std::uint8_t> scratch_;
  std::vector<std::pair<std::uint64_t, std::string>> segments_;
};

// Writes samples to f as little-endian binary64 (Story 5.2, --pipe-out).
bool write_f64(std::FILE* f, std::span<const double> samples) {
  if constexpr (std::endian::native == std::endian::little) {
    return std::fwrite(samples.data(), sizeof(double), samples.size(), f) == samples.size();
  } else {
    std::vector<std::uint8_t> bytes;
    bytes.reserve(samples.size() * 8);
    for (double s : samples) {
      std::uint64_t bits = 0;
      std::memcpy(&bits, &s, sizeof bits);
      for (int b = 0; b < 8; ++b) {
        bytes.push_back(static_cast<std::uint8_t>(bits >> (8 * b)));
      }
    }
    return std::fwrite(bytes.data(), 1, bytes.size(), f) == bytes.size();
  }
}

std::string json_string(const std::string& s) {
  std::string out = "\"";
  for (char c : s) {
    if (c == '"' || c == '\\') {
      out.push_back('\\');
      out.push_back(c);
    } else if (static_cast<unsigned char>(c) < 0x20) {
      char buf[8];
      std::snprintf(buf, sizeof buf, "\\u%04x", static_cast<unsigned>(static_cast<unsigned char>(c)));
      out += buf;
    } else {
      out.push_back(c);
    }
  }
  out.push_back('"');
  return out;
}

std::string digest_json(const Digest& d, bool with_index) {
  std::string out = "{";
  if (with_index) {
    out += "\"index\": " + std::to_string(d.index) + ", ";
  }
  out += "\"start_frame\": " + std::to_string(d.start) + ", \"frames\": " + std::to_string(d.frames) +
         ", \"f64_sha256\": \"" + d.f64 + "\", \"pcm24_sha256\": \"" + d.pcm24 + "\"}";
  return out;
}

int run(const Args& args) {
  const std::optional<std::string> text = read_file(args.recipe);
  if (!text) {
    std::fprintf(stderr, "error: cannot read recipe %s\n", args.recipe.c_str());
    return kExitFile;
  }
  arc_compile_options options;
  std::memset(&options, 0, sizeof options);
  options.mode = ARC_MODE_MEASURE;
  options.sample_rate = args.rate;
  options.mute_binaural_ear = ARC_MUTE_NONE;
  arc_error error;
  std::memset(&error, 0, sizeof error);
  arc_plan* plan = nullptr;
  const arc_status status = arc_compile(text->data(), text->size(), &options, &plan, &error);
  if (status == ARC_ERR_REJECTED) {
    std::fprintf(stderr, "rejected: parameter=%s value=%s rule=%s limit=%s\n", error.parameter, error.value,
                 error.rule, error.limit);
    return kExitRejected;
  }
  if (status != ARC_OK) {
    std::fprintf(stderr, "error: compile failed: rule=%s\n", error.rule);
    return kExitFile;
  }
  struct PlanGuard {
    arc_plan* p;
    ~PlanGuard() { arc_plan_release(p); }
  } plan_guard{plan};

  const std::uint64_t total = arc_plan_frame_count(plan);
  const std::uint64_t start = cli::seconds_to_samples(*args.start_s, args.rate);
  const std::uint64_t end = cli::seconds_to_samples(*args.end_s, args.rate);
  const std::uint64_t segment = cli::seconds_to_samples(args.segment_s, args.rate);
  if (!(start < end) || end > total) {
    return usage("the range must satisfy start < end <= the session's frame count");
  }
  if (segment == 0 || start % segment != 0) {
    return usage("the range must start on a segment boundary");
  }
  if (!args.seek && start != 0) {
    return usage("--no-seek renders from frame 0 only");
  }

  arc_renderer* renderer = nullptr;
  if (arc_renderer_create(plan, &renderer, &error) != ARC_OK) {
    std::fprintf(stderr, "error: renderer creation failed: rule=%s\n", error.rule);
    return kExitFile;
  }
  struct RendererGuard {
    arc_renderer* r;
    ~RendererGuard() { arc_renderer_destroy(r); }
  } renderer_guard{renderer};

  // Double-buffered: the engine fills one chunk while two threads hash the
  // other (one per hash kind). The bytes hashed do not depend on the chunk
  // size or the threads.
  constexpr std::size_t kChunkFrames = cli::kBlockFrames * 64;
  Stream f64(Stream::Kind::f64, start, segment);
  Stream pcm24(Stream::Kind::pcm24, start, segment);
  std::vector<double> chunks[2] = {std::vector<double>(kChunkFrames * 2), std::vector<double>(kChunkFrames * 2)};
  int filling = 0;
  std::size_t filled = 0;          // frames in chunks[filling]
  std::uint64_t chunk_first = start;
  std::thread workers[2];
  const auto join = [&]() {
    for (std::thread& w : workers) {
      if (w.joinable()) {
        w.join();
      }
    }
  };
  const auto hand_off = [&]() {
    join();
    const std::span<const double> chunk(chunks[filling].data(), filled * 2);
    const std::uint64_t first = chunk_first;
    workers[0] = std::thread([&f64, first, chunk]() { f64.add(first, chunk); });
    workers[1] = std::thread([&pcm24, first, chunk]() { pcm24.add(first, chunk); });
    chunk_first += filled;
    filling = 1 - filling;
    filled = 0;
  };

  std::vector<double> buffer(cli::kBlockFrames * 2);
  cli::RenderOptions pass;
  if (args.seek) {
    pass.seek_to = start;
  }
  // Story 5.2: with --finite-check every tap rides on the limiter tap set of
  // the one block loop (its arc_taps points at all eleven buffers here, so
  // Block::limiter_input and limiter_gain are not read).
  cli::LimiterTaps all_taps;
  arcani::scan::TapBuffers tap_buffers(cli::kBlockFrames);
  if (args.finite_check) {
    tap_buffers.attach(all_taps.taps);
    pass.limiter = &all_taps;
  }
  std::optional<arcani::scan::Invalid> invalid;
  bool pipe_failed = false;
  std::FILE* text_out = args.pipe_out ? stderr : stdout;
  if (args.pipe_out) {
#ifdef _WIN32
    if (_setmode(_fileno(stdout), _O_BINARY) == -1) {
      std::fprintf(stderr, "error: cannot set stdout to binary mode\n");
      return kExitFile;
    }
#endif
  }
  const auto t0 = std::chrono::steady_clock::now();
  const cli::RenderStatus rendered = cli::render_blocks(
      renderer, start, end - start, buffer, pass,
      [&](const cli::Block& block) {
        if (args.finite_check) {
          args.doctor.apply(block.first, block.frames, block.out.data(), tap_buffers);
          invalid = arcani::scan::first_invalid(block.first, block.frames, block.out.data(), tap_buffers);
          if (invalid) {
            return false;
          }
        }
        if (args.pipe_out && !write_f64(stdout, block.out)) {
          pipe_failed = true;
          return false;
        }
        std::memcpy(chunks[filling].data() + 2 * filled, block.out.data(), block.out.size() * sizeof(double));
        filled += block.frames;
        if (filled == kChunkFrames) {
          hand_off();
        }
        return true;
      },
      error);
  if (rendered == cli::RenderStatus::ok && filled > 0) {
    hand_off();
  }
  join();
  const double seconds = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
  if (args.pipe_out && std::fflush(stdout) != 0) {
    pipe_failed = true;
  }
  if (invalid) {
    std::fprintf(stderr, "invalid sample: %s\n", arcani::scan::describe(*invalid).c_str());
    return kExitInvalid;
  }
  if (pipe_failed) {
    std::fprintf(stderr, "error: cannot write the output to stdout\n");
    return kExitFile;
  }
  if (rendered != cli::RenderStatus::ok) {
    std::fprintf(stderr, "error: %s\n", cli::render_failure(rendered, error).c_str());
    return kExitFile;
  }
  f64.finish();
  pcm24.finish();
  std::vector<Digest> segments;
  for (std::size_t i = 0; i < f64.segments().size(); ++i) {
    Digest d;
    d.start = f64.segments()[i].first;
    d.index = d.start / segment;
    const std::uint64_t next = i + 1 < f64.segments().size() ? f64.segments()[i + 1].first : end;
    d.frames = next - d.start;
    d.f64 = f64.segments()[i].second;
    d.pcm24 = pcm24.segments()[i].second;
    segments.push_back(d);
  }
  Digest range;
  range.start = start;
  range.frames = end - start;
  range.f64 = f64.whole();
  range.pcm24 = pcm24.whole();

  for (const Digest& d : segments) {
    std::fprintf(text_out, "segment %llu %llu %llu %s %s\n", static_cast<unsigned long long>(d.index),
                static_cast<unsigned long long>(d.start), static_cast<unsigned long long>(d.frames), d.f64.c_str(),
                d.pcm24.c_str());
  }
  std::fprintf(text_out, "range %llu %llu %s %s\n", static_cast<unsigned long long>(range.start),
              static_cast<unsigned long long>(range.frames), range.f64.c_str(), range.pcm24.c_str());
  const double audio_s = static_cast<double>(range.frames) / static_cast<double>(args.rate);
  const double speed = seconds > 0.0 ? audio_s / seconds : 0.0;
  std::fprintf(text_out, "arcani-longrun: rate %u frames %llu seconds %s times_real_time %s seek %s\n", args.rate,
              static_cast<unsigned long long>(range.frames), cli::json_number(seconds).c_str(),
              cli::json_number(speed).c_str(), args.seek ? "yes" : "no");

  if (!args.manifest.empty()) {
    std::string json = "{\n";
    json += "  \"tool\": \"arcani-longrun\",\n";
    json += "  \"platform\": " + json_string(args.platform) + ",\n";
    json += "  \"job\": " + json_string(args.job) + ",\n";
    json += "  \"recipe\": " + json_string(std::filesystem::path(args.recipe).filename().string()) + ",\n";
    json += "  \"recipe_hash\": " + json_string(arc_plan_recipe_hash(plan)) + ",\n";
    json += "  \"engine_version\": " + json_string(arc_engine_version()) + ",\n";
    json += "  \"rate\": " + std::to_string(args.rate) + ",\n";
    json += std::string("  \"seek\": ") + (args.seek ? "true" : "false") + ",\n";
    json += "  \"start_frame\": " + std::to_string(start) + ",\n";
    json += "  \"end_frame\": " + std::to_string(end) + ",\n";
    json += "  \"segment_frames\": " + std::to_string(segment) + ",\n";
    json += "  \"segments\": [\n";
    for (std::size_t i = 0; i < segments.size(); ++i) {
      json += "    " + digest_json(segments[i], true) + (i + 1 < segments.size() ? ",\n" : "\n");
    }
    json += "  ],\n";
    json += "  \"range\": " + digest_json(range, false) + ",\n";
    json += "  \"seconds\": " + cli::json_number(seconds) + ",\n";
    json += "  \"times_real_time\": " + cli::json_number(speed) + "\n";
    json += "}\n";
    std::FILE* f = std::fopen(args.manifest.c_str(), "wb");
    if (f == nullptr) {
      std::fprintf(stderr, "error: cannot write %s\n", args.manifest.c_str());
      return kExitFile;
    }
    const bool wrote = std::fwrite(json.data(), 1, json.size(), f) == json.size();
    const bool closed = std::fclose(f) == 0;
    if (!wrote || !closed) {
      std::remove(args.manifest.c_str());
      std::fprintf(stderr, "error: cannot write %s\n", args.manifest.c_str());
      return kExitFile;
    }
  }
  return kExitOk;
}

}  // namespace

int main(int argc, char** argv) {
  const std::optional<Args> args = parse_args(argc, argv);
  if (!args) {
    return usage(nullptr);
  }
  try {
    return run(*args);
  } catch (const std::exception& e) {
    std::fprintf(stderr, "error: %s\n", e.what());
    return kExitFile;
  }
}
