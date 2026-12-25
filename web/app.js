"use strict";
const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const n = Object.assign(document.createElement(tag), props);
  n.append(...kids);
  return n;
};
const say = (node, text) => { node.textContent = text || ""; node.hidden = !text; };

async function api(path, body) {
  let res;
  try {
    res = await fetch(path, body && {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  } catch {
    throw new Error("Server Unduh gak nyambung. Pastikan masih jalan, lalu coba lagi.");
  }
  const data = await res.json().catch(() => ({error: "Jawaban server gak kebaca."}));
  if (!res.ok) throw new Error(data.error);
  return data;
}

function clock(t, tenth) {
  t = Math.round(t * 10) / 10;
  const h = Math.floor(t / 3600), m = Math.floor(t / 60) % 60, s = Math.floor(t % 60);
  const p = n => String(n).padStart(2, "0");
  return (h ? h + ":" + p(m) : m) + ":" + p(s) + (tenth ? "," + Math.round(t * 10) % 10 : "");
}
function parseClock(text) {
  const parts = text.trim().replace(",", ".").split(":");
  if (parts.length > 3 || parts.some(x => !/^\d+(\.\d+)?$/.test(x))) return NaN;
  return parts.reduce((sum, x) => sum * 60 + Number(x), 0);
}
const bytes = n => n > 1e9 ? (n / 1e9).toFixed(1).replace(".", ",") + " GB" : n > 1e6 ? Math.round(n / 1e6) + " MB" : Math.max(1, Math.round(n / 1e3)) + " KB";
const mediaUrl = name => "/media/" + encodeURIComponent(name);

/* Cek link */
const SITES = {"youtube.com": "YouTube", "youtu.be": "YouTube", "tiktok.com": "TikTok", "instagram.com": "Instagram", "x.com": "X",
  "twitter.com": "X", "facebook.com": "Facebook", "fb.watch": "Facebook", "reddit.com": "Reddit", "pinterest.com": "Pinterest", "pin.it": "Pinterest"};
function nameSite() {
  const host = ($("link").value.match(/https?:\/\/([^/\s?#]+)/i) || [])[1]?.toLowerCase() || "";
  const is = d => host === d || host.endsWith("." + d);
  const known = Object.keys(SITES).find(is);
  $("site").textContent = is("threads.com") || is("threads.net") ? "Threads belum didukung, kemungkinan besar gagal." : known ? "Link " + SITES[known] : "";
}
$("link").addEventListener("input", nameSite);
if (navigator.clipboard?.readText) {
  $("paste").hidden = false;
  $("paste").onclick = async () => {
    try {
      $("link").value = await navigator.clipboard.readText();
      nameSite();
      say($("askmsg"));
      $("check").focus();
    } catch {
      say($("askmsg"), "Browser gak ngasih izin baca clipboard. Tempel manual di kolomnya.");
    }
  };
}
$("ask").addEventListener("submit", async e => {
  e.preventDefault();
  say($("askmsg"));
  if (!$("link").value.trim()) return say($("askmsg"), "Tempel link videonya dulu.");
  $("check").disabled = true;
  document.body.classList.add("busy");
  $("site").textContent = "Lagi baca link. Bisa sampai setengah menit.";
  $("found").hidden = true;
  try {
    const info = await api("/api/info", {url: $("link").value});
    $("found").replaceChildren(...info.items.map((it, i) => card(info, it, i)));
    $("found").hidden = false;
  } catch (err) {
    say($("askmsg"), err.message);
  }
  document.body.classList.remove("busy");
  nameSite();
  $("check").disabled = false;
});

function picks(title, name, options, big) {
  return el("fieldset", {}, el("legend", {className: "legend", textContent: title}), el("div", {className: big ? "picks big" : "picks"},
    ...options.map(([value, text, note], i) => el("label", {}, el("input", {type: "radio", name, value, checked: !i}),
      ...(big ? [el("span", {className: "num", textContent: text}), el("small", {textContent: note})] : [text])))));
}
const grade = r => [{4320: "8K", 2160: "4K", 1440: "2K", 1080: "Full HD", 720: "HD"}[r.size], r.fps > 30 && r.fps + "fps"].filter(Boolean).join(", ");

function card(info, it, i) {
  const pic = el("div", {className: "pic"});
  if (/^https?:/.test(it.thumbnail || "")) {
    const img = el("img", {alt: "", width: 640, height: 360, referrerPolicy: "no-referrer", src: it.thumbnail});
    img.onerror = () => img.remove();
    pic.append(img);
  }
  if (it.duration) pic.append(el("span", {className: "num", textContent: clock(it.duration)}));
  const facts = [it.uploader, info.site].filter(Boolean).join(", ");
  const box = el("div", {}, el("h2", {textContent: it.title}), el("p", {className: "muted", textContent: facts}));
  const form = el("form", {className: "item wrap"}, pic, box);
  if (it.live || it.only_marked) {
    box.append(el("p", {className: "msg", textContent: it.live ? "Ini siaran langsung yang masih jalan. Tunggu sampai selesai." : "Situsnya cuma kasih versi ber-watermark, jadi gak diunduh."}));
    return form;
  }
  const kind = picks("Ambil sebagai", "kind" + i, it.has_video ? [["video", "Video"], ["audio", "MP3 saja"]] : [["audio", "MP3"]]);
  const sizes = picks("Resolusi", "size" + i, it.resolutions.length
    ? it.resolutions.map(r => [r.size, r.size + "p", grade(r)]) : [["", "Terbaik", "yang ada"]], true);
  // Di atas 1080p YouTube memakai VP9/AV1 yang sering gak kebuka di HP, jadi bukan pilihan awal.
  const usual = it.resolutions.findIndex(r => r.size <= 1080);
  if (usual > 0) sizes.querySelectorAll("input")[usual].checked = true;
  const heavy = el("p", {className: "muted", textContent: "Di atas 1080p, sebagian HP dan aplikasi edit gak bisa buka filenya."});
  sizes.append(heavy);
  const rates = picks("Kualitas MP3", "rate" + i, [[320, "320 kbps"], [192, "192 kbps"], [128, "128 kbps"]]);
  const go = el("button", {className: "btn main go"});
  const note = el("p", {className: "msg", hidden: true});
  note.setAttribute("role", "alert");
  const val = f => f.querySelector(":checked").value;
  const sync = () => {
    const audio = val(kind) === "audio";
    sizes.hidden = audio;
    rates.hidden = !audio;
    heavy.hidden = !(Number(val(sizes)) > 1080);
    go.textContent = audio ? "Unduh MP3" : "Unduh video" + (val(sizes) ? " " + val(sizes) + "p" : "");
  };
  box.append(kind, sizes, rates, go, note);
  form.addEventListener("change", sync);
  sync();
  form.addEventListener("submit", async e => {
    e.preventDefault();
    go.disabled = true;
    say(note);
    try {
      await api("/api/download", {url: info.url, title: it.title, kind: val(kind), size: Number(val(sizes)) || null, bitrate: Number(val(rates)), index: it.index});
      await watch();
      $("work").scrollIntoView({block: "nearest"});
    } catch (err) {
      say(note, err.message);
    }
    go.disabled = false;
  });
  return form;
}

/* Proses yang lagi jalan */
let timer = null, active = new Set();
async function watch() {
  clearTimeout(timer);
  try {
    const list = await api("/api/jobs");
    const now = new Set(list.filter(j => j.state !== "error").map(j => j.id));
    if ([...active].some(id => !now.has(id))) loadFiles();
    active = now;
    drawJobs(list);
  } catch { /* server lagi putus: dicoba lagi di putaran berikutnya */ }
  if (active.size) timer = setTimeout(watch, 1000);
}
const rows = new Map();
function drawJobs(list) {
  for (const [id, row] of rows) if (!list.some(j => j.id === id)) { row.box.remove(); rows.delete(id); }
  for (const j of list) {
    let row = rows.get(j.id);
    if (!row) {
      row = {num: el("span", {className: "num"}), step: el("span", {className: "muted"}), bar: el("progress", {max: 100})};
      row.bar.setAttribute("aria-label", "Kemajuan");
      row.box = el("div", {className: "job"}, row.num, el("div", {}, el("b", {textContent: j.label}), row.step), row.bar);
      rows.set(j.id, row);
      $("joblist").append(row.box);
    }
    if (j.state === "error") {
      if (row.failed) continue;
      row.failed = true;
      const msg = el("p", {className: "msg", textContent: j.error});
      msg.setAttribute("role", "alert");
      const hide = el("button", {type: "button", className: "btn", textContent: "Tutup pesan"});
      hide.onclick = async () => { await api("/api/dismiss", {id: j.id}).catch(() => {}); watch(); };
      row.step.remove();
      row.num.remove();
      row.box.classList.add("failed");
      row.bar.replaceWith(msg, hide);
    } else {
      row.step.textContent = j.step;
      row.num.textContent = j.percent == null ? "..." : Math.round(j.percent) + "%";
      if (j.percent == null) row.bar.removeAttribute("value"); else row.bar.value = j.percent;
    }
  }
  $("workh").textContent = active.size ? "Lagi jalan" : "Gagal";
  $("work").hidden = !list.length;
}

/* Hasil */
async function loadFiles() {
  try {
    const files = await api("/api/files");
    $("files").replaceChildren(...files.map(fileRow));
    say($("shelfnote"), files.length ? "" : "Belum ada file. Yang selesai diunduh atau dipotong muncul di sini.");
  } catch (err) {
    say($("shelfnote"), err.message);
  }
}
const pictureUrl = (kind, f) => `/api/${kind}?file=${encodeURIComponent(f.name)}&v=${f.time}`;
const peakCache = new Map();
function getPeaks(f) {
  const key = f.name + f.time;
  if (!peakCache.has(key)) {
    const p = api("/api/peaks?file=" + encodeURIComponent(f.name));
    peakCache.set(key, p);
    p.catch(() => peakCache.delete(key));
  }
  return peakCache.get(key);
}
function drawBars(g, peaks, x0, y, w, h, step, color) {
  const bars = Math.floor(w / step);
  for (let i = 0; i < bars; i++) {
    const from = Math.floor(i * peaks.length / bars), to = Math.max(from + 1, Math.floor((i + 1) * peaks.length / bars));
    const x = x0 + i * step, tall = Math.max(2, Math.max(0, ...peaks.slice(from, to)) * h);
    g.fillStyle = color(x);
    g.fillRect(x, y + (h - tall) / 2, step / 2, tall);
  }
}
function fileRow(f) {
  const cover = el("button", {type: "button", className: "cover " + f.kind});
  if (f.kind === "video") {
    const img = el("img", {alt: "", width: 640, height: 400, loading: "lazy", src: pictureUrl("thumb", f)});
    img.onerror = () => img.remove();
    cover.append(img);
  } else {
    const c = el("canvas", {width: 640, height: 400});
    c.setAttribute("aria-hidden", "true");
    cover.append(c);
    getPeaks(f).then(p => drawBars(c.getContext("2d"), p, 32, 70, 576, 210, 12, () => "#171a18")).catch(() => {});
  }
  cover.append(el("span", {className: "play", textContent: "Putar & potong"}));
  cover.onclick = () => openCutter(f);
  const save = el("a", {className: "btn", href: mediaUrl(f.name) + "?simpan", download: f.name, textContent: "Simpan"});
  const del = el("button", {type: "button", className: "btn danger", textContent: "Hapus"});
  del.onclick = async () => {
    if (!confirm("Hapus file ini?\n" + f.name)) return;
    try { await api("/api/delete", {file: f.name}); } catch (err) { alert(err.message); }
    loadFiles();
  };
  for (const [b, verb] of [[cover, "Putar & potong"], [save, "Simpan"], [del, "Hapus"]]) b.setAttribute("aria-label", verb + " " + f.name);
  return el("li", {}, cover, el("p", {className: "name", textContent: f.name}),
    el("p", {className: "muted", textContent: (f.kind === "video" ? "Video, " : "Audio, ") + bytes(f.size)}),
    el("div", {className: "acts"}, save, del));
}

/* Meja potong */
const player = $("player");
const cut = {file: null, dur: 0, a: 0, b: 0, peaks: [], stop: false};

async function openCutter(f) {
  Object.assign(cut, {file: f, dur: 0, a: 0, b: 0, peaks: [], stop: false});
  $("cutname").textContent = f.name;
  $("strip").hidden = f.kind === "audio";
  if (f.kind === "video") $("strip").src = pictureUrl("strip", f);
  $("outs").hidden = f.kind === "audio";
  document.querySelector(`[name=out][value=${f.kind}]`).checked = true;
  player.classList.toggle("sound", f.kind === "audio");
  say($("cutmsg"));
  $("docut").disabled = $("try").disabled = true;
  player.src = mediaUrl(f.name);
  $("cutter").showModal();
  show();
  say($("wavenote"), "Menggambar gelombang suara.");
  try {
    const data = await getPeaks(f);
    if (cut.file !== f) return;
    cut.peaks = data;
    say($("wavenote"), data.length ? "" : "File ini gak ada suaranya.");
  } catch (err) {
    if (cut.file === f) say($("wavenote"), err.message);
  }
  draw();
}
player.addEventListener("loadedmetadata", () => {
  if (!isFinite(player.duration)) return;
  cut.dur = player.duration;
  cut.b = cut.dur;
  $("a").max = $("b").max = cut.dur;
  $("docut").disabled = $("try").disabled = false;
  show();
});
player.addEventListener("error", () => {
  if (cut.file) say($("cutmsg"), "Browser ini gak bisa memutar format file ini. Simpan filenya, atau unduh ulang di 1080p ke bawah.");
});

function setPoint(which, t) {
  if (!cut.dur) return;
  t = Math.min(cut.dur, Math.max(0, t));
  if (which === "a") cut.a = Math.min(t, cut.b - 0.1); else cut.b = Math.max(t, cut.a + 0.1);
  cut.a = Math.max(0, cut.a);
  cut.b = Math.min(cut.dur, cut.b);
  show();
}
function show() {
  for (const k of ["a", "b"]) {
    $(k).value = cut[k];
    $(k).setAttribute("aria-valuetext", clock(cut[k], true));
    $(k + "t").value = clock(cut[k], true);
  }
  // Kalau dua pegangan ketemu di ujung kanan, yang awal harus tetap bisa digeser.
  $("a").style.zIndex = cut.a > cut.dur / 2 ? 2 : 1;
  $("b").style.zIndex = cut.a > cut.dur / 2 ? 1 : 2;
  $("length").textContent = cut.dur ? "Panjang potongan " + clock(cut.b - cut.a, true) + " dari " + clock(cut.dur, true) : "Membuka file.";
  draw();
}
function draw() {
  const c = $("wave"), w = c.clientWidth, h = c.clientHeight, dpr = devicePixelRatio || 1;
  if (!w) return;
  if (c.width !== Math.round(w * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
  const g = c.getContext("2d"), mark = "#ffd02b", video = cut.file?.kind === "video";
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const xa = cut.dur ? cut.a / cut.dur * w : 0, xb = cut.dur ? cut.b / cut.dur * w : 0;
  if (video) {
    g.fillStyle = "rgba(23,26,24,.72)";
    g.fillRect(0, 0, xa, 76);
    g.fillRect(xb, 0, w - xb, 76);
    g.fillStyle = mark;
    g.fillRect(xa, 0, xb - xa, 4);
    g.fillRect(xa, 72, xb - xa, 4);
  } else {
    g.fillStyle = "rgba(255,208,43,.16)";
    g.fillRect(xa, 0, xb - xa, h);
  }
  const top = video ? 82 : 6;
  drawBars(g, cut.peaks, 0, top, w, h - top - 4, 4, x => x >= xa && x <= xb ? mark : "#7d867f");
  if (cut.dur) { g.fillStyle = "#fff"; g.fillRect(player.currentTime / cut.dur * w - 1, 0, 2, h); }
}
for (const k of ["a", "b"]) {
  $(k).addEventListener("input", e => {
    setPoint(k, Number(e.target.value));
    cut.stop = false;
    player.pause();
    player.currentTime = cut[k];
  });
  $(k + "t").addEventListener("change", e => {
    const t = parseClock(e.target.value);
    say($("cutmsg"), isNaN(t) ? "Tulis waktunya kayak 1:23,5 atau 83,5." : "");
    if (isNaN(t)) show(); else setPoint(k, t);
  });
  $(k + "here").onclick = () => setPoint(k, player.currentTime);
}
$("wave").addEventListener("click", e => {
  if (cut.dur) { cut.stop = false; player.currentTime = e.offsetX / $("wave").clientWidth * cut.dur; }
});
$("try").onclick = () => {
  player.currentTime = cut.a;
  cut.stop = true;
  player.play().catch(() => {});
};
player.addEventListener("pause", () => { cut.stop = false; });
player.addEventListener("seeked", draw);
player.addEventListener("play", function tick() {
  if (cut.stop && player.currentTime >= cut.b) player.pause();
  draw();
  if (!player.paused) requestAnimationFrame(tick);
});
addEventListener("resize", draw);
$("close").onclick = () => $("cutter").close();
$("cutter").addEventListener("close", () => {
  cut.file = null;
  player.pause();
  player.removeAttribute("src");
  player.load();
});
$("bench").addEventListener("submit", async e => {
  e.preventDefault();
  if (!cut.dur) return;
  $("docut").disabled = true;
  say($("cutmsg"));
  try {
    await api("/api/cut", {file: cut.file.name, start: cut.a, end: cut.b, output: document.querySelector("[name=out]:checked").value});
    $("cutter").close();
    await watch();
    $("work").scrollIntoView({block: "nearest"});
  } catch (err) {
    say($("cutmsg"), err.message);
    $("docut").disabled = false;
  }
});

loadFiles();
watch();
