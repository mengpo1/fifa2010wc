// fifa2010wc: the probe of the boot stall (D-025, milestone J3).
//
// Built on demand only (option WC2010_BOOT_PROBE of app/wc2010_host.cmake), never in a
// normal build. A hook defines the function's own symbol, which the generated code declares
// weak, so it takes its place at link time and calls the original through __imp__. Nothing
// of what the game does changes.
//
// What it answers here: the title stops on one critical section of the module whose lock
// word reads 0, which ReXGlue reads as held, while -1 means free. Two other sections the
// game never initialises through the kernel read -1, so the image carries that value for a
// section initialised in its data. Is this one 0 from the start, or written to 0 later?
//
// A host thread samples that one word and keeps when it changes. It reads four bytes of
// guest memory at one fixed address, the same word the kernel traces on every enter, and
// reports only the values that word took and how long each lasted: no other memory of the
// game is read, and nothing is written (D-025).

#include <atomic>
#include <chrono>
#include <cstdint>
#include <thread>
#include <vector>

#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>
#include <rex/types.h>

namespace {

using rex::u32;
using rex::u64;

// The section the main thread stops on, and the offset of lock_count in the guest structure
// (X_DISPATCH_HEADER of 16 bytes, then the count).
constexpr u32 kSection = 0x839b0838;
constexpr u32 kLockOffset = 0x10;
constexpr int kPeriodMs = 2;

std::atomic<bool> watching{false};
std::atomic<u64> samples{0};
std::vector<std::pair<std::int32_t, u64>> changes;  // value, sample index
std::atomic<bool> stop_watch{false};
std::thread watcher;

void Watch(const volatile std::int32_t* word) {
  std::int32_t last = *word + 1;
  while (!stop_watch.load(std::memory_order_relaxed)) {
    const std::int32_t value = *word;
    const u64 index = samples.fetch_add(1, std::memory_order_relaxed);
    if (value != last && changes.size() < 64) {
      changes.emplace_back(value, index);
      last = value;
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(kPeriodMs));
  }
}

struct Report {
  ~Report() {
    stop_watch.store(true, std::memory_order_relaxed);
    if (watcher.joinable()) {
      watcher.join();
    }
    REXLOG_INFO("boot probe: the lock word of one section, {} samples, {} changes",
                samples.load(std::memory_order_relaxed), changes.size());
    for (const auto& [value, index] : changes) {
      REXLOG_INFO("boot probe:   became {} at sample {}", value, index);
    }
  }
};
const Report report;

void StartWatching(rex::u8* base) {
  bool expected = false;
  if (watching.compare_exchange_strong(expected, true)) {
    const auto* word =
        reinterpret_cast<const volatile std::int32_t*>(base + kSection + kLockOffset);
    watcher = std::thread(Watch, word);
  }
}

}  // namespace

// In the entrypoint, before the game loads its second module: the word is then watched from
// before that module exists, which says whether its image carries a value at all.
REX_EXTERN(__imp__sub_82050110);
REX_HOOK_RAW(sub_82050110) {
  StartWatching(base);
  __imp__sub_82050110(ctx, base);
}
