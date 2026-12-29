"""Minimal Telegram Bot API client."""
from __future__ import annotations

import json
import time
from pathlib import Path

import requests

from . import config

API = "https://api.telegram.org"


class TelegramError(RuntimeError):
    pass


def _post(url: str, data: dict, files, http_timeout: int):
    """A broken connection is tried again: a finished video must not be lost to it."""
    for wait in (5, 20, 60, None):
        try:
            return requests.post(url, data=data, files=files, timeout=http_timeout)
        except requests.ConnectionError as e:
            if wait is None:
                raise
            print(f"  Telegram connection broke ({type(e).__name__}), trying again in {wait} s", flush=True)
            time.sleep(wait)
            for part in (files or {}).values():
                part[1].seek(0)


def _call(method: str, http_timeout: int = 60, files=None, token: str | None = None, **params):
    url = f"{API}/bot{token or config.TELEGRAM_BOT_TOKEN}/{method}"
    data = {}
    for k, v in params.items():
        if v is None:
            continue
        data[k] = json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v
    resp = _post(url, data, files, http_timeout)
    body = resp.json()
    if not body.get("ok"):
        raise TelegramError(f"{method} failed: {body.get('description')}")
    return body["result"]


def buttons(*rows):
    """buttons([("✅ আপলোড", "approve:3"), ...], ...) -> inline keyboard markup."""
    return {
        "inline_keyboard": [
            [{"text": text, "callback_data": data} for text, data in row] for row in rows
        ]
    }


def get_updates(offset: int) -> list:
    # Reading with an offset confirms (deletes) every update below it on Telegram's side.
    for wait in (3, 8, 15, None):
        try:
            return _call("getUpdates", offset=offset, timeout=0, allowed_updates=["message", "callback_query"])
        except TelegramError as e:  # the watcher was reading at the same moment: a run must not end over that
            if wait is None or "Conflict" not in str(e):
                raise
            time.sleep(wait)


def send_message(text: str, markup=None, reply_to: int | None = None, html: bool = False) -> dict:
    return _call(
        "sendMessage",
        chat_id=config.TELEGRAM_CHAT_ID,
        text=text[:4096],
        reply_markup=markup,
        reply_to_message_id=reply_to,
        allow_sending_without_reply=True,
        parse_mode="HTML" if html else None,
    )


def send_video(path: Path, caption: str, markup=None) -> dict:
    with open(path, "rb") as f:
        return _call(
            "sendVideo",
            http_timeout=300,
            files={"video": (path.name, f, "video/mp4")},
            chat_id=config.TELEGRAM_CHAT_ID,
            caption=caption[:1024],
            supports_streaming="true",
            width=config.WIDTH,
            height=config.HEIGHT,
            reply_markup=markup,
        )


def send_document(path: Path, caption: str = "", mime: str = "video/mp4") -> dict:
    with open(path, "rb") as f:
        return _call(
            "sendDocument",
            http_timeout=300,
            files={"document": (path.name, f, mime)},
            chat_id=config.TELEGRAM_CHAT_ID,
            caption=caption[:1024],
        )


def resend_document(file_id: str, caption: str = "") -> dict:
    """Send a file Telegram already has again, by its file_id."""
    return _call("sendDocument", chat_id=config.TELEGRAM_CHAT_ID, document=file_id, caption=caption[:1024])


def send_audio(path: Path, title: str, caption: str = "", reply_to: int | None = None) -> dict:
    with open(path, "rb") as f:
        return _call(
            "sendAudio",
            http_timeout=300,
            files={"audio": (path.name, f, "audio/mp4")},
            chat_id=config.TELEGRAM_CHAT_ID,
            title=title,
            caption=caption[:1024],
            reply_to_message_id=reply_to,
        )


def answer_callback(callback_id: str, text: str = "") -> None:
    try:
        _call("answerCallbackQuery", callback_query_id=callback_id, text=text)
    except TelegramError:
        pass  # old button presses (older than ~15 min) can no longer be answered


def remove_buttons(message_id: int) -> None:
    try:
        _call(
            "editMessageReplyMarkup",
            chat_id=config.TELEGRAM_CHAT_ID,
            message_id=message_id,
            reply_markup={"inline_keyboard": []},
        )
    except TelegramError:
        pass


def download_file(file_id: str, dest: Path, token: str | None = None) -> Path:
    """token: the bot that received the file (a file id works only with its own bot)."""
    token = token or config.TELEGRAM_BOT_TOKEN
    info = _call("getFile", file_id=file_id, token=token)
    url = f"{API}/file/bot{token}/{info['file_path']}"
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as f:
            for chunk in r.iter_content(1 << 16):
                f.write(chunk)
    return dest
