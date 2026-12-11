#include <stdio.h>
#include <stdlib.h>

#include "check.h"

/* plain C library: hosts and targets with stdio */
void check_failed(const char* file, int line) {
  check_fail_safe();
  (void)fprintf(stderr, "CHECK failed at %s:%d\n", file, line);
  abort();
}
