"""Picks a new topic and writes a Shorts script with Google Gemini (free tier), in the channel's
language (Bangla or English) and about its subject (space or planet Earth): see config.CHANNEL."""
from __future__ import annotations

import json
import re
import time

import requests

from . import config

PROMPT = """You write scripts for a YouTube Shorts channel in {language} about {about}.
Style: a gripping story of about 2 minutes 50 seconds that explains one idea in depth, the way the
best science channels do it. The first sentence is the hook: put the viewer inside the story or
state the most surprising fact at once (no greeting, no "in this video"). In the next sentence or
two, raise the question the video will answer, and answer it only near the end. Build it up step by
step: what it is, how we know, how it works, a twist that changes what the viewer thought, and what
it means for them. Something new (a fact, a picture, a turn) must come every 8-10 seconds, and every
sentence must lead to the next one with "but" or "so", not "and then". Make people feel it is about
them: compare sizes, times and dangers with things from everyday life (a playing field, a bus ride,
a cup of tea, the length of one sleep), say what they would see, hear or feel if they stood there.
Keep every sentence short. {voice_rules} Keep the science accurate: no made-up numbers, no myths stated as fact.
End with one short line that invites a comment (a question to the viewer).

Pick ONE new topic yourself. It must be clearly different from every topic in this list of
topics already made:
{done}

Length: {min_words}-{max_words} {language} words (about 2 minutes 50 seconds when read aloud; never longer).

Return ONLY JSON with exactly these keys:
{{
  "topic": "short English label for the topic, e.g. 'What if the Sun disappeared'",
  "title": "catchy {language} YouTube title, at most 70 characters, no hashtags",
  "script": "the full {language} narration, sentences ending with {sentence_end}",
  "description": "2-3 {language} sentences describing the video",
  "tags": ["8-12 tags, {tag_mix}"],
  "image_queries": ["{n_images} English search terms for real photos and videos, one per part of the story, in story order. Use 1-3 plain words naming a real thing that has been photographed or filmed, e.g. {image_examples}. No words like 'render', 'concept', 'drifting' or 'billion'."]
}}
"""


WORDS = {
    "bn": {
        "language": "Bangla",
        "voice_rules": 'Speak to the viewer as "আপনি". Use simple, natural Bangladeshi Bangla that is easy to read '
                       "aloud; write numbers in Bangla words or digits that are easy to pronounce.",
        "sentence_end": "।, ? or !",
        "tag_mix": "mix of Bangla and English",
        "digits_rule": "Write numbers with Bangla digits in text fields.",
        "ex_when": "৪৫০ কোটি বছর আগে", "ex_measure": "১২,৭৪২ কিমি", "ex_big_words": "কোটি/লক্ষ/বিলিয়ন",
        "ex_units": '"কিলোমিটার", "কোটি বছর"', "ex_distance": "৪.২৪ আলোকবর্ষ", "ex_bar": "২২ কিমি",
        "ex_speed": "ঘণ্টায় ১০০ কিমি", "ex_sub": "কমেন্টে জানান", "ex_badge": "৬০০ কোটি টন!",
    },
    "en": {
        "language": "English",
        "voice_rules": 'Speak directly to the viewer as "you". Use simple, vivid, spoken English that is easy to '
                       "read aloud; write numbers so they are easy to say.",
        "sentence_end": "., ? or !",
        "tag_mix": "in English",
        "digits_rule": "Write numbers with normal digits in text fields.",
        "ex_when": "4.5 billion years ago", "ex_measure": "12,742 km", "ex_big_words": "million/billion",
        "ex_units": '"kilometers", "billion years"', "ex_distance": "4.24 light-years", "ex_bar": "22 km",
        "ex_speed": "100 km per hour", "ex_sub": "Tell us in the comments", "ex_badge": "6 billion tons!",
    },
}
TOPICS = {
    "space": {
        "about": "space and astronomy", "doc": "space", "sources": "NASA, ESA and observatories",
        "image_examples": "'black hole', 'Saturn rings', 'Europa', 'exoplanet', 'Milky Way'",
        "footage_examples": '"Olympus Mons", "Jupiter Great Red Spot", "Saturn rings", "solar flare", "Crab Nebula", '
                            '"Andromeda galaxy", "Earth from space", "rocket launch", "Mars surface", '
                            '"Pillars of Creation", "aurora from space", "Milky Way time-lapse", "telescope"',
        "topic_rule": "",
    },
    "earth": {
        "about": "the mysteries and wonders of planet Earth: strange places, volcanoes, oceans and deep-sea "
                 "life, caves, deserts, ice, extreme weather, rare natural phenomena and amazing animals "
                 "(never outer space, never people's tragedies)",
        "doc": "nature", "sources": "NOAA, USGS, NASA Earth observation and nature filmmakers",
        "image_examples": "'Lake Natron', 'lava flow', 'anglerfish', 'Grand Prismatic Spring', 'tornado'",
        "footage_examples": '"lava flow", "volcano eruption", "Lake Natron", "deep sea creatures", "coral reef", '
                            '"tornado", "lightning storm", "glacier calving", "sand dunes", "cave interior", '
                            '"Grand Canyon aerial", "geyser eruption", "aurora borealis", "whale breaching"',
        "topic_rule": 'This is a channel about Earth: use only the scene types "footage", "hook", "outro", '
                      '"number", "bars", "list", "steps", "timeline" and "diagram" (with body "earth").',
    },
}


