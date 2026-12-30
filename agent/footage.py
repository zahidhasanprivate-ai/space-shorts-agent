"""Real space footage, cut into short clips for the animated video.

Sources: NASA (public domain) and Wikimedia Commons (free videos from NASA, ESA, ESO and others;
the ones that need credit are listed in the video's description). No piece of any one source
video is longer than MAX_PIECE seconds: a long scene is made of several different videos.

Only real imagery, no artist's animations (they look like cartoons). Sources, in order:
1. Real video from the NASA Image and Video Library (images.nasa.gov): time-lapses, views from
   space, launches, telescope and spacecraft movies.
2. Real photographs from the same library (Hubble, Webb, spacecraft), moved slowly on screen.
3. Data visualizations from NASA's Scientific Visualization Studio made from real observations
   (SDO, Hubble, satellites).
Interviews, talks, illustrations, artist's concepts and simulations are skipped. Only the seconds that are needed are read
(ffmpeg asks the server for byte ranges), so a 100 MB source costs a few MB.
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from pathlib import Path

import requests

from . import config, seen
from .video import run

SVS = "https://svs.gsfc.nasa.gov/api"
NASA = "https://images-api.nasa.gov/search"
BAD_WORDS = re.compile(
    r"interview|profile|live|talk|briefing|press|conference|webinar|lecture|panel|q&a|"
    r"podcast|town hall|update|science live|faces|meet |sound|audio|music|caption|subtitle|"
    r"b-?roll|broll|team|engineer|scientist|instrument|hardware|assembly|install|clean ?room|"
    r"composition explorer|\bNICER\b|mirror|testing|technician|spacecraft$|mock-?up|expert|we asked|"
    r"\basks?\b|explain|explainer|what is|how do|why do|ask an|tutorial|lesson|episode|trailer|"
    r"documentary|news|report|vlog|reaction|selfie|people|crowd|audience",
    re.I,
)
FAKE = re.compile(r"illustrat|artist|concept|animat|simulat|render|cgi|model|diagram|graphic|chart|"
                  r"infographic|map\b|mapping|false[- ]colou?r|spectr|occultation|radar|plot\b|poster|logo|patch|"
                  r"art\b|depiction|imagined|what if", re.I)
REAL_VIS = re.compile(r"\bSDO\b|hubble|webb|observ|imag|time-?lapse|satellite|from space|captured|"
                      r"sees|spots|views|juno|cassini|voyager|new horizons|perseverance|curiosity", re.I)
GOOD_NASA = re.compile(r"launch|liftoff|flyover|fly-over|flyby|time-?lapse|hubble|webb|rover|sunrise|"
                       r"sunset|from space|view of|views|space station|\bISS\b|SDO|eclipse|aurora|"
                       r"captures|sees|footage|movie|landing|zoom|pan\b|tour|close-?up|surface|nebula|"
                       r"galaxy|aurora|storm|flare|eruption|journey|orbit|moon|mars|jupiter|saturn|earth|"
                       r"volcano|lava|ocean|sea\b|wave|glacier|ice|iceberg|hurricane|tornado|lightning|desert|"
                       r"dune|cave|forest|river|waterfall|reef|coral|whale|wildlife|aerial|drone|canyon|geyser", re.I)
TIMEOUT = (10, 30)
# the middle of the picture (a little wider than the tall screen, for camera moves), as sharp as it gets
TALL = ("crop='min(iw,ih*0.66)':ih,scale=-2:'min(1920,ih*2.5)':flags=lanczos,unsharp=5:5:0.5:5:5:0,fps=30")
if config.WIDE:  # nearly the whole picture; an upright one stays whole too, the drawing puts it on its own blur
    TALL = "crop='min(iw,ih*1.95)':ih,scale=-2:'min(1140,ih*2.5)':flags=lanczos,unsharp=5:5:0.4:5:5:0,fps=30"
PACE = {"slow": 1.35, "fast": 0.62}  # how long a picture stays, by the feeling of the moment
MAX_PIECE = 9.5  # never more than this many seconds in a row from one source video
VIDEO_TURN, PHOTO_TURN = 5.5, 3.6  # about this long on screen, then the next picture
COMMONS = "https://commons.wikimedia.org/w/api.php"
WIKIPEDIA = "https://en.wikipedia.org/w/api.php"
UA = {"User-Agent": "OrbitTalesShortsBot/1.0 (https://github.com/zahidhasanprivate-ai/space-shorts-agent)"}
CREDITS: dict = {}  # url -> credit line, for sources that ask to be credited
CHOOSING = {"on": False}
COMMONS_TURN, COMMONS_SEEN, BUSY = threading.Lock(), {}, []
LICENCE: dict = {}  # address -> how it may be used
ABOUT: dict = {}  # url or NASA id -> what its page says it shows
PEXELS = "https://api.pexels.com/videos/search"
# Earth channels: NASA photos of people and spacecraft don't belong in a nature story
NOT_NATURE = re.compile(r"astronaut|crew|conduct|research|splashdown|spacecraft|launch|rocket|\bKSC\b|apollo|"
                        r"orion|capsule|shuttle|module|laborator|experiment|payload|hangar|facility", re.I)


# Earth channels: pictures of other worlds and telescopes are only right if the story asks for them
OFF_EARTH = re.compile(r"\b(mars|martian|moons?|lunar|europan?|enceladus|titan|callisto|ganymede|triton|pluto|"
                       r"mercury|venus|jupiter|jovian|saturn|uranus|neptune|asteroids?|comets?|phobos|deimos|vesta|"
                       r"ceres|nebulae?|galax\w+|stars?|stellar|black holes?|supernova\w*|herschel|spitzer|hubble|webb|"
                       r"chandra|cassini|voyager|galileo|magellan|curiosity|perseverance|hirise|themis|solar system|"
                       r"exoplanets?)\b", re.I)
# things about the subject rather than the subject itself
NOT_A_VIEW = re.compile(r"\b(coins?|stamps?|medals?|braille|signs?|signage|plaque|museum|statue|sculpture|book|page|"
                        r"painting|drawing|engraving|lithograph|sketch|scan|herbarium|specimens?|skull|fossil|portrait|"
                        r"camp|students?|school|workshop|ceremony|conference|hotel|restaurant|church|temple|flag|"
                        r"tombs?|do not|deck|entrance to|director|staff|residencia|lodge|rescue|equip\w*|bait|tour|ajanta|ellora|chait\w*|buddh\w*|"
                        r"monastery|rock-cut|carv\w*|consume|cover|screenshot|graph|plan|section|entrance fee|ticket|game)\b", re.I)


def _off_topic(text: str, query: str) -> bool:
    """On an Earth channel: another world, or a thing about the subject, that the query didn't ask for."""
    if config.TOPIC != "earth":
        return False
    return any(m.group(0).lower().rstrip("s") not in query.lower()
               for rule in (OFF_EARTH, NOT_A_VIEW) for m in rule.finditer(text))


# real accidents people died in: never used as scenery
TRAGEDY = re.compile(r"oceangate|titan (submersible|sub\b)|challenger|sts-?51-?l|sts-?107|columbia (disaster|accident)|"
                     r"disaster|crash|accident|victim|wreck|casualt|fatal", re.I)
LAUNCH = re.compile(r"launch|lift-?off|blast-?off|\bsts-?\d|roll-?out|countdown", re.I)
ABOUT_LAUNCH = re.compile(r"launch|lift-?off|rocket|shuttle|mission|booster", re.I)
# pictures out of scientific papers: several panels, letters and arrows drawn on them
FIGURE = re.compile(r"\bfig(ure|s|\.)?\s*\d|\b10\.\d{4}\b|\bplate \d", re.I)
# a show that only took place there: a concert in a cave is no picture of the cave
SHOW = re.compile(r"\b(concerts?|festival|folk|music\w*|orchestra|choir|flut\w+|violin\w*|fiddl\w+|guitar\w*|"
                  r"singers?|singing|dancers?|performance|performing|theat(re|er)|wedding|fashion|advert\w*|poster)\b", re.I)
