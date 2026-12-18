# arcani_cli_core: 24-bit rounding, the WAV header, and the JSON report
# (wav.cpp, report.cpp), the listening preview (preview.cpp, Story 3.3), and
# the loudness meter (loudness.cpp, Story 4.1), and the stored gain's member
# scanner, gain step, and file rewrite (recipe_write.cpp, Story 4.2), and
# the true-peak meter (true_peak.cpp, Story 4.3), and the one block-render
# loop (block_render.cpp, Story 5.1), shared by arcani-render, the C++
# tests, and the test-only long-run tool (tests/longrun). The CLI
# reaches the engine only through its public header target, and reads the
# threshold tables through the assertion library (tests/assertions, AD-17).
#
# ARCANI_CLI_TEST_EXTRA_SOURCE is a test-only cache variable
# (tests/cmake/test_engine_symbols.py), mirroring
# ARCANI_ENGINE_TEST_EXTRA_SOURCE. When set to a source file path, that file
# is compiled into arcani_cli_core so the WAV writer symbol check's must-fail
# case can be exercised. Never set it in presets or CI.
set(ARCANI_CLI_TEST_EXTRA_SOURCE "" CACHE FILEPATH
  "Test only: one extra source compiled into arcani_cli_core. Never set in presets or CI.")
set(_arcani_cli_core_sources wav.cpp report.cpp preview.cpp loudness.cpp recipe_write.cpp true_peak.cpp
  block_render.cpp)
if(ARCANI_CLI_TEST_EXTRA_SOURCE)
  list(APPEND _arcani_cli_core_sources "${ARCANI_CLI_TEST_EXTRA_SOURCE}")
endif()
add_library(arcani_cli_core STATIC ${_arcani_cli_core_sources})
target_include_directories(arcani_cli_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")
target_link_libraries(arcani_cli_core PUBLIC arcani::engine arcani::test_tables)
target_compile_options(arcani_cli_core PRIVATE ${ARCANI_WARNING_FLAGS})

add_executable(arcani-render main.cpp)
target_link_libraries(arcani-render PRIVATE arcani_cli_core arcani::engine arcani::test_tables)
target_compile_options(arcani-render PRIVATE ${ARCANI_WARNING_FLAGS})
if(WIN32)
  # getenv and fopen are the portable calls here.
  target_compile_definitions(arcani_cli_core PRIVATE _CRT_SECURE_NO_WARNINGS)
  target_compile_definitions(arcani-render PRIVATE _CRT_SECURE_NO_WARNINGS)
endif()
if(ANDROID)
  # Story 6.1: static bionic binary, as for the probe and long-run tools, so
  # the android-arm64 job renders the golden entries on the hosted arm64
  # Linux runner. Its behavior and output bytes are unchanged.
  target_link_options(arcani-render PRIVATE -static)
endif()

# Story 5.1 decision 7: arcani-render-hooks, the same main.cpp with the
# compile definition ARCANI_CLI_TEST_HOOKS, built only with the tests. In it
# alone the variable ARCANI_TEST_STEP8_GAIN_DB replaces the gain that
# --store-gain step 8 (the true-peak check) compiles, so one real recipe can
# reach the refusal end to end. The product arcani-render has no hook. Never
# set the variable in presets or CI.
if(ARCANI_BUILD_TESTS)
  add_executable(arcani-render-hooks main.cpp)
  target_link_libraries(arcani-render-hooks PRIVATE arcani_cli_core arcani::engine arcani::test_tables)
  target_compile_options(arcani-render-hooks PRIVATE ${ARCANI_WARNING_FLAGS})
  target_compile_definitions(arcani-render-hooks PRIVATE ARCANI_CLI_TEST_HOOKS=1)
  if(WIN32)
    target_compile_definitions(arcani-render-hooks PRIVATE _CRT_SECURE_NO_WARNINGS)
  endif()
endif()
