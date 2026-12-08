FROM python:3.12-slim

# FFmpeg is required to merge video+audio and to convert to MP3
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg ca-certificates git \
        libcairo2 libpango-1.0-0 libpangocairo-1.0-0 \
        libjpeg62-turbo libgif7 librsvg2-2 \
    && rm -rf /var/lib/apt/lists/*

# Deno: JavaScript runtime that yt-dlp needs to solve YouTube's challenges
COPY --from=denoland/deno:bin /deno /usr/local/bin/deno

WORKDIR /app

COPY requirements.txt .
# Always pull the newest yt-dlp (+ yt-dlp-ejs) when the image is built
RUN pip install --no-cache-dir -U -r requirements.txt

# Install the matching BgUtils PO-token HTTP provider (same version as requirements.txt).
RUN git clone --depth 1 --branch 2.0.2 \
      https://github.com/Brainicism/bgutil-ytdlp-pot-provider.git \
      /opt/bgutil-ytdlp-pot-provider \
    && cd /opt/bgutil-ytdlp-pot-provider/server \
    && deno install --allow-scripts=npm:canvas --frozen

COPY . .
COPY render-start.sh /usr/local/bin/render-start.sh
RUN chmod +x /usr/local/bin/render-start.sh
RUN mkdir -p /app/downloads

ENV PORT=8080 \
    PYTHONUNBUFFERED=1

EXPOSE 8080

# 1 worker + threads keeps memory low; long timeout because downloads can take minutes
CMD ["/usr/local/bin/render-start.sh"]
