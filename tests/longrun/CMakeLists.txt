# Long-run hash tool (Story 5.1; test only, never shipped). Built by every
# preset, the Android NDK one included, like the hash probe, so each full-tier
# long job can run it. It renders through the command-line renderer's one
# block loop (arcani_cli_core, cli/block_render.hpp) and the public C API.
add_executable(arcani-longrun main.cpp)
target_link_libraries(arcani-longrun PRIVATE arcani_cli_core arcani::engine)
# Story 5.2: the shared finite check header, tests/scan/finite.hpp.
target_include_directories(arcani-longrun PRIVATE ${PROJECT_SOURCE_DIR}/tests)
target_compile_options(arcani-longrun PRIVATE ${ARCANI_WARNING_FLAGS})
if(WIN32)
  # fopen is the portable call here; the tool is not engine code.
  target_compile_definitions(arcani-longrun PRIVATE _CRT_SECURE_NO_WARNINGS)
endif()
if(ANDROID)
  # Static bionic binary, as for the hash probe: runs on the hosted arm64
  # Linux runner without the Android OS (design log 2026-11-02 (aa)).
  target_link_options(arcani-longrun PRIVATE -static)
endif()
