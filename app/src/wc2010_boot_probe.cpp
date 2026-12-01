// fifa2010wc: the probe of the boot loop (D-025, milestone J3).
//
// After the game loads its second module, the main guest thread loops at a hundred percent
// with no kernel call, between two functions of that module (docs/reports/J2_D025_RESULT.md
// section 7). This file hooks them to learn the shape of that loop: who calls whom, how
// often, and from which address.
//
// It is built into the module library only when WC2010_BOOT_PROBE is ON, never in a normal
// build (app/wc2010_host.cmake). A hook defines the function's own symbol, which the
// generated code declares weak, so it takes its place at link time and calls the original
// through __imp__ (resources/templates/codegen/pch_h.inja of ReXGlue v0.11.0). Nothing of
// what the game does changes.
//
// What it writes: a name, a count and the address a call returns to, which D-025 allows.
// Never a value the game holds, never a byte of its memory.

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

// Counting only: a call into the host logger from a guest thread of this loop ends the title
// on a read of a null guest pointer (A/B of 2026-12-01, five runs each way), while a hook
// that only calls the original changes nothing. What this probe reports goes out when the
// process ends, from the host thread that unwinds the statics, never from the guest thread.
//
// What it answers: does the loop make progress? It keeps no value of the game, only how many
// distinct signatures of the first argument registers it has seen, capped, and whether the
// last entry differs from the first. A signature is a mix of four registers, never written
// out (D-025: counts and fixed words only).
constexpr u64 kDistinctCap = 64;

struct Trace {
  std::atomic<u64> calls{0};
  std::atomic<u64> first{0};
  std::atomic<u64> last{0};
  std::atomic<u64> distinct{0};
  std::array<std::atomic<u64>, kDistinctCap> seen{};

  void enter(u64 signature) {
    const u64 count = calls.fetch_add(1, std::memory_order_relaxed);
    last.store(signature, std::memory_order_relaxed);
    if (count == 0) {
      first.store(signature, std::memory_order_relaxed);
    }
    const u64 known = distinct.load(std::memory_order_relaxed);
    for (u64 i = 0; i < known && i < kDistinctCap; ++i) {
      if (seen[i].load(std::memory_order_relaxed) == signature) {
        return;
      }
    }
    if (known < kDistinctCap) {
      seen[known].store(signature, std::memory_order_relaxed);
      distinct.store(known + 1, std::memory_order_relaxed);
    }
  }

  void report(const char* name) const {
    const u64 count = calls.load(std::memory_order_relaxed);
    const u64 known = distinct.load(std::memory_order_relaxed);
    REXLOG_INFO("boot probe: {} entered {} times, {}{} distinct argument signatures, "
                "last {} the first", name, count, known >= kDistinctCap ? "at least " : "",
                known, first.load(std::memory_order_relaxed) ==
                       last.load(std::memory_order_relaxed) ? "equals" : "differs from");
  }
};

u64 signature(const PPCContext& ctx) {
  return ctx.r3.u64 ^ (ctx.r4.u64 << 1) ^ (ctx.r5.u64 << 2) ^ (ctx.r6.u64 << 3);
}

Trace trace_sub_82682180;
Trace trace_sub_82682230;

struct Report {
  ~Report() {
    trace_sub_82682180.report("sub_82682180");
    trace_sub_82682230.report("sub_82682230");
  }
};
const Report report;

}  // namespace

REX_EXTERN(__imp__sub_82682180);
REX_HOOK_RAW(sub_82682180) {
  trace_sub_82682180.enter(signature(ctx));
  __imp__sub_82682180(ctx, base);
}

REX_EXTERN(__imp__sub_82682230);
REX_HOOK_RAW(sub_82682230) {
  trace_sub_82682230.enter(signature(ctx));
  __imp__sub_82682230(ctx, base);
}
