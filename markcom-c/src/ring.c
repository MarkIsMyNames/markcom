#include "ring.h"

#include <stdint.h>
#include <string.h>

#include "ring_lock.h"
#include "safe_assert.h"

void ring_init(ring_t* r, uint8_t* storage, size_t elem, size_t capacity, ring_when_full_t when_full) {
  CHECK((r != NULL) && (storage != NULL) && (elem > 0U));
  CHECK((capacity > 0U) && (capacity <= RING_MAX_CAPACITY));
  CHECK((when_full == RING_FULL_DROP_OLDEST) || (when_full == RING_FULL_REJECT));
  r->storage = storage;
  r->elem = elem;
  r->capacity = capacity;
  r->head = 0U;
  r->count = 0U;
  r->when_full = when_full;
}

static void ring_write_tail(ring_t* r, const void* e) {
  CHECK((r != NULL) && (e != NULL));
  CHECK(r->count < r->capacity);
  const size_t slot = (r->head + r->count) % r->capacity;
  (void)memcpy(&r->storage[slot * r->elem], e, r->elem);
  r->count++;
}

bool ring_pop(ring_t* r, void* out) {
  CHECK((r != NULL) && (out != NULL));
  ring_lock();
  CHECK(r->count <= r->capacity);
  const bool has_item = r->count > 0U;
  if (has_item) {
    (void)memcpy(out, &r->storage[r->head * r->elem], r->elem);
    r->head = (r->head + 1U) % r->capacity;
    r->count--;
  }
  ring_unlock();
  return has_item;
}

ring_push_result_t ring_push(ring_t* r, const void* e) {
  CHECK((r != NULL) && (e != NULL));
  ring_lock();
  CHECK(r->count <= r->capacity);
  ring_push_result_t result = RING_PUSHED;
  if (r->count == r->capacity) {
    result = (r->when_full == RING_FULL_DROP_OLDEST) ? RING_PUSHED_DROPPING_OLDEST : RING_REJECTED;
  }
  if (result == RING_PUSHED_DROPPING_OLDEST) {
    r->head = (r->head + 1U) % r->capacity;
    r->count--;
  }
  if (result != RING_REJECTED) {
    ring_write_tail(r, e);
  }
  ring_unlock();
  return result;
}
