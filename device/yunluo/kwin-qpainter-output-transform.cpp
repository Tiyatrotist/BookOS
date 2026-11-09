/*
 * Work around KWin 6.3's DRM QPainter backend losing the output transform.
 *
 * DrmQPainterLayer records the transform on OutputLayer, but its QImage
 * RenderTarget is always constructed with OutputTransform::Normal.  The
 * QPainter renderer therefore stretches a landscape workspace into the
 * panel's native portrait buffer.  Interpose the single main-scene
 * QPainter::setWindow call and install the board's required software
 * transform.  Other QPainters and other buffer sizes pass through unchanged.
 */

#include <QPaintDevice>
#include <QPainter>
#include <QRect>
#include <QTransform>

#include <dlfcn.h>
#include <cstdint>
#include <cstdio>
#include <cstring>

struct libinput_event_touch;

namespace {
using SetWindow = void (*)(QPainter *, const QRect &);

SetWindow originalSetWindow()
{
    static auto function = reinterpret_cast<SetWindow>(
        dlsym(RTLD_NEXT, "_ZN8QPainter9setWindowERK5QRect"));
    return function;
}

enum class Orientation {
    Portrait,
    PortraitInverted,
    LandscapeRight,
    LandscapeLeft,
};

Orientation orientation()
{
    char buffer[256] = {};
    if (FILE *file = std::fopen(
            "/home/bookos/.config/bookos/orientation-wayland.json", "r")) {
        const auto count = std::fread(buffer, 1, sizeof(buffer) - 1, file);
        buffer[count] = 0;
        std::fclose(file);
    }
    if (std::strstr(buffer, "portrait-inverted")) {
        return Orientation::PortraitInverted;
    }
    if (std::strstr(buffer, "landscape-left")) {
        return Orientation::LandscapeLeft;
    }
    if (std::strstr(buffer, "portrait")) {
        return Orientation::Portrait;
    }
    return Orientation::LandscapeRight;
}

bool isKWinWayland()
{
    char command[64] = {};
    if (FILE *file = std::fopen("/proc/self/comm", "r")) {
        std::fgets(command, sizeof(command), file);
        std::fclose(file);
    }
    return std::strncmp(command, "kwin_wayland", 12) == 0;
}

void recordApplied(Orientation mode)
{
    static unsigned recorded = 0;
    const unsigned bit = 1U << static_cast<unsigned>(mode);
    if (recorded & bit) {
        return;
    }
    recorded |= bit;
    if (FILE *file = std::fopen("/tmp/bookos-kwin-transform.log", "a")) {
        std::fprintf(file, "applied orientation=%u buffer=1200x2000\n",
                     static_cast<unsigned>(mode));
        std::fclose(file);
    }
}

void recordTouch(char axis, double raw, double corrected, std::uint32_t extent)
{
    static unsigned recorded = 0;
    if (recorded++ >= 16) {
        return;
    }
    if (FILE *file = std::fopen("/tmp/bookos-touch-transform.log", "a")) {
        std::fprintf(file, "%c raw=%.3f corrected=%.3f extent=%u\n",
                     axis, raw, corrected, extent);
        std::fclose(file);
    }
}
}

extern "C" double libinput_event_touch_get_x_transformed(
    libinput_event_touch *event, std::uint32_t width)
{
    using Function = double (*)(libinput_event_touch *, std::uint32_t);
    static auto original = reinterpret_cast<Function>(
        dlsym(RTLD_NEXT, "libinput_event_touch_get_x_transformed"));
    const double value = original(event, width);
    if (!isKWinWayland()) {
        return value;
    }
    const double corrected = static_cast<double>(width) - value;
    recordTouch('x', value, corrected, width);
    return corrected;
}

extern "C" double libinput_event_touch_get_y_transformed(
    libinput_event_touch *event, std::uint32_t height)
{
    using Function = double (*)(libinput_event_touch *, std::uint32_t);
    static auto original = reinterpret_cast<Function>(
        dlsym(RTLD_NEXT, "libinput_event_touch_get_y_transformed"));
    const double value = original(event, height);
    if (!isKWinWayland()) {
        return value;
    }
    const double corrected = static_cast<double>(height) - value;
    recordTouch('y', value, corrected, height);
    return corrected;
}

void QPainter::setWindow(const QRect &rectangle)
{
    const auto original = originalSetWindow();
    QPaintDevice *paintDevice = device();
    if (!original || !isKWinWayland() || !paintDevice ||
        paintDevice->width() != 1200 ||
        paintDevice->height() != 2000) {
        if (original) {
            original(this, rectangle);
        }
        return;
    }

    // KWin's main scene is 1600x960 or 960x1600 at scale 1.25.  Restrict the
    // interposition to those exact dimensions so decorations, cursors and
    // screenshots keep the stock Qt behavior.
    const bool landscape = rectangle.size() == QSize(1600, 960);
    const bool portrait = rectangle.size() == QSize(960, 1600);
    if (!landscape && !portrait) {
        original(this, rectangle);
        return;
    }

    const Orientation mode = orientation();
    recordApplied(mode);
    if (mode == Orientation::Portrait) {
        original(this, rectangle);
        return;
    }

    // Disable QPainter's window-to-viewport stretch and map logical desktop
    // coordinates into the native 1200x2000 portrait scanout buffer.
    original(this, QRect(0, 0, 1200, 2000));
    constexpr qreal scale = 1.25;
    switch (mode) {
    case Orientation::LandscapeRight:
        setWorldTransform(QTransform(0, scale, -scale, 0, 1200, 0));
        break;
    case Orientation::LandscapeLeft:
        setWorldTransform(QTransform(0, -scale, scale, 0, 0, 2000));
        break;
    case Orientation::PortraitInverted:
        setWorldTransform(QTransform(-scale, 0, 0, -scale, 1200, 2000));
        break;
    case Orientation::Portrait:
        break;
    }
}
