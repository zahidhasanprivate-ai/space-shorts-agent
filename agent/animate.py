"""Animated explainer videos: scenes drawn in a headless browser, frame by frame, plus your voice.

The scene plan (which picture, which number, which label for each part of the script) comes from
writer.storyboard(). The drawing code is agent/anim/scene.html.
"""
from __future__ import annotations

import base64
import hashlib
import json
import queue
import random
import re
import subprocess
import threading
import time
from pathlib import Path

from . import config
from .video import duration, run

HTML = Path(__file__).with_name("anim") / "scene.html"
# the channel logo, with a transparent background: anim/logo.png for Orbit Tales, anim/logo_<channel>.png
# for the others (no logo file: the channel name is shown in its place)
LOGO = HTML.with_name("logo.png" if config.CHANNEL == "orbit_bn" else f"logo_{config.CHANNEL}.png")
PAGE = HTML.resolve().as_uri() + f"?lang={config.LANG}" + ("&wide=1" if config.WIDE else "")
SENTENCE_END = "।?!."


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


def _plain(word: str) -> str:
    return re.sub(r"[^\w\u0980-\u09ff]", "", str(word).lower())


def cue_words(s: dict, words: list) -> None:
    """s["cues"]: the second of the scene at which each part of its drawing is spoken of; s["vat"]: when
    its number is said. The storyboard names the words ("on"); a part without one is left to the drawing."""
    if s["type"] not in ("explain", "shot", "footage"):
        return
    said, d = [_plain(w["w"]) for w in words], s["end"] - s["start"]

    def when(phrase, after=0):
        want = [x for x in map(_plain, str(phrase or "").split()) if x]
        for k in range(after, len(said)):
            if want and said[k:k + len(want)] == want or want and len(want[0]) > 3 and said[k].startswith(want[0]):
                return k
        return None

    def second(k):
        return round(min(max(0.15, words[k]["s"] - s["start"] - 0.1), max(0.15, d - 1.0)), 2)

    on = s.get("on") or []
    if s.get("value") and s["type"] != "explain":
        k = when(on[0]) if on else None
        if k is None:
            k = next((j for j, w in enumerate(said) if re.search(r"[0-9০-৯]", w)), None)
        if k is not None:
            s["vat"] = second(k)
        return
    if not on and not s.get("items"):
        return
    parts = len(s.get("items") or s.get("labels") or on)
    cues, after = [], 0
    for i in range(parts):
        k = when(on[i], after) if i < len(on) else None
        if k is None and s.get("items"):  # the words of the part itself
            k = when(str(s["items"][i].get("text", "")).split(" ")[0], after)
        cues.append(None if k is None else second(k))
        after = after if k is None else k + 1
    if any(c is not None for c in cues):  # parts without a word come between their neighbours
        for i, c in enumerate(cues):
            if c is None:
                left = cues[i - 1] if i else 0.3
                gap = next((j for j in range(i, parts) if cues[j] is not None), None)
                right = cues[gap] if gap is not None else max(left, d - 1.0)
                cues[i] = round(left + (right - left) / ((gap if gap is not None else parts) - i + 1), 2) if i else round(min(0.3, right), 2)
        if s.get("show") not in ("meter", "particles", "forces", "share", None):
            cues[0] = min(cues[0], 0.4)  # never an empty screen
        s["cues"] = cues


def timeline(plan: dict, total: float) -> dict:
    """Place every scene at the moment its part of the script is spoken."""
    script = plan["script"]
    words = plan.get("words") or word_times(script, total)
    scenes = [dict(s, idx=i) for i, s in enumerate(plan["scenes"])]
    counts = [max(1, len(str(s.get("say", "")).split())) for s in scenes]
    n = len(words)
    starts, cum = [], 0
    for c in counts:
        idx = min(n - 1, round(cum / sum(counts) * n))
        starts.append(0.0 if not starts else words[idx]["s"] - 0.15)
        cum += c
    cum = 0
    for i, s in enumerate(scenes):
        s["start"] = max(0.0, starts[i])
        s["end"] = starts[i + 1] if i + 1 < len(scenes) else total
        first, cum = round(cum / sum(counts) * n), cum + counts[i]
        cue_words(s, words[max(0, first - 1):round(cum / sum(counts) * n) + 1])
    for s, after in zip(scenes, scenes[1:]):  # a drawing stays a moment after its last part has appeared
        if s["type"] == "explain" and s.get("cues"):
            more = min(0.9 - (s["end"] - s["start"] - max(s["cues"])), 0.25 * (after["end"] - after["start"]), 0.6)
            if more > 0.05:
                s["end"] = after["start"] = s["end"] + more
                if after.get("cues"):
                    after["cues"] = [max(0.05, c - more) for c in after["cues"]]
    return {
        "duration": total,
        "brand": config.CHANNEL_NAME,
        "scenes": scenes,
        "captions": caption_groups(words, 9, 46) if config.WIDE else caption_groups(words),
    }


# ---------- rendering ----------

def save_thumbnail(page, thumb: dict, dest: Path) -> Path:
    url = page.evaluate(
        "th => { thumbnail(th); return document.getElementById('c').toDataURL('image/jpeg', 0.93); }",
        thumb,
    )
    dest.write_bytes(base64.b64decode(url.split(",", 1)[1]))
    print(f"  thumbnail saved ({dest.stat().st_size / 1e3:.0f} kB)", flush=True)
    return dest


def _logo_url() -> str | None:
    if LOGO.exists():
        return "data:image/png;base64," + base64.b64encode(LOGO.read_bytes()).decode()
    return None


def thumbnail(thumb: dict, dest: Path, extra: dict | None = None) -> Path:
    """Draw only the thumbnail (for a video that was made earlier)."""
    from playwright.sync_api import sync_playwright

    dest.parent.mkdir(parents=True, exist_ok=True)
    from . import imagery

    data = {"duration": 10, "scenes": [], "captions": [], "brand": config.CHANNEL_NAME, "logo": _logo_url(), "cinema": True, **(extra or {})}
    names = {str(v) for v in [thumb.get("body"), *(thumb.get("scene") or {}).values()]} & set(imagery.TEXTURES)
    if names:
        data["textures"] = imagery.planet_textures(names)
    with sync_playwright() as p:
        browser = _launch(p)
        try:
            page = browser.new_page(viewport={"width": config.WIDTH, "height": config.HEIGHT})
            page.goto(PAGE)
            page.evaluate("d => setup(d)", data)
            return save_thumbnail(page, thumb, dest)
        finally:
            browser.close()


# the 3D shots are drawn by WebGL; GitHub's machines have no graphics card, so in software
GL_ARGS = ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"]
RENDER_BUDGET = 1080  # seconds the drawing may take
BUILT = ("explain", "bars", "number", "list", "steps", "timeline")  # agent/anim/explain3d.js builds these in 3D
WORKERS = 4  # browsers drawing at the same time, each its own pieces of the video


def _launch(p):
    try:
        return p.chromium.launch(args=GL_ARGS)
    except Exception as e:  # no bundled Chromium (e.g. on a laptop): use installed Chrome
        print(f"  bundled Chromium not available ({str(e)[:80]}); trying Chrome", flush=True)
        return p.chromium.launch(channel="chrome", args=GL_ARGS)


def _max_bytes() -> int:
    """Telegram bots may send 50 MB. (They can only download 20 MB back, so the file that goes to
    YouTube is kept with the GitHub run, see flow._finished_video.)"""
    return 1_900_000_000 if config.WIDE else 47_000_000  # a long video goes to you as a smaller copy


def _video_kbps(total: float) -> int:
    """Highest video bitrate that keeps the file under the size limit."""
    kbps = _max_bytes() * 8 / max(total, 1) / 1000 * 0.93 - 160
    return int(max(600, min(9000 if config.WIDE else 3000, kbps)))


GRAB = ("async ([t, m]) => { await setFootage(m); frame(t);"
        " return document.getElementById('c').toDataURL('image/jpeg', 0.93); }")


