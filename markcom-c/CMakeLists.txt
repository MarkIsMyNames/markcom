cmake_minimum_required(VERSION 3.25)
# the release tool bumps VERSION
file(STRINGS VERSION markcom_c_version LIMIT_COUNT 1)
project(markcom_c VERSION ${markcom_c_version} LANGUAGES C)

# markcom-c's own sources only, so projects keep their own flags
set(MARKCOM_C_STRICT_FLAGS -Wall -Wextra -Werror -pedantic -Wswitch-enum -Werror=unused-result)

set(MARKCOM_C_RING_LOCK single CACHE STRING "single: markcom-c's nesting check; none: the project defines ring_lock and ring_unlock")
set_property(CACHE MARKCOM_C_RING_LOCK PROPERTY STRINGS single none)
set(MARKCOM_C_CHECK stdio CACHE STRING "stdio: check_failed prints with fprintf and aborts; none: the project defines check_failed")
set_property(CACHE MARKCOM_C_CHECK PROPERTY STRINGS stdio none)

add_library(markcom_c STATIC src/bitpack.c src/crc16.c src/ring.c)
if(MARKCOM_C_RING_LOCK STREQUAL "single")
  target_sources(markcom_c PRIVATE src/ring_lock_single.c)
elseif(NOT MARKCOM_C_RING_LOCK STREQUAL "none")
  message(FATAL_ERROR "MARKCOM_C_RING_LOCK is ${MARKCOM_C_RING_LOCK}; use single or none")
endif()
if(MARKCOM_C_CHECK STREQUAL "stdio")
  target_sources(markcom_c PRIVATE src/runtime_assertions_stdio.c)
elseif(NOT MARKCOM_C_CHECK STREQUAL "none")
  message(FATAL_ERROR "MARKCOM_C_CHECK is ${MARKCOM_C_CHECK}; use stdio or none")
endif()
target_include_directories(markcom_c PUBLIC include)
set_target_properties(markcom_c PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED ON C_EXTENSIONS OFF)
target_compile_options(markcom_c PRIVATE ${MARKCOM_C_STRICT_FLAGS})

if(PROJECT_IS_TOP_LEVEL)
  include(CTest)
  add_subdirectory(test)
endif()
