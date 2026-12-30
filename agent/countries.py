"""When a country is named, its map comes on the screen: from the whole Earth the camera dives to exactly that country,
which rises and glows while a light runs along its border (anim/country3d.js).

find()    which countries a text names
place()   gives the scenes in which a country is named for the first time their map
lands()   what the drawing needs of each: borders (Natural Earth, public domain), satellite picture (NASA Blue Marble)
"""
from __future__ import annotations

import base64
import json
import math
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

from . import config

WORLD = Path(__file__).with_name("anim") / "world.json"  # tools/make_world.py
GIBS = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"  # NASA's map server: free, no key
CREDIT = "Satellite map: NASA Blue Marble. Borders: Natural Earth"
MOST = 4  # maps in one video
NEED, MORE = (9 if config.LANG == "bn" else 11), 6  # words a map stays for, and for every further country in the same scene

ALSO = {  # other names people use
    "USA": ("United States", "USA", "U.S.", "America", "আমেরিকা", "যুক্তরাষ্ট্র", "মার্কিন যুক্তরাষ্ট্র"), "CHN": ("China", "চীন", "চিন", "গণচীন"),
    "GBR": ("Britain", "Great Britain", "UK", "U.K.", "England", "Scotland", "ব্রিটেন", "ইংল্যান্ড", "স্কটল্যান্ড"), "RUS": ("রাশিয়া",),
    "KOR": ("South Korea", "দক্ষিণ কোরিয়া"), "PRK": ("North Korea", "উত্তর কোরিয়া"), "NLD": ("Netherlands", "Holland", "নেদারল্যান্ড", "নেদারল্যান্ডস"),
    "ARE": ("United Arab Emirates", "UAE", "সংযুক্ত আরব আমিরাত", "আরব আমিরাত"), "TUR": ("Turkey", "Türkiye", "তুরস্ক"), "MMR": ("Myanmar", "Burma", "মিয়ানমার", "মায়ানমার"),
    "COD": ("Congo", "DR Congo", "কঙ্গো"), "GRC": ("গ্রিস", "গ্রীস"), "EGY": ("মিশর", "মিসর"), "PSX": ("Palestine", "ফিলিস্তিন"), "CZE": ("Czech Republic", "Czechia"),
    "SAU": ("সৌদি আরব",), "NZL": ("নিউজিল্যান্ড",), "ZAF": ("South Africa", "দক্ষিণ আফ্রিকা"), "IDN": ("ইন্দোনেশিয়া",), "ESP": ("স্পেন",), "ISL": ("আইসল্যান্ড",),
    "PHL": ("ফিলিপাইন", "ফিলিপিন্স"), "LKA": ("শ্রীলঙ্কা",), "MEX": ("মেক্সিকো",), "TZA": ("Tanzania", "তানজানিয়া", "তাঞ্জানিয়া"), "DEU": ("জার্মানি",), "AUS": ("অস্ট্রেলিয়া",),
    "CIV": ("Ivory Coast", "আইভরি কোস্ট"), "SWZ": ("Swaziland",), "CPV": ("Cape Verde",), "TLS": ("East Timor", "পূর্ব তিমুর"), "KGZ": ("Kyrgyzstan", "কিরগিজস্তান"), "VAT": ("Vatican",),
    "ITA": ("ইতালি", "ইটালি"), "CHE": ("সুইজারল্যান্ড",), "BHS": ("Bahamas", "বাহামা"), "VNM": ("ভিয়েতনাম",), "NAM": ("নামিবিয়া",), "BOL": ("বলিভিয়া",), "CHL": ("চিলি",), "ECU": ("ইকুয়েডর",),
}
SAY = {"en": {"USA": "United States", "CHN": "China", "GBR": "United Kingdom", "PSX": "Palestine", "COD": "DR Congo"},
       "bn": {"USA": "যুক্তরাষ্ট্র", "CHN": "চীন", "PSX": "ফিলিস্তিন", "COD": "কঙ্গো", "ARE": "আরব আমিরাত"}}
BN = "\u0980-\u09ff"
ENDS = "(?:ের|র|ে|য়|য়ের|তে|কে|ও|ই|এর|েও|েই|রও|সহ|টি|টির|টা)?"
NOT_AFTER_BN = r"(?:মহাসাগর|উপসাগর|সাগর|ট্রেঞ্চ|খাত|প্লেট|প্রণালি|প্রণালী|স্রোত|নদী|অববাহিকা)"  # the Indian Ocean is not India
NOT_AFTER_EN = r"(?:Seas?|Ocean|Trench|Current|Plate|River|Basin|Strait|Ridge|Falls|pigs?)\b"
NOT_BEFORE = re.compile(r"(?:\b(?:New|Latin|(?:Gulf|Sea|Bay|Strait) of)|লাতিন|ল্যাটিন)\s+$")
NOT_AMERICA = re.compile(r"(?:\b(?:North|South|Central)|উত্তর|দক্ষিণ|মধ্য)\s+$")
SKIP = {"JEY", "ATA", "GGY", "IMN", "MAF", "SXM", "ALD", "GEO"}  # and Georgia: nearly always the American state


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", str(text))