def _fit_detail(page, data: dict, clips: dict, frames: int) -> float:
    """Draw some frames to see how long the video will take; the sharpest 3D that fits the time."""
    if not data.get("cinema") and not any(s["type"] == "shot" for s in data["scenes"]):
        return 0.75
    times = [data["duration"] * (i + 0.5) / 16 for i in range(16)]
    for scale in (1.0, 0.85, 0.72, 0.6, 0.5):
        page.evaluate("k => S3.setup({scale: k})", scale)
        for turn in range(2):  # the first time, the shaders are still being prepared
            started = time.time()
            for t in times:
                page.evaluate(GRAB, [t, _footage_now(data, clips, t)])
        each = (time.time() - started) / len(times)
        total = frames * each / 2.2  # four browsers on four cores are a little over twice as fast as one
        print(f"  3D detail {scale}: {each:.2f} s per frame, about {total / 60:.0f} min", flush=True)
        if total <= RENDER_BUDGET:
            break
    return scale


def _footage_now(data: dict, clips: dict, t: float) -> dict:
    """Data URLs of the footage frames to show at time t, by scene index."""
    out = {}
    for idx, frames in clips.items():
        s = data["scenes"][idx]
        if not frames or not (s["start"] - 0.001 <= t < s["end"] + 0.6):
            continue
        k = int((t - s["start"]) * config.FPS)
        period = max(1, 2 * len(frames) - 2)  # play forwards, then backwards, if the clip is short
        k %= period
        if k >= len(frames):
            k = period - k
        out[str(idx)] = "data:image/jpeg;base64," + base64.b64encode(frames[k].read_bytes()).decode()
    return out


def _draw_piece(page, data: dict, clips: dict, first: int, last: int, dest: Path) -> None:
    """Frames first..last-1 as a nearly lossless piece of video."""
    enc = subprocess.Popen(
        ["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", str(config.FPS),
         "-c:v", "mjpeg", "-i", "-", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv420p",
         "-threads", "1", str(dest)], stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(first, last):
            t = i / config.FPS
            url = page.evaluate(GRAB, [t, _footage_now(data, clips, t)])
            enc.stdin.write(base64.b64decode(url.split(",", 1)[1]))
        enc.stdin.close()
        err = enc.stderr.read().decode(errors="replace")
        if enc.wait(timeout=300) != 0:
            raise RuntimeError(f"ffmpeg failed while encoding:\n{err[-2000:]}")
    finally:
        if enc.poll() is None:
            enc.kill()


def render(data: dict, audio: Path, workdir: Path, clips: dict | None = None) -> Path:
    from playwright.sync_api import sync_playwright

    from . import checks

    workdir.mkdir(parents=True, exist_ok=True)
    total = data["duration"]
    frames = int(total * config.FPS) + 1
    out = workdir / "final.mp4"
    kbps = _video_kbps(total)
    print(f"  rendering {frames} frames ({total:.1f} s) at up to {kbps} kbps", flush=True)
    started = time.time()
    clips = clips or {}

    def open_page(p):
        browser = _launch(p)
        page = browser.new_page(viewport={"width": config.WIDTH, "height": config.HEIGHT})
        page.on("console", lambda m: print(f"  page: {m.text[:300]}", flush=True))
        page.goto(PAGE)
        page.evaluate("d => setup(d)", data)
        return browser, page

    with sync_playwright() as p:
        browser, page = open_page(p)
        try:
            data["gl_scale"] = _fit_detail(page, data, clips, frames)
            if data.get("thumbnail"):
                save_thumbnail(page, data["thumbnail"], workdir / "thumbnail.jpg")
                if data.get("thumbnail2"):
                    save_thumbnail(page, data["thumbnail2"], workdir / "thumbnail2.jpg")
        finally:
            browser.close()

    # short pieces, so that no browser is left with all the slow scenes
    size = config.FPS * 6
    pieces = [(n, i, min(frames, i + size)) for n, i in enumerate(range(0, frames, size))]
    todo, done, errors = queue.Queue(), [], []
    for piece in pieces:
        todo.put(piece)

    def worker():
        try:
            with sync_playwright() as p:
                browser, page = open_page(p)
                try:
                    while not errors:
                        try:
                            n, first, last = todo.get_nowait()
                        except queue.Empty:
                            return
                        piece = workdir / f"piece{n:03d}.mkv"
                        _draw_piece(page, data, clips, first, last, piece)
                        if any(what == "black" for what, _ in checks.broken_picture(piece)):  # a picture that didn't load
                            print(f"  piece {n} has black frames: drawing it again", flush=True)
                            _draw_piece(page, data, clips, first, last, piece)
                        done.append(last - first)
                        print(f"  {sum(done)}/{frames} frames, {time.time() - started:.0f} s", flush=True)
                finally:
                    browser.close()
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(min(WORKERS, len(pieces)))]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    if errors:
        raise RuntimeError(f"drawing the video failed: {errors[0]}") from errors[0]
    print(f"  drawn in {time.time() - started:.0f} s", flush=True)
    parts = workdir / "pieces.txt"
    parts.write_text("".join(f"file 'piece{n:03d}.mkv'\n" for n, _, _ in pieces))
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(parts), "-i", str(audio),
         "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
         "-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k", "-pix_fmt", "yuv420p", "-r", str(config.FPS),
         "-c:a", "aac", "-b:a", "256k" if config.WIDE else "160k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(out)], timeout=1800)
    for n, _, _ in pieces:
        (workdir / f"piece{n:03d}.mkv").unlink(missing_ok=True)
    print(f"  rendered in {time.time() - started:.0f} s, {out.stat().st_size / 1e6:.1f} MB", flush=True)

    while out.stat().st_size > _max_bytes() and kbps > 600:  # rare: shrink further
        kbps = int(kbps * 0.7)
        smaller = workdir / "smaller.mp4"
        run(["ffmpeg", "-y", "-i", str(out), "-c:v", "libx264", "-b:v", f"{kbps}k",
             "-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k", "-c:a", "copy",
             "-movflags", "+faststart", str(smaller)])
        smaller.replace(out)
    return out


# ---------- sound effects ----------
# Each effect is made by ffmpeg from sine waves and noise, so there is nothing to download. Every
# video gets one of several kits, in its own key, and the whooshes inside a video differ too.
PENTATONIC = (0, 3, 5, 7, 10, 12, 15)


def _tone(partials: list, decay: float, length: float, attack: float = 400.0) -> str:
    waves = "+".join(f"{g:.3f}*sin(2*PI*{f:.2f}*t)*exp(-{decay * d:.2f}*t)" for f, g, d in partials)
    return f"aevalsrc='({waves})*(1-exp(-{attack:.0f}*t))':s=48000:d={length}"


