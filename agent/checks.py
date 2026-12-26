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
VIEW_SAYS = {"wide": "wide shot, slow push in", "close": "close-up", "follow": "tracking shot", "reveal": "reveal: pulls back slowly",
             "top": "view from above"}
NOT_TO_SCALE = ("orbit", "system", "distance", "travel", "helix", "gravity", "belt", "terrain", "depth", "section", "evolve")
CAMERA = {"planet": "glides round it", "orbit": "circles slowly", "globe": "dives to the place", "layers": "moves closer", "compare": "pulls back",
          "distance": "flies along the line", "travel": "flies through", "nebula": "flies through", "universe": "flies through",
          "belt": "flies through", "black_hole": "circles, closing in", "galaxy": "circles slowly"}


def notes(scenes: list) -> None:
    """s["note"]: what the viewer is told about a picture that is not a photograph."""
    say = NOTES[config.LANG]
    for s in scenes:
        s.pop("note", None)
        if s["type"] == "footage" and s.get("art"):
            s["note"] = say["art"]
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
            "no": i + 1, "at": round(s["start"], 2), "words": s.get("say", ""), "start": _clock(s["start"]), "seconds": round(s["end"] - s["start"], 1),
            "on screen": s.get("query", "") if real else " ".join(filter(None, (kind, s.get("body"), s.get("kind")))),
            "type": "artist's impression from an archive" if real and s.get("art") else "real footage" if real else "3D animation" if s["type"] == "shot" else "3D animation" if s["type"] in ("explain", "bars", "number", "list", "steps", "timeline") else "the video's own picture" if s.get("pic") is not None else "animation",
            "camera": VIEW_SAYS.get(s.get("view"), "slow zoom, closer on details") if real else CAMERA.get(kind, "swings slowly round it" if s["type"] in ("explain", "bars", "number", "list", "steps", "timeline") else "slow glide"),
            "text": "; ".join(named),
            "sounds": ", ".join(dict.fromkeys(n for t, n, _ in events if s["start"] <= t < s["end"])),
            "source": " | ".join(f"{sources.get(r, ('',))[0][:80]} {r if '//' in r else 'images.nasa.gov/details/' + r}".strip() for r in refs) if real else "made by the agent",
            "permission": " | ".join(dict.fromkeys(sources.get(r, ("", ""))[1] or "see source page" for r in refs)) if real else "own work",
            "real": "a space agency's or artist's picture, not a photograph" if real and s.get("art") else "real" if real else "explanation, not a recording",
        })
    return rows