@lru_cache(1)
def world() -> dict:
    data = json.loads(WORLD.read_text(encoding="utf-8"))
    for c in data.values():
        q, rings = c["q"], []
        for flat in c["rings"]:
            x = y = 0
            ring = []
            for i in range(0, len(flat), 2):
                x, y = x + flat[i], y + flat[i + 1]
                ring.append((x * q, y * q))
            rings.append(ring)
        c["rings"] = rings
    return data


@lru_cache(1)
def _names() -> list:
    """[(pattern, code)], the longest names first: Papua New Guinea before Guinea."""
    names = {}
    for code, c in world().items():
        if code in SKIP or code != "PSX" and c["type"] not in ("Sovereign country", "Country", "Sovereignty") and code not in ("ISR", "KOS"):
            continue
        for n in {c["en"], c["short"], c["long"], c["bn"], *ALSO.get(code, ())}:
            if n and "." not in n[:-1].replace("U.S", "").replace("U.K", ""):
                names[_plain(n)] = code
    out = []
    for n in sorted(names, key=len, reverse=True):
        if re.search(f"[{BN}]", n):
            ends = "(?:ের)?" if n == _plain("চিন") else _plain(ENDS)  # "চিনে" is nearly always the verb
            out.append((re.compile(rf"(?<![{BN}]){re.escape(n)}{ends}(?![{BN}])(?!\s+{_plain(NOT_AFTER_BN)})"), names[n]))
        else:
            out.append((re.compile(rf"(?<!\w){re.escape(n)}(?!\w)(?!\s+{NOT_AFTER_EN})"), names[n]))
    return out


def find(text: str) -> list:
    """[(code, the number of the word at which it is named)] in the order they are said, each once."""
    text, taken, out = _plain(text), [], {}
    for pattern, code in _names():
        for m in pattern.finditer(text):
            a, b = m.span()
            before = text[:a]
            if any(a < y and b > x for x, y in taken):
                continue
            taken.append((a, b))
            if m.group() == "Congo" and re.search(r"(?<!in )(?<!of )\bthe $", before, re.I):
                continue  # the river
            if NOT_BEFORE.search(before) or code == "USA" and NOT_AMERICA.search(before) and re.match("America|আমেরিকা", m.group()):
                continue
            out[code] = min(out.get(code, 10 ** 6), len(before.split()) - (0 if not before or before[-1].isspace() else 1))
    return sorted(out.items(), key=lambda x: x[1])


def _inside(lat: float, lon: float, ring: list) -> bool:
    hit = False
    for (x0, y0), (x1, y1) in zip(ring, ring[1:]):
        if (y0 > lat) != (y1 > lat) and lon < (x1 - x0) * (lat - y0) / (y1 - y0) + x0:
            hit = not hit
    return hit


def at(lat: float, lon: float) -> str | None:
    """The country a place lies in."""
    for code, c in world().items():
        if code not in SKIP and sum(_inside(lat, lon, r) for r in c["rings"]) % 2:
            return code
    return None


DRAWN = ("explain", "bars", "number", "list", "steps", "timeline")


