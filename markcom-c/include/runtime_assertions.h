#ifndef RUNTIME_ASSERTIONS_H
#define RUNTIME_ASSERTIONS_H

/* each project defines this: put the system in its safe state (close a valve, stop a motor) */
void check_fail_safe(void);

/* calls check_fail_safe, reports the file and line, then aborts */
__attribute__((noreturn)) void check_failed(const char* file, int line);

#define CHECK(cond) ((cond) ? (void)0 : check_failed(__FILE__, __LINE__))

#endif
