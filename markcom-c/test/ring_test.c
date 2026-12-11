#include "ring.h"

#include <stddef.h>
#include <stdint.h>

#include "unity.h"

enum { STATUS_DEPTH = 4, ODD_DEPTH = 6, FRAME_DEPTH = 64, COMMAND_DEPTH = 8, EXTRA = 3 };

void setUp(void) {}
void tearDown(void) {}

static void check_drop_oldest_keeps_newest(uint8_t* storage, size_t depth) {
  ring_t ring;
  ring_init(&ring, storage, sizeof(uint32_t), depth, RING_FULL_DROP_OLDEST);
  uint32_t dropped = 0U;
  for (uint32_t value = 0U; value < depth + EXTRA; value++) {
    if (ring_push(&ring, &value) == RING_PUSHED_DROPPING_OLDEST) {
      dropped++;
    }
  }
  TEST_ASSERT_EQUAL_UINT32(EXTRA, dropped);
  uint32_t out = 0U;
  for (uint32_t value = EXTRA; value < depth + EXTRA; value++) {
    TEST_ASSERT_TRUE(ring_pop(&ring, &out));
    TEST_ASSERT_EQUAL_UINT32(value, out);
  }
  TEST_ASSERT_FALSE(ring_pop(&ring, &out));
}

static void test_drop_oldest_depth_4(void) {
  static uint8_t storage[STATUS_DEPTH * sizeof(uint32_t)];
  check_drop_oldest_keeps_newest(storage, STATUS_DEPTH);
}

static void test_drop_oldest_depth_6(void) {
  static uint8_t storage[ODD_DEPTH * sizeof(uint32_t)];
  check_drop_oldest_keeps_newest(storage, ODD_DEPTH);
}

static void test_drop_oldest_depth_64(void) {
  static uint8_t storage[FRAME_DEPTH * sizeof(uint32_t)];
  check_drop_oldest_keeps_newest(storage, FRAME_DEPTH);
}

static void test_reject_depth_8_when_full(void) {
  static uint8_t storage[COMMAND_DEPTH * sizeof(uint32_t)];
  ring_t ring;
  ring_init(&ring, storage, sizeof(uint32_t), COMMAND_DEPTH, RING_FULL_REJECT);
  for (uint32_t value = 0U; value < COMMAND_DEPTH; value++) {
    TEST_ASSERT_EQUAL_INT(RING_PUSHED, ring_push(&ring, &value));
  }
  const uint32_t late = COMMAND_DEPTH;
  TEST_ASSERT_EQUAL_INT(RING_REJECTED, ring_push(&ring, &late));
  uint32_t out = 1U;
  TEST_ASSERT_TRUE(ring_pop(&ring, &out));
  TEST_ASSERT_EQUAL_UINT32(0U, out);
}

int main(void) {
  UNITY_BEGIN();
  RUN_TEST(test_drop_oldest_depth_4);
  RUN_TEST(test_drop_oldest_depth_6);
  RUN_TEST(test_drop_oldest_depth_64);
  RUN_TEST(test_reject_depth_8_when_full);
  return UNITY_END();
}
