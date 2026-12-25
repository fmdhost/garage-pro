#!/bin/bash
# CANDIDATE native-window macOS build (ad-hoc signed, for local verification only; NOT for release).
# Builds build_out/candidate/dist/SaveGarage.app as universal2 with the pywebview native window, then an ad-hoc dmg.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
OUT="build_out/candidate"
rm -rf "$OUT"
mkdir -p "$OUT"

.venv/bin/python -m PyInstaller "$ROOT/engine/main.py" --name SaveGarage --windowed --onedir --noconfirm --clean --target-arch universal2 \
  --icon "$ROOT/assets/icon.icns" --osx-bundle-identifier io.github.nothgm.savegarage \
  --distpath "$OUT/dist" --workpath "$OUT/work" --specpath "$OUT" \
  --paths "$ROOT/engine" \
  --add-data "$ROOT/vendor:vendor" --add-data "$ROOT/ui:ui" --add-data "$ROOT/engine/workers:engine/workers" --add-data "$ROOT/engine/bodysliders.json:." --add-data "$ROOT/engine/npcclothes.json:." \
  --add-data "$ROOT/LICENSE:." --add-data "$ROOT/CREDITS.md:." --add-data "$ROOT/README.md:." \
  --hidden-import app --hidden-import money --hidden-import garlic --hidden-import savedit --hidden-import statnames \
  --hidden-import sqlite3 --hidden-import ipaddress --hidden-import select --hidden-import uuid --hidden-import hashlib \
  --hidden-import tempfile --hidden-import argparse --hidden-import contextlib --hidden-import stat --hidden-import zipfile \
  --hidden-import runpy --hidden-import urllib.parse \
  --hidden-import macwindow --hidden-import webview.platforms.cocoa --hidden-import bottle --hidden-import proxy_tools \
  --collect-all cryptography --collect-all psutil \
  --collect-all webview --collect-all objc --collect-all AppKit --collect-all Foundation --collect-all WebKit \
  --collect-all Quartz --collect-all Security --collect-all UniformTypeIdentifiers --collect-submodules PyObjCTools

APP="$OUT/dist/SaveGarage.app"
PLIST="$APP/Contents/Info.plist"
# Native window: a normal app with a Dock icon and menu bar (NOT LSUIElement), so it looks like a program and can be quit.
plutil -replace LSUIElement -bool false "$PLIST"
plutil -replace NSLocalNetworkUsageDescription -string "Finds your PS5 and moves your save over your home network." "$PLIST"
plutil -replace NSHighResolutionCapable -bool true "$PLIST"
codesign --force --deep --sign - "$APP"
echo "=== app binary arch ==="
lipo -archs "$APP/Contents/MacOS/SaveGarage"
echo "Built $APP"