def _words() -> dict:
    return {**WORDS[config.LANG], **TOPICS[config.TOPIC]}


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


def _ask_gemini(prompt: str, validate, what: str) -> dict:
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 1.0},
    }
    errors = []
    for model in pick_models():
        for attempt in range(3):
            try:
                resp = requests.post(
                    f"{API}/models/{model}:generateContent",
                    params={"key": config.GEMINI_API_KEY},
                    json=payload,
                    timeout=300,
                )
                if resp.status_code != 200:
                    raise RuntimeError(f"error {resp.status_code}: {resp.text[:200]}")
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                data = validate(json.loads(text))
                print(f"  {what} written with {model}", flush=True)
                return data
            except (RuntimeError, WriterError, KeyError, TypeError, ValueError, requests.RequestException) as e:
                errors.append(f"{model}: {e}")
                print(f"  {model} attempt {attempt + 1} failed: {e}", flush=True)
                if "error 4" in str(e):  # 4xx: this model won't work, try the next one
                    break
                time.sleep(20 * (attempt + 1))
    raise WriterError(f"Could not write the {what}. " + " | ".join(errors[-3:]))


def write_script(topics_done: list) -> dict:
    if not config.GEMINI_API_KEY:
        raise WriterError("GEMINI_API_KEY is not set")
    done = "\n".join(f"- {t}" for t in topics_done[-300:]) or "- (none yet)"
    lo, hi = (330, 390) if config.LANG == "bn" else (340, 400)
    prompt = PROMPT.format(done=done, min_words=lo, max_words=hi, n_images=config.IMAGES_PER_VIDEO, **_words())
    return _ask_gemini(prompt, _validate, "script")


def _validate(data: dict) -> dict:
    for key in ("topic", "title", "script", "description", "tags"):
        if not data.get(key):
            raise WriterError(f"Gemini answer is missing '{key}'")
    data["title"] = data["title"].replace("#", "").strip()[:90]
    data["tags"] = [str(t).strip() for t in data["tags"] if str(t).strip()][:15]
    data["image_queries"] = [str(q).strip() for q in data.get("image_queries") or [] if str(q).strip()]
    if not data["image_queries"]:
        data["image_queries"] = ["galaxy", "nebula", "Milky Way"] if config.TOPIC == "space" else \
            ["volcano", "ocean waves", "Earth from space"]
    return data


# ---------- storyboard: which animation goes with each part of the script ----------

BODIES = (
    "earth moon mercury venus mars jupiter saturn uranus neptune pluto asteroid comet exoplanet "
    "sun red_star blue_star white_dwarf neutron_star black_hole galaxy nebula universe rocket"
).split()
EARTH_BODIES = ["earth", "moon", "sun"]  # what the animations can draw for an Earth story


