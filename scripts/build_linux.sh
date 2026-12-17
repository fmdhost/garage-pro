#!/bin/bash
# Builds build_out/dist/GaragePro (a folder with the GaragePro executable) and GaragePro-linux-x64.tar.gz.
# (Garage Pro: its own name, NOTICE term 4; GP_VERSION as in build_macos.sh.)
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
PY="${PYTHON:-python3}"
[ -x .venv/bin/python ] || "$PY" -m venv .venv
.venv/bin/pip install -q -r requirements.txt pyinstaller

GP_VERSION="${GP_VERSION:-$(tr -d '[:space:]' < VERSION).0-dev}"
mkdir -p build_out
printf '{"version": "%s", "arch": "%s", "commit": "%s"}\n' "$GP_VERSION" "$(uname -m)" "$(git rev-parse --short HEAD 2>/dev/null || echo unknown)" > build_out/garagepro-build.json

.venv/bin/python -m PyInstaller "$ROOT/engine/main.py" --name GaragePro --onedir --noconfirm --clean \
  --distpath build_out/dist --workpath build_out/work --specpath build_out \
  --paths "$ROOT/engine" \
  --add-data "$ROOT/vendor:vendor" --add-data "$ROOT/ui:ui" --add-data "$ROOT/engine/workers:engine/workers" --add-data "$ROOT/engine/bodysliders.json:." \
  --add-data "$ROOT/LICENSE:." --add-data "$ROOT/NOTICE:." --add-data "$ROOT/CREDITS.md:." --add-data "$ROOT/README.md:." --add-data "$ROOT/CHANGES-GARAGE-PRO.md:." --add-data "$ROOT/build_out/garagepro-build.json:." --add-data "$ROOT/assets/starter-saves:starter-saves" \
  --hidden-import app --hidden-import app_compare --hidden-import savecompare --hidden-import savehealth --hidden-import savesearch --hidden-import gpversion --hidden-import gpupdate --hidden-import gppacks --hidden-import gpstarter --hidden-import app_signin --hidden-import app_otheraccount --hidden-import app_detail --hidden-import app_decrypt --hidden-import app_removed --hidden-import app_statecache --hidden-import app_encfirst --hidden-import app_encsaves --hidden-import app_xboxsaves --hidden-import app_platforms --hidden-import app_vodka --hidden-import money --hidden-import garlic --hidden-import savedit --hidden-import statnames \
  --hidden-import bootstrap --hidden-import updater --hidden-import ed25519 --hidden-import tarfile --hidden-import secrets \
  --hidden-import sqlite3 --hidden-import ipaddress --hidden-import select --hidden-import uuid --hidden-import hashlib \
  --hidden-import tempfile --hidden-import argparse --hidden-import contextlib --hidden-import stat --hidden-import zipfile \
  --hidden-import runpy --hidden-import urllib.parse \
  --collect-all cryptography --collect-all psutil
tar -C build_out/dist -czf build_out/dist/GaragePro-linux-x64.tar.gz GaragePro
echo "Built build_out/dist/GaragePro"
