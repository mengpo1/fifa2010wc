# fifa2010wc: the build folder of the game host, copied into $WC2010_PRIVATE_DIR/host/.
#
# It lives in the private folder because the host compiles the code that B2 generated there,
# with paths relative to the manifest's folder; everything it builds stays in the private
# folder. The host itself is in the repository: app/wc2010_host.cmake.
#
#   nix develop <repository>
#   cmake -S "$WC2010_PRIVATE_DIR/host" -B "$WC2010_PRIVATE_DIR/host/build" -G Ninja \
#     -DFIFA2010WC_SOURCE_DIR=<repository> -DCMAKE_BUILD_TYPE=Release \
#     -DCMAKE_CXX_COMPILER=clang++ -DREXGLUE_LLD="$REXGLUE_LLD"
#   cmake --build "$WC2010_PRIVATE_DIR/host/build"

cmake_minimum_required(VERSION 3.25)
project(wc2010 LANGUAGES CXX)

set(FIFA2010WC_SOURCE_DIR "$ENV{FIFA2010WC_SOURCE_DIR}" CACHE PATH "The fifa2010wc repository")
if (NOT EXISTS "${FIFA2010WC_SOURCE_DIR}/app/wc2010_host.cmake")
  message(FATAL_ERROR "Set FIFA2010WC_SOURCE_DIR to the fifa2010wc repository")
endif ()
include("${FIFA2010WC_SOURCE_DIR}/app/wc2010_host.cmake")
