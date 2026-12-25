@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe py -3 -m venv .venv
if not exist .venv\Scripts\python.exe (
  echo Python belum terpasang. Ambil dari python.org, lalu buka file ini lagi.
  pause
  exit /b 1
)
rem Situs sering berubah, jadi yt-dlp dicek tiap kali dibuka.
.venv\Scripts\python -m pip install -q --disable-pip-version-check -U -r requirements.txt
set "PATH=%CD%\.venv\Scripts;%PATH%"
.venv\Scripts\python app.py --wifi %*
pause
