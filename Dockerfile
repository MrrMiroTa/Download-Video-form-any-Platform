FROM python:3.12-slim

# FFmpeg is required to merge video+audio and to convert to MP3
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN mkdir -p /app/downloads

ENV PORT=8080 \
    PYTHONUNBUFFERED=1

EXPOSE 8080

# 1 worker + threads keeps memory low; long timeout because downloads can take minutes
CMD ["sh", "-c", "gunicorn app:app --bind 0.0.0.0:${PORT} --workers 1 --threads 4 --timeout 900"]
