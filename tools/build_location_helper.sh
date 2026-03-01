#!/bin/sh
set -e

ROOT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
APP_DIR="${ROOT_DIR}/tools/LocationHelper.app"
MACOS_DIR="${APP_DIR}/Contents/MacOS"
MODULE_CACHE="${ROOT_DIR}/tools/.swift-module-cache"
TMP_DIR="${ROOT_DIR}/tools/.swift-tmp"

mkdir -p "${MACOS_DIR}"
mkdir -p "${MODULE_CACHE}"
mkdir -p "${TMP_DIR}"

TMPDIR="${TMP_DIR}" \
xcrun --sdk macosx swiftc \
  "${ROOT_DIR}/tools/location-helper/LocationHelper.swift" \
  -framework CoreLocation \
  -module-cache-path "${MODULE_CACHE}" \
  -Xcc -fmodules-cache-path="${MODULE_CACHE}" \
  -o "${MACOS_DIR}/LocationHelper"

chmod +x "${MACOS_DIR}/LocationHelper"
