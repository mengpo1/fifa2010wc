// fifa2010wc: the probe of the boot stall (D-025, milestone J3).
//
// Built on demand only (option WC2010_BOOT_PROBE of app/wc2010_host.cmake), never in a
// normal build. A hook defines the function's own symbol, which the generated code declares
// weak, so it takes its place at link time and calls the original through __imp__. Nothing
// of what the game does changes.
//
// What it answers here: the title stops on the critical section at 0x839b0838, which no
// initialiser of the kernel ever touches, while a loop initialises fourteen others of one
// array through sub_828435F8. Six functions of the module carry that address; three of them
// sit together, and one is on the stack where the title stops. Which of them run, and does
// the initialiser ever see that section?
//
// Counts and addresses only, reported when the process ends, from the host thread that
// unwinds the statics: nothing is written and no value of the game leaves the probe (D-025).

#include <atomic>
#include <format>
#include <string>

#include <rex/logging/log_category.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>
#include <rex/types.h>

namespace {

using rex::u32;
using rex::u64;

constexpr u32 kSection = 0x839b0838;

constexpr int kCallers = 8;

struct Counts {
  const char* name;
  std::atomic<u64> calls{0};
  std::atomic<u64> on_section{0};  // called with that section as first argument
  std::atomic<u32> callers[kCallers]{};  // the distinct return addresses seen, capped

  void enter(const PPCContext& ctx) {
    calls.fetch_add(1, std::memory_order_relaxed);
    if (ctx.r3.u32 == kSection) {
      on_section.fetch_add(1, std::memory_order_relaxed);
    }
    const auto from = static_cast<u32>(ctx.lr);
    for (int i = 0; i < kCallers; ++i) {
      u32 empty = 0;
      const u32 seen = callers[i].load(std::memory_order_relaxed);
      if (seen == from) {
        return;
      }
      if (seen == 0 && callers[i].compare_exchange_strong(empty, from)) {
        return;
      }
    }
  }

  std::string where() const {
    std::string out;
    for (int i = 0; i < kCallers; ++i) {
      const u32 seen = callers[i].load(std::memory_order_relaxed);
      if (seen) {
        out += std::format(" {:#x}", seen);
      }
    }
    return out;
  }
};

Counts init_wrapper{"sub_828435F8 (initialises a section)"};
Counts user_a{"sub_8284A808 (on the stack of the stall)"};
Counts user_b{"sub_8284A890"};
Counts user_c{"sub_8284A950"};
Counts user_d{"sub_826ED660"};
Counts user_e{"sub_8388F780"};
Counts user_f{"sub_838D4468"};
Counts taker{"sub_8267BD20 (takes the section)"};
Counts maybe_init{"sub_8284AB60 (the only caller of the initialiser)"};

Counts* const all[] = {&init_wrapper, &user_a, &user_b, &user_c,
                       &user_d, &user_e, &user_f, &taker, &maybe_init};

struct Report {
  ~Report() {
    for (const Counts* one : all) {
      REXLOG_INFO("boot probe: {} entered {} times, {} on that section, called from{}",
                  one->name, one->calls.load(std::memory_order_relaxed),
                  one->on_section.load(std::memory_order_relaxed), one->where());
    }
  }
};
const Report report;

}  // namespace

#define WC2010_PROBE(symbol, counts)        \
  REX_EXTERN(__imp__##symbol);              \
  REX_HOOK_RAW(symbol) {                    \
    (counts).enter(ctx);                    \
    __imp__##symbol(ctx, base);             \
  }

WC2010_PROBE(sub_828435F8, init_wrapper)
WC2010_PROBE(sub_8284A808, user_a)
WC2010_PROBE(sub_8284A890, user_b)
WC2010_PROBE(sub_8284A950, user_c)
WC2010_PROBE(sub_826ED660, user_d)
WC2010_PROBE(sub_8388F780, user_e)
WC2010_PROBE(sub_838D4468, user_f)
WC2010_PROBE(sub_8267BD20, taker)
WC2010_PROBE(sub_8284AB60, maybe_init)
