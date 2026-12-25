from typing import Final

BANNED_CALLS: Final = frozenset(
    {"strcmp", "strcpy", "strcat", "strlen", "sprintf", "vsprintf", "gets", "atoi", "atol"}
)
ASSERTION: Final = "CHECK"
ASSERTION_DEFINE: Final = (
    "#define CHECK(cond) ((cond) ? (void)0 : check_failed(__FILE__, __LINE__))"
)
ASSERTION_HEADER: Final = "safe_assert.h"