def sound(kit: int, name: str, k: int, root: float) -> tuple:
    """(ffmpeg source, filters) of one effect. k: which of its versions; root: the video's key in Hz."""
    note = root * 2 ** (PENTATONIC[(k * 2 + kit) % len(PENTATONIC)] / 12)
    noise = lambda colour, d, amp=0.9: f"anoisesrc=color={colour}:duration={d}:amplitude={amp}:seed={17 * kit + 5 * k + 3}"
    if name == "whoosh":
        d, low, high, peak = [(0.9, 300, 5000, 0.5), (0.7, 150, 2200, 0.6), (1.1, 700, 9000, 0.45), (0.8, 90, 1200, 0.55),
                              (0.55, 1200, 11000, 0.35)][(k + kit) % 5]
        return (noise("pink", d), f"highpass=f={low},lowpass=f={high},afade=t=in:d={d * peak:.2f}:curve=exp,"
                f"afade=t=out:st={d * peak:.2f}:d={d * (1 - peak):.2f},aecho=0.6:0.5:{30 + 15 * k}:0.25,volume=1.1")
    if name == "swish":  # a fast camera whip
        return noise("white", 0.32, 0.6), f"bandpass=f={1800 + 700 * k}:t=h:w=2200,afade=t=in:d=0.12,afade=t=out:st=0.14:d=0.18"
    if name == "air":  # barely there, under a soft dissolve
        return noise("pink", 1.2, 0.5), f"bandpass=f={500 + 200 * k}:t=h:w=700,afade=t=in:d=0.6,afade=t=out:st=0.6:d=0.6,volume=0.7"
    if name == "boom":
        f, drop, decay = [(55, 70, 4), (42, 40, 2.6), (65, 110, 6), (48, 25, 3.2)][kit % 4]
        return (f"aevalsrc='0.9*sin(2*PI*({f}+{drop}*exp(-12*t))*t)*exp(-{decay}*t)+0.2*(random(0)-0.5)*exp(-18*t)':s=48000:d=1.8",
                "lowpass=f=700,afade=t=out:st=1.4:d=0.4,volume=1.5")
    if name == "blast":
        return ("aevalsrc='0.9*sin(2*PI*(45+90*exp(-8*t))*t)*exp(-2.2*t)+0.6*(random(0)-0.5)*exp(-3*t)':s=48000:d=3",
                "lowpass=f=1400,aecho=0.7:0.6:120|260:0.4|0.25,volume=1.6")
    if name == "riser":
        if kit % 2:
            return noise("pink", 1.2), "highpass=f=400,afade=t=in:d=1.1:curve=exp,afade=t=out:st=1.1:d=0.1,volume=0.9"
        return (f"aevalsrc='0.22*(sin(2*PI*({root / 2:.1f}*t+{root / 5:.1f}*t*t))+0.5*sin(2*PI*({root:.1f}*t+{root / 2.5:.1f}*t*t)))*t/1.2':s=48000:d=1.2",
                "afade=t=out:st=1.05:d=0.15,volume=0.9")
    if name == "rumble":
        return noise("brown", 6), "lowpass=f=180,tremolo=f=9:d=0.3,afade=t=in:d=0.6,afade=t=out:st=5:d=1,volume=1.3"
    if name == "zip":  # something moving in
        if kit % 2:
            return noise("pink", 0.5), f"bandpass=f={900 + 300 * k}:t=h:w=900,afade=t=in:d=0.2,afade=t=out:st=0.2:d=0.3,volume=1.1"
        return _tone([(note, 0.3, 1), (note * 1.5, 0.16, 1.4)], 7, 0.6, 18), "aecho=0.6:0.5:60:0.3,volume=0.8"
    if name == "tick":
        return [(f"aevalsrc='0.6*sin(2*PI*1900*t)*exp(-90*t)':s=48000:d=0.06", "volume=0.7"),
                (f"aevalsrc='0.7*sin(2*PI*820*t)*exp(-70*t)+0.2*(random(0)-0.5)*exp(-200*t)':s=48000:d=0.08", "volume=0.9"),
                ("aevalsrc='0.6*(random(0)-0.5)*exp(-160*t)':s=48000:d=0.05", "highpass=f=1500,volume=1.1"),
                (f"aevalsrc='0.5*sin(2*PI*{root * 4:.0f}*t)*exp(-60*t)':s=48000:d=0.08", "volume=0.7")][kit % 4]
    if name == "pop":  # a label or card landing
        return [(_tone([(note / 2, 0.8, 1), (note, 0.2, 2)], 22, 0.3), "lowpass=f=1200,volume=1.2"),               # felt thud
                (_tone([(note * 2, 0.5, 1), (note * 8, 0.12, 3)], 14, 0.5), "aecho=0.5:0.4:70:0.2,volume=0.8"),       # marimba
                (_tone([(note * 2, 0.35, 1), (note * 3, 0.25, 1)], 30, 0.2), "volume=0.8"),                           # soft blip
                ("aevalsrc='0.7*sin(2*PI*(400*t+1500*t*t))*exp(-26*t)':s=48000:d=0.25", "volume=0.8"),                # bubble
                ][kit % 4]
    # chime: something worth noticing
    return [(_tone([(note * 2, 0.35, 1), (note * 4.0, 0.18, 1.6), (note * 5.4, 0.1, 2.4)], 2.6, 2.2), "aecho=0.7:0.6:90|180:0.3|0.2,volume=0.7"),
            (_tone([(note * 2, 0.4, 1), (note * 3, 0.15, 1.5), (note * 6, 0.05, 3)], 3.5, 1.8, 60), "aecho=0.7:0.6:130|260:0.35|0.25,volume=0.7"),
            (_tone([(note, 0.4, 1), (note * 1.5, 0.3, 1), (note * 2, 0.25, 1)], 2.2, 2.4, 12), "aecho=0.7:0.6:200|340:0.3|0.2,volume=0.7"),
            (_tone([(note * 4, 0.25, 1), (note * 8.1, 0.12, 2)], 4.5, 1.5), "aecho=0.7:0.6:110|230:0.35|0.25,volume=0.6")][kit % 4]


# how loud each effect's peak is, in dB, whichever kit it comes from
PEAK = {"whoosh": -9, "swish": -11, "air": -18, "boom": -4, "blast": -2, "riser": -11, "rumble": -9, "zip": -14,
        "tick": -17, "pop": -11, "chime": -13}
AMBIENCE_DB = -37  # average loudness of the place's sound, far under the voice


def _volume(path: Path, what: str) -> float:
    """"max" or "mean" volume of a file, in dB."""
    proc = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                          capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    found = re.search(what + r"_volume: (-?[\d.]+) dB", proc.stderr)
    return float(found.group(1)) if found else 0.0


def make_effect(kit: int, name: str, k: int, root: float, dest: Path) -> Path:
    src, af = sound(kit, name, k, root)
    raw = dest.with_name("raw_" + dest.name)
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", src, "-af", af, "-ar", "48000", "-ac", "2", "-c:a", "pcm_f32le", str(raw)])
    gain = min(60.0, PEAK[name] - _volume(raw, "max"))
    run(["ffmpeg", "-y", "-i", str(raw), "-af", f"volume={gain:.2f}dB", str(dest)])
    return dest


def make_ambience(setting: str, seconds: float, seed: int, dest: Path) -> Path | None:
    if setting not in AMBIENCE:
        return None
    colour, af = AMBIENCE[setting]
    raw = dest.with_name("raw_" + dest.name)
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"anoisesrc=color={colour}:sample_rate=48000:duration={seconds:.2f}:amplitude=0.6:seed={seed + 1}",
         "-af", af, "-ac", "2", "-c:a", "pcm_f32le", str(raw)], timeout=300)
    gain = min(60.0, AMBIENCE_DB - _volume(raw, "mean"))
    run(["ffmpeg", "-y", "-i", str(raw), "-af",
         f"volume={gain:.2f}dB,afade=t=in:d=2,afade=t=out:st={max(0, seconds - 3):.2f}:d=3", str(dest)], timeout=300)
    return dest


# quiet sound of the place under an Earth story
AMBIENCE = {
    "ocean": ("brown", "lowpass=f=900,tremolo=f=0.12:d=0.75,volume=0.50"),
    "storm": ("white", "highpass=f=700,lowpass=f=7000,tremolo=f=0.2:d=0.25,volume=0.06"),
    "ice": ("pink", "bandpass=f=520:t=h:w=380,tremolo=f=0.15:d=0.7,volume=0.40"),
    "desert": ("pink", "bandpass=f=420:t=h:w=300,tremolo=f=0.13:d=0.7,volume=0.40"),
    "sky": ("pink", "bandpass=f=600:t=h:w=500,tremolo=f=0.11:d=0.6,volume=0.24"),
    "fire": ("brown", "lowpass=f=260,tremolo=f=3.1:d=0.35,volume=0.70"),
    "forest": ("pink", "highpass=f=900,lowpass=f=5000,tremolo=f=0.17:d=0.6,volume=0.07"),
    "cave": ("brown", "lowpass=f=220,tremolo=f=0.1:d=0.5,aecho=0.8:0.7:600|1100:0.4|0.3,volume=0.50"),
}

TRANSITION_SOUNDS = {"push": ("whoosh", -3), "rise": ("whoosh", -4), "zoom": ("whoosh", -2), "whip": ("swish", -4),
                     "wipe": ("whoosh", -4), "iris": ("air", 0), "blinds": ("swish", -8), "cut": ("whoosh", -9), "fade": ("air", -4), "dip": ("boom", -8)}
