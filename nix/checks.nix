# Checks run by `nix flake check` (and by CI). None of them reads or needs game data.
{
  pkgs,
  self,
  rexglue-src,
  rexglue-sdk,
  vulkan-probe,
  iso-identify,
  private-guard,
  private-project,
  address-compare,
  b1-extract,
  b1-closure,
  b2-codegen,
  b2-m1,
}:

let
  python = pkgs.python3;
  elfDepsCheck = "${self}/tools/check_elf_deps.sh";

  # Broken ELF samples for the self-test of tools/check_elf_deps.sh, each in its own store
  # path: the loader's error lines then start with /nix/store/, the case the first version
  # of the C1.3 check let through (J1 review of PR #2). They are cut from or derived from
  # an SDK library, so they hold no game data.
  brokenElfTruncated = pkgs.runCommand "elf-sample-truncated.so" { } ''
    head -c 64 ${rexglue-sdk}/lib/librexbase.so > "$out"
  '';
  brokenElfMissingNeeded =
    pkgs.runCommand "elf-sample-missing-needed.so" { nativeBuildInputs = [ pkgs.patchelf ]; }
      ''
        cp ${rexglue-sdk}/lib/librexbase.so "$out"
        chmod u+w "$out"
        patchelf --add-needed libfifa2010wc-does-not-exist.so.1 "$out"
      '';