# words that fit nearly any space or nature video, so matching only these means nothing
GENERIC = {"space", "deep", "view", "views", "from", "real", "footage", "video", "dark", "bright", "surface",
           "time-lapse", "timelapse", "close", "up", "aerial", "nature", "the", "of", "in"}


def _fits(title: str, text: str, query: str) -> bool:
    """Is this video or photo really about the query, and fit to be shown?"""
    if TRAGEDY.search(title + " " + text) or (LAUNCH.search(title) and not ABOUT_LAUNCH.search(query)):
        return False
    if SHOW.search(title + " " + text) and not SHOW.search(query):
        return False
    words = [w for w in query.lower().split() if len(w) > 2]
    core = [w for w in words if w not in GENERIC] or words
    t = (title + " " + text).lower()
    hits = sum(bool(re.search(r"\b" + re.escape(w.rstrip("s")), t)) for w in core)
    if CHOOSING["on"]:  # Gemini judges what really fits: give it more to choose from
        return hits >= 1
    return hits >= (len(core) if len(core) <= 2 else len(core) - 1)


def _score(title: str, query: str) -> int:
    words = [w for w in query.lower().split() if len(w) > 2]
    t = title.lower()
    return sum(w in t for w in words)


def _svs_movies(query: str) -> list:
    resp = requests.get(f"{SVS}/search/", params={"search": query, "limit": 100}, timeout=TIMEOUT)
    resp.raise_for_status()
    pages = [
        r for r in resp.json().get("results", [])
        if r.get("result_type") == "Visualization"
        and not BAD_WORDS.search(r.get("title", "")) and not FAKE.search(r.get("title", ""))
        and REAL_VIS.search(r.get("title", ""))
    ]
    pages.sort(key=lambda r: -_score(r["title"], query))
    urls = []
    for page in pages[:4]:
        try:
            d = requests.get(f"{SVS}/{page['id']}", timeout=TIMEOUT).json()
        except (requests.RequestException, ValueError):
            continue
        movies = []
        for group in d.get("media_groups") or []:
            for item in group.get("items") or []:
                inst = item.get("instance") or item
                url, name = inst.get("url") or "", (inst.get("filename") or "").lower()
                w, h = inst.get("width") or 0, inst.get("height") or 0
                if (inst.get("media_type") == "Movie" and url.endswith(".mp4") and h >= 700
                        and not BAD_WORDS.search(name) and "print" not in name):
                    # prefer vertical, then 1080p, then the smallest that is still sharp
                    movies.append((0 if (h > w) != config.WIDE else 1, abs(h - 1080), w * h, url.replace("http://", "https://")))
        if movies:
            urls.append(sorted(movies)[0][3])
    return urls


def _nasa_movies(query: str) -> list:
    resp = requests.get(NASA, params={"q": query, "media_type": "video"}, timeout=TIMEOUT)
    resp.raise_for_status()
    urls = []
    need = len([w for w in query.split() if len(w) > 2])
    need = need - 1 if need >= 3 else need
    for item in resp.json()["collection"]["items"]:
        title = item["data"][0].get("title", "")
        if seen.known(item["data"][0].get("nasa_id", ""), title + ". " + item["data"][0].get("description", "")):
            continue
        if _score(title, query) < need:
            continue
        # only clips that are pictures of space, not people talking about it
        if (BAD_WORDS.search(title) or FAKE.search(title) or _score(title, query) == 0
                or _off_topic(title + " " + item["data"][0].get("description", "")[:300], query)
                or TRAGEDY.search(title) or (LAUNCH.search(title) and not ABOUT_LAUNCH.search(query))
                or not GOOD_NASA.search(title)):
            continue
        try:
            files = requests.get(item["href"], timeout=TIMEOUT).json()
        except (requests.RequestException, ValueError):
            continue
        mp4 = [f for f in files if f.endswith(".mp4")]
        for size in ("~large.mp4", "~medium.mp4", "~orig.mp4"):
            pick = [f for f in mp4 if f.endswith(size)]
            if pick:
                urls.append(pick[0].replace("http://", "https://").replace(" ", "%20"))
                ABOUT[urls[-1]] = title + ". " + item["data"][0].get("description", "")[:160]
                break
        if len(urls) >= 5:
            break
    return urls


def _commons(params: dict, tries: tuple = (0,), host: str = COMMONS) -> dict | None:
    """One polite question to Wikimedia (one at a time, remembered), or None if it is too busy.
    tries: seconds to wait after each failed try."""
    params = {"action": "query", "format": "json", **params}
    key = host + json.dumps(params, sort_keys=True)
    with COMMONS_TURN:
        if key in COMMONS_SEEN:
            return COMMONS_SEEN[key]
        for wait in tries:
            resp = requests.get(host, params=params, headers=UA, timeout=TIMEOUT)
            if resp.status_code == 429:
                time.sleep(max(wait, 12))
                continue
            try:
                data = resp.json()
            except ValueError:
                data = {"error": "no JSON"}
            if "error" not in data:
                COMMONS_SEEN[key] = data.get("query") or {}
                return COMMONS_SEEN[key]
            time.sleep(wait)
    return None


FILE_INFO = {"prop": "imageinfo", "iiprop": "url|size|mime|extmetadata", "iiurlwidth": 1920,
             "iiextmetadatafilter": "LicenseShortName|Artist|ImageDescription|Categories"}


MACHINE_MADE = re.compile(r"\bAI[- ](generated|created|image|art)|generated (by|with|using) (an? )?(AI|artificial)|artificial intelligence|midjourney|"
                          r"dall[-·. ]?e\b|stable[- ]diffusion|chatgpt|gemini image|nano banana|\bgrok\b", re.I)


def _pages(answer: dict | None) -> list:
    """The files of an answer in their order, without pictures an image generator made up."""
    def told(p):
        meta = ((p.get("imageinfo") or p.get("videoinfo") or [{}])[0].get("extmetadata") or {})
        return " ".join([p.get("title", ""), *(str((meta.get(k) or {}).get("value", "")) for k in ("ImageDescription", "Categories", "Artist"))])

    return sorted((p for p in (answer or {}).get("pages", {}).values() if not MACHINE_MADE.search(told(p))), key=lambda p: p.get("index", 99))


def _categories(query: str) -> list | None:
    """Names of Commons categories about the query. Every file on Commons is sorted into categories, and
    reading one always works, while the search is refused as "too busy" half of the time. None: no answer."""
    words = query.split()
    names = []

    def add(name):
        name = name[:1].upper() + name[1:]
        for n in (name, name[:-1] if name.endswith("s") else name + "s"):
            if n and n not in names:
                names.append(n)

    add(query)
    # what Wikipedia calls it ("quaking aspen" is filed under "Populus tremuloides")
    found = _commons({"list": "search", "srsearch": query, "srlimit": 4}, (2, 0), WIKIPEDIA) or {}
    for n, hit in enumerate(found.get("search", [])):
        title = hit.get("title", "")
        if n == 0 or any(w.lower().rstrip("s") in title.lower() for w in words if len(w) > 3 and w.lower() not in GENERIC):
            add(title)
    if len(words) > 2:
        add(" ".join(words[-2:]))
        add(" ".join(words[:2]))
    names = names[:16]
    info = _commons({"titles": "|".join(f"Category:{n}" for n in names), "prop": "categoryinfo"}, (3, 6, 10, 0))
    if info is None:
        return None
    size = {p["title"][9:]: p.get("categoryinfo") or {} for p in info.get("pages", {}).values() if "title" in p}
    out = []
    for n in names:
        have = size.get(n) or {}
        if have.get("files"):
            out.append(n)
        if have.get("subcats") and have.get("files", 0) < 25 and len(out) < 4:  # a big subject: its largest parts
            parts = _commons({"generator": "categorymembers", "gcmtitle": f"Category:{n}", "gcmtype": "subcat",
                              "gcmlimit": 50, "prop": "categoryinfo"}, (3, 6, 10, 0))
            parts = sorted((parts or {}).get("pages", {}).values(), key=lambda p: -(p.get("categoryinfo") or {}).get("files", 0))
            out += [p["title"][9:] for p in parts[:3] if (p.get("categoryinfo") or {}).get("files")]
        if len(out) >= 4:
            break
    return list(dict.fromkeys(out))[:4]


