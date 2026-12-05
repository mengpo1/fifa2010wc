# fifa2010wc: native recompilation of 2010 FIFA World Cup South Africa.
#
# Milestone J1 skeleton (docs/ROADMAP.md): toolchain, platform selection and SDK discovery.
# It builds nothing yet. The host executable comes at J2, through the SDK functions
# rexglue_project and rexglue_setup_target, from the user's own private game files.
# No game data is read or needed by this file.

cmake_minimum_required(VERSION 3.25)

project(
  fifa2010wc
  VERSION 0.1.0
  DESCRIPTION "Native recompilation of 2010 FIFA World Cup South Africa"
  LANGUAGES CXX
)

include("${CMAKE_CURRENT_SOURCE_DIR}/cmake/fifa2010wc_toolchain.cmake")

set(FIFA2010WC_LAYERS app hooks platform/common "platform/${FIFA2010WC_PLATFORM}")
foreach (layer IN LISTS FIFA2010WC_LAYERS)
  if (NOT IS_DIRECTORY "${CMAKE_CURRENT_SOURCE_DIR}/${layer}")
    message(FATAL_ERROR "Missing layer folder ${layer}/ (docs/DECISIONS.md D-006)")
  endif ()
endforeach ()

# D-011: the ReXGlue SDK v0.11.0 package, built from source by the flake
# (nix/rexglue-sdk.nix). `nix develop` puts it on CMAKE_PREFIX_PATH.
find_package(rexglue 0.11 CONFIG REQUIRED)

message(STATUS "fifa2010wc ${PROJECT_VERSION}")
message(STATUS "  Platform layer: platform/${FIFA2010WC_PLATFORM}")
message(STATUS "  ReXGlue SDK: ${rexglue_VERSION} (${rexglue_DIR})")
message(STATUS "  Host executable: not built before J2")
