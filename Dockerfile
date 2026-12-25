FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Sandi wajib diisi lewat variabel UNDUH_SANDI di layanan hosting.
CMD ["sh", "-c", ": \"${UNDUH_SANDI:?isi dulu UNDUH_SANDI}\"; pip install -q -U 'yt-dlp[default]'; exec python app.py --wifi --jangan-buka --folder /tmp/hasil"]
