#include "ring.h"

#include <stdint.h>
#include <string.h>

#include "ring_lock.h"
#include "safe_assert.h"

void ring_init(ring_t* ring, uint8_t* storage, size_t elem, size_t capacity, ring_when_full_t when_full) {
  CHECK((ring != NULL) && (storage != NULL) && (elem > 0U));
  CHECK((capacity > 0U) && (capacity <= RING_MAX_CAPACITY));
  CHECK((when_full == RING_FULL_DROP_OLDEST) || (when_full == RING_FULL_REJECT));
  ring->storage = storage;
  ring->elem = elem;
  ring->capacity = capacity;
  ring->head = 0U;
  ring->count = 0U;
  ring->when_full = when_full;
}

bool ring_pop(ring_t* ring, void* element_out) {
  CHECK((ring != NULL) && (element_out != NULL));
  ring_lock();
  CHECK(ring->count <= ring->capacity);
  const bool has_item = ring->count > 0U;
  if (has_item) {
    (void)memcpy(element_out, &ring->storage[ring->head * ring->elem], ring->elem);
    ring->head = (ring->head + 1U) % ring->capacity;
    ring->count--;
  }
  ring_unlock();
  return has_item;
}

ring_push_result_t ring_push(ring_t* ring, const void* element) {
  CHECK((ring != NULL) && (element != NULL));
  ring_lock();
  CHECK(ring->count <= ring->capacity);
  ring_push_result_t result = RING_PUSHED;
  if (ring->count == ring->capacity) {
    result = (ring->when_full == RING_FULL_DROP_OLDEST) ? RING_PUSHED_DROPPING_OLDEST : RING_REJECTED;
  }
  if (result == RING_PUSHED_DROPPING_OLDEST) {
    ring->head = (ring->head + 1U) % ring->capacity;
    ring->count--;
  }
  if (result != RING_REJECTED) {
    const size_t slot = (ring->head + ring->count) % ring->capacity;
    (void)memcpy(&ring->storage[slot * ring->elem], element, ring->elem);
    ring->count++;
  }
  ring_unlock();
  return result;
}
