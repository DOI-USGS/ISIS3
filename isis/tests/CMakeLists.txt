cmake_minimum_required(VERSION 3.10)

include(GoogleTest)

add_dependencies(isis isis)

file(GLOB test_source "${CMAKE_SOURCE_DIR}/tests/*.cpp")

# Non-ideal temporary solution to link against other shared libraries for mission tests, etc
file(GLOB isis_libs "${CMAKE_BINARY_DIR}/lib/*.so")
file(GLOB isis_mac_libs "${CMAKE_BINARY_DIR}/lib/*.dylib")

set(MISSION_LIBS
  apollo
  cassini
  chandrayaan1
  clementine
  clipper
  dawn
  galileo
  hayabusa
  hayabusa2
  juno
  kaguya
  kplo
  lo
  lro
  mariner
  mer
  messenger
  mex
  mgs
  mro
  near
  newhorizons
  odyssey
  osirisrex
  rosetta
  tgo
  viking
  voyager)


# Link runISISTests with what we want to test and the GTest and pthread library
add_executable(runISISTests
               IsisTestMain.cpp
               ${test_source})

target_link_libraries(runISISTests isis ${MISSION_LIBS} ${ALLLIBS} gmock_main)

# The photometric, atmospheric and projection plugins are loaded with
# QLibrary at runtime, so building runISISTests alone would not build them.
get_property(isisPluginLibs GLOBAL PROPERTY ISIS_PLUGIN_LIBS)
add_dependencies(runISISTests ${isisPluginLibs})
target_compile_definitions(runISISTests PRIVATE -D_SOURCE_PREFIX="${CMAKE_CURRENT_SOURCE_DIR}")

# Most test files include these; compiling them once instead of in every test
# file cuts the test compile time by about a third. For ccache to cache files
# built with the PCH, set CCACHE_SLOPPINESS=pch_defines,time_macros (see
# .github/workflows/gtests.yml); GCC also needs -fpch-preprocess.
target_precompile_headers(runISISTests PRIVATE
  <gtest/gtest.h> <gmock/gmock.h> <QString> <Pvl.h> "TestUtilities.h")
target_compile_options(runISISTests PRIVATE $<$<CXX_COMPILER_ID:GNU>:-fpch-preprocess>)

gtest_discover_tests(runISISTests WORKING_DIRECTORY ${CMAKE_SOURCE_DIR}/tests PROPERTIES DISCOVERY_TIMEOUT 6000)

# Mark the tests in known_failures.txt as expected failures (or disabled).
# Appended after gtest_discover_tests so ctest includes it after the tests.
if(APPLE)
  set(ISIS_GTEST_PLATFORM macos)
else()
  set(ISIS_GTEST_PLATFORM linux)
endif()
configure_file(KnownFailures.cmake.in ${CMAKE_CURRENT_BINARY_DIR}/KnownFailures.cmake @ONLY)
set_property(DIRECTORY APPEND PROPERTY TEST_INCLUDE_FILES ${CMAKE_CURRENT_BINARY_DIR}/KnownFailures.cmake)