in
{
  # The SDK itself: building it runs its unit tests (checkPhase in nix/rexglue-sdk.nix).
  inherit rexglue-sdk;

  # The same SDK built in Debug, for its tests: eight lock order tests run only in debug
  # builds (they SKIP under NDEBUG, as in the Release package above).
  rexglue-sdk-debug-tests = rexglue-sdk.overrideAttrs (_: {
    pname = "rexglue-sdk-debug-tests";
    cmakeBuildType = "Debug";
    # Built after the Release SDK, never at the same time. Some kernel tests hand work
    # between guest threads that spin (e.g. "XamGetOverlappedResult sees the event set
    # once the result is complete": 20000 handoffs, 20 s deadline, 1.65 s when the CPUs
    # are free). In CI the Debug tests ran while the Release SDK was compiling on the 4
    # vCPUs of the runner, and that test missed its deadline. Referencing the Release
    # output makes it a build input, so Nix orders the two builds.
    FIFA2010WC_BUILT_AFTER = "${rexglue-sdk}";
  });

  # C1.3: the SDK command line tool runs inside the Nix build sandbox. The sandbox has no
  # FHS library folders and no nix-ld or steam-run: only the store paths of the inputs.
  rexglue-cli-runs =
    pkgs.runCommand "rexglue-cli-runs"
      {
        nativeBuildInputs = [
          pkgs.patchelf
          pkgs.file
        ];
      }
      ''
        set -euo pipefail
        mkdir -p "$out"
        log="$out/report.txt"
        sdk=${rexglue-sdk}

        {
          echo "== Sandbox root (no FHS library folders expected)"
          ls -1 /
          for d in /lib /lib64 /usr/lib /usr/lib64; do
            if [ -e "$d" ]; then echo "unexpected FHS folder: $d"; exit 1; fi
          done
          echo "no /lib, /lib64, /usr/lib or /usr/lib64"
        } > "$log"

        interp=$(patchelf --print-interpreter "$sdk/bin/rexglue")
        case "$interp" in
          /nix/store/*) echo "== Interpreter: $interp" >> "$log" ;;
          *) echo "interpreter outside the store: $interp" >&2; exit 1 ;;
        esac

        echo "== Dynamic dependencies of every ELF file of the SDK" >> "$log"
        # Fails on a non-zero exit of `ld.so --list`, a dependency not found, or a path
        # outside the store (tools/check_elf_deps.sh).
        bash ${elfDepsCheck} "$interp" "$sdk"/bin/* "$sdk"/lib/*.so* >> "$log"

        echo "== Libraries opened with dlopen() are on the RUNPATH" >> "$log"
        for lib in libSDL3.so.0 librexgpu-xenos-vulkan.so; do
          rpath=$(patchelf --print-rpath "$sdk/lib/$lib")
          case ":$rpath:" in
            *:${pkgs.vulkan-loader}/lib:*) echo "$lib: vulkan-loader on RUNPATH" >> "$log" ;;
            *) echo "$lib: vulkan-loader missing from RUNPATH ($rpath)" >&2; exit 1 ;;
          esac
        done

        echo "== $sdk/bin/rexglue --help" >> "$log"
        "$sdk/bin/rexglue" --help > "$out/rexglue-help.txt" 2>&1
        echo "exit status 0" >> "$log"
        cat "$out/rexglue-help.txt" >> "$log"
      '';

  # Regression proof for the ELF check used by rexglue-cli-runs: it accepts the SDK and
  # rejects a file the loader cannot analyse and a file with a missing dependency, both
  # stored under /nix/store.
  elf-deps-check-selftest =
    pkgs.runCommand "elf-deps-check-selftest"
      {
        nativeBuildInputs = [
          pkgs.patchelf
          pkgs.file
        ];
      }
      ''
        set -euo pipefail
        mkdir -p "$out"
        interp=$(patchelf --print-interpreter ${rexglue-sdk}/bin/rexglue)

        bash ${elfDepsCheck} "$interp" ${rexglue-sdk}/bin/* ${rexglue-sdk}/lib/*.so* \
          > "$out/sdk.txt"
        cat "$out/sdk.txt"

        expect_failure() {
          name=$1
          shift
          if bash ${elfDepsCheck} "$interp" "$@" > "$out/$name.txt" 2>&1; then
            echo "$name: the check accepted a broken file" >&2
            cat "$out/$name.txt" >&2
            exit 1
          fi
          echo "$name: rejected as expected"
          cat "$out/$name.txt"
        }
        expect_failure truncated ${brokenElfTruncated}
        expect_failure missing-needed ${brokenElfMissingNeeded}
        # One broken file among valid ones must still fail the whole run.
        expect_failure mixed ${rexglue-sdk}/bin/rexglue ${brokenElfTruncated}

        if bash ${elfDepsCheck} "$interp" > "$out/usage.txt" 2>&1; then
          echo "usage: missing arguments were accepted" >&2
          exit 1
        fi
        echo "usage error rejected as expected"
      '';

  # The CMake skeleton configures against the SDK package with the linux-amd64-release preset,
  # with REXGLUE_LLD set as in the dev shell. The preset passes it to CMake (J1 P-05, J2 A7).
  # Negative controls: the configure step stops without the variable, with another ld.lld in
  # the cache, and with the plain lld in both the environment and the cache (review P-47).
  cmake-skeleton =
    pkgs.llvmPackages_20.stdenv.mkDerivation {
      name = "fifa2010wc-cmake-skeleton";
      src = self;
      nativeBuildInputs = [
        pkgs.cmake
        pkgs.ninja
      ];
      buildInputs = [ rexglue-sdk ];
      # The same value as in the dev shell (flake.nix).
      REXGLUE_LLD = "${pkgs.llvmPackages_20.bintools}/bin/ld.lld";
      dontUseCmakeConfigure = true;
      buildPhase = ''
        runHook preBuild
        set -euo pipefail
        cmake --preset linux-amd64-release 2>&1 | tee configure.log
        grep -E "^REXGLUE_LLD:[A-Z]+=$REXGLUE_LLD\$" out/build/linux-amd64-release/CMakeCache.txt \
          | tee -a configure.log
        expect_refusal() { # <name> <message> <command>...
          name=$1; message=$2; shift 2
          if "$@" > "$name.log" 2>&1; then
            echo "$name: the configure step accepted it" >&2; cat "$name.log" >&2; exit 1
          fi
          # CMake wraps long messages: compare with the line breaks folded into spaces.
          tr -s ' \n' '  ' < "$name.log" | grep -qF "$message" || { cat "$name.log" >&2; exit 1; }
          echo "$name: refused as expected" | tee -a configure.log
        }
        expect_refusal no-variable "REXGLUE_LLD is not set in the environment" \
          env -u REXGLUE_LLD cmake --preset linux-amd64-release -B "$TMPDIR/no-variable"
        expect_refusal other-lld "not the wrapped ld.lld of the dev shell" \
          cmake --preset linux-amd64-release -B "$TMPDIR/other-lld" \
            -DREXGLUE_LLD=${pkgs.llvmPackages_20.lld}/bin/ld.lld
        # Review P-47: the environment and the cache both name the plain lld. Their values
        # agree, so only the probe of CMakeLists.txt, which runs a program it linked, sees it.
        expect_refusal plain-lld-everywhere "does not start without LD_LIBRARY_PATH" \
          env REXGLUE_LLD=${pkgs.llvmPackages_20.lld}/bin/ld.lld \
            cmake --preset linux-amd64-release -B "$TMPDIR/plain-lld-everywhere"
        runHook postBuild
      '';
      installPhase = ''
        mkdir -p "$out"
        cp configure.log no-variable.log other-lld.log plain-lld-everywhere.log "$out/"
      '';
    };

  # J2 step A7 (docs/J2_A7_SYNTHETIC_CHAIN.md): code generation, compilation, linking and
  # running of a host program, the way the game executable will be built, with no game data.
  # 1. The PowerPC instruction tests of the ReXGlue source (tests/ppc/asm, BSD-3-Clause) are
  #    assembled by the GNU binutils of nixpkgs, built from source. Those binutils have no
  #    VMX128: the tests they refuse must be exactly the list in tests/a7-chain.
  # 2. The installed `rexglue recompile-tests` turns them into C++ and Catch2 cases.
  # 3. tests/a7-chain builds them against the installed SDK through rexglue_configure_target,
  #    with -DREXGLUE_LLD set to the wrapped ld.lld (J1 finding P-05).
  # 4. Every dynamic dependency of the program resolves in the store or among the SDK
  #    libraries staged next to it, which are byte-identical to the package's, so the Vulkan
  #    driver keeps vulkan-loader on its RUNPATH (P-07). Then the Catch2 cases run.
  # 5. Negative controls: without -DREXGLUE_LLD the configure step stops; with the plain lld
  #    the dependency check refuses the program (P-05 reproduced).
  # Nothing generated is kept in the output: only logs and reports.
  a7-synthetic-chain =
    let
      ppcBinutils = pkgs.pkgsCross.ppc-embedded.buildPackages.binutils-unwrapped;
      wrappedLld = "${pkgs.llvmPackages_20.bintools}/bin/ld.lld";
      plainLld = "${pkgs.llvmPackages_20.lld}/bin/ld.lld";
    in
    pkgs.llvmPackages_20.stdenv.mkDerivation {
      name = "a7-synthetic-chain";
      src = self;
      nativeBuildInputs = [
        pkgs.cmake
        pkgs.ninja
        pkgs.patchelf
        pkgs.file
        ppcBinutils
      ];
      buildInputs = [
        rexglue-sdk
        pkgs.catch2_3
      ];
      # Same reason as for the SDK build (nix/rexglue-sdk.nix) and the dev shell.
      hardeningDisable = [
        "fortify"
        "fortify3"
      ];
      dontUseCmakeConfigure = true;
      buildPhase = ''
        runHook preBuild
        set -euo pipefail
        W="$NIX_BUILD_TOP/a7"
        R="$W/report"
        mkdir -p "$W"/obj "$W"/bin "$W"/asm "$W"/gen "$W"/gen-small "$W"/bin-small "$W"/asm-small "$R"
        export HOME="$W/home"
        mkdir -p "$HOME"
        upstream=${rexglue-src}/tests/ppc/asm

        echo "== 1. Assembling $upstream with $(powerpc-none-eabi-as --version | head -n 1)" \
          > "$R/chain.txt"
        refused=""
        for s in "$upstream"/*.s; do
          n=$(basename "$s" .s)
          # The upstream flags (cmake/ppc_test_pipeline.cmake) without -mvmx128.
          if powerpc-none-eabi-as -a32 -be -mregnames -mpower7 -maltivec -mvsx -R \
               -o "$W/obj/$n.o" "$s" 2> "$W/obj/$n.err"; then
            powerpc-none-eabi-ld -A powerpc:common32 -melf32ppc -EB -nostdlib --oformat=binary \
              -Ttext=0x82010000 -e 0x82010000 -o "$W/bin/$n.bin" "$W/obj/$n.o"
            powerpc-none-eabi-nm --numeric-sort "$W/obj/$n.o" > "$W/bin/$n.map"
            cp "$s" "$W/asm/"
          else
            refused="$refused$n"$'\n'
          fi
        done
        printf '%s' "$refused" | sort > "$R/refused.txt"
        grep -vE '^(#|$)' tests/a7-chain/vmx128-tests.txt | sort > "$W/expected-refused.txt"
        if ! diff -u "$W/expected-refused.txt" "$R/refused.txt" >> "$R/chain.txt"; then
          echo "the tests refused by the assembler differ from tests/a7-chain/vmx128-tests.txt" >&2
          cat "$R/chain.txt" >&2
          exit 1
        fi
        total=$(ls "$upstream"/*.s | wc -l)
        built=$(ls "$W"/bin/*.bin | wc -l)
        echo "$built of $total test programs assembled; the $((total - built)) refused are the VMX128 list" \
          >> "$R/chain.txt"

        echo "== 2. rexglue recompile-tests" >> "$R/chain.txt"
        REX_LOG_FILE=false ${rexglue-sdk}/bin/rexglue recompile-tests --bin-dir="$W/bin" \
          --asm-dir="$W/asm" --output="$W/gen" --case-files=8 > "$R/recompile-tests.log" 2>&1
        cases=$(cat "$W"/gen/ppc_test_cases_*.cpp | grep -c '^TEST_CASE(' || true)
        echo "exit status 0, $cases Catch2 cases" >> "$R/chain.txt"
        if [ "$cases" -lt "$built" ]; then
          echo "fewer cases ($cases) than test programs ($built)" >&2
          exit 1
        fi

        configure() { # <build dir> <generated dir> [cmake arguments]
          b=$1; g=$2; shift 2
          cmake -S tests/a7-chain -B "$b" -G Ninja -DCMAKE_BUILD_TYPE=Release \
            -DCMAKE_CXX_COMPILER=clang++ -DCMAKE_CXX_FLAGS=-march=x86-64-v2 \
            -DA7_GENERATED_DIR="$g" "$@"
        }
        interp=$(patchelf --print-interpreter ${rexglue-sdk}/bin/rexglue)
        # Every dependency resolves in the store or in the program's own folder.
        deps_ok() { # <elf file>
          d=$(dirname "$1")
          deps=$("$interp" --list "$1" 2>&1) || { printf '%s\n' "$deps"; return 1; }
          printf '%s\n' "$deps"
          if printf '%s\n' "$deps" | grep -q 'not found'; then return 1; fi
          if printf '%s\n' "$deps" | grep -E '=> /' | grep -vE "=> (/nix/store/|$d/)"; then
            return 1
          fi
          case "$(patchelf --print-interpreter "$1")" in /nix/store/*) ;; *) return 1 ;; esac
        }

        echo "== 3. Host build against ${rexglue-sdk}, REXGLUE_LLD=${wrappedLld}" >> "$R/chain.txt"
        # The first A7 run found module locations under "''${PACKAGE_PREFIX_DIR}//nix/store/..."
        # (an absolute CMAKE_INSTALL_LIBDIR joined to the prefix; nix/rexglue-sdk.nix).
        if grep -nE 'PACKAGE_PREFIX_DIR[}]//' ${rexglue-sdk}/lib/cmake/rexglue/*.cmake; then
          echo "the SDK package files join an absolute folder to their prefix" >&2; exit 1
        fi
        modules=0
        while read -r location; do
          [ -f "$location" ] || { echo "missing module file: $location" >&2; exit 1; }
          modules=$((modules + 1))
        done < <(sed -n -E 's@.*IMPORTED_LOCATION_RELEASE "\$\{PACKAGE_PREFIX_DIR\}/([^"]+)".*@${rexglue-sdk}/\1@p' \
                   ${rexglue-sdk}/lib/cmake/rexglue/rexglueModules-Release.cmake)
        [ "$modules" -gt 0 ] || { echo "no module location in rexglueModules-Release.cmake" >&2; exit 1; }
        echo "$modules provider module locations of the package exist" >> "$R/chain.txt"
        configure "$W/build" "$W/gen" -DREXGLUE_LLD=${wrappedLld} > "$R/configure.log" 2>&1
        cmake --build "$W/build" > "$R/build.log" 2>&1
        host="$W/build/a7_ppc_tests"
        grep -q -- "--ld-path=${wrappedLld}" "$W/build/build.ninja"
        echo "linked with --ld-path=${wrappedLld}" >> "$R/chain.txt"

        echo "== 4. Dependencies, RUNPATH and staged libraries" >> "$R/chain.txt"
        rpath=$(patchelf --print-rpath "$host")
        echo "RUNPATH: $rpath" >> "$R/chain.txt"
        case ":$rpath:" in *:'$ORIGIN':*) ;; *) echo "no \$ORIGIN on the RUNPATH" >&2; exit 1 ;; esac
        deps_ok "$host" > "$R/host-deps.txt" || { cat "$R/host-deps.txt" >&2; exit 1; }
        echo "a7_ppc_tests: every dependency resolved (host-deps.txt)" >> "$R/chain.txt"
        staged=0
        for f in "$W"/build/*.so*; do
          name=$(basename "$f")
          cmp "$f" ${rexglue-sdk}/lib/"$name"
          staged=$((staged + 1))
        done
        echo "$staged staged files, each identical to the SDK package's" >> "$R/chain.txt"
        rpath=$(patchelf --print-rpath "$W/build/librexgpu-xenos-vulkan.so")
        case ":$rpath:" in
          *:${pkgs.vulkan-loader}/lib:*) echo "staged librexgpu-xenos-vulkan.so: vulkan-loader on RUNPATH" >> "$R/chain.txt" ;;
          *) echo "staged Vulkan driver without vulkan-loader on its RUNPATH" >&2; exit 1 ;;
        esac

        echo "== 5. Catch2 cases" >> "$R/chain.txt"
        (cd "$W/build" && ./a7_ppc_tests --reporter console::out="$R/ppc-tests.txt" \
          --reporter junit::out="$R/ppc-tests-junit.xml") || {
          tail -n 40 "$R/ppc-tests.txt" >&2; exit 1; }
        tail -n 3 "$R/ppc-tests.txt" >> "$R/chain.txt"

        echo "== 6. Negative controls (P-05)" >> "$R/chain.txt"
        # One small test program is enough for the controls.
        cp "$W/bin/instr_add.bin" "$W/bin/instr_add.map" "$W/bin-small/"
        cp "$W/asm/instr_add.s" "$W/asm-small/"
        REX_LOG_FILE=false ${rexglue-sdk}/bin/rexglue recompile-tests --bin-dir="$W/bin-small" \
          --asm-dir="$W/asm-small" --output="$W/gen-small" > "$R/recompile-small.log" 2>&1
        # a. No -DREXGLUE_LLD and no ld.lld on PATH: the SDK stops the configure step.
        if configure "$W/build-nolld" "$W/gen-small" > "$R/configure-nolld.log" 2>&1; then
          echo "configure succeeded without REXGLUE_LLD" >&2; exit 1
        fi
        grep -q "ReXGlue links with lld" "$R/configure-nolld.log"
        echo "a. without REXGLUE_LLD: configure stops with the SDK's lld message" >> "$R/chain.txt"
        # b. The plain lld, outside the Nix linker wrapper: the program builds, and the
        #    dependency check refuses it.
        configure "$W/build-plain" "$W/gen-small" -DREXGLUE_LLD=${plainLld} \
          > "$R/configure-plain.log" 2>&1
        cmake --build "$W/build-plain" > "$R/build-plain.log" 2>&1
        if deps_ok "$W/build-plain/a7_ppc_tests" > "$R/plain-deps.txt" 2>&1; then
          echo "the program linked by the plain lld passed the dependency check" >&2
          cat "$R/plain-deps.txt" >&2
          exit 1
        fi
        echo "b. plain lld: dependency check refuses the program (plain-deps.txt)" >> "$R/chain.txt"
        grep -E 'not found|cannot open|error while loading' "$R/plain-deps.txt" | head -n 5 >> "$R/chain.txt" || true
        echo "  interpreter: $(patchelf --print-interpreter "$W/build-plain/a7_ppc_tests")" \
          >> "$R/chain.txt"
        runHook postBuild
      '';
      installPhase = ''
        mkdir -p "$out"
        # Reports and logs only: no generated source, object or program.
        for f in "$NIX_BUILD_TOP"/a7/report/*; do cat "$f" > "$out/$(basename "$f")"; done
        cat "$out/chain.txt"
      '';
    };

  # D-025, lot 1: the game host (app/wc2010_host.cmake) built on a synthetic private folder,
  # with no game data. tests/host-chain/make_generated.py renders the codegen templates of the
  # pinned ReXGlue source for an entrypoint and one DLL module, one made-up function each.
  # 1. Configure and build from host/, as on the owner's machine; the build never runs codegen
  #    (no `rexglue codegen` in build.ninja, and no manifest in the folder).
  # 2. Without generated code, the configure step stops and names B2.
  # 3. The executable and the module library: $ORIGIN on the RUNPATH, every dependency in the
  #    store or next to the executable, the module library next to it.
  # 4. The executable starts: the SDK modules load and the command line is parsed.
  host-synthetic-chain =
    let
      wrappedLld = "${pkgs.llvmPackages_20.bintools}/bin/ld.lld";
    in
    pkgs.llvmPackages_20.stdenv.mkDerivation {
      name = "host-synthetic-chain";
      src = self;
      nativeBuildInputs = [
        pkgs.cmake
        pkgs.ninja
        pkgs.patchelf
        (pkgs.python3.withPackages (ps: [ ps.jinja2 ]))
      ];
      buildInputs = [ rexglue-sdk ];
      hardeningDisable = [
        "fortify"
        "fortify3"
      ];
      REXGLUE_LLD = wrappedLld;
      dontUseCmakeConfigure = true;
      buildPhase = ''
        runHook preBuild
        set -euo pipefail
        W="$NIX_BUILD_TOP/host"
        R="$W/report"
        mkdir -p "$R" "$W/home"
        export HOME="$W/home"
        configure() { # <host folder> <build folder>
          cmake -S "$1" -B "$2" -G Ninja -DFIFA2010WC_SOURCE_DIR="$PWD" \
            -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER=clang++ \
            -DCMAKE_CXX_FLAGS=-march=x86-64-v2 -DREXGLUE_LLD="$REXGLUE_LLD"
        }

        echo "== 1. Synthetic private folder, configure and build" > "$R/chain.txt"
        python3 tests/host-chain/make_generated.py ${rexglue-src} "$PWD" "$W/private"
        P="$W/private/host"
        B="$P/build"
        configure "$P" "$B" > "$R/configure.log" 2>&1 || { cat "$R/configure.log" >&2; exit 1; }
        if grep -nE 'bin/rexglue[^ ]* codegen' "$B/build.ninja"; then
          echo "the host build runs codegen" >&2; exit 1
        fi
        cmake --build "$B" > "$R/build.log" 2>&1 || { tail -n 40 "$R/build.log" >&2; exit 1; }
        echo "built with no codegen step: wc2010 and libwc2010_fifadllzf.so" >> "$R/chain.txt"

        echo "== 2. No generated code: the configure step stops" >> "$R/chain.txt"
        mkdir -p "$W/empty/host"
        cp "$P/CMakeLists.txt" "$W/empty/host/"
        if configure "$W/empty/host" "$W/empty/build" > "$R/configure-empty.log" 2>&1; then
          echo "configure succeeded without generated code" >&2; exit 1
        fi
        tr -s ' \n' '  ' < "$R/configure-empty.log" | grep -qF "run the B2 code generation first"
        echo "refused: run the B2 code generation first" >> "$R/chain.txt"

        echo "== 3. RUNPATH and dependencies" >> "$R/chain.txt"
        [ -f "$B/libwc2010_fifadllzf.so" ] || { echo "the module library is not next to wc2010" >&2; exit 1; }
        interp=$(patchelf --print-interpreter "$B/wc2010")
        case "$interp" in /nix/store/*) ;; *) echo "interpreter outside the store" >&2; exit 1 ;; esac
        for f in "$B/wc2010" "$B/libwc2010_fifadllzf.so"; do
          case ":$(patchelf --print-rpath "$f"):" in *:'$ORIGIN':*) ;; *)
            echo "no \$ORIGIN on the RUNPATH of $f" >&2; exit 1 ;; esac
          deps=$("$interp" --list "$f" 2>&1) || { printf '%s\n' "$deps" >&2; exit 1; }
          if printf '%s\n' "$deps" | grep 'not found' \
             || printf '%s\n' "$deps" | grep -E '=> /' | grep -vE "=> (/nix/store/|$B/)"; then
            echo "a dependency of $f resolves outside the store and its folder" >&2; exit 1
          fi
          echo "$(basename "$f"): \$ORIGIN, every dependency in the store or next to it" >> "$R/chain.txt"
        done

        echo "== 4. Start" >> "$R/chain.txt"
        (cd "$B" && env -u LD_LIBRARY_PATH ./wc2010 --fifa2010wc-probe > "$R/start.log" 2>&1) || true
        grep -q "module 'rexkernel' loaded" "$R/start.log"
        grep -q "unknown option '--fifa2010wc-probe'" "$R/start.log"
        echo "wc2010 starts: the SDK modules load and the command line is parsed" >> "$R/chain.txt"
        runHook postBuild
      '';
      installPhase = ''
        mkdir -p "$out"
        # Reports and logs only: no generated source, object or program.
        for f in "$NIX_BUILD_TOP"/host/report/*; do cat "$f" > "$out/$(basename "$f")"; done
        cat "$out/chain.txt"
      '';
    };

  # D-015 (O3): the SDK patch series leaves XEX loading and decryption as upstream wrote
  # them. Lists every file the patches touch, and fails if one is an XEX or cryptography
  # file (src/filesystem/xex.cpp, src/kernel/xex_module.cpp, thirdparty/excrypt, ...).
  # The rule is first run on a synthetic patch that touches xex.cpp, which must be refused.
  # Whether the series applies is tested by the SDK build itself.
  sdk-patches = pkgs.runCommand "sdk-patches" { } ''
    set -euo pipefail
    mkdir -p "$out"
    touched() { sed -n -E 's@^(\+\+\+|---) [ab]/@@p' "$@" | sort -u; }
    forbidden() { grep -iE 'xex|crypt' || true; }

    printf '%s\n' 'diff --git a/src/filesystem/xex.cpp b/src/filesystem/xex.cpp' \
      '--- a/src/filesystem/xex.cpp' '+++ b/src/filesystem/xex.cpp' > negative.patch
    [ -n "$(touched negative.patch | forbidden)" ] \
      || { echo "the rule does not refuse a patch of xex.cpp"; exit 1; }

    patches=(${self}/patches/rexglue-sdk/*.patch)
    [ -f "''${patches[0]}" ] || { echo "no patch in patches/rexglue-sdk"; exit 1; }
    touched "''${patches[@]}" > "$out/touched-files.txt"
    cat "$out/touched-files.txt"
    bad=$(forbidden < "$out/touched-files.txt")
    if [ -n "$bad" ]; then
      echo "a patch touches an XEX or cryptography file (O3, D-015): $bad"
      exit 1
    fi
  '';

  # J0: the disc identification tool, tested on synthetic disc images and XEX headers made
  # at run time (no game data). The tests also check that the key and signature fields of
  # an XEX never reach a report, and that a report passes the proprietary data check.
  # It is also run on the synthetic GDFX fixture of the pinned ReXGlue source, against the
  # file names and contents ReXGlue's own test expects (cross-check of the XDVDFS reader).
  iso-identify-selftest = pkgs.runCommand "iso-identify-selftest" { REXGLUE_SRC = rexglue-src; } ''
    set -euo pipefail
    mkdir -p "$out"
    ${python}/bin/python3 -I ${self}/tools/test_iso_identify.py > "$out/selftest.txt" 2>&1 \
      || { cat "$out/selftest.txt"; exit 1; }
    tail -n 3 "$out/selftest.txt"
    grep -q '^test_rexglue_gdfx_fixture .* ok$' "$out/selftest.txt" \
      || { echo "the ReXGlue fixture cross-check did not run"; exit 1; }
    # The refusal of a source in /nix/store is also tested on a real store file.
    grep -q '^test_real_store_path_is_refused_and_left_untouched .* ok$' "$out/selftest.txt" \
      || { echo "the /nix/store refusal test did not run"; exit 1; }
    # The packaged command starts and prints its usage.
    ${iso-identify}/bin/fifa2010wc-iso-identify --help > "$out/help.txt"
  '';

  # J2 step A4: the CP-1 and CP-4 controls (tools/private_guard.py), on synthetic folders
  # only. In the build sandbox the tests run as an unprivileged user, so the full cycle
  # (preflight, a write outside the private folder, postflight) is exercised, and the
  # refusal of a private folder in /nix/store is tested on the store path of Python.
  private-guard-selftest = pkgs.runCommand "private-guard-selftest" { nativeBuildInputs = [ pkgs.git ]; } ''
    set -euo pipefail
    mkdir -p "$out"
    ${python}/bin/python3 -I ${self}/tools/test_private_guard.py > "$out/selftest.txt" 2>&1 \
      || { cat "$out/selftest.txt"; exit 1; }
    tail -n 3 "$out/selftest.txt"
    # The first three need the store, an unprivileged user and git; the last ones are the
    # systemd PrivateTmp cases of #30, including the real unreadable folder, which only runs
    # without privileges, as here in the build sandbox.
    for t in test_store_path_is_refused test_full_cycle_with_the_command_line \
             test_folder_inside_the_repository_is_refused \
             test_verified_systemd_folder_is_a_note_not_a_finding \
             test_near_names_are_ordinary_unreadable_folders \
             test_change_during_the_check_is_a_finding \
             test_unprivileged_real_unreadable_own_folder_is_a_finding \
             test_new_link_into_the_private_folder_is_found \
             test_eperm_is_a_finding \
             test_folder_on_another_file_system_is_a_finding \
             test_finds_a_mount_under_the_place \
             test_the_place_of_a_submount_is_searched_when_it_is_watched; do
      grep -q "^$t .* ok$" "$out/selftest.txt" || { echo "$t did not run"; exit 1; }
    done
    ${private-guard}/bin/fifa2010wc-private-guard --help > "$out/help.txt"
  '';

  # The crash reports of the host name host addresses; naming the guest functions behind them
  # needs the program headers of the ELF (a segment's virtual address is not its file offset)
  # and the extents of the symbols (the host compiler folds and inlines the recompiled
  # bodies). Both were got wrong by hand during J3, which is why the tool exists and why its
  # tests synthesize ELF files rather than read a build (D-025).
  symbolize-crash-selftest = pkgs.runCommand "symbolize-crash-selftest" { } ''
    set -euo pipefail
    mkdir -p "$out"
    ${python}/bin/python3 -I ${self}/tools/test_symbolize_crash.py > "$out/selftest.txt" 2>&1 \
      || { cat "$out/selftest.txt"; exit 1; }
    tail -n 3 "$out/selftest.txt"
    for t in test_an_offset_of_the_executable_segment_is_shifted \
             test_reading_a_report_offset_as_an_address_names_the_wrong_symbol \
             test_an_address_past_a_symbol_belongs_to_no_symbol \
             test_mismatch_after_a_rebuild \
             test_a_frame_inside_no_extent_says_so_instead_of_guessing; do
      grep -q "^$t .* ok$" "$out/selftest.txt" || { echo "$t did not run"; exit 1; }
    done
    ${python}/bin/python3 -I ${self}/tools/symbolize_crash.py --help > "$out/help.txt"
  '';

  # The seeds of the configuration name a function at addresses that are not always one, and
  # one such cut killed the title (report §11.7). Classifying them is what lets the chunk
  # declaration rest on evidence rather than on a guess (D-029, J3-16): its tests synthesize
  # a generated tree, one start per family.
  seed-audit-selftest = pkgs.runCommand "seed-audit-selftest" { } ''
    set -euo pipefail
    mkdir -p "$out"
    ${python}/bin/python3 -I ${self}/tools/test_seed_audit.py > "$out/selftest.txt" 2>&1 \
      || { cat "$out/selftest.txt"; exit 1; }
    tail -n 3 "$out/selftest.txt"
    for t in test_a_body_with_a_prologue_is_a_real_function \
             test_a_start_a_direct_call_names_is_a_multiple_entry \
             test_a_start_the_body_before_runs_into_is_an_internal_block \
             test_a_start_nothing_reaches_is_undetermined \
             test_a_start_without_a_body_is_a_data_island; do
      grep -q "^$t .* ok$" "$out/selftest.txt" || { echo "$t did not run"; exit 1; }
    done
    ${python}/bin/python3 -I ${self}/tools/seed_audit.py --help > "$out/help.txt"
  '';

  # Register preservation and stack balance are properties of a *chain* -- a head body and the
  # fragments that continue it -- not of a body alone: judging bodies alone raised some fifteen
  # thousand candidates on one module, almost all structural noise (D-033, C1 to C5). This runs
  # the tool's synthetic tests only; it reads no generated code and sets no threshold on any
  # module.
  chain-audit-selftest = pkgs.runCommand "chain-audit-selftest" { } ''
    set -euo pipefail
    mkdir -p "$out"
    ${python}/bin/python3 -I ${self}/tools/test_chain_audit.py > "$out/selftest.txt" 2>&1 \
      || { cat "$out/selftest.txt"; exit 1; }
    tail -n 3 "$out/selftest.txt"
    for t in test_a_balanced_function_is_not_a_candidate \
             test_a_non_volatile_register_never_restored_is_a_violation \
             test_a_frame_never_released_is_a_violation \
             test_a_chain_of_fragments_that_balances_is_a_demonstrated_false_positive \
             test_a_chain_whose_exit_is_wrong_is_a_violation \
             test_a_shared_epilogue_reached_by_a_call_is_a_tail_call_not_a_continuation \
             test_a_legitimate_tail_call_stops_the_chain \
             test_an_indirect_exit_leaves_the_chain_undetermined \
             test_an_ambiguous_attachment_is_not_a_verdict \
             test_a_closed_cycle_is_undetermined_and_does_not_hang \
             test_a_new_anomaly_a_gone_one_and_a_reclassification_are_told_apart \
             test_the_generated_tree_is_not_touched; do
      grep -q "^$t .* ok$" "$out/selftest.txt" || { echo "$t did not run"; exit 1; }
    done
    ${python}/bin/python3 -I ${self}/tools/chain_audit.py --help > "$out/help.txt"
  '';

  # A milestone the owner validated by looking at the screen is not reproducible from the
  # repository alone: the generated code comes from a B2 run over the game's own files. This
  # tool keeps that state and puts it back (D-031, J4-01), and its tests check that it never
  # copies a file of the game.
  # The real cgroup confinement test needs a systemd user session, which this sandbox has none of,
  # so it is not a flake check: it is run on the owner's machine and its result recorded in
  # docs/INCIDENTS.md. What runs here is the mocked branch, case 21 below.
  #
  # Incident INC-001 (docs/INCIDENTS.md): four shells and an input daemon outlived their session,
  # two of them waiting on a process-name pattern their own command line contained. The guard of
  # tools/harness/drive_guard.sh answers that, and this runs its 59 scenario cases. They are
  # failure-path cases on purpose: a wait with no deadline is invisible on the run that works, so
  # each case drives the guard into a state it must refuse and checks that it refuses. Three real
  # defects were found by these cases and not by reading -- setsid splitting the recorded pid, a
  # background child holding a command substitution's pipe open, and an EXIT trap inherited by a
  # subshell that then killed what the subshell had just started.
  # The decision register's two halves must agree. They did not: two new decisions were filed as
  # D-027 and D-028 while those numbers already belonged to G-5 and to the J3-01..J3-11
  # arbitrations, and nothing caught it because the summary table stopped at D-026 while the
  # sections ran to D-036 -- so the table one reads to find the next free number was itself the
  # thing that was wrong. This compares the halves, and scans every document for a citation of an
  # identifier the register does not define.
  decisions-audit = pkgs.runCommand "decisions-audit" { } ''
    set -euo pipefail
    mkdir -p "$out"
    ${python}/bin/python3 -I ${self}/tools/decisions_audit.py --selftest > "$out/selftest.txt" 2>&1 \
      || { cat "$out/selftest.txt"; exit 1; }
    grep -q "^8 passed, 0 failed$" "$out/selftest.txt" \
      || { echo "the case count changed; update this check"; cat "$out/selftest.txt"; exit 1; }
    ${python}/bin/python3 -I ${self}/tools/decisions_audit.py ${self}/docs/DECISIONS.md \
      --also ${self}/docs/INCIDENTS.md ${self}/docs/J4_DRIVE_MECHANISM.md \
             ${self}/docs/J4_DRIVE_HARNESS_OPTIONS.md ${self}/docs/ROADMAP.md \
      > "$out/register.txt" 2>&1 || { cat "$out/register.txt"; exit 1; }
    tail -n 1 "$out/register.txt"
  '';

  drive-guard-selftest =
    pkgs.runCommand "drive-guard-selftest"
      { nativeBuildInputs = [ pkgs.procps pkgs.coreutils pkgs.gnugrep pkgs.util-linux pkgs.python3 ]; } ''
        set -euo pipefail
        mkdir -p "$out"
        ${pkgs.bash}/bin/bash ${self}/tools/harness/drive_guard_test.sh > "$out/selftest.txt" 2>&1 \
          || { cat "$out/selftest.txt"; exit 1; }
        tail -n 2 "$out/selftest.txt"
        grep -q "^59 passed, 0 failed$" "$out/selftest.txt" \
          || { echo "the case count changed; update this check"; cat "$out/selftest.txt"; exit 1; }
        for c in "gives up with 124" \
                 "does not kill it" \
                 "takes its children with it" \
                 "not orphaned" \
                 "H6 no focus-gated injection" \
                 "when the game it watches stops" \
                 "matches the caller" \
                 "no wait loop built on pgrep" \
                 "no path re-enables global injection" \
                 "setting the old variable changes nothing" \
                 "reported as findings" \
                 "before the registry is open" \
                 "leaves nothing" \
                 "H1 a reused pid is refused" \
                 "H2 a reparented grandchild" \
                 "H3 a predicate that blocks" \
                 "H7 the guard claims no reserve" \
                 "H7 each registry file writes as many fields" \
                 "H8 a process with no recorded identity" \
                 "H9 a group is signalled only while its leader" \
                 "H10 a predicate that forks" \
                 "H11 a cgroup unit is recorded on disk" \
                 "H12 a survivor stays in the registry" \
                 "H13 a new session is refused" \
                 "H14 a required cgroup that cannot be created" \
                 "does not disarm the traps" \
                 "fails the spawn instead of reporting success" \
                 "registered socket is removed at cleanup" \
                 "label with a space or a slash is refused" \
                 "leaves none of the processes it spawned" \
                 "name no function the guard lacks" \
                 "R1 a single signal is refused" \
                 "R1 a group is refused when its leader" \
                 "R1 no signal is sent outside the two signalling helpers" \
                 "R1 in cgroup mode the owned scope is stopped" \
                 "R2 a stopped scope is proven stopped" \
                 "R2 an active scope keeps its entry" \
                 "R2 an unverifiable scope keeps its entry" \
                 "R2 a scope whose state cannot be read" \
                 "R3 a path that is not a socket is refused" \
                 "R3 a socket replaced since registration" \
                 "R3 the registered socket itself is removed" \
                 "R2 a unit that no longer exists counts as stopped" \
                 "R1 each signalling helper verifies the identity before it signals" \
                 "F1 a scope being deactivated is not reported as stopped" \
                 "F1 an inactive scope whose cgroup still has tasks" \
                 "F1 an unreadable or unrecognised state is unknown" \
                 "F2 a gone process whose group still has members" \
                 "F3 two spawns with the same label get different units" \
                 "F9 a symbolic link to a socket is refused" \
                 "F14 the half-written files of an interrupted cleanup" \
                 "H1 a unit name that does not resolve" \
                 "H2 a dead pid with an unresolved scope" \
                 "M3 the unit name is unique even across" \
                 "M4 in cgroup mode no process group is claimed" \
                 "L6 a dangling symlink over a registered socket" \
                 "D1 a spawn whose pid report is lost" \
                 "D2 a post-mortem sweep does nothing once the root"; do
          grep -q "^ok   .*$c" "$out/selftest.txt" || { echo "case not run: $c"; exit 1; }
        done
        # Restriction E stands in the code, not only in a document: nothing may start an input
        # H5: the refusal is the absence of the mechanism, not a flag defaulted off. Comments are
        # stripped so the guard may still explain what was withdrawn and why. The old variable name
        # is checked for as well, since it was the backdoor.
        if ${pkgs.gnused}/bin/sed 's/#.*//' ${self}/tools/harness/drive_guard.sh \
             | grep -qE 'GUARD_ALLOW_YDOTOOL|ydotoold|ydotool'; then
          echo "a path to global input injection is back in the guard"; exit 1
        fi
      '';

  milestone-selftest = pkgs.runCommand "milestone-selftest" { } ''
    set -euo pipefail
    mkdir -p "$out"
    ${python}/bin/python3 -I ${self}/tools/test_milestone.py > "$out/selftest.txt" 2>&1 \
      || { cat "$out/selftest.txt"; exit 1; }
    tail -n 3 "$out/selftest.txt"
    for t in test_a_save_copies_the_trees_and_the_binaries \
             test_it_copies_no_file_of_the_game \
             test_a_changed_binary_shows_up \
             test_a_restore_puts_the_state_back_and_keeps_the_previous_one \
             test_restoring_needs_the_confirmation; do
      grep -q "^$t .* ok$" "$out/selftest.txt" || { echo "$t did not run"; exit 1; }
    done
    ${python}/bin/python3 -I ${self}/tools/milestone.py --help > "$out/help.txt"
  '';

  # J2 step A6 (#21, docs/J2_A6_LINUX_GAPS.md): the settings of the phase B procedure
  # (docs/J2_PHASE_B_CONTROLS.md) confine what a rexglue command writes, on a synthetic disc
  # image made by the J0 test helpers (two text files, no game data). Not root (the build
  # user), umask 077, no core dump, TMPDIR, XDG folders and REX_APP_ROOT in the private
  # folder, private_guard preflight and postflight around `rexglue vfs dump`.
  # 1. As the procedure says: preflight passes, the tree and the log land in the private
  #    folder with private modes, nothing in the home folder, postflight passes.
  # 2. Without the procedure's settings: preflight refuses; the same step run anyway writes
  #    its log under the home folder, and postflight reports it.
  # 3. With umask 022: preflight refuses.
  linux-confinement =
    pkgs.runCommand "linux-confinement" { nativeBuildInputs = [ pkgs.git ]; } ''
      set -euo pipefail
      mkdir -p "$out"
      G=${private-guard}/bin/fifa2010wc-private-guard
      REX=${rexglue-sdk}/bin/rexglue
      W="$TMPDIR"
      H="$W/home"
      P="$W/private"
      mkdir -m 700 "$H" "$P"
      (cd "$P" && mkdir -m 700 iso game xex generated cache saves logs)
      ${python}/bin/python3 -I -c '
      import importlib.util, sys
      spec = importlib.util.spec_from_file_location("t", sys.argv[1])
      t = importlib.util.module_from_spec(spec)
      spec.loader.exec_module(t)
      t.write_image(sys.argv[2], {"default.txt": b"synthetic disc\n",
                                  "media": {"readme.txt": b"no game data\n"}})
      ' ${self}/tools/test_iso_identify.py "$P/iso/synthetic.iso"
      chmod a-w "$P/iso/synthetic.iso"

      # The environment of docs/J2_PHASE_B_CONTROLS.md section 2, in a subshell.
      procedure() {
        umask 077
        ulimit -c 0
        export HOME="$H" WC2010_PRIVATE_DIR="$P"
        export TMPDIR="$P/tmp" XDG_CONFIG_HOME="$P/xdg/config" XDG_DATA_HOME="$P/xdg/data"
        export XDG_CACHE_HOME="$P/xdg/cache" REX_APP_ROOT="$P/app"
        mkdir -p "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_CACHE_HOME" "$REX_APP_ROOT"
        cd "$P"
      }
      pre() {
        "$G" preflight --dest "$P/game" --game-root "$P/game" --sdk-bin ${rexglue-sdk}/bin \
          --marker "$P/logs/$1.marker"
      }
      post() {
        "$G" postflight --marker "$P/logs/$1.marker" --watch "$H" --watch "$W/outside"
      }
      mkdir -m 700 "$W/outside"

      # 1. As the procedure says.
      (
        procedure
        pre ok
        "$REX" vfs dump "$P/iso/synthetic.iso" "$P/game"
        post ok
      ) > "$out/1-procedure.txt" 2>&1 || { cat "$out/1-procedure.txt"; exit 1; }
      cat "$out/1-procedure.txt"
      [ "$(cat "$P/game/default.txt")" = "synthetic disc" ] || { echo "bad default.txt"; exit 1; }
      [ "$(cat "$P/game/media/readme.txt")" = "no game data" ] || { echo "bad readme.txt"; exit 1; }
      logs=$(find "$P/app" -name '*.log')
      [ -n "$logs" ] || { echo "no log under REX_APP_ROOT"; exit 1; }
      for f in "$P/game/default.txt" "$P/game/media/readme.txt" $logs; do
        mode=$(stat -c %a "$f")
        [ "$mode" = 600 ] || { echo "$f has mode $mode, not 600 (umask 077)"; exit 1; }
      done
      [ -z "$(find "$H" -mindepth 1)" ] || { echo "the step wrote in the home folder"; exit 1; }
      echo "1: tree and log in the private folder, mode 600, home folder untouched" \
        >> "$out/1-procedure.txt"

      # 2. Without the procedure's settings: HOME only, as in a plain shell.
      rm -rf "$P/game"/* "$P/app"
      status=0
      (
        umask 077
        ulimit -c 0
        export HOME="$H" WC2010_PRIVATE_DIR="$P"
        unset XDG_CONFIG_HOME XDG_DATA_HOME XDG_CACHE_HOME REX_APP_ROOT
        export TMPDIR="$W/outside"
        cd "$P"
        pre bad || status=$?
        echo "preflight status: $status"
        [ "$status" -eq 1 ] || exit 10
        # The marker is only written by a passing preflight: write it here, then run the
        # step anyway, as someone who ignored the refusal would.
        touch "$P/logs/bad.marker"
        sleep 1
        "$REX" vfs dump "$P/iso/synthetic.iso" "$P/game" || true
        poststatus=0
        post bad || poststatus=$?
        echo "postflight status: $poststatus"
        [ "$poststatus" -eq 1 ] || exit 11
      ) > "$out/2-without-settings.txt" 2>&1 || { cat "$out/2-without-settings.txt"; exit 1; }
      cat "$out/2-without-settings.txt"
      grep -q "REX_APP_ROOT" "$out/2-without-settings.txt" \
        || { echo "preflight did not name REX_APP_ROOT"; exit 1; }
      grep -q "file written outside the private folder: $H/.config/rexglue" \
        "$out/2-without-settings.txt" || { echo "postflight missed the log in HOME"; exit 1; }

      # 3. umask 022.
      status=0
      ( procedure; umask 022; pre umask ) > "$out/3-umask.txt" 2>&1 || status=$?
      cat "$out/3-umask.txt"
      [ "$status" -eq 1 ] && grep -q "umask is 022" "$out/3-umask.txt" \
        || { echo "preflight accepted umask 022"; exit 1; }
    '';

  # J2 step B1 (ticket #32, review of PR #33, docs/J2_B1_EXTRACTION.md):
  # tools/b1_extract.py, with no game data.
  # 1. Its unit tests, as the unprivileged build user: fake rexglue, findmnt, coredumpctl,
  #    nix and bwrap for the orchestration; the real private_guard, find, git; and the real
  #    bubblewrap for the confinement test. None may be skipped.
  # 2. The packaged command, with the real bubblewrap and the real `rexglue vfs dump`, on a
  #    synthetic XDVDFS disc image made by the J0 test helpers (text files only, two of them
  #    named like the modules), with a synthetic local J0 report.
  #    - When the sandbox can start here: prepare writes nothing; run passes, with the
  #      confinement probe, ReXGlue's node count (root included), its log in the run folder,
  #      and writes only in game/ and the run folder; a second run is refused; on a file
  #      that is not a container, rexglue fails, postflight runs and game/ stays empty.
  #    - When it cannot start (no unprivileged user namespaces): run must refuse, with
  #      sandbox-unavailable, and extract nothing.
  #    sandbox-mode.txt says which case ran.
  # Stubs, because they cannot run in the build sandbox: `nix store verify` (no daemon) and
  # coredumpctl (no journal). The core dump setting is a synthetic pipe to systemd-coredump,
  # since the handler of the build machine is not the user's, and the proof of option B
  # (D-018) is written with the tool's own functions: only rehearse on the user's machine
  # makes the real one. /tmp of the procedure is a folder of the build (--tmp-watch).
  b1-extract-selftest =
    pkgs.runCommand "b1-extract-selftest"
      {
        nativeBuildInputs = [
          pkgs.git
          pkgs.util-linux
          pkgs.bubblewrap
        ];
      }
      ''
        set -euo pipefail
        mkdir -p "$out"
        B1_REAL_BWRAP=${pkgs.bubblewrap}/bin/bwrap B1_SANDBOX_MODE_FILE="$out/sandbox-mode.txt" \
          B1_PYTHON_CLOSURE=${pkgs.closureInfo { rootPaths = [ python ]; }} \
          ${python}/bin/python3 -I ${self}/tools/test_b1_extract.py > "$out/selftest.txt" 2>&1 \
          || { cat "$out/selftest.txt"; exit 1; }
        tail -n 3 "$out/selftest.txt"
        if grep -q "skipped" "$out/selftest.txt"; then
          echo "a test was skipped: they must all run as the unprivileged build user"; exit 1
        fi
        # Each of these tests ran and passed (a docstring moves "ok" to the next line).
        ${python}/bin/python3 -I -c '
        import re, sys
        text = open(sys.argv[1]).read()
        missing = [t for t in sys.argv[2:] if not re.search(
            "^" + t + r" \([^)]*\)(\n[^\n]*)? \.\.\. ok$", text, re.M)]
        sys.exit("did not run or failed: " + ", ".join(missing) if missing else 0)
        ' "$out/selftest.txt" \
          test_run_success test_failed_dump_runs_postflight_and_deletes_nothing \
          test_marker_rules test_mount_identity_changes_are_findings \
          test_mount_table_errors_stop_everything test_mount_point_inside_the_private_folder_is_refused \
          test_folder_links_and_xdg_components_are_refused test_unsafe_parent_folder_is_refused \
          test_core_settings_and_modes test_core_dumps_and_coredumpctl_errors \
          test_rehearse_acquires_the_proof_then_run_passes test_j0_report_gates \
          test_run_needs_a_proof_of_this_boot_kernel_and_setting \
          test_proof_fails_when_the_handler_or_the_kernel_misbehaves \
          test_a_late_control_entry_is_still_found \
          test_an_entry_at_limit_one_after_the_window_is_still_a_finding \
          test_a_foreign_entry_is_never_ours_and_still_stops_the_rehearsal \
          test_an_error_in_one_control_lets_the_others_run_and_resume_finishes \
          test_an_unreadable_image_after_the_step_is_incomplete_evidence \
          test_socket_or_fifo_in_the_private_folder_is_refused test_sandbox_options \
          test_bubblewrap_given_by_name_starts_the_synthetic_crashes \
          test_real_crashes_start_with_bubblewrap_given_by_name \
          test_a_crash_refused_by_bubblewrap_is_categorized \
          test_the_owner_rehearsal_reads_as_crashes_not_started \
          test_outputs_are_categories_never_text \
          test_special_files_are_never_read_nor_waited_for \
          test_unexpected_json_gives_fixed_lines_never_a_traceback \
          test_paths_are_read_component_by_component_without_links \
          test_a_listed_file_replaced_by_a_fifo_is_not_waited_for \
          test_a_folder_opened_from_the_tree_is_surveyed_as_its_path \
          test_a_valid_closure_is_checked_and_reported test_absent_closure_refuses_everything \
          test_invalid_closure_is_refused_before_anything_starts \
          test_missing_dependency_is_refused_before_anything_starts test_sandbox_blockers \
          test_image_hash_mismatch_with_the_j0_report_stops_before_rexglue test_sandbox_failures_stop_before_the_image_is_read \
          test_summary_holds_no_free_text test_summary_validators_reject_free_text \
          test_sigterm_and_repeated_signals_finish_the_controls test_killed_supervisor_leaves_a_detectable_state_and_resume_finishes \
          test_real_sandbox_confines_the_extraction test_nothing_is_sent_anywhere \
          test_root_is_refused_before_anything test_reference_is_the_j0_report
        cat "$out/sandbox-mode.txt"
        B=${b1-extract}/bin/fifa2010wc-b1-extract
        "$B" --help > "$out/help.txt"

        W="$TMPDIR/b1"
        H="$W/home"
        P="$H/private"
        R="$H/repo"
        S="$W/stubs"
        mkdir -p "$H" "$W/tmp" "$S"
        chmod 700 "$H" "$W/tmp"
        mkdir -m 700 "$P"
        (cd "$P" && mkdir -m 700 iso game xex generated cache saves logs)
        git init -q "$R"
        echo synthetic > "$R/README"
        git -C "$R" add README
        git -C "$R" -c user.name=test -c user.email=test@example.invalid commit -q -m init
        # The stub nix: the guard's `store verify` of the SDK, and the tool's check that the
        # paths of the store closure are valid, each of them listed in the closure.
        printf '#!%s\nif [ "$1 $2 $3 $4" = "store verify --no-contents --no-trust" ]; then\n  shift 4; [ $# -gt 0 ] || exit 64\n  for p in "$@"; do grep -qxF -- "$p" %s/store-paths || exit 65; done; exit 0\nfi\n[ "$1 $2" = "store verify" ] && [ "$3" = %s ] && [ $# -eq 3 ]\n' \
          "${pkgs.bash}/bin/bash" "${b1-closure}" "${rexglue-sdk}" > "$S/nix"
        printf '#!%s\n[ "$1 $2 $3" = "--no-pager --json=short list" ] || exit 64\necho "No coredumps found." >&2\nexit 1\n' \
          "${pkgs.bash}/bin/bash" > "$S/coredumpctl"
        chmod 755 "$S/nix" "$S/coredumpctl"
        echo "|/nix/store/synthetic-systemd/lib/systemd/systemd-coredump %P %u %g %s %t %c %h" \
          > "$S/core_pattern"
        echo 2 > "$S/suid_dumpable"
        ${python}/bin/python3 -I -c '
        import hashlib, importlib.util, json, os, sys
        spec = importlib.util.spec_from_file_location("t", sys.argv[1])
        t = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(t)
        tree = {"default.xex": b"synthetic entry module, not a XEX\n",
                "fifadllzf.xex": b"synthetic second module, not a XEX\n",
                ".hidden": b"a name that starts with a dot\n",
                "media": {"a.txt": b"a\n", "sub": {"b.txt": b"b" * 5000}},
                "$SystemUpdate": {}}
        t.write_image(sys.argv[2], tree)
        modules = {name: hashlib.sha256(tree[name]).hexdigest()
                   for name in ("default.xex", "fifadllzf.xex")}
        json.dump({"source": "synthetic image of the Nix check", "files": 5,
                   "directories": 3, "modules": modules}, open(sys.argv[3], "w"))
        image = open(sys.argv[2], "rb").read()
        json.dump({"source": {"kind": "image", "size": len(image),
                              "sha256": hashlib.sha256(image).hexdigest()},
                   "disc": {"files": 5, "directories": 3},
                   "modules": [{"path": k, "sha256": v} for k, v in modules.items()]},
                  open(sys.argv[4], "w"))
        ' ${self}/tools/test_iso_identify.py "$P/iso/fifa2010wc.iso" "$W/reference.json" \
          "$P/logs/j0-identification.json"
        chmod a-w "$P/iso/fifa2010wc.iso"
        # A proof as rehearse writes it, bound to this boot, kernel and settings, and to the
        # tool, bubblewrap, Python and store closure of the packaged command (same pkgs,
        # same files).
        ${python}/bin/python3 -I -c '
        import importlib.util, os, sys, time, types
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("b1", sys.argv[1])
        b1 = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(b1)
        folder = os.path.join(sys.argv[2], "logs", "b1-rehearse-20000101T000000Z")
        os.mkdir(folder, 0o700)
        ctx = types.SimpleNamespace(args=types.SimpleNamespace(
            core_pattern_file=sys.argv[3], suid_dumpable_file=sys.argv[4], bwrap=sys.argv[5],
            store_closure=sys.argv[6]))
        identity = b1.proof_identity(ctx)
        b1.write_state(folder, {"tool_version": b1.TOOL_VERSION, "command": "rehearse",
                                "phase": "complete", "controls_clean": True,
                                "evidence_incomplete": [],
                                "core_proof": dict(identity, result="validated",
                                                   proved_at=time.time())})
        ' ${self}/tools/b1_extract.py "$P" "$S/core_pattern" "$S/suid_dumpable" \
          ${pkgs.bubblewrap}/bin/bwrap ${b1-closure}
        b1() {
          (cd "$W" && HOME="$H" WC2010_PRIVATE_DIR="$P" "$B" --repo "$R" --tmp-watch "$W/tmp" \
            --nix "$S/nix" --coredumpctl "$S/coredumpctl" --reference "$W/reference.json" \
            --core-pattern-file "$S/core_pattern" --suid-dumpable-file "$S/suid_dumpable" "$@")
        }

        # prepare writes nothing.
        b1 prepare > "$out/1-prepare.txt" || { cat "$out/1-prepare.txt"; exit 1; }
        [ "$(ls -A "$P/logs" | tr '\n' ' ')" = "b1-rehearse-20000101T000000Z j0-identification.json " ] \
          || { ls -A "$P/logs"; echo "prepare wrote"; exit 1; }

        if ! grep -q "REAL SANDBOX: available" "$out/sandbox-mode.txt"; then
          status=0
          b1 run > "$out/2-run.txt" || status=$?
          cat "$out/2-run.txt"
          [ "$status" -eq 1 ] || { echo "run must refuse without a sandbox"; exit 1; }
          grep -q "finding sandbox-unavailable" "$out/2-run.txt"
          [ -z "$(ls -A "$P/game")" ] || { echo "extracted without a sandbox"; exit 1; }
          echo "the sandbox cannot start here: run refused, nothing extracted" \
            >> "$out/sandbox-mode.txt"
          exit 0
        fi

        # rehearse, as on the owner's machine (PR #33, comment 7188564347): the packaged
        # command names bubblewrap `bwrap`, found on its PATH, and the two synthetic crashes
        # run with an empty environment. Both must start in the real sandbox and be
        # identified. No handler lists them here (stub coredumpctl), so the proof itself
        # fails, as it must; the extraction below uses the proof written above.
        status=0
        b1 rehearse > "$out/1b-rehearse.txt" || status=$?
        cat "$out/1b-rehearse.txt"
        [ "$status" -eq 1 ] || { echo "rehearse without a handler must not prove"; exit 1; }
        for fact in "control_signal 11, control_launch ok" "control_identified True" \
                    "limit_one_signal 11, limit_one_launch ok" "limit_one_identified True" \
                    "probe_checks_passed 26"; do
          grep -qF "$fact" "$out/1b-rehearse.txt" || { echo "rehearse lacks: $fact"; exit 1; }
        done
        rehearsal=$(cd "$P/logs" && ls -d b1-rehearse-2*Z | grep -v '^b1-rehearse-20000101' )
        b1 diagnose --run-folder "$rehearsal" > "$out/1c-diagnose.txt"
        cat "$out/1c-diagnose.txt"
        grep -qx "diagnosis: crashes-started" "$out/1c-diagnose.txt"
        if grep -qE -e "$W" -e "[0-9a-f]{64}" "$out/1b-rehearse.txt" "$out/1c-diagnose.txt"; then
          echo "a path or a hash reached the console"; exit 1
        fi

        # run, in the real sandbox.
        b1 run > "$out/2-run.txt" || { cat "$out/2-run.txt"; exit 1; }
        cat "$out/2-run.txt"
        run=$(echo "$P"/logs/b1-run-*)
        for line in "vfs-dump             ok       exit 0   type GDFX, nodes 9" \
                    "probe_checks_passed 26" \
                    "closure_closed True, closure_roots_covered True, closure_registered True" \
                    "proof_found True" \
                    "files: expected 5, found 5: match" \
                    "directories (root not counted): expected 3, found 3: match" \
                    "ReXGlue nodes = files + directories + root: expected 9, found 9: match" \
                    "ReXGlue container type is GDFX: match" \
                    "image sha256 = local J0 report, before and after: match" \
                    "names starting with a dot: 1 (counted)" "outcome: no finding"; do
          grep -qF "$line" "$run/summary.txt" || { echo "summary lacks: $line"; exit 1; }
        done
        if grep -qE -e "$W" -e "Source" -e "[0-9a-f]{64}" "$run/summary.txt" "$out/2-run.txt"; then
          echo "a path or a hash reached the summary"; exit 1
        fi
        grep -q "^Extracting container:" "$run/vfs-dump.stderr" \
          || { echo "the summary block of rexglue is not on its stderr"; exit 1; }
        ls "$run"/rexglue_*.log > /dev/null || { echo "no ReXGlue log in the run folder"; exit 1; }
        # Where the step wrote after the marker: game/ and the run folder, nothing else.
        find "$P" -newer "$run/b1.marker" | sed "s|^$P|\$WC2010_PRIVATE_DIR|" | sort \
          > "$out/3-written.txt"
        cat "$out/3-written.txt"
        if grep -v -E '^\$WC2010_PRIVATE_DIR/(game|logs/b1-run-[0-9TZ]+)(/|$)' "$out/3-written.txt"; then
          echo "the step wrote somewhere else than game/ and its run folder"; exit 1
        fi
        [ -z "$(find "$H" -path "$P" -prune -o -path "$R/.git" -prune -o -newer "$run/b1.marker" -print)" ] \
          || { echo "the step wrote in the home folder"; exit 1; }
        find "$P/game" -type f ! -perm 600 > "$out/modes.txt"
        [ ! -s "$out/modes.txt" ] || { cat "$out/modes.txt"; echo "a file is not private"; exit 1; }
        b1 verify > "$out/4-verify.txt" || { cat "$out/4-verify.txt"; exit 1; }

        # A second run is refused: the game folder is not empty.
        status=0
        b1 run > "$out/5-second.txt" || status=$?
        [ "$status" -eq 1 ] || { cat "$out/5-second.txt"; echo "a second run must stop"; exit 1; }
        grep -q "finding game-not-empty" "$out/5-second.txt"

        # A file that is not a container: rexglue fails, postflight runs, nothing is left.
        chmod u+w "$P/iso/fifa2010wc.iso"
        echo "not a container" > "$P/iso/fifa2010wc.iso"
        chmod a-w "$P/iso/fifa2010wc.iso"
        ${python}/bin/python3 -I -c '
        import hashlib, json, sys
        report = json.load(open(sys.argv[1]))
        image = open(sys.argv[2], "rb").read()
        report["source"].update(size=len(image), sha256=hashlib.sha256(image).hexdigest())
        json.dump(report, open(sys.argv[1] + ".new", "w"))
        ' "$P/logs/j0-identification.json" "$P/iso/fifa2010wc.iso"
        mv "$P/logs/j0-identification.json.new" "$P/logs/j0-identification.json"
        rm -r "$P/game" "$run"
        mkdir -m 700 "$P/game"
        status=0
        b1 run > "$out/6-failure.txt" || status=$?
        cat "$out/6-failure.txt"
        [ "$status" -eq 1 ] || { echo "a failed extraction must be a finding"; exit 1; }
        grep -q "^  vfs-dump  *finding  exit 1" "$out/6-failure.txt"
        grep -q "finding dump-failed (x1)" "$out/6-failure.txt"
        grep -q "^  postflight  *ok  *exit 0" "$out/6-failure.txt"
        [ -z "$(ls -A "$P/game")" ] || { echo "the failed extraction left files"; exit 1; }
      '';

  # J2 step A5: the codegen manifest template and tools/private_project.py, on synthetic
  # private folders only. The unit tests check the template (relative paths, no game data,
  # pinned SDK) and the init and check commands. Then ReXGlue's own parser reads the copy
  # made by init, in a synthetic private folder that holds no XEX: it must name the project
  # and its module, report no unknown key, resolve the entry XEX inside the private folder,
  # and stop there, before reading any XEX, without writing a file. Its log file is off and
  # its app root is in the build folder.
  # J2, step B2 (docs/J2_B2_COMPATIBILITY.md): the B2 profile of the step engine. Its tests,
  # with the real bubblewrap; then the packaged command runs the real `rexglue codegen` in
  # the real sandbox, on a synthetic private folder. game/ holds two text files named like
  # the modules, not XEX files: ReXGlue refuses them at their first bytes, before decoding
  # anything. No game data is used or produced.
  b2-codegen-selftest =
    pkgs.runCommand "b2-codegen-selftest"
      {
        nativeBuildInputs = [
          pkgs.git
          pkgs.util-linux
          pkgs.bubblewrap
        ];
      }
      ''
        set -euo pipefail
        mkdir -p "$out"
        B1_REAL_BWRAP=${pkgs.bubblewrap}/bin/bwrap B1_SANDBOX_MODE_FILE="$out/sandbox-mode.txt" \
          B1_PYTHON_CLOSURE=${pkgs.closureInfo { rootPaths = [ python ]; }} \
          ${python}/bin/python3 -I ${self}/tools/test_b2_codegen.py > "$out/selftest.txt" 2>&1 \
          || { cat "$out/selftest.txt"; exit 1; }
        tail -n 3 "$out/selftest.txt"
        if grep -q "skipped" "$out/selftest.txt"; then
          echo "a test was skipped: they must all run as the unprivileged build user"; exit 1
        fi
        ${python}/bin/python3 -I -c '
        import re, sys
        text = open(sys.argv[1]).read()
        missing = [t for t in sys.argv[2:] if not re.search(
            "^" + t + r" \([^)]*\)(\n[^\n]*)? \.\.\. ok$", text, re.M)]
        sys.exit("did not run or failed: " + ", ".join(missing) if missing else 0)
        ' "$out/selftest.txt" \
          test_prepare_passes_and_writes_nothing test_game_must_be_the_pb1_tree \
          test_manifest_outputs_and_test_config test_run_success \
          test_unresolved_calls_fail_c21_and_stay_local test_a_partial_log_is_refused_not_counted \
          test_changes_to_inputs_and_outputs_are_findings test_the_proof_is_per_profile \
          test_killed_supervisor_can_be_resumed test_real_sandbox_keeps_game_read_only \
          test_probe_checks_of_b2 test_unreadable_entries_are_findings \
          test_transitive_includes_are_inventoried_and_listed_by_codegen \
          test_inputs_must_stay_in_config_and_be_valid \
          test_an_include_changed_between_prepare_and_the_step_stops_it \
          test_changes_during_the_step_are_findings \
          test_codegen_inputs_are_checked_against_the_inventory \
          test_an_empty_or_truncated_log_after_exit_0_is_refused \
          test_success_needs_a_complete_generation \
          test_a_module_changed_at_constant_size_and_mtime_is_seen \
          test_inventory_sees_content_identity_and_errors \
          test_survey_tree_is_unchanged_without_listing test_depfile_and_stamp_formats \
          test_a_table_base_in_any_consumed_configuration_blocks_run \
          test_a_time_out_above_two_hours_is_refused \
          test_resources_are_recorded_without_a_claimed_need \
          test_the_log_level_is_info_and_local \
          test_the_staged_configuration_of_c_a_passes_prepare \
          test_g3_is_checked_at_each_prepare test_the_autofix_overlay_is_counted_and_checked \
          test_each_stage_of_a_failure_is_named test_markers_phases_and_families_are_counted \
          test_a_success_reads_as_finished test_missing_partial_and_unknown_outputs \
          test_links_fifos_sockets_and_folders_are_not_read \
          test_an_error_followed_by_progress_is_not_taken_for_the_failure \
          test_state_and_report_of_unexpected_types test_a_rehearsal_folder_and_other_steps \
          test_the_scan_is_bounded test_the_entry_of_a_millicode_reason_is_located \
          test_provenances_layers_and_the_entry_in_effect \
          test_keys_and_entries_are_read_as_codegen_reads_them \
          test_the_configuration_is_read_with_the_protections \
          test_changes_missing_log_cut_reason_and_no_entry \
          test_other_reasons_are_not_correlated \
          test_no_conclusion_without_an_established_correlation \
          test_the_inputs_are_those_surveyed \
          test_a_failure_before_validate_measures_nothing \
          test_the_summary_of_stderr_is_checked_against_the_log \
          test_c21_is_measured_only_on_a_complete_stderr_for_every_module \
          test_a_failure_after_the_validation_is_measured \
          test_an_inconsistent_stderr_measures_nothing \
          test_the_sequence_of_the_sdk_is_measured test_anything_else_is_inconsistent \
          test_findings_are_classified_by_place_nature_and_time \
          test_a_consistent_record_of_known_paths_is_concluded_on_now_only \
          test_the_time_of_each_change_is_placed_in_the_window \
          test_the_record_must_match_the_report test_a_name_with_a_line_break_is_ambiguous \
          test_an_incomplete_check_index_or_output_concludes_nothing \
          test_repeated_identities_and_links_are_counted \
          test_a_shared_identity_is_signalled_even_on_a_partial_record \
          test_an_alias_of_the_private_folder_is_signalled \
          test_a_run_without_written_outside_finding_is_told_so \
          test_every_path_must_be_external_for_a_conclusion \
          test_the_walk_counts_and_follows_no_link \
          test_the_limit_counts_folders_and_the_depth_is_bounded \
          test_changes_and_replacements_during_the_walk_are_seen \
          test_the_folder_is_reached_from_the_root_and_checked_again \
          test_a_mount_of_the_same_file_system_is_not_walked \
          test_refused_entries_count_towards_the_limit \
          test_a_folder_on_another_file_system_is_not_walked \
          test_each_refusal_of_parse_log_has_its_category \
          test_the_lines_of_the_log_are_counted_by_family \
          test_the_same_refusal_is_reproduced_without_disclosure \
          test_a_refusal_is_not_reproduced_without_the_same_record \
          test_a_global_refusal_comes_before_the_lines \
          test_a_log_larger_than_the_scan_is_partial \
          test_an_unreadable_log_reproduces_nothing \
          test_messages_of_the_builder_block_c21_after_a_measured_validation \
          test_without_them_the_count_is_a_measured_zero \
          test_a_validation_not_proved_keeps_them_a_lower_bound \
          test_with_a_failed_validation_the_log_is_refused \
          test_the_kept_run_is_measured_now_apart_from_its_report \
          test_a_record_that_is_not_reproduced_is_not_measured \
          test_another_refusal_in_the_record_is_not_reproduced \
          test_a_log_refused_under_d024_stays_not_measured \
          test_a_clean_kept_run_is_met_now \
          test_a_stopped_write_keeps_what_it_saw_as_a_minimum \
          test_messages_read_before_a_refusal_stay_a_minimum \
          test_a_record_under_d024_is_replayed_with_d024 \
          test_an_invalid_or_contradictory_record_is_not_measured \
          test_outputs_changed_between_the_reads_are_not_measured \
          test_each_line_has_its_family test_a_partial_or_absent_log_is_told \
          test_lines_in_no_form_or_of_an_unknown_level_are_told \
          test_address_values_come_from_strict_families_only \
          test_the_whole_decision_of_the_record_is_replayed \
          test_no_zero_of_the_validation_without_its_measure \
          test_an_incomplete_validation_records_minimums_only
        cat "$out/sandbox-mode.txt"
        B=${b2-codegen}/bin/fifa2010wc-b2-codegen
        "$B" --help > "$out/help.txt"

        W="$TMPDIR/b2"
        H="$W/home"
        P="$H/private"
        R="$H/repo"
        S="$W/stubs"
        mkdir -p "$H" "$W/tmp" "$S"
        chmod 700 "$H" "$W/tmp"
        mkdir -m 700 "$P"
        (cd "$P" && mkdir -m 700 iso game xex generated generated/default generated/fifadllzf \
          project project/config cache saves logs)
        echo "synthetic disc image, no game data" > "$P/iso/fifa2010wc.iso"
        chmod a-w "$P/iso/fifa2010wc.iso"
        printf 'synthetic entry module, not a XEX\n' > "$P/game/default.xex"
        printf 'synthetic second module, not a XEX\n' > "$P/game/fifadllzf.xex"
        mkdir -m 700 "$P/game/media"
        printf 'a\n' > "$P/game/media/a.txt"
        git init -q "$R"
        echo synthetic > "$R/README"
        git -C "$R" add README
        git -C "$R" -c user.name=test -c user.email=test@example.invalid commit -q -m init
        printf '#!%s\nif [ "$1 $2 $3 $4" = "store verify --no-contents --no-trust" ]; then\n  shift 4; [ $# -gt 0 ] || exit 64\n  for p in "$@"; do grep -qxF -- "$p" %s/store-paths || exit 65; done; exit 0\nfi\n[ "$1 $2" = "store verify" ] && [ "$3" = %s ] && [ $# -eq 3 ]\n' \
          "${pkgs.bash}/bin/bash" "${b1-closure}" "${rexglue-sdk}" > "$S/nix"
        printf '#!%s\n[ "$1 $2 $3" = "--no-pager --json=short list" ] || exit 64\necho "No coredumps found." >&2\nexit 1\n' \
          "${pkgs.bash}/bin/bash" > "$S/coredumpctl"
        chmod 755 "$S/nix" "$S/coredumpctl"
        echo "|/nix/store/synthetic-systemd/lib/systemd/systemd-coredump %P %u %g %s %t %c %h" \
          > "$S/core_pattern"
        echo 2 > "$S/suid_dumpable"
        # The private copy of the A5 template, the test reference of game/, a B2 proof as
        # rehearse writes it, and a synthetic clone of project A, with its layout at the
        # commit of option C-a and made-up addresses (D-021).
        ${python}/bin/python3 -I -c '
        import hashlib, importlib.util, json, os, sys, time, types
        sys.dont_write_bytecode = True
        tools, private, pattern, suid, bwrap, closure, reference = sys.argv[1:8]
        def load(name):
            spec = importlib.util.spec_from_file_location(name, os.path.join(tools, name + ".py"))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
        b1, b2 = load("b1_extract"), load("b2_codegen")
        profile = b2.make_profile(b1, load("address_compare"), load("private_project"))
        template = open(os.path.join(tools, "..", "config", "private-template",
                                     "wc2010_manifest.toml")).read()
        with open(os.path.join(private, "project", "wc2010_manifest.toml"), "w") as f:
            f.write(template)
        source = os.path.join(os.path.dirname(reference), "project-a")
        manifest_a = ("[project]\nname = \"fifawc10\"\n\n[entrypoint]\n"
                      "file_path = \"../out/game-files/default.xex\"\nincludes = [")
        files = {
            "pc/fifawc10_manifest.toml": manifest_a +
                "\"config/codegen_options.toml\", \"config/default.toml\", "
                "\"config/default_pointers.toml\"]\n\n[[modules]]\n"
                "guest_path = \"fifadllzf.xex\"\n"
                "file_path = \"../out/game-files/fifadllzf.xex\"\nincludes = ["
                "\"config/codegen_options.toml\", \"config/fifadllzf.toml\", "
                "\"config/fifadllzf_pointers.toml\"]\n",
            "pc/config/codegen_options.toml": "\n",
            "pc/config/default.toml":
                "function_table_base = 0x8C100000\n[functions]\n0x82000010 = {}\n",
            "pc/config/default_pointers.toml": "[functions]\n0x82000020 = {}\n",
            "pc/config/fifadllzf.toml":
                "setjmp_address = 0x82100000\nlongjmp_address = 0x82100040\n",
            "pc/config/fifadllzf_pointers.toml": "\n",
            "pc/fixes/boot_fixes.cpp": "// synthetic fix, never staged\n"}
        for rel, text in files.items():
            os.makedirs(os.path.dirname(os.path.join(source, rel)), exist_ok=True)
            with open(os.path.join(source, rel), "w") as f:
                f.write(text)
        modules = {}
        for name in ("default.xex", "fifadllzf.xex"):
            with open(os.path.join(private, "game", name), "rb") as f:
                modules[name] = hashlib.sha256(f.read()).hexdigest()
        json.dump({"files": 3, "directories": 1, "modules": modules}, open(reference, "w"))
        folder = os.path.join(private, "logs", "b2-rehearse-20000101T000000Z")
        os.mkdir(folder, 0o700)
        ctx = types.SimpleNamespace(profile=profile, args=types.SimpleNamespace(
            core_pattern_file=pattern, suid_dumpable_file=suid, bwrap=bwrap,
            store_closure=closure))
        identity = b1.proof_identity(ctx)
        b1.write_state(folder, {"tool_version": b1.TOOL_VERSION, "command": "rehearse",
                                "phase": "complete", "controls_clean": True,
                                "evidence_incomplete": [],
                                "core_proof": dict(identity, result="validated",
                                                   proved_at=time.time())})
        ' ${self}/tools "$P" "$S/core_pattern" "$S/suid_dumpable" ${pkgs.bubblewrap}/bin/bwrap \
          ${b1-closure} "$W/reference.json"
        # Option C-a, through the packaged command: the files project A's manifest includes,
        # copied from git objects of the pinned commit into project/config/, and named.
        A="$W/project-a"
        git -C "$A" init -q
        git -C "$A" add -A
        git -C "$A" -c user.name=test -c user.email=test@example.invalid commit -q -m synthetic
        C=$(git -C "$A" rev-parse HEAD)
        (cd "$W" && HOME="$H" ${private-project}/bin/fifa2010wc-private-project \
          --private-dir "$P" --repo "$R" stage-config --source "$A" --commit "$C") \
          > "$out/0-stage-config.txt" || { cat "$out/0-stage-config.txt"; exit 1; }
        cat "$out/0-stage-config.txt"
        grep -q "5 files copied into project/config/, unmodified but one" "$out/0-stage-config.txt"
        grep -q "G-3: config/default.toml is the pinned file without its line 1" \
          "$out/0-stage-config.txt"
        [ "$(ls -A "$P/project" | tr '\n' ' ')" = "config wc2010_manifest.toml " ] \
          && [ ! -e "$P/project/config/fixes" ] \
          || { ls -A "$P/project"; echo "stage-config wrote elsewhere"; exit 1; }
        # G-3, byte for byte: the test copy is the original less its first line, only.
        tail -n +2 "$P/project/config/original/default.toml" | cmp - "$P/project/config/default.toml"
        git -C "$A" show "$C:pc/config/default.toml" | cmp - "$P/project/config/original/default.toml"

        b2() {
          (cd "$W" && HOME="$H" WC2010_PRIVATE_DIR="$P" "$B" --repo "$R" --tmp-watch "$W/tmp" \
            --nix "$S/nix" --coredumpctl "$S/coredumpctl" --reference "$W/reference.json" \
            --core-pattern-file "$S/core_pattern" --suid-dumpable-file "$S/suid_dumpable" "$@")
        }

        # prepare writes nothing.
        b2 prepare > "$out/1-prepare.txt" || { cat "$out/1-prepare.txt"; exit 1; }
        [ "$(ls -A "$P/logs" | tr '\n' ' ')" = "b2-rehearse-20000101T000000Z " ] \
          || { ls -A "$P/logs"; echo "prepare wrote"; exit 1; }
        for fact in "game_files 3, game_directories 1, game_anomalies 0, game_modules_match True" \
                    "output_folders 2, output_folders_empty True, project_entries_ok True" \
                    "config_files 5, binary_config_files 5, shared_config_files 0, config_tree_files 6" \
                    "config_unused_files 1, include_depth 1" \
                    "include_depth 1, hook_files 0, template_dirs 0, function_entries 2, crt_entries 2" \
                    "table_base_settings 0, timeout_seconds 7200, g3_original_present True, g3_derogation_ok True" \
                    "resources            ok                memory_total_mib " \
                    "closure_closed True, closure_roots_covered True, closure_registered True"; do
          grep -qF "$fact" "$out/1-prepare.txt" || { echo "prepare lacks: $fact"; exit 1; }
        done

        if ! grep -q "REAL SANDBOX: available" "$out/sandbox-mode.txt"; then
          status=0
          b2 run > "$out/2-run.txt" || status=$?
          cat "$out/2-run.txt"
          [ "$status" -eq 1 ] || { echo "run must refuse without a sandbox"; exit 1; }
          grep -q "finding sandbox-unavailable" "$out/2-run.txt"
          [ -z "$(ls -A "$P/generated/default")$(ls -A "$P/generated/fifadllzf")" ] \
            || { echo "generated without a sandbox"; exit 1; }
          echo "the sandbox cannot start here: run refused, nothing generated" \
            >> "$out/sandbox-mode.txt"
          exit 0
        fi

        # run: the real rexglue codegen in the real sandbox. It reads the private copy and
        # refuses the synthetic modules ("Unknown module magic"): exit status 1, C2.1 not met,
        # and nothing written but its log.
        status=0
        b2 run > "$out/2-run.txt" || status=$?
        cat "$out/2-run.txt"
        [ "$status" -eq 1 ] || { echo "the synthetic modules must make codegen fail"; exit 1; }
        run=$(echo "$P"/logs/b2-run-*)
        for line in "probe_checks 30, probe_checks_passed 30, probe_failed_checks -" \
                    "proof_found True" \
                    "game_entries_hashed 3" \
                    "codegen              finding  exit 1" \
                    "finding codegen-failed (x1)" \
                    "game/ unchanged (content, metadata and identity of every entry; PB-1 figures): match" \
                    "configuration inputs unchanged (project/config/, project/): match" \
                    "manifest changed only by its sdk_version line: match" \
                    "codegen exit status: expected 0, found 1: DIFFERS" \
                    "codegen-reason       ok                codegen_reason entry-load, codegen_stage modules, failure_line one, complete, stderr_sequence consistent" \
                    "codegen reason (stderr): entry-load, stage modules, Failed line one, complete" \
                    "c21                  finding           modules_measured 0, validation_measured False, builder_measured False, c21_measured False, c21_met False" \
                    "finding c21-not-measured (x1)" \
                    "validation measured (D-023, every module known from a complete stderr): no, 0 of 2 modules" \
                    "C2.1 measured (the validation, D-023, and every message of the code builder, D-024): no" \
                    "unresolved calls: not measured" \
                    "millicode errors: not measured" \
                    "diagnostics on configured entries: not measured" \
                    "messages of the code builder (D-024, each one blocks C2.1): not measured" \
                    "C2.1 met: no" \
                    "generation complete (every listed output, every kind, the entry files, the log summary): no" \
                    "B2 result for PB-2 (C2.1 met and generation complete): no" \
                    "decision: this tool does not declare PB-2"; do
          grep -qF "$line" "$run/summary.txt" || { echo "summary lacks: $line"; exit 1; }
        done
        # S-2: no module was validated, so no count is shown as a measured zero.
        if grep -qE "(calls|errors): expected 0, found 0" "$run/summary.txt"; then
          echo "a count that was not measured is shown as a zero"; exit 1
        fi
        grep -q "Unknown module magic" "$run/codegen.log" \
          || { echo "codegen did not read the synthetic module"; exit 1; }
        if grep -qE -e "$W" -e "[0-9a-f]{64}" -e "0x8" "$run/summary.txt" "$out/2-run.txt"; then
          echo "a path, a hash or an address reached the summary"; exit 1
        fi
        [ -z "$(ls -A "$P/generated/default")$(ls -A "$P/generated/fifadllzf")" ] \
          || { echo "codegen wrote outputs for the synthetic modules"; exit 1; }
        find "$P" -newer "$run/b2.marker" | sed "s|^$P|\$WC2010_PRIVATE_DIR|" | sort \
          > "$out/3-written.txt"
        cat "$out/3-written.txt"
        if grep -v -E '^\$WC2010_PRIVATE_DIR/(logs/b2-run-[0-9TZ]+|app|tmp|xdg)(/|$)' \
            "$out/3-written.txt"; then
          echo "the step wrote somewhere else than its run folder"; exit 1
        fi
        [ -z "$(find "$H" -path "$P" -prune -o -path "$R/.git" -prune -o -newer "$run/b2.marker" -print)" ] \
          || { echo "the step wrote in the home folder"; exit 1; }
        [ -z "$(ls /dev/shm | grep xenia_memory || true)" ] \
          || { echo "a guest memory object is left in /dev/shm"; exit 1; }

        # diagnose (issue #32, comment 7244754494; PR #36, review 7245422818): read only, on
        # the run folder the real codegen left. It must read the stage of its failure on the
        # one complete Failed line, give the stage reached as a lower bound, show no path,
        # address or value, and write nothing.
        touch "$TMPDIR/diagnose.marker"
        b2 diagnose --run-folder "$(basename "$run")" > "$out/4-diagnose.txt" \
          || { cat "$out/4-diagnose.txt"; exit 1; }
        cat "$out/4-diagnose.txt"
        for line in "  codegen exit status      1" \
                    "  failure reason           entry-load (stage modules), status NOT_IMPLEMENTED" \
                    "  log errors by family     manifest 0, runtime 0, modules 1, analysis 0, write 0, unclassified 0" \
                    "  failure line             one, complete" \
                    "  binaries loaded          0 of 2" \
                    "  stage reached            at least runtime" \
                    "  later stages             no marker of a later stage on a complete stderr" \
                    "  stage of the failure     modules" \
                    "  presumed stage           none: the stage is read on a complete Failed line" \
                    "codegen diagnosis: stage modules (from the Failed line), reason entry-load; the cause is not known from these outputs" \
                    "config correlation: not applicable to the reason entry-load" \
                    "postflight: no written-outside finding in the report" \
                    "c21 log refusal: none in the report"; do
          grep -qxF "$line" "$out/4-diagnose.txt" || { echo "diagnose lacks: $line"; exit 1; }
        done
        # D-024: measured now on the run folder of the real codegen, which returned 1 before
        # its validation: not measured, and its report is left as it was.
        grep -q "^C2.1 under D-024: not measured now: .*the run did not return 0" \
          "$out/4-diagnose.txt" || { echo "diagnose measured C2.1 now"; exit 1; }
        # Comment 7278576962: the E and W lines of the real log, by family, counts only.
        grep -q "^  E and W lines  .* complete$" "$out/4-diagnose.txt" \
          || { echo "diagnose lacks the E and W lines"; exit 1; }
        if grep -qE -e "/" -e "0x" -e "[0-9A-Fa-f]{8}" -e "xex|wc2010|game:" "$out/4-diagnose.txt"; then
          echo "diagnose showed a path, an address, a name or a value"; exit 1
        fi
        [ -z "$(find "$W" -newer "$TMPDIR/diagnose.marker" -print)" ] \
          || { find "$W" -newer "$TMPDIR/diagnose.marker"; echo "diagnose wrote"; exit 1; }

        # M-1 (D-022), through the packaged command, on the same run folder, under the name
        # of the run of the mandate, the only one the tool accepts: its reason is not
        # millicode-config, so the check refuses, shows nothing private and writes nothing,
        # even when --apply is asked.
        mv "$run" "$P/logs/b2-run-20261128T194208Z"
        for mode in "" --apply; do
          touch "$TMPDIR/m1.marker"
          status=0
          (cd "$W" && HOME="$H" WC2010_PRIVATE_DIR="$P" ${b2-m1}/bin/fifa2010wc-b2-m1 \
            --repo "$R" --source "$A" --commit "$C" --run-folder b2-run-20261128T194208Z \
            --module 1 --include 3 $mode) > "$out/5-m1$mode.txt" 2>&1 || status=$?
          cat "$out/5-m1$mode.txt"
          [ "$status" -eq 1 ] || { echo "M-1 must refuse another reason"; exit 1; }
          grep -q "^M-1: refused: the reason of the run is not millicode-config" \
            "$out/5-m1$mode.txt" || { echo "M-1 did not name its refusal"; exit 1; }
          if grep -qE -e "/" -e "0x" -e "[0-9A-Fa-f]{8}" -e "xex|wc2010|game:" \
              "$out/5-m1$mode.txt"; then
            echo "M-1 showed a path, an address, a name or a value"; exit 1
          fi
          [ -z "$(find "$W" -newer "$TMPDIR/m1.marker" -print)" ] \
            || { find "$W" -newer "$TMPDIR/m1.marker"; echo "M-1 wrote"; exit 1; }
        done
      '';

  # J2, step B2, the derogation M-1 (D-022, docs/J2_B2_M1.md): its tests, on a synthetic
  # clone of project A staged by the real stage-config and synthetic run folders; then the
  # packaged command answers --help. No game data is used or produced.
  b2-m1-selftest =
    pkgs.runCommand "b2-m1-selftest"
      {
        nativeBuildInputs = [
          pkgs.git
          pkgs.util-linux
          pkgs.bubblewrap
        ];
      }
      ''
        set -euo pipefail
        mkdir -p "$out"
        B1_REAL_BWRAP=${pkgs.bubblewrap}/bin/bwrap B1_SANDBOX_MODE_FILE="$out/sandbox-mode.txt" \
          B1_PYTHON_CLOSURE=${pkgs.closureInfo { rootPaths = [ python ]; }} \
          ${python}/bin/python3 -I ${self}/tools/test_b2_m1.py > "$out/selftest.txt" 2>&1 \
          || { cat "$out/selftest.txt"; exit 1; }
        tail -n 3 "$out/selftest.txt"
        if grep -q "skipped" "$out/selftest.txt"; then
          echo "a test was skipped: they must all run as the unprivileged build user"; exit 1
        fi
        ${python}/bin/python3 -I -c '
        import re, sys
        text = open(sys.argv[1]).read()
        missing = [t for t in sys.argv[2:] if not re.search(
            "^" + t + r" \([^)]*\)(\n[^\n]*)? \.\.\. ok$", text, re.M)]
        sys.exit("did not run or failed: " + ", ".join(missing) if missing else 0)
        ' "$out/selftest.txt" \
          test_check_is_ready_and_writes_nothing \
          test_apply_removes_one_line_and_keeps_everything_else \
          test_repetition_is_refused_and_writes_nothing \
          test_parameters_outside_the_mandate_are_refused test_refusals_write_nothing \
          test_a_removal_by_hand_is_refused_even_of_the_seed_of_the_reason \
          test_a_change_of_any_element_of_the_proof_is_refused \
          test_a_second_removal_is_refused_by_every_check \
          test_no_second_removal_after_a_restoration \
          test_a_change_before_the_exchange_is_exchanged_back_and_kept \
          test_a_failed_write_before_the_exchange_leaves_nothing \
          test_a_journal_that_cannot_start_writes_nothing \
          test_an_undoing_that_fails_is_not_called_a_rollback \
          test_errors_after_the_exchange_are_interrupted_until_restored \
          test_an_interruption_is_seen_by_every_check_and_restored test_the_lock_is_common \
          test_restore_after_apply_keeps_every_trace \
          test_a_restoration_never_overwrites_a_change_of_another_process \
          test_a_restoration_that_stops_is_resumed \
          test_stage_config_checks_and_never_overwrites \
          test_one_whole_seed_line_and_nothing_else \
          test_the_reader_checks_the_file_before_and_after \
          test_the_patterns_of_the_reason_are_those_of_b2
        ${b2-m1}/bin/fifa2010wc-b2-m1 --help > "$out/help.txt"
        grep -q -- "--apply" "$out/help.txt" && grep -q -- "--restore" "$out/help.txt"
      '';

  # D-025, lot 3: the autofix overlay tool on a synthetic private folder (made-up addresses).
  b2-autofix-selftest = pkgs.runCommand "b2-autofix-selftest" { } ''
    set -euo pipefail
    mkdir -p "$out"
    ${python}/bin/python3 -I ${self}/tools/test_b2_autofix.py -v > "$out/selftest.txt" 2>&1 \
      || { cat "$out/selftest.txt"; exit 1; }
    tail -n 3 "$out/selftest.txt"
    for t in test_seed_adds_one_start_per_new_target_and_names_the_overlays \
             test_the_checks_of_stage_config_accept_it_and_nothing_else \
             test_a_second_seed_on_the_same_run_adds_nothing test_a_dry_run_writes_nothing \
             test_drop_restores_the_includes_and_keeps_the_files \
             test_overlay_content_outside_the_format_is_refused \
             test_an_output_folder_without_its_code_range_refuses \
             test_a_run_name_that_is_not_a_b2_run_is_refused; do
      grep -q "^$t .* ok$" "$out/selftest.txt" || { echo "$t did not run"; exit 1; }
    done
  '';

  private-project-selftest =
    pkgs.runCommand "private-project-selftest" { nativeBuildInputs = [ pkgs.git ]; } ''
      set -euo pipefail
      mkdir -p "$out"
      ${python}/bin/python3 -I ${self}/tools/test_private_project.py > "$out/selftest.txt" 2>&1 \
        || { cat "$out/selftest.txt"; exit 1; }
      tail -n 3 "$out/selftest.txt"
      for t in test_repository_template_passes test_template_with_an_address_is_refused \
               test_init_refuses_a_folder_that_fails_cp1_and_writes_nothing \
               test_link_out_of_the_private_folder_is_refused \
               test_init_refuses_a_project_link_and_writes_nothing_outside \
               test_init_stops_on_a_link_put_in_place_during_init \
               test_template_paths_that_leave_the_private_root_are_refused_before_install \
               test_init_refuses_a_template_replaced_by_a_clean_one_after_reading \
               test_stage_config_copies_the_pinned_files_and_names_them \
               test_g3_removes_one_line_and_nothing_else test_g3_refuses_what_it_does_not_cover \
               test_stage_config_refusals_write_nothing test_stage_config_never_overwrites \
               test_stage_config_needs_the_private_copy; do
        grep -q "^$t .* ok$" "$out/selftest.txt" || { echo "$t did not run"; exit 1; }
      done
      ${private-project}/bin/fifa2010wc-private-project template > "$out/template.txt"
      cat "$out/template.txt"

      P="$TMPDIR/private"
      mkdir -m 700 "$P"
      (cd "$P" && mkdir -m 700 iso game xex generated cache saves logs)
      ${private-project}/bin/fifa2010wc-private-project --private-dir "$P" init > "$out/init.txt"
      cat "$out/init.txt"
      M="$P/project/wc2010_manifest.toml"
      cmp "$M" ${self}/config/private-template/wc2010_manifest.toml

      W="$TMPDIR/rex"
      mkdir -p "$W/app" "$W/home" "$W/tmp"
      touch "$W/marker"
      status=0
      (cd "$W" && env -i PATH="$PATH" HOME="$W/home" TMPDIR="$W/tmp" XDG_CONFIG_HOME="$W/home" \
        XDG_DATA_HOME="$W/home" XDG_CACHE_HOME="$W/home" REX_APP_ROOT="$W/app" \
        REX_LOG_FILE=false ${rexglue-sdk}/bin/rexglue codegen "$M") > "$out/rexglue.txt" 2>&1 \
        || status=$?
      cat "$out/rexglue.txt"
      [ "$status" -ne 0 ] || { echo "codegen must stop: the folder holds no XEX"; exit 1; }
      grep -q "Project:  wc2010" "$out/rexglue.txt" || { echo "project not read"; exit 1; }
      grep -q "Modules:  1 DLL" "$out/rexglue.txt" || { echo "module not read"; exit 1; }
      grep -qF "Entrypoint XEX not found: $P/project/../game/default.xex" "$out/rexglue.txt" \
        || { echo "the entry XEX does not resolve to game/default.xex"; exit 1; }
      if grep -q "unknown key" "$out/rexglue.txt"; then
        echo "ReXGlue reports an unknown key in the template"; exit 1
      fi
      cmp "$M" ${self}/config/private-template/wc2010_manifest.toml
      written=$(find "$P" "$W" -newer "$W/marker" ! -path "$W/marker")
      [ -z "$written" ] || { echo "codegen wrote: $written"; exit 1; }
      if ls /dev/shm 2>/dev/null | grep -q '^xenia_memory_'; then
        echo "a guest memory object is left in /dev/shm"; exit 1
      fi
      echo "ReXGlue read the template copy and wrote nothing" >> "$out/rexglue.txt"

      # P-40: with project/ a link to a folder outside the private folder, init must refuse
      # before writing anything, through the packaged command.
      L="$TMPDIR/linked"
      E="$TMPDIR/outside"
      mkdir -m 700 "$L" "$E"
      (cd "$L" && mkdir -m 700 iso game xex generated cache saves logs)
      ln -s "$E" "$L/project"
      status=0
      ${private-project}/bin/fifa2010wc-private-project --private-dir "$L" init \
        > "$out/links.txt" 2>&1 || status=$?
      cat "$out/links.txt"
      [ "$status" -eq 1 ] || { echo "init must refuse a project/ link"; exit 1; }
      [ -z "$(ls -A "$E")" ] || { echo "init wrote outside the private folder"; exit 1; }
      [ -z "$(ls -A "$L/generated")" ] || { echo "init created output folders"; exit 1; }
      echo "project/ link refused; the outside folder and generated/ stay empty" >> "$out/links.txt"
    '';

  # J2 step A8-bis (#22): the address comparator, on synthetic fixtures only (0x8C01xxxx
  # addresses, formats of the ReXGlue v0.11.0 source). Its unit tests cover the false
  # positives of docs/J2_A8_ADDRESS_VALIDATION.md section 4; then the packaged command runs
  # on a synthetic private folder: aggregated output with no address, the report in the
  # private folder only, and a report path outside it refused with nothing written.
  address-compare-selftest = pkgs.runCommand "address-compare-selftest" { } ''
    set -euo pipefail
    mkdir -p "$out"
    ${python}/bin/python3 -I ${self}/tools/test_address_compare.py > "$out/selftest.txt" 2>&1 \
      || { cat "$out/selftest.txt"; exit 1; }
    tail -n 3 "$out/selftest.txt"
    for t in test_entry_in_configuration_only_stays_n0 test_invalid_data_offset_stays_unverified \
             test_function_collision_is_reported test_absent_diagnostics_are_refused \
             test_unknown_or_partial_mappings_are_refused \
             test_paths_outside_the_private_folder_are_refused \
             test_paths_are_checked_before_any_file_is_read test_stop_lines_print_no_address \
             test_badly_typed_claims_are_refused_and_cannot_lift_a_stop \
             test_report_parent_swapped_for_a_link_is_refused \
             test_the_summary_of_stderr_stands_for_the_one_the_log_lacks \
             test_each_format_is_counted_with_its_family \
             test_every_occurrence_counts_and_warnings_count_too \
             test_without_d024_they_stay_refused test_another_form_is_refused \
             test_formats_near_the_six_are_refused \
             test_a_failed_validation_with_them_is_inconsistent \
             test_an_incomplete_log_is_still_refused \
             test_they_coexist_with_diagnostics_and_a_failed_write \
             test_other_messages_of_the_sources_are_not_taken_for_them; do
      grep -q "^$t .* ok$" "$out/selftest.txt" || { echo "$t did not run"; exit 1; }
    done

    P="$TMPDIR/private"
    mkdir -m 700 "$P"
    printf '[functions]\n0x8C010000 = {}\n0x8C010080 = {}\n' > "$P/entries.toml"
    printf '%s\n' 'const PPCFuncMapping kPPCFuncMappings[] = {' \
      '	{ 0x8C010000, sub_8C010000 },' '	{ 0, nullptr }' '};' > "$P/init.cpp"
    printf 'info: generation done\n' > "$P/codegen.log"
    AC=${address-compare}/bin/fifa2010wc-address-compare
    $AC --private-dir "$P" --entries function="$P/entries.toml" --mappings-with "$P/init.cpp" \
      --log "$P/codegen.log" --out "$P/report.json" > "$out/run.txt"
    cat "$out/run.txt"
    grep -q "function: refused 0, N0 1, N1 1, N2 0" "$out/run.txt"
    if grep -q "0x" "$out/run.txt"; then echo "addresses on standard output"; exit 1; fi
    [ -f "$P/report.json" ] || { echo "no report in the private folder"; exit 1; }
    status=0
    $AC --private-dir "$P" --entries function="$P/entries.toml" --mappings-with "$P/init.cpp" \
      --log "$P/codegen.log" --out "$TMPDIR/outside.json" > "$out/refused.txt" || status=$?
    cat "$out/refused.txt"
    [ "$status" -eq 2 ] && [ ! -e "$TMPDIR/outside.json" ] \
      || { echo "a report outside the private folder was not refused"; exit 1; }
  '';

  # D-007: no proprietary data among the tracked files of the repository.
  # The self-test needs git: the staged mode tests build a throwaway repository.
  proprietary-data-source = pkgs.runCommand "proprietary-data-source" { nativeBuildInputs = [ pkgs.git ]; } ''
    set -euo pipefail
    mkdir -p "$out"
    ${python}/bin/python3 -I ${self}/tools/test_check_proprietary_data.py > "$out/selftest.txt" 2>&1 \
      || { cat "$out/selftest.txt"; exit 1; }
    tail -n 3 "$out/selftest.txt"
    ${python}/bin/python3 -I ${self}/tools/check_proprietary_data.py tree ${self} > "$out/report.txt"
    cat "$out/report.txt"
  '';

  # D-007: no proprietary data in the store paths this flake builds or fetches: the runtime
  # closure of the SDK, of the Vulkan probe, of the identification tool, of the private
  # folder tools and of the B1 command, plus the ReXGlue source with its submodules.
  proprietary-data-closure =
    let
      closure = pkgs.closureInfo {
        rootPaths = [
          rexglue-sdk
          vulkan-probe
          iso-identify
          private-guard
          private-project
          address-compare
          b1-extract
          b2-codegen
          b2-m1
        ];
      };
    in
    pkgs.runCommand "proprietary-data-closure" { } ''
      set -euo pipefail
      mkdir -p "$out"
      # Written with cat, not cp: files copied from the store keep their read-only mode.
      cat ${closure}/store-paths > "$out/scanned-store-paths.txt"
      echo ${rexglue-src} >> "$out/scanned-store-paths.txt"
      ${python}/bin/python3 -I ${self}/tools/check_proprietary_data.py store \
        $(cat "$out/scanned-store-paths.txt") > "$out/report.txt"
      cat "$out/report.txt"
    '';
}
