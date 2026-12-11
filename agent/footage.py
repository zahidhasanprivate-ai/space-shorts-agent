"""Real space footage from NASA (public domain), cut into short clips for the animated video.

Sources, in order:
1. NASA's Scientific Visualization Studio (svs.gsfc.nasa.gov): animations and data visualizations
   without narration.
2. The NASA Image and Video Library (images.nasa.gov): b-roll, launches, mission animations.
Interviews, talks and press events are skipped. Only the seconds that are needed are read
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
    r"b-?roll|broll|team|engineer|scientist",
    re.I,
)
GOOD_NASA = re.compile(r"animation|visuali[sz]ation|simulation|launch|flyover|fly-over|time-?lapse|"
                       r"hubble|webb|rover|sunrise|from space|view of", re.I)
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
        if r.get("result_type") in ("Animation", "Visualization", "Hyperwall Visual")
        and not BAD_WORDS.search(r.get("title", ""))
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
    for item in resp.json()["collection"]["items"][:15]:
        title = item["data"][0].get("title", "")
        # only clips that are pictures of space, not people talking about it
        if BAD_WORDS.search(title) or _score(title, query) == 0 or not GOOD_NASA.search(title):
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


def clip(query: str, seconds: float, dest: Path, used: set) -> Path | None:
    """A silent clip of about `seconds` from footage that matches the query, or None."""
    words = query.split()
    candidates = []
    for q in [query] + ([" ".join(words[:-1])] if len(words) > 1 else []):
        for search in (_svs_movies, _nasa_movies):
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
        path = clip(s["query"], seconds, workdir / f"footage{i}.mp4", used)
        if path:
            out[i] = frames(path, workdir / f"footage{i}")
    return out
