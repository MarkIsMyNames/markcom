#include <stdio.h>
#include <stdlib.h>

#include "runtime_assertions.h"

/* default check_failed; a project without stdio, or with a safer printer, sets MARKCOM_C_CHECK=none */
void check_failed(const char* file, int line) {
  check_fail_safe();
  (void)fprintf(stderr, "CHECK failed at %s:%d\n", file, line);
  abort();
}
