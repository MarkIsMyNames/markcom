# ESP-IDF first runs every component's CMakeLists in script mode, where project() is not allowed
set(MARKCOM_C_STRICT_FLAGS -Wall -Wextra -Werror -pedantic -Wswitch-enum -Werror=unused-result)
set(MARKCOM_C_SOURCES src/bitpack.c src/crc16.c src/ring.c)

if(ESP_PLATFORM)
  idf_component_register(
    SRCS ${MARKCOM_C_SOURCES} src/check_esp.c src/ring_lock_freertos.c
    INCLUDE_DIRS include
    PRIV_REQUIRES freertos esp_rom
  )
  # strict flags check only markcom-c: every other component's headers become system headers
  # (IDF's libc wrappers use #include_next, FreeRTOS macros braced groups); generator
  # expressions, as components registered after this one have no target yet
  idf_build_get_property(build_components BUILD_COMPONENTS)
  foreach(component ${build_components})
    idf_component_get_property(component_lib ${component} COMPONENT_LIB)
    if(NOT component_lib STREQUAL COMPONENT_LIB)
      target_include_directories(${COMPONENT_LIB} SYSTEM PRIVATE
        "$<$<TARGET_EXISTS:${component_lib}>:$<TARGET_PROPERTY:${component_lib},INTERFACE_INCLUDE_DIRECTORIES>>")
    endif()
  endforeach()
  target_compile_options(${COMPONENT_LIB} PRIVATE -std=gnu17 ${MARKCOM_C_STRICT_FLAGS})
  return()
endif()

cmake_minimum_required(VERSION 3.25)
project(markcom_c VERSION 0.1.0 LANGUAGES C)

set(MARKCOM_C_RING_LOCK single CACHE STRING "single: markcom-c's nesting check; none: the project defines ring_lock and ring_unlock")
set_property(CACHE MARKCOM_C_RING_LOCK PROPERTY STRINGS single none)

add_library(markcom_c STATIC ${MARKCOM_C_SOURCES} src/check_host.c)
if(MARKCOM_C_RING_LOCK STREQUAL "single")
  target_sources(markcom_c PRIVATE src/ring_lock_single.c)
elseif(NOT MARKCOM_C_RING_LOCK STREQUAL "none")
  message(FATAL_ERROR "MARKCOM_C_RING_LOCK is ${MARKCOM_C_RING_LOCK}; use single or none")
endif()
target_include_directories(markcom_c PUBLIC include)
set_target_properties(markcom_c PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED ON C_EXTENSIONS OFF)
target_compile_options(markcom_c PRIVATE ${MARKCOM_C_STRICT_FLAGS})

if(PROJECT_IS_TOP_LEVEL)
  include(CTest)
  add_subdirectory(test)
endif()
