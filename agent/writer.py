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
two, raise the one main question the whole video turns on. Then: the background needed to follow it; new facts step by
step, each bringing the answer closer; the most astonishing or important discovery; and the clear, complete answer to
the main question, with what it means for the viewer. Let the viewer feel what can be learned next, but never hold an answer back
only to tease: tell each thing as soon as the story has made it understandable. Something new (a fact, a picture, a turn) must come every 8-10 seconds, and every
sentence must follow from the one before it, as its result or as a surprise, never as just another fact.
Vary how sentences begin: at most three in the whole script may begin with "So" or "But" (or their
{language} words), never two in a row. Write for the eye: each sentence
describes something that happens and can be shown (something moves, falls, grows, swallows, breaks). Make people feel it is about
them: compare sizes, times and dangers with things from everyday life (a playing field, a bus ride,
a cup of tea, the length of one sleep), say what they would see, hear or feel if they stood there.
Make the size felt at least twice: set a size, distance, height or depth beside something known (the Earth, a city, a building, a
person, Mount Everest), with the comparison truly worked out from the real numbers.
Never only state a surprising fact: explain it. For every "what", say why or how it happens, one cause
at a time in plain words (this heats up, so that melts, so it rises), with a comparison people can picture, so
that a child of twelve could retell how it works. At least a third of the script is this explaining.
Keep every sentence short. {voice_rules} Keep the science accurate: no made-up numbers, no myths stated as fact,
every year, temperature and size as the sources give it, every comparison worked out.
End with one short line that invites a comment (a question to the viewer).

Whatever question the opening raises is answered completely before the end, and each part hands over to the next with a
reason to stay. Where scientists are not sure, say so ("may", "one idea is"); never tell a guess as a fact.

{learned}The channel covers: {areas}.
Pick ONE new topic yourself, from the one of these areas that the last ten topics below have touched least. It must be clearly different from every topic in this list of
topics already made:
{done}
The same thing at another place, under another name or from another side is NOT a new topic: after "The singing sands
of Badain Jaran", "The booming dunes of Nevada" is a repeat, and so is "The moving rocks of Death Valley" after "The
Sailing Stones of Racetrack Playa". Choose another place, animal, object or phenomenon altogether.

Length: {min_words}-{max_words} {language} words (about 2 minutes 50 seconds when read aloud; never longer).

Return ONLY JSON with exactly these keys:
{{
  "topic": "short English label for the topic, e.g. 'What if the Sun disappeared'",
  "nearest": "the topic in the list above that comes closest to yours, copied exactly",
  "repeat": "yes if your topic and that one are about the same place, animal, object or phenomenon, otherwise no",
  "titles": ["3 different {language} YouTube titles, best first, each at most 70 characters, no hashtags: one a question, one naming the most surprising true fact, one of your own choice. Each promises only what the video really tells"],
  "thumbnail_ideas": ["2 different ideas in English for the thumbnail, best first: one single main object that is really in the video, big and with strong contrast, and 2-4 {language} words. Never something the video does not show"],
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
        "ex_speed": "ঘণ্টায় ১০০ কিমি", "ex_sub": "কমেন্টে জানান", "ex_badge": "৬০০ কোটি টন!", "ex_thumb": '"পাথরটা হাঁটছে!", "জমে গিয়েও বেঁচে!", "এখানে নামলেই মৃত্যু"',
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
        "ex_speed": "100 km per hour", "ex_sub": "Tell us in the comments", "ex_badge": "6 billion tons!", "ex_thumb": '"THIS ROCK WALKS", "FROZEN BUT ALIVE", "DON\'T LAND HERE"',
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
        "areas": "planets, moons, the Sun and other stars; black holes, neutron stars and supernovae; galaxies, nebulae and the "
                 "history of the universe; exoplanets and the chance of life elsewhere; missions, rockets and telescopes; "
                 "mysteries of space and new discoveries",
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
        "areas": "mountains, volcanoes, earthquakes and the inside of the Earth; seas, the deep sea, rivers and waterfalls; "
                 "forests, deserts, glaciers and natural wonders; animals, plants, fossils and ancient life; weather, storms, "
                 "climate and natural change; how landscapes formed, natural history and strange places",
        "topic_rule": 'This is a channel about Earth: use only the scene types "footage", "hook", "outro", '
                      '"number", "bars", "list", "steps", "timeline" and "diagram" (with body "earth").',
    },
}

LONG_EARTH = {  # the long 16:9 videos of the two Terra channels (longform.py)
    "about": "the geography and nature of planet Earth: unusual countries, islands and borders, abandoned, underground and mysterious "
             "places, natural wonders and wildlife (never outer space)",
    "footage_examples": '"Bir Tawil desert", "Svalbard Longyearbyen", "Derinkuyu underground city", "Bouvet Island", "Aral Sea ship", '
                        '"Socotra dragon tree", "Himalaya aerial", "Venice canal", "fishing boats harbour", "desert caravan"',
}


def _words() -> dict:
    return {**WORDS[config.LANG], **TOPICS[config.TOPIC], **(LONG_EARTH if config.WIDE else {})}


class WriterError(RuntimeError):
    pass


class Repeated(WriterError):
    """The story was told before: the next try is told so."""


API = "https://generativelanguage.googleapis.com/v1beta"
SKIP_WORDS = ("lite", "image", "tts", "audio", "live", "embedding", "thinking", "exp", "8b", "robotics")


def _version(name: str) -> tuple:
    nums = re.findall(r"\d+(?:\.\d+)?", name)
    return tuple(float(n) for n in nums[:1]) or (0.0,)


