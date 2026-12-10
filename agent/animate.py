"""Animated explainer videos: scenes drawn in a headless browser, frame by frame, plus your voice.

The scene plan (which picture, which number, which label for each part of the script) comes from
writer.storyboard(). The drawing code is agent/anim/scene.html.
"""
from __future__ import annotations

import base64
import re
import subprocess
import time
from pathlib import Path

from . import config
from .video import MAX_BYTES, duration, run

HTML = Path(__file__).with_name("anim") / "scene.html"
SENTENCE_END = "।?!"


# ---------- timing ----------

def word_times(script: str, total: float) -> list:
    """Spread the words over the voice in proportion to their length, with pauses at punctuation.

    You read the script as written, so this stays close to what you actually say.
    """
    words = script.split()
    if not words:
        return []
    spans = []
    for w in words:
        letters = len(re.sub(r"[^\w]", "", w)) or 1
        pause = 5 if w[-1] in SENTENCE_END else 2 if w[-1] in ",;:—" else 0.6
        spans.append((letters + 1.5, pause))
    scale = total / sum(a + b for a, b in spans)
    out, t = [], 0.0
    for w, (speak, pause) in zip(words, spans):
        out.append({"w": w, "s": round(t, 3), "e": round(t + speak * scale, 3)})
        t += (speak + pause) * scale
    return out


def caption_groups(words: list, max_words: int = 3, max_chars: int = 22) -> list:
    groups, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or len(" ".join(x["w"] for x in cur + [w])) > max_chars):
            groups.append(cur)
            cur = []
        cur.append(w)
        if w["w"][-1] in SENTENCE_END:
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    out = []
    for i, g in enumerate(groups):
        end = groups[i + 1][0]["s"] if i + 1 < len(groups) else g[-1]["e"] + 1.0
        out.append({"s": g[0]["s"], "e": max(end, g[-1]["e"]), "words": g})
    return out


def timeline(plan: dict, total: float) -> dict:
    """Place every scene at the moment its part of the script is spoken."""
    script = plan["script"]
    words = word_times(script, total)
    scenes = [dict(s) for s in plan["scenes"]]
    counts = [max(1, len(str(s.get("say", "")).split())) for s in scenes]
    n = len(words)
    starts, cum = [], 0
    for c in counts:
        idx = min(n - 1, round(cum / sum(counts) * n))
        starts.append(0.0 if not starts else words[idx]["s"] - 0.15)
        cum += c
    for i, s in enumerate(scenes):
        s["start"] = max(0.0, starts[i])
        s["end"] = starts[i + 1] if i + 1 < len(scenes) else total
    return {
        "duration": total,
        "brand": config.CHANNEL_NAME,
        "scenes": scenes,
        "captions": caption_groups(words),
    }


# ---------- rendering ----------

def _launch(p):
    try:
        return p.chromium.launch()
    except Exception as e:  # no bundled Chromium (e.g. on a laptop): use installed Chrome
        print(f"  bundled Chromium not available ({str(e)[:80]}); trying Chrome", flush=True)
        return p.chromium.launch(channel="chrome")


def _video_kbps(total: float) -> int:
    """Highest video bitrate that keeps the file under Telegram's 20 MB limit."""
    kbps = MAX_BYTES * 8 / max(total, 1) / 1000 * 0.9 - 128
    return int(max(600, min(3000, kbps)))


def render(data: dict, audio: Path, workdir: Path) -> Path:
    from playwright.sync_api import sync_playwright

    workdir.mkdir(parents=True, exist_ok=True)
    total = data["duration"]
    frames = int(total * config.FPS) + 1
    out = workdir / "final.mp4"
    kbps = _video_kbps(total)
    cmd = [
        "ffmpeg", "-nostdin", "-y", "-loglevel", "error",
        "-f", "image2pipe", "-framerate", str(config.FPS), "-c:v", "mjpeg", "-i", "-",
        "-i", str(audio),
        "-map", "0:v", "-map", "1:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "21",
        "-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "128k",
        "-t", f"{total:.3f}", "-movflags", "+faststart", str(out),
    ]
    print(f"  rendering {frames} frames ({total:.1f} s) at up to {kbps} kbps", flush=True)
    started = time.time()
    with sync_playwright() as p:
        browser = _launch(p)
        page = browser.new_page(viewport={"width": config.WIDTH, "height": config.HEIGHT})
        page.goto(HTML.resolve().as_uri())
        page.evaluate("d => setup(d)", data)
        enc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for i in range(frames):
                url = page.evaluate(
                    "t => { frame(t); return document.getElementById('c').toDataURL('image/jpeg', 0.92); }",
                    i / config.FPS,
                )
                enc.stdin.write(base64.b64decode(url.split(",", 1)[1]))
                if i and i % (config.FPS * 10) == 0:
                    print(f"  {i}/{frames} frames, {time.time() - started:.0f} s", flush=True)
            enc.stdin.close()
            err = enc.stderr.read().decode(errors="replace")
            if enc.wait(timeout=600) != 0:
                raise RuntimeError(f"ffmpeg failed while encoding:\n{err[-2000:]}")
        finally:
            if enc.poll() is None:
                enc.kill()
            browser.close()
    print(f"  rendered in {time.time() - started:.0f} s, {out.stat().st_size / 1e6:.1f} MB", flush=True)

    while out.stat().st_size > MAX_BYTES and kbps > 600:  # rare: shrink further
        kbps = int(kbps * 0.7)
        smaller = workdir / "smaller.mp4"
        run(["ffmpeg", "-y", "-i", str(out), "-c:v", "libx264", "-b:v", f"{kbps}k",
             "-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k", "-c:a", "copy",
             "-movflags", "+faststart", str(smaller)])
        smaller.replace(out)
    return out


def build(audio: Path, plan: dict, workdir: Path) -> Path:
    """audio: the finished soundtrack (voice, already cleaned, with music)."""
    data = timeline(plan, duration(audio))
    return render(data, audio, workdir)
