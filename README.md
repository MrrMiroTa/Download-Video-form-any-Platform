# Video & Audio Downloader

Flask + yt-dlp + FFmpeg. Paste a link (YouTube, Facebook, Instagram, TikTok), pick a quality, download MP4 or MP3.

## Project layout

```
.
├── app.py
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── .gitignore
├── render.yaml
└── templates/
    └── index.html
```

## Run locally (Windows / macOS / Linux)

Requires Python 3.11+ and FFmpeg on your PATH.

```
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

## Run with Docker

```
docker build -t video-downloader .
docker run --rm -p 8080:8080 video-downloader
```

Open http://localhost:8080

## Deploy

Any host that runs Docker and allows long requests works (VPS, Render, Railway, Fly.io).
Serverless hosts (Vercel, Netlify) will NOT work: no FFmpeg, short time limits.

### Render
1. Push this folder to a GitHub repo.
2. Render dashboard > New > Blueprint (or Web Service) > select the repo. `render.yaml` is picked up automatically.
3. Health check path: `/health`.

### Railway / Fly.io
Connect the repo; the `Dockerfile` is detected. Make sure the app listens on the `PORT` the host provides (already handled).

### Any VPS
```
git clone <your-repo> && cd <your-repo>
docker build -t video-downloader .
docker run -d --restart unless-stopped -p 80:8080 --name vd video-downloader
```

## Environment variables (all optional)

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `8080` in Docker, `5000` locally | Port to listen on |
| `FILE_MAX_AGE_MINUTES` | `30` | Auto-delete leftover files older than this |
| `COOKIES_FILE` | none | Path to a Netscape-format `cookies.txt`, helps with blocked or age-restricted videos |
| `DOWNLOAD_DIR` | `./downloads` | Where temporary files are stored |
| `FLASK_DEBUG` | `0` | Set to `1` for debug mode (local only) |

## Keep yt-dlp updated

Platforms change often. Rebuild the image regularly (or run `pip install -U "yt-dlp[default]"`) so downloads keep working.

## Notes

- Datacenter IPs are often blocked by YouTube / Facebook / Instagram / TikTok. A `cookies.txt` can help but is not guaranteed.
- This app has no login or rate limit. If it is public, anyone can use your bandwidth. Put it behind a password or keep it private.
- Only download content you have the right to save and follow each platform's terms.