def pick_models(light: bool = False, sharp: bool = False) -> list:
    """GEMINI_MODEL if set, else stable Flash models this key can use, newest first.

    Google retires old model names now and then, and the newest model is often overloaded,
    so the agent tries them in order. Every model has its own free requests per day. light: for
    small jobs; the Lite models first, which leaves the better ones to the scripts and storyboards.
    sharp: a small job that needs a good eye; the older full models first.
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
    lite = sorted((n for n in names if "flash-lite" in n and "preview" not in n
                   and not any(w in n for w in SKIP_WORDS[1:])), key=lambda n: (_version(n), -len(n)), reverse=True)
    if light:
        return (ordered[2:4] + lite[:2] if sharp else lite[:2] + ordered[2:4]) or ordered[:1]
    return ordered[:4] + lite[:2]  # a Lite model's work is still far better than none


def _limit(resp) -> tuple:
    """What a 429 answer says: ("day" or "minute", seconds to wait)."""
    wait = re.search(r'"retryDelay":\s*"(\d+)', resp.text)
    return ("day" if "PerDay" in resp.text else "minute"), min(65, int(wait.group(1)) + 2 if wait else 30)


def _ask_gemini(prompt: str, validate, what: str, images: list | None = None, light: bool = False,
                sharp: bool = False, calm: bool = False, best: bool = False) -> dict:
    """images: JPEG bytes Gemini should look at. light: a small job that can be done without.
    best: rather nobody than one of the small models."""
    import base64

    parts = [{"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(b).decode()}} for b in images or []]
    payload = {
        "contents": [{"role": "user", "parts": [*parts, {"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2 if light or calm else 1.0},
    }
    errors = []
    for model in [m for m in pick_models(light, sharp) if not (best and "lite" in m)]:
        for attempt in range(2 if light else 3):
            try:
                resp = requests.post(
                    f"{API}/models/{model}:generateContent",
                    params={"key": config.GEMINI_API_KEY},
                    json=payload,
                    timeout=240 if light else 300,
                )
                if resp.status_code == 429:
                    per, wait = _limit(resp)
                    if per == "minute" and attempt == 0:
                        print(f"  {model}: too many requests this minute, waiting {wait} s", flush=True)
                        time.sleep(wait)
                        continue
                    raise RuntimeError(f"error 429: free requests per {per} used up")
                if resp.status_code != 200:
                    raise RuntimeError(f"error {resp.status_code}: {resp.text[:200]}")
                text = resp.json()["candidates"][0]["content"]["parts"][0]["text"]
                data = validate(json.loads(text))
                print(f"  {what} written with {model}", flush=True)
                return data
            except (RuntimeError, WriterError, KeyError, TypeError, ValueError, requests.RequestException) as e:
                errors.append(f"{model}: {e}")
                print(f"  {model} attempt {attempt + 1} failed: {e}", flush=True)
                if isinstance(e, Repeated):  # otherwise it would often choose the very same thing again
                    parts_text = payload["contents"][0]["parts"][-1]
                    parts_text["text"] += f"\n\nAn earlier answer was refused: {e}. Choose something entirely different."
                if "error 4" in str(e):  # 4xx: this model won't work, try the next one
                    break
                time.sleep(20 * (attempt + 1))
    raise WriterError(f"Could not write the {what}. " + " | ".join(errors[-3:]))


# words that many topics share, so having them in common means nothing
COMMON = set("""the and for from with into its how why what where when that this near inside under over between beyond our your
great giant hidden lost secret mystery mysteries mysterious strange deadly deadliest largest biggest brightest coldest loneliest
loneliness emptiest immortal eternal real true history edge end death life birth origin creating destruction most universe space
world place planet planets star stars moon moons galaxy galaxies black hole holes white dwarf solar system sun earth ocean sea deep lake
river cave caves forest forests desert volcano ice island mountain water waters fire stone stones tree trees sand sands animal weapon effect
event crater paradox blue red volcanic wandering falling mercury venus mars jupiter saturn uranus neptune pluto milky way
physics rain greeting underwater singing moving object powerful explosion explosions""".split())


def _topic_words(topic: str) -> set:
    words = re.findall(r"[^\W_]+", re.sub(r"['’]s\b", "", topic.lower()))
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in words if (len(w) > 2 or w == "io" or w.isdigit()) and w not in COMMON}


ALIKE = {"booming": "singing", "whistling": "singing", "roaring": "singing", "humming": "singing", "dune": "sand", "rock": "stone",
         "boulder": "stone", "moving": "sailing", "sliding": "sailing", "walking": "sailing", "undersea": "underwater",
         "submarine": "underwater", "everlasting": "eternal", "undying": "immortal", "bioluminescent": "bioluminescence"}
# pairs of words that name a kind of thing, not one thing
SORTS = {"black hole", "white dwarf", "neutron star", "solar system", "milky way", "ice cave", "ice planet", "crater lake", "deep sea",
         "deep ocean", "hidden ocean", "volcanic moon", "ocean planet", "red giant", "great blue", "ocean floor", "immortal tree"}


def _topic_pairs(topic: str) -> set:
    """Two words in a row that name a phenomenon, though each alone says little: "singing sand", "sailing stone"."""
    words = [w[:-1] if w.endswith("s") and len(w) > 4 else w for w in re.findall(r"[^\W_]+", re.sub(r"['’]s\b", "", topic.lower()))]
    words = [ALIKE.get(w, w) for w in words]
    small = {"the", "most", "of", "a", "an", "in", "and", "to", "on", "at", "for", "from", "is", "are", "with", "how", "why", "great", "giant", "mystery"}
    return {f"{a} {b}" for a, b in zip(words, words[1:]) if a not in small and b not in small and a != b} - SORTS


def same_topic(topic: str, done: list) -> str:
    """The earlier topic that this one tells again ("Forest of Pando", "Trees of Pando"), or ""."""
    new = _topic_words(topic)
    plain = set(re.findall(r"\w+", topic.lower())) - {"the", "of", "a", "an", "in", "and", "to"}
    for old in reversed(done):
        words = _topic_words(old)
        both = new & words
        if both and len(both) * 2 >= min(len(new), len(words)):
            return old
        if _topic_pairs(topic) & _topic_pairs(old):
            return old
        if plain and plain == set(re.findall(r"\w+", old.lower())) - {"the", "of", "a", "an", "in", "and", "to"}:
            return old
    return ""


def write_script(topics_done: list, elsewhere: list = (), learned: str = "") -> dict:
    """elsewhere: the latest topics of the sister channel, whose footage would be the same."""
    if not config.GEMINI_API_KEY:
        raise WriterError("GEMINI_API_KEY is not set")
    avoid = [*elsewhere, *topics_done]
    done = "\n".join(f"- {t}" for t in avoid[-300:]) or "- (none yet)"
    lo, hi = (330, 380) if config.LANG == "bn" else (370, 420)
    prompt = PROMPT.format(done=done, learned=learned, min_words=lo, max_words=hi, n_images=config.IMAGES_PER_VIDEO, **_words())
    short = []

    def long_enough(data):
        data, n = _validate(data), len(str(data["script"]).split())
        if old := same_topic(str(data["topic"]), avoid):
            raise Repeated(f"'{data['topic']}' was made before, as '{old}'")
        if str(data.get("repeat", "")).strip().lower().startswith("yes"):
            raise Repeated(f"'{data['topic']}' is by its own word too close to '{data.get('nearest', '')}'")
        if n < 0.85 * lo:  # the smaller models stop early: half a story explains nothing
            short.append((n, data))
            raise WriterError(f"only {n} words, asked for {lo}-{hi}")
        return data

    try:
        script = _ask_gemini(prompt, long_enough, "script")
    except WriterError:
        if not short:
            raise
        n, script = max(short, key=lambda x: x[0])
        print(f"  no script was long enough: using the longest, {n} words", flush=True)
    return check_script(script)


CHECK_PROMPT = """You are the fact checker and copy editor of a science channel. Check this {language} narration.

Title: {title}{titles}
Description: {description}
Narration:
{script}

{reference}1. Facts: check every year, number, size, temperature, speed, name and comparison, and who did what.
   For each number, recall the true value and compare (does iron really melt at that temperature? was it
   discovered or photographed in that year? how many elephants is that weight?). A thing scientists only
   suspect must be told as a guess. Simplifications and vivid pictures are fine; wrong statements are not.
   Work out every comparison of sizes, distances, heights and depths again from the two real numbers. A title must not
   promise anything the narration doesn't tell.
2. Language: every word must be a correct {language} word in the {language} script, easy to read aloud.

Correct only what is wrong, with as few changed words as possible, in the same style; keep everything
else word for word and the length the same ({words} words). If nothing is wrong, give the texts back unchanged.

