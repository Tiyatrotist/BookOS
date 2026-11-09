/* Bridge PipeWire's raw S16LE FIFO to yunluo's Android tinyalsa PCM. */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include <tinyalsa/asoundlib.h>

static volatile sig_atomic_t running = 1;
static void stop_running(int signal_number) { (void)signal_number; running = 0; }
static const char *active_marker = "/data/local/tmp/bookos-audio-active";

static void set_active(int active) {
    if (!active) {
        unlink(active_marker);
        return;
    }
    int fd = open(active_marker, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd >= 0) close(fd);
}

int main(int argc, char **argv) {
    const char *fifo = argc > 1 ? argv[1] :
        "/data/local/bookos-root/run/user/1000/bookos-speakers.fifo";
    struct pcm_config config = {
        .channels = 2,
        .rate = 48000,
        .period_size = 1024,
        .period_count = 4,
        .format = PCM_FORMAT_S16_LE,
        .start_threshold = 0,
        .stop_threshold = 0,
        .silence_threshold = 0,
    };
    unsigned char buffer[16384];

    signal(SIGINT, stop_running);
    signal(SIGTERM, stop_running);
    set_active(0);

    while (running) {
        int fd = open(fifo, O_RDONLY);
        if (fd < 0) {
            if (errno != ENOENT && errno != EINTR)
                fprintf(stderr, "audio bridge: open %s: %s\n", fifo, strerror(errno));
            usleep(100000);
            continue;
        }

        struct pcm *pcm = NULL;
        while (running) {
            struct pollfd ready = { .fd = fd, .events = POLLIN };
            int poll_result = poll(&ready, 1, 250);
            if (poll_result == 0) {
                if (pcm) {
                    pcm_close(pcm);
                    pcm = NULL;
                    set_active(0);
                }
                continue;
            }
            if (poll_result < 0) {
                if (errno == EINTR) continue;
                fprintf(stderr, "audio bridge: poll: %s\n", strerror(errno));
                break;
            }
            ssize_t count = read(fd, buffer, sizeof(buffer));
            if (count == 0) break;
            if (count < 0) {
                if (errno == EINTR) continue;
                fprintf(stderr, "audio bridge: read: %s\n", strerror(errno));
                break;
            }
            /* Whole stereo S16LE frames only. */
            count -= count % 4;
            if (count == 0) continue;
            if (pcm == NULL) {
                set_active(1);
                /* Let the route monitor power and settle all four smart PAs. */
                usleep(200000);
                pcm = pcm_open(0, 0, PCM_OUT, &config);
                if (pcm == NULL || !pcm_is_ready(pcm)) {
                    fprintf(stderr, "audio bridge: PCM open failed: %s\n",
                            pcm ? pcm_get_error(pcm) : "no handle");
                    if (pcm) pcm_close(pcm);
                    pcm = NULL;
                    set_active(0);
                    usleep(100000);
                    continue;
                }
            }
            if (pcm_write(pcm, buffer, (unsigned int)count) != 0) {
                fprintf(stderr, "audio bridge: PCM write failed: %s\n",
                        pcm_get_error(pcm));
                pcm_close(pcm);
                pcm = NULL;
                set_active(0);
            }
        }
        if (pcm) pcm_close(pcm);
        set_active(0);
        close(fd);
    }
    set_active(0);
    return 0;
}
