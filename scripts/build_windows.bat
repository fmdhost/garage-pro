@echo off
rem Builds build_out\dist\GaragePro\GaragePro.exe and build_out\dist\GaragePro-windows-x64.zip (Garage Pro: its own name,
rem NOTICE term 4). Needs: pip install -r requirements.txt pyinstaller "pywebview>=5,<7" (its own window, nativewindow.py). GP_VERSION as in build_macos.sh.
cd /d "%~dp0.."
set ROOT=%CD%
if "%GP_VERSION%"=="" for /f "usebackq delims=" %%v in ("%ROOT%\VERSION") do set GP_VERSION=%%v.0-dev
if not exist "%ROOT%\build_out" mkdir "%ROOT%\build_out"
python -c "import json,sys,platform; open(sys.argv[1],'w').write(json.dumps({'version': sys.argv[2], 'arch': platform.machine(), 'commit': None}))" "%ROOT%\build_out\garagepro-build.json" "%GP_VERSION%"
python -m PyInstaller "%ROOT%\engine\main.py" --name GaragePro --noconsole --onedir --noconfirm --clean ^
  --icon "%ROOT%\assets\garagepro.ico" ^
  --distpath "%ROOT%\build_out\dist" --workpath "%ROOT%\build_out\work" --specpath "%ROOT%\build_out" ^
  --paths "%ROOT%\engine" ^
  --add-data "%ROOT%\vendor;vendor" --add-data "%ROOT%\ui;ui" --add-data "%ROOT%\engine\workers;engine\workers" ^
  --add-data "%ROOT%\engine\xbox_cloud\windows;xbox_cloud/windows" --add-data "%ROOT%\assets\garagepro.ico;." --add-data "%ROOT%\NOTICE;." --add-data "%ROOT%\LICENSE;." --add-data "%ROOT%\CREDITS.md;." --add-data "%ROOT%\README.md;." --add-data "%ROOT%\CHANGES-GARAGE-PRO.md;." --add-data "%ROOT%\build_out\garagepro-build.json;." --add-data "%ROOT%\assets\starter-saves;starter-saves" --add-data "%ROOT%\engine\bodysliders.json;." --add-data "%ROOT%\engine\npcclothes.json;." ^
  --hidden-import app --hidden-import nativewindow --hidden-import gpwincheck --hidden-import webview --hidden-import webview.platforms.edgechromium --hidden-import webview.platforms.winforms --hidden-import clr --hidden-import bottle --hidden-import proxy_tools --hidden-import app_compare --hidden-import savecompare --hidden-import savehealth --hidden-import savesearch --hidden-import gpversion --hidden-import gpupdate --hidden-import gpps5check --hidden-import gphistory --hidden-import updater --hidden-import gppacks --hidden-import gpstarter --hidden-import money --hidden-import garlic --hidden-import savedit --hidden-import statnames ^
  --hidden-import sqlite3 --hidden-import ipaddress --hidden-import select --hidden-import uuid --hidden-import hashlib ^
  --hidden-import tempfile --hidden-import argparse --hidden-import contextlib --hidden-import stat --hidden-import zipfile ^
  --hidden-import runpy --hidden-import urllib.parse ^
  --hidden-import xbox_cloud.controller --hidden-import xbox_cloud.native_bridge --hidden-import xbox_cloud.storage --hidden-import xbox_cloud.transport ^
  --collect-all cryptography --collect-all psutil --collect-all webview --collect-all clr_loader --collect-all pythonnet
if errorlevel 1 exit /b 1
rem the zip with / in its paths, as the format asks (PowerShell 5's Compress-Archive writes \, which some tools misread)
python -c "import os,sys,zipfile;d=sys.argv[1];z=zipfile.ZipFile(sys.argv[2],'w',zipfile.ZIP_DEFLATED);[z.write(os.path.join(r,f),os.path.relpath(os.path.join(r,f),os.path.dirname(d)).replace(os.sep,'/')) for r,_,fs in os.walk(d) for f in fs];z.close()" "%ROOT%\build_out\dist\GaragePro" "%ROOT%\build_out\dist\GaragePro-windows-x64.zip"