Return ONLY JSON: {{"problems": [{{"claim": "...", "truth": "..."}}], "title": "...", "titles": ["the other titles, in their order"], "description": "...", "script": "..."}}"""


def _reference(topic: str) -> list:
    """What Wikipedia has on the topic, to check the script against: [(address, text)]."""
    from . import footage

    out = []
    try:
        found = footage._commons({"list": "search", "srsearch": topic, "srlimit": 2}, (2, 5, 0), footage.WIKIPEDIA) or {}
        for hit in found.get("search", []):
            page = footage._commons({"titles": hit["title"], "prop": "extracts", "explaintext": 1, "redirects": 1}, (2, 5, 0), footage.WIKIPEDIA) or {}
            for p in page.get("pages", {}).values():
                if p.get("extract"):
                    out.append(("https://en.wikipedia.org/wiki/" + p["title"].replace(" ", "_"), f"[{p['title']}]\n{p['extract'][:9000]}"))
    except (requests.RequestException, KeyError, ValueError, TypeError) as e:
        print(f"  no reference text: {str(e)[:120]}", flush=True)
    print(f"  checked against: {', '.join(u for u, _ in out) or 'nothing found'}", flush=True)
    return out


def check_script(script: dict) -> dict:
    """The script with wrong facts and words corrected by a second, careful reading. Without Gemini
    (its free requests used up) the script stays as it is."""
    words = len(script["script"].split())
    pages = _reference(script.get("topic") or script["title"])
    if pages:
        script = dict(script, sources=[url for url, _ in pages])

    def check(data):
        for key in ("title", "description", "script"):
            if not str(data.get(key) or "").strip():
                raise WriterError(f"the check lost the {key}")
            _right_letters(data[key])
        if not 0.88 * words <= len(data["script"].split()) <= 1.1 * words:
            raise WriterError("the check changed the length")
        return data

    try:
        data = _ask_gemini(CHECK_PROMPT.format(title=script["title"], titles="".join(f"\nOther title: {t}" for t in script.get("titles", [])[1:]), description=script["description"],
                                               script=script["script"], words=words, reference="" if not pages else (
                                                   "What the encyclopedia says about it (trust it over your memory; it may hold less than the narration):\n"
                                                   + "\n\n".join(text for _, text in pages) + "\n\n"), **_words()),
                           check, "fact check", calm=True)
    except (WriterError, requests.RequestException) as e:
        print(f"  the script could not be checked: {str(e)[:200]}", flush=True)
        return script
    for p in data.get("problems") or []:
        print(f"  corrected: {str(p)[:300]}", flush=True)
    if data.get("problems"):
        script = dict(script, script=data["script"].strip(), description=data["description"].strip(),
                      title=data["title"].replace("#", "").strip()[:90])
        others = data.get("titles") if isinstance(data.get("titles"), list) else []
        if script.get("titles"):
            others = [str(t).replace("#", "").strip()[:90] for t in others if str(t).strip()]
            script["titles"] = list(dict.fromkeys([script["title"], *(others or script["titles"][1:])]))[:3]
    return script


def _right_letters(text) -> None:
    """Refuse text with letters of another script in it (a Hindi word in a Bangla sentence)."""
    import unicodedata

    home = ("LATIN", "GREEK", "BENGALI") if config.LANG == "bn" else ("LATIN", "GREEK")
    wrong = [c for c in str(text) if unicodedata.category(c) in ("Lu", "Ll", "Lo", "Lt", "Mc", "Mn", "Nd")
             and not c.isascii() and not unicodedata.name(c, "").startswith((*home, "COMBINING", "MICRO"))]
    if wrong:
        raise WriterError(f"letters of another script in the text: {''.join(wrong[:12])}")


def _validate(data: dict) -> dict:
    titles = data.get("titles") if isinstance(data.get("titles"), list) else []
    titles = [str(t).replace("#", "").strip()[:90] for t in [data.get("title"), *titles] if t and str(t).strip()]
    data["titles"] = list(dict.fromkeys(titles))[:3]
    if data["titles"]:
        data["title"] = data["titles"][0]
    ideas = data.get("thumbnail_ideas") if isinstance(data.get("thumbnail_ideas"), list) else []
    data["thumbnail_ideas"] = [str(x).strip()[:240] for x in ideas if str(x).strip()][:2]
    for key in ("topic", "title", "script", "description", "tags"):
        if not data.get(key):
            raise WriterError(f"Gemini answer is missing '{key}'")
    for key in ("title", "script", "description", "titles"):
        _right_letters(data[key])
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
    "io europa ganymede callisto titan enceladus triton "
    "sun red_star blue_star white_dwarf neutron_star black_hole galaxy nebula universe rocket"
).split()
EARTH_BODIES = ["earth", "moon", "sun"]  # what the animations can draw for an Earth story


def bodies() -> list:
    return BODIES if config.TOPIC == "space" else EARTH_BODIES


def default_body() -> str:
    return "galaxy" if config.TOPIC == "space" else "earth"


SETTINGS = ("ocean", "ice", "fire", "forest", "desert", "cave", "storm", "sky", "space")
SCENE_TYPES = ("shot", "explain", "hook", "body", "number", "distance", "compare", "bars", "travel", "orbit", "explosion",
               "zoom", "list", "footage", "diagram", "steps", "timeline", "outro")

SHOTS = {
    "space": {
        "planet": "one world, star, asteroid or comet, the camera gliding round it. fields: body",
        "orbit": "one thing circling another, its path drawn in light. fields: center, orbiter",
        "system": "the whole solar system, planets racing along their orbits. fields: body (optional planet meant)",
        "helix": "the Sun rushing through space with the planets spiralling behind it. no fields",
        "galaxy": "a spiral galaxy turning. fields: place (true to mark where we are in the Milky Way)",
        "collision": "two galaxies falling into each other. no fields",
        "black_hole": "a black hole with its glowing disk, bending light. fields: victim (optional body being swallowed)",
        "gravity": "space shown as a grid bending under something heavy. fields: body, orbiter",
        "magnetic": "the lines of magnetic force round a star or planet, fields: body",
        "compare": "a small thing, then the camera pulls back to show the huge one beside it. fields: small, big, ratio (big diameter / small diameter), small_label, big_label",
        "distance": "a flight along the line between two bodies. fields: from, to, from_label, to_label",
        "travel": "rushing through space past worlds. fields: vehicle (light or ship)",
        "explosion": "a star swells and blows up. fields: body, remnant (neutron_star or black_hole, optional)",
        "impact": "an asteroid hits a world, shock waves run round it. fields: body",
        "belt": "flying through a field of asteroids. fields: body (optional, what is in the distance)",
        "layers": "a world cut open to show its inside. fields: body, labels (2-3, from outside to inside)",
        "nebula": "flying through a coloured cloud of gas. no fields",
        "universe": "countless galaxies, the cosmic web. no fields",
    },
    "earth": {
        "globe": "the Earth turns and the camera dives to a place that gets marked (never just for a country: every country that is named gets its own map by itself). fields: lat, lon (plain numbers, the true place), label (its name), path (optional: 3-8 true [lat, lon] pairs in order, for the course of a river, a storm or a migration; it is drawn along the map)",
        "layers": "the Earth cut open to show crust, mantle and core. fields: labels (2-3, from outside to inside)",
        "volcano": "an erupting volcano, lava running down. no fields",
        "mountain": "flight over high mountains. no fields",
        "ice": "flight over a frozen land in falling snow. no fields",
        "desert": "flight over sand dunes. no fields",
        "ocean": "low over the waves. fields: look (calm or storm)",
        "underwater": "gliding under the sea. fields: look (clear, or deep for the dark deep sea with glowing life)",
        "hurricane": "a giant storm turning, seen from above. no fields",
    },
}
PLANETS = ("earth moon mercury venus mars jupiter saturn uranus neptune pluto exoplanet asteroid comet "
           "io europa ganymede callisto titan enceladus triton").split()
MARKS = ("up", "down", "lock", "target", "arrow", "cross", "check", "question", "warning")

SCENE_KINDS = """Scene types:
- "shot": a moving 3D shot. fields: shot (one of the list below) and that shot's own fields.
{shots}
- "footage": real video filling the screen. fields: query (1-3 plain English words naming a real
  object or event that has been filmed or photographed, e.g. {footage_examples}), label (optional:
  the name of the place, animal or thing, only when viewers can't know it), other (a second, simpler
  query for the same idea, in case nothing is found), view (how it is seen, chosen by what the words explain: "wide" for how vast
  something is, "close" for a surface or a small detail, "follow" to go along with a spacecraft, a river or a storm, "reveal" to
  uncover something huge slowly, "top" for a map, a coast or a landscape from above; add it to the query's words only if
  such pictures exist), pace ("slow" for mystery and wonder, "fast" for a sudden turn, otherwise leave out). Every footage scene gets
  a DIFFERENT, concrete query; never a vague one like "deep space void". Free libraries have photos of
  places, animals, rocks, weather, machines; they have nothing for feelings, for what happens inside a body, or for
  "explorer sweating". When the words are about such a thing, or only a comparison, show the story's
  own subject instead (its place, its rocks, its water), seen from another side.
