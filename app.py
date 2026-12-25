"""Unduh: server lokal buat download dan potong video/audio."""
import argparse
import array
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import uuid
import webbrowser
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

import yt_dlp

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
VIDEO_EXT = {".mp4", ".webm", ".mkv", ".mov"}
AUDIO_EXT = {".mp3", ".m4a", ".opus", ".ogg", ".wav"}
MP3_BITRATES = (128, 192, 320)

jobs = {}
jobs_lock = threading.Lock()
slots = threading.Semaphore(2)
login_lock = threading.Lock()
pictures = threading.Semaphore(2)
PUBLIC = {"/app.css", "/archivo.woff2", "/icon-192.png", "/icon-512.png", "/manifest.webmanifest"}


class Config:
    out = ROOT / "hasil"
    browser = None
    token = None
    ffmpeg = None


class UserError(Exception):
    pass


def find_ffmpeg():
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def pick_url(text):
    m = re.search(r"https?://[^\s<>\"']+", text or "")
    if not m:
        raise UserError("Gak ada link di teks itu. Link harus diawali http:// atau https://")
    return m.group(0).rstrip(").,")


def ydl_opts(**extra):
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "noplaylist": True,
        "ffmpeg_location": Config.ffmpeg,
        "js_runtimes": {"deno": {}, "node": {}},
        "socket_timeout": 25,
    }
    cookies = ROOT / "cookies.txt"
    if cookies.exists():
        opts["cookiefile"] = str(cookies)
    elif Config.browser:
        opts["cookiesfrombrowser"] = (Config.browser,)
    opts.update(extra)
    return opts


def explain(err):
    msg = re.sub(r"\x1b\[[0-9;]*m", "", str(err)).replace("ERROR: ", "")
    low = msg.lower()
    if "unsupported url" in low:
        hint = "Link ini gak didukung, atau di dalamnya gak ada video."
    elif "no video" in low or "no media" in low:
        hint = "Postingan ini gak punya video. Foto belum didukung."
    elif "login" in low or "log in" in low or "sign in" in low or "cookies" in low or "private" in low:
        hint = "Situsnya minta login. Baca bagian Login di README."
    elif "drm" in low:
        hint = "Videonya dikunci DRM, jadi gak bisa diunduh."
    elif "http error 403" in low:
        hint = "Ditolak situsnya. Tutup app lalu buka lagi supaya yt-dlp ke-update."
    else:
        hint = "Gagal ambil dari situsnya."
    return f"{hint}\n{msg[:400]}"


def is_marked(fmt):
    return "watermarked" in (fmt.get("format_note") or "").lower()


def short_side(fmt):
    sides = [s for s in (fmt.get("width"), fmt.get("height")) if s]
    return min(sides) if sides else None


def get_info(url):
    with yt_dlp.YoutubeDL(ydl_opts(playlist_items="1-30")) as ydl:
        info = ydl.extract_info(url, download=False)
        info = ydl.sanitize_info(info)
    entries = [e for e in info["entries"] if e] if "entries" in info else [info]
    if not entries:
        raise UserError("Postingan ini gak punya video. Foto belum didukung.")
    items = []
    for number, e in enumerate(entries, 1):
        formats = e.get("formats") or [e]
        clean = [f for f in formats if not is_marked(f)]
        videos = [f for f in clean if f.get("vcodec") != "none"]
        sizes = {}
        for f in videos:
            side = short_side(f)
            if side and side >= 144:
                sizes[side] = max(sizes.get(side, 0), f.get("fps") or 0)
        items.append({
            "index": number if "entries" in info else None,
            "title": e.get("title") or "Tanpa judul",
            "uploader": e.get("uploader") or e.get("channel") or "",
            "duration": e.get("duration"),
            "thumbnail": e.get("thumbnail"),
            "live": e.get("live_status") == "is_live",
            "has_video": bool(videos),
            "only_marked": bool(formats) and not clean,
            "resolutions": [{"size": s, "fps": round(sizes[s])} for s in sorted(sizes, reverse=True)],
        })
    return {"url": url, "site": info.get("extractor_key") or "", "items": items}


