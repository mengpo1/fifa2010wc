// fifa2010wc: the probe of the boot stall (D-025, milestone J3).
//
// Built on demand only (option WC2010_BOOT_PROBE of app/wc2010_host.cmake), never in a
// normal build. A hook defines the function's own symbol, which the generated code declares
// weak, so it takes its place at link time and calls the original through __imp__. Nothing
// of what the game does changes.
//
// What it answers here: the title stops on one critical section of the module whose lock
// word reads 0, which ReXGlue reads as held, while -1 means free, and that word is already
// 0 at the first instructions of the module. Is that one section, or a whole run of them
// the game never initialises?
//
// It reads four bytes every four bytes over six hundred bytes of the module's data, at one
// fixed place, and reports three counts. No value of the game leaves the probe, and nothing
// is written (D-025).

#include <atomic>
#include <cstdint>

#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>
#include <rex/types.h>

namespace {

using rex::u32;

// The offset of lock_count in the guest structure: X_DISPATCH_HEADER of 16 bytes, then the
// count. The section the main thread stops on is at 0x839b0838.
constexpr u32 kLockOffset = 0x10;
constexpr u32 kSweepFrom = 0x839b0400;
constexpr u32 kSweepTo = 0x839b0a00;

std::atomic<bool> swept{false};
std::atomic<int> free_slots{0};   // the word reads -1: a section ready to take
std::atomic<int> held_slots{0};   // the word reads 0: a section that reads as held
std::atomic<int> other_slots{0};  // anything else: no section at that place

void Sweep(const rex::u8* base) {
  for (u32 at = kSweepFrom; at + kLockOffset + 4 <= kSweepTo; at += 4) {
    const auto word = *reinterpret_cast<const volatile std::int32_t*>(base + at + kLockOffset);
    if (word == -1) {
      free_slots.fetch_add(1, std::memory_order_relaxed);
    } else if (word == 0) {
      held_slots.fetch_add(1, std::memory_order_relaxed);
    } else {
      other_slots.fetch_add(1, std::memory_order_relaxed);
    }
  }
}

struct Report {
  ~Report() {
    REXLOG_INFO("boot probe: the data around the section, read every four bytes as a lock "
                "word: {} free (-1), {} held (0), {} neither",
                free_slots.load(std::memory_order_relaxed),
                held_slots.load(std::memory_order_relaxed),
                other_slots.load(std::memory_order_relaxed));
  }
};
const Report report;

}  // namespace

// Early in the module, on the path the main thread takes before it reaches the section.
REX_EXTERN(__imp__sub_82658150);
REX_HOOK_RAW(sub_82658150) {
  bool expected = false;
  if (swept.compare_exchange_strong(expected, true)) {
    Sweep(base);
  }
  __imp__sub_82658150(ctx, base);
}
