"""Animated explainer videos: scenes drawn in a headless browser, frame by frame, plus your voice.

The scene plan (which picture, which number, which label for each part of the script) comes from
writer.storyboard(). The drawing code is agent/anim/scene.html.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

from . import config
from .video import MAX_BYTES, duration, run

HTML = Path(__file__).with_name("anim") / "scene.html"
# the channel logo, with a transparent background: anim/logo.png for Orbit Tales, anim/logo_<channel>.png
# for the others (no logo file: the channel name is shown in its place)
LOGO = HTML.with_name("logo.png" if config.CHANNEL == "orbit_bn" else f"logo_{config.CHANNEL}.png")
PAGE = HTML.resolve().as_uri() + f"?lang={config.LANG}"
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


def thumbnail(thumb: dict, dest: Path) -> Path:
    """Draw only the thumbnail (for a video that was made earlier)."""
    from playwright.sync_api import sync_playwright

    dest.parent.mkdir(parents=True, exist_ok=True)
    data = {"duration": 10, "scenes": [], "captions": [], "brand": config.CHANNEL_NAME, "logo": _logo_url()}
    with sync_playwright() as p:
        browser = _launch(p)
        try:
            page = browser.new_page(viewport={"width": config.WIDTH, "height": config.HEIGHT})
            page.goto(PAGE)
            page.evaluate("d => setup(d)", data)
            return save_thumbnail(page, thumb, dest)
        finally:
            browser.close()


def _launch(p):
    try:
        return p.chromium.launch()
    except Exception as e:  # no bundled Chromium (e.g. on a laptop): use installed Chrome
        print(f"  bundled Chromium not available ({str(e)[:80]}); trying Chrome", flush=True)
        return p.chromium.launch(channel="chrome")


def _max_bytes() -> int:
    """Telegram bots may send 50 MB, but can only download 20 MB back; the agent downloads the
    video again only to upload it to YouTube itself, so only then does it need the 20 MB limit."""
    return MAX_BYTES if config.youtube_enabled() else 48_000_000


def _video_kbps(total: float) -> int:
    """Highest video bitrate that keeps the file under the size limit."""
    kbps = _max_bytes() * 8 / max(total, 1) / 1000 * 0.9 - 128
    return int(max(600, min(3000, kbps)))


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


def render(data: dict, audio: Path, workdir: Path, clips: dict | None = None) -> Path:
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
        page.goto(PAGE)
        page.evaluate("d => setup(d)", data)
        enc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for i in range(frames):
                t = i / config.FPS
                url = page.evaluate(
                    "async ([t, m]) => { await setFootage(m); frame(t);"
                    " return document.getElementById('c').toDataURL('image/jpeg', 0.92); }",
                    [t, _footage_now(data, clips or {}, t)],
                )
                enc.stdin.write(base64.b64decode(url.split(",", 1)[1]))
                if i and i % (config.FPS * 10) == 0:
                    print(f"  {i}/{frames} frames, {time.time() - started:.0f} s", flush=True)
            enc.stdin.close()
            if data.get("thumbnail"):
                save_thumbnail(page, data["thumbnail"], workdir / "thumbnail.jpg")
            err = enc.stderr.read().decode(errors="replace")
            if enc.wait(timeout=600) != 0:
                raise RuntimeError(f"ffmpeg failed while encoding:\n{err[-2000:]}")
        finally:
            if enc.poll() is None:
                enc.kill()
            browser.close()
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
# Each effect is made by ffmpeg from sine waves and noise, so there is nothing to download.
SOUNDS = {
    # filtered noise that swells and fades
    "whoosh": ("anoisesrc=color=pink:duration=0.9:amplitude=0.9:seed=3",
               "highpass=f=300,lowpass=f=5000,afade=t=in:d=0.45:curve=exp,afade=t=out:st=0.45:d=0.45,"
               "aecho=0.6:0.5:40:0.3"),
    # a low thump that dies away
    "boom": ("aevalsrc='0.9*sin(2*PI*(55+70*exp(-12*t))*t)*exp(-4*t)+0.25*(random(0)-0.5)*exp(-14*t)':s=48000:d=1.4",
             "lowpass=f=900,volume=1.6"),
    # a long rumbling blast for explosions
    "blast": ("aevalsrc='0.9*sin(2*PI*(45+90*exp(-8*t))*t)*exp(-2.2*t)+0.6*(random(0)-0.5)*exp(-3*t)':s=48000:d=3",
              "lowpass=f=1400,aecho=0.7:0.6:120|260:0.4|0.25,volume=1.6"),
    # a bubbly pop when a label or card appears
    "pop": ("aevalsrc='0.8*sin(2*PI*(500*t+2600*t*t))*exp(-28*t)':s=48000:d=0.25", "volume=1.0"),
    # a short tick (counting numbers, bars)
    "tick": ("aevalsrc='0.6*sin(2*PI*1900*t)*exp(-90*t)':s=48000:d=0.06", "volume=0.9"),
    # a bright chime when something arrives
    "chime": ("aevalsrc='0.35*(sin(2*PI*1318*t)+0.7*sin(2*PI*1760*t)+0.5*sin(2*PI*2637*t))*exp(-3.5*t)':s=48000:d=1.6",
              "aecho=0.7:0.6:90|180:0.3|0.2,volume=0.9"),
    # a rising zip (things flying in, rockets)
    "zip": ("aevalsrc='0.5*sin(2*PI*(250*t+1800*t*t))*(1-exp(-30*t))*exp(-5*t)':s=48000:d=0.5",
            "highpass=f=200,volume=0.9"),
    # a rising tone before the big moments
    "riser": ("aevalsrc='0.35*sin(2*PI*(200*t+300*t*t))*t/1.2':s=48000:d=1.2",
              "afade=t=out:st=1.05:d=0.15,volume=0.8"),
    # engine rumble during travel scenes
    "rumble": ("anoisesrc=color=brown:duration=6:amplitude=0.9:seed=5",
               "lowpass=f=180,tremolo=f=9:d=0.3,afade=t=in:d=0.6,afade=t=out:st=5:d=1,volume=1.3"),
}


def sound_events(data: dict) -> list:
    """(time, sound, gain in dB) for everything that happens on screen."""
    ev = []

    def add(t, name, db=0.0):
        ev.append((t, name, db))

    # the logo arrives in its corner, each video in its own way
    for at, name, db in LOGO_SOUNDS[data.get("logo_style", 0) % LOGO_STYLES]:
        add(at, name, db)
    for i, s in enumerate(data["scenes"]):
        t0, d, kind = s["start"], s["end"] - s["start"], s["type"]
        if i > 0:
            add(max(0.0, t0 - 0.25), "whoosh")
        if kind == "hook":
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
            add(t0 + 0.05, "zip", -4)
            add(t0 + 0.4, "chime", -10)
            if s.get("label"):
                add(t0 + 0.7, "pop")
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
    return sorted((t, n, db) for t, n, db in ev if 0 <= t < data["duration"] - 0.2)


def add_effects(audio: Path, data: dict, workdir: Path) -> Path:
    events = sound_events(data)
    if not events or config.SFX_DB <= -60:
        return audio
    files = {}
    for name in sorted({n for _, n, _ in events}):
        src, af = SOUNDS[name]
        files[name] = workdir / f"sfx_{name}.wav"
        run(["ffmpeg", "-y", "-f", "lavfi", "-i", src, "-af", af, "-ar", "48000", "-ac", "2",
             str(files[name])])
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
    parts.append("[0:a][fx]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95[out]")
    out = workdir / "with_effects.wav"
    run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(parts), "-map", "[out]",
         "-ar", "48000", "-ac", "2", str(out)], timeout=300)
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


def build(audio: Path, plan: dict, workdir: Path, end_card: float = 0.0, voice: Path | None = None) -> Path:
    """audio: the finished soundtrack (voice with music); end_card: seconds of it after the voice;
    voice: the cleaned voice alone, to time the subtitles by listening to it."""
    from . import align, footage, imagery

    total = duration(audio)
    if voice and not plan.get("words"):
        plan = dict(plan, words=align.word_times(voice, plan["script"], total - end_card))
    data = timeline(plan, total - end_card)
    data["duration"] = total
    if end_card:
        data["end_card"] = total - end_card
    data["logo"] = _logo_url()
    data["end_note"] = plan.get("end_note")
    if plan.get("thumbnail"):
        data["thumbnail"] = plan["thumbnail"]
    workdir.mkdir(parents=True, exist_ok=True)
    data["logo_style"] = int(plan.get("variant") or 0) % LOGO_STYLES
    clips = footage.prepare(data["scenes"], workdir, budget=900,
                            shuffle=int(plan.get("variant") or 0) // 1000)
    import json as _json

    (workdir / "credits.json").write_text(_json.dumps(footage.used_credits(), ensure_ascii=False))
    # real photos for the planets on screen, and a background photo of its own for this video
    used = json.dumps([data["scenes"], data.get("thumbnail")])
    wanted = {b for b in imagery.BODY_PHOTOS if f'"{b}"' in used}
    if any(f'"{b}"' in used for b in ("blue_star", "white_dwarf")):
        wanted.add("sun")  # the real Sun, tinted, stands in for other stars
    data["photos"] = imagery.planet_photos(wanted)
    # the video's number picks its looks, so neighbouring videos never look alike
    key = plan.get("title") or plan["script"]
    variant = int(plan.get("variant") or int(hashlib.sha1(key.encode()).hexdigest()[:6], 16))
    data["seed"] = variant * 7919 + 13
    data["palette"] = variant % 5
    data["backdrop"] = imagery.backdrop(variant)
    if data.get("thumbnail"):
        data["thumbnail"] = dict(data["thumbnail"], layout=variant % THUMB_LAYOUTS)
    audio = add_effects(audio, data, workdir)
    return render(data, audio, workdir, clips)
