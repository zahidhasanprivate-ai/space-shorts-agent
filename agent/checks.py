"""The shot list of a video, and the look at the finished film before you are asked to publish it.

The shot list (every scene: its words, when, what is on screen, how the camera moves, sounds, where the
picture comes from and whether it is real) is kept with the run as a table that opens in any spreadsheet."""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from . import config

NOTES = {
    "bn": {"drawn": "ব্যাখ্যামূলক অ্যানিমেশন", "art": "শিল্পীর কল্পনা", "scale": "আকার ও দূরত্ব অনুপাতে নয়"},
    "en": {"drawn": "Explanatory animation", "art": "Artist's impression", "scale": "Sizes and distances not to scale"},
}
NOT_TO_SCALE = ("orbit", "system", "distance", "travel", "helix", "gravity", "belt", "terrain", "depth", "section", "evolve")
CAMERA = {"planet": "glides round it", "orbit": "circles slowly", "globe": "dives to the place", "layers": "moves closer", "compare": "pulls back",
          "distance": "flies along the line", "travel": "flies through", "nebula": "flies through", "universe": "flies through",
          "belt": "flies through", "black_hole": "circles, closing in", "galaxy": "circles slowly"}


def notes(scenes: list) -> None:
    """s["note"]: what the viewer is told about a picture that is not a photograph."""
    say = NOTES[config.LANG]
    for s in scenes:
        s.pop("note", None)
        if s["type"] == "shot":
            shot = s["shot"]
            s["note"] = say["scale"] if shot in NOT_TO_SCALE else say["drawn"] if shot in ("layers", "magnetic", "globe", "compare") else say["art"]
        elif s["type"] == "explain" and s.get("show") in NOT_TO_SCALE:
            s["note"] = say["scale"]


