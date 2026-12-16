@echo off
rem Builds build_out\dist\SaveGarage\SaveGarage.exe. Needs: pip install -r requirements.txt pyinstaller
cd /d "%~dp0.."
set ROOT=%CD%
python -m PyInstaller "%ROOT%\engine\main.py" --name SaveGarage --noconsole --onedir --noconfirm --clean ^
  --icon "%ROOT%\assets\garagepro.ico" ^
  --distpath "%ROOT%\build_out\dist" --workpath "%ROOT%\build_out\work" --specpath "%ROOT%\build_out" ^
  --paths "%ROOT%\engine" ^
  --add-data "%ROOT%\vendor;vendor" --add-data "%ROOT%\ui;ui" --add-data "%ROOT%\engine\workers;engine\workers" ^
  --add-data "%ROOT%\engine\xbox_cloud\windows;xbox_cloud/windows" --add-data "%ROOT%\NOTICE;." --add-data "%ROOT%\LICENSE;." --add-data "%ROOT%\CREDITS.md;." --add-data "%ROOT%\README.md;." ^
  --hidden-import app --hidden-import app_compare --hidden-import savecompare --hidden-import savehealth --hidden-import savesearch --hidden-import gpversion --hidden-import gpupdate --hidden-import gppacks --hidden-import app_signin --hidden-import app_otheraccount --hidden-import app_detail --hidden-import app_decrypt --hidden-import app_removed --hidden-import app_statecache --hidden-import app_encfirst --hidden-import app_encsaves --hidden-import app_xboxsaves --hidden-import app_platforms --hidden-import app_vodka --hidden-import money --hidden-import garlic --hidden-import savedit --hidden-import statnames ^
  --hidden-import sqlite3 --hidden-import ipaddress --hidden-import select --hidden-import uuid --hidden-import hashlib ^
  --hidden-import tempfile --hidden-import argparse --hidden-import contextlib --hidden-import stat --hidden-import zipfile ^
  --hidden-import runpy --hidden-import urllib.parse ^
  --hidden-import xbox_cloud.controller --hidden-import xbox_cloud.native_bridge --hidden-import xbox_cloud.storage --hidden-import xbox_cloud.transport ^
  --collect-all cryptography --collect-all psutil