TRANSITION_SETS = [("push", "zoom"), ("whip", "wipe"), ("rise", "iris"), ("zoom", "rise"), ("push", "iris"),
                   ("whip", "rise"), ("wipe", "zoom")]


def transitions(scenes: list, variant: int, calm: bool = False) -> None:
    """Choose how each scene takes over. As in edited documentaries: mostly clean cuts and dissolves
    between real pictures, and two showier moves per video where the story changes gear."""
    rnd = random.Random(variant * 31 + 7)
    special = TRANSITION_SETS[variant % len(TRANSITION_SETS)]
    last = ""
    for i, s in enumerate(scenes):
        if i == 0:
            continue
        if not calm:  # like the best science Shorts: plain cuts, now and then a move that fits the story
            if s.get("g0") is not None and s["g0"] == scenes[i - 1].get("g0"):
                s["tr"] = "go_on"  # the same shot simply continues
            else:
                s["tr"] = last = rnd.choices(["cut", "fade", "zoom", "whip"], [10, 2, 2 if last != "zoom" else 0, 1 if last != "whip" else 0])[0]
            continue
        real = s["type"] == "footage" and scenes[i - 1]["type"] == "footage"
        if calm:
            name = "fade"
        elif i == len(scenes) - 1:
            name = "dip"
        elif real:
            name = rnd.choices(["cut", "fade", special[0]], [5, 2, 2])[0]
        else:
            name = rnd.choices([special[0], special[1], "fade", "cut"], [4, 4, 2, 1])[0]
        if name == last and name in special:
            name = special[1] if name == special[0] else special[0]
        s["tr"] = last = name


def sound_events(data: dict) -> list:
    """(time, sound, gain in dB) for everything that happens on screen."""
    ev = []

    def add(t, name, db=0.0):
        ev.append((t, name, db))

    # the logo arrives in its corner, each video in its own way
    for at, name, db in LOGO_SOUNDS[data.get("logo_style", 0) % LOGO_STYLES] if not data.get("logo_still") else ():
        add(at, name, db)
    for i, s in enumerate(data["scenes"]):
        t0, d, kind = s["start"], s["end"] - s["start"], s["type"]
        if s.get("tr") in TRANSITION_SOUNDS:
            name, db = TRANSITION_SOUNDS[s["tr"]]
            add(max(0.0, t0 - 0.1), name, db)
        if s.get("value") and kind != "explain":
            at = t0 + s.get("vat", 0.25)
            for k in range(6):
                add(at + 0.05 + k * 0.13, "tick", -6)
            add(at + 1.0, "boom", -8)
        if s.get("mark"):
            add(t0 + 0.4, "pop", -2)
        if kind == "shot":
            if s["tr"] == "go_on" if "tr" in s else False:
                continue
            shot, g = s["shot"], s.get("g1", s["end"]) - t0
            if shot == "explosion":
                at = min(1.7, g * 0.4)
                add(t0 + max(0, at - 1.2), "riser")
                add(t0 + at, "blast")
            elif shot == "impact":
                at = min(2.6, g * 0.55)
                add(t0 + max(0, at - 1.2), "riser", -2)
                add(t0 + at, "blast", -2)
            elif shot in ("travel", "volcano", "black_hole", "hurricane"):
                add(t0, "rumble", -2 if shot == "travel" else -5)
            elif shot == "globe":
                add(t0 + min(2.6, g * 0.6) * 0.8, "pop")
            elif shot == "country":
                n, cues = len(s.get("lands") or [0]), s.get("cues") or []
                for k in range(n):
                    a = t0 + (max(cues[k] - 0.9 if k < len(cues) else 0, k * min(d / n, 2.2)) if k else 0)
                    dive = 1.5 if k else min(2.5, d * 0.46 / n)
                    add(a + 0.1, "whoosh", -4)
                    add(a + dive * 0.72, "boom", -5)
                    add(a + dive * 0.8, "zip", -8)
            elif shot in ("compare", "gravity", "layers"):
                add(t0 + 0.4, "riser", -8)
            elif shot in ("orbit", "system", "helix", "distance"):
                add(t0 + 0.2, "zip", -6)
            else:
                add(t0 + 0.1, "air", -2)
        elif kind == "explain":
            show, parts = s["show"], len(s.get("items") or [0, 0])
            cues = s.get("cues") or [0.35 + k * max(0.7, (d - 1) / parts) for k in range(parts)]
            if show in ("meter", "share", "times", "clock"):
                add(t0 + cues[0], "pop", -4)
                for k in range(8):
                    add(t0 + cues[-1] + k * 0.15, "tick", -5)
                add(t0 + cues[-1] + 1.3, "boom", -6)
            elif show in ("particles", "forces"):
                add(t0 + cues[0], "zip", -6)
                add(t0 + cues[-1], "riser", -6)
            else:
                for k, c in enumerate(cues):
                    add(t0 + c, "pop", -3)
                    if k and show in ("chain", "cycle", "history", "evolve", "depth", "ladder"):
                        add(t0 + c - 0.25, "whoosh", -12)
                if show == "terrain":
                    add(t0 + 0.3, "rumble", -4)
                    if s.get("kind") in ("erupt", "quake"):
                        add(t0 + 0.5 * d, "blast", -6)
                if show == "flow":
                    add(t0 + cues[-1], "air", -2)
        elif kind == "hook":
            add(t0 + 0.15, "boom", -4)
            add(t0 + 0.8, "chime", -6)
        elif kind in ("body", "outro"):
            add(t0 + 0.1, "zip", -4)
            add(t0 + 0.85, "chime", -8)
            if kind == "body":
                add(t0 + (1.3 if s.get("measure") else 0.8), "pop")
            else:
                add(t0 + 0.8, "pop")
        elif kind == "number":
            for k in range(10):
                add(t0 + 0.1 + k * 0.12, "tick", -4)
            add(t0 + 1.3, "boom")
            add(t0 + 1.3, "chime", -6)
        elif kind == "distance":
            add(t0, "zip", -4)
            add(t0 + 1.5, "pop")
            add(t0 + 1.8, "zip", -6)
        elif kind == "compare":
            add(t0 + 0.8, "riser", -4)
            add(t0 + 1.7, "boom")
            add(t0 + 2.0, "pop")
        elif kind == "bars":
            for k in range(len(s.get("items") or [])):
                add(t0 + 0.4 + k * 0.6, "zip", -6)
                add(t0 + 1.0 + k * 0.6, "pop", -2)
        elif kind == "travel":
            add(t0, "rumble", -2)
            add(t0 + 0.6, "pop")
        elif kind == "list":
            items = s.get("items") or []
            span = max(0.8, (d - 0.8) / max(1, len(items)))
            for k in range(len(items)):
                add(t0 + 0.4 + k * span, "whoosh", -8)
                add(t0 + 0.5 + k * span, "pop")
        elif kind == "orbit":
            add(t0 + 0.4, "zip", -4)
            add(t0 + 1.0, "pop")
        elif kind == "explosion":
            add(t0 + 0.2, "riser")
            add(t0 + 1.4, "blast")
            add(t0 + 2.0, "pop")
        elif kind == "victory":
            add(t0 + 0.4, "chime", -6)
            if s.get("shot") == "greeting":
                add(t0 + 1.0, "chime", -4)
        elif kind == "footage":
            if not data.get("cinema"):
                add(t0 + 0.05, "zip", -4)
                add(t0 + 0.4, "chime", -10)
            if s.get("label"):
                add(t0 + 0.4, "pop", -6)
        elif kind == "diagram":
            add(t0 + 0.1, "zip", -4)
            labels = s.get("labels") or []
            span = max(0.8, (d - 1.2) / max(1, len(labels)))
            for k in range(len(labels)):
                add(t0 + 0.8 + k * span, "zip", -8)
                add(t0 + 1.4 + k * span, "pop")
        elif kind == "steps":
            steps = s.get("steps") or []
            span = max(0.9, (d - 0.8) / max(1, len(steps)))
            for k in range(len(steps)):
                add(t0 + 0.4 + k * span, "pop")
                if k:
                    add(t0 + 0.1 + k * span, "whoosh", -10)
        elif kind == "timeline":
            add(t0, "riser", -8)
            items = s.get("items") or []
            span = max(0.7, (d - 1.0) / max(1, len(items)))
            for k in range(len(items)):
                add(t0 + 0.5 + k * span, "tick", -2)
                add(t0 + 0.55 + k * span, "pop", -3)
        elif kind == "zoom":
            n = max(1, len(s.get("items") or []))
            for k in range(n - 1):
                add(t0 + d / n * (k + 0.62), "whoosh", -3)
            add(t0 + 0.3, "pop")
    if data.get("end_card"):
        e = data["end_card"]
        add(e - 0.3, "whoosh")
        add(e + 0.15, "boom", -3)
        add(e + 0.2, "chime")
        add(e + 1.1, "pop")
    ev = sorted((t, n, db) for t, n, db in ev if 0 <= t < data["duration"] - 0.2)
    # not more than two sounds at once, and no string of the same little sound: less is more
    kept = []
    for t, n, db in ev:
        if n in ("pop", "chime", "zip", "boom") and (
                sum(1 for a, _, _ in kept[-4:] if t - a < 0.45) >= 2 or any(b == n and t - a < 0.8 for a, b, _ in kept[-4:])):
            continue
        kept.append((t, n, db))
    return kept


