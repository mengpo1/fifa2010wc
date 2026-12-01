// fifa2010wc: the probe of the boot stall (D-025, milestone J3).
//
// Built on demand only (option WC2010_BOOT_PROBE of app/wc2010_host.cmake), never in a
// normal build. A hook defines the function's own symbol, which the generated code declares
// weak, so it takes its place at link time and calls the original through __imp__. Nothing
// of what the game does changes.
//
// What it answers here: the module's _initterm walks its constructor list from 0x838e0010 to
// 0x838e5b28 with the bound in r30 and the cursor in r31, and calls every entry that is
// neither zero nor -1. Entries 1 to 100 run, entries 150 and beyond never do, so the loop
// leaves early -- which can only happen if one callee does not give r30 and r31 back. This
// hooks every constructor of the range in between and records what it receives and returns.
//
// Counts and register values only, reported when the process ends, from the host thread that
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

struct Watch {
  int index;
  u32 address;
  std::atomic<u64> calls{0};
  std::atomic<u32> in_r30{0}, in_r31{0}, out_r30{0}, out_r31{0};

  void before(const PPCContext& ctx) {
    if (calls.fetch_add(1, std::memory_order_relaxed) == 0) {
      in_r30.store(ctx.r30.u32, std::memory_order_relaxed);
      in_r31.store(ctx.r31.u32, std::memory_order_relaxed);
    }
  }
  void after(const PPCContext& ctx) {
    if (calls.load(std::memory_order_relaxed) == 1) {
      out_r30.store(ctx.r30.u32, std::memory_order_relaxed);
      out_r31.store(ctx.r31.u32, std::memory_order_relaxed);
    }
  }
};

Watch w101{101, 0x8388EE20};
Watch w102{102, 0x8388EE30};
Watch w103{103, 0x8388EE40};
Watch w104{104, 0x8388EE50};
Watch w105{105, 0x8388EE60};
Watch w106{106, 0x8388EE70};
Watch w107{107, 0x8388EE80};
Watch w108{108, 0x8388EE90};
Watch w109{109, 0x8388EEA0};
Watch w110{110, 0x8388EEB0};
Watch w111{111, 0x8388EEC0};
Watch w112{112, 0x8388EEF8};
Watch w113{113, 0x8388EF30};
Watch w114{114, 0x8388EF40};
Watch w115{115, 0x8388EF78};
Watch w116{116, 0x8388EF88};
Watch w117{117, 0x8388EFC0};
Watch w118{118, 0x8388EFD0};
Watch w119{119, 0x8388F010};
Watch w120{120, 0x8388F038};
Watch w121{121, 0x8388F070};
Watch w122{122, 0x8388F0B0};
Watch w123{123, 0x8388F0F0};
Watch w124{124, 0x8388F100};
Watch w125{125, 0x8388F110};
Watch w126{126, 0x8388F120};
Watch w127{127, 0x8388F150};
Watch w128{128, 0x8388F180};
Watch w129{129, 0x8388F1B0};
Watch w130{130, 0x8388F1E8};
Watch w131{131, 0x8388F220};
Watch w132{132, 0x8388F240};
Watch w133{133, 0x8388F280};
Watch w134{134, 0x8388F2D8};
Watch w135{135, 0x8388F2F8};
Watch w136{136, 0x8388F330};
Watch w137{137, 0x8388F368};
Watch w138{138, 0x8388F388};
Watch w139{139, 0x8388F3C8};
Watch w140{140, 0x8388F420};
Watch w141{141, 0x8388F440};
Watch w142{142, 0x8388F450};
Watch w143{143, 0x8388F620};
Watch w144{144, 0x8388F630};
Watch w145{145, 0x8388F660};
Watch w146{146, 0x8388F690};
Watch w147{147, 0x8388F6C0};
Watch w148{148, 0x8388F6F0};
Watch w149{149, 0x8388F720};

Watch* const all[] = {&w101, &w102, &w103, &w104, &w105, &w106, &w107, &w108, &w109, &w110, &w111, &w112, &w113, &w114, &w115, &w116, &w117, &w118, &w119, &w120, &w121, &w122, &w123, &w124, &w125, &w126, &w127, &w128, &w129, &w130, &w131, &w132, &w133, &w134, &w135, &w136, &w137, &w138, &w139, &w140, &w141, &w142, &w143, &w144, &w145, &w146, &w147, &w148, &w149};

