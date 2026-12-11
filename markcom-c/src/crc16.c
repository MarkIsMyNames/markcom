#include "crc16.h"

#include <stddef.h>
#include <stdint.h>

#include "safe_assert.h"

uint16_t crc16_ccitt_false(const uint8_t* data, size_t len) {
  const uint32_t CRC_INIT = 0xFFFFU;
  const uint32_t CRC_POLY = 0x1021U;
  const uint32_t CRC_TOP_BIT = 0x8000U;
  const uint32_t CRC_MASK = 0xFFFFU;
  const uint32_t BYTE_BITS = 8U;
  CHECK(data != NULL);
  CHECK(len <= CRC16_MAX_BYTES);
  uint32_t crc = CRC_INIT;
  for (size_t byte_index = 0U; (byte_index < len) && (byte_index < CRC16_MAX_BYTES); byte_index++) {
    crc ^= (uint32_t)data[byte_index] << BYTE_BITS;
    for (unsigned bit_index = 0U; bit_index < BYTE_BITS; bit_index++) {
      crc = ((crc & CRC_TOP_BIT) != 0U) ? ((crc << 1U) ^ CRC_POLY) : (crc << 1U);
      crc &= CRC_MASK;
    }
  }
  return (uint16_t)crc;
}
