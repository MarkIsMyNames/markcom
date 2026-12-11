#include "crc16.h"

#include <stddef.h>
#include <stdint.h>

#include "safe_assert.h"

uint16_t crc16_ccitt_false(const uint8_t* data, size_t len, size_t max_len) {
  const size_t MAX_BYTES = 4093U;
  const uint32_t CRC_INIT = 0xFFFFU;
  const uint32_t CRC_POLY = 0x1021U;
  const uint32_t CRC_TOP_BIT = 0x8000U;
  const uint32_t CRC_MASK = 0xFFFFU;
  const uint32_t BYTE_BITS = 8U;
  CHECK(data != NULL);
  CHECK(max_len <= MAX_BYTES);
  CHECK(len <= max_len);
  uint32_t crc = CRC_INIT;
  for (size_t i = 0U; (i < len) && (i < MAX_BYTES); i++) {
    crc ^= (uint32_t)data[i] << BYTE_BITS;
    for (unsigned b = 0U; b < BYTE_BITS; b++) {
      crc = ((crc & CRC_TOP_BIT) != 0U) ? ((crc << 1U) ^ CRC_POLY) : (crc << 1U);
      crc &= CRC_MASK;
    }
  }
  return (uint16_t)crc;
}
