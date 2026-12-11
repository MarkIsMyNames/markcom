#include "ring.h"

#include <stdint.h>
#include <string.h>

#include "ring_lock.h"
#include "safe_assert.h"

void ring_init(ring_t* r, uint8_t* storage, size_t elem, size_t cap_pow2) {
  CHECK((r != NULL) && (storage != NULL) && (elem > 0U));
  CHECK((cap_pow2 > 0U) && ((cap_pow2 & (cap_pow2 - 1U)) == 0U));
  CHECK(cap_pow2 <= RING_MAX_CAPACITY);
  r->storage = storage;
  r->elem = elem;
  r->mask = cap_pow2 - 1U;
  r->head = 0U;
  r->count = 0U;
}

static void ring_write_tail(ring_t* r, const void* e) {
  CHECK((r != NULL) && (e != NULL));
  CHECK(r->count <= r->mask);
  const size_t slot = (r->head + r->count) & r->mask;
  (void)memcpy(&r->storage[slot * r->elem], e, r->elem);
  r->count++;
}

bool ring_pop(ring_t* r, void* out) {
  CHECK((r != NULL) && (out != NULL));
  ring_lock();
  CHECK(r->count <= (r->mask + 1U));
  const bool has_item = r->count > 0U;
  if (has_item) {
    (void)memcpy(out, &r->storage[r->head * r->elem], r->elem);
    r->head = (r->head + 1U) & r->mask;
    r->count--;
  }
  ring_unlock();
  return has_item;
}

bool ring_push_drop_oldest(ring_t* r, const void* e) {
  CHECK((r != NULL) && (e != NULL));
  ring_lock();
  CHECK(r->count <= (r->mask + 1U));
  const bool dropped = r->count > r->mask;
  if (dropped) {
    r->head = (r->head + 1U) & r->mask;
    r->count--;
  }
  ring_write_tail(r, e);
  ring_unlock();
  return dropped;
}

bool ring_push_reject(ring_t* r, const void* e) {
  CHECK((r != NULL) && (e != NULL));
  ring_lock();
  CHECK(r->count <= (r->mask + 1U));
  const bool has_room = r->count <= r->mask;
  if (has_room) {
    ring_write_tail(r, e);
  }
  ring_unlock();
  return has_room;
}
