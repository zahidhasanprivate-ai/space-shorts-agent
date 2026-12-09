"""Picks a new space topic and writes a Bangla Shorts script with Google Gemini (free tier)."""
from __future__ import annotations

import json
import time

import requests

from . import config

PROMPT = """You write scripts for a Bangla-language YouTube Shorts channel about space and astronomy.
Style: a short, gripping story that explains one idea. Start with a hook in the first sentence
(a surprising fact, a "what if", or a question). Speak to the viewer as "আপনি". Use simple,
natural Bangladeshi Bangla that is easy to read aloud; write numbers in Bangla words or digits that
are easy to pronounce. Keep the science accurate: no made-up numbers, no myths stated as fact.
End with one short line that invites a comment (a question to the viewer).

Pick ONE new topic yourself. It must be clearly different from every topic in this list of
topics already made:
{done}

Length: {min_words}-{max_words} Bangla words (about 40-55 seconds when read aloud).

Return ONLY JSON with exactly these keys:
{{
  "topic": "short English label for the topic, e.g. 'What if the Sun disappeared'",
  "title": "catchy Bangla YouTube title, at most 70 characters, no hashtags",
  "script": "the full Bangla narration, sentences ending with ।, ? or !",
  "description": "2-3 Bangla sentences describing the video",
  "tags": ["8-12 tags, mix of Bangla and English"],
  "image_queries": ["{n_images} short English search phrases for NASA's image library, one per part of the story, in story order, e.g. 'black hole', 'Saturn rings Cassini'"]
}}
"""


class WriterError(RuntimeError):
    pass


def write_script(topics_done: list) -> dict:
    if not config.GEMINI_API_KEY:
        raise WriterError("GEMINI_API_KEY is not set")
    done = "\n".join(f"- {t}" for t in topics_done[-300:]) or "- (none yet)"
    prompt = PROMPT.format(
        done=done, min_words=90, max_words=130, n_images=config.IMAGES_PER_VIDEO
    )
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{config.GEMINI_MODEL}:generateContent"
    )
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 1.0},
    }
    last_error = None
    for attempt in range(4):
        try:
            resp = requests.post(
                url,
                params={"key": config.GEMINI_API_KEY},
                json=payload,
                timeout=120,
            )
            if resp.status_code in (429, 500, 503):
                raise WriterError(f"Gemini busy ({resp.status_code})")
            if resp.status_code != 200:
                raise WriterError(f"Gemini error {resp.status_code}: {resp.text[:300]}")
            text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
            return _validate(json.loads(text))
        except (WriterError, KeyError, ValueError, requests.RequestException) as e:
            last_error = e
            print(f"  Gemini attempt {attempt + 1} failed: {e}", flush=True)
            time.sleep(10 * (attempt + 1))
    raise WriterError(f"Could not write a script: {last_error}")


def _validate(data: dict) -> dict:
    for key in ("topic", "title", "script", "description", "tags", "image_queries"):
        if not data.get(key):
            raise WriterError(f"Gemini answer is missing '{key}'")
    data["title"] = data["title"].replace("#", "").strip()[:90]
    data["tags"] = [str(t).strip() for t in data["tags"] if str(t).strip()][:15]
    data["image_queries"] = [str(q).strip() for q in data["image_queries"] if str(q).strip()]
    return data