- "explain": a 3D animation that explains (solid things under studio light, the camera moving round them), growing part by part exactly while the words are spoken. Such a scene
  may be longer (up to 9 seconds of speech), so that its parts are said one after another. fields: show (one of
  the list below) with that one's own fields, and "on": for every part, in order, the exact word of "say" at
  which it must appear (copied letter by letter).
    "meter": a thermometer or dial climbs from what everybody knows to this. fields: what (temperature, speed, pressure,
      depth, height, weight, time or force), value and ref_value (plain numbers in the same unit), display and ref_display
      (with the unit), label and ref_label (what each one is). parts: the known one, this one
    "particles": molecules in a box, one state turning into another. fields: from, to (gas, liquid or solid), kind (water, or
      leave out), squeeze (true if pressure does it), hot (true if it stays hot), from_label, to_label. parts: before, the change
    "forces": solid arrows from all sides pulling in against arrows pushing out. fields: body or icon (the thing in the middle), in_label, out_label
      (one may be left out), wins (in, out or leave out). parts: in, out
    "flow": something streams from one thing to another. fields: kind (heat, light, gas, water, lava, electricity, matter), from and
      to (each {{"body" or "icon", "text"}}), label. parts: from, to, label
    "chain": 2-4 causes, each leading to the next. fields: items: [{{"icon" or "body", "text"}}]
    "cycle": 3-4 steps that come round again and again. fields: items as in chain
    "versus": two things compared. fields: items: 2 of {{"icon" or "body", "text", "display" (optional number)}}
    "section": the ground, sea, ice or air cut open, a marker going down through it. fields: kind (ground, ocean, ice, air),
      items: 2-5 of {{"text", "display" (optional depth or height)}}, the top one first
    "share": a hundred balls, some of them light up; only when "say" itself names that share. fields: value (percent, 1-99), display, label. parts: the whole, the share
    "evolve": one big thing in the middle turning into the next, over a long time (the life of a star, a coast through the ages).
      fields: items: 3-4 of {{"body" or "icon", "text", "display" (optional time)}}
    "times": one thing becomes a great many of it, to show how many times more, heavier or bigger something is. fields: icon or body
      (the thing that is counted), value (how many, a plain number 2-1000), display (e.g. the number with its word), ref_label (the one
      thing), label (what they add up to). parts: the one, all of them
    "clock": a great clock whose hands race while time passes (how long something lasts, waits or takes). fields: display (the
      length of time), label (what happens in it). parts: the start, the time it took
    "ladder": 2-4 things side by side, each drawn as big as it really is beside the others, the smallest first. fields: items:
      [{{"icon" or "body", "text", "display" (its size with the unit), "value" (that size as a plain number, all in the same unit)}}]
{terrain}    "history": 2-4 moments along a road the camera follows. fields: items: [{{"icon" or "body", "display" (the year), "text"}}]
  "icon" is one single emoji that shows the thing itself (water 💧, heat 🔥, a volcano 🌋, a city 🏙️), a different
  one for every part; give "body" instead only where the text is the name of that world or star. Every "text" and label is 1-4 {language} words.
- "bars": only when 2-4 DIFFERENT amounts are compared (never two equal ones): growing 3D columns, the biggest last. fields: items:
  [{{"label", "value" (plain number), "display" (text on the bar, e.g. "{ex_bar}")}}].

Any shot or footage scene may also have:
- "on": for "value", a list with the exact word of "say" at which the number is spoken; for the labels of
  "layers", the word at which each one is named.
- "value": the number being said in that scene, very short, with its unit ({ex_measure}, {ex_speed});
  it appears glowing over the picture. At most 16 characters, only numbers from the narration.
- "mark": one sign that shows what is said: up, down, lock (stuck, fixed), target (this one here),
  arrow (look at this), cross (wrong, not so), check (true), question, warning. Use it in about one
  scene in four, only where it really fits; no arrow or target over footage: you don't know where in it the thing is.

