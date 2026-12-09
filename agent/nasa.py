"""Finds and downloads free images from the NASA Image and Video Library (images.nasa.gov)."""
from __future__ import annotations

import random
import time
from pathlib import Path

import requests

SEARCH = "https://images-api.nasa.gov/search"
FALLBACK_QUERIES = ["galaxy", "nebula", "Hubble deep field", "Milky Way", "star cluster"]
HEADERS = {"User-Agent": "space-shorts-agent/1.0"}


def _search(query: str) -> list:
    try:
        r = requests.get(
            SEARCH,
            params={"q": query, "media_type": "image"},
            headers=HEADERS,
            timeout=(10, 20),
        )
        r.raise_for_status()
        return r.json()["collection"]["items"]
    except (requests.RequestException, KeyError, ValueError):
        return []


def _best_image_url(item: dict) -> str | None:
    """Prefer the ~large rendition (good size, not huge); fall back to medium/orig."""
    try:
        r = requests.get(item["href"], headers=HEADERS, timeout=(10, 20))
        r.raise_for_status()
        urls = [u.replace("http://", "https://") for u in r.json()]
    except (requests.RequestException, KeyError, ValueError):
        return None
    images = [u for u in urls if u.lower().endswith((".jpg", ".jpeg", ".png"))]
    for size in ("~large.", "~medium.", "~orig."):
        for u in images:
            if size in u:
                return u
    return images[0] if images else None


def _download(url: str, dest: Path) -> bool:
    try:
        with requests.get(url, headers=HEADERS, stream=True, timeout=(10, 30)) as r:
            r.raise_for_status()
            if int(r.headers.get("Content-Length") or 0) > 30_000_000:
                return False  # some originals are huge; skip them
            with open(dest, "wb") as f:
                for chunk in r.iter_content(1 << 16):
                    f.write(chunk)
        return dest.stat().st_size > 20_000
    except requests.RequestException:
        return False


def fetch_images(queries: list, count: int, folder: Path) -> list:
    """Return up to `count` downloaded image paths, one per query where possible."""
    folder.mkdir(parents=True, exist_ok=True)
    used_ids = set()
    paths = []
    queries = list(queries) + random.sample(FALLBACK_QUERIES, len(FALLBACK_QUERIES))
    deadline = time.time() + 300  # never spend more than 5 minutes looking for images
    for query in queries:
        if len(paths) >= count or time.time() > deadline:
            break
        items = _search(query)
        words = query.split()
        while not items and len(words) > 1:  # too specific: drop words from the end and retry
            words = words[:-1]
            items = _search(" ".join(words))
        print(f"  NASA search '{query}' -> '{' '.join(words)}': {len(items)} results", flush=True)
        for item in items[:8]:
            if time.time() > deadline:
                break
            nasa_id = item.get("data", [{}])[0].get("nasa_id")
            if not nasa_id or nasa_id in used_ids:
                continue
            url = _best_image_url(item)
            if not url:
                continue
            dest = folder / f"img{len(paths):02d}{Path(url).suffix.lower()}"
            if _download(url, dest):
                print(f"  downloaded {url}", flush=True)
                used_ids.add(nasa_id)
                paths.append(dest)
                break
    return paths
