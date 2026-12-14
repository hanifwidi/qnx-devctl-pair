/* QNX resource manager simulating an audio volume driver.
 * Build with -DLAYOUT=1 (old firmware) or -DLAYOUT=2 (new firmware).
 * The driver stores the raw SETVOL bytes and returns them verbatim on
 * GETVOL (so any client's readback looks correct), but APPLIES the
 * payload according to its own layout. DCMD_AUDIO_APPLIED exposes the
 * applied state in canonical {left,right} order for the probe. */
#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/resmgr.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
#include "common.h"

#ifndef LAYOUT
#define LAYOUT 2
#endif

static uint16_t applied_left = 0, applied_right = 0;
static unsigned char stored_raw[sizeof(vol_v2_t)];
static int stored_len = 0;

static int io_devctl(resmgr_context_t *ctp, io_devctl_t *msg, RESMGR_OCB_T *ocb) {
    int nbytes = 0;
    switch (msg->i.dcmd) {
    case DCMD_AUDIO_SETVOL: {
        int len = msg->i.nbytes;
        if (len > (int)sizeof(stored_raw)) len = sizeof(stored_raw);
        memset(stored_raw, 0, sizeof(stored_raw));
        memcpy(stored_raw, _DEVCTL_DATA(msg->i), len);
        stored_len = len;
#if LAYOUT == 1
        { vol_v1_t v; memcpy(&v, stored_raw, sizeof(v));
          applied_left = v.left; applied_right = v.right; }
#else
        { vol_v2_t v; memcpy(&v, stored_raw, sizeof(v));
          applied_right = v.right; applied_left = v.left; }
#endif
        printf("driver v%d SETVOL raw=%02x %02x %02x %02x applied left=%u right=%u\n",
               LAYOUT, stored_raw[0], stored_raw[1], stored_raw[2], stored_raw[3],
               applied_left, applied_right);
        fflush(stdout);
        nbytes = 0;
        break; }
    case DCMD_AUDIO_GETVOL: {
        int len = stored_len > 0 ? stored_len : (int)sizeof(vol_v1_t);
        memcpy(_DEVCTL_DATA(msg->o), stored_raw, len);
        nbytes = len;
        break; }
    case DCMD_AUDIO_APPLIED: {
        vol_v1_t a = { applied_left, applied_right };
        memcpy(_DEVCTL_DATA(msg->o), &a, sizeof(a));
        nbytes = sizeof(a);
        break; }
    default:
        return ENOSYS;
    }
    msg->o.ret_val = 0;
    msg->o.nbytes = nbytes;
    return _RESMGR_PTR(ctp, &msg->o, sizeof(msg->o) + nbytes);
}

int main(void) {
    dispatch_t *dpp = dispatch_create();
    resmgr_attr_t attr; memset(&attr, 0, sizeof(attr));
    attr.nparts_max = 1; attr.msg_max_size = 2048;
    resmgr_connect_funcs_t connect_funcs; resmgr_io_funcs_t io_funcs;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect_funcs, _RESMGR_IO_NFUNCS, &io_funcs);
    io_funcs.devctl = io_devctl;
    iofunc_attr_t ioattr; iofunc_attr_init(&ioattr, S_IFCHR | 0666, NULL, NULL);
    int id = resmgr_attach(dpp, &attr, "/dev/audiovol", _FTYPE_ANY, 0,
                           &connect_funcs, &io_funcs, &ioattr);
    if (id == -1) { perror("resmgr_attach"); return 1; }
    printf("driver v%d ready\n", LAYOUT); fflush(stdout);
    dispatch_context_t *ctp = dispatch_context_alloc(dpp);
    while (1) { ctp = dispatch_block(ctp); if (ctp) dispatch_handler(ctp); }
    return 0;
}
