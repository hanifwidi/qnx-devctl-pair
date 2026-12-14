/* Audio volume client. Build with -DLAYOUT=1 or -DLAYOUT=2.
 * Requests left=20 right=80, verifies via GETVOL readback (the check
 * every real client does), then asks the devctl-pair probe what the
 * driver actually applied. Exit code 0 = applied matches requested,
 * 2 = silent mismatch detected. */
#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include <devctl.h>
#include <errno.h>
#include <string.h>
#include "common.h"

#ifndef LAYOUT
#define LAYOUT 1
#endif

static void hex(const char *label, const unsigned char *p, int n) {
    printf("%s bytes=", label);
    for (int i = 0; i < n; i++) printf("%s%02x", i ? " " : "", p[i]);
    printf("\n");
}

int main(void) {
    int fd = open("/dev/audiovol", O_RDWR);
    if (fd < 0) { perror("open /dev/audiovol"); return 1; }
    unsigned char payload[sizeof(vol_v2_t)];
    int payload_len;
    memset(payload, 0, sizeof(payload));
#if LAYOUT == 1
    { vol_v1_t want = { 20, 80 }; memcpy(payload, &want, sizeof(want)); payload_len = sizeof(want); }
#else
    { vol_v2_t want = { 80, 20, 0, 0 }; memcpy(payload, &want, sizeof(want)); payload_len = sizeof(want); }
#endif
    printf("client v%d REQUESTED left=20 right=80\n", LAYOUT);
    hex("client REQUESTED", payload, payload_len);
    int rc_set = devctl(fd, DCMD_AUDIO_SETVOL, payload, payload_len, NULL);
    printf("SETVOL rc=%d\n", rc_set);

    unsigned char back[sizeof(vol_v2_t)]; memset(back, 0, sizeof(back));
    int rc_get = devctl(fd, DCMD_AUDIO_GETVOL, back, payload_len, NULL);
    uint16_t rb_left, rb_right;
#if LAYOUT == 1
    { vol_v1_t g; memcpy(&g, back, sizeof(g)); rb_left = g.left; rb_right = g.right; }
#else
    { vol_v2_t g; memcpy(&g, back, sizeof(g)); rb_left = g.left; rb_right = g.right; }
#endif
    hex("client READBACK", back, payload_len);
    printf("GETVOL readback left=%u right=%u rc=%d -> %s\n", rb_left, rb_right, rc_get,
           (rb_left == 20 && rb_right == 80) ? "READBACK OK" : "READBACK MISMATCH");

    vol_v1_t applied = {0, 0};
    int rc_app = devctl(fd, DCMD_AUDIO_APPLIED, &applied, sizeof(applied), NULL);
    int ok = (applied.left == 20 && applied.right == 80);
    printf("APPLIED actual left=%u right=%u rc=%d -> %s\n", applied.left, applied.right, rc_app,
           ok ? "APPLIED OK" : "*** SILENT MISMATCH: readback lied, driver applied swapped channels ***");
    printf("VERDICT %s\n", ok ? "PASS" : "SILENT-MISMATCH");
    close(fd);
    return ok ? 0 : 2;
}