def _ask_commons(query: str, search: str) -> list:
    """The files Wikimedia Commons has for a query, best first: from its search, or from its categories
    while the search is too busy. Each page says in "why" which category it came from."""
    found = _commons({"generator": "search", "gsrsearch": f"{query} {search}", "gsrnamespace": 6, "gsrlimit": 50, **FILE_INFO}, (3, 0))
    if found is not None:
        return _pages(found)
    names = _categories(query)
    out, answered = [], names == []  # no category of that name: nothing to wait for
    for name in names or []:
        files = _commons({"generator": "categorymembers", "gcmtitle": f"Category:{name}", "gcmtype": "file", "gcmlimit": 50,
                          **FILE_INFO}, (3, 6, 10, 0))
        answered = answered or files is not None
        out += [dict(p, why=name) for p in _pages(files)]
    if not answered:
        print(f"  Commons is too busy for '{query[:60]}'", flush=True)
        BUSY.append(query)
    return list({p.get("title"): p for p in out}.values())


def _commons_movies(query: str) -> list:
    """Free real videos on Wikimedia Commons (no animations or simulations)."""
    pages = _ask_commons(query, "filetype:video")
    out = []
    for page in pages:
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        title = page.get("title", "")
        desc = re.sub(r"<[^>]+>", " ", (meta.get("ImageDescription") or {}).get("value", ""))[:600]
        licence = (meta.get("LicenseShortName") or {}).get("value", "")
        if (BAD_WORDS.search(title) or FAKE.search(title + " " + desc) or not _fits(title, f"{desc} {page.get('why', '')}", query)
                or _off_topic(title + " " + desc, query)
                or seen.known(info.get("url", ""), title[5:]) or not re.match("video|application/ogg", info.get("mime") or "video")
                or (info.get("height") or 0) < 480 or not 4 <= (info.get("duration") or 0) <= 480
                or not re.match(r"public domain|cc0|cc by \d", licence, re.I)):  # not share-alike, as for photos
            continue
        url = info.get("url", "").split("?", 1)[0]
        if not url:
            continue
        if "public domain" not in licence.lower() and "cc0" not in licence.lower():
            artist = re.sub(r"<[^>]+>|\s+", " ", (meta.get("Artist") or {}).get("value", "")).strip()[:80]
            CREDITS[url] = f"{artist or 'Wikimedia Commons'} ({licence}), {page.get('title', '')[5:][:70]}"
        ABOUT[url] = title[5:] + ". " + desc[:160]
        LICENCE[url] = licence
        out.append(url)
        if len(out) >= 5:
            break
    return out


def _pexels_movies(query: str) -> list:
    """Real nature footage from Pexels (free licence, no credit needed); only with PEXELS_API_KEY."""
    key = config.env("PEXELS_API_KEY")
    if not key:
        return []
    out = []
    for orientation in ("landscape", "portrait") if config.WIDE else ("portrait", "landscape"):
        resp = requests.get(PEXELS, headers={"Authorization": key}, timeout=TIMEOUT,
                            params={"query": query, "orientation": orientation, "per_page": 8, "size": "medium"})
        resp.raise_for_status()
        for v in resp.json().get("videos", []):
            if not 4 <= (v.get("duration") or 0) <= 120:
                continue
            files = [f for f in v.get("video_files") or [] if f.get("file_type") == "video/mp4"
                     and 700 <= min(f.get("width") or 0, f.get("height") or 0) <= 1440]
            if not files:
                continue
            best = min(files, key=lambda f: abs(min(f["width"], f["height"]) - 1080))
            url = best["link"]
            if seen.known(url):
                continue
            LICENCE[url] = "Pexels licence"
            CREDITS[url] = f"{(v.get('user') or {}).get('name') or 'Pexels'} (Pexels)"
            ABOUT[url] = (v.get("url") or "").rstrip("/").rsplit("/", 1)[-1].replace("-", " ")
            out.append(url)
        if len(out) >= 5:
            break
    return out[:6]


def _nasa_photos(query: str) -> list:
    """Real photographs (no illustrations) matching the query: [(nasa_id, title)]."""
    resp = requests.get(NASA, params={"q": query, "media_type": "image", "page_size": 100}, timeout=TIMEOUT)
    resp.raise_for_status()
    out = []
    for item in resp.json()["collection"]["items"]:
        d = item["data"][0]
        title = d.get("title", "")
        words = title + " " + " ".join(d.get("keywords") or []) + " " + (d.get("description") or "")[:300]
        if BAD_WORDS.search(title) or FAKE.search(words) or not _fits(title, words, query):
            continue
        if seen.known(d["nasa_id"], title + ". " + (d.get("description") or "")):
            continue
        # NHQ = NASA headquarters' event photos: people at ceremonies, unless it's a launch
        if d["nasa_id"].upper().startswith("NHQ") and not ABOUT_LAUNCH.search(query):
            continue
        if config.TOPIC == "earth" and (NOT_NATURE.search(title + " " + (d.get("description") or "")[:300])
                                        or _off_topic(words, query) or not _score(title, query)):
            continue
        ABOUT[d["nasa_id"]] = title + ". " + (d.get("description") or "")[:160]
        out.append((d["nasa_id"], title))
    # titles that name the query first
    out.sort(key=lambda x: -_score(x[1], query))
    return out[:6]


def _commons_photos(query: str) -> list:
    """Real photographs on Wikimedia Commons that may be used freely or with credit: [(url, title)].
    By far the best free source for animals, caves, seas and places on Earth."""
    out = []
    for page in _ask_commons(query, "filetype:bitmap haslicense:attribution|unrestricted"):
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        title = re.sub(r"\.\w+$", "", page.get("title", "")[5:]).replace("_", " ")
        desc = re.sub(r"<[^>]+>", " ", (meta.get("ImageDescription") or {}).get("value", ""))[:400]
        licence = (meta.get("LicenseShortName") or {}).get("value", "")
        if (info.get("mime") != "image/jpeg" or min(info.get("width") or 0, info.get("height") or 0) < 1000
                or not re.match(r"public domain|cc0|cc by \d", licence, re.I)  # not share-alike
                or BAD_WORDS.search(title) or FAKE.search(title + " " + desc) or TRAGEDY.search(title)
                or FIGURE.search(title + " " + desc) or (config.TOPIC == "earth" and not config.WIDE and NOT_NATURE.search(title))
                or _off_topic(title + " " + desc, query) or seen.known(info.get("url", ""), title)
                or not _fits(title, f"{desc} {page.get('why', '')}", query)):
            continue
        url = info.get("thumburl") or info.get("url", "")
        if licence.lower().startswith("cc by"):
            artist = re.sub(r"<[^>]+>|\s+", " ", (meta.get("Artist") or {}).get("value", "")).strip()[:40]
            CREDITS[url] = f"{artist or 'Wikimedia Commons'} ({licence}), {title[:45]}"
        ABOUT[url] = title + ". " + desc[:160]
        LICENCE[url] = licence
        out.append((url, title))
    out.sort(key=lambda x: -_score(x[1], query))
    kinds = {}  # one of each series ("Black Pit Spring 1", "... 2" look the same)
    for url, title in out:
        kinds.setdefault(re.sub(r"\(.*?\)|[\d_\-]+|photo", "", title).strip().lower()[:30], []).append((url, title))
    most = 3 if CHOOSING["on"] else 1  # Gemini looks at them itself
    return [x for n in range(most) for series in kinds.values() for x in series[n:n + 1]][:12 if CHOOSING["on"] else 6]


