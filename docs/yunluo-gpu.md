# Yunluo GPU acceleration status

The Redmi Pad exposes its Mali-G57 MC2 as `/dev/mali0` through MediaTek's
Android `mali_kbase_mt6789` module.  It does not expose a DRM render node;
`/dev/dri` currently contains only the MediaTek display controller at `card0`.
Consequently Debian Mesa cannot select Panfrost and KWin uses its CPU QPainter
backend.

The stock Android graphics libraries are not drop-in Linux EGL libraries.
`libGLES_mali.so` targets Android 31/Bionic and depends on Android native
window, gralloc, HIDL, dmabufheap, ION and MediaTek GED libraries.  Copying it
over Debian's EGL implementation would break the desktop ABI and is not a
valid acceleration path.

Mesa supports OpenGL ES 3.1 on Mali-G57, but requires the Panfrost DRM kernel
interface.  The current 5.10 tree's Panfrost driver matches Midgard/Bifrost
devices only and the verified BookOS configuration has
`CONFIG_DRM_PANFROST=n`; the vendor device tree binds the GPU to MediaTek's
Valhall kbase integration.  Switching drivers therefore requires a separately
tested kernel/device-tree port with working MT6789 clocks, power domains,
IOMMU and frequency control.  It must not be attempted as a userspace package
change.

Safe next steps are:

1. retain the working QPainter desktop and slot-B recovery anchor;
2. build a separate, offline Panfrost/MT6789 feasibility branch;
3. require a DRM render node and a surfaceless Mesa smoke test before enabling
   KWin OpenGL;
4. test any future GPU kernel only in slot A under the existing boot preflight
   and recovery rules.

References:

- <https://docs.mesa3d.org/drivers/panfrost.html>
- <https://docs.kernel.org/gpu/panfrost.html>
