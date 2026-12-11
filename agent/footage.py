"""Real space footage from NASA (public domain), cut into short clips for the animated video.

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

import re
import subprocess
import time
from pathlib import Path

import requests

from .video import run

SVS = "https://svs.gsfc.nasa.gov/api"
NASA = "https://images-api.nasa.gov/search"
BAD_WORDS = re.compile(
    r"interview|profile|live|talk|briefing|press|conference|webinar|lecture|panel|q&a|"
    r"podcast|town hall|update|science live|faces|meet |sound|audio|music|caption|subtitle|"
    r"b-?roll|broll|team|engineer|scientist|instrument|hardware|assembly|install|clean ?room|"
    r"composition explorer|\bNICER\b|mirror|testing|technician|spacecraft$|mock-?up",
    re.I,
)
FAKE = re.compile(r"illustrat|artist|concept|animat|simulat|render|cgi|model|diagram|graphic|chart|"
                  r"infographic|map\b|mapping|false[- ]colou?r|spectr|occultation|radar|plot\b|poster|logo|patch|"
                  r"art\b|depiction|imagined|what if", re.I)
REAL_VIS = re.compile(r"\bSDO\b|hubble|webb|observ|imag|time-?lapse|satellite|from space|captured|"
                      r"sees|spots|views|juno|cassini|voyager|new horizons|perseverance|curiosity", re.I)
GOOD_NASA = re.compile(r"launch|liftoff|flyover|fly-over|flyby|time-?lapse|hubble|webb|rover|sunrise|"
                       r"sunset|from space|view of|views|space station|\bISS\b|SDO|eclipse|aurora|"
                       r"captures|sees|footage|movie|landing", re.I)
TIMEOUT = (10, 30)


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
                    movies.append((0 if h > w else 1, abs(h - 1080), w * h, url.replace("http://", "https://")))
        if movies:
            urls.append(sorted(movies)[0][3])
    return urls


def _nasa_movies(query: str) -> list:
    resp = requests.get(NASA, params={"q": query, "media_type": "video"}, timeout=TIMEOUT)
    resp.raise_for_status()
    urls = []
    need = len([w for w in query.split() if len(w) > 2])
    for item in resp.json()["collection"]["items"][:20]:
        title = item["data"][0].get("title", "")
        if _score(title, query) < need:
            continue
        # only clips that are pictures of space, not people talking about it
        if (BAD_WORDS.search(title) or FAKE.search(title) or _score(title, query) == 0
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
                break
        if len(urls) >= 3:
            break
    return urls


def _nasa_photos(query: str) -> list:
    """Real photographs (no illustrations) matching the query: [(nasa_id, title)]."""
    resp = requests.get(NASA, params={"q": query, "media_type": "image", "page_size": 60}, timeout=TIMEOUT)
    resp.raise_for_status()
    out = []
    for item in resp.json()["collection"]["items"]:
        d = item["data"][0]
        title = d.get("title", "")
        words = title + " " + " ".join(d.get("keywords") or []) + " " + (d.get("description") or "")[:300]
        if BAD_WORDS.search(title) or FAKE.search(words) or _score(title + " " + words, query) == 0:
            continue
        out.append((d["nasa_id"], title))
    # titles that name the query first
    out.sort(key=lambda x: -_score(x[1], query))
    return out[:6]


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


def photo(query: str, dest: Path, used: set) -> Path | None:
    """A real NASA photo for the query, saved as one big JPEG, or None."""
    from PIL import Image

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
        print(f"  photo for '{query}': NASA {nasa_id} ({title[:60]})", flush=True)
        return dest
    return None


def _length(url: str) -> float:
    proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", url],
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


def _cut(url: str, seconds: float, dest: Path, used: set, query: str) -> Path | None:
    total = _length(url)
    if total < 4 or total > 240:  # long ones are raw camera feeds: who knows what is on screen
        return None
    need = min(seconds + 1.0, 14.0)
    start = max(0.0, min(total * 0.3, total - need - 0.5))
    try:
        run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-i", url, "-t", f"{need:.2f}", "-an",
             "-vf", "scale=1280:-2:flags=bicubic,fps=30", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "20", str(dest)], timeout=180)
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        print(f"  could not cut footage from {url}: {str(e)[:200]}", flush=True)
        return None
    if dest.exists() and dest.stat().st_size > 50_000 and _brightness(dest) >= 18 and _video_looks(dest):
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
            if frame.exists() and _looks(Image.open(frame)) is None:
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
                candidates += [u for u in search(q) if u not in used and u not in candidates]
            except (requests.RequestException, ValueError, KeyError) as e:
                print(f"  footage search '{q}' failed: {e}", flush=True)
        if candidates:
            break
    for url in candidates[:3]:
        total = _length(url)
        if total < 4:
            continue
        need = min(seconds + 1.0, 14.0)
        # skip title cards at the start: take a stretch from the middle
        start = max(0.0, min(total * 0.3, total - need - 0.5))
        try:
            run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-i", url, "-t", f"{need:.2f}", "-an",
                 "-vf", "scale=1280:-2:flags=bicubic,fps=30", "-c:v", "libx264", "-preset", "veryfast",
                 "-crf", "20", str(dest)], timeout=180)
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            print(f"  could not cut footage from {url}: {str(e)[:200]}", flush=True)
            continue
        if dest.exists() and dest.stat().st_size > 50_000 and _brightness(dest) >= 18:
            used.add(url)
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


def prepare(scenes: list, workdir: Path, budget: float = 240.0) -> dict:
    """Fetch footage for every 'footage' scene; returns {scene index: [frame paths]}."""
    started, used, out = time.time(), set(), {}
    for i, s in enumerate(scenes):
        if s.get("type") != "footage" or not s.get("query"):
            continue
        if time.time() - started > budget:
            print("  footage time budget used up; the rest are drawn instead", flush=True)
            break
        seconds = s["end"] - s["start"] + 0.6
        # real video of the thing itself first; then a real photo; then a real-data visualization
        path = None
        try:
            for q in _queries(s["query"])[:1]:  # the full query only: a video must be about it
                for url in _nasa_movies(q):
                    if url not in used and (path := _cut(url, seconds, workdir / f"footage{i}.mp4", used, q)):
                        break
                if path:
                    break
        except (requests.RequestException, ValueError, KeyError) as e:
            print(f"  video search '{s['query']}' failed: {e}", flush=True)
        if path:
            out[i] = frames(path, workdir / f"footage{i}")
            continue
        try:
            for q in _queries(s["query"]):
                if (still := photo(q, workdir / f"photo{i}.jpg", used)):
                    out[i] = [still]
                    break
        except (requests.RequestException, ValueError, KeyError) as e:
            print(f"  photo search '{s['query']}' failed: {e}", flush=True)
        if i in out:
            continue
        path = clip(s["query"], seconds, workdir / f"footage{i}.mp4", used)
        if path:
            out[i] = frames(path, workdir / f"footage{i}")
    return out
