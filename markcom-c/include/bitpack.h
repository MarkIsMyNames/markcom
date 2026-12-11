#ifndef BITPACK_H
#define BITPACK_H

#include <stddef.h>
#include <stdint.h>

/* largest buffer: a 16-bit length's range */
enum { BITPACK_MAX_BYTES = UINT16_MAX };

typedef struct {
  uint8_t* buf;
  size_t cap;
  size_t bit_pos;
} bit_writer_t;

typedef struct {
  const uint8_t* buf;
  size_t len;
  size_t bit_pos;
} bit_reader_t;

void bit_writer_init(bit_writer_t* writer, uint8_t* buf, size_t cap);
void bit_write(bit_writer_t* writer, uint32_t value, unsigned bits);
void bit_reader_init(bit_reader_t* reader, const uint8_t* buf, size_t len);
uint32_t bit_read(bit_reader_t* reader, unsigned bits);

#endif