def new_job(label, target, *args):
    job = {"id": uuid.uuid4().hex, "label": label, "state": "queued", "step": "Antre", "percent": None,
           "file": None, "error": None, "t": time.time()}
    with jobs_lock:
        for key in [k for k, j in jobs.items() if j["state"] in ("done", "error") and time.time() - j["t"] > 3600]:
            del jobs[key]
        jobs[job["id"]] = job

    def run():
        with slots:
            job["state"] = "running"
            try:
                job["file"] = target(job, *args).name
                job.update(state="done", step="Selesai", percent=100)
            except UserError as e:
                job.update(state="error", error=str(e))
            except yt_dlp.utils.DownloadError as e:
                job.update(state="error", error=explain(e))
            except Exception as e:
                job.update(state="error", error=f"Error: {e}")

    threading.Thread(target=run, daemon=True).start()
    return job


def run_ffmpeg(job, args, duration, dest):
    """Tulis ke file sementara dulu, supaya hasil setengah jadi gak muncul di daftar."""
    tmp = dest.with_name(f".{uuid.uuid4().hex}{dest.suffix}")
    cmd = [Config.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
           "-progress", "pipe:1", *args, str(tmp)]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    log = []
    try:
        for line in proc.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us":
                if value.isdigit() and duration:
                    job["percent"] = min(99, int(value) / 1e4 / duration)
            elif not re.match(r"^[a-z_0-9]+=", line):
                log.append(line.strip())
        if proc.wait() != 0 or not tmp.exists():
            raise UserError("ffmpeg gagal: " + " ".join(log[-3:])[:400])
        with jobs_lock:
            final = free_name(dest)
            tmp.rename(final)
        return final
    finally:
        tmp.unlink(missing_ok=True)


def free_name(path):
    n, candidate = 2, path
    while candidate.exists():
        candidate = path.with_name(f"{path.stem} ({n}){path.suffix}")
        n += 1
    return candidate


def safe_stem(title):
    name = yt_dlp.utils.sanitize_filename(title, restricted=False).strip(" .")
    # Batas nama file 255 byte; emoji dan aksara non-Latin makan 3-4 byte per huruf.
    return name.encode()[:150].decode(errors="ignore").strip(" .") or "tanpa judul"


def download(job, url, kind, size, bitrate, index):
    work = Config.out / f".kerja-{job['id']}"
    work.mkdir(parents=True)

    def hook(d):
        if d["status"] == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate")
            stream = d.get("info_dict") or {}
            job["step"] = "Ambil suara" if stream.get("vcodec") == "none" else "Ambil video"
            job["percent"] = d.get("downloaded_bytes", 0) / total * 100 if total else None
        elif d["status"] == "finished":
            job.update(step="Merapikan file", percent=None)

    clean = "[format_note!*=?watermarked]"
    opts = ydl_opts(outtmpl=str(work / "media.%(ext)s"), progress_hooks=[hook])
    if index:
        opts["playlist_items"] = str(index)
    if kind == "audio":
        opts["format"] = f"ba{clean}/b{clean}"
    else:
        opts["format"] = f"bv*{clean}+ba{clean}/b{clean}/bv*{clean}"
        # "res" di yt-dlp memakai sisi pendek, jadi video vertikal ikut benar.
        opts["format_sort"] = ([f"res:{size}"] if size else ["res"]) + ["fps", "vcodec:h264", "acodec:m4a"]
        opts["merge_output_format"] = "mp4/mkv"
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
        if "entries" in info:
            info = next((e for e in info["entries"] if e), None)
        found = [p for p in work.iterdir() if p.suffix not in (".part", ".ytdl")]
        if not info or not found:
            raise UserError("Gak ada file yang keunduh.")
        source = max(found, key=lambda p: p.stat().st_size)
        stem = safe_stem(info.get("title") or "")
        if index:
            stem += f" {index}"
        if kind == "audio":
            job.update(step="Ubah ke MP3", percent=0)
            return run_ffmpeg(job, ["-i", str(source), "-map", "0:a:0", "-c:a", "libmp3lame", "-b:a", f"{bitrate}k",
                                    "-metadata", f"title={info.get('title') or ''}",
                                    "-metadata", f"artist={info.get('uploader') or ''}"],
                              info.get("duration"), Config.out / f"{stem}.mp3")
        got = short_side(info)
        with jobs_lock:
            final = free_name(Config.out / f"{stem}{f' {got}p' if got else ''}{source.suffix}")
            source.rename(final)
        return final
    finally:
        shutil.rmtree(work, ignore_errors=True)


