# BookOS

> **Linux. Reimagined for Touch.**

BookOS is a tablet-first Linux distribution project built around Debian ARM64, KDE Plasma, Wayland, and a custom **Fusion** user experience.

The initial hardware target is the Xiaomi Redmi Pad (`yunluo`, MT6789/MT8781V / Helio G99), while the project architecture is intended to support additional tablet hardware in the future.

## Vision

BookOS aims to combine:

- A full Linux desktop environment
- A touch-first tablet experience
- A fast, customizable KDE/Wayland foundation
- Automatic tablet/desktop workflow adaptation
- BookOS branding, icons, themes, and system UI
- Optional Android application support through Waydroid

## Fusion UX

Fusion is the primary BookOS design direction:

- **Tablet Mode:** BookOS-first touch interface with large controls and gestures
- **Desktop Mode:** traditional KDE Plasma workflow for keyboard and mouse
- **Shared foundation:** both modes run on the same Linux/Wayland system

## Project Status

🚧 **Early development — architecture and build system stage.**

No BookOS image is currently considered production-ready.

## Target Stack

| Layer | Initial target |
|---|---|
| Base | Debian ARM64 |
| Desktop | KDE Plasma |
| Display stack | Wayland |
| Tablet shell | BookOS Fusion |
| Android compatibility | Waydroid (later) |
| Initial device | Xiaomi Redmi Pad / `yunluo` |
| Architecture | ARM64 |

## Repository Layout

```text
BookOS/
├── config/        # Build/package configuration; device.local.conf (ignored) holds the unit serial
├── device/yunluo/ # Redmi Pad runtime: launchers, Plasma Wayland session, UI helpers, Plymouth
├── docs/          # Architecture, kernel, boot integration and release-candidate notes
├── kernel/        # Kernel build profile and patches (sources/toolchains fetched, ignored)
├── scripts/       # Build, packaging and offline validation scripts
├── tests/         # Offline unit tests (python3 -m unittest discover -s tests)
├── build/         # Generated rootfs (ignored)
├── out/           # Generated artefacts and UI bundles (ignored)
├── stock/         # Stock firmware for recovery (ignored, never committed)
└── work/          # Local evidence and scratch builds (ignored)
```

Planned, not yet present: `apps/` (BookOS applications), `branding/` and `kde/`
(Fusion shell and Plasma customization).

## Development

Development runs on Windows + WSL2 (Debian 13) with ARM64 cross-compilation.

```sh
./scripts/build.sh info                     # configuration summary
sudo ./scripts/build.sh bootstrap-rootfs    # Debian ARM64 rootfs (also the cross-build sysroot)
./scripts/build-kernel.sh build             # validated yunluo kernel
./scripts/build.sh ui                       # UI overlay bundle, see device/yunluo/UI-BRINGUP.md
python3 -m unittest discover -s tests       # offline tests
```

Builds aim to be reproducible, and generated artefacts stay out of Git.

Kernel workflows:

- [WSL kernel build](docs/kernel-build.md)
- [Offline boot/vendor_boot integration](docs/boot-integration.md)
- [Pre-flash release-candidate gate](docs/preflash-rc.md)
- [Yunluo daily-use release candidate](docs/daily-driver-rc.md)

## License

BookOS project files are licensed under the MIT License unless a subdirectory or component states otherwise. Third-party components retain their respective licenses.
