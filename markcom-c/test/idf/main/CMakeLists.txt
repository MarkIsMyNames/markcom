idf_component_register(SRCS main.c PRIV_REQUIRES markcom-c)
target_compile_options(${COMPONENT_LIB} PRIVATE -Wall -Wextra -Werror -pedantic)
