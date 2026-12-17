#!/bin/bash
# Builds build_out/dist/GaragePro.app and build_out/dist/GaragePro-macos-<arch>.zip for the CPU of the Mac that runs it.
# (Garage Pro: its own name, icon and bundle identifier, NOTICE term 4.)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PY="${PYTHON:-python3}"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/pip install -q -r requirements.txt pyinstaller "pywebview>=5,<7"   # pywebview: Garage Pro's own window

# Garage Pro's version: CI passes GP_VERSION (<VERSION>.<run number>); a build on your own Mac is <VERSION>.0-dev
GP_VERSION="${GP_VERSION:-$(tr -d '[:space:]' < VERSION).0-dev}"
mkdir -p build_out
printf '{"version": "%s", "arch": "%s", "commit": "%s"}\n' "$GP_VERSION" "$(uname -m)" "$(git rev-parse --short HEAD 2>/dev/null || echo unknown)" > build_out/garagepro-build.json

.venv/bin/python -m PyInstaller "$ROOT/engine/main.py" --name GaragePro --windowed --onedir --noconfirm --clean \
  --icon "$ROOT/assets/garagepro.icns" --osx-bundle-identifier io.github.fmdhost.garagepro \
  --distpath build_out/dist --workpath build_out/work --specpath build_out \
  --paths "$ROOT/engine" \
  --add-data "$ROOT/vendor:vendor" --add-data "$ROOT/ui:ui" --add-data "$ROOT/engine/workers:engine/workers" --add-data "$ROOT/engine/bodysliders.json:." \
  --add-data "$ROOT/LICENSE:." --add-data "$ROOT/NOTICE:." --add-data "$ROOT/CHANGES-GARAGE-PRO.md:." --add-data "$ROOT/CREDITS.md:." --add-data "$ROOT/README.md:." --add-data "$ROOT/build_out/garagepro-build.json:." --add-data "$ROOT/assets/starter-saves:starter-saves" \
  --hidden-import app --hidden-import nativewindow --hidden-import gpversion --hidden-import gpupdate --hidden-import gppacks --hidden-import gpstarter --hidden-import webview --collect-submodules webview --hidden-import app_compare --hidden-import savecompare --hidden-import savehealth --hidden-import savesearch --hidden-import app_signin --hidden-import app_otheraccount --hidden-import app_detail --hidden-import app_decrypt --hidden-import app_removed --hidden-import app_statecache --hidden-import app_encfirst --hidden-import app_encsaves --hidden-import app_xboxsaves --hidden-import app_platforms --hidden-import app_vodka --hidden-import money --hidden-import garlic --hidden-import savedit --hidden-import statnames \
  --hidden-import sqlite3 --hidden-import ipaddress --hidden-import select --hidden-import uuid --hidden-import hashlib \
  --hidden-import tempfile --hidden-import argparse --hidden-import contextlib --hidden-import stat --hidden-import zipfile \
  --hidden-import runpy --hidden-import urllib.parse \
  --collect-all cryptography --collect-all psutil

APP=build_out/dist/GaragePro.app
PLIST="$APP/Contents/Info.plist"
# The UI lives in the browser, so no Dock icon; macOS asks before the app reaches the PS5 on the local network.
plutil -replace LSUIElement -bool false "$PLIST"     # Garage Pro has its own window: it shows in the Dock
plutil -replace NSHumanReadableCopyright -string "Garage Pro by Fahad. Based on Save Garage by NotHGM. GNU GPL v3." "$PLIST"
plutil -replace CFBundleName -string "Garage Pro" "$PLIST"
plutil -replace CFBundleDisplayName -string "Garage Pro" "$PLIST"
plutil -replace CFBundleShortVersionString -string "${GP_VERSION%-dev}" "$PLIST"
plutil -replace CFBundleVersion -string "${GP_VERSION%-dev}" "$PLIST"
plutil -replace NSLocalNetworkUsageDescription -string "Finds your PS5 and moves your save over your home network." "$PLIST"
codesign --force --deep --sign - "$APP"
ZIP="build_out/dist/GaragePro-macos-$(uname -m).zip"
rm -f "$ZIP"
ditto -c -k --keepParent "$APP" "$ZIP"
echo "Built $APP"
