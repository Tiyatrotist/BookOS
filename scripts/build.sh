#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

usage() {
  cat <<'EOF'
BookOS build entry point

Usage:
  sudo ./scripts/build.sh bootstrap-rootfs
  sudo ./scripts/build.sh install-desktop
  sudo ./scripts/build.sh clean
  ./scripts/build.sh info
  ./scripts/build.sh ui [BUNDLE.tar.gz]   yunluo UI overlay bundle (never flashable)

ui builds only missing artefacts under out/ (BOOKOS_REBUILD=1 rebuilds all) and
needs config/device.local.conf; see device/yunluo/UI-BRINGUP.md.
EOF
}

# Build one out/ artefact unless it already exists (keeps device-validated binaries).
build_artefact() {
  if [[ "${BOOKOS_REBUILD:-0}" == 1 || ! -f "$ROOT_DIR/$1" ]]; then
    echo "==> $2"
    # Pin each builder's destination so an exported OUTPUT cannot redirect it.
    OUTPUT="$ROOT_DIR/$1" "$ROOT_DIR/$2"
  else
    echo "==> keeping existing $1 (BOOKOS_REBUILD=1 to rebuild)"
  fi
}

case "${1:-}" in
  ui)
    build_artefact out/ui-tools/bookos-mtk-pq-bypass scripts/build-yunluo-pq-tool.sh
    build_artefact out/ui-tools/bookos-touch-bridge scripts/build-yunluo-touch-bridge.sh
    build_artefact out/ui-shim/libbookos-kwin-transform.so scripts/build-yunluo-ui-shim.sh
    build_artefact out/ui-audio/bookos-audio-bridge scripts/build-yunluo-audio-bridge.sh
    build_artefact out/ui-modules/hci_vhci.ko scripts/build-yunluo-vhci-module.sh
    exec python3 "$ROOT_DIR/scripts/package-yunluo-ui.py" \
      "${2:-$ROOT_DIR/out/bookos-yunluo-ui.tar.gz}"
    ;;
  bootstrap-rootfs)
    exec "$ROOT_DIR/scripts/bootstrap-rootfs.sh"
    ;;
  install-desktop)
    exec "$ROOT_DIR/scripts/install-desktop.sh"
    ;;
  clean)
    rm -rf "$ROOT_DIR/build/rootfs" "$ROOT_DIR/build/out"
    echo "BookOS build output cleaned."
    ;;
  info)
    # shellcheck disable=SC1091
    source "$ROOT_DIR/config/bookos.conf"
    printf 'Name: %s\nRelease: %s\nArchitecture: %s\n' \
      "$BOOKOS_NAME" "$BOOKOS_RELEASE" "$BOOKOS_ARCH"
    ;;
  *)
    usage
    exit 1
    ;;
esac