def bodies() -> list:
    return BODIES if config.TOPIC == "space" else EARTH_BODIES


def default_body() -> str:
    return "galaxy" if config.TOPIC == "space" else "earth"


SETTINGS = ("ocean", "ice", "fire", "forest", "desert", "cave", "storm", "sky", "space")
SCENE_TYPES = ("hook", "body", "number", "distance", "compare", "bars", "travel", "orbit", "explosion",
               "zoom", "list", "footage", "diagram", "steps", "timeline", "outro")

STORYBOARD_PROMPT = """You are the motion designer of a YouTube Shorts channel in {language} about {about}.
Each video should feel like a real {doc} documentary: MOST of it is real footage (real videos
and photographs from {sources}), with a few animated explainers in between
(big glowing numbers, comparisons, diagrams) only where they explain something footage can't. The narration is fixed (below). Split it, in
order and word for word, into {n_scenes} short scenes (one idea each, about 4-7 seconds of speech),
and choose what is shown during each. Viewers should always see something that explains what they
hear: real footage of the thing being talked about first; an animated explainer when the
narration gives a number, a comparison or a process.

Title: {title}
Narration:
{script}

Scene types (use the fields listed; all text in {language}, short: headings at most 6 words,
labels/pills at most 5 words):
- "footage": real video or photographs filling the screen (the actual object or event, never an
  illustration). fields: query (1-3 plain English words naming a real object or real event that
  has been filmed or photographed, e.g. {footage_examples}),
  heading, label (optional), body (a fallback picture). Every footage scene gets a DIFFERENT
  query, as concrete as possible, so every scene shows new footage. Never a vague one like
  "deep space void" or "frozen planet surface": name the real thing ("Andromeda galaxy", "Pluto").
- "diagram": one object with 2-3 labelled callouts pointing at it (parts, features, layers).
  fields: heading, body, labels: ["...", "..."] (each at most 4 words).
- "steps": a cause-and-effect chain of 2-3 steps with arrows. fields: heading,
  steps: [{{"text": "at most 7 words", "body": "..."}}].
- "timeline": 2-4 moments in time on a line. fields: heading, items: [{{"when": "e.g. {ex_when}",
  "text": "at most 6 words"}}].
- "hook": first scene. fields: text (the hook, at most 8 words), body.
- "body": one object, big. fields: body, heading, highlight (optional, a key word in yellow),
  and either measure (e.g. "{ex_measure}", shown with a yellow line across the object) or label.
- "number": a big number counting up. fields: heading, value (a plain JSON number, at most 6
  digits; put words like {ex_big_words} in unit), unit (e.g. {ex_units}), body (optional).
- "distance": two objects joined by a dotted line. fields: heading, from, to, from_label,
  to_label, value (e.g. "{ex_distance}").
- "compare": a small and a big object at true relative size. fields: heading, small, big,
  ratio (big diameter / small diameter, a number), small_label, big_label, text (optional).
- "bars": 2-4 quantities as growing bars, the biggest last. fields: heading, items: [{{"label",
  "value" (plain number), "display" (text shown on the bar, e.g. "{ex_bar}")}}].
- "travel": a rocket (or a beam of light) speeding through space. fields: heading, vehicle
  ("rocket" or "light"), speed (e.g. "{ex_speed}").
- "orbit": one object going round another, with its orbit drawn. fields: heading, center,
  orbiter, label (optional pill).
- "explosion": a star swells and explodes (supernova, impact, collision). fields: heading, body
  (what explodes), remnant (optional: neutron_star or black_hole left behind), text (optional).
- "zoom": a journey of scale, 2-4 objects from small to big, each replaced by the next bigger one.
  fields: heading, items: [{{"body", "label"}}].
- "list": 2-3 short points appearing one by one. fields: heading, items: ["...", "..."].
- "outro": last scene, the closing question. fields: text (at most 8 words), sub (e.g.
  "{ex_sub}"), body.

"body", "from", "to", "small", "big" must be one of: {bodies}.
Use numbers only from the narration; never invent facts. Use {n_footage} "footage" scenes spread through
the video (not first or last); footage scenes may follow each other. Vary the other scene types:
never the same non-footage type twice in a row, and no non-footage type more than {max_same} times; use numbers, distances, comparisons,
diagrams, steps, timelines, orbits, explosions and scale journeys whenever the narration fits them. {digits_rule}
{topic_rule}

Also choose the sound and look of the whole video from what the story is about:
- "mood" (picks the background music), one of: mystery, wonder, epic, tense, sad, calm, hopeful.
  Choose the feeling of most of the story, not only of its hook.
- "setting" (colours and what floats in the air), one of: ocean, ice, fire, forest, desert, cave,
  storm, sky, space.

Also design the video's thumbnail (a vertical poster that makes people tap): "text" is 2-5
punchy {language} words that create curiosity without lying (at most 24 characters, no hashtags),
"badge" is an optional very short shocking number or fact from the narration (e.g. "{ex_badge}"),
and "body" is the object to show big.

Return ONLY JSON: {{"mood": "...", "setting": "...", "thumbnail": {{"text": "...", "badge": "...", "body": "..."}},
"scenes": [{{"type": "...", "say": "the exact narration words of this scene", ...}}]}}
"""


