/* single-threaded builds: no lock needed, only the never-nested check */
#include <stdint.h>

#include "ring_lock.h"
#include "runtime_assertions.h"

static uint32_t ring_lock_depth;

void ring_lock(void) {
  CHECK(ring_lock_depth == 0U);
  ring_lock_depth++;
  CHECK(ring_lock_depth == 1U);
}

void ring_unlock(void) {
  CHECK(ring_lock_depth == 1U);
  ring_lock_depth--;
  CHECK(ring_lock_depth == 0U);
}
