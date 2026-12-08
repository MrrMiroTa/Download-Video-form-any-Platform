import os
import re
import shutil
import socket
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from flask import Flask, jsonify, render_template, request, send_file
import yt_dlp

app = Flask(__name__)

# Render Free has limited CPU/RAM; allow one yt-dlp operation at a time.
YTDLP_LOCK = threading.Lock()

BASE_DIR = Path(__file__).resolve().parent
DOWNLOAD_DIR = Path(os.environ.get("DOWNLOAD_DIR", BASE_DIR / "downloads"))
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Delete leftover files older than this many minutes
FILE_MAX_AGE_MINUTES = int(os.environ.get("FILE_MAX_AGE_MINUTES", "30"))

# Optional: path to a cookies.txt (Netscape format) to help with blocked / age-restricted videos
COOKIES_FILE = os.environ.get("COOKIES_FILE", "")
# yt-dlp writes back to the cookies file, but hosts like Render mount secret files read-only,
# so work from a writable copy.
COOKIES_COPY = ""
if COOKIES_FILE and Path(COOKIES_FILE).is_file():
    try:
        COOKIES_COPY = str(Path(tempfile.gettempdir()) / "yt_cookies.txt")
        shutil.copyfile(COOKIES_FILE, COOKIES_COPY)
        print("Cookies file loaded.")
    except Exception as exc:
        print(f"Could not copy cookies file: {exc}")
        COOKIES_COPY = ""


# ---------------------------------------------------------------- helpers
def clean_filename(name: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "_", name).strip() or "media"


