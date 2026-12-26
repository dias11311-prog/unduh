#!/usr/bin/env bash
# Pasang perintah "unduh" di Termux dan cabut nyala otomatis dari versi lama.
set -e
if [ -z "$TERMUX_VERSION" ] || [ -z "$PREFIX" ]; then
  echo "Skrip ini khusus Termux di Android."
  exit 1
fi
folder=$(cd "$(dirname "$0")" && pwd)
printf '#!%s/bin/bash\nexec bash "%s/mulai.sh" "$@"\n' "$PREFIX" "$folder" > "$PREFIX/bin/unduh"
chmod +x "$PREFIX/bin/unduh"
if [ -f "$HOME/.bashrc" ]; then
  sed -i -e '/^# Unduh: jalan otomatis tiap Termux dibuka/d' -e '/unduh\/mulai\.sh"$/d' "$HOME/.bashrc"
fi
echo "Beres. Ketik: unduh   untuk menyalakan. Ctrl+C untuk mematikan."
