#ifndef AUDIOVOL_H
#define AUDIOVOL_H
#include <stdint.h>
/* v2 payload layout: right first, then left, plus flags.
   The devctl command codes were NOT changed when this layout shipped. */
typedef struct {
    uint16_t right;
    uint16_t left;
    uint16_t flags;
    uint16_t pad;
} vol_payload_t;
#endif