def place(scenes: list, known: set = frozenset()) -> list:
    """The scenes with a map wherever a country is named for the first time. A long scene is divided, so that the map comes
    with the very words; the rest of it keeps its picture. known: countries an earlier chapter has shown."""
    out, seen, maps, scenes = [], set(known), 0, [dict(s) for s in scenes]
    for i, s in enumerate(scenes):
        words = str(s.get("say", "")).split()
        named = [(c, k) for c, k in find(" ".join(words)) if c not in seen][:3]
        if not named or maps >= MOST or s.get("shot") == "country" or s["type"] == "victory":
            out.append(s)
            continue
        drawing = s["type"] in DRAWN
        if drawing:  # it explains something: rather the map where the country is named again
            later = {c for x in scenes[i + 1:] if x["type"] not in DRAWN for c, _ in find(x.get("say", ""))}
            named = [x for x in named if x[0] not in later]
            if not named:
                out.append(s)
                continue
        first, need = named[0][1], NEED + MORE * (len(named) - 1)
        start = first
        while start > 0 and first - start < 4 and words[start - 1][-1] not in "।?!.,;:—":
            start -= 1  # the few words that lead up to it
        end = max(named[-1][1] + 1, start + need)
        stops = [k for k in range(max(named[-1][1] + 1, end - 2), min(len(words), end + 5) + 1) if words[k - 1][-1] in "।?!.,;:—"]
        end = min(stops, key=lambda k: abs(k - end)) if stops else end  # best where the voice pauses
        end = min(end, len(words))
        if start < 5:
            start = 0
        if len(words) - end < 5:
            end = len(words)
        if start and end < len(words):  # never the same picture before and after
            start, end = (0, end) if start <= len(words) - end else (start, len(words))
        if end - start < need and end == len(words) and i + 1 < len(scenes) and scenes[i + 1]["type"] not in DRAWN:
            after = str(scenes[i + 1].get("say", "")).split()  # too short to look at a map: it stays into the next sentence
            lend = min(need - (end - start), len(after) - 5)
            if lend > 0 and not [c for c, k in find(" ".join(after)) if k < lend]:
                words, end = words + after[:lend], end + lend
                scenes[i + 1]["say"] = " ".join(after[lend:])
        if end - start < 5 and start:
            start = max(0, end - 7) if end - 7 >= 5 else 0
        if end - start < 4:
            out.append(s)
            continue
        if drawing and (start or end < len(words)):  # what is left has to hold the whole drawing, with every word it waits for
            left = words[:start] if start else words[end:]
            bare = {re.sub(r"\W", "", w).lower() for w in left}
            if len(left) < 8 or not all(re.sub(r"\W", "", str(x).split()[0]).lower() in bare for x in s.get("on") or [] if str(x).split()):
                if len(words) > 24:
                    out.append(s)
                    continue
                start, end = 0, len(words)
        said = " ".join(words[start:end])
        shot = {"type": "shot", "shot": "country", "body": "earth", "lands": [c for c, _ in named], "on": [words[k] for _, k in named if k < len(words)], "say": said}
        if start:
            out.append(dict(s, say=" ".join(words[:start])))
        out.append(shot)
        if end < len(words):
            out.append(dict(s, say=" ".join(words[end:])))
        seen.update(c for c, _ in named)
        maps += 1
    for i, s in enumerate(out):  # a place shown on the globe: on the map of its country instead, with its mark
        if s.get("shot") != "globe" or s.get("lat") is None or s.get("lon") is None or s.get("path"):
            continue
        code = at(s["lat"], s["lon"])
        for x in out[max(0, i - 1):i + 2]:  # off the coast of a country that is just being shown, or in one of its fjords
            if len(x.get("lands") or []) == 1 and x is not s:
                v = view(x["lands"][0])
                if sum(a * b for a, b in zip(_unit(s["lon"], s["lat"]), _unit(v["lon"], v["lat"]))) > math.cos(math.radians(v["view"])):
                    code = x["lands"][0]
        if not code:
            continue
        near = next((x for x in out[max(0, i - 1):i + 2] if x is not s and x.get("lands") == [code]), None)
        if near is None and maps >= MOST:
            continue
        maps += near is None
        s.update(shot="country", body="earth", lands=[code])
        if near is not None:  # one long take: the country, then the place in it
            near.update({k: s[k] for k in ("lat", "lon", "label") if k in s})
    if maps:
        print("  maps: " + ", ".join("+".join(s["lands"]) for s in out if s.get("lands")), flush=True)
    return out


def _unit(lon, lat):
    a, b = math.radians(lon), math.radians(lat)
    return math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b)


