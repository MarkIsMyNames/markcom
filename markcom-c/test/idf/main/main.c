#include <stdint.h>

#include "bitpack.h"
#include "check.h"
#include "crc16.h"
#include "ring.h"

enum { DEPTH = 4, PACKED_BYTES = 2, NIBBLE_BITS = 4, NIBBLE = 0xA };

void check_fail_safe(void) {}

void app_main(void) {
  static uint8_t storage[DEPTH * sizeof(uint32_t)];
  ring_t ring;
  ring_init(&ring, storage, sizeof(uint32_t), DEPTH);
  const uint32_t value = 1U;
  CHECK(ring_push_reject(&ring, &value));

  uint8_t packed[PACKED_BYTES];
  bit_writer_t writer;
  bit_writer_init(&writer, packed, sizeof packed);
  bit_write(&writer, NIBBLE, NIBBLE_BITS);
  CHECK(crc16_ccitt_false(packed, sizeof packed) != 0U);
}
