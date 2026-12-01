// fifa2010wc: the probe of the boot stall (D-025, milestone J3).
//
// Built into the module library and the host when WC2010_BOOT_PROBE is ON, never in a
// normal build (app/wc2010_host.cmake). A hook defines the function's own symbol, which the
// generated code declares weak, so it takes its place at link time and calls the original
// through __imp__. Nothing of what the game does changes.
//
// Counting only: a call into the host logger from a guest thread of this title has ended it
// on a read of a null guest pointer, so what the probe reports goes out when the process
// ends, from the host thread that unwinds the statics, never from a guest thread.
//
// What it writes: names, counts, and whether an argument register was zero, which D-025
// allows. Never a value the game holds, never a byte of its memory.

#include <array>
#include <atomic>

#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>
#include <rex/types.h>

namespace {

using rex::u32;
using rex::u64;

struct Counts {
  const char* name;
  std::atomic<u64> calls{0};
  std::atomic<u64> first_null{0};   // r3 == 0 at entry
  std::atomic<u64> second_null{0};  // r4 == 0 at entry

  void enter(const PPCContext& ctx) {
    calls.fetch_add(1, std::memory_order_relaxed);
    if (ctx.r3.u32 == 0) {
      first_null.fetch_add(1, std::memory_order_relaxed);
    }
    if (ctx.r4.u32 == 0) {
      second_null.fetch_add(1, std::memory_order_relaxed);
    }
  }

  void report() const {
    REXLOG_INFO("boot probe: {} entered {} times, first argument null {} times, second {}",
                name, calls.load(std::memory_order_relaxed),
                first_null.load(std::memory_order_relaxed),
                second_null.load(std::memory_order_relaxed));
  }
};

Counts counts_sub_8215BF50{"sub_8215BF50"};
Counts counts_sub_8215C360{"sub_8215C360"};
Counts counts_sub_820FB718{"sub_820FB718"};

struct Report {
  ~Report() {
    counts_sub_8215BF50.report();
    counts_sub_8215C360.report();
    counts_sub_820FB718.report();
  }
};
const Report report;

}  // namespace

// The chain the crash report names, from the faulting function up: it reads a guest address
// of four, so some pointer it is given, or loads, is null.
REX_EXTERN(__imp__sub_8215BF50);
REX_HOOK_RAW(sub_8215BF50) {
  counts_sub_8215BF50.enter(ctx);
  __imp__sub_8215BF50(ctx, base);
}

REX_EXTERN(__imp__sub_8215C360);
REX_HOOK_RAW(sub_8215C360) {
  counts_sub_8215C360.enter(ctx);
  __imp__sub_8215C360(ctx, base);
}

REX_EXTERN(__imp__sub_820FB718);
REX_HOOK_RAW(sub_820FB718) {
  counts_sub_820FB718.enter(ctx);
  __imp__sub_820FB718(ctx, base);
}