OPENVERSE = "https://api.openverse.org/v1/images/"
OPENVERSE_TURN = threading.Lock()


def _openverse_photos(query: str) -> list:
    """Photos from Flickr and museums that may be used freely or with credit: [(url, title)]. For what Commons
    and NASA have little of. It allows about 20 questions a minute, so one at a time."""
    with OPENVERSE_TURN:
        time.sleep(3)
        resp = requests.get(OPENVERSE, params={"q": query, "license": "cc0,by,pdm", "page_size": 20}, headers=UA, timeout=TIMEOUT)
    resp.raise_for_status()
    out = []
    for r in resp.json().get("results", []):
        title, url, licence = str(r.get("title") or ""), r.get("url") or "", str(r.get("license") or "")
        words = title + " " + " ".join(str(t.get("name", "")) for t in (r.get("tags") or [])[:25])
        if (r.get("source") == "wikimedia" or licence not in ("cc0", "by", "pdm") or not url.startswith("https://")
                or min(r.get("width") or 0, r.get("height") or 0) < 660 or max(r.get("width") or 0, r.get("height") or 0) < 1000
                or MACHINE_MADE.search(words) or BAD_WORDS.search(title) or FAKE.search(words) or FIGURE.search(title)
                or (config.TOPIC == "earth" and not config.WIDE and NOT_NATURE.search(title)) or _off_topic(words, query)
                or seen.known(url, title) or not _fits(title, words, query)):
            continue
        named = f"CC BY {r.get('license_version') or ''}".strip()
        if licence == "by":
            CREDITS[url] = f"{str(r.get('creator') or 'unknown')[:40]} ({named}), {title[:45]}, {str(r.get('source') or 'Openverse').capitalize()}"
        ABOUT[url] = title + ". " + words[len(title):][:120]
        LICENCE[url] = named if licence == "by" else "CC0" if licence == "cc0" else "Public domain"
        out.append((url, title))
    out.sort(key=lambda x: -_score(x[1], query))
    return out[:8]


def _creature_photos(query: str) -> list:
    """Photos of the very animal or plant, named by people who know it (iNaturalist): [(url, title)]."""
    from . import poster

    out = []
    for url, credit in poster._creature(query) if config.TOPIC == "earth" else []:
        if seen.known(url):
            continue
        if credit:
            CREDITS[url] = credit
        ABOUT[url], LICENCE[url] = f"{query}, a real one photographed in the wild (iNaturalist)", "CC BY 4.0" if credit else "CC0"
        out.append((url, query))
    return out


def _commons_photo(query: str, dest: Path, used: set) -> Path | None:
    from io import BytesIO

    from PIL import Image

    best = None
    for url, title in _commons_photos(query):
        if url in used:
            continue
        try:
            resp = requests.get(url, headers=UA, timeout=TIMEOUT)
            resp.raise_for_status()
            img = Image.open(BytesIO(resp.content)).convert("RGB")
        except (requests.RequestException, OSError):
            continue
        look = _looks(img)
        if look is not None and (best is None or look > best[0]):
            best = (look, url, title, img)
    if best is None:
        return None
    _, url, title, img = best
    img.save(dest, "JPEG", quality=90)
    used.add(url)
    USED_URLS.append(url)
    print(f"  photo for '{query}': Commons ({title[:80]})", flush=True)
    return dest


def _looks(img) -> float | None:
    """How good a picture is to fill the screen: colourful, contrasty, not mostly black or flat.
    None if it is not usable (a raw grey strip, an empty sky, a black frame)."""
    from PIL import ImageStat

    small = img.convert("RGB").resize((96, 96))
    lum = small.convert("L")
    dark = sum(1 for v in lum.getdata() if v < 14) / (96 * 96)
    contrast = ImageStat.Stat(lum).stddev[0]
    colour = ImageStat.Stat(small.convert("HSV").getchannel("S")).mean[0]
    if dark > 0.55 or contrast < 18 or ImageStat.Stat(lum).mean[0] < 18:
        return None
    return min(colour, 90) * 0.6 + contrast - dark * 40


def _glows(img) -> bool:
    """A night scene worth showing: something bright and colourful in the dark (flames, lava, aurora)."""
    small = img.convert("RGB").resize((96, 96)).convert("HSV")
    lit = sum(1 for _, s, v in small.getdata() if v > 80 and s > 60) / (96 * 96)
    return lit >= 0.04


def photo(query: str, dest: Path, used: set) -> Path | None:
    """A real photo for the query, saved as one big JPEG, or None. NASA's library; on the Earth
    channels Wikimedia Commons first."""
    from PIL import Image

    if config.TOPIC == "earth":
        try:
            found = _commons_photo(query, dest, used)
        except (requests.RequestException, ValueError, KeyError) as e:
            print(f"  Commons photo search '{query}' failed: {e}", flush=True)
            found = None
        if found:
            return found

    from .imagery import _download

    ranked = []
    for nasa_id, title in _nasa_photos(query):
        if nasa_id in used:
            continue
        small = _download(nasa_id, ("~thumb.jpg", "~small.jpg", "~medium.jpg"))
        if small is None:
            continue
        look = _looks(small)
        if look is not None:
            ranked.append((look, nasa_id, title))
    for look, nasa_id, title in sorted(ranked, reverse=True)[:2]:
        img = _download(nasa_id)
        if not img or min(img.size) < 600:
            continue
        img.thumbnail((2200, 2200), Image.LANCZOS)
        img.save(dest, "JPEG", quality=90)
        used.add(nasa_id)
        USED_URLS.append(nasa_id)
        print(f"  photo for '{query}': NASA {nasa_id} ({title[:60]})", flush=True)
        return dest
    return None


def _length(url: str) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-user_agent", UA["User-Agent"], "-show_entries", "format=duration",
         "-of", "csv=p=0", url],
        capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL,
    )
    try:
        return float(proc.stdout.strip())
    except ValueError:
        return 0.0


def _brightness(path: Path) -> float:
    """Average brightness (0-255) of a clip, to skip ones that are almost black."""
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path), "-vf", "fps=2,signalstats,metadata=print",
         "-f", "null", "-"], capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
    )
    values = [float(v) for v in re.findall(r"lavfi.signalstats.YAVG=([\d.]+)", proc.stderr)]
    return sum(values) / len(values) if values else 0.0


def _queries(query: str) -> list:
    words = query.split()
    return [query] + ([" ".join(words[:-1])] if len(words) > 1 else [])


def _photo_queries(query: str, others: list) -> list:
    """What to look for, best first. Space: the query, then without its last word.
    Earth: the thing itself is the last word ("blind cavefish" -> "cavefish", never "blind"), then
    the video's other subjects, so a gap is filled with something from the same story."""
    if config.TOPIC != "earth":
        return _queries(query)
    words = query.split()
    shorter = [" ".join(words[1:])] if len(words) > 1 and len(words[-1]) > 4 else []
    return list(dict.fromkeys([query] + shorter + [q for q in others if q != query]))


def _seek(url: str, start: float) -> list:
    """ffmpeg input arguments starting at `start`. WebM/Ogg files on Commons often have no seek
    index, so for them ffmpeg reads from the start and drops what comes before."""
    agent = ["-user_agent", UA["User-Agent"]]
    if re.search(r"\.(webm|ogv|ogg)$", url, re.I):
        return [*agent, "-i", url, "-ss", f"{start:.2f}"]
    return [*agent, "-ss", f"{start:.2f}", "-i", url]


