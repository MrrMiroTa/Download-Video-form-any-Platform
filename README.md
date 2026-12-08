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
| `YOUTUBE_USE_COOKIES` | `0` | Set to `1` to send the configured cookies file with YouTube requests; keep disabled unless a video requires login |
| `FLASK_DEBUG` | `0` | Set to `1` for debug mode (local only) |

## Keep yt-dlp updated

Platforms change often. Rebuild the image regularly (or run `pip install -U "yt-dlp[default]"`) so downloads keep working.

## Notes

- Datacenter IPs are often blocked by YouTube / Facebook / Instagram / TikTok. A `cookies.txt` can help but is not guaranteed.
- This app has no login or rate limit. If it is public, anyone can use your bandwidth. Put it behind a password or keep it private.
- Only download content you have the right to save and follow each platform's terms.


## Render Free + YouTube PO-token provider

The Docker image starts a local BgUtils PO-token HTTP provider (loopback only) before Gunicorn. The Python yt-dlp plugin and provider server are both pinned to version `2.0.2`. You do not need a second Render service or a paid proxy.

For YouTube URLs only, the app selects the `mweb`, `tv`, and `web_safari` player clients so yt-dlp can request PO tokens from the local provider. The existing yt-dlp options and cookie handling for Facebook, Instagram, and TikTok are left unchanged. YouTube cookies are disabled by default; set `YOUTUBE_USE_COOKIES=1` in Render only when you need your signed-in session for age-restricted or private content.

The `/health` response includes `bgutil_pot_server`. It should be `true` after the new image deploys. With `YTDLP_VERBOSE=1`, the logs should show `bgutil:http-2.0.2 (external)` and a line indicating that a PO token is being generated.

A process-wide lock limits the free service to one yt-dlp inspection/download operation at a time. Additional simultaneous requests receive HTTP 429 with a “downloader is busy” message rather than starting more extraction jobs on the small free instance.

**Important:** PO tokens address token-related YouTube verification failures; they do not remove an HTTP 429 or IP-based restriction on Render's shared outbound IP. If YouTube continues returning HTTP 429 on the initial webpage request, the free Render IP may still be blocked. Do not add random public proxies or repeatedly retry the same video.

Render Free web services sleep after inactivity, may restart, and do not have persistent disks. Downloads are temporary and this app removes the server-side copy after sending the file. The Render Blueprint is set to `plan: free`; an existing Dashboard-created service keeps its current plan until you change it in Render.