def strip_ansi(text: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m|\[[0-9;]*m", "", text)


def find_ffmpeg_dir():
    """Folder containing ffmpeg, or None if it is already on PATH / not found."""
    exe = shutil.which("ffmpeg")
    if exe:
        return str(Path(exe).parent)

    # Windows fallback: WinGet, Chocolatey, C:\ffmpeg
    candidates = []
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(Path(local) / "Microsoft" / "WinGet" / "Packages")
        candidates.append(Path(local) / "Microsoft" / "WinGet" / "Links")
    candidates += [Path(r"C:\ffmpeg"), Path(r"C:\ProgramData\chocolatey\bin")]

    for base in candidates:
        if base.exists():
            for found in base.rglob("ffmpeg.exe"):
                return str(found.parent)
    return None


FFMPEG_DIR = find_ffmpeg_dir()
print(f"FFmpeg location: {FFMPEG_DIR or 'NOT FOUND'}")


def base_opts() -> dict:
    opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    if os.environ.get("YTDLP_VERBOSE") == "1":
        # Full yt-dlp debug output goes to the server logs (set YTDLP_VERBOSE=1 on the host)
        opts.update({"quiet": False, "no_warnings": False, "verbose": True})
    proxy = os.environ.get("PROXY_URL", "").strip()
    if proxy:
        # e.g. http://user:pass@host:port  (a residential proxy helps with YouTube blocks)
        opts["proxy"] = proxy
    if FFMPEG_DIR:
        opts["ffmpeg_location"] = FFMPEG_DIR
    if COOKIES_COPY:
        opts["cookiefile"] = COOKIES_COPY
    return opts


def is_youtube_url(url: str) -> bool:
    """Return True only for YouTube and its supported subdomains."""
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return False

    return (
        host == "youtube.com"
        or host.endswith(".youtube.com")
        or host == "youtu.be"
        or host == "youtube-nocookie.com"
        or host.endswith(".youtube-nocookie.com")
    )


def yt_dlp_options_for_url(url: str, options: dict | None = None) -> dict:
    """Apply YouTube PO-token settings without changing other extractors."""
    opts = dict(options if options is not None else base_opts())

    if not is_youtube_url(url):
        return opts

    extractor_args = dict(opts.get("extractor_args") or {})
    youtube_args = dict(extractor_args.get("youtube") or {})
    # mweb is the preferred client for BgUtils PO-token generation. Keep
    # fallback clients available for videos that do not work with mweb.
    youtube_args["player_client"] = ["mweb", "tv", "web_safari"]
    extractor_args["youtube"] = youtube_args
    opts["extractor_args"] = extractor_args

    # Do not send a personal YouTube login cookie by default from a public
    # hosted downloader. Set YOUTUBE_USE_COOKIES=1 only when needed.
    use_youtube_cookies = os.environ.get("YOUTUBE_USE_COOKIES", "0").strip().lower()
    if use_youtube_cookies not in {"1", "true", "yes"}:
        opts.pop("cookiefile", None)

    return opts


def cleanup_loop():
    """Background thread: remove old files so the disk never fills up."""
    while True:
        try:
            cutoff = time.time() - FILE_MAX_AGE_MINUTES * 60
            for f in DOWNLOAD_DIR.iterdir():
                if f.is_file() and f.stat().st_mtime < cutoff:
                    f.unlink(missing_ok=True)
        except Exception as exc:
            print(f"Cleanup error: {exc}")
        time.sleep(300)


threading.Thread(target=cleanup_loop, daemon=True).start()


# ----------------------------------------------------------------- routes
@app.route("/")
def index():
    return render_template("index.html")


@app.get("/health")
def health():
    try:
        with socket.create_connection(
            ("127.0.0.1", int(os.environ.get("POT_PORT", "4416"))),
            timeout=0.3,
        ):
            pot_server = True
    except (OSError, ValueError):
        pot_server = False

    return jsonify({
        "status": "ok",
        "ffmpeg": bool(FFMPEG_DIR or shutil.which("ffmpeg")),
        "deno": bool(shutil.which("deno")),
        "yt_dlp": yt_dlp.version.__version__,
        "bgutil_pot_server": pot_server,
        "youtube_player_clients": ["mweb", "tv", "web_safari"],
    })


@app.post("/api/formats")
def get_formats():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()

    if not url:
        return jsonify({"error": "Please provide a video URL."}), 400

    if not YTDLP_LOCK.acquire(blocking=False):
        return jsonify({"error": "The downloader is busy. Please try again shortly."}), 429

    try:
        with yt_dlp.YoutubeDL(yt_dlp_options_for_url(url)) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        return jsonify({"error": f"Could not inspect URL: {strip_ansi(str(exc))}"}), 400
    finally:
        YTDLP_LOCK.release()

    heights = set()
    for fmt in info.get("formats") or []:
        h = fmt.get("height")
        vcodec = fmt.get("vcodec")
        if h and vcodec and vcodec != "none":
            heights.add(int(h))

    return jsonify({
        "title": info.get("title") or "Untitled",
        "platform": info.get("extractor_key") or "Unknown",
        "thumbnail": info.get("thumbnail"),
        "qualities": sorted(heights, reverse=True),
    })


@app.post("/api/download")
def download_media():
    data = request.get_json(silent=True) or {}
    url = (data.get("url") or "").strip()
    mode = data.get("mode", "video")      # "video" or "audio"
    quality = data.get("quality", "best")  # "best", "1080", "720", ...

    if not url:
        return jsonify({"error": "Please provide a video URL."}), 400

    job_id = uuid.uuid4().hex[:8]
    # Short temp name (no title): long non-Latin titles break the 255-byte filename limit on Linux
    outtmpl = str(DOWNLOAD_DIR / f"{job_id}.%(ext)s")

    ydl_opts = base_opts()
    ydl_opts["outtmpl"] = outtmpl
    ydl_opts["restrictfilenames"] = True

    if mode == "audio":
        ydl_opts.update({
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
        })
    else:
        fmt_selector = "bestvideo+bestaudio/best"
        if quality and quality != "best":
            try:
                max_h = int(quality)
                fmt_selector = f"bestvideo[height<={max_h}]+bestaudio/best[height<={max_h}]/best"
            except ValueError:
                pass
        ydl_opts.update({"format": fmt_selector, "merge_output_format": "mp4"})

    if not YTDLP_LOCK.acquire(blocking=False):
        return jsonify({"error": "The downloader is busy. Please try again shortly."}), 429

    try:
        with yt_dlp.YoutubeDL(yt_dlp_options_for_url(url, ydl_opts)) as ydl:
            info = ydl.extract_info(url, download=True)
            base_path = Path(ydl.prepare_filename(info))
    except Exception as exc:
        for leftover in DOWNLOAD_DIR.glob(f"{job_id}.*"):
            leftover.unlink(missing_ok=True)
        return jsonify({"error": f"Download failed: {strip_ansi(str(exc))}"}), 400
    finally:
        YTDLP_LOCK.release()

    if mode == "audio":
        final_file = base_path.with_suffix(".mp3")
    else:
        final_file = base_path if base_path.exists() else base_path.with_suffix(".mp4")

    if not final_file.exists():
        matches = list(DOWNLOAD_DIR.glob(f"{job_id}.*"))
        if not matches:
            return jsonify({"error": "Output file not found after download."}), 500
        final_file = matches[0]

    # File name = download date and time, e.g. 2026-12-08_12-45-30.mp4
    safe_name = datetime.now().strftime("%Y-%m-%d_%H-%M-%S") + final_file.suffix
    response = send_file(final_file, as_attachment=True, download_name=safe_name)

    # Delete the server copy as soon as it has been sent
    def remove_files():
        for f in DOWNLOAD_DIR.glob(f"{job_id}.*"):
            try:
                f.unlink(missing_ok=True)
            except OSError:
                pass

    response.call_on_close(remove_files)
    return response


if __name__ == "__main__":
    # Local development only. In production use gunicorn (see Dockerfile).
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
    )