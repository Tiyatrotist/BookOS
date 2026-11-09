/*
 * Put the MTK vendor picture-quality blocks into neutral relay mode.
 *
 * Android's HWC normally initializes COLOR/CCORR/GAMMA/AAL/C3D/TDSHP. A
 * direct Linux DRM client does not, leaving active blocks with stale or empty
 * coefficients. The vendor driver's PQ persist-property ioctl provides the
 * synchronized CRTC-safe bypass path used here. This changes runtime display
 * registers only; it does not write a partition or persistent calibration.
 */

#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

#define DRM_IOCTL_BASE 'd'
#define DRM_COMMAND_BASE 0x40
#define DRM_MTK_PQ_PERSIST_PROPERTY 0x1f
#define DRM_IOCTL_MTK_PQ_PERSIST_PROPERTY \
    _IOWR(DRM_IOCTL_BASE, DRM_COMMAND_BASE + DRM_MTK_PQ_PERSIST_PROPERTY, \
          unsigned int[32])

enum pq_property {
    PQ_COLOR_BYPASS,
    PQ_CCORR_BYPASS,
    PQ_GAMMA_BYPASS,
    PQ_DITHER_BYPASS,
    PQ_AAL_BYPASS,
    PQ_C3D_BYPASS,
    PQ_TDSHP_BYPASS,
};

int main(int argc, char **argv)
{
    unsigned int properties[32] = {0};
    int bypass = 1;
    int fd;
    int i;

    if (argc == 2 && strcmp(argv[1], "neutral") == 0) {
        bypass = 1;
    } else if (argc == 2 && strcmp(argv[1], "vendor") == 0) {
        bypass = 0;
    } else {
        fprintf(stderr, "usage: %s neutral|vendor\n", argv[0]);
        return 2;
    }

    for (i = PQ_COLOR_BYPASS; i <= PQ_TDSHP_BYPASS; ++i)
        properties[i] = (unsigned int)bypass;

    fd = open("/dev/dri/card0", O_RDWR | O_CLOEXEC);
    if (fd < 0) {
        fprintf(stderr, "open /dev/dri/card0: %s\n", strerror(errno));
        return 3;
    }
    if (ioctl(fd, DRM_IOCTL_MTK_PQ_PERSIST_PROPERTY, properties) < 0) {
        fprintf(stderr, "MTK PQ persist-property ioctl: %s\n", strerror(errno));
        close(fd);
        return 4;
    }
    close(fd);
    printf("MTK PQ blocks: %s\n", bypass ? "neutral relay" : "vendor processing");
    return 0;
}
