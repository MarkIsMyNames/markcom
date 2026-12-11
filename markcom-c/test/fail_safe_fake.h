#ifndef FAIL_SAFE_FAKE_H
#define FAIL_SAFE_FAKE_H

#include <stdint.h>

/* a variable, not a getter: check_test reads it from a signal handler */
extern uint32_t fail_safe_fake_calls;

#endif
