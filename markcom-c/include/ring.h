#ifndef RING_H
#define RING_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* largest capacity: a 16-bit count's range */
enum { RING_MAX_CAPACITY = UINT16_MAX };

/* what ring_push does when the ring is full */
typedef enum { RING_FULL_DROP_OLDEST, RING_FULL_REJECT } ring_when_full_t;

/* what ring_push did */
typedef enum { RING_PUSHED, RING_PUSHED_DROPPING_OLDEST, RING_REJECTED } ring_push_result_t;

/* fixed-capacity ring over caller storage; ring_lock.h's lock is the project's */
typedef struct ring {
  uint8_t* storage;
  size_t elem;
  size_t capacity;
  size_t head;
  size_t count;
  ring_when_full_t when_full;
} ring_t;

/* storage holds capacity * elem bytes */
void ring_init(ring_t* ring, uint8_t* storage, size_t elem, size_t capacity, ring_when_full_t when_full);
ring_push_result_t ring_push(ring_t* ring, const void* element);
bool ring_pop(ring_t* ring, void* element_out);

#endif
