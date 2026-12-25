#!/usr/bin/env bash
# Mac, Linux, dan Termux. Contoh: ./mulai.sh --wifi
set -e
cd "$(dirname "$0")"
if [ -n "$TERMUX_VERSION" ]; then
  command -v ffmpeg >/dev/null && command -v node >/dev/null && command -v python >/dev/null || pkg install -y python ffmpeg nodejs
fi
PY=$(command -v python3 || command -v python)
[ -x .venv/bin/python ] || "$PY" -m venv .venv
# Situs sering berubah, jadi yt-dlp dicek tiap kali dibuka.
.venv/bin/python -m pip install -q --disable-pip-version-check -U -r requirements.txt || echo "Update gagal, lanjut pakai versi yang ada."
PATH="$PWD/.venv/bin:$PATH" exec .venv/bin/python app.py "$@"
