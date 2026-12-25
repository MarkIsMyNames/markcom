import json

from markcom.critical.findings import AllowlistUse, DeviationUse
from markcom.critical.language import Project
from markcom.critical.settings import CriticalSettings

ASSERTION_DEFINE = "#define CHECK(cond) ((cond) ? (void)0 : check_failed(__FILE__, __LINE__))"
SETTINGS = {
    "sources": ["src/*.c", "src/*.h"],
    "exclude": [],
    "compile_commands": "compile_commands.json",
    "dynamic_calls": ["xTaskCreate", "xTaskCreatePinnedToCore", "xQueueCreate"],
    "assertion_names": ["configASSERT"],
    "allowlists": {
        "super_loops": ["task_run"],
        "callbacks": ["on_event"],
        "assertion_exempt": ["check_failed"],
        "globals": ["kept.c:kept"],
    },
    "deviations": [],
}
CLEAN_SOURCE = """\
#include <stdint.h>
#include "safe_assert.h"
#include "twice.h"

static int32_t twice(int32_t x) {
  CHECK(x > 0);
  CHECK(x < LIMIT);
  return x * 2;
}
"""
CLEAN_HEADER = "#ifndef TWICE_H\n#define TWICE_H\n#define LIMIT 4\n#endif\n"
CHECK_HEADER = (
    "#ifndef SAFE_ASSERT_H\n#define SAFE_ASSERT_H\n"
    "void check_failed(const char *file, int line);\n" + ASSERTION_DEFINE + "\n#endif\n"
)


def make_settings(**changes: object) -> CriticalSettings:
    return CriticalSettings.model_validate({**SETTINGS, **changes})


def make_project(base, settings):
    return Project(
        base, settings, AllowlistUse(settings.allowlists), DeviationUse(settings.deviations)
    )


def write_compile_commands(folder, sources, flags=""):
    entries = [
        {"directory": str(folder), "file": str(source), "command": f"cc {flags} -c {source}"}
        for source in sources
    ]
    path = folder / "compile_commands.json"
    path.write_text(json.dumps(entries), encoding="utf-8")
    return path
