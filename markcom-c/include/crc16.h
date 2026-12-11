#ifndef CRC16_H
#define CRC16_H

#include <stddef.h>
#include <stdint.h>

/* CRC-16/CCITT-FALSE: polynomial 0x1021, initial value 0xFFFF, no reflection, no final XOR.
 * CHECKs len against CRC16_MAX_BYTES, which the project sets with MARKCOM_C_CRC16_MAX_BYTES */
uint16_t crc16_ccitt_false(const uint8_t* data, size_t len);

#endif
