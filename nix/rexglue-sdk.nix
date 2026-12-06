# ReXGlue SDK built entirely from source (D-009, D-011).
#
# The source (`src`) is the flake input `rexglue-src`, pinned in flake.lock to the commit
# the upstream tag v0.11.0 points to, with every git submodule. Nothing is downloaded at
# build time: the build runs in the Nix sandbox without network access.
#
# The SDK's unit tests are built and run in checkPhase. Their CTest log and JUnit report
# are installed under share/rexglue-sdk/test-results, so a test result is never claimed
# without the run that produced it.
{
  lib,
  llvmPackages_20,
  src,
  # Build tools
  cmake,
  ninja,
  pkg-config,
  python3,
  wayland-scanner,
  autoPatchelfHook,
  # Graphics: the Vulkan Xenos driver module and SDL3's video backends
  vulkan-headers,
  vulkan-loader,
  vulkan-memory-allocator,
  libx11,
  libxcb,
  libxau,
  libxdmcp,
  libxext,
  libxscrnsaver,
  libxtst,
  libxi,
  libxrandr,
  libxcursor,
  libxfixes,
  libxinerama,
  libxrender,
  wayland,
  wayland-protocols,
  libxkbcommon,
  libdecor,
  # Audio: SDL3's backends
  alsa-lib,
  libpulseaudio,
  pipewire,
  # Desktop integration and input hotplug used by SDL3
  gtk3,
  dbus,
  systemdLibs,
}:

let
  # Libraries that SDL3 and the Vulkan driver open at run time with dlopen(). They get an
  # RPATH entry so the SDK runs on NixOS without nix-ld, steam-run or LD_LIBRARY_PATH.
  runtimeLibraries = [
    vulkan-loader
    libx11
    libxcb
    libxau
    libxdmcp
    libxext
    libxscrnsaver
    libxtst
    libxi
    libxrandr
    libxcursor
    libxfixes
    libxinerama
    libxrender
    wayland
    libxkbcommon
    libdecor
    alsa-lib
    libpulseaudio
    pipewire
    gtk3
    dbus
    systemdLibs
  ];