struct Report {
  ~Report() {
    for (const Watch* one : all) {
      const u64 calls = one->calls.load(std::memory_order_relaxed);
      if (!calls) {
        REXLOG_INFO("boot probe: constructor #{} ({:#010x}) never ran", one->index, one->address);
        continue;
      }
      const u32 in30 = one->in_r30.load(std::memory_order_relaxed);
      const u32 in31 = one->in_r31.load(std::memory_order_relaxed);
      const u32 out30 = one->out_r30.load(std::memory_order_relaxed);
      const u32 out31 = one->out_r31.load(std::memory_order_relaxed);
      REXLOG_INFO("boot probe: constructor #{} ({:#010x}) ran {} time(s), r30 {:#010x} -> {:#010x}, "
                  "r31 {:#010x} -> {:#010x}{}",
                  one->index, one->address, calls, in30, out30, in31, out31,
                  (in30 != out30 || in31 != out31) ? "   <-- does not give them back" : "");
    }
  }
};
const Report report;

}  // namespace

#define WC2010_WATCH(symbol, watch)         \
  REX_EXTERN(__imp__##symbol);              \
  REX_HOOK_RAW(symbol) {                    \
    (watch).before(ctx);                    \
    __imp__##symbol(ctx, base);             \
    (watch).after(ctx);                     \
  }

WC2010_WATCH(sub_8388EE20, w101)
WC2010_WATCH(sub_8388EE30, w102)
WC2010_WATCH(sub_8388EE40, w103)
WC2010_WATCH(sub_8388EE50, w104)
WC2010_WATCH(sub_8388EE60, w105)
WC2010_WATCH(sub_8388EE70, w106)
WC2010_WATCH(sub_8388EE80, w107)
WC2010_WATCH(sub_8388EE90, w108)
WC2010_WATCH(sub_8388EEA0, w109)
WC2010_WATCH(sub_8388EEB0, w110)
WC2010_WATCH(sub_8388EEC0, w111)
WC2010_WATCH(sub_8388EEF8, w112)
WC2010_WATCH(sub_8388EF30, w113)
WC2010_WATCH(sub_8388EF40, w114)
WC2010_WATCH(sub_8388EF78, w115)
WC2010_WATCH(sub_8388EF88, w116)
WC2010_WATCH(sub_8388EFC0, w117)
WC2010_WATCH(sub_8388EFD0, w118)
WC2010_WATCH(sub_8388F010, w119)
WC2010_WATCH(sub_8388F038, w120)
WC2010_WATCH(sub_8388F070, w121)
WC2010_WATCH(sub_8388F0B0, w122)
WC2010_WATCH(sub_8388F0F0, w123)
WC2010_WATCH(sub_8388F100, w124)
WC2010_WATCH(sub_8388F110, w125)
WC2010_WATCH(sub_8388F120, w126)
WC2010_WATCH(sub_8388F150, w127)
WC2010_WATCH(sub_8388F180, w128)
WC2010_WATCH(sub_8388F1B0, w129)
WC2010_WATCH(sub_8388F1E8, w130)
WC2010_WATCH(sub_8388F220, w131)
WC2010_WATCH(sub_8388F240, w132)
WC2010_WATCH(sub_8388F280, w133)
WC2010_WATCH(sub_8388F2D8, w134)
WC2010_WATCH(sub_8388F2F8, w135)
WC2010_WATCH(sub_8388F330, w136)
WC2010_WATCH(sub_8388F368, w137)
WC2010_WATCH(sub_8388F388, w138)
WC2010_WATCH(sub_8388F3C8, w139)
WC2010_WATCH(sub_8388F420, w140)
WC2010_WATCH(sub_8388F440, w141)
WC2010_WATCH(sub_8388F450, w142)
WC2010_WATCH(sub_8388F620, w143)
WC2010_WATCH(sub_8388F630, w144)
WC2010_WATCH(sub_8388F660, w145)
WC2010_WATCH(sub_8388F690, w146)
WC2010_WATCH(sub_8388F6C0, w147)
WC2010_WATCH(sub_8388F6F0, w148)
WC2010_WATCH(sub_8388F720, w149)
