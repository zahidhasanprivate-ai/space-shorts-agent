"""Settings, read from environment variables (GitHub Secrets / Variables)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
STATE_FILE = DATA_DIR / "state.json"
WORK_DIR = ROOT / "work"  # temporary files, never committed


def env(name: str, default: str = "") -> str:
    # GitHub passes unset variables as empty strings, so treat empty as "not set"
    return os.environ.get(name, "").strip() or default


# --- Telegram ---
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID")  # only this chat may control the agent

# --- Script writing (Google Gemini free tier) ---
GEMINI_API_KEY = env("GEMINI_API_KEY")
# Empty = pick the newest available "Flash" model automatically
GEMINI_MODEL = env("GEMINI_MODEL", "")

# --- YouTube upload (optional: without these the agent sends the file for manual upload) ---
YT_CLIENT_ID = env("YT_CLIENT_ID")
YT_CLIENT_SECRET = env("YT_CLIENT_SECRET")
YT_REFRESH_TOKEN = env("YT_REFRESH_TOKEN")
YT_PRIVACY = env("YT_PRIVACY", "public")  # public | unlisted | private
YT_CATEGORY_ID = env("YT_CATEGORY_ID", "28")  # 28 = Science & Technology

# --- Schedule ---
TIMEZONE = env("TIMEZONE", "Asia/Dhaka")
# Times of day when the agent sends a new script, e.g. "09:00,15:00,21:00"
SLOTS = [s.strip() for s in env("SLOTS", "09:00,15:00,21:00").split(",") if s.strip()]
# Don't send more scripts while this many are still waiting for your voice
MAX_WAITING = int(env("MAX_WAITING", "1") or 1)

# --- Voice ---
# clone: the agent makes the narration in your voice by itself (Gemini reads, Seed-VC changes it
# to your voice); record: you record every script yourself
VOICE_MODE = env("VOICE_MODE", "clone").lower()
CLONE_VOICE = env("CLONE_VOICE", "Fenrir")  # the Gemini voice whose reading is changed to yours
CLONE_VOICES = [("Fenrir", "উত্তেজিত"), ("Puck", "প্রাণবন্ত"), ("Sadachbia", "চঞ্চল"), ("Enceladus", "রহস্যময়")]

# --- Video ---
WIDTH, HEIGHT, FPS = 1080, 1920, 30
IMAGES_PER_VIDEO = int(env("IMAGES_PER_VIDEO", "6") or 6)
# Telegram bots can only download files up to 20 MB, so keep the video below that
VIDEO_MAX_BITRATE = env("VIDEO_MAX_BITRATE", "2000k")
SUBTITLE_FONT = env("SUBTITLE_FONT", "Noto Sans Bengali")
# animated style (default) or the older NASA-photo slideshow
STYLE = env("STYLE", "animated").lower()
CHANNEL_NAME = env("CHANNEL_NAME", "")  # shown next to the logo in the corner
CHANNEL_NAME = env("CHANNEL_NAME", "")

# --- Background music (made by the agent itself) ---
MUSIC = env("MUSIC", "on").lower() not in ("off", "no", "false", "0")
MUSIC_DB = float(env("MUSIC_DB", "-6") or -6)  # louder: -3, quieter: -10
VOICE_ROOM = env("VOICE_ROOM", "on").lower() not in ("off", "no", "false", "0")
# send the raw and the cleaned voice with each video, to compare
VOICE_COMPARE = env("VOICE_COMPARE", "on").lower() not in ("off", "no", "false", "0")
# optional speech recognition for subtitle timing (e.g. large-v3); empty: time them by the pauses
WHISPER_MODEL = env("WHISPER_MODEL", "")
SFX_DB = float(env("SFX_DB", "-5") or -5)  # whoosh/boom loudness; -60 turns them off


def youtube_enabled() -> bool:
    return bool(YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN)