def _cut(url: str, seconds: float, dest: Path, used: set, query: str) -> Path | None:
    total = _length(url)
    if total < 4 or total > 480:  # long ones are raw camera feeds: who knows what is on screen
        return None
    need = min(seconds + 0.3, MAX_PIECE)
    start = max(0.0, min(total * 0.3, total - need - 0.5))
    try:
        run(["ffmpeg", "-y", *_seek(url, start), "-t", f"{need:.2f}", "-an",
             "-vf", TALL, "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "17", str(dest)], timeout=180)
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        print(f"  could not cut footage from {url}: {str(e)[:200]}", flush=True)
        return None
    if dest.exists() and dest.stat().st_size > 50_000 and _video_looks(dest):
        used.add(url)
        print(f"  video for '{query}': {url}", flush=True)
        return dest
    print(f"  skipped video {url}: it doesn't show enough", flush=True)
    return None


def _video_looks(path: Path) -> bool:
    from PIL import Image

    frame = path.with_suffix(".check.jpg")
    try:
        for at in ("0.5", "3", "6"):  # every part must show something
            run(["ffmpeg", "-y", "-ss", at, "-i", str(path), "-frames:v", "1", str(frame)], timeout=60)
            if frame.exists() and _looks(Image.open(frame)) is None and not _glows(Image.open(frame)):
                return False
        return True
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return False


def clip(query: str, seconds: float, dest: Path, used: set) -> Path | None:
    """A silent clip of about `seconds` from footage that matches the query, or None."""
    words = query.split()
    candidates = []
    for q in [query] + ([" ".join(words[:-1])] if len(words) > 1 else []):
        for search in (_svs_movies,):
            try:
                candidates += [u for u in search(q) if u not in used and u not in candidates and not seen.known(u)]
            except (requests.RequestException, ValueError, KeyError) as e:
                print(f"  footage search '{q}' failed: {e}", flush=True)
        if candidates:
            break
    for url in candidates[:3]:
        total = _length(url)
        if total < 4:
            continue
        need = min(seconds + 0.3, MAX_PIECE)
        # skip title cards at the start: take a stretch from the middle
        start = max(0.0, min(total * 0.3, total - need - 0.5))
        try:
            run(["ffmpeg", "-y", *_seek(url, start), "-t", f"{need:.2f}", "-an",
                 "-vf", TALL, "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "17", str(dest)], timeout=180)
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            print(f"  could not cut footage from {url}: {str(e)[:200]}", flush=True)
            continue
        if dest.exists() and dest.stat().st_size > 50_000 and _brightness(dest) >= 18:
            used.add(url)
            USED_URLS.append(url)
            print(f"  footage for '{query}': {url}", flush=True)
            return dest
    print(f"  no footage found for '{query}'", flush=True)
    return None


def frames(clip_path: Path, out_dir: Path) -> list:
    """JPEG frames of a clip, 30 per second."""
    out_dir.mkdir(parents=True, exist_ok=True)
    run(["ffmpeg", "-y", "-i", str(clip_path), "-vf", "fps=30", "-q:v", "3",
         str(out_dir / "%05d.jpg")], timeout=180)
    return sorted(out_dir.glob("*.jpg"))


def _videos(query: str) -> list:
    """Candidate real videos for the query: NASA, then Wikimedia Commons (Earth channels: Pexels
    first, the biggest library of real nature footage)."""
    urls = []
    sources = (_pexels_movies, _commons_movies, _nasa_movies) if config.TOPIC == "earth" else (_nasa_movies, _commons_movies)
    for q in _queries(query)[:1]:  # the full query only: a video must be about it
        for search in sources:
            try:
                urls += [u for u in search(q) if u not in urls]
            except (requests.RequestException, ValueError, KeyError) as e:
                print(f"  video search '{q}' ({search.__name__}) failed: {e}", flush=True)
    return urls


def sources() -> dict:
    """{file: (what it is, how it may be used)} for the shot list."""
    return {r: (ABOUT.get(r, ""), LICENCE.get(r) or ("NASA, public domain" if "//" not in r or "nasa.gov" in r else "")) for r in USED_URLS}


def _closer(still: Path) -> Path | None:
    """The same photo from nearer: from the whole view to a detail. None if it is too small for that."""
    from PIL import Image

    near = still.with_name(still.stem + "_near.jpg")
    try:
        img = Image.open(still)
        w, h = img.size
        high = int(h * 0.6)
        if high < 560 or w < high * config.SHAPE:
            return None
        wide = min(w, int(high * config.SHAPE * 1.25))
        left, top = int((w - wide) / 2 + min((w - wide) / 2, h * 0.08)), int((h - high) * 0.42)
        img.crop((left, top, left + wide, top + high)).save(near, "JPEG", quality=92)
        return near
    except (OSError, TypeError, ValueError):
        return None


def _go_closer(frames: list) -> list:
    """A photo that stays longer than its turn is seen from nearer for the second half of its time."""
    out, i = [], 0
    while i < len(frames):
        j = i
        while j < len(frames) and frames[j] == frames[i]:
            j += 1
        near = _closer(frames[i]) if j - i > PHOTO_TURN * 30 * 1.25 else None
        half = (j - i) // 2
        out += [frames[i]] * (j - i - half) + [near or frames[i]] * half
        i = j
    return out


def used_credits() -> list:
    """Credit lines for the videos used in this build that ask to be credited."""
    return [CREDITS[u] for u in USED_URLS if u in CREDITS]


USED_URLS: list = []


def remember() -> None:
    """Note what this video shows, for the videos after it."""
    for ref in USED_URLS:
        seen.note(ref, ABOUT.get(ref, ""), LOOK_OF.get(ref))


def _chosen_photo(p: dict, dest: Path) -> Path | None:
    """A photo named in the scene itself: {"nasa": id} or {"url": ..., "credit": ...}."""
    from io import BytesIO

    from PIL import Image

    from .imagery import _download

    if p.get("nasa"):
        img = _download(p["nasa"], ("~orig.jpg", "~large.jpg", "~medium.jpg"))
    else:
        resp = requests.get(p["url"], headers=UA, timeout=(10, 60))
        resp.raise_for_status()
        img = Image.open(BytesIO(resp.content)).convert("RGB")
        if p.get("credit"):
            CREDITS[p["url"]] = p["credit"]
        USED_URLS.append(p["url"])
    if img is None:
        return None
    img.thumbnail((2200, 2200), Image.LANCZOS)
    img.save(dest, "JPEG", quality=90)
    print(f"  chosen photo: {p.get('nasa') or p['url']}", flush=True)
    return dest


CHOOSE_PROMPT = """You are the picture editor of a short documentary. For every scene below, choose the
footage that shows what is being said. You only see what each file's page says about it.

Story: {title}

Scenes:
{scenes}

Files (v = video, p = photo):
{files}

For every scene give the files that really show its subject, the best first, at most 6 (the picture changes every 3-4 seconds). Judge by what
would be SEEN, and by whether it belongs to this story: the thing itself, a place just like it, or a close relative of the animal. Video comes first: whenever a
video really shows the subject, name it before every photo; photos are for what no video shows. You may use files found for another scene. Never choose: drawings, cartoons, concept art, animations, documents, letters, book pages,
maps, coins, statues, museum objects, buildings or people that have nothing to do with the story, a person
when the narrator names another person, or a file that only shares a word with the scene ("kettle" for a
cave as hot as a kettle, a spaceship for "body", a university for a scientist). Where the words are only a comparison, choose the story's own subject. Where a scene has a label, the file must show exactly
the thing the label names. An empty list is better than a wrong picture.

Also give "any": up to 50 further files, the best first, that show the story's own subject (its place, its animals, the
very thing it is about or the same thing elsewhere), for scenes that end up without a picture.

Return ONLY JSON: {{"scenes": [{{"scene": 3, "files": ["v12", "p4"]}}], "any": ["p7"]}}"""

LOOK_PROMPT = """This sheet shows pictures chosen for a short documentary. The number of each picture stands in the grey
strip ABOVE it; the strip and its number are not part of the picture.

Story: {title}

For each picture: what its file's page says it is, the words written over it (label), if any, and what
the narrator says meanwhile:
{lines}

Look at every picture by itself. First say in a few words what it really shows (not what its file says).
Then "fit": 3 = it shows what the narrator says, 2 = it clearly shows the story's own subject or place, or one of
the same kind (any cave in a story about a cave, a piece of the mineral it is about), 1 = only loosely related (a similar landscape), 0 = a viewer would wonder what it has to do with this.
Be strict: a number on a display that differs from the number spoken, another person than the one named, a spaceship in a cave story
are 0. Then "problem", if it shows: a drawing, painting, cartoon or computer picture, a coin, a document or text, several pictures in one, letters, lines or arrows drawn on it, a statue, nudity, a building, an office, a
street or a person unrelated to the story (musicians, performers, tourists posing; somebody small beside the thing, showing its size, is fine), black bars, or next to nothing (too dark, too blurred).
A picture with a label must show exactly the thing the label names: a moon labelled "gold ring" is
"mislabelled". A picture of an animal must be of the animal spoken of or a close relative.

"problem" is one of: "drawing", "text" (coin, document, several panels, letters or arrows drawn on it; then give those letters in "words"), "statue", "nudity", "person",
"building", "bars", "dark", "mislabelled", or "" if there is none.

"anywhere": true if the picture could also stand in other parts of this story (it shows the story's subject or
place), false if it only makes sense with its own words (a hair under a microscope, dew on grass, an elephant in a story about a cave).

"same": the number of an earlier picture on this sheet that looks almost the same to a viewer (the same view, animal or thing in
the same way), otherwise 0.

Also "poster": the number of the one picture that would make the best poster of this story: at a glance it shows the
very thing the title is about, large and clear. 0 if none does.

Return ONLY JSON, with a row for every picture:
{{"pictures": [{{"picture": 1, "shows": "...", "fit": 3, "problem": "", "words": "", "anywhere": true, "same": 0}}], "poster": 1}}"""


# a page that says its file is several pictures side by side: on a tall screen only their edges would be seen
SEVERAL = re.compile(r"\b(two|three|four|five|six|pair of|set of|series of)\b[\w\s,-]{0,30}\b(images|views|pictures|looks|panels|photos|photographs)\b"
                     r"|\btwo looks\b|side[ -]by[ -]side|before[ -]and[ -]after|\bcollage\b|\bmontage\b|(?<!solar )\bpanels\b", re.I)


def _candidates(s: dict, each: int = 5) -> list:
    """Everything the free libraries have for a scene: [("v" or "p", url or NASA id)]."""
    out = []
    for q in dict.fromkeys(x for x in (s["query"], s.get("other")) if x):
        if len(out) >= 6 and any(kind == "v" for kind, _ in out):
            break
        videos = _videos(q)[:5]
        if len(out) >= 6:  # enough pictures, but a film of it would be better
            out += [("v", u) for u in videos]
            break
        photos = []
        for search in (_creature_photos, _commons_photos, _nasa_photos, _openverse_photos):
            if search is _openverse_photos and len(photos) >= 5:
                break
            try:
                photos += [ref for ref, _ in search(q)[:each]]
            except (requests.RequestException, ValueError, KeyError) as e:
                print(f"  photo search '{q}' ({search.__name__}) failed: {e}", flush=True)
        out += [("v", u) for u in videos] + [("p", u) for u in photos if not SEVERAL.search(ABOUT.get(u, ""))]
    return list(dict.fromkeys(out))


def films_first(files: list) -> list:
    """Real film of the subject before any photo of it; otherwise in the order they were chosen."""
    return sorted(files, key=lambda f: f[0] != "v")


def _choose(scenes: list, pools: dict, title: str, extra: list = ()) -> dict:
    """Gemini reads what each file shows and picks the ones that fit: {scene: [(kind, ref)]}."""
    from .writer import _ask_gemini

    files = list(dict.fromkeys(f for pool in (*pools.values(), extra) for f in pool))
    names = {f"{kind}{n}": (kind, ref) for n, (kind, ref) in enumerate(files, 1)}
    ids = {f: name for name, f in names.items()}

    def about(ref):
        return re.sub(r"\s+", " ", ABOUT.get(ref, "")).strip()[:170] or "?"

    def check(data):
        out = {}
        data = data if isinstance(data, dict) else {"scenes": data}
        for row in data["scenes"]:
            if int(row["scene"]) in pools:
                out[int(row["scene"])] = films_first([names[f] for f in row.get("files") or [] if f in names][:6])
        if not any(out.values()):
            raise ValueError("no files chosen")
        out["any"] = films_first([names[f] for f in data.get("any") or [] if f in names][:50])
        return out

    return _ask_gemini(CHOOSE_PROMPT.format(
        title=title,
        scenes="\n".join(f'{i}. looking for "{scenes[i]["query"]}" (found: {", ".join(ids[f] for f in pools[i]) or "nothing"}), '
                         + (f'label "{scenes[i]["label"]}", ' if scenes[i].get("label") else "")
                         + f'narrator: "{scenes[i].get("say", "")}"' for i in pools),
        files="\n".join(f"{name}: {about(ref)}" for name, (_, ref) in names.items())), check, "choice of footage", light=True)


HARD = ("drawing", "text", "statue", "nudity", "person", "building", "bars", "dark", "mislabelled")


PANELS = re.compile(r"\b(text|letter|label|caption|title|document|page|poster|map|chart|graph|diagram|coin|stamp|panel|collage|"
                    r"screenshot|logo|sign|arrow|annotat\w*|watermark|slide|figure|pattern)s?\b", re.I)


def _number(v) -> int:
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _reject(pieces: list, scenes: list, title: str, workdir: Path) -> dict:
    """Gemini looks at the pictures themselves; returns {position: fit} of those that don't belong (fit 1:
    loosely related, better than nothing). Marks the picture that suits the thumbnail best."""
    from io import BytesIO

    from PIL import Image, ImageDraw, ImageFont

    from .writer import _ask_gemini

    wide, tall, strip, cols = (480, 270, 52, 4) if config.WIDE else (270, 480, 52, 6)
    row = tall + strip
    sheet = Image.new("RGB", (wide * cols, row * ((len(pieces) - 1) // cols + 1)), "#d8d8d8")
    pen = ImageDraw.Draw(sheet)
    for n, piece in enumerate(pieces):
        img = Image.open(piece["frames"][len(piece["frames"]) // 2]).convert("RGB")
        w = min(img.width, int(img.height * config.SHAPE))  # the part that is seen
        img = img.crop(((img.width - w) // 2, 0, (img.width + w) // 2, img.height)).resize((wide - 6, tall - 6))
        x, y = n % cols * wide, n // cols * row
        sheet.paste(img, (x, y + strip))
        pen.text((x + 8, y + 2), str(n + 1), fill="black", font=ImageFont.load_default(size=42))
    data = BytesIO()
    sheet.save(data, "JPEG", quality=85)
    (workdir / "chosen.jpg").write_bytes(data.getvalue())
    lines = "\n".join(f'{n + 1}: file "{re.sub(chr(92) + "s+", " ", ABOUT.get(p["ref"], "?")).strip()[:140]}"; '
                      + (f'label "{scenes[p["scene"]]["label"]}"; ' if scenes[p["scene"]].get("label") else "")
                      + f'narrator "{scenes[p["scene"]].get("say", "")}"' for n, p in enumerate(pieces))

    def check(d):
        d = d if isinstance(d, dict) else {"pictures": d}
        rows = {int(x["picture"]) - 1: (int(x.get("fit", 0)), str(x.get("problem") or ""), str(x.get("shows", "")),
                                           x.get("anywhere", True) is not False, _number(x.get("same")) - 1, str(x.get("words") or ""))
                for x in d["pictures"]}
        if len([n for n in rows if 0 <= n < len(pieces)]) < len(pieces) * 0.8:
            raise ValueError("not every picture was looked at")
        return {"rows": rows, "poster": int(d.get("poster") or 0) - 1}

    seen = _ask_gemini(LOOK_PROMPT.format(title=title, lines=lines), check,
                      "check of the pictures", images=[data.getvalue()], light=True, sharp=True)
    bad = {}
    for n, (fit, problem, shows, anywhere, same, words) in sorted(seen["rows"].items()):
        if not 0 <= n < len(pieces):
            continue
        if problem == "text" and fit >= 2 and not re.search(r"[^\W\d]{2}", words) and not PANELS.search(shows):
            problem = ""  # no letters named and nothing of the kind described: a plain picture
        if 0 <= same < n and same not in bad and pieces[same]["scene"] != pieces[n]["scene"]:
            bad[n] = 0
            print(f"  '{scenes[pieces[n]['scene']]['query']}' looks like picture {same + 1}: {shows[:80]}", flush=True)
            continue
        pieces[n].update(fit=fit, anywhere=anywhere)
        if problem == "mislabelled":
            scenes[pieces[n]["scene"]].pop("label", None)  # whatever is shown there, the words go
        if fit >= 3 and problem == "person":
            problem = ""  # somebody for scale beside the very thing that is spoken of
        if config.WIDE and fit >= 2 and problem in ("person", "building"):
            problem = ""  # the long videos are about countries and places people live in too
        if config.TOPIC == "space" and fit >= 2 and problem == "person":
            problem = ""  # engineers beside the very spacecraft: that is how it was filmed
        if config.TOPIC == "space" and fit >= 2 and problem == "drawing":
            problem = ""  # the space agencies paint what no camera has seen; the viewer is told so
            pieces[n]["art"] = True
        if fit >= 2 and problem == "mislabelled":
            problem = ""  # right picture, wrong words: those are gone
        if problem in HARD or fit <= 1:
            bad[n] = 0 if problem in HARD else fit
            print(f"  not for '{scenes[pieces[n]['scene']]['query']}' (fit {fit} {problem}): {shows[:90]}", flush=True)
    n = seen["poster"]
    if 0 <= n < len(pieces) and n not in bad and not any(s.get("poster") for s in scenes):
        scenes[pieces[n]["scene"]]["poster"] = str(pieces[n]["frames"][len(pieces[n]["frames"]) // 2])
    return bad


def _fetch_photo(ref: str, dest: Path) -> Path | None:
    from io import BytesIO

    from PIL import Image

    from .imagery import _download

    try:
        if "//" in ref:
            resp = requests.get(ref, headers=UA, timeout=TIMEOUT)
            resp.raise_for_status()
            img = Image.open(BytesIO(resp.content)).convert("RGB")
        else:
            img = _download(ref)
    except (requests.RequestException, OSError) as e:
        print(f"  could not get {ref}: {str(e)[:120]}", flush=True)
        return None
    if not img or min(img.size) < 600 or _looks(img) is None:
        return None
    img.thumbnail((2200, 2200), Image.LANCZOS)
    img.save(dest, "JPEG", quality=90)
    return dest


def prepare(scenes: list, workdir: Path, budget: float = 900.0, shuffle: int = 0, title: str = "",
            subject: list | None = None) -> dict:
    """Fetch footage for every 'footage' scene; returns {scene index: [frame paths]}.

    The files are chosen by what they show: first by their descriptions, then by looking at them.
    Without Gemini (no key, or its free requests are used up), by the words in their titles."""
    if config.GEMINI_API_KEY and not any(s.get("photos") for s in scenes):
        try:
            return _prepare_chosen(scenes, workdir, budget, shuffle, title, subject or [])
        except Exception as e:
            print(f"  footage could not be chosen by its contents: {str(e)[:200]}", flush=True)
            USED_URLS.clear()
            for s in scenes:
                s.pop("nasa", None)
                s.pop("poster", None)
                s.pop("own", None)
    return _prepare_by_title(scenes, workdir, budget, shuffle)


def other_pictures(data: dict, clips: dict, again: dict, workdir: Path, title: str) -> list:
    """Look for other pictures for some scenes ({scene index: query}); returns the scenes that got one.
    A scene for which nothing better is found stays as it was."""
    before = {i: data["scenes"][i] for i in again}
    trial = [dict(s, type="kept") for s in data["scenes"]]
    for i, query in again.items():
        s = {k: v for k, v in before[i].items() if k in ("say", "start", "end", "idx", "tr", "pace", "view", "body")}
        trial[i] = dict(s, type="footage", query=query, other="")
    try:
        found = _prepare_chosen(trial, workdir, 260, 0, title, [])
    except Exception as e:
        print(f"  no other pictures: {str(e)[:200]}", flush=True)
        return []
    for i, got in found.items():
        trial[i].pop("poster", None), trial[i].pop("own", None)
        for ref in before[i].get("refs") or []:
            if ref in USED_URLS:
                USED_URLS.remove(ref)
        data["scenes"][i], clips[i] = trial[i], got
    return list(found)


LOOK_OF: dict = {}  # file -> its tiny black and white version


def _twin(got: list, prints: dict, scene: int, ref: str = "") -> int:
    """Scene number + 1 whose picture this one repeats (the same photo under another name, another cut
    of the same film), -1 if an earlier video showed it, or 0. Compares tiny grey versions; remembers this one if it is new."""
    from PIL import Image

    try:
        img = Image.open(got[len(got) // 2]).convert("L")
        w = min(img.width, int(img.height * 9 / 16))
        small = list(img.crop(((img.width - w) // 2, 0, (img.width + w) // 2, img.height)).resize((9, 16)).getdata())
        rows = [small[k:k + 9] for k in range(0, 144, 9)]
        bits = [a > b for r in rows for a, b in zip(r, r[1:])]
    except (OSError, TypeError, ValueError):
        return 0
    if not 8 < sum(bits) < len(bits) - 8:  # next to nothing in it to tell it by
        return 0
    for other, (where, old) in prints.items():
        if where != scene and len(bits) == len(old) and sum(a != b for a, b in zip(bits, old)) <= 8:
            return where + 1
    if seen.looks_known(bits):
        return -1
    prints[str(got[0])] = (scene, bits)
    LOOK_OF[ref] = bits
    return 0


def _prepare_chosen(scenes: list, workdir: Path, budget: float, shuffle: int, title: str, subject: list) -> dict:
    import random

    started, used = time.time(), set(USED_URLS)  # some are there already when single scenes are done again
    workdir.mkdir(parents=True, exist_ok=True)
    wanted = [i for i, s in enumerate(scenes) if s.get("type") == "footage" and s.get("query")]
    if not wanted:
        return {}
    from concurrent.futures import ThreadPoolExecutor

    def more(q):  # pictures of the story's subject, for scenes that find nothing of their own
        return _candidates({"query": q}, each=12) if time.time() - started < budget * 0.6 else []

    def find(i):  # three searches at a time; one scene takes about 25 seconds
        return _candidates(scenes[i]) if time.time() - started < budget * 0.6 else []

    CHOOSING["on"] = True
    BUSY.clear()
    try:
        with ThreadPoolExecutor(3) as pool:
            found = dict(zip(subject[:6], pool.map(more, subject[:6])))
            pools = dict(zip(wanted, pool.map(find, wanted)))
        # the story's own subject matters most: while Commons is too busy for it, wait and ask again
        for pause in (0, 30, 60, 90, 120):
            missed = [q for q in found if q in BUSY]
            if not missed:
                break
            print(f"  asking again for {missed} in {pause} s", flush=True)
            time.sleep(pause)
            started += pause  # waiting doesn't count
            BUSY.clear()
            for q in missed:
                asked = time.time()
                found[q] = list(dict.fromkeys(found[q] + _candidates({"query": q}, each=12)))
                started += time.time() - asked
        extra = [f for files in found.values() for f in files]
    finally:
        CHOOSING["on"] = False
    late = sum(not p for p in pools.values())
    if shuffle:  # "new footage": other files than last time
        for i, pool in pools.items():
            random.Random(shuffle * 31 + i).shuffle(pool)
    print(f"  {sum(map(len, pools.values()))} files found for {len(wanted)} scenes "
          f"({late} without any) in {time.time() - started:.0f} s", flush=True)
    asked = time.time()
    plan = _choose(scenes, pools, title, extra)
    started += time.time() - asked  # waiting for Gemini doesn't count
    spare = plan.pop("any", [])
    pieces, count, loose = {i: [] for i in wanted}, 0, {}
    prints = {ref: (-2, LOOK_OF[ref]) for ref in USED_URLS if ref in LOOK_OF}  # what every picture kept so far looks like
    def missing(i) -> float:  # seconds without a picture of their own
        return scenes[i]["end"] - scenes[i]["start"] + 0.6 - sum(len(p["frames"]) for p in pieces[i]) / 30

    def turn_of(left: float, usual: float) -> float:  # no flash of a second at the end
        return left if left < usual * 1.45 else usual

    for turn in range(5):
        new = []
        for i in wanted:
            queue = plan.setdefault(i, [])
            # every scene gets one picture before any scene gets a second one of the general ones
            while (queue or (spare and (not pieces[i] or (turn and missing(i) > 1.5)))) and time.time() - started < budget:
                left = missing(i)
                if left <= 0.4:
                    break
                general = not queue
                kind, ref = (queue or spare).pop(0)
                if ref in used:
                    continue
                count += 1
                if kind == "v":
                    show = min(turn_of(left, VIDEO_TURN * PACE.get(scenes[i].get("pace"), 1)), MAX_PIECE)
                    path = _cut(ref, show, workdir / f"footage{i}_{count}.mp4", used, scenes[i]["query"])
                    got = frames(path, workdir / f"footage{i}_{count}")[: int(show * 30) + 1] if path else []
                else:
                    still = _fetch_photo(ref, workdir / f"photo{i}_{count}.jpg")
                    got = [still] * int(turn_of(left, PHOTO_TURN * PACE.get(scenes[i].get("pace"), 1)) * 30 + 1) if still else []
                used.add(ref)
                if got and (twin := _twin(got, prints, i, ref)):
                    where = f"this video, for '{scenes[twin - 1]['query']}'" if twin > 0 else "an earlier video"
                    print(f"  already seen in {where}: {ABOUT.get(ref, '')[:80]}", flush=True)
                    got = []
                if got:
                    piece = {"scene": i, "ref": ref, "frames": got, "general": general}
                    pieces[i].append(piece)
                    if general:  # not the thing the label names
                        scenes[i].pop("label", None)
                    new.append(piece)
        if not new:
            break
        asked = time.time()
        try:
            bad = _reject(new, scenes, title, workdir)
            started += time.time() - asked
        except Exception as e:  # chosen by description only: still far better than by title
            print(f"  the pictures could not be checked: {str(e)[:200]}", flush=True)
            break
        for n in bad:
            if 0 <= n < len(new):
                print(f"  rejected for '{scenes[new[n]['scene']]['query']}': {ABOUT.get(new[n]['ref'], '')[:80]}", flush=True)
                pieces[new[n]["scene"]].remove(new[n])
                if bad[n] == 1:
                    loose.setdefault(new[n]["scene"], new[n])
        if not bad and not (spare and any(missing(i) > 1.5 for i in wanted)):
            break
    # too few good pictures for a whole film: the loosely related ones are better than showing the same few again
    for i in wanted:
        if i in loose and not pieces[i] and sum(bool(p) for p in pieces.values()) < 0.5 * len(wanted):
            pieces[i].append(loose[i])
            scenes[i].pop("label", None)
    out = {}
    for i in wanted:
        if pieces[i]:
            out[i] = [f for p in pieces[i] for f in p["frames"]]
            # too short: the last picture stays (a video is not frozen: it starts again from its end, backwards)
            need = int((scenes[i]["end"] - scenes[i]["start"] + 0.6) * 30)
            while len(out[i]) < need:
                out[i] += out[i][::-1][: need - len(out[i])]
            out[i] = _go_closer(out[i])
            refs = scenes[i]["refs"] = [p["ref"] for p in pieces[i]]
            if any(p.get("art") for p in pieces[i]):
                scenes[i]["art"] = True
            if all(p["general"] for p in pieces[i]):  # it shows the story, but not what these words are about
                scenes[i]["general"] = True
            scenes[i]["own"] = not any(p.get("anywhere", True) for p in pieces[i])  # no filler for other scenes
            scenes[i]["nasa"] = any("//" not in r or "nasa.gov" in r for r in refs)
            USED_URLS.extend(r for r in refs if r not in USED_URLS)
            print(f"  '{scenes[i]['query']}': " + "; ".join(ABOUT.get(r, r)[:70] for r in refs), flush=True)
        else:
            print(f"  nothing fits '{scenes[i]['query']}'", flush=True)
    return out


def _prepare_by_title(scenes: list, workdir: Path, budget: float = 900.0, shuffle: int = 0) -> dict:
    """Fetch footage for every 'footage' scene; returns {scene index: [frame paths]}.

    A scene is filled with pieces of different videos (each at most MAX_PIECE seconds), then real
    photos if there aren't enough videos."""
    started, used, out = time.time(), set(), {}
    workdir.mkdir(parents=True, exist_ok=True)
    for i, s in enumerate(scenes):
        if s.get("type") != "footage" or not s.get("query"):
            continue
        if time.time() - started > budget:
            print("  footage time budget used up; the rest are drawn instead", flush=True)
            break
        seconds = s["end"] - s["start"] + 0.6
        frames_all, k, pool, photos_tried = [], 0, None, False
        if s.get("photos"):  # the scene says exactly which pictures to show, for equal times
            for n, p in enumerate(s["photos"]):
                still = _chosen_photo(p, workdir / f"photo{i}_{n}.jpg")
                if still:
                    frames_all += [still] * (int(seconds / len(s["photos"]) * 30) + 2)
            s["nasa"] = any(p.get("nasa") for p in s["photos"])
            if frames_all:
                out[i] = frames_all
                continue
        while seconds - len(frames_all) / 30 > 0.4 and time.time() - started < budget:
            left = seconds - len(frames_all) / 30
            if pool is None:
                pool = _videos(s["query"])
                if shuffle:  # "new footage": other videos than last time
                    import random

                    random.Random(shuffle * 31 + i).shuffle(pool)
            path = None
            while pool and not path:
                url = pool.pop(0)
                if url not in used:
                    path = _cut(url, min(left, MAX_PIECE), workdir / f"footage{i}_{k}.mp4", used, s["query"])
            if path:
                USED_URLS.append(url)
                s["nasa"] = s.get("nasa") or "nasa.gov" in url
                got = frames(path, workdir / f"footage{i}_{k}")
                frames_all += got[: int(min(left, MAX_PIECE) * 30) + 1]
                k += 1
                continue
            if photos_tried:
                break
            # no more videos: real photos, a few seconds each
            photos_tried = True
            try:
                for q in _photo_queries(s["query"], [x["query"] for x in scenes if x.get("query")]):
                    if seconds - len(frames_all) / 30 <= 0.4:
                        break
                    while seconds - len(frames_all) / 30 > 0.4:
                        before = set(used)
                        still = photo(q, workdir / f"photo{i}_{k}.jpg", used)
                        if not still:
                            break
                        s["nasa"] = s.get("nasa") or any("//" not in u for u in used - before)  # a NASA id, not a Commons address
                        frames_all += [still] * int(min(seconds - len(frames_all) / 30, 5.0) * 30 + 1)
                        k += 1
            except (requests.RequestException, ValueError, KeyError) as e:
                print(f"  photo search '{s['query']}' failed: {e}", flush=True)
        if frames_all:
            out[i] = frames_all
            continue
        path = clip(s["query"], min(seconds, MAX_PIECE), workdir / f"footage{i}.mp4", used)
        if path:
            s["nasa"] = True
            out[i] = frames(path, workdir / f"footage{i}")
    return out
