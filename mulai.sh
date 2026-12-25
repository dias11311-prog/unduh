#!/usr/bin/env bash
# Mac, Linux, dan Termux. Contoh: ./mulai.sh --wifi
set -e
cd "$(dirname "$0")"

if [ -n "$TERMUX_VERSION" ]; then
  url="http://localhost:${PORT:-8787}"
  if curl -s -o /dev/null --max-time 2 "$url"; then
    echo "Unduh sudah jalan di $url"
    termux-open-url "$url"
    exit 0
  fi
  echo "Menyiapkan Unduh. Tunggu sebentar."
  git pull -q --ff-only 2>/dev/null || true
  python -m pip install -q --disable-pip-version-check -U -r requirements-termux.txt || echo "Update gagal, lanjut pakai versi yang ada."
  # Tanpa ini Android bisa mematikan unduhan waktu layar mati.
  termux-wake-lock || true
  (for _ in $(seq 60); do
    if curl -s -o /dev/null --max-time 2 "$url"; then termux-open-url "$url"; break; fi
    sleep 0.5
  done) &
  exec python app.py --jangan-buka "$@"
fi

PY=$(command -v python3 || command -v python)
[ -x .venv/bin/python ] || "$PY" -m venv .venv
# Situs sering berubah, jadi yt-dlp dicek tiap kali dibuka.
.venv/bin/python -m pip install -q --disable-pip-version-check -U -r requirements.txt || echo "Update gagal, lanjut pakai versi yang ada."
PATH="$PWD/.venv/bin:$PATH" exec .venv/bin/python app.py "$@"