def view(code: str) -> dict:
    """Where to look so that the whole country is in the picture: its middle and half its width and height, in degrees."""
    c = world()[code]
    home = _unit(*[sum(v) / len(c["rings"][0]) for v in zip(*c["rings"][0])])
    points = [p for k, r in enumerate(c["rings"]) for p in r if not k or k < c["main"]]
    points = [p for p in points if sum(a * b for a, b in zip(home, _unit(*p))) > math.cos(math.radians(12 if code == "NOR" else 50))] or c["rings"][0]
    lat, lon = math.degrees(math.asin(home[2])), math.degrees(math.atan2(home[1], home[0]))
    for _ in range(6):
        p = _unit(lon, lat)
        east = (-math.sin(math.radians(lon)), math.cos(math.radians(lon)), 0.0)
        north = (p[1] * east[2] - p[2] * east[1], p[2] * east[0] - p[0] * east[2], p[0] * east[1] - p[1] * east[0])
        xs, ys = zip(*((sum(a * b for a, b in zip(q, east)), sum(a * b for a, b in zip(q, north))) for q in (_unit(*x) for x in points)))
        mx, my, hw, hh = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2, (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
        z = math.sqrt(max(0.0, 1 - mx * mx - my * my))
        q = [p[k] * z + east[k] * mx + north[k] * my for k in range(3)]
        lat, lon = math.degrees(math.asin(max(-1, min(1, q[2])))), math.degrees(math.atan2(q[1], q[0]))
    far = max(hw / (.293 * .80), hh / (.5206 * .47), .0349)  # how far away the camera stops (see country3d.js)
    return {"lat": round(lat, 4), "lon": round(lon, 4), "hw": round(math.degrees(math.asin(min(1, hw))), 4), "hh": round(math.degrees(math.asin(min(1, hh))), 4),
            "far": far, "view": round(math.degrees(math.asin(min(1.0, far * .235))), 4)}


def _picture(box: tuple) -> str | None:
    """NASA's satellite picture of that part of the Earth as a data URL."""
    import io

    import requests
    from PIL import Image

    s, w, n, e = box
    tall = 2048
    wide = max(512, min(2048, round(tall * (e - w) * math.cos(math.radians((s + n) / 2)) / (n - s))))
    parts, x = [], w  # the server knows only -180..180: a country beyond the date line comes in two parts
    while x < e - 1e-6:
        base = math.floor((x + 180) / 360) * 360
        to = min(e, base + 180)
        parts.append((x, to, x - base, to - base))
        x = to
    whole = Image.new("RGB", (wide, tall))
    try:
        for a, b, west, east in parts:
            px = max(1, round((b - a) / (e - w) * wide))
            for attempt in range(3):
                try:
                    r = requests.get(GIBS, params={"SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.3.0", "STYLES": "", "CRS": "EPSG:4326", "FORMAT": "image/jpeg",
                                                   "LAYERS": "BlueMarble_ShadedRelief_Bathymetry", "BBOX": f"{s:.4f},{west:.4f},{n:.4f},{east:.4f}", "WIDTH": px, "HEIGHT": tall}, timeout=(10, 60))
                    r.raise_for_status()
                    img = Image.open(io.BytesIO(r.content)).convert("RGB")
                    break
                except (requests.RequestException, OSError):
                    if attempt == 2:
                        raise
            whole.paste(img, (round((a - w) / (e - w) * wide), 0))
    except (requests.RequestException, OSError) as err:
        print(f"  no satellite map: {str(err)[:120]}", flush=True)
        return None
    buf = io.BytesIO()
    whole.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def name(code: str) -> str:
    return SAY[config.LANG].get(code) or world()[code][config.LANG]


def land(code: str, picture=_picture) -> dict:
    """Everything the drawing of one country needs."""
    c, v = world()[code], view(code)
    far = math.degrees(v.pop("far"))
    s, n = max(-89.0, v["lat"] - far * .52 * 1.35), min(89.0, v["lat"] + far * .52 * 2.3)
    half = min(172.0, far * .293 * 2.6 / max(.2, math.cos(math.radians(v["lat"]))))
    box = (s, v["lon"] - half, n, v["lon"] + half)

    def near(ring):  # does it touch the picture?
        xs, ys = [x for x, _ in ring], [y for _, y in ring]
        return min(ys) < n and max(ys) > s and any(min(xs) + k < box[3] and max(xs) + k > box[1] for k in (-360, 0, 360))

    flat = lambda ring: [round(v, 4) for p in ring for v in p]
    return dict(v, code=code, name=name(code), flag="".join(chr(0x1F1E6 + ord(x) - 65) for x in c["iso"].upper()), box=[round(x, 4) for x in box],
                rings=[flat(r) for r in c["rings"]], others=[flat(r) for k, o in world().items() if k != code for r in o["rings"] if near(r)], img=picture(box))


def lands(scenes: list) -> dict:
    out = {}
    for code in dict.fromkeys(c for s in scenes for c in s.get("lands") or []):
        try:
            out[code] = land(code)
        except Exception as e:
            print(f"  no map of {code}: {str(e)[:150]}", flush=True)
    for s in scenes:
        if s.get("lands") and not any(c in out for c in s["lands"]):  # the globe with a mark instead
            v = view(s["lands"][0])
            s.update(shot="globe", lat=s.get("lat", v["lat"]), lon=s.get("lon", v["lon"]), label=s.get("label") or name(s["lands"][0]))
            s.pop("lands")
        elif s.get("lands"):
            s["lands"] = [c for c in s["lands"] if c in out]
    return out
