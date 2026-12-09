"""Picks a new space topic and writes a Bangla Shorts script with Google Gemini (free tier)."""
from __future__ import annotations

import json
import re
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
  "image_queries": ["{n_images} English search terms for NASA's image library (images.nasa.gov), one per part of the story, in story order. Use 1-3 plain words naming a real object or mission that NASA photographs or illustrates, e.g. 'black hole', 'Saturn rings', 'Europa', 'exoplanet', 'Milky Way'. No words like 'render', 'concept', 'drifting' or 'billion'."]
}}
"""


class WriterError(RuntimeError):
    pass


API = "https://generativelanguage.googleapis.com/v1beta"
SKIP_WORDS = ("lite", "image", "tts", "audio", "live", "embedding", "thinking", "exp", "8b", "robotics")


def _version(name: str) -> tuple:
    nums = re.findall(r"\d+(?:\.\d+)?", name)
    return tuple(float(n) for n in nums[:1]) or (0.0,)


def pick_models() -> list:
    """GEMINI_MODEL if set, else stable Flash models this key can use, newest first.

    Google retires old model names now and then, and the newest model is often overloaded,
    so the agent tries them in order.
    """
    if config.GEMINI_MODEL:
        return [config.GEMINI_MODEL]
    resp = requests.get(
        f"{API}/models", params={"key": config.GEMINI_API_KEY, "pageSize": 1000}, timeout=60
    )
    if resp.status_code != 200:
        raise WriterError(f"Could not list Gemini models ({resp.status_code}): {resp.text[:300]}")
    names = [
        m["name"].split("/", 1)[1]
        for m in resp.json().get("models", [])
        if "generateContent" in m.get("supportedGenerationMethods", [])
    ]
    flash = [n for n in names if "flash" in n and not any(w in n for w in SKIP_WORDS)]
    stable = [n for n in flash if "preview" not in n] or flash
    if not stable:
        raise WriterError(f"No Gemini Flash model available; models: {', '.join(names[:20])}")
    # newest version first; among equals prefer the plain name (fewest extra parts)
    ordered = sorted(stable, key=lambda n: (_version(n), -len(n)), reverse=True)
    return ordered[:4]


def write_script(topics_done: list) -> dict:
    if not config.GEMINI_API_KEY:
        raise WriterError("GEMINI_API_KEY is not set")
    done = "\n".join(f"- {t}" for t in topics_done[-300:]) or "- (none yet)"
    prompt = PROMPT.format(
        done=done, min_words=90, max_words=130, n_images=config.IMAGES_PER_VIDEO
    )
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 1.0},
    }
    errors = []
    for model in pick_models():
        for attempt in range(2):
            try:
                resp = requests.post(
                    f"{API}/models/{model}:generateContent",
                    params={"key": config.GEMINI_API_KEY},
                    json=payload,
                    timeout=120,
                )
                if resp.status_code != 200:
                    raise RuntimeError(f"error {resp.status_code}: {resp.text[:200]}")
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                data = _validate(json.loads(text))
                print(f"  script written with {model}", flush=True)
                return data
            except (RuntimeError, WriterError, KeyError, ValueError, requests.RequestException) as e:
                errors.append(f"{model}: {e}")
                print(f"  {model} attempt {attempt + 1} failed: {e}", flush=True)
                if "error 4" in str(e):  # 4xx: this model won't work, try the next one
                    break
                time.sleep(8)
    raise WriterError("Could not write a script. " + " | ".join(errors[-3:]))


def _validate(data: dict) -> dict:
    for key in ("topic", "title", "script", "description", "tags", "image_queries"):
        if not data.get(key):
            raise WriterError(f"Gemini answer is missing '{key}'")
    data["title"] = data["title"].replace("#", "").strip()[:90]
    data["tags"] = [str(t).strip() for t in data["tags"] if str(t).strip()][:15]
    data["image_queries"] = [str(q).strip() for q in data["image_queries"] if str(q).strip()]
    return data