def add_effects(audio: Path, data: dict, workdir: Path) -> Path:
    events = sound_events(data)
    if not events or config.SFX_DB <= -60:
        return audio
    variant = int(data.get("style") or 0)
    root = 220 * 2 ** (((variant * 5) % 12) / 12)  # every video in its own key
    count, named = {}, []
    for t, name, db in events:  # the versions of a sound take turns
        count[name] = count.get(name, -1) + 1
        named.append((t, f"{name}{count[name] % 3}", db))
    events = named
    files = {}
    for name in sorted({n for _, n, _ in events}):
        files[name] = make_effect(variant % 4, name[:-1], int(name[-1]), root, workdir / f"sfx_{name}.wav")
    names = list(files)
    inputs = ["-i", str(audio)]
    for name in names:
        inputs += ["-i", str(files[name])]
    counts = {n: sum(1 for _, x, _ in events if x == n) for n in names}
    parts = []
    for i, name in enumerate(names, start=1):
        outs = "".join(f"[{name}{k}]" for k in range(counts[name]))
        parts.append(f"[{i}:a]asplit={counts[name]}{outs}" if counts[name] > 1 else f"[{i}:a]anull{outs}")
    used = {n: 0 for n in names}
    labels = []
    for j, (t, name, db) in enumerate(events):
        ms = int(t * 1000)
        parts.append(f"[{name}{used[name]}]adelay={ms}|{ms},volume={db}dB[e{j}]")
        used[name] += 1
        labels.append(f"[e{j}]")
    gain = 10 ** (config.SFX_DB / 20)
    parts.append("".join(labels) + f"amix=inputs={len(labels)}:normalize=0,volume={gain:.3f}[fx]")
    place = make_ambience(data.get("setting"), data["duration"], variant, workdir / "ambience.wav") if config.TOPIC == "earth" else None
    if place:
        inputs += ["-i", str(place)]
    parts.append(f"[0:a][fx]{f'[{len(names) + 1}:a]' if place else ''}amix=inputs={3 if place else 2}:normalize=0:"
                 "duration=first,alimiter=limit=0.95[out]")
    out = workdir / "with_effects.wav"
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(parts), "-map", "[out]",
         "-ar", "48000", "-ac", "2", str(out)], timeout=300)
    from . import checks

    if checks.sound_problem(out):  # an effect jumps out: the loud places are held down
        calm = workdir / "calmer.wav"
        run(["ffmpeg", "-y", "-i", str(out), "-af", "acompressor=threshold=-16dB:ratio=6:attack=5:release=250,alimiter=limit=0.8",
             "-ar", "48000", "-ac", "2", str(calm)], timeout=300)
        return calm
    return out


END_CARD = 2.6
THUMB_LAYOUTS = 6
LOGO_STYLES = 8
LOGO_SOUNDS = [  # one list per logo entrance in scene.html (drawBrand)
    [(0.1, "whoosh", -4), (0.6, "pop", -4)],          # slides in from the left
    [(0.05, "zip", -6), (0.45, "boom", -8)],           # drops from the top and bounces
    [(0.0, "riser", -10), (0.7, "chime", -4)],         # spins in
    [(0.2, "zip", -4), (0.6, "pop", -6)],              # flips like a card
    [(0.3, "chime", -2), (0.35, "boom", -10)],         # flash of light
    [(0.0, "whoosh", -6), (0.55, "boom", -6)],         # shrinks down from big
    [(0.1, "tick", -4), (0.35, "tick", -4), (0.6, "tick", -4), (0.8, "chime", -6)],  # wipes in
    [(0.1, "zip", -8), (0.3, "zip", -8), (0.75, "pop", -4)],  # glitches in
]  # seconds of logo at the end, after the voice


def pad(audio: Path, dest: Path, seconds: float = END_CARD) -> Path:
    """Add silence after the voice, for the end card."""
    run(["ffmpeg", "-y", "-i", str(audio), "-af", f"apad=pad_dur={seconds}", "-ar", "48000",
         "-ac", "2", str(dest)])
    return dest


SHOT_BODIES = {"black_hole": "black_hole", "galaxy": "galaxy", "nebula": "nebula", "universe": "universe", "rocket": "travel"}