def storyboard(script: dict) -> dict:
    """Ask Gemini for the scenes of an animated video and its thumbnail: {"scenes", "thumbnail"}."""
    if not config.GEMINI_API_KEY:
        raise WriterError("GEMINI_API_KEY is not set")
    words = len(script["script"].split())
    lo = max(8, round(words / 16))  # about one scene per 6 seconds of speech
    footage = (f"{max(3, lo // 2)}-{max(5, (lo * 2) // 3)}" if config.TOPIC == "space"
               else f"{max(4, (lo * 2) // 3)}-{max(6, (lo * 4) // 5)}")  # Earth: almost all real footage
    prompt = STORYBOARD_PROMPT.format(
        title=script["title"], script=script["script"], bodies=", ".join(bodies()),
        n_scenes=f"{lo}-{lo + 6}", n_footage=footage, max_same=max(2, lo // 8), **_words(),
    )
    return _ask_gemini(prompt, _validate_scenes, "storyboard")


def _num(v, default=0.0) -> float:
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return default


def _validate_scenes(data: dict) -> dict:
    scenes = data.get("scenes") if isinstance(data, dict) else None
    if not isinstance(scenes, list) or len(scenes) < 3:
        raise WriterError("storyboard has too few scenes")
    clean = []
    for s in scenes[:45]:
        if not isinstance(s, dict) or not str(s.get("say", "")).strip():
            continue
        s = {k: v for k, v in s.items() if v not in (None, "")}
        if s.get("type") not in SCENE_TYPES:
            s["type"] = "body"
        if config.TOPIC == "earth" and s["type"] in ("travel", "orbit", "explosion", "zoom", "distance", "compare"):
            s["type"] = "footage" if s.get("query") else "body"  # space animations don't fit an Earth story
        for key in ("body", "from", "to", "small", "big", "center", "orbiter", "remnant"):
            if key in s and s[key] not in bodies():
                s[key] = default_body()
        if s["type"] == "body":
            s.setdefault("body", default_body())
        if s["type"] == "number":
            s["value"] = _num(s.get("value"))
            if s["value"] <= 0 or s["value"] >= 10_000_000:
                s["type"] = "body"
                s.setdefault("body", default_body())
        if s["type"] == "compare":
            s["ratio"] = max(1.0, min(1000.0, _num(s.get("ratio"), 2.0)))
        if s["type"] == "bars":
            items = [i for i in s.get("items") or [] if isinstance(i, dict)]
            for i in items:
                i["value"] = _num(i.get("value"))
            items = [i for i in items if i["value"] > 0]
            if len(items) < 2:
                s["type"] = "body"
                s.setdefault("body", default_body())
            s["items"] = items[:4]
        if s["type"] == "zoom":
            items = [i for i in s.get("items") or [] if isinstance(i, dict)]
            for i in items:
                if i.get("body") not in bodies():
                    i["body"] = default_body()
            if len(items) < 2:
                s["type"] = "body"
                s.setdefault("body", items[0]["body"] if items else default_body())
            s["items"] = items[:4]
        if s["type"] == "footage":
            s["query"] = re.sub(r"[^A-Za-z0-9 \-]", "", str(s.get("query", ""))).strip()[:40]
            s.setdefault("body", default_body())
            if not s["query"]:
                s["type"] = "body"
        if s["type"] == "diagram":
            s["labels"] = [str(x).strip() for x in s.get("labels") or [] if str(x).strip()][:3]
            s.setdefault("body", "earth")
            if not s["labels"]:
                s["type"] = "body"
        if s["type"] == "steps":
            steps = [x for x in s.get("steps") or [] if isinstance(x, dict) and str(x.get("text", "")).strip()]
            for x in steps:
                if x.get("body") not in bodies():
                    x["body"] = default_body()
            s["steps"] = steps[:3]
            if len(steps) < 2:
                s["type"] = "body"
                s.setdefault("body", default_body())
        if s["type"] == "timeline":
            items = [x for x in s.get("items") or [] if isinstance(x, dict) and (x.get("when") or x.get("text"))]
            s["items"] = items[:4]
            if len(items) < 2:
                s["type"] = "body"
                s.setdefault("body", default_body())
        if s["type"] == "list":
            s["items"] = [str(i) for i in s.get("items") or [] if str(i).strip()][:3]
            if not s["items"]:
                s["type"] = "body"
                s.setdefault("body", default_body())
        clean.append(s)
    if len(clean) < 3:
        raise WriterError("storyboard has too few usable scenes")
    thumb = data.get("thumbnail") if isinstance(data.get("thumbnail"), dict) else {}
    hook = clean[0]
    thumb = {
        "text": str(thumb.get("text") or hook.get("text") or hook.get("heading") or "").strip()[:40],
        "badge": str(thumb.get("badge") or "").strip()[:30],
        "body": thumb.get("body") if thumb.get("body") in bodies() else hook.get("body", default_body()),
    }
    from .music import MOODS

    mood, place = str(data.get("mood", "")).strip().lower(), str(data.get("setting", "")).strip().lower()
    return {"scenes": clean, "thumbnail": thumb, "mood": mood if mood in MOODS else "wonder",
            "setting": place if place in SETTINGS else ("sky" if config.TOPIC == "earth" else "space")}


def thumbnail_from(script: dict, scenes: list) -> dict:
    """Thumbnail settings saved with the script, or ones taken from the first scene."""
    if script.get("thumbnail"):
        return script["thumbnail"]
    hook = scenes[0] if scenes else {}
    body = hook.get("body") if hook.get("body") in bodies() else default_body()
    return {"text": hook.get("text") or script["title"][:40], "badge": "", "body": body}


def simple_storyboard(script: dict) -> list:
    """Used when Gemini can't make a storyboard: a plain sequence of pictures, sentence by sentence."""
    sentences = [s for s in re.split(r"(?<=[।?!.])\s+", script["script"].strip()) if s]
    n = max(3, min(14, len(sentences)))
    per = max(1, -(-len(sentences) // n))
    parts = [" ".join(sentences[i:i + per]) for i in range(0, len(sentences), per)]
    pictures = (["galaxy", "nebula", "earth", "sun", "black_hole", "saturn", "universe", "jupiter"]
                if config.TOPIC == "space" else ["earth"])
    queries = [q for q in script.get("image_queries") or [] if q] + [script.get("topic", "")[:40]]
    queries = [re.sub(r"[^A-Za-z0-9 \-]", "", q).strip() for q in queries if q]
    queries = [q for q in queries if q]
    scenes = []
    for i, say in enumerate(parts):
        if i == 0:
            scenes.append({"type": "hook", "text": script["title"], "body": default_body(), "say": say})
        elif i == len(parts) - 1:
            scenes.append({"type": "outro", "body": default_body(), "say": say})
        elif queries and i % 3:  # mostly real footage, about what the video is about
            scenes.append({"type": "footage", "query": queries[i % len(queries)], "heading": "",
                           "body": pictures[i % len(pictures)], "say": say})
        else:
            scenes.append({"type": "body", "body": pictures[i % len(pictures)], "say": say})
    return scenes
