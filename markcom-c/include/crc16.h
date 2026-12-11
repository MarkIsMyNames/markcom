#ifndef CRC16_H
#define CRC16_H

#include <stddef.h>
#include <stdint.h>

/* CRC-16/CCITT-FALSE: polynomial 0x1021, initial value 0xFFFF, no reflection, no final XOR.
 * The caller CHECKs its own length limit first. Up to 4093 bytes it catches every error of up to
 * 3 bits; longer inputs still get a CRC, with weaker guarantees (Koopman) */
uint16_t crc16_ccitt_false(const uint8_t* data, size_t len);

#endif
