"""Uploads a video and its thumbnail with the YouTube Data API v3."""
from __future__ import annotations

import time
from pathlib import Path

from . import config

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]


class YouTubeError(RuntimeError):
    pass


def _client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials(
        token=None,
        refresh_token=config.YT_REFRESH_TOKEN,
        client_id=config.YT_CLIENT_ID,
        client_secret=config.YT_CLIENT_SECRET,
        token_uri="https://oauth2.googleapis.com/token",
        scopes=SCOPES,
    )
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def check_channel(client) -> None:
    """Stop unless the saved permission is for this agent's own channel."""
    items = client.channels().list(part="id", mine=True).execute().get("items") or []
    want = config.CHANNELS[config.CHANNEL]["youtube"]
    if [i["id"] for i in items] != [want]:
        raise YouTubeError(f"অনুমতিটা {config.CHANNELS[config.CHANNEL]['name']} চ্যানেলের না")


def long_uploads() -> str:
    """"allowed" once the channel's phone number is verified, which custom thumbnails need too."""
    items = _client().channels().list(part="status", mine=True).execute().get("items") or [{}]
    return (items[0].get("status") or {}).get("longUploadsStatus", "unknown")


def explain(e: Exception) -> str:
    """A short reason to show in Telegram."""
    text = str(e)
    if "invalid_grant" in text:
        return "YouTube-এর অনুমতির মেয়াদ শেষ বা বাতিল হয়েছে, নতুন করে অনুমতি দিতে হবে"
    if "quotaExceeded" in text or "uploadLimitExceeded" in text:
        return "আজকের আপলোডের সীমা শেষ, কাল আবার চেষ্টা করুন"
    return text[:300]


def upload(path: Path, title: str, description: str, tags: list, ai: bool = False, publish_at: str = "", category: str = "") -> str:
    """Upload and return the new video's id. publish_at: it stays private until that moment (UTC), then YouTube makes it public."""
    from googleapiclient.http import MediaFileUpload

    client = _client()
    check_channel(client)
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900].replace("<", "").replace(">", ""),  # YouTube refuses < and >
            "tags": tags,
            "categoryId": category or config.YT_CATEGORY_ID,
            "defaultLanguage": config.LANG,
            "defaultAudioLanguage": config.LANG,
        },
        "status": {
            "privacyStatus": "private" if publish_at else config.YT_PRIVACY,
            **({"publishAt": publish_at} if publish_at else {}),
            "selfDeclaredMadeForKids": False,
            **({"containsSyntheticMedia": True} if ai else {}),  # YouTube asks to be told of realistic AI scenes
        },
    }
    media = MediaFileUpload(str(path), mimetype="video/mp4", chunksize=-1, resumable=True)
    request = client.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()
    return response["id"]


def is_gone(video_id: str) -> bool:
    """Has this video been deleted? (Asked as its owner, so a private one still counts as there.)"""
    client = _client()
    check_channel(client)
    return not client.videos().list(part="id", id=video_id).execute().get("items")


def set_thumbnail(video_id: str, path: Path, wait: float = 480) -> None:
    """A Short takes a custom thumbnail only once YouTube has finished processing the video."""
    from googleapiclient.http import MediaFileUpload

    client = _client()
    end = time.time() + wait
    while True:
        items = client.videos().list(part="processingDetails", id=video_id).execute().get("items") or [{}]
        status = (items[0].get("processingDetails") or {}).get("processingStatus")
        if status == "succeeded":
            break
        if status in ("failed", "terminated"):
            raise YouTubeError("YouTube ভিডিওটা প্রসেস করতে পারেনি")
        if time.time() > end:
            raise YouTubeError("ভিডিও প্রসেস হতে বেশি সময় লাগছে")
        time.sleep(15)
    client.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(path), mimetype="image/jpeg")).execute()