def cinematic(scenes: list) -> list:
    """Turn scenes of the older kinds (pictures with titles) into moving 3D shots. Number cards, lists
    and charts stay as they are. A journey of scale becomes one shot per object."""
    out, earth = [], config.TOPIC == "earth"

    def of(body):
        body = body or ("earth" if earth else "galaxy")
        if earth:
            return {"shot": "globe", "body": "earth"}
        return {"shot": SHOT_BODIES.get(body, "planet"), "body": body}

    for s in scenes:
        s, kind = dict(s), s["type"]
        if kind == "footage" or kind == "shot":
            pass
        elif earth and kind in ("hook", "outro"):
            if s.get("query"):
                s["type"] = "footage"
        elif kind in ("hook", "outro", "body"):
            s.update(of(s.get("body")), type="shot")
            if s.get("measure"):
                s["value"] = s["measure"]
        elif kind == "number" and s.get("body") and not earth:
            num = f"{s.get('value', 0):g}" if s.get("value", 0) < 1000 else f"{s['value']:,.0f}"
            s.update(of(s["body"]), type="shot", value=f"{num} {s.get('unit', '')}".strip())
        elif kind in ("distance", "compare", "travel", "orbit", "explosion"):
            s.update(type="shot", shot=kind)
            if kind == "travel" and s.get("speed"):
                s["value"] = s["speed"]
        elif kind == "diagram":
            s.update(of(s.get("body")), type="shot")
            if s["shot"] in ("planet", "globe"):
                s["shot"] = "layers"
        elif kind == "zoom" and s.get("items"):
            words, items = str(s.get("say", "")).split(), s["items"]
            per = max(1, len(words) // len(items))
            for i, it in enumerate(items):
                say = words[i * per:(i + 1) * per] if i < len(items) - 1 else words[i * per:]
                if say:
                    out.append(dict(of(it.get("body")), type="shot", label=it.get("label"), say=" ".join(say)))
            continue
        out.append(s)
    return out


SAME_SHOT = ("shot", "lands", "body", "center", "orbiter", "from", "to", "small", "big", "look", "lat", "lon", "victim")
SUNS = {"moon": "earth", "exoplanet": "red_star", "io": "jupiter", "europa": "jupiter", "ganymede": "jupiter", "callisto": "jupiter",
        "titan": "saturn", "enceladus": "saturn", "triton": "neptune"}


def vary(scenes: list, queries: list, style: int) -> None:
    """The last guard against the same picture again and again (the storyboard is asked to avoid it):
    another real clip of the subject on Earth channels, another kind of shot in space."""
    from .writer import repeats

    queries = [q for q in queries or [] if q.lower() not in {str(s.get("query", "")).lower() for s in scenes}]
    for turn in range(3):
        again = repeats(scenes)
        if not again:
            return
        for i in again:
            s, body = scenes[i], scenes[i].get("body") or "galaxy"
            if s["type"] == "explain":
                continue  # another drawing of the same kind is still another picture
            if queries or config.TOPIC == "earth" or s["type"] == "footage":  # something real first
                if queries and turn < 2:
                    s.update(type="footage", query=queries.pop(0), other="")
                    s.pop("shot", None)
                    continue
                if config.TOPIC == "earth":
                    continue
            solid = body not in ("galaxy", "nebula", "universe", "black_hole", "rocket")
            choices = [{"shot": "orbit", "center": SUNS.get(body, "sun"), "orbiter": body}] if solid and body not in ("sun", "red_star", "blue_star") else []
            choices += [{"shot": "gravity", "body": body, "orbiter": "asteroid"}] if solid or body == "black_hole" else []
            choices += [{"shot": "magnetic", "body": body}] if solid and body in ("sun", "earth", "jupiter", "saturn", "neutron_star", "red_star") else []
            choices += [{"shot": k} for k in ("nebula", "universe", "galaxy", "travel")]
            if turn or style % 2:
                choices = choices[1:] + choices[:1]
            for c in choices:
                trial = {k: v for k, v in s.items() if k not in (*SAME_SHOT, "query", "other", "labels", "ratio", "label")}
                trial.update(c, type="shot")
                if i not in repeats([*scenes[:i], trial, *scenes[i + 1:]]):
                    scenes[i] = trial
                    break


REAL = {"space": 0.5, "earth": 0.7}  # how much of a video shows the real thing
PLAIN = ("travel", "universe", "galaxy", "nebula", "planet", "globe", "belt", "system", "black_hole")  # the same in every video


CARDS = {"space": 0.35, "earth": 0.25}  # at most this much of a video is drawings; more of them looks like slides
ICONS = ("chain", "history", "versus", "forces", "cycle", "share")  # drawings made of small pictures: the first to go


LOOKS = {"chain": 3, "versus": 3, "share": 3, "meter": 2, "flow": 2, "cycle": 2, "bars": 2, "forces": 2, "history": 2, "evolve": 2}  # more3d.js
HEAVY = re.compile(r"\b(kg|tons?|tonnes?|grams?|pounds?|lbs?|weigh\w*|heav\w*|mass)\b|কেজি|টন|গ্রাম|ওজন|ভারী|ভর", re.I)


def looks(scenes: list, style: int) -> None:
    """Which of its drawings, which room and which camera move every explanation gets: another one in every video, and
    another one each time inside a video."""
    seen, n = {}, 0
    for s in scenes:
        if s["type"] not in BUILT or s.get("room") is not None:
            continue
        kind = {"timeline": "history", "steps": "chain", "list": "chain"}.get(s["type"]) or s.get("show") or s["type"]
        many, turn = LOOKS.get(kind, 1), seen.get(kind, 0)
        seen[kind] = turn + 1
        look = (style + turn + sum(map(ord, kind))) % many
        if kind == "versus" and look == 2 and not HEAVY.search(" ".join(f"{x.get('text', '')} {x.get('display', '')}" for x in s.get("items") or [])):
            look = (style // 3 + turn) % 2  # a balance is for what weighs something
        if kind == "meter" and (s.get("what") == "temperature" or s.get("ref_value") is None or s.get("value", 0) <= 0 or s["ref_value"] < 0):
            look = 0  # pipes cannot show degrees below zero
        if s["type"] in ("list", "steps"):
            look = 0
        s.update(look=look, room=(style * 2 + n) % 5, move=(style + n * 2) % 5)
        n += 1


def lead_in(scenes: list, queries: list) -> list:
    """A drawing whose first part is spoken late would stand empty until then: show the real thing during those words."""
    asked = {str(s.get("query", "")).lower() for s in scenes if s["type"] == "footage"}
    left = [(n / max(1, len(queries or [])), q) for n, q in enumerate(queries or []) if q.lower() not in asked]
    out = []
    for i, s in enumerate(scenes):
        words, on = str(s.get("say", "")).split(), s.get("on") or []
        plain = lambda w: re.sub(r"\W", "", str(w)).lower()
        first = next((k for k, w in enumerate(words) if on and plain(w) == plain(str(on[0]).split()[0] if str(on[0]).split() else "")), 0)
        if s["type"] == "explain" and left and first >= 5 and len(words) - first >= 4:
            place, q = min(left, key=lambda x: abs(x[0] - i / len(scenes)))
            left.remove((place, q))
            out.append({"type": "footage", "query": q, "other": "", "say": " ".join(words[:first])})
            s = dict(s, say=" ".join(words[first:]))
        out.append(s)
    return out


def more_real(scenes: list, queries: list) -> None:
    """The smaller models ask for too little real footage: put some in place of the 3D shots that look the
    same in every video. queries follow the story, so each goes to the place it belongs to."""
    asked = {str(s.get("query", "")).lower() for s in scenes if s["type"] == "footage"}
    queries = [q for q in dict.fromkeys(queries or []) if q.lower() not in asked]
    need = round(REAL.get(config.TOPIC, 0.5) * len(scenes)) - sum(s["type"] == "footage" for s in scenes)
    plain, used = [i for i, s in enumerate(scenes) if s["type"] == "shot" and s["shot"] in PLAIN and not s.get("value")], set()
    first = set()
    for i in list(plain):  # the first of each kind stays: it is about the story too
        if scenes[i]["shot"] not in first and scenes[i]["shot"] not in ("travel", "universe", "galaxy"):
            first.add(scenes[i]["shot"])
            plain.remove(i)
    drawn = [i for i, s in enumerate(scenes) if s["type"] == "explain"]
    icons = [i for i in drawn if scenes[i].get("show") in ICONS][::-1]
    over = max(0, len(drawn) - round(CARDS.get(config.TOPIC, 0.35) * len(scenes)))
    plain += icons[:over]
    for n, q in enumerate(queries):
        left = [i for i in plain if i not in used]
        if need <= 0 or not left:
            break
        i = min(left, key=lambda i: abs(i / len(scenes) - (n + 0.5) / len(queries)))
        used.add(i)
        need -= 1
        s = scenes[i]
        for key in ("shot", "label", "labels", "victim", "place", "show", "items", "on", "cues", "from", "to", "kind", "in_label", "out_label"):
            s.pop(key, None)
        s.update(type="footage", query=q, other="")
    if used:
        print(f"  real footage instead of {len(used)} 3D shots and drawings", flush=True)


def join_shots(scenes: list, style: int) -> None:
    """Neighbouring scenes with the same shot become one long take: g0-g1 is when it begins and ends."""
    n, first, seen = 0, None, {}
    for s in scenes:
        if s["type"] != "shot":
            first = None
            continue
        if first and all(s.get(k) == (first["asked"] if k == "shot" else first.get(k)) for k in SAME_SHOT) and s["end"] - first["g0"] < 11:
            s["g0"], s["v"], s["cam"] = first["g0"], first["v"], first["cam"]
            s["shot"] = first["shot"]
        else:
            n += 1
            first, s["g0"], s["v"], s["asked"] = s, s["start"], style + n, s["shot"]
            key = (s["shot"], s.get("body"))  # the same thing again: look at it in another way
            s["cam"] = seen[key] = seen.get(key, -1) + 1
            if s["shot"] == "planet" and s["cam"] and s["cam"] % 4 == 3 and s.get("body") == "neutron_star":
                s["shot"] = "magnetic"
        for x in scenes:
            if x.get("g0") == s["g0"]:
                x["g1"] = s["end"]


def pictures(data: dict, clips: dict, variant: int, plan: dict, workdir: Path) -> list:
    """Pictures for the scenes that aren't footage: s["bg"] behind the animation (blurred), s["pic"]
    filling the screen (sharp). On Earth channels they always come from the story's own footage; on
    space channels blurred footage takes turns with several photos of deep space."""
    from PIL import Image, ImageFilter

    from . import footage, imagery

    out, scenes, earth = [], data["scenes"], config.TOPIC == "earth"

    def add(img, blur: bool) -> int:
        img = img.convert("RGB")
        if blur:
            img.thumbnail((480, 860))
            img = img.filter(ImageFilter.GaussianBlur(7))
        else:
            img.thumbnail((1920, 1920))
        out.append(imagery._data_url(img))
        return len(out) - 1

    stills = []  # (scene index, picture)
    for idx in sorted(clips):
        if clips[idx]:
            try:
                stills.append((idx, Image.open(clips[idx][int(len(clips[idx]) * 0.4)])))
            except OSError:
                pass
    if earth and not stills:  # no footage found at all: at least photos of the subject
        for n, q in enumerate((plan.get("image_queries") or ["nature landscape"])[:4]):
            try:
                found = footage.photo(q, workdir / f"still{n}.jpg", set())
                if found:
                    stills.append((n * 3, Image.open(found)))
            except Exception as e:
                print(f"  no still for '{q}': {e}", flush=True)
    fill = [j for j, (i, _) in enumerate(stills) if not scenes[i].get("own")]
    if len(fill) < 3:  # too few pictures of the subject itself
        fill = list(range(len(stills)))
    sharp, soft, turn, shown = {}, {}, {}, set()

    def views(j) -> list:
        """The parts of a still that have not been on screen: (left, top, right, bottom). The scene it was
        found for shows its middle."""
        w, h = stills[j][1].size
        tall, parts = int(h * config.SHAPE), []
        if w > tall * 2:
            parts = [(int((w - tall) * x), 0, int((w - tall) * x) + tall, h) for x in (0.1, 0.9)]
        if h >= 1500 and w >= 900:  # large enough to look closer at a corner of it
            q = int(min(h * 0.5, w / config.SHAPE * 0.5))
            across = q * config.SHAPE
            parts += [(int((w - across) * x), int((h - q) * y), int((w - across) * x + across), int((h - q) * y) + q)
                      for x, y in ((0.08, 0.1), (0.92, 0.9))]
        return [v for v in parts if (j, v) not in shown]

    def fresh(i: int) -> int | None:
        """A still with something unseen left, close to scene i but not the one shown right beside it."""
        order = sorted((j for j in fill if views(j)), key=lambda j: (turn.get(j, 0), abs(stills[j][0] - i) < 2, abs(stills[j][0] - i)))
        if not order:
            return nearest(i)
        turn[order[0]] = turn.get(order[0], 0) + 1
        return order[0]

    def nearest(i: int, spread: int = 0) -> int | None:
        """The still closest to scene i that has been used least."""
        if not stills:
            return None
        order = sorted(fill, key=lambda j: (turn.get(j, 0), abs(stills[j][0] - i) + spread))
        turn[order[0]] = turn.get(order[0], 0) + 1
        return order[0]

    def pic(j, again: bool = True):
        """A still for the whole screen: a part of it that has not been seen yet, if there is one."""
        if j is None:
            return None
        left = views(j) if again else []
        view = left[0] if left else None
        if view:
            shown.add((j, view))
        if (j, view) not in sharp:
            sharp[j, view] = add(stills[j][1].crop(view) if view else stills[j][1], False)
        return sharp[j, view]

    def ground(j):
        if j is not None and j not in soft:
            soft[j] = add(stills[j][1], True)
        return soft.get(j)

    looks = [footage._looks(img) or 0 for _, img in stills]
    best = max(fill, key=lambda j: looks[j]) if looks else None  # the strongest picture opens the video
    skies = []
    if not earth:
        for k in range(3):
            url = imagery.backdrop(variant * 3 + k)
            if url:
                out.append(url)
                skies.append(len(out) - 1)
    n = 0
    for i, s in enumerate(scenes):
        if s["type"] == "footage" and clips.get(i):
            continue
        if earth:
            if s["type"] == "hook":
                s["pic"] = pic(best, again=False)
            elif s["type"] in ("body", "outro", "diagram", "footage"):
                s["pic"] = pic(fresh(i))
            if s["type"] == "steps":
                for st in s.get("steps") or []:
                    st["pic"] = pic(fresh(i))
            s["bg"] = ground(nearest(i))
        else:
            if best is not None and ((s["type"] == "hook" and variant % 2) or (s["type"] == "outro" and variant % 3 == 0)):
                s["pic"] = pic(best if s["type"] == "hook" else nearest(i))
            use_footage = stills and (n + variant) % 2 == 0
            s["bg"] = ground(nearest(i)) if use_footage or not skies else skies[(n // 2 + variant) % len(skies)]
            n += 1
        for key in ("pic", "bg"):
            if s.get(key) is None:
                s.pop(key, None)
    poster = next((s["poster"] for s in scenes if s.get("poster")), None)  # chosen by looking at it
    for s in scenes:
        s.pop("poster", None)
        s.pop("own", None)
    if poster and (earth or (data.get("thumbnail") or {}).get("body") in ("nebula", "universe")):
        try:
            data["thumb_pic"] = add(Image.open(poster), False)
            data["thumb_photo"] = True
        except OSError as e:
            print(f"  no poster picture: {e}", flush=True)
    if earth and stills:
        data.setdefault("thumb_pic", pic(best, again=False))
        rest = [j for j in fill if j != best] or [j for j in range(len(stills)) if j != best]
        if rest:  # the second thumbnail has a photo of its own
            data["thumb_pic2"] = pic(max(rest, key=lambda j: looks[j]), again=False)
        data["end_pic"] = pic(nearest(len(scenes)))
    print(f"  {len(out)} background pictures ({len(stills)} from the video's own footage)", flush=True)
    return out


def _stills(data: dict, clips: dict, times: list, workdir: Path) -> list:
    """The film at some moments, without drawing all of it."""
    from playwright.sync_api import sync_playwright

    out = []
    with sync_playwright() as p:
        browser = _launch(p)
        try:
            page = browser.new_page(viewport={"width": config.WIDTH, "height": config.HEIGHT})
            page.goto(PAGE)
            page.evaluate("d => setup(d)", dict(data, gl_scale=0.5))
            for n, t in enumerate(times):
                url = page.evaluate(GRAB, [t, _footage_now(data, clips, t)])
                out.append(workdir / f"still{n:02d}.jpg")
                out[-1].write_bytes(base64.b64decode(url.split(",", 1)[1]))
        finally:
            browser.close()
    return out


def _mend(data: dict, clips: dict, rows: list, title: str, workdir: Path, queries: list = ()) -> list:
    """Look at one picture of every scene and find other ones for those that are wrong: [{"start", "why"}]."""
    from . import checks, footage

    started = time.time()
    stills = _stills(data, clips, [checks.look_at(r) for r in rows], workdir)
    found = checks.review(stills, rows, title, workdir)
    found = checks.both(found, checks.review(stills, rows, title, workdir)) if found else None
    asked = {str(s.get("query", "")).lower() for s in data["scenes"]}
    again = checks.to_mend(found, [q for q in queries if q.lower() not in asked]) if found else {}
    if not again:
        return []
    fresh = workdir / "again"
    fresh.mkdir(exist_ok=True)
    done = footage.other_pictures(data, clips, again, fresh, title)
    print(f"  {len(done)} of {len(again)} wrong scenes got another picture, {time.time() - started:.0f} s", flush=True)
    return [{"no": i + 1, "start": rows[i]["start"], "why": checks.why(found, i)} for i in sorted(done)]


def build(audio: Path, plan: dict, workdir: Path, end_card: float = 0.0, voice: Path | None = None) -> Path:
    """audio: the finished soundtrack (voice with music); end_card: seconds of it after the voice;
    voice: the cleaned voice alone, to time the subtitles by listening to it."""
    from . import align, checks, countries, footage, imagery

    total = duration(audio)
    if voice and not plan.get("words"):
        plan = dict(plan, words=align.word_times(voice, plan["script"], total - end_card))
    cinema = not plan.get("end_note")  # greeting cards keep their own look
    if cinema:
        plan = dict(plan, scenes=countries.place(lead_in(cinematic(plan["scenes"]), plan.get("image_queries")), set(plan.get("lands_shown") or [])))
    data = timeline(plan, total - end_card)
    data["cinema"] = cinema
    data["duration"] = total
    if end_card:
        data["end_card"] = total - end_card
    data["logo"] = _logo_url()
    data["end_note"] = plan.get("end_note")
    if plan.get("thumbnail"):
        data["thumbnail"] = plan["thumbnail"]
    workdir.mkdir(parents=True, exist_ok=True)
    data["logo_style"] = int(plan.get("variant") or 0) % LOGO_STYLES
    style = int(plan.get("variant") or 0) % 1000 + int(plan.get("variant") or 0) // 1000
    data["style"] = style  # the look of the letters, the same in every chapter of a long video
    chapter = int(plan.get("chapter") or 0)
    data["logo_still"], style = chapter > 0, style + 7 * chapter
    data["topic"] = config.TOPIC
    data["setting"] = plan.get("setting") or ("sky" if config.TOPIC == "earth" else "space")
    if cinema:
        more_real(data["scenes"], plan.get("image_queries"))
        vary(data["scenes"], plan.get("image_queries"), style)
        looks(data["scenes"], style)
        data["lands"] = countries.lands(data["scenes"])
    join_shots(data["scenes"], style)
    transitions(data["scenes"], style, calm=bool(plan.get("end_note")))
    clips = footage.prepare(data["scenes"], workdir, budget=1100,
                            shuffle=int(plan.get("variant") or 0) // 1000, title=plan.get("title") or "",
                            subject=plan.get("image_queries"))
    if cinema:  # nothing found: once more with the other things the story shows, before anything is drawn instead
        bare = [i for i, s in enumerate(data["scenes"]) if s["type"] == "footage" and not clips.get(i)]
        asked = {str(s.get("query", "")).lower() for s in data["scenes"]}
        spare = [q for q in dict.fromkeys(plan.get("image_queries") or []) if q.lower() not in asked]
        if bare and spare:
            (workdir / "more").mkdir(exist_ok=True)
            got = footage.other_pictures(data, clips, dict(zip(bare, spare)), workdir / "more", plan.get("title") or "")
            for i in got:
                data["scenes"][i]["general"] = True  # looked for something else than its words are about
            print(f"  {len(got)} of {len(bare)} empty scenes filled at the second try", flush=True)
    if cinema:  # no video and no picture of the thing itself anywhere: film made by AI
        try:
            from . import aifilm

            aifilm.fill(data, clips, plan.get("title") or "", workdir / "ai")
        except Exception as e:  # the video is made anyway
            print(f"  no AI film: {str(e)[:200]}", flush=True)
    if cinema:  # not even that: a 3D shot of what the story is about
        empty = [s for i, s in enumerate(data["scenes"]) if s["type"] == "footage" and not clips.get(i)]
        for s in empty:
            for key in ("label", "mark"):  # they named what the missing picture showed
                s.pop(key, None)
            if config.TOPIC != "earth" or not clips:
                subject = (plan.get("thumbnail") or {}).get("body")
                s.update(cinematic([dict(s, type="body", query=None, body=subject if subject and s.get("body") == "galaxy" else s.get("body"))])[0])
        if empty and config.TOPIC != "earth":
            vary(data["scenes"], [], style + 1)
        if empty:
            join_shots(data["scenes"], style)
    footage.remember()
    import json as _json

    (workdir / "credits.json").write_text(_json.dumps(footage.used_credits(), ensure_ascii=False))
    # the video's number picks its looks, so neighbouring videos never look alike
    key = plan.get("title") or plan["script"]
    variant = int(plan.get("variant") or int(hashlib.sha1(key.encode()).hexdigest()[:6], 16))
    data["seed"] = variant * 7919 + 13
    data["palette"] = variant % 5

    def dress():
        """Everything that depends on which scenes there are."""
        # real photos for the planets on screen, and a background photo of its own for this video
        used = json.dumps([data["scenes"], data.get("thumbnail")])
        wanted = {b for b in imagery.BODY_PHOTOS if f'"{b}"' in used}
        if any(f'"{b}"' in used for b in ("blue_star", "white_dwarf")):
            wanted.add("sun")  # the real Sun, tinted, stands in for other stars
        data["photos"] = imagery.planet_photos(wanted)
        shots = [s for s in data["scenes"] if s["type"] == "shot"]
        built = [s for s in data["scenes"] if s["type"] in BUILT]  # explanations have worlds in them too
        thumbs = [data.get("thumbnail"), plan.get("thumbnail2")]
        if shots or built or any(thumbs):
            names = {b for b in imagery.TEXTURES if f'"{b}"' in json.dumps(shots + built + thumbs)} | ({"earth"} if config.TOPIC == "earth" else set())
            if any(s["shot"] in ("system", "helix", "travel") for s in shots):
                names |= set(imagery.TEXTURES)
            if any(s["shot"] in ("gravity", "orbit") for s in shots):
                names |= {"sun", "earth"}
            data["textures"] = imagery.planet_textures(names)
            if data["textures"]:
                (workdir / "credits.json").write_text(_json.dumps([*footage.used_credits(), imagery.TEXTURE_CREDIT], ensure_ascii=False))
        if data.get("lands"):
            had = _json.loads((workdir / "credits.json").read_text())
            (workdir / "credits.json").write_text(_json.dumps(list(dict.fromkeys([*had, countries.CREDIT])), ensure_ascii=False))
        data["pics"] = pictures(data, clips, variant, plan, workdir)
        data["backdrop"] = None if data["pics"] else imagery.backdrop(variant)
        return checks.shot_list(data, clips, footage.sources(), sound_events(data))

    rows, mended = dress(), []
    if data.get("thumbnail"):
        data["thumbnail"] = dict(data["thumbnail"], layout=variant % THUMB_LAYOUTS)
    if plan.get("thumbnail2"):
        data["thumbnail2"] = dict(plan["thumbnail2"], layout=(variant + 2) % THUMB_LAYOUTS, second=True)
    if cinema:  # look at every scene before the long drawing, while a wrong picture can still be changed
        try:
            mended = _mend(data, clips, rows, plan.get("title") or "", workdir, plan.get("image_queries") or [])
        except Exception as e:  # the video is made anyway
            print(f"  the scenes could not be checked beforehand: {str(e)[:200]}", flush=True)
        if mended:
            footage.remember()
            (workdir / "credits.json").write_text(_json.dumps(footage.used_credits(), ensure_ascii=False))
            join_shots(data["scenes"], style)
            rows = dress()
    if data.get("thumbnail") and not data["thumbnail"].get("victory"):
        try:
            from . import poster

            poster.choose(data, clips, plan.get("title") or "", workdir)
            names = {str(v) for k in ("thumbnail", "thumbnail2") for v in ((data.get(k) or {}).get("scene") or {}).values()} & set(imagery.TEXTURES)
            if names - set(data.get("textures") or {}):
                data["textures"] = dict(data.get("textures") or {}, **imagery.planet_textures(names - set(data.get("textures") or {})))
            credits = _json.loads((workdir / "credits.json").read_text())
            (workdir / "credits.json").write_text(_json.dumps(list(dict.fromkeys([*credits, *footage.used_credits()])), ensure_ascii=False))
        except Exception as e:  # there is still the picture chosen before
            print(f"  no picture of its own for the thumbnail: {str(e)[:200]}", flush=True)
    try:
        checks.save_list(rows, config.WORK_DIR / "sheet" / f"{config.CHANNEL}_shotlist.csv")
        (workdir / "shots.json").write_text(_json.dumps({"rows": rows, "mended": mended}, ensure_ascii=False), encoding="utf-8")
    except (OSError, KeyError, ValueError, TypeError) as e:
        print(f"  no shot list: {e}", flush=True)
    audio = add_effects(audio, data, workdir)
    (workdir / "captions.json").write_text(_json.dumps(data["captions"], ensure_ascii=False), encoding="utf-8")
    return render(data, audio, workdir, clips)
