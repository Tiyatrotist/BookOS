# BookOS yunluo daily-use release candidate

Validated on Redmi Pad `yunluo` device `<DEVICE_SERIAL>` (see
`config/device.local.conf.example`), experimental slot
A. Slot B remains the untouched stock recovery anchor.

## Runtime baseline

- Kernel: `5.10.243-android12-9-gd92da041e3ad-dirty`
- Rootfs: Debian 13 ARM64, 8 GiB ext4 application image
- Desktop: Plasma 6 Wayland with the QPainter output transform
- Native panel: 1200x2000; default logical landscape: 1600x960 at 1.25 scale (1.5 is planned, see docs/mobile-ux-plan.md A6)
- Input: BookOS touchscreen bridge plus automatic sensor rotation
- On-screen input: Maliit Wayland keyboard, Turkish tablet layout with English
  available from its language selector and a persistent touch-sized hide button
- Audio: PipeWire Pulse FIFO sink into the guarded Bionic tinyalsa bridge
- Network: NetworkManager with Plasma integration
- Bluetooth: BlueZ 5.82 and KDE Bluetooth integration over the stock MediaTek
  `/dev/stpbt` transport and an exact-kernel Linux VHCI module

## Daily-use applications

- Firefox ESR
- Kate
- Plasma System Monitor
- Okular
- Gwenview
- Ark
- Spectacle
- KCalc
- KDE System Settings
- KDE Info Center
- Dolphin and Konsole from the desktop baseline

All application packages were installed from Debian trixie ARM64 packages and
the complete offline package set is retained under `work/apps/bundle-rc1`.

## Validated cold-boot behavior

- BookOS userspace starts automatically from slot A.
- Plymouth completes and releases DRM before Plasma starts.
- Plasma reaches a stable landscape Wayland desktop.
- Touch, sensor rotation and power-button helpers remain running.
- NetworkManager reaches ready state.
- The speaker sink starts at 35%, supports live volume and mute changes, and
  closes the PCM/powers down the audio route after playback.
- Automatic rotation publishes the QPainter scanout transform before KScreen
  changes geometry, preventing mixed old/new orientation frames.
- The direct DRM session places the MediaTek COLOR/CCORR/GAMMA/DITHER/AAL/C3D/
  TDSHP blocks into their documented neutral relay state. A physical primary-
  colour chart was correct after this change in both portrait and landscape.
- UPower's safe critical-power policy is installed and KDE PowerDevil's native
  battery/brightness UI package closure is present. Live inspection found that
  the MTK driver exposes its fuel-gauge `bms` endpoint as a second system
  battery, causing UPower's composite percentage to be wrong. A narrow kernel
  correction now marks only `bms` as an unknown measurement supply while
  retaining its name and properties for kernel/vendor clients. That new kernel
  must pass the normal offline boot checks and a later controlled boot before
  the native battery indicator is called validated.
- Maliit starts through KWin's private Wayland input-method connection. A real
  Qt text field reports text-input support and the keyboard reaches
  `active=true`, `visible=true` in the automated session test.
- Maliit's standard `Keyboard.hide()` action is exposed in a dedicated
  56-by-48 logical-pixel control beside the suggestion strip. The modified QML
  loaded without parser errors and reported the expected 1600-by-374 input
  panel geometry on the live device.
- Firefox ESR, Kate, KCalc, Gwenview, Okular and Plasma System Monitor launch
  successfully in the real Wayland session.
- Bluetooth starts without operator intervention after a cold boot. The
  controller is powered and pairable as `BookOS`; BR/EDR, LE and secure
  connections are enabled. A ten-second live scan discovered three nearby
  devices on boot ID `<boot-id>`.
- KDE loads `bluedevil`, and PipeWire registers the Bluetooth audio codec
  endpoints. The MediaTek firmware's false `LMP_SYNC_TRAIN` capability is
  corrected in the userspace H4 bridge before the packet reaches Linux VHCI.
- Wi-Fi hardware, `wlan0`, NetworkManager and Plasma's network module are
  ready. The release does not embed a private Wi-Fi credential.

## Release artefacts

