// SPDX-License-Identifier: GPL-2.0-only
/*
 * Convert yunluo's MT-only touchscreen stream into a conventional absolute
 * pointer.  Xorg's evdev driver needs ABS_X/ABS_Y, while the Novatek Android
 * driver exposes only ABS_MT_POSITION_X/Y.
 */
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <signal.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/prctl.h>
#include <unistd.h>

#define SLOT_COUNT 16

struct touch_slot {
    bool active;
    int x;
    int y;
};

static volatile sig_atomic_t running = 1;

static void stop_running(int signal_number)
{
    (void)signal_number;
    running = 0;
}

static int emit(int fd, unsigned short type, unsigned short code, int value)
{
    struct input_event event = { .type = type, .code = code, .value = value };
    return write(fd, &event, sizeof(event)) == sizeof(event) ? 0 : -1;
}

static void set_abs_range(int fd, unsigned int code, int minimum, int maximum)
{
    struct uinput_abs_setup setup = {
        .code = code,
        .absinfo = { .minimum = minimum, .maximum = maximum },
    };

    if (ioctl(fd, UI_ABS_SETUP, &setup) < 0) {
        perror("UI_ABS_SETUP");
        exit(4);
    }
}

int main(int argc, char **argv)
{
    const char *source = argc > 1 ? argv[1] : "/dev/input/event4";
    struct input_absinfo x_info, y_info;
    struct touch_slot slots[SLOT_COUNT] = {0};
    struct uinput_setup setup = {
        .id = { .bustype = BUS_VIRTUAL, .vendor = 0x424f, .product = 0x4f53,
                .version = 1 },
    };
    struct input_event event;
    int current_slot = 0;
    int previous_primary = -1;
    int input_fd, output_fd;

    snprintf(setup.name, sizeof(setup.name), "BookOS Yunluo Touch Bridge");
    prctl(PR_SET_NAME, "bookos-touch", 0, 0, 0);
    input_fd = open(source, O_RDONLY | O_CLOEXEC);
    if (input_fd < 0) {
        perror(source);
        return 2;
    }
    if (ioctl(input_fd, EVIOCGABS(ABS_MT_POSITION_X), &x_info) < 0 ||
        ioctl(input_fd, EVIOCGABS(ABS_MT_POSITION_Y), &y_info) < 0) {
        perror("touchscreen MT axis query");
        return 3;
    }

    output_fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    if (output_fd < 0) {
        perror("/dev/uinput");
        return 3;
    }
    if (ioctl(output_fd, UI_SET_EVBIT, EV_KEY) < 0 ||
        ioctl(output_fd, UI_SET_KEYBIT, BTN_TOUCH) < 0 ||
        ioctl(output_fd, UI_SET_EVBIT, EV_ABS) < 0 ||
        ioctl(output_fd, UI_SET_ABSBIT, ABS_X) < 0 ||
        ioctl(output_fd, UI_SET_ABSBIT, ABS_Y) < 0 ||
        ioctl(output_fd, UI_SET_PROPBIT, INPUT_PROP_DIRECT) < 0) {
        perror("uinput capability setup");
        return 4;
    }
    set_abs_range(output_fd, ABS_X, x_info.minimum, x_info.maximum);
    set_abs_range(output_fd, ABS_Y, y_info.minimum, y_info.maximum);
    if (ioctl(output_fd, UI_DEV_SETUP, &setup) < 0 ||
        ioctl(output_fd, UI_DEV_CREATE) < 0) {
        perror("uinput device creation");
        return 4;
    }

    printf("ready source=%s x=%d..%d y=%d..%d\n", source,
           x_info.minimum, x_info.maximum, y_info.minimum, y_info.maximum);
    fflush(stdout);
    signal(SIGINT, stop_running);

    while (running && read(input_fd, &event, sizeof(event)) == sizeof(event)) {
        if (event.type == EV_ABS) {
            if (event.code == ABS_MT_SLOT && event.value >= 0 &&
                event.value < SLOT_COUNT) {
                current_slot = event.value;
            } else if (event.code == ABS_MT_TRACKING_ID) {
                slots[current_slot].active = event.value >= 0;
            } else if (event.code == ABS_MT_POSITION_X) {
                slots[current_slot].x = event.value;
            } else if (event.code == ABS_MT_POSITION_Y) {
                slots[current_slot].y = event.value;
            }
        } else if (event.type == EV_SYN && event.code == SYN_REPORT) {
            int primary = -1;
            int i;

            for (i = 0; i < SLOT_COUNT; ++i) {
                if (slots[i].active) {
                    primary = i;
                    break;
                }
            }
            if (primary >= 0) {
                emit(output_fd, EV_ABS, ABS_X, slots[primary].x);
                emit(output_fd, EV_ABS, ABS_Y, slots[primary].y);
            }
            if ((primary >= 0) != (previous_primary >= 0)) {
                emit(output_fd, EV_KEY, BTN_TOUCH, primary >= 0);
            }
            emit(output_fd, EV_SYN, SYN_REPORT, 0);
            previous_primary = primary;
        }
    }

    ioctl(output_fd, UI_DEV_DESTROY);
    close(output_fd);
    close(input_fd);
    return running ? 5 : 0;
}