"""

THUMB_RULES = """Also design the video's thumbnail, a vertical poster that has to make somebody stop scrolling and tap. It is seen small, for half a
second, so it shows ONE thing at its most dramatic moment, with very few huge words:
- "text": 2-4 short, everyday {language} words (at most 22 characters, no hashtags) that name the strangest or most dangerous thing that
  happens and leave one question open, in correct grammar: {ex_thumb}. Never a flat label ("The mystery of X", "Strange light", "Missing Lithium", "Secrets
  of ..."), never the title again, never anything the video does not really tell.
- "strong": the one word of "text" that hits hardest, copied exactly.
- "badge": a short true fact from the narration that is understood without having seen the video, a number always with its unit and
  what it means (e.g. "{ex_badge}"); never what "text" says already; "" if there is none as strong as that ("3x", "10M times" or "5 min" say nothing).
- "picture": 1-3 plain English words naming the one real thing that must be SEEN, for a photo search: the animal, rock, place or machine
  the title is about, by its own name ("wood frog", "sailing stone Racetrack Playa", "Voyager golden record"), never its surroundings. For an animal or a plant
  just its common English name.
{thumb_scene}Make two that differ in idea, words and what is shown: "thumbnail" (the better) and "thumbnail2", only of things that are in this video.

"""
STORYBOARD_PROMPT = """You are the director of a YouTube Shorts channel in {language} about {about}.
Work like the best animated science Shorts: there are no titles or text cards. The picture itself
tells the story: while a phrase is spoken, exactly THAT is happening on screen. If the narration
says "the Earth circles the Sun", the Earth circles the Sun; if it says "it is swallowed", it is
swallowed. A viewer with the sound off should still follow the story.

The narration is fixed (below). Split it, in order and word for word, into {n_scenes} scenes of about
3-6 seconds of speech (one picture idea each) and choose what is shown during each.

Title: {title}
Narration:
{script}

""" + SCENE_KINDS + """{mix}
Explain while it is told: wherever the narrator says how or why something happens, how big, hot, deep or fast it is,
what it is made of, or what leads to what, use "explain" (or bars, compare, layers, gravity, orbit), so the viewer SEES the
reason at that very word. At least a quarter of the scenes explain in this way, with at least four different kinds of "show",
none more than twice, never three explaining scenes in a row. Every part of a drawing must be true and say what the narrator
says there: real causes, real forces, real numbers. Where he only asks a question or sets a mood, show a picture, not a drawing.
Cut fast at the start: the first four scenes are the shortest of the video (2-3 seconds of speech each), each with a very different
picture, so nobody scrolls away.
{seen}A good order for one idea: the real thing, then closer, then a drawing that explains it, then a comparison, then on. A volcano that
erupts is shown for real AND cut open; a layer that is named is pointed at. Only pictures that show what is being said: never one
just because it is beautiful. A camera move must help to understand (closer to a detail, back to show the size).
A sentence that speaks of two things becomes two scenes (how far Mars is: first the Earth and Mars, then the distance beside something
known). A picture that explains stays until its explanation is finished.
Vary the views: wide, close, following, revealing, from above, cut open, side by side; never the same view three times running.
Whatever the story makes vast must be measured once against something known (compare, distance, versus, meter or bars).
The same world, place or creature looks the same all through the video: the same body, look and colours; if it changes, the words say why.
Come back to the main thing of the story before the end.
Never show the same picture twice. Two neighbouring scenes may use the same shot with the same fields (the camera
goes on, only value or mark changes), never three. Otherwise change the shot every time, and use as many different
shots as the story allows; the same shot with the same fields comes back at most once, much later. The first scene must be the most
striking picture of the whole video; the last one a picture that stays in the mind. Show the same
single object ("planet" with the same body) in at most three scenes: show what it DOES instead (its
gravity, its magnetism, its inside, what it swallows or burns, how big it is next to something known).
"compare" is only for the true SIZES of two worlds or stars (never a black hole, galaxy or cloud); its labels are just their names.
A label must name exactly the thing drawn. A planet of another star is always "exoplanet", never Jupiter or another planet we know.
"moon" is only our own Moon. For a moon of another planet use its own name (io, europa, ganymede, callisto, titan,
enceladus, triton), also as the orbiter and in the thumbnail; for any other moon use "asteroid".
"layers" is only for the real layers inside that body (Earth: crust, mantle, core), never for a
cave, a well or anything else under the ground.

"body", "center", "orbiter", "victim", "from", "to", "small", "big" must be one of: {bodies}.
All text in {language}. Never invent facts. {digits_rule}

Also choose the sound and look of the whole video from what the story is about:
- "mood" (picks the background music), one of: mystery, wonder, epic, tense, sad, calm, hopeful.
  Choose the feeling of most of the story, not only of its hook.
- "setting" (colours and the sound of the place), one of: ocean, ice, fire, forest, desert, cave,
  storm, sky, space.

""" + THUMB_RULES + """Return ONLY JSON: {{"mood": "...", "setting": "...", "thumbnail": {{"text": "...", "strong": "...", "badge": "...", "picture": "..."{thumb_key}}}, "thumbnail2": {{the same fields}},
"scenes": [{{"type": "...", "say": "the exact narration words of this scene", ...}}]}}
"""
THUMB_SCENE = """- "body": the object of the list above to show big.
- "scene": the most dramatic 3D shot of the story, {{"shot": ..., and its fields}}, one of: black_hole (with a "victim" being swallowed),
  explosion, impact, collision, magnetic, compare (tiny beside huge), orbit, galaxy, layers, planet. Prefer something HAPPENING over a
  planet that just hangs there, but only what the story tells. Leave "scene" out when the story is about something people
  built or photographed (a spacecraft, a telescope, a record, a crater): then the real photo named in "picture" is used.
""".replace("{{", "{").replace("}}", "}")
MIX = {
    "space": "Use real footage for at least half of the scenes: real things people have filmed or photographed, always the very "
             "object, mission, instrument or place the words are about, by its own name (\"Cygnus X-1\", \"Event Horizon Telescope\", "
             "\"Voyager spacecraft\", \"Kitt Peak observatory\"), so that no other video could use the same picture. Use 3D shots and "
             "drawings for what no camera has seen. The same kind of 3D shot comes at most twice in the whole video.",
    "earth": "This is a channel about Earth: use real footage for about three quarters of the scenes, always of the very "
             "thing being talked about, and 3D shots where a camera could not be or where the place must be found on the "
             "globe (one globe shot near the beginning if the story has a place). Never outer space.",
}


def _earth_shows() -> str:
    return EARTH_SHOWS.replace("{{", "{").replace("}}", "}") if config.TOPIC == "earth" else ""


def _wide(prompt: str) -> str:
    """The same request for one chapter of a long 16:9 documentary."""
    for old, new in (("a YouTube Shorts channel", "a YouTube channel for long 16:9 documentaries"), ("best animated science Shorts", "best geography documentaries"),
                     ("The narration is fixed (below).", "This is ONE CHAPTER of a longer film. The narration is fixed (below)."),
                     ("about\n3-6 seconds of speech", "about\n4-8 seconds of speech"),
                     ("a vertical poster that has to make somebody stop scrolling and tap", "a wide 16:9 picture (words on one side, the subject on the other) that has to make somebody click")):
        assert old in prompt, old
        prompt = prompt.replace(old, new)
    return prompt


def storyboard(script: dict, recent: dict | None = None) -> dict:
    """Ask Gemini for the scenes of an animated video and its thumbnail: {"scenes", "thumbnail"}.
    recent: what the channel's last videos looked like, {"queries": [...], "shots": [...], "first": [...]}."""
    if not config.GEMINI_API_KEY:
        raise WriterError("GEMINI_API_KEY is not set")
    words = len(script["script"].split())
    lo = max(8, round(words / (13 if config.WIDE else 11)))  # about one scene per 4-5 seconds of speech
    shots = "\n".join(f'    "{k}": {v}' for k, v in SHOTS[config.TOPIC].items())
    seen = ""
    if recent and any(recent.values()):
        seen = ("Regular viewers have just seen the channel's last videos and are tired of their pictures. This video must look new:\n"
                f"- footage already shown, never ask for it again: {', '.join(recent.get('queries') or []) or '-'}\n"
                f"- 3D shots used most lately, only where the story really is about them: {', '.join(recent.get('shots') or []) or '-'}\n"
                f"- the last videos opened with: {', '.join(recent.get('first') or []) or '-'}. Open this one with something else.\n"
                + (f"- kinds of explaining animation used most lately: {', '.join(recent['shows'])}. Prefer the other kinds of \"show\" wherever they fit the words.\n" if recent.get("shows") else "")
                + (f"- the last thumbnails showed: {', '.join(recent['thumbs'])}. Show another body unless the story is about nothing else.\n" if recent.get("thumbs") else ""))
    if script.get("thumbnail_ideas"):
        seen += "Ideas for the two thumbnails: " + " / ".join(script["thumbnail_ideas"]) + "\n"
    prompt = (_wide(STORYBOARD_PROMPT) if config.WIDE else STORYBOARD_PROMPT).format(
        seen=seen,
        title=script["title"], script=script["script"], bodies=", ".join(b for b in bodies() if b != "rocket"),
        n_scenes=f"{lo}-{lo + 8}", shots=shots, mix=MIX[config.TOPIC], terrain=_earth_shows(), **_words(),
        thumb_scene=THUMB_SCENE if config.TOPIC == "space" else "", thumb_key=', "body": "...", "scene": {...}' if config.TOPIC == "space" else "",
    )
    few = []

    def enough(data):
        board = _validate_scenes(data)
        if len(board["scenes"]) < 0.7 * lo:  # the smaller models make long scenes: the same picture for ten seconds
            few.append(board)
            raise WriterError(f"only {len(board['scenes'])} scenes, asked for {lo}-{lo + 8}")
        return board

    try:
        board = _ask_gemini(prompt, enough, "storyboard")
    except WriterError:
        if not few:
            raise
        board = max(few, key=lambda b: len(b["scenes"]))
        print(f"  no storyboard had enough scenes: using the one with {len(board['scenes'])}", flush=True)
    return _more_varied(script, board)


LIMITS = {"planet": 3, "globe": 1, "country": 9}  # how often one shot of the same thing may come; two is the rule
KINDS = {"planet": 4, "orbit": 3, "globe": 2, "country": 9}  # and one kind of shot, whatever it shows; two is the rule
SAME_SHOT = ("shot", "body", "center", "orbiter", "from", "to", "small", "big", "look", "lat", "lon", "victim")
OLD_SHOTS = {"orbit": "orbit", "distance": "distance", "compare": "compare", "travel": "travel", "explosion": "explosion"}
EXPLAINING = ("explain", "bars", "number", "diagram", "steps", "timeline")


def repeats(scenes: list) -> list:
    """The scenes (by position) that show again what the viewer has already seen enough of."""
    out, seen, many, run, last = [], {}, {}, 0, None
    for i, s in enumerate(scenes):
        kind = s.get("shot") if s["type"] == "shot" else OLD_SHOTS.get(s["type"])
        if kind or s["type"] in ("body", "hook", "outro"):
            kind = kind or "planet"
            key = (kind, *(str(s.get(k)) for k in SAME_SHOT[1:]))
        elif s["type"] == "footage":
            kind, key = "footage", ("footage", str(s.get("query", "")).lower())
        elif s["type"] == "explain":
            kind, key = "explain", ("explain", s["show"])
        else:
            last = None
            continue
        run = run + 1 if key == last and kind != "footage" else 1
        last = key
        if run == 1:
            seen[key] = seen.get(key, 0) + 1
            many[kind] = many.get(kind, 0) + 1
        most = 1 if kind == "footage" else LIMITS.get(kind, 2)
        crowd = kind not in ("footage", "explain") and many[kind] > KINDS.get(kind, 2)
        if run > 2 or seen[key] > most or crowd:
            out.append(i)
            if run == 1:
                seen[key] -= 1
                many[kind] -= 1
            last, run = (last, run) if run > 1 else (None, 0)
    return out


VARY_PROMPT = """You are the director of a YouTube Shorts channel in {language} about {about}. The storyboard
below shows some pictures again and again, which bores the viewer. Give the scenes listed at the end NEW pictures.

Title: {title}
Storyboard (scene number, what is shown, the words spoken):
{board}

{kinds}
{mix}
"moon" is only our own Moon. A planet of another star is always "exoplanet". "body", "center", "orbiter", "victim", "from", "to",
"small", "big" must be one of: {bodies}.
All text in {language}. Never invent facts: only numbers from the narration, or ones everybody knows (water boils at 100 degrees).

Change exactly these scenes: {change}. {why}
Each must show what its own words say, and none may repeat a picture used anywhere else in the storyboard.
Return ONLY JSON: {{"scenes": [{{"scene": 7, "type": "...", ...its fields}}]}} without "say"."""


def _more_varied(script: dict, board: dict) -> dict:
    """Ask once or twice for other pictures where the storyboard repeats itself or explains too little."""
    for _ in range(2):
        scenes = board["scenes"]
        again = repeats(scenes)
        few = max(0, max(4, round(len(scenes) * 0.2)) - sum(s["type"] in EXPLAINING for s in scenes))
        plain = [i for i, s in enumerate(scenes) if 0 < i < len(scenes) - 1 and i not in again and s["type"] not in EXPLAINING
                 and s.get("shot") not in ("compare", "layers", "gravity", "orbit", "globe")] if few > len(again) else []
        plain = plain[::max(1, len(plain) // max(1, few - len(again)))][: few - len(again)] if plain else []
        change = sorted({*again, *plain})
        if len(change) < 2 and not again:
            break
        print(f"  {len(again)} scenes repeat a picture, {few} more should explain: asking for {len(change)} new ones", flush=True)

        def look(s):
            return ", ".join(f"{k}={v}" for k, v in s.items() if k not in ("say", "on"))[:160]

        def merge(data):
            rows = data["scenes"] if isinstance(data, dict) else data
            new = {int(r["scene"]): {k: v for k, v in r.items() if k not in ("scene", "say")} for r in rows if isinstance(r, dict)}
            merged = [dict(new[i], say=s["say"]) if i in change and i in new else s for i, s in enumerate(scenes)]
            done = _validate_scenes(dict(board, scenes=json.loads(json.dumps(merged))))
            if len(done["scenes"]) != len(scenes) or len(repeats(done["scenes"])) > len(again):
                raise WriterError("the new pictures are no better")
            return dict(board, scenes=done["scenes"])

        why = "At least %d of them must be of the type explain." % few if few else ""
        try:
            board = _ask_gemini(VARY_PROMPT.format(
                title=script["title"], board="\n".join(f"{i}. [{look(s)}] {s['say']}" for i, s in enumerate(scenes)),
                kinds=SCENE_KINDS.format(shots="\n".join(f'    "{k}": {v}' for k, v in SHOTS[config.TOPIC].items()), terrain=_earth_shows(), **_words()),
                mix=MIX[config.TOPIC], bodies=", ".join(b for b in bodies() if b != "rocket"), change=", ".join(map(str, change)),
                why=why, **_words()), merge, "more varied pictures", light=True, sharp=True)
        except WriterError as e:
            print(f"  the pictures stay as they are: {str(e)[:200]}", flush=True)
            break
    return board


TERRAIN = {  # drawings of the ground on the move, and what their parts are, in order
    "collide": "two plates push together and mountains rise (parts: left plate, right plate, mountains)",
    "subduct": "an ocean plate dives under a continent and feeds volcanoes (parts: ocean plate, continent, magma, volcano)",
    "rift": "the land is torn apart and a valley or sea opens (parts: torn land, magma, new valley)",
    "erupt": "magma rises inside a volcano and breaks out (parts: magma chamber, the pipe, eruption)",
    "quake": "a fault slips and waves run through the ground (parts: fault, focus of the quake, shaking surface)",
    "island": "a hot spot builds a volcano on the sea floor until it is an island (parts: rising magma, sea floor, island)",
    "valley": "a river or glacier cuts down into the rock (parts: river, layers of rock, valley); ice (true for a glacier)",
}
EARTH_SHOWS = """    "terrain": the ground cut open while it changes. fields: kind (one of: """ + "; ".join(
    f"{k} = {v}" for k, v in TERRAIN.items()) + """), items: [{{"text"}}] naming those parts in that order, each only 1-3 words. Use it
      whenever the story tells how a landscape was made or what happens underground.
    "depth": sinking into the sea while the light goes. fields: items: 2-4 of {{"icon", "text" (who or what is there), "display"
      (the depth with its unit), "depth" (the depth in meters, a plain number)}}, from the surface down
"""
SHOWS = ("terrain", "depth", "evolve", "meter", "particles", "forces", "flow", "chain", "cycle", "versus", "section", "share", "history", "times", "clock", "ladder")
HOW_MANY = {"ladder": (2, 4), "chain": (2, 4), "cycle": (3, 4), "versus": (2, 2), "section": (2, 5), "history": (2, 4), "evolve": (3, 4), "terrain": (2, 4), "depth": (2, 4)}


# a number, in figures or words, or a part of a whole
SAID = re.compile(r"[0-9০-৯]|শূন্য|(?<!\w)(এক|দুই|দুটি|তিন|চার|পাঁচ|ছয়|ছয়|সাত|আট|নয়|দশ|বিশ|কুড়ি|ত্রিশ|চল্লিশ|পঞ্চাশ|ষাট|সত্তর|আশি|নব্বই)(?!\w)|শত|হাজার|লাখ|লক্ষ|কোটি|অর্ধেক|ভাগ|শতাংশ|"
                  r"\b(zero|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|(twen|thir|for|fif|six|seven|eigh|nine)ty|hundreds?|thousands?|millions?|billions?|trillions?|"
                  r"half|third|quarter|percent|double|twice)\b", re.I)


def _tidy_explain(s: dict) -> bool:
    """Keep what the drawing can use; False if it cannot be drawn from this."""
    def words(v, most=34):
        v = re.sub(r"\s+", " ", str(v or "")).strip()
        return v if len(v) <= most else v[:most + 1].rsplit(" ", 1)[0][:most]  # never half a word

    def part(x):  # {"icon" or "body", "text", "display"}
        x = x if isinstance(x, dict) else {"text": x}
        out = {k: words(x.get(k), n) for k, n in (("text", 40), ("display", 24)) if words(x.get(k))}
        if x.get("body") in bodies() and (config.TOPIC == "space" or x["body"] in EARTH_BODIES):
            out["body"] = x["body"]
        icon = re.sub(r"[\x00-\x7f\s\u0980-\u09ff]", "", str(x.get("icon") or ""))
        if icon and len(icon) <= 7:
            out["icon"] = icon
            out.pop("body", None)  # the little picture says more than the world again
        return out

    def distinct(parts):  # the same world beside every line says nothing: numbers instead
        same = [x["body"] for x in parts if x.get("body")]
        for x in parts:
            if x.get("body") and same.count(x["body"]) > 1:
                x.pop("body")

    show = s.get("show")
    if show not in SHOWS or show in ("terrain", "depth") and config.TOPIC != "earth" or show == "terrain" and s.get("kind") not in TERRAIN:
        return False
    for key in ("label", "ref_label", "from_label", "to_label", "in_label", "out_label"):
        if key in s:
            s[key] = words(s[key])
            if not s[key]:
                s.pop(key)
    for key in ("display", "ref_display"):
        if key in s:
            s[key] = words(s[key], 24)
    s.pop("mark", None)
    if show in HOW_MANY:
        lo, hi = HOW_MANY[show]
        s["items_in"] = [x for x in s["items"] if isinstance(x, dict) and (x.get("text") or x.get("display"))] if isinstance(s.get("items"), list) else []
        items = [part(x) for x in (s.get("items") if isinstance(s.get("items"), list) else [])]
        s["items"] = [x for x in items if x.get("text") or x.get("display")][:hi]
        if show == "depth":
            for x, y in zip(s["items"], s["items_in"]):
                x["depth"] = max(0.0, _num(y.get("depth"), -1.0))
            s["items"] = sorted((x for x in s["items"] if x.get("display")), key=lambda x: x["depth"])
        if show == "ladder":  # without true sizes, or with one a million times the other, there is nothing to see
            for x, y in zip(s["items"], s["items_in"]):
                x["value"] = _num(y.get("value"))
            order = [x["value"] for x in s["items"]]
            s.pop("items_in", None)
            if not all(x.get("body") or x.get("icon") for x in s["items"]) or min(order or [0]) <= 0 or order != sorted(order) or max(order) == min(order):
                return False
        s.pop("items_in", None)
        if show == "evolve" and not all(x.get("body") or x.get("icon") for x in s["items"]):
            return False
        if show not in ("evolve", "ladder"):
            distinct(s["items"])
        if show == "versus" and len({x.get("display") for x in s["items"]}) < 2:  # equal numbers compare nothing
            for x in s["items"]:
                x.pop("display", None)
        return len(s["items"]) >= lo
    if show in ("meter", "share") and s.get("say") and not SAID.search(s["say"]):
        return False  # a figure on the screen that nobody has said is a figure somebody made up
    if show == "meter":
        s["value"] = _num(s.get("value"), float("nan"))
        ref = _num(s.get("ref_value"), float("nan"))
        if s["value"] != s["value"] or not s.get("display") or not re.search(r"[0-9০-৯]", s["display"]):
            return False
        if ref != ref or not s.get("ref_display") or not s.get("ref_label") or ref == s["value"]:
            for key in ("ref_value", "ref_display", "ref_label"):
                s.pop(key, None)
        else:
            s["ref_value"] = ref
        if s.get("what") != "temperature" and (s["value"] <= 0 or s.get("ref_value", 1) < 0):
            return False
        return "ref_value" in s or s.get("what") == "temperature"
    if show == "share":
        s["value"] = _num(s.get("value"))
        s["display"] = s.get("display") or f"{s['value']:g}%"
        return 1 <= s["value"] <= 99
    if show == "times":
        thing = part(s)
        for key in ("body", "icon"):
            s.pop(key, None)
        s.update({k: thing[k] for k in ("body", "icon") if k in thing})
        s["value"] = _num(s.get("value"))
        return 2 <= s["value"] <= 1000 and bool(s.get("display")) and bool(s.get("body") or s.get("icon"))
    if show == "clock":
        s.pop("value", None)
        return bool(s.get("display") and s.get("label") and re.search(r"[0-9০-৯]", s["display"]))
    if show == "particles":
        states = ("gas", "liquid", "solid")
        s["from"] = s.get("from") if s.get("from") in states else "gas"
        s["to"] = s.get("to") if s.get("to") in states else s["from"]
        return s["from"] != s["to"] or bool(s.get("squeeze") or s.get("hot"))
    if show == "forces":
        thing = part(s)
        if config.TOPIC == "earth" and thing.get("body") == "earth" and not re.search(r"পৃথিবী|গ্রহ|\b(earth|planet|globe)\b", str(s.get("say", "")).lower()):
            thing.pop("body")  # the globe again, where the words are about a rock, a wave or an animal
            thing["icon"] = "🪨"
        for key in ("body", "icon"):
            s.pop(key, None)
        s.update({k: thing[k] for k in ("body", "icon") if k in thing})
        if s.get("wins") not in ("in", "out"):
            s.pop("wins", None)
        return bool((s.get("body") or s.get("icon")) and (s.get("in_label") or s.get("out_label")))
    s["from"], s["to"] = part(s.get("from")), part(s.get("to"))  # flow
    distinct([s["from"], s["to"]])
    return all(x.get("body") or x.get("icon") for x in (s["from"], s["to"]))


def _num(v, default=0.0) -> float:
    try:
        return float(str(v).replace(",", "").strip())
    except ValueError:
        return default


SHIP = re.compile(r"voyager|pioneer|new horizons|spacecraft|probe|satellite|telescope|rocket|rover|astronaut|hubble|webb|cassini|juno|"
                  r"মহাকাশযান|ভয়েজার|ভয়েজার|প্রোব|স্যাটেলাইট|উপগ্রহযান|টেলিস্কোপ|রকেট|রোভার|নভোচারী", re.I)


def _tidy_shot(s: dict) -> None:
    """Keep only what the 3D shots and the signs over them can use."""
    for key in ("label", "small_label", "big_label", "from_label", "to_label"):  # a world must never carry the name of a spacecraft
        if SHIP.search(str(s.get(key) or "")):
            s.pop(key)
    if s.get("mark") not in MARKS or s.get("type") == "footage" and s["mark"] in ("arrow", "target"):  # nobody knows where in the picture the thing is
        s.pop("mark", None)
    if s.get("value") is not None:
        s["value"] = str(s["value"]).strip()[:22]
        if not re.search(r"[0-9০-৯]", s["value"]) or "^" in s["value"]:
            s.pop("value")
    if s.get("label"):
        s["label"] = str(s["label"]).strip()[:34]
    if s["type"] != "shot":
        return
    if s["shot"] == "globe":
        lat, lon = _num(s.get("lat"), 999), _num(s.get("lon"), 999)
        if abs(lat) <= 90 and abs(lon) <= 180:
            s["lat"], s["lon"] = lat, lon
        else:
            s.pop("lat", None), s.pop("lon", None)
        path = [[_num(x[0], 999), _num(x[1], 999)] for x in (s.pop("path", None) or []) if isinstance(x, (list, tuple)) and len(x) == 2]
        path = [x for x in path if abs(x[0]) <= 90 and abs(x[1]) <= 180][:8]
        wide = max((abs(a[1] - b[1]) for a in path for b in path), default=0)
        if len(path) >= 2 and wide < 120:
            s["path"], s["lat"], s["lon"] = path, sum(x[0] for x in path) / len(path), sum(x[1] for x in path) / len(path)
            s["span"] = round(max(wide, *(abs(a[0] - b[0]) for a in path for b in path)) / 57, 2)
    if s["shot"] == "planet":
        s.setdefault("body", default_body())
        s["shot"] = {"black_hole": "black_hole", "galaxy": "galaxy", "nebula": "nebula", "universe": "universe"}.get(s["body"], "planet")
    cloudy = [s.get(k) for k in ("small", "big") if s.get(k) in ("black_hole", "galaxy", "nebula", "universe")]
    if s["shot"] == "compare" and cloudy:  # can't be drawn as a ball beside another ball
        for k in ("small", "big", "small_label", "big_label", "ratio"):
            s.pop(k, None)
        s.update(shot=cloudy[0], body=cloudy[0])
    if s["shot"] == "gravity" and s.get("orbiter") in ("sun", "red_star", "blue_star", "white_dwarf") and s.get("body") not in ("black_hole", "neutron_star"):
        s["orbiter"] = "asteroid"  # a star doesn't circle a planet
    if s["shot"] == "explosion" and s.get("body") in PLANETS or s["shot"] == "magnetic" and s.get("body") in (
            "venus", "mars", "moon", "pluto", "asteroid", "comet", "io", "europa", "callisto", "titan", "enceladus", "triton"):
        s["shot"] = "planet"  # planets don't blow up like stars, and these have no such field
    if s["shot"] == "system" and s.get("body") == "exoplanet":  # that one is not in our solar system
        s.pop("body")
        s.update(shot="orbit", center="red_star", orbiter="exoplanet")
    if s["shot"] == "compare":
        s["ratio"] = max(1.05, min(1000.0, _num(s.get("ratio"), 3.0)))
        wrong = r"[0-9০-৯]|field|energy|mass|power|light|year|quake|speed|temp"
        if any(re.search(wrong, str(s.get(k, "")), re.I) for k in ("small_label", "big_label")):
            big = s.get("big") if s.get("big") in bodies() else default_body()  # not a comparison of sizes
            for k in ("small", "big", "small_label", "big_label", "ratio"):
                s.pop(k, None)
            s.update(shot={"black_hole": "black_hole", "galaxy": "galaxy", "nebula": "nebula"}.get(big, "planet"), body=big)
    if s["shot"] == "layers" and s.get("body", default_body()) == "earth" and s.get("labels"):
        real = r"crust|mantle|core|ভূত্বক|ম্যান্টল|মণ্ডল|কেন্দ্র|কোর"
        if not all(re.search(real, str(x), re.I) for x in s["labels"]):
            s.update(shot="globe" if config.TOPIC == "earth" else "planet", body="earth")
            s.pop("labels")
    if s.get("labels") is not None:
        s["labels"] = [str(x).strip()[:24] for x in s["labels"] if str(x).strip()][:3] if isinstance(s["labels"], list) else []


VIEWS = ("wide", "close", "follow", "reveal", "top")


def _validate_scenes(data: dict) -> dict:
    scenes = data.get("scenes") if isinstance(data, dict) else None
    if not isinstance(scenes, list) or len(scenes) < 3:
        raise WriterError("storyboard has too few scenes")
    # what the story is about: stands in wherever a scene names nothing that can be drawn
    main = data["thumbnail"].get("body") if isinstance(data.get("thumbnail"), dict) else None
    main = main if main in bodies() and main != "rocket" else default_body()
    clean = []
    for s in scenes[:60]:
        if not isinstance(s, dict) or not str(s.get("say", "")).strip():
            continue
        s = {k: v for k, v in s.items() if v not in (None, "")}
        if s.get("type") in SHOTS[config.TOPIC] and s["type"] not in SCENE_TYPES:  # the shot's name as the type
            s["shot"], s["type"] = s["type"], "shot"
        if s.get("type") not in SCENE_TYPES:
            s["type"] = "body"
        if config.TOPIC == "space" and s.get("shot") not in SHOTS["space"] and s.get("shot") in bodies():  # a body's name as the shot
            s.update(type="shot", body=s["shot"], shot="planet")
        if s["type"] == "shot" and s.get("shot") not in SHOTS[config.TOPIC]:
            s["type"] = "footage" if s.get("query") else "body"
        if s["type"] in ("shot", "footage", "body"):
            _tidy_shot(s)
        if isinstance(s.get("on"), str):
            s["on"] = [s["on"]]
        if not isinstance(s.get("on"), list):
            s.pop("on", None)
        if s["type"] == "explain":
            if _tidy_explain(s):
                clean.append(s)
                continue
            s = {"type": "footage" if s.get("query") else "body", "say": s["say"], "query": s.get("query", ""),
                 "body": s.get("body") if s.get("body") in bodies() else main}
        if config.TOPIC == "earth" and s["type"] in ("travel", "orbit", "explosion", "zoom", "distance", "compare"):
            s["type"] = "footage" if s.get("query") else "body"  # space animations don't fit an Earth story
        for key in ("body", "from", "to", "small", "big", "center", "orbiter", "remnant", "victim"):
            if key in s and s[key] not in bodies():
                s[key] = main
        if s["type"] == "body":
            s.setdefault("body", main)
        if s["type"] == "number":
            s["value"] = _num(s.get("value"))
            if s["value"] <= 0 or s["value"] >= 10_000_000:
                s["type"] = "body"
                s.setdefault("body", main)
        if s["type"] == "compare":
            s["ratio"] = max(1.0, min(1000.0, _num(s.get("ratio"), 2.0)))
        if s["type"] == "bars":
            items = [i for i in s.get("items") or [] if isinstance(i, dict)]
            for i in items:
                i["value"] = _num(i.get("value"))
            items = [i for i in items if i["value"] > 0]
            if len(items) < 2 or max(i["value"] for i in items) < 1.2 * min(i["value"] for i in items) \
                    or max(i["value"] for i in items) > 500 * min(i["value"] for i in items):
                s["type"] = "body"
                s.setdefault("body", main)
            s["items"] = items[:4]
        if s["type"] == "zoom":
            items = [i for i in s.get("items") or [] if isinstance(i, dict)]
            for i in items:
                if i.get("body") not in bodies():
                    i["body"] = main
            if len(items) < 2:
                s["type"] = "body"
                s.setdefault("body", items[0]["body"] if items else main)
            s["items"] = items[:4]
        if s["type"] == "footage":
            s["query"] = re.sub(r"[^A-Za-z0-9 \-]", "", str(s.get("query", ""))).strip()[:40]
            for key, known in (("view", VIEWS), ("pace", ("slow", "fast"))):
                if s.get(key) not in known:
                    s.pop(key, None)
            s["other"] = re.sub(r"[^A-Za-z0-9 \-]", "", str(s.get("other", ""))).strip()[:40]
            s.setdefault("body", main)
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
                    x["body"] = main
            s["steps"] = steps[:3]
            if len(steps) < 2:
                s["type"] = "body"
                s.setdefault("body", main)
        if s["type"] == "timeline":
            items = [x for x in s.get("items") or [] if isinstance(x, dict) and (x.get("when") or x.get("text"))]
            s["items"] = items[:4]
            if len(items) < 2:
                s["type"] = "body"
                s.setdefault("body", main)
        if s["type"] == "list":
            s["items"] = [str(i) for i in s.get("items") or [] if str(i).strip()][:3]
            if not s["items"]:
                s["type"] = "body"
                s.setdefault("body", main)
        clean.append(s)
    if len(clean) < 3:
        raise WriterError("storyboard has too few usable scenes")
    thumb = data.get("thumbnail") if isinstance(data.get("thumbnail"), dict) else {}
    _right_letters([str(s.get(k, "")) for s in clean for k in ("label", "value", "small_label", "big_label", "labels", "display", "ref_display",
                                                                    "ref_label", "from_label", "to_label", "in_label", "out_label")]
                   + [str(x.get(k, "")) for s in clean for x in [*(s.get("items") or []), s.get("from"), s.get("to")] if isinstance(x, dict)
                      for k in ("text", "display", "label", "when")]
                   + [thumb.get("text"), thumb.get("badge")])
    hook = clean[0]
    second = data.get("thumbnail2") if isinstance(data.get("thumbnail2"), dict) else {}
    try:
        _right_letters([second.get("text"), second.get("badge")])
    except WriterError:
        second = {}
    if second:
        second = _poster(second, second.get("body") if second.get("body") in bodies() else main)
        # never the same thing on both: the other main thing of the story instead
        used = [s[k] for s in clean for k in ("body", "center", "big", "to", "victim") if s.get(k) in bodies()]
        first = thumb.get("body")
        if config.TOPIC == "space" and second["body"] == first and second.get("scene", {}).get("shot") == _poster(thumb, main).get("scene", {}).get("shot"):
            second.pop("scene", None)
            second["body"] = max((b for b in dict.fromkeys(used) if b != first), key=used.count, default=first)
    thumb = _poster(dict(thumb, text=thumb.get("text") or hook.get("text") or hook.get("heading")),
                    thumb.get("body") if thumb.get("body") in bodies() else hook.get("body", main))
    from .music import MOODS

    mood, place = str(data.get("mood", "")).strip().lower(), str(data.get("setting", "")).strip().lower()
    return {"scenes": clean, "thumbnail": thumb, "thumbnail2": second if second.get("text") else None, "mood": mood if mood in MOODS else "wonder",
            "setting": place if place in SETTINGS else ("sky" if config.TOPIC == "earth" else "space")}


POSTER_SHOTS = ("planet", "black_hole", "explosion", "impact", "collision", "magnetic", "compare", "orbit", "galaxy", "layers")


def _poster(t: dict, body: str) -> dict:
    """One thumbnail as the drawing needs it."""
    text = str(t.get("text") or "").strip()[:40]
    badge = str(t.get("badge") or "").strip()[:26]
    if len(re.findall(r"[^\W\d_]", badge)) < 2 and not re.search(r"[%°$৳]", badge):
        badge = ""  # a bare "3x" or "10M" tells nobody anything
    badge = re.sub(r"(?<![\d,.])\d{5,}(?![\d,.])", lambda m: f"{int(m.group()):,}", badge) if config.LANG == "en" else badge
    out = {"text": text, "badge": badge, "body": body}
    strong = str(t.get("strong") or "").strip()
    if strong and strong in text:
        out["strong"] = strong
    picture = re.sub(r"[^A-Za-z0-9 \-]", "", str(t.get("picture") or "")).strip()[:50]
    if picture:
        out["picture"] = picture
    scene = t.get("scene")
    if config.TOPIC == "space" and isinstance(scene, dict) and scene.get("shot") in POSTER_SHOTS:
        scene = {k: v for k, v in dict(scene, type="shot").items() if v not in (None, "")}
        if any(scene[k] not in bodies() for k in ("body", "center", "orbiter", "small", "big", "victim", "remnant") if k in scene):
            return out
        _tidy_shot(scene)
        if scene.get("shot") in POSTER_SHOTS:
            out["scene"] = {k: v for k, v in scene.items() if k in ("shot", "body", "center", "orbiter", "small", "big", "ratio", "victim", "remnant", "place")}
            if scene.get("body"):
                out["body"] = scene["body"]
    return out


def thumbnails(script: dict) -> dict:
    """Only the two thumbnails for a finished script (a small job, to try things out)."""
    space = config.TOPIC == "space"
    prompt = (f"A YouTube Short.\nTitle: {script['title']}\nNarration:\n{script['script']}\n\nObjects that can be drawn: {', '.join(bodies())}\n\n"
              + THUMB_RULES.format(thumb_scene=THUMB_SCENE if space else "", **_words())
              + '\nReturn ONLY JSON: {"thumbnail": {"text": "...", "strong": "...", "badge": "...", "picture": "..."'
              + (', "body": "...", "scene": {...}' if space else "") + '}, "thumbnail2": {the same fields}}')
    body = default_body()
    return _ask_gemini(prompt, lambda d: {k: _poster(d[k], d[k].get("body") if d[k].get("body") in bodies() else body) for k in ("thumbnail", "thumbnail2")},
                       "thumbnails", light=True)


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