- `out/bookos-yunluo-ui-wayland-rc33.tar.gz`
  - Adds the safe UPower policy, reproducible PowerDevil package selection and
    a backlight helper compatible with both the current LED and new standard
    backlight interfaces; a second build was byte-identical
  - SHA-256: `ebd36bd108bc4d76ff63b580bc6f0fd6ff5247234d8391d2f371525dceca5fd0`
- `out/ui-modules/hci_vhci.ko`
  - SHA-256: `ab25a31f0d8fe541d6249659603fe95460439baad1037777b20f663d553afe4c`
  - Vermagic: `5.10.243-android12-9-gd92da041e3ad-dirty SMP preempt mod_unload modversions aarch64`
- `work/rootfs-expansion/bookos-rootfs-rc13-8g.ext4.gz`
  - SHA-256: `5fa17102c026d1d61a7b4ee07eee23c3f990e8ea96293e76ba5c05b7fee84453`
- `work/apps/bundle-rc1/SHA256SUMS`
  - SHA-256: `e9f385d389225e5199eb8b2abb926ded7267f1374e6745c70ca841b82e6b66d3`
- `work/apps/audio-tools-rc1/SHA256SUMS`
  - SHA-256: `025f5bff0cf7dc1c75f3a9ffdb1f087160b2262aaba7619577beb9bf6a238fa6`
- `work/input-method-rc1/SHA256SUMS`
  - 39-file ARM64 Maliit/Qt Wayland closure, verified before installation
  - SHA-256: `d00796ecf53255abf4d7b481dee46134ba8ac9bd0d915b6c7dfb413a9695b5d3`
- `work/bluetooth-bluez/deploy/SHA256SUMS`
  - BlueZ, Bluedevil, OBEX and PipeWire Bluetooth codec package closure
  - SHA-256: `64b5d0120c3a71538e8534be463269f794acaba088afa1f61034891e245ec6ae`
- `work/system-tools-rc1/SHA256SUMS`
  - KDE System Settings and Info Center four-package offline closure
  - Revalidated against Debian package metadata and the live package inventory
  - SHA-256: `2a42608f3d919930614bffcbd00dd3fc62f8e929df2f5db2ed9611d6fddd2415`
- `work/powerdevil-rc1/SHA256SUMS`
  - KDE PowerDevil and its six-package ARM64 offline closure
  - Installed package hashes were verified before the live rootfs update
  - SHA-256: `2d988e9c7f7cd6c0b16304294d66926512055e829b1bfa1e516050f89ff210a2`
- `out/bookos-yunluo-system-tools-rc1.tar.gz`
  - Deterministic offline installer bundle; a second build was byte-identical
  - SHA-256: `3ca7b66e630a658d0fc601846d78be0fbe5b0358f0160b6753f4f53026ddd1a3`
- `kernel/android-build/out/preflight-power-rc2/boot-RC-UNSIGNED.img`
  - Header-v4 BookOS kernel candidate with the built-in standard backlight
    bridge; not installed in this iteration
  - SHA-256: `3eaf4eca1089118039a23552d9512b280cce341af9c1214c434639958bfaef45`
- `kernel/android-build/out/preflight-power-rc2/vendor_boot-RC-UNSIGNED.img`
  - Contains the verified display LED, brightness and BMS replacements;
    343/343 direct and closure
  - SHA-256: `44c5df6187379fd9aca2adc68cb90153736d4b6e79462d0123439bf92b1176b0`
- `kernel/android-build/out/preflight-power-rc2/bookos-yunluo-vendor-module-replacements.tar`
  - Deterministic three-module replacement package
  - SHA-256: `fcc5d4c8c608d5ba03bf38484b15dbd361eb9e26a20d86adfc5f37ff78bd038e`

The compressed rootfs is the clean 8 GiB base. Reproduction applies the
retained offline application, audio, input-method and Bluetooth package sets,
runs `scripts/build-yunluo-vhci-module.sh`, installs the system-tools RC1 and
PowerDevil closures, and installs UI RC33. The system-tools install completed on boot ID
`<boot-id>`; both applications opened successfully
in the real Plasma Wayland session and the package database remained clean.
The pre-install package database backup is
`/var/backups/bookos-system-tools/20260924T183639`. The live device contains
these changes. No commit or push is part of this release-candidate procedure.
