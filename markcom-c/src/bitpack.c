#include "bitpack.h"

#include <stdint.h>
#include <string.h>

#include "safe_assert.h"

enum { BITS_PER_BYTE = 8, MAX_FIELD_BITS = 32 };

void bit_writer_init(bit_writer_t* writer, uint8_t* buf, size_t cap) {
  CHECK(writer != NULL);
  CHECK(buf != NULL);
  CHECK(cap <= BITPACK_MAX_BYTES);
  (void)memset(buf, 0, cap);
  writer->buf = buf;
  writer->cap = cap;
  writer->bit_pos = 0U;
}

void bit_write(bit_writer_t* writer, uint32_t value, unsigned bits) {
  CHECK(writer != NULL);
  CHECK((bits >= 1U) && (bits <= MAX_FIELD_BITS));
  CHECK((writer->bit_pos + bits) <= (writer->cap * BITS_PER_BYTE));
  CHECK((bits == MAX_FIELD_BITS) || ((value >> bits) == 0U));
  for (unsigned bit_index = 0U; (bit_index < bits) && (bit_index < MAX_FIELD_BITS); bit_index++) {
    const size_t pos = writer->bit_pos + bit_index;
    const uint8_t bit = (uint8_t)((value >> bit_index) & 1U);
    writer->buf[pos / BITS_PER_BYTE] |= (uint8_t)(bit << (pos % BITS_PER_BYTE));
  }
  writer->bit_pos += bits;
}

void bit_reader_init(bit_reader_t* reader, const uint8_t* buf, size_t len) {
  CHECK(reader != NULL);
  CHECK(buf != NULL);
  CHECK(len <= BITPACK_MAX_BYTES);
  reader->buf = buf;
  reader->len = len;
  reader->bit_pos = 0U;
}

uint32_t bit_read(bit_reader_t* reader, unsigned bits) {
  CHECK(reader != NULL);
  CHECK((bits >= 1U) && (bits <= MAX_FIELD_BITS));
  CHECK((reader->bit_pos + bits) <= (reader->len * BITS_PER_BYTE));
  uint32_t value = 0U;
  for (unsigned bit_index = 0U; (bit_index < bits) && (bit_index < MAX_FIELD_BITS); bit_index++) {
    const size_t pos = reader->bit_pos + bit_index;
    const uint32_t bit = ((uint32_t)reader->buf[pos / BITS_PER_BYTE] >> (pos % BITS_PER_BYTE)) & 1U;
    value |= bit << bit_index;
  }
  reader->bit_pos += bits;
  return value;
}
