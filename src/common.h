#ifndef COMMON_H
#define COMMON_H
#include <devctl.h>
#include <stdint.h>

/* Payload layouts. The devctl command codes below are encoded once, from
 * the v1 type, and were never re-encoded when the v2 layout shipped.
 * That is the whole bug class devctl-pair exists to catch: the command
 * still matches, devctl() still returns success, and a readback of the
 * stored raw bytes still looks correct to the client -- while the
 * driver applied the fields in the opposite order. */
typedef struct { uint16_t left;  uint16_t right; } vol_v1_t;              /* v1: left,right */
typedef struct { uint16_t right; uint16_t left; uint16_t flags; uint16_t pad; } vol_v2_t; /* v2: right,left,flags,pad */

#define DCMD_AUDIO_SETVOL  __DIOTF(_DCMD_MISC, 1, vol_v1_t)
#define DCMD_AUDIO_GETVOL  __DIOF (_DCMD_MISC, 2, vol_v1_t)
/* Probe command (devctl-pair ground truth): returns what the driver
 * actually applied, always in canonical v1 order {left,right}. */
#define DCMD_AUDIO_APPLIED __DIOF (_DCMD_MISC, 3, vol_v1_t)
#endif