def save_list(rows: list, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", newline="", encoding="utf-8-sig") as f:
        table = csv.DictWriter(f, fieldnames=list(rows[0]))
        table.writeheader()
        table.writerows(rows)


REVIEW_PROMPT = """You check a YouTube Short about "{title}" before it is published. The sheet shows one picture from
every scene, its number in the grey strip above it. For each scene, what kind of picture it is and what is said:
{lines}

Judge like a strict viewer with a phone in the hand and a scientist beside them:
- "match": 2 = the picture shows what is said, or explains it; 1 = it belongs to the story; 0 = it has nothing to do with the words
- "problem": "" or one of "unreadable" (words cut off, on top of each other or too small), "dark" (nearly nothing to be seen),
  "false" (it shows something scientifically wrong: a wrong orbit, a wrong place or layer, another world than the one named),
  "distorted" (impossible shapes: a planet or ring out of shape, an animal with wrong limbs, garbled letters),
  "colour" (the same world, place or animal looks clearly different from an earlier scene and the words don't say why)
  Stylised drawings, simple icons and sizes that are not to scale are fine: name only what would mislead or disturb.
- "same": the number of an earlier picture that is the very same photo or view, otherwise 0. Drawings of the same kind with other words are not the same.
- "better": only if match is 0, or there is a problem or a "same": 1-3 plain English words naming a real thing that has been photographed and
  would show what is said, to search for; otherwise ""
Also "hook": true if the first three pictures and words would make a stranger want to know more.

Return ONLY JSON: {{"scenes": [{{"scene": 1, "match": 2, "problem": "", "same": 0, "better": ""}}], "hook": true}}"""


def look_at(row: dict) -> float:
    """The second at which a scene is judged: drawings are complete near their end."""
    return row["at"] + row["seconds"] * 0.72


def review(stills: list, rows: list, title: str, workdir: Path) -> dict | None:
    """What a second pair of eyes finds in one picture of every scene: {"weak", "problems", "same", "hook", "better"}, the scenes
    by their position; None if nobody could look."""
    from io import BytesIO

    from PIL import Image, ImageDraw, ImageFont

    from .writer import WriterError, _ask_gemini

    wide, tall, strip, cols = 243, 432, 46, 7
    sheet = Image.new("RGB", (wide * cols, (tall + strip) * ((len(rows) - 1) // cols + 1)), "#d8d8d8")
    pen = ImageDraw.Draw(sheet)
    for n, still in enumerate(stills):
        x, y = n % cols * wide, n // cols * (tall + strip)
        sheet.paste(Image.open(still).convert("RGB").resize((wide - 6, tall - 6)), (x, y + strip))
        pen.text((x + 8, y + 2), str(n + 1), fill="black", font=ImageFont.load_default(size=36))
    data = BytesIO()
    sheet.save(data, "JPEG", quality=85)

    def check(d):
        found = {int(x["scene"]): x for x in d["scenes"] if 1 <= int(x["scene"]) <= len(rows)}
        if len(found) < len(rows) * 0.8:
            raise ValueError("not every scene was looked at")
        return found, bool(d.get("hook", True))

    try:
        found, hook = _ask_gemini(REVIEW_PROMPT.format(title=title, lines="\n".join(f'{r["no"]} ({r["type"]}): "{r["words"]}"' for r in rows)),
                                  check, "check of the scenes", images=[data.getvalue()], light=True, sharp=True)
    except (WriterError, OSError) as e:
        print(f"  the scenes could not be looked at: {str(e)[:200]}", flush=True)
        return None
    out = {"weak": [], "problems": [], "same": [], "hook": hook, "better": {}}
    for n, x in sorted(found.items()):
        i, same = n - 1, str(x.get("same") or 0)
        if str(x.get("match")) == "0":
            out["weak"].append(i)
        if x.get("problem") in PROBLEMS:
            out["problems"].append((i, x["problem"]))
        if same.isdigit() and 0 < int(same) < n and rows[i]["real"] == rows[int(same) - 1]["real"] == "real":
            out["same"].append(i)
        better = re.sub(r"[^A-Za-z0-9 \-]", "", str(x.get("better") or "")).strip()[:40]
        if better:
            out["better"][i] = better
    print("  looked at the scenes: " + json.dumps({k: [([v[0] + 1, v[1]] if isinstance(v, tuple) else v + 1) for v in out[k]]
                                                  for k in ("weak", "problems", "same")}) + f", hook {hook}", flush=True)
    return out


def both(a: dict | None, b: dict | None) -> dict | None:
    """Two looks together: the small models overlook much, and a scene looked for again never gets worse."""
    if not a or not b:
        return a or b
    return {"weak": sorted({*a["weak"], *b["weak"]}), "problems": list(dict.fromkeys(a["problems"] + b["problems"])),
            "same": sorted({*a["same"], *b["same"]}), "hook": a["hook"] and b["hook"], "better": {**b["better"], **a["better"]}}


def to_mend(found: dict, spare: list = (), most: int = 7) -> dict:
    """{scene: search for a better picture}, the worst first. spare: searches for scenes the reviewer named none for."""
    spare = [q for q in spare if q not in found["better"].values()]
    found["better"] = dict(found["better"])
    for i in dict.fromkeys([*found["weak"], *found["same"], *(i for i, what in found["problems"] if what != "unreadable")]):
        if i not in found["better"] and spare:
            found["better"][i] = spare.pop(0)
    bad = [i for i, what in found["problems"] if what in ("false", "distorted")] + found["weak"] + found["same"] + [i for i, _ in found["problems"]]
    return {i: found["better"][i] for i in [i for i in dict.fromkeys(bad) if i in found["better"]][:most]}


def why(found: dict, i: int) -> str:
    named = [PROBLEMS[what] for n, what in found["problems"] if n == i]
    return named[0] if named else "কথার সাথে মিল কম ছিল" if i in found["weak"] else "একই ছবি আবার ছিল"


def sound_problem(film: Path) -> str:
    """A sudden loud place in the finished sound, as "m:ss", or ""."""
    import subprocess

    done = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(film), "-vn", "-af", "ebur128", "-f", "null", "-"],
                          capture_output=True, text=True, timeout=240, stdin=subprocess.DEVNULL).stderr
    short = [(float(m), float(t)) for t, m in re.findall(r"t:\s*([\d.]+)\s.*?S:\s*(-?[\d.]+)", done)]
    if not short:
        return ""
    if max(short)[0] < -28:
        return ""  # a trial without a voice
    usual = sorted(x for x, _ in short)[len(short) // 2]
    loud, at = max(short)
    print(f"  sound: usually {usual} LUFS, loudest 3 seconds {loud} at {at:.0f} s", flush=True)
    return _clock(at) if loud > usual + 7 else ""


def broken_picture(film: Path) -> list:
    """Places where the finished film is black or stands still for long: ["m:ss ..."]."""
    import subprocess

    done = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(film), "-an", "-vf",
                           "scale=180:-2,blackdetect=d=0.25:pic_th=0.995:pix_th=0.05,freezedetect=n=0.0005:d=4", "-f", "null", "-"],
                          capture_output=True, text=True, timeout=600, stdin=subprocess.DEVNULL).stderr
    return ([("black", float(x)) for x in re.findall(r"black_start:([\d.]+)", done)]
            + [("frozen", float(x)) for x in re.findall(r"freeze_start: ([\d.]+)", done)])


PROBLEMS = {"unreadable": "লেখা স্পষ্ট না", "dark": "দৃশ্য বেশি অন্ধকার", "false": "ছবিটা বৈজ্ঞানিকভাবে সন্দেহজনক",
            "distorted": "আকৃতি অস্বাভাবিক", "colour": "একই জিনিসের রং আগের দৃশ্যের সাথে মেলে না"}


def bn(x) -> str:
    return re.sub(r"[0-9]", lambda m: "০১২৩৪৫৬৭৮৯"[int(m[0])], str(x))


def left_over(rows: list, found: dict | None, broken: list, loud: str) -> list:
    """What is still not right in the finished video, in Bangla lines."""
    when = lambda i: bn(rows[i]["start"])
    lines = []
    if found is None:
        lines.append("দৃশ্যগুলো কথার সাথে মিলিয়ে দেখা যায়নি, একবার দেখে নিন।")
    else:
        if found["weak"]:
            lines.append("কথার সাথে ছবির মিল কম: " + ", ".join(map(when, found["weak"][:6])))
        if found["same"]:
            lines.append("একই ছবি আবার এসেছে: " + ", ".join(map(when, found["same"][:6])))
        lines += [f"{when(i)}: {PROBLEMS[what]}" for i, what in found["problems"][:4]]
        if not found["hook"]:
            lines.append("শুরুটা কম আকর্ষণীয় মনে হয়েছে।")
    lines += [f"{bn(_clock(t))}: {'কালো ফ্রেম' if what == 'black' else 'ছবি থেমে আছে'}" for what, t in broken[:3]]
    if loud:
        lines.append(f"{bn(loud)}: শব্দ হঠাৎ জোরে।")
    return lines


def summary(rows: list, problems: list, mended: int, sources: list) -> str:
    """The result, in a few Bangla lines for the message that comes with the video."""
    real = sum(r["real"] == "real" for r in rows)
    lines = [f"🔍 নিজে যাচাই করেছি: {bn(len(rows))}টা দৃশ্য, {bn(real)}টায় আসল ফুটেজ।"]
    if mended:
        lines.append(f"• {bn(mended)}টা দৃশ্য বদলে ভালো ছবি দিয়েছি।")
    lines += [f"• {x}" for x in problems[:5]] or ["• কোনো সমস্যা পাইনি।"]
    if not sources:
        lines.append("• তথ্যগুলো বাইরের কোনো উৎসের সাথে মেলানো যায়নি।")
    return "\n".join(lines)


def report(number, script: dict, rows: list, problems: list, mended: list) -> str:
    """The short report that comes with every video (one Telegram message)."""
    def spans(real: bool) -> str:
        found = [r["start"] for r in rows if (r["real"] == "real") == real]
        return f"{bn(len(found))}টা" + (f" ({bn(', '.join(found))})" if found else "")

    where = {}
    for r in rows:
        if r["source"] != "made by the agent":
            for x in r["source"].split(" | "):
                name = "Wikimedia Commons" if "wikimedia" in x else "Pexels" if "pexels" in x else "NASA"
                where[name] = where.get(name, 0) + 1
    unsure = [r["start"] for r in rows if r["real"] == "real" and "see source page" in r["permission"]]
    out = [f"📋 ভিডিও #{number}-এর রিপোর্ট", "", f"বিষয়: {script.get('topic') or script.get('title')}",
           "", "ফুটেজ ও ছবির উৎস: " + (", ".join(f"{k} ({bn(v)}টা)" for k, v in where.items()) or "নেই, সব নিজের বানানো অ্যানিমেশন"),
           f"আসল দৃশ্য: {spans(True)}", f"অ্যানিমেশন বা শিল্পীর আঁকা: {spans(False)}"]
    if unsure:
        out.append(f"অনুমতি নিশ্চিত হওয়া যায়নি: {bn(', '.join(unsure))}")
    out += ["", "তথ্যের উৎস:", *([f"• {u}" for u in script.get("sources") or []] or ["• বাইরের কোনো উৎসের সাথে মেলানো যায়নি, প্রকাশের আগে নিজে একবার দেখে নিন।"])]
    if script.get("titles"):
        out += ["", "শিরোনামের প্রস্তাব:", *(f"{bn(n)}. {t}" for n, t in enumerate(script["titles"], 1))]
    if script.get("thumbnail"):
        thumbs = [t for t in (script["thumbnail"], script.get("thumbnail2")) if t]
        out += ["", "থাম্বনেইলের প্রস্তাব:", *(f"{bn(n)}. “{t.get('text', '')}”" + (f" + {t['badge']}" if t.get("badge") else "") for n, t in enumerate(thumbs, 1))]
    out += ["", "যাচাইয়ে পাওয়া সমস্যা ও সংশোধন:"]
    out += [f"• {bn(m['start'])}: {m['why']}, ছবি বদলে দিয়েছি" for m in mended]
    out += [f"• {x} (ঠিক করা যায়নি)" for x in problems]
    if not mended and not problems:
        out.append("• কোনো সমস্যা পাইনি।")
    return "\n".join(out)[:4000]