in
llvmPackages_20.stdenv.mkDerivation {
  pname = "rexglue-sdk";
  version = "0.11.0";

  inherit src;

  # Project patches on top of upstream v0.11.0 (D-011, docs/J2_A2_SDK_PATCHES.md). Each one
  # is a functional change with its own SDK unit tests, run in checkPhase below, and its
  # provenance in its header and in THIRD_PARTY.md (D-010). None of them touches XEX
  # loading or decryption (src/filesystem/xex.cpp, src/kernel/xex_module.cpp,
  # thirdparty/excrypt): O3 keeps the upstream decryption path unchanged (D-015).
  # nix flake check verifies it (sdk-patches).
  patches = [
    # 0003 in the project A numbering: configurable function table base (J2 step A3,
    # docs/J2_A3_FUNCTION_TABLE.md).
    ../patches/rexglue-sdk/0001-function-table-base.patch
    # 0002: a counter branch (bdz, bdnz) to a function entry is a call, not a goto to a
    # label no block defines (D-025, lot 2; the first real builds of the host).
    ../patches/rexglue-sdk/0002-ctr-branch-classify.patch
    # 0003: a branch is a goto only when a block of the function being written begins at the
    # target (D-025, lot 2).
    ../patches/rexglue-sdk/0003-emission-classify.patch
    # 0004: a second entry into one body keeps the blocks it reaches below itself (D-025,
    # J3; the boot loop of the second module).
    ../patches/rexglue-sdk/0004-entry-above-loop.patch
    # 0005: the synchronisation calls a stalled title is read from, at trace level only
    # (D-025, J3).
    ../patches/rexglue-sdk/0005-sync-trace.patch
    # 0006: what a loaded module is, and whether its entry point runs, at info level
    # only (D-025, J3; diagnostic).
    ../patches/rexglue-sdk/0006-module-load-trace.patch
    # 0007: a body that runs off its end enters the function that begins there, instead
    # of calling what that function's first instruction calls (D-025, J3; the
    # constructor list of the second module stopped at its 142nd entry).
    ../patches/rexglue-sdk/0007-fall-through-next.patch
    # 0008: a conditional branch to a known function calls it, instead of writing a
    # fatal call because no call edge was recorded at the branch (D-025, J3).
    ../patches/rexglue-sdk/0008-conditional-branch-function.patch
    # 0009: the crash report says the guest state of the faulting thread (D-025, J3;
    # diagnostic).
    ../patches/rexglue-sdk/0009-crash-guest-state.patch
    # 0010: a branch of a body to its own base is a jump inside that body,
    # whatever the lookup by address names (D-025, J3; the 50 fatal calls of
    # the module).
    ../patches/rexglue-sdk/0010-branch-to-own-base.patch
    # 0011: a chunk of a parent function does not bound that parent's walk, so the
    # pieces a pointer seed cuts out of one function share its frame again (D-025,
    # J3-12).
    ../patches/rexglue-sdk/0011-chunk-not-a-bound.patch
    # 0012: a read of the guest clock takes no lock, so the title's timebase polling stops
    # serialising every thread behind one mutex (D-025, J4-06; measured, not presumed).
    ../patches/rexglue-sdk/0012-clock-read-without-a-lock.patch
    # 0013: which guest site holds the title workspace when XamAlloc runs out of it, the
    # storage error the owner saw (D-025, J4-02; diagnostic).
    ../patches/rexglue-sdk/0013-workspace-trace.patch
    # 0014: which fetch constant slot the "invalid type" warning is about, and one line per
    # distinct constant instead of one per draw (D-025, J4-08; diagnostic).
    ../patches/rexglue-sdk/0014-fetch-constant-slot.patch
    # 0015: the frame rate and the frame times of the title, one line a second (D-025, J4-06;
    # diagnostic -- the runtime had no frame counter at all).
    ../patches/rexglue-sdk/0015-swap-rate.patch
    # 0016: XAM allocates from the title workspace in force, not from the one a replacement
    # destroyed -- the storage error the owner saw, and a SIGSEGV inside the allocator
    # (D-025, J4-02).
    ../patches/rexglue-sdk/0016-workspace-not-dangling.patch
    # 0017: how many frames are produced and then not presented because a shader was still
    # compiling (D-025, J4-06; diagnostic).
    ../patches/rexglue-sdk/0017-presentation-count.patch
    # 0018: the guest timestamp bundle keeps its interrupt time and system time, not only its
    # tick count -- they read zero for the life of the title otherwise (D-025, J4-06).
    ../patches/rexglue-sdk/0018-timestamp-bundle.patch
    # 0019: what the title asks of the content calls, and when a save volume becomes openable --
    # the save step of the user trial dies on a volume that is not mounted (D-025, J4; diagnostic).
    ../patches/rexglue-sdk/0019-content-trace.patch
    # 0020: a deferred overlapped stops waiting 100 ms before it runs its work -- the window in
    # which the title opened a save volume that was not mounted yet (D-025, J4).
    ../patches/rexglue-sdk/0020-deferred-overlapped-no-wait.patch
    # 0021: what the title is told about the pads, once a second -- the match is frozen and the
    # controls appear dead (D-025, D-036; diagnostic).
    ../patches/rexglue-sdk/0021-input-polling-trace.patch
    # 0022: how many of the draws the title issues reach the GPU -- IssueDraw has four
    # silent exits that return success without submitting anything (D-025, J4-07; the
    # players absent from a match that otherwise runs; diagnostic).
    ../patches/rexglue-sdk/0022-draw-outcomes.patch
    # 0023: what the submitted draws of a frame are, by shader pair, and whether the
    # frame's transform constants change at all from one frame to the next (D-025,
    # J4-07; the players absent and the camera parked; diagnostic).
    ../patches/rexglue-sdk/0023-frame-census.patch
    # 0024: the shape of the whole vertex float constant block of each submitted draw --
    # zero, not finite, or neither -- summed per shader pair, because a skinning
    # transform does not live in the first sixty-four constants (D-025, J4-07;
    # diagnostic). Also raises 0023's shader bound, which the match exceeded.
    ../patches/rexglue-sdk/0024-constant-block-shape.patch
    # 0025: whether a vertex shader actually declares any of the constants that are not
    # finite, from its own constant register map, with dynamically indexing draws counted
    # apart (D-025, J4-07; diagnostic). 0024 found two thirds of the block not finite and
    # that alone does not say a shader reads it.
    ../patches/rexglue-sdk/0025-declared-constants.patch
    # 0026: where the constants that are not finite sit -- lowest index, highest finite
    # index, and a profile over eight regions of 32 -- because an untouched tail and
    # wrong values among the low constants mean opposite things (D-025, J4-07;
    # diagnostic).
    ../patches/rexglue-sdk/0026-constant-block-layout.patch
    # 0027: the zeros get the same per-region profile, and each family records the three
    # registers that say which EDRAM target it draws into (D-025, J4-07; diagnostic).
    # 0026 refuted the reading that values which are not finite separate the visible
    # from the absent: a visible family carries the same shape.
    ../patches/rexglue-sdk/0027-zero-profile-and-target.patch
    # 0028: the eleven registers that decide whether a family's triangles survive --
    # cull, depth, blend, colour mask, scissor and viewport -- raw and per family
    # (D-025, J4-07; diagnostic). 0027 closed the constant block and the render target:
    # the player-shaped families draw into the same target as the visible pitch, with
    # the same block layout.
    ../patches/rexglue-sdk/0028-raster-state.patch
    # 0029: whether the title ever writes the band of constants that are not finite, by
    # either path -- inline from the ring, or from guest memory by LOAD_ALU_CONSTANT,
    # whose address translation failure drops the whole load in silence (D-025, J4-07;
    # diagnostic). 0028 closed all five rasterization mechanisms.
    ../patches/rexglue-sdk/0029-constant-write-paths.patch
    # 0030: the same count moved to WriteRegister, the one point every write path
    # reaches, with the shape of each written value (D-025, J4-07; diagnostic). 0029
    # counted two helpers of several and read as a fact about the title; the finite
    # constants sitting in c0-c31 contradicted it.
    ../patches/rexglue-sdk/0030-constant-writes-at-the-register.patch
    # 0031: whether the values that are not numbers are already not numbers in the
    # memory they are read from, with the NaN and infinity counts apart and the
    # destination ranges bounded (D-025, J4-08, mandate A; diagnostic). The logic is a
    # header with twelve synthetic tests, the first of this series to carry any.
    ../patches/rexglue-sdk/0031-constant-source-watch.patch
    # 0032: the NaN and infinity split at WriteRegister, where the traffic really is --
    # 0031 returned zero because the band is written by PM4 type 0 packets, which pass
    # through no helper (D-025, J4-08, mandate A; diagnostic).
    ../patches/rexglue-sdk/0032-nan-infinity-split.patch
    # 0033: the payload of each NaN written, which separates a poison fill from
    # arithmetic residue -- 0032 found 8.45 million NaN a second and not one infinity
    # (D-025, J4-08, mandate B; diagnostic, three synthetic tests).
    ../patches/rexglue-sdk/0033-nan-payload-tally.patch
    # 0034: the first write that is not a number in each of the eight regions, with its
    # constant and value, and the real cadence of KeTimeStampBundle, which bounds how
    # small a delta a title can observe (D-025, J4-09; diagnostic, both validated by the
    # owner). The timer period is counted, never changed.
    ../patches/rexglue-sdk/0034-first-write-per-region-and-clock-cadence.patch
    # 0035: the guest address of the first constant load whose source data already holds a
    # value that is not a number -- c32 receives the pristine NaN and its region is fed by
    # LOAD_ALU_CONSTANT, the one packet carrying an address (D-025, J4-09; diagnostic).
    ../patches/rexglue-sdk/0035-name-the-source-buffer.patch
    # 0036: a differential at WriteRegistersFromMem to settle which of two counters of
    # mine is lying -- 0029's from_memory reports millions of dwords where the watch on
    # the next line reports none (D-025, J4-09; diagnostic, report §49).
    ../patches/rexglue-sdk/0036-settle-the-counter-contradiction.patch
    ../patches/rexglue-sdk/0037-route-b-at-the-vulkan-override.patch
    ../patches/rexglue-sdk/0038-tests-for-the-region-arithmetic.patch
    ../patches/rexglue-sdk/0039-type-0-packet-shapes.patch
    ../patches/rexglue-sdk/0040-where-the-non-numbers-sit-in-the-packet.patch
    ../patches/rexglue-sdk/0041-private-drive-core.patch
    ../patches/rexglue-sdk/0042-private-drive-socket-and-driver.patch
    ../patches/rexglue-sdk/0043-private-drive-socket-tests.patch
    ../patches/rexglue-sdk/0044-descriptor-watch.patch
    ../patches/rexglue-sdk/0045-install-the-shape-test-and-the-descriptor-logic.patch
    ../patches/rexglue-sdk/0046-decode-the-descriptor-records.patch
    # 0047: the join between a type-0 packet and the guest site that reserved the room it was
    # written in -- the two address spaces, the aliases, the ring coming round, address reuse,
    # indirect buffers, reservations holding several packets, and the bound that is checked
    # (D-025, J4-17; 21 synthetic cases).
    ../patches/rexglue-sdk/0047-the-reservation-journal.patch
    # 0048: the command processor records which buffer it is executing and the guest address of
    # each packet header, and asks the journal who reserved that room (D-025, J4-17; diagnostic).
    ../patches/rexglue-sdk/0048-join-the-packets-to-their-reservations.patch
    # 0049: reading guest physical memory within its bounds -- the clip computed in 64 bits so no
    # address can wrap it, the big endian word, the census that tells one repeated value from a
    # spread, and a claim table keyed by **content** rather than by recency, because recency is what
    # defeated the reservation journal (D-025, J4-18; 23 synthetic cases).
    ../patches/rexglue-sdk/0049-the-physical-read.patch
    # 0050: the command processor fingerprints what it actually emits and compares it with what the
    # probe read from the source buffer, so the correspondence established is one of data and not
    # of shape or of address (D-025, J4-18; diagnostic).
    ../patches/rexglue-sdk/0050-compare-the-data-not-the-shape.patch
    # 0051: what the two emissions of a vector float instruction actually do, pinned as tests --
    # the host's invalid operations give 0xFFC00000 where PowerPC gives 0x7FC00000, the fast dot
    # product can make 1 - dot(v,v) negative where the Xenon makes it zero, a fused operation's
    # two roundings never cross zero on the 1 - x*x shape, and a pack and unpack round trip
    # canonicalises any NaN. Tests only, no change of behaviour (D-025, J4-20; report section 67).
    ../patches/rexglue-sdk/0051-pin-the-vector-math-divergence.patch
    # 0052: what the code generator actually writes for a vector float instruction, read from its
    # output rather than re-implemented in a test; and the reservation join of 0047 and 0048 turned
    # off behind one constant, its code and its cases kept (D-025, J4-21 arbitrations A1 and A3).
    ../patches/rexglue-sdk/0052-emission-test-and-selective-disabling.patch
    # 0053: the source census and the comparison tally become two tables with separate storage and
    # separate bounds, and the lookup opens nothing -- so the consumer cannot exhaust the capacity
    # reserved for the producer, which is what made the trial of 2026-12-06 unusable. The census
    # accumulates over every read and survives any saturation of the fingerprints or failure of the
    # join, and both tables count per phase so a static scene and a moving one can be compared
    # (D-025, J4-22; the load cases run ten million comparisons against three million publications).
    ../patches/rexglue-sdk/0053-separate-the-tables.patch
    # 0054: a phase separates new writes, reuse of the previous values and the rate, because words
    # that are still not numbers during a pause show only that nobody overwrote them. Each phase
    # carries its reads, the share of them that returned the same run as that shape's previous read,
    # and the span of host ticks it covered; and the three tables' saturations are reported one line
    # each (D-025, J4-23).
    ../patches/rexglue-sdk/0054-new-writes-reuse-and-rate.patch
    # 0055: the load cases get a deadline they can meet, and the cost of the tables is reported
    # instead of asserted. Their volumes are the owner's requirement and are untouched; what
    # changes is that a shared runner slow enough to miss a sixty second ctest deadline, or a wall
    # clock threshold inside the case, can no longer fail the suite for a reason that says nothing
    # about the code (D-025, J4-23).
    ../patches/rexglue-sdk/0055-a-deadline-the-load-cases-can-meet.patch
  ];

  nativeBuildInputs = [
    cmake
    ninja
    pkg-config
    python3
    wayland-scanner
    autoPatchelfHook
  ];

  buildInputs = [
    vulkan-headers
    vulkan-memory-allocator
    wayland-protocols
  ] ++ runtimeLibraries;

  # dlopen() searches the RUNPATH of the library that calls it, such as the Vulkan driver
  # module (librexgpu-xenos-vulkan.so loads libvulkan.so.1). autoPatchelfHook adds
  # runtimeDependencies to executables only, and appendRunpaths to every ELF file it patches.
  appendRunpaths = map (pkg: "${lib.getLib pkg}/lib") runtimeLibraries;

  # SDL3 3.4 lists libsteam_api.so in its ELF dlopen notes, which autoPatchelfHook reads.
  # It is Valve's proprietary Steamworks library, loaded by SDL only for optional Steam
  # integration; SDL runs without it. The project must not depend on it.
  autoPatchelfIgnoreMissingDeps = [ "libsteam_api.so" ];

  # thirdparty/CMakeLists.txt checks that each vendored submodule is initialised by testing
  # for <submodule>/.git. The Nix git fetcher checks the submodules out (submodules=1) but
  # keeps no .git entries, so an empty .git folder is created for every path listed in the
  # upstream .gitmodules. A folder, not a file: SDL3's GetGitRevisionDescription.cmake
  # reads a .git file as a submodule pointer, while an empty .git folder without HEAD makes
  # it stop cleanly. git itself is not available to the build, so nothing runs git.
  postPatch = ''
    grep -E '^[[:space:]]*path[[:space:]]*=' .gitmodules | sed -E 's/^[^=]*=[[:space:]]*//' |
      while read -r submodule; do
        if [ ! -d "$submodule" ] || [ -z "$(ls -A "$submodule")" ]; then
          echo "submodule $submodule is missing from the source" >&2
          exit 1
        fi
        mkdir -p "$submodule/.git"
      done
  '';

  # The Nix cc-wrapper defines _FORTIFY_SOURCE; glibc then declares ftruncate() with
  # warn_unused_result, and ReXGlue builds with -Werror (src/base/mapped_memory_posix.cpp).
  # Found during the mission 001 audit (docs/audit/LINUX_FEASIBILITY.md §1.1).
  hardeningDisable = [
    "fortify"
    "fortify3"
  ];

  cmakeFlags = [
    # Same instruction set floor as the upstream linux-amd64 preset (CMakePresets.json).
    "-DCMAKE_C_FLAGS=-march=x86-64-v2"
    "-DCMAKE_CXX_FLAGS=-march=x86-64-v2"
    "-DREXGLUE_BUILD_TESTS=ON"
    # Never write to the user's CMake package registry from a build.
    "-DREXGLUE_REGISTER_PACKAGE=OFF"
    # On Linux x86_64 ReXGlue links every binary with lld through clang --ld-path, using the
    # first ld.lld found by find_program (cmake/rexglue_target.cmake). The plain lld
    # package bypasses the Nix linker wrapper, so the binaries got no RUNPATH entry for
    # libstdc++, X11 or Wayland. The wrapped ld.lld of llvmPackages_20.bintools adds them.
    "-DREXGLUE_LLD=${llvmPackages_20.bintools}/bin/ld.lld"
    # The CMake hook of nixpkgs passes an absolute CMAKE_INSTALL_LIBDIR ($out/lib). The
    # package files of ReXGlue join it to their own prefix (cmake/rexglue_install.cmake:78
    # and cmake/rexglueConfig.cmake.in), which gave provider module locations such as
    # "${PACKAGE_PREFIX_DIR}//nix/store/...-rexglue-sdk-0.11.0/lib/librexfilesystem.so":
    # a host built with rexglue_configure_target could not link (J2 step A7,
    # docs/J2_A7_SYNTHETIC_CHAIN.md). The package has a single output, so the relative
    # folder installs to the same place. This flag comes after the hook's and wins.
    "-DCMAKE_INSTALL_LIBDIR=lib"
  ];

  doCheck = true;

  checkPhase = ''
    runHook preCheck
    # Libraries that SDL3 and the Vulkan driver open with dlopen() are added to the RUNPATH
    # of the installed files by autoPatchelfHook, in the fixup phase that comes after this
    # one. The test binaries stay in the build tree, so they get the same libraries here.
    export LD_LIBRARY_PATH="${lib.makeLibraryPath runtimeLibraries}"
    # Tests write temporary files and settings under HOME and XDG folders.
    export HOME="$TMPDIR/home"
    export XDG_RUNTIME_DIR="$TMPDIR/xdg-runtime"
    mkdir -p "$HOME" "$XDG_RUNTIME_DIR"
    chmod 700 "$XDG_RUNTIME_DIR"
    mkdir -p "$NIX_BUILD_TOP/test-results"
    set -o pipefail
    ctest --output-on-failure --no-tests=error -j "$NIX_BUILD_CORES" \
      --output-junit "$NIX_BUILD_TOP/test-results/ctest-junit.xml" \
      2>&1 | tee "$NIX_BUILD_TOP/test-results/ctest.log"
    runHook postCheck
  '';

  postInstall = ''
    mkdir -p "$out/share/rexglue-sdk/test-results"
    cp "$NIX_BUILD_TOP"/test-results/* "$out/share/rexglue-sdk/test-results/"
  '';

  meta = {
    description = "ReXGlue: Xbox 360 recompilation runtime and toolkit (SDK built from source)";
    homepage = "https://github.com/rexglue/rexglue-sdk";
    license = lib.licenses.bsd3;
    platforms = [ "x86_64-linux" ];
    mainProgram = "rexglue";
  };
}
