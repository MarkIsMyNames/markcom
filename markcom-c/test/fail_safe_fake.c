#include "fail_safe_fake.h"

#include <stdint.h>

#include "check.h"

uint32_t fail_safe_fake_calls;

void check_fail_safe(void) { fail_safe_fake_calls++; }
