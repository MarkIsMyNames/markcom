#ifndef CRC16_H
#define CRC16_H

#include <stddef.h>
#include <stdint.h>

/* longest input: a 16-bit length's range, and the loop's fixed bound */
enum { CRC16_MAX_BYTES = UINT16_MAX };

/* CRC-16/CCITT-FALSE: polynomial 0x1021, initial value 0xFFFF, no reflection, no final XOR */
uint16_t crc16_ccitt_false(const uint8_t* data, size_t len);

#endif
