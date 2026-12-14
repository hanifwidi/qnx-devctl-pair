#ifndef AUDIOVOL_H
#define AUDIOVOL_H
#include <stdint.h>
/* v1 payload layout: left first, then right. */
typedef struct {
    uint16_t left;
    uint16_t right;
} vol_payload_t;
#endif
