FROM python:3.12-slim

# FFmpeg is required to merge video+audio and to convert to MP3
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Deno: JavaScript runtime that yt-dlp needs to solve YouTube's challenges
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno

WORKDIR /app

COPY requirements.txt .
# Always pull the newest yt-dlp (+ yt-dlp-ejs) when the image is built
RUN pip install --no-cache-dir -U -r requirements.txt

COPY . .
RUN mkdir -p /app/downloads

ENV PORT=8080 \
    PYTHONUNBUFFERED=1

EXPOSE 8080

# 1 worker + threads keeps memory low; long timeout because downloads can take minutes
CMD ["sh", "-c", "gunicorn app:app --bind 0.0.0.0:${PORT} --workers 1 --threads 4 --timeout 900"]
