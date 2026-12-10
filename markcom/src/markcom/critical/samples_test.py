from markcom.critical.settings import CriticalSettings

SETTINGS = {
    "sources": ["src/*.c", "src/*.h"],
    "assertion_names": ["CHECK", "configASSERT"],
    "assertion_define": (
        "#define CHECK(cond) ((cond) ? (void)0 : check_failed(__FILE__, __LINE__))"
    ),
    "assertion_header": "check.h",
    "dynamic_calls": ["xTaskCreate", "xQueueCreate"],
    "cppcheck_args": [],
    "allowlists": {
        "super_loops": ["task_run"],
        "callbacks": ["on_event"],
        "assertion_exempt": ["check_failed"],
        "globals": ["kept.c:kept"],
    },
}
CLEAN_SOURCE = """\
#include <stdint.h>
#include "check.h"
#include "twice.h"

static int32_t twice(int32_t x) {
  CHECK(x > 0);
  CHECK(x < LIMIT);
  return x * 2;
}
"""
CLEAN_HEADER = "#ifndef TWICE_H\n#define TWICE_H\n#define LIMIT 4\n#endif\n"
CHECK_HEADER = (
    "#ifndef CHECK_H\n#define CHECK_H\n"
    "void check_failed(const char *file, int line);\n" + SETTINGS["assertion_define"] + "\n#endif\n"
)


def make_settings(**changes: object) -> CriticalSettings:
    return CriticalSettings.model_validate({**SETTINGS, **changes})
