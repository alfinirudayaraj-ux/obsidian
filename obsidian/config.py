"""Local configuration and secret-presence checks. Values are never printed."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

APP_NAME = "OBSIDIAN"
VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        pass


_load_dotenv(ROOT / ".env")


def data_dir() -> Path:
    custom = os.environ.get("OBSIDIAN_DATA_DIR", "").strip()
    path = Path(custom).expanduser() if custom else ROOT / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def db_path() -> Path:
    return data_dir() / "obsidian.db"


def token_path() -> Path:
    return data_dir() / "youtube_token.json"


def env_flag(name: str) -> bool:
    return bool(os.environ.get(name, "").strip())


def find_ytdlp() -> str | None:
    env_value = os.environ.get("OBSIDIAN_YTDLP", "").strip()
    if env_value and Path(env_value).exists():
        return env_value
    return shutil.which("yt-dlp")


def find_ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def integrations_status() -> dict[str, dict[str, object]]:
    """Presence-only status for external connections. Never returns secret values."""
    arena_key = env_flag("ARENA_API_KEY")
    yt_client = env_flag("YOUTUBE_CLIENT_ID") and env_flag("YOUTUBE_CLIENT_SECRET")
    yt_token = token_path().exists()
    yt_api_key = env_flag("YOUTUBE_API_KEY")
    return {
        "youtube_public_collector": {
            "connected": True,
            "label": "Public data collector",
            "detail": "Reads public channel pages and search results — no key required.",
        },
        "youtube_oauth": {
            "connected": bool(yt_client and yt_token),
            "label": "YouTube account (OAuth)",
            "detail": "Connected." if (yt_client and yt_token) else (
                "OAuth client found; waiting for one-time browser approval." if yt_client else "Not configured — add YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET to .env."
            ),
        },
        "arena": {
            "connected": arena_key,
            "label": "Arena API (strategy / writing)",
            "detail": "Key present in local environment." if arena_key else "Not configured — add ARENA_API_KEY to .env. Optional for the current metadata-only analyst.",
        },
        "ytdlp": {
            "connected": bool(find_ytdlp()),
            "label": "yt-dlp (deep transcript analysis + media tooling)",
            "detail": find_ytdlp() or "Not found on PATH.",
        },
        "ffmpeg": {
            "connected": bool(find_ffmpeg()),
            "label": "FFmpeg (production / audio checks)",
            "detail": find_ffmpeg() or "Not found on PATH.",
        },
    }
