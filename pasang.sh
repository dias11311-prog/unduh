#!/usr/bin/env bash
# Pemasang untuk Termux di Android. Aman dijalankan ulang.
# Dibungkus fungsi supaya skrip terbaca utuh dulu saat dijalankan lewat "curl | bash".
pasang() {
  set -e
  if [ -z "$TERMUX_VERSION" ]; then
    echo "Skrip ini khusus Termux di Android. Untuk komputer, baca README."
    exit 1
  fi
  export DEBIAN_FRONTEND=noninteractive
  local opsi=(-y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold)
  echo "[1/3] Memperbarui Termux. Ini yang paling lama."
  apt-get update </dev/null
  apt-get "${opsi[@]}" upgrade </dev/null
  echo "[2/3] Memasang Python, ffmpeg, dan Node."
  apt-get "${opsi[@]}" install python python-pip ffmpeg nodejs git curl </dev/null
  echo "[3/3] Mengambil Unduh."
  if [ -d "$HOME/unduh/.git" ]; then
    git -C "$HOME/unduh" pull -q --ff-only
  else
    git clone -q --depth 1 https://github.com/dias11311-prog/unduh "$HOME/unduh"
  fi
  touch "$HOME/.bashrc"
  if ! grep -q "unduh/mulai.sh" "$HOME/.bashrc"; then
    printf '\n# Unduh: jalan otomatis tiap Termux dibuka. Hapus baris ini untuk mematikannya.\n[[ $- == *i* ]] && bash "$HOME/unduh/mulai.sh"\n' >> "$HOME/.bashrc"
  fi
  echo "Selesai. Lain kali cukup buka Termux."
  exec bash "$HOME/unduh/mulai.sh"
}
pasang