def cut(job, src, start, end, output):
    job["step"] = "Memotong"
    length = end - start
    stamp = f"{clock(start)}-{clock(end)}"
    args = ["-ss", f"{start:.3f}", "-i", str(src), "-t", f"{length:.3f}"]
    if output == "audio":
        args += ["-map", "0:a:0", "-c:a", "libmp3lame", "-b:a", "320k"]
        dest = Config.out / f"{src.stem} [{stamp}].mp3"
    else:
        # Encode ulang: kalau cuma disalin, potongan lompat ke keyframe terdekat.
        args += ["-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                 "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart"]
        dest = Config.out / f"{src.stem} [{stamp}].mp4"
    return run_ffmpeg(job, args, length, dest)


def clock(t):
    whole = int(t)
    tenth = int(round((t - whole) * 10)) % 10
    return f"{whole // 60}m{whole % 60:02d}s" + (str(tenth) if tenth else "")


def library():
    files = []
    for p in Config.out.iterdir():
        kind = "video" if p.suffix.lower() in VIDEO_EXT else "audio" if p.suffix.lower() in AUDIO_EXT else None
        if kind and p.is_file() and not p.name.startswith("."):
            s = p.stat()
            files.append({"name": p.name, "kind": kind, "size": s.st_size, "time": s.st_mtime})
    return sorted(files, key=lambda f: -f["time"])


def peaks(src, points=600):
    """Puncak suara per potongan waktu, buat gambar gelombang."""
    proc = subprocess.Popen([Config.ffmpeg, "-loglevel", "error", "-nostdin", "-i", str(src), "-map", "0:a:0",
                             "-ac", "1", "-ar", "8000", "-f", "s16le", "pipe:1"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    levels = []
    with proc.stdout as out:
        while chunk := out.read(800):
            samples = array.array("h", chunk[:len(chunk) // 2 * 2])
            if samples:
                levels.append(max(max(samples), -min(samples)))
    proc.wait()
    if not levels:
        return []
    top = max(levels) or 1
    n = min(points, len(levels))
    return [round(max(levels[i * len(levels) // n:(i + 1) * len(levels) // n]) / top, 3) for i in range(n)]


def cached(src, suffix, make):
    """Gambar dan data gelombang cukup dihitung sekali per file."""
    s = src.stat()
    key = hashlib.sha256(src.name.encode()).hexdigest()[:24]
    f = Config.out / ".gambar" / f"{key}-{s.st_mtime_ns}{suffix}"
    with pictures:
        if not f.exists():
            f.parent.mkdir(exist_ok=True)
            tmp = f.with_name(f"{uuid.uuid4().hex}{suffix}")
            try:
                make(tmp)
                if not tmp.exists():
                    raise UserError("Gambarnya gak bisa dibuat.")
                tmp.replace(f)
            finally:
                tmp.unlink(missing_ok=True)
    return f.read_bytes()


def forget_pictures(name):
    key = hashlib.sha256(name.encode()).hexdigest()[:24]
    for f in (Config.out / ".gambar").glob(f"{key}-*"):
        f.unlink(missing_ok=True)


def media_length(src):
    log = subprocess.run([Config.ffmpeg, "-hide_banner", "-nostdin", "-i", str(src)],
                         capture_output=True, text=True, errors="replace").stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", log)
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0


def frames(src, dest, count, width, height):
    """Ambil beberapa cuplikan yang jaraknya rata, lalu jejerkan ke samping."""
    length = media_length(src)
    args, chain = [], ""
    for i in range(count):
        args += ["-ss", f"{length * (i + 0.5) / count:.2f}", "-i", str(src)]
        chain += (f"[{i}:v:0]trim=end_frame=1,scale={width}:{height}:force_original_aspect_ratio=increase,"
                  f"crop={width}:{height},setsar=1,format=yuvj420p[f{i}];")
    chain += "".join(f"[f{i}]" for i in range(count)) + (f"hstack={count}[o]" if count > 1 else "null[o]")
    subprocess.run([Config.ffmpeg, "-loglevel", "error", "-nostdin", "-y", *args, "-filter_complex", chain,
                    "-map", "[o]", "-frames:v", "1", "-q:v", "4", str(dest)], stderr=subprocess.DEVNULL, timeout=60)


def media_path(name):
    p = Config.out / str(name)
    if p.parent != Config.out or p.name != name or name.startswith(".") or not p.is_file() \
            or p.suffix.lower() not in VIDEO_EXT | AUDIO_EXT:
        raise UserError("File itu gak ada. Mungkin sudah dihapus.")
    return p


def is_local_name(host):
    name = urlsplit("//" + host).hostname or ""
    return name == "localhost" or bool(re.fullmatch(r"[0-9.]+|[0-9a-f:]+", name))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, code, body, ctype="application/json; charset=utf-8", headers=(), cache="no-store"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in headers:
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def allowed(self):
        if not Config.token:
            # Tanpa sandi, nama domain asing di Host berarti DNS rebinding dari situs lain.
            if is_local_name(self.headers.get("Host", "")):
                return True
            self.reply(403, {"error": "Alamat ditolak."})
            return False
        try:
            cookie = SimpleCookie(self.headers.get("Cookie", "")).get("unduh")
        except Exception:
            cookie = None
        if cookie and hmac.compare_digest(cookie.value.encode(), session_key().encode()):
            return True
        if self.command == "GET" and urlsplit(self.path).path == "/":
            self.reply(200, (WEB / "masuk.html").read_bytes(), "text/html; charset=utf-8")
        else:
            self.reply(401, {"error": "Sesi habis. Muat ulang halaman lalu masuk lagi."})
        return False

    def login(self, raw):
        given = parse_qs(raw.decode(errors="replace")).get("sandi", [""])[0].strip()
        if not Config.token:
            return self.reply(303, b"", headers=[("Location", "/")])
        if not hmac.compare_digest(given.encode(), Config.token.encode()):
            with login_lock:
                time.sleep(1)
            return self.reply(303, b"", headers=[("Location", "/?salah=1")])
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        self.reply(303, b"", headers=[("Location", "/"), (
            "Set-Cookie", f"unduh={session_key()}; HttpOnly; SameSite=Lax; Path=/; Max-Age=31536000{secure}")])

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        parts = urlsplit(self.path)
        path = unquote(parts.path)
        query = parse_qs(parts.query)
        if path not in PUBLIC and not self.allowed():
            return
        try:
            if path == "/api/files":
                self.reply(200, library())
            elif path == "/api/jobs":
                with jobs_lock:
                    current = [dict(j) for j in jobs.values()]
                self.reply(200, [j for j in current if j["state"] != "done"])
            elif path == "/api/peaks":
                src = media_path(query.get("file", [""])[0])
                self.reply(200, cached(src, ".json", lambda f: f.write_text(json.dumps(peaks(src)))))
            elif path in ("/api/thumb", "/api/strip"):
                src = media_path(query.get("file", [""])[0])
                shape = (1, 640, 400) if path == "/api/thumb" else (10, 120, 152)
                self.reply(200, cached(src, f"-{shape[0]}.jpg", lambda f: frames(src, f, *shape)), "image/jpeg",
                           cache="private, max-age=604800")
            elif path.startswith("/media/"):
                self.send_media(media_path(path[len("/media/"):]), "simpan" in query)
            else:
                f = WEB / (path.strip("/") or "index.html")
                if f.parent != WEB or not f.is_file():
                    return self.reply(404, {"error": "Gak ketemu."})
                ctype = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                if ctype.startswith("text/"):
                    ctype += "; charset=utf-8"
                self.reply(200, f.read_bytes(), ctype)
        except UserError as e:
            self.reply(404, {"error": str(e)})
        except subprocess.TimeoutExpired:
            self.reply(500, {"error": "Kelamaan bikin gambar."})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def send_media(self, p, attach):
        size = p.stat().st_size
        start, end, code = 0, size - 1, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if m and (m[1] or m[2]):
            if m[1]:
                start, end = int(m[1]), min(int(m[2]) if m[2] else size - 1, size - 1)
            else:
                start = max(0, size - int(m[2]))
            if start > end:
                return self.reply(416, b"", headers=[("Content-Range", f"bytes */{size}")])
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", mimetypes.guess_type(p.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if attach:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(p.name, safe='')}")
        self.end_headers()
        if self.command == "HEAD":
            return
        with p.open("rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0 and (chunk := f.read(min(262144, left))):
                self.wfile.write(chunk)
                left -= len(chunk)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if 0 < length <= 65536 else b""
        if self.path == "/masuk":
            return self.login(raw)
        if not self.allowed():
            return
        # Tipe JSON memaksa preflight CORS, jadi situs lain gak bisa nembak API ini.
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self.reply(415, {"error": "Harus JSON."})
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                raise ValueError
            self.reply(200, self.act(self.path, data))
        except UserError as e:
            self.reply(400, {"error": str(e)})
        except yt_dlp.utils.DownloadError as e:
            self.reply(400, {"error": explain(e)})
        except (ValueError, TypeError, KeyError):
            self.reply(400, {"error": "Isian gak valid."})
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as e:
            self.reply(500, {"error": f"Error: {e}"})

    def act(self, path, d):
        if path == "/api/info":
            return get_info(pick_url(d.get("url")))
        if path == "/api/download":
            if d["kind"] not in ("video", "audio"):
                raise ValueError
            bitrate = int(d.get("bitrate") or 320)
            if bitrate not in MP3_BITRATES:
                raise ValueError
            return new_job(str(d.get("title") or d["url"])[:200], download, pick_url(d["url"]), d["kind"],
                           int(d["size"]) if d.get("size") else None, bitrate,
                           int(d["index"]) if d.get("index") else None)
        if path == "/api/cut":
            src, start, end = media_path(d["file"]), float(d["start"]), float(d["end"])
            if not (0 <= start and end - start >= 0.1 and end < 1e6):
                raise UserError("Titik akhir harus sesudah titik awal, minimal 0,1 detik.")
            if d["output"] not in ("video", "audio") or (d["output"] == "video" and src.suffix.lower() in AUDIO_EXT):
                raise ValueError
            return new_job(src.name, cut, src, start, end, d["output"])
        if path == "/api/delete":
            media_path(d["file"]).unlink()
            forget_pictures(d["file"])
            return {"ok": True}
        if path == "/api/dismiss":
            with jobs_lock:
                if jobs.get(d["id"], {}).get("state") == "error":
                    del jobs[d["id"]]
            return {"ok": True}
        raise UserError("Perintah gak dikenal.")


def session_key():
    # Cookie menyimpan turunan sandi, bukan sandinya; ganti sandi berarti semua sesi keluar.
    return hashlib.sha256(b"unduh:" + Config.token.encode()).hexdigest()


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # Browser biasa memutus koneksi waktu video digeser; itu bukan kesalahan.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def load_token():
    if os.environ.get("UNDUH_SANDI"):
        return os.environ["UNDUH_SANDI"].strip()
    f = ROOT / ".kunci"
    if not f.exists():
        f.write_text(secrets.token_hex(4))
        f.chmod(0o600)
    return f.read_text().strip()


def lan_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


def main():
    ap = argparse.ArgumentParser(description="Unduh")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8787)))
    ap.add_argument("--wifi", action="store_true", help="bisa dibuka dari perangkat lain, wajib sandi")
    ap.add_argument("--browser", help="pakai login dari browser ini, misalnya firefox")
    ap.add_argument("--folder", help="folder hasil")
    ap.add_argument("--jangan-buka", action="store_true", help="jangan buka browser otomatis")
    a = ap.parse_args()
    if a.folder:
        Config.out = Path(a.folder).expanduser().resolve()
    Config.out.mkdir(parents=True, exist_ok=True)
    for stale in Config.out.glob(".kerja-*"):
        shutil.rmtree(stale, ignore_errors=True)
    Config.browser = a.browser
    Config.ffmpeg = find_ffmpeg()
    if not Config.ffmpeg:
        raise SystemExit("ffmpeg gak ketemu. Baca README bagian Pasang.")
    if a.wifi:
        Config.token = load_token()
    server = Server(("0.0.0.0" if a.wifi else "127.0.0.1", a.port), Handler)
    print(f"\n  Unduh jalan. Buka: http://localhost:{a.port}")
    if a.wifi:
        print(f"  Dari HP (wifi yang sama): http://{lan_ip()}:{a.port}")
        if not os.environ.get("UNDUH_SANDI"):
            print(f"  Sandi: {Config.token}")
    print(f"  Hasil disimpan di: {Config.out}\n  Tutup dengan Ctrl+C.\n", flush=True)
    if not a.jangan_buka:
        webbrowser.open(f"http://localhost:{a.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
