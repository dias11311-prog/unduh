# Unduh

Tempel link, pilih resolusi atau MP3, unduh, lalu potong. Untuk dipakai sendiri. Mesinnya [yt-dlp](https://github.com/yt-dlp/yt-dlp) dan ffmpeg.

## Yang bisa dan yang tidak

- YouTube, TikTok, Instagram, X, Facebook, Reddit, Pinterest, dan situs lain yang didukung yt-dlp.
- **Threads belum didukung yt-dlp.** Foto dan slideshow foto juga belum.
- Versi TikTok yang diberi watermark oleh situsnya dilewati. Watermark yang ditempel pembuat videonya tetap ada.
- MP3 dari YouTube 320 kbps tidak lebih jernih dari sumbernya, yang biasanya sekitar 128 sampai 160 kbps. Filenya cuma lebih besar.
- Di atas 1080p, YouTube biasanya memakai VP9 atau AV1. Sebagian HP dan editor video tidak bisa membukanya.

## Pasang

App ini butuh komputer atau server yang menyala. GitHub Pages tidak bisa menjalankannya.

**Windows:** pasang Python dari python.org, lalu klik dua kali `mulai.bat`.

**Mac / Linux:** `./mulai.sh --wifi`

**Android tanpa laptop:** pasang [Termux dari F-Droid](https://f-droid.org/packages/com.termux/), buka, lalu tempel:

```
curl -fsSL https://raw.githubusercontent.com/dias11311-prog/unduh/main/pasang.sh | bash
```

Setelah itu buka Termux dan ketik `unduh`: app menyala dan browser terbuka di `http://localhost:8787`. Matikan dengan Ctrl+C. Biarkan Termux tetap hidup di latar belakang. Tombol **Simpan** menaruh file di folder Download HP.

Dengan `--wifi`, jendela app menampilkan alamat untuk HP dan sandinya. Pakai hanya di wifi yang dipercaya, karena sambungannya tidak dienkripsi.

**Server online:** pakai `Dockerfile` di layanan yang menjalankan Docker dan memberi HTTPS. Isi variabel `UNDUH_SANDI` dengan sandi panjang. File hasil bisa hilang saat server dimulai ulang. YouTube dan Instagram sering memblokir alamat IP server, jadi cara ini lebih sering gagal daripada dari internet rumah.

## Login

Untuk video yang butuh login: `./mulai.sh --browser firefox` memakai login Firefox di komputer yang sama. Pilihan lain, taruh `cookies.txt` di folder ini. Isinya setara kunci akun, jadi jangan dibagikan atau di-commit. Akun yang dipakai mengunduh banyak bisa dibatasi oleh situsnya; lebih aman pakai akun cadangan.

## Kalau gagal

Tutup app lalu buka lagi. yt-dlp di-update tiap kali app dimulai, dan itu perbaikan yang paling sering berhasil.

Unduh hanya video milik sendiri atau yang kamu punya izin untuk memakainya.
