include(FetchContent)

FetchContent_Declare(unity
  GIT_REPOSITORY https://github.com/ThrowTheSwitch/Unity.git
  GIT_TAG cbcd08fa7de711053a3deec6339ee89cad5d2697 # v2.6.1
)
FetchContent_MakeAvailable(unity)
set_target_properties(unity PROPERTIES SYSTEM TRUE)

# the project's side of runtime_assertions.h: records the call so tests can see it
add_library(fail_safe_fake STATIC fail_safe_fake.c)
target_link_libraries(fail_safe_fake PRIVATE markcom_c)

foreach(name bitpack crc16 ring runtime_assertions)
  add_executable(${name}_test ${name}_test.c)
  target_link_libraries(${name}_test PRIVATE markcom_c fail_safe_fake unity)
  set_target_properties(${name}_test PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED ON)
  target_compile_options(${name}_test PRIVATE ${MARKCOM_C_STRICT_FLAGS})
  add_test(NAME ${name} COMMAND ${name}_test)
endforeach()