def _clock(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


def shot_list(data: dict, clips: dict, sources: dict, events: list) -> list:
    """One row for every scene. sources: {file: (what it is, licence)}"""
    rows = []
    for i, s in enumerate(data["scenes"]):
        real = s["type"] == "footage" and bool(clips.get(i))
        kind = s.get("shot") or s.get("show") or s["type"]
        named = [str(s[k]) for k in ("label", "value", "display", "note") if s.get(k)]
        named += [str(x) for x in s.get("labels") or []]
        named += [" ".join(str(x[k]) for k in ("display", "text", "label") if x.get(k)) for x in s.get("items") or [] if isinstance(x, dict)]
        refs = s.get("refs") or []
        rows.append({
            "no": i + 1, "words": s.get("say", ""), "start": _clock(s["start"]), "seconds": round(s["end"] - s["start"], 1),
            "on screen": s.get("query", "") if real else " ".join(filter(None, (kind, s.get("body"), s.get("kind")))),
            "type": "real footage" if real else "3D animation" if s["type"] == "shot" else "drawing" if s["type"] == "explain" else "the video's own picture" if s.get("pic") is not None else "animation",
            "camera": "slow zoom, closer on details" if real else CAMERA.get(kind, "still" if s["type"] == "explain" else "slow glide"),
            "text": "; ".join(named),
            "sounds": ", ".join(dict.fromkeys(n for t, n, _ in events if s["start"] <= t < s["end"])),
            "source": " | ".join(f"{sources.get(r, ('',))[0][:80]} {r if '//' in r else 'images.nasa.gov/details/' + r}".strip() for r in refs) if real else "made by the agent",
            "permission": " | ".join(dict.fromkeys(sources.get(r, ("", ""))[1] or "see source page" for r in refs)) if real else "own work",
            "real": "real" if real else "explanation, not a recording",
        })
    return rows


def save_list(rows: list, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", newline="", encoding="utf-8-sig") as f:
        table = csv.DictWriter(f, fieldnames=list(rows[0]))
        table.writeheader()
        table.writerows(rows)


REVIEW_PROMPT = """You check a finished YouTube Short about "{title}" before it is published. The sheet shows one picture from
the middle of every scene, its number in the grey strip above it. What is said in each scene:
{lines}

Judge like a strict viewer with a phone in the hand:
- "match": 2 = the picture shows what is said, or explains it; 1 = it belongs to the story; 0 = it has nothing to do with the words
- "problem": "" or one of "unreadable" (words cut off, on top of each other or too small), "dark" (nearly nothing to be seen),
  "false" (the picture shows something scientifically wrong)
- "same": the number of an earlier picture that is the very same photo or view, otherwise 0. Drawings of the same kind with other words are not the same.
Also "hook": true if the first three pictures and words would make a stranger want to know more.

Return ONLY JSON: {{"scenes": [{{"scene": 1, "match": 2, "problem": "", "same": 0}}], "hook": true}}"""


def review(film: Path, rows: list, title: str, workdir: Path) -> dict | None:
    """What a second pair of eyes finds in the finished film: {"weak": [...], "problems": [...], "same": [...], "hook": bool};
    None if nobody could look."""
    from io import BytesIO

    from PIL import Image, ImageDraw, ImageFont

    from .video import run
    from .writer import WriterError, _ask_gemini

    wide, tall, strip, cols = 243, 432, 46, 7
    sheet = Image.new("RGB", (wide * cols, (tall + strip) * ((len(rows) - 1) // cols + 1)), "#d8d8d8")
    pen = ImageDraw.Draw(sheet)
    for n, r in enumerate(rows):
        still = workdir / "review.jpg"
        m, s = r["start"].split(":")
        at = int(m) * 60 + int(s) + r["seconds"] * 0.7  # drawings are complete near their end
        run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(film), "-frames:v", "1", "-vf", f"scale={wide - 6}:{tall - 6}", str(still)], timeout=60)
        x, y = n % cols * wide, n // cols * (tall + strip)
        sheet.paste(Image.open(still).convert("RGB"), (x, y + strip))
        pen.text((x + 8, y + 2), str(n + 1), fill="black", font=ImageFont.load_default(size=36))
    data = BytesIO()
    sheet.save(data, "JPEG", quality=85)

    def check(d):
        found = {int(x["scene"]): x for x in d["scenes"] if 1 <= int(x["scene"]) <= len(rows)}
        if len(found) < len(rows) * 0.8:
            raise ValueError("not every scene was looked at")
        return found, bool(d.get("hook", True))

    try:
        found, hook = _ask_gemini(REVIEW_PROMPT.format(title=title, lines="\n".join(f'{r["no"]}: "{r["words"]}"' for r in rows)),
                                  check, "check of the finished video", images=[data.getvalue()], light=True, sharp=True)
    except (WriterError, OSError) as e:
        print(f"  the finished video could not be looked at: {str(e)[:200]}", flush=True)
        return None
    out = {"weak": [], "problems": [], "same": [], "hook": hook}
    for n, x in sorted(found.items()):
        r = rows[n - 1]
        if str(x.get("match")) == "0":
            out["weak"].append(r["start"])
        if x.get("problem") in ("unreadable", "dark", "false"):
            out["problems"].append((r["start"], x["problem"]))
        if str(x.get("same") or 0).isdigit() and 0 < int(x.get("same") or 0) < n and r["real"] == "real":
            out["same"].append(r["start"])
    print(f"  finished video: {json.dumps(out, ensure_ascii=False)}", flush=True)
    return out


PROBLEMS = {"unreadable": "লেখা স্পষ্ট না", "dark": "দৃশ্য বেশি অন্ধকার", "false": "ছবিটা বৈজ্ঞানিকভাবে সন্দেহজনক"}


def summary(rows: list, found: dict | None, sources: list) -> str:
    """The result, in a few Bangla lines for the message that comes with the video."""
    def bn(x):
        return re.sub(r"[0-9]", lambda m: "০১২৩৪৫৬৭৮৯"[int(m[0])], str(x))

    real = sum(r["real"] == "real" for r in rows)
    lines = [f"🔍 নিজে যাচাই করেছি: {bn(len(rows))}টা দৃশ্য, {bn(real)}টায় আসল ফুটেজ।"]
    if found is None:
        lines.append("• দৃশ্যগুলো কথার সাথে মিলিয়ে দেখা যায়নি, একবার দেখে নিন।")
    else:
        if found["weak"]:
            lines.append("• কথার সাথে ছবির মিল কম: " + bn(", ".join(found["weak"][:6])))
        if found["same"]:
            lines.append("• একই ছবি আবার এসেছে: " + bn(", ".join(found["same"][:6])))
        for at, what in found["problems"][:3]:
            lines.append(f"• {bn(at)}: {PROBLEMS[what]}")
        if not found["hook"]:
            lines.append("• শুরুটা কম আকর্ষণীয় মনে হয়েছে।")
        if len(lines) == 1:
            lines.append("• কোনো সমস্যা পাইনি।")
    if not sources:
        lines.append("• তথ্যগুলো বাইরের কোনো উৎসের সাথে মেলানো যায়নি।")
    return "\n".join(lines)
