# Builds markcom-c as an ESP-IDF component, fetched the way a project fetches it.
# CI sets MARKCOM_C_GIT_TAG to the commit under test.
cmake_minimum_required(VERSION 3.22)

include(FetchContent)
FetchContent_Declare(markcom_c
  GIT_REPOSITORY https://github.com/MarkIsMyNames/markcom.git
  GIT_TAG ${MARKCOM_C_GIT_TAG}
  SOURCE_SUBDIR no-build)
FetchContent_MakeAvailable(markcom_c)
list(APPEND EXTRA_COMPONENT_DIRS ${markcom_c_SOURCE_DIR}/markcom-c)

include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(markcom_c_idf)
