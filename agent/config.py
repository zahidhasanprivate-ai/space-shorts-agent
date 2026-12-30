"""Settings, read from environment variables (GitHub Secrets / Variables)."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
WORK_DIR = ROOT / "work"  # temporary files, never committed


def env(name: str, default: str = "") -> str:
    # GitHub passes unset variables as empty strings, so treat empty as "not set"
    return os.environ.get(name, "").strip() or default


# --- Channel: one code base runs every channel; CHANNEL picks the language and the subject ---
CHANNELS = {
    # youtube: the channel's id, checked before every upload so a video never lands on another channel
    "orbit_bn": {"lang": "bn", "topic": "space", "name": "Orbit Tales", "youtube": "UC6FK1-8f6K-3wV7RVtC39ng"},
    "orbit_en": {"lang": "en", "topic": "space", "name": "Orbit Tales English", "youtube": "UC0TzEcVyh_IQoVNcE6ahn9g"},
    "terra_en": {"lang": "en", "topic": "earth", "name": "Terra Tales", "youtube": "UCsSzvm8nHlJ8_BUEPlQRSmg"},
    "terra_bn": {"lang": "bn", "topic": "earth", "name": "Terra Tales Bangla", "youtube": "UCze6naYBLjd9aa0YkGOJKQQ"},
}
CHANNEL = env("CHANNEL", "orbit_bn")
if CHANNEL not in CHANNELS:
    raise SystemExit(f"unknown CHANNEL {CHANNEL!r}; one of {', '.join(CHANNELS)}")
LANG = CHANNELS[CHANNEL]["lang"]  # language of the videos (messages to you stay in Bangla)
TOPIC = CHANNELS[CHANNEL]["topic"]
# each channel keeps its own jobs; the first channel keeps the old file name
STATE_FILE = DATA_DIR / ("state.json" if CHANNEL == "orbit_bn" else f"state_{CHANNEL}.json")
OWNER_STATE_FILE = DATA_DIR / "state.json"  # Orbit Tales: where your own recordings are


# --- Telegram ---
# every channel has its own bot, so their messages and buttons never mix: TELEGRAM_BOT_TOKEN is
# Orbit Tales' bot (it also opens your voice model and your old recordings), the others are
# TELEGRAM_BOT_TOKEN_ORBIT_EN, TELEGRAM_BOT_TOKEN_TERRA_EN and TELEGRAM_BOT_TOKEN_TERRA_BN
OWNER_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")
TELEGRAM_BOT_TOKEN = OWNER_BOT_TOKEN if CHANNEL == "orbit_bn" else env(f"TELEGRAM_BOT_TOKEN_{CHANNEL.upper()}")
TELEGRAM_CHAT_ID = env("TELEGRAM_CHAT_ID")  # only this chat may control the agent

# --- Script writing (Google Gemini free tier) ---
GEMINI_API_KEY = env("GEMINI_API_KEY")
# Empty = pick the newest available "Flash" model automatically
GEMINI_MODEL = env("GEMINI_MODEL", "")

# --- YouTube upload (optional: without these the agent sends the file for manual upload) ---
YT_CLIENT_ID = env("YT_CLIENT_ID")
YT_CLIENT_SECRET = env("YT_CLIENT_SECRET")
# one permission per channel, saved by tools/get_youtube_token.py: YT_REFRESH_TOKEN_ORBIT_BN, ...
YT_REFRESH_TOKEN = env(f"YT_REFRESH_TOKEN_{CHANNEL.upper()}")
# private until the first uploads have been checked; then set the variable YT_PRIVACY to public
YT_PRIVACY = env("YT_PRIVACY", "private")  # public | unlisted | private
YT_CATEGORY_ID = env("YT_CATEGORY_ID", "28")  # 28 = Science & Technology

# --- Schedule ---
TIMEZONE = env("TIMEZONE", "Asia/Dhaka")
# Times of day when a finished video should be waiting for your approval, for every channel
# The Earth channels: one Short a day besides the long videos, by 19:00, for Terra Tales by the clock of its viewers in the USA (Eastern time)
READY_AT = {"terra_en": "19:00", "terra_bn": "19:00"}
SLOT_ZONE = {"terra_en": "America/New_York"}.get(CHANNEL, TIMEZONE)
READY = [s.strip() for s in env(f"SLOTS_{CHANNEL.upper()}", READY_AT.get(CHANNEL) or env("SLOTS", "10:00,15:00,20:00")).split(",") if s.strip()]
# Work starts this many minutes earlier: four voices share the free machines (about 100 minutes),
# then each video is drawn (about an hour), and AI film for scenes without any real picture may take another hour. The channels start five minutes apart.
LEAD = int(env("LEAD_MINUTES", "290") or 290) - 5 * list(CHANNELS).index(CHANNEL)


def _earlier(clock: str, minutes: int) -> str:
    h, m = map(int, clock.split(":"))
    at = max(0, h * 60 + m - minutes)
    return f"{at // 60:02d}:{at % 60:02d}"


SLOTS = [_earlier(s, LEAD) for s in READY]  # when the script is written
SLOT_LATEST = {slot: _earlier(ready, -60) for slot, ready in zip(SLOTS, READY)}  # too late to start after this
# Don't send more scripts while this many are still waiting for your voice
MAX_WAITING = int(env("MAX_WAITING", "1") or 1)

# --- Voice ---
# clone: the agent makes the narration in your voice by itself (Gemini reads, Seed-VC changes it
# to your voice); record: you record every script yourself
VOICE_MODE = env("VOICE_MODE", "clone").lower()
# the Gemini voice whose reading is changed to yours
CLONE_VOICE = env("CLONE_VOICE", "Fenrir" if LANG == "bn" else "Charon")
CLONE_VOICES = ([] if LANG == "bn" else [("Charon", "ডকুমেন্টারি")]) + [("Fenrir", "উত্তেজিত"), ("Puck", "প্রাণবন্ত"), ("Sadachbia", "চঞ্চল"), ("Enceladus", "রহস্যময়")]

# a run started quickly, only to answer a click, has no browser and no ffmpeg to make videos with
CAN_BUILD = env("CAN_BUILD", "true").lower() != "false"

# --- Video ---
# WIDE=1: a long 16:9 video (agent/longform.py); otherwise a vertical Short
WIDE = env("WIDE") == "1"
WIDTH, HEIGHT, FPS = (1920, 1080, 30) if WIDE else (1080, 1920, 30)
SHAPE = WIDTH / HEIGHT
IMAGES_PER_VIDEO = int(env("IMAGES_PER_VIDEO", "12") or 12)
# Telegram bots can only download files up to 20 MB, so keep the video below that
VIDEO_MAX_BITRATE = env("VIDEO_MAX_BITRATE", "2000k")
SUBTITLE_FONT = env("SUBTITLE_FONT", "Noto Sans Bengali" if LANG == "bn" else "Noto Sans")
# animated style (default) or the older NASA-photo slideshow
STYLE = env("STYLE", "animated").lower()
CHANNEL_NAME = env("CHANNEL_NAME", "" if CHANNEL == "orbit_bn" else CHANNELS[CHANNEL]["name"])  # shown next to the logo in the corner

# --- Background music (made by the agent itself) ---
MUSIC = env("MUSIC", "on").lower() not in ("off", "no", "false", "0")
MUSIC_DB = float(env("MUSIC_DB", "-6") or -6)  # louder: -3, quieter: -10
VOICE_ROOM = env("VOICE_ROOM", "on").lower() not in ("off", "no", "false", "0")
# send the raw and the cleaned voice with each video, to compare
VOICE_COMPARE = env("VOICE_COMPARE", "on").lower() not in ("off", "no", "false", "0")
# optional speech recognition for subtitle timing (e.g. large-v3); empty: time them by the pauses
# (it understands English very well, so the English channels always use it)
WHISPER_MODEL = env("WHISPER_MODEL", "small.en" if LANG == "en" else "")
SFX_DB = float(env("SFX_DB", "-5") or -5)  # whoosh/boom loudness; -60 turns them off


def youtube_enabled() -> bool:
    return bool(YT_CLIENT_ID and YT_CLIENT_SECRET and YT_REFRESH_TOKEN)
