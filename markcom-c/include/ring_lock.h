#ifndef RING_LOCK_H
#define RING_LOCK_H

/* the project defines these: one short lock around every ring push and pop (a spinlock or critical
 * section on an RTOS, empty functions in single-threaded code); never nested */
void ring_lock(void);
void ring_unlock(void);

#endif
