"""Film for scenes of which there is no real video and no picture anywhere: made by AI, on GitHub's free machines
(ai-footage.yml, one machine for every scene). It is always marked as AI: in the shot list, the report, the description and on YouTube."""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from pathlib import Path

from . import config, footage, github

MOST = 2 if config.WIDE else 3  # scenes in one video: four channels share about twenty free machines
PATIENCE = 70 * 60  # seconds to wait for the clips
KIND = "ai-film"  # how such a clip is named among the sources

ASK = """For these scenes of a short documentary no real film and no photo exists in the free libraries. An AI will make a few seconds of
photorealistic film for some of them: first a still picture from your "picture", then movement from your "motion".

Story: {title}

Scenes:
{scenes}

For every scene write, in English:
- "picture": one vertical, photorealistic documentary picture of the very thing the words are about: the exact species, place, object or process
  with the traits that tell it apart (colour, shape, size, surroundings, season), and in plain words how it differs from the better known
  thing it is easily mistaken for (a white-tailed eagle: head pale brown like its body, not white), where it is, the light and how near the camera is. One
  clear subject, large, in the upper two thirds. True to science: nothing the story does not say.
- "motion": what moves and how the camera moves, small and natural (water flows, grass bends, the animal turns its head, slow push forward).
- "make": false if AI must not picture it: a named or recognisable person, a historic event, a document, map, number or text, an experiment or
  discovery shown as if it had been filmed, people suffering, a real place, building or landform known by its own name
  (AI invents its shape, and viewers would believe it); or if it is only an idea that cannot be seen.
Never ask for letters, logos, faces of people, or several pictures in one.

Return ONLY JSON: {{"scenes": [{{"scene": 3, "make": true, "picture": "...", "motion": "..."}}]}}"""

LOOK = """These pictures come from short AI-made film clips for a documentary about "{title}". Two pictures of each clip, early and late, stand side by
side; the clip's number is in the grey strip above them.
{lines}

For every clip first write "seen": what the pictures show, plainly, as if you had not read the words (material, shape, colours, surroundings; is it under
water, on land, in a room; a man-made thing or a natural one). Then compare that with what a real photo of the thing looks like. "good" is true only if a viewer would take it for a natural film of what the words are about, and nothing is wrong: no melted or extra limbs,
wings, eyes or heads, no thing that changes into another, no garbled letters, no impossible shape, not another animal or place than the one meant,
no man-made looking pipe or wall where nature should be, no water surface in the deep sea.
Be strict about the species, landform or object: compare its known traits with what you see (a white head means a bald eagle, not a white-tailed eagle).
If you are not sure that it is the right one, it is not good.
"why": a few words if it is not good.

Return ONLY JSON: {{"clips": [{{"clip": 1, "seen": "...", "good": true, "why": ""}}]}}"""


def _orders(scenes: list, wanted: list, title: str) -> list:
    """What to make: [{"id": scene index, "picture", "motion", "seed"}]."""
    from .writer import _ask_gemini

    def check(d):
        rows = d["scenes"] if isinstance(d, dict) else d
        out = []
        for r in rows:
            i = int(r["scene"])
            if i in wanted and r.get("make") is not False and len(str(r.get("picture") or "")) > 30 and r.get("motion"):
                out.append({"id": str(i), "picture": "Photorealistic documentary photograph. " + str(r["picture"])[:700],
                            "motion": str(r["motion"])[:400] + " Realistic documentary footage.", "seed": 100 + i, **({"wide": True} if config.WIDE else {})})
        return out

    return _ask_gemini((ASK.replace("one vertical,", "one wide 16:9,").replace("in the upper two thirds", "in the middle") if config.WIDE else ASK).format(title=title, scenes="\n".join(
        f'{i}. looking for "{scenes[i].get("query", "")}", narrator: "{scenes[i].get("say", "")}"' for i in wanted)),
        check, "orders for AI film", light=True)


def _look(clips: list, scenes: list, title: str, workdir: Path) -> set:
    """Which clips ([(scene index, frames)]) are fit to be shown."""
    from io import BytesIO

    from PIL import Image, ImageDraw, ImageFont

    from .writer import _ask_gemini

    wide, tall, strip = (480, 270, 52) if config.WIDE else (270, 480, 52)
    sheet = Image.new("RGB", (wide * 2 * len(clips) + 20 * len(clips), tall + strip), "#d8d8d8")
    pen = ImageDraw.Draw(sheet)
    for n, (_, frames) in enumerate(clips):
        x = n * (wide * 2 + 20)
        for k, at in enumerate((0.12, 0.9)):
            sheet.paste(Image.open(frames[int((len(frames) - 1) * at)]).convert("RGB").resize((wide - 6, tall - 6)), (x + k * wide, strip))
        pen.text((x + 8, 2), str(n + 1), fill="black", font=ImageFont.load_default(size=42))
    data = BytesIO()
    sheet.save(data, "JPEG", quality=88)
    (workdir / "ai_clips.jpg").write_bytes(data.getvalue())

    def check(d):
        rows = {int(r["clip"]): (r.get("good") is True, str(r.get("why") or "")) for r in (d["clips"] if isinstance(d, dict) else d)}
        if not all(n in rows for n in range(1, len(clips) + 1)):
            raise ValueError("not every clip was looked at")
        return rows

    rows = _ask_gemini(LOOK.format(title=title, lines="\n".join(f'{n}: must show "{scenes[i].get("query", "")}", narrator "{scenes[i].get("say", "")}"' for n, (i, _) in enumerate(clips, 1))),
                       check, "check of the AI film", images=[data.getvalue()], light=True, sharp=True)
    for n, (i, _) in enumerate(clips, 1):
        if not rows[n][0]:
            print(f"  AI film for '{scenes[i].get('query')}' is not good enough: {rows[n][1][:100]}", flush=True)
    return {i for n, (i, _) in enumerate(clips, 1) if rows[n][0]}


def fill(data: dict, clips: dict, title: str, workdir: Path) -> list:
    """Film for the footage scenes that have nothing yet, then for those that only have a general picture of the story
    (it stays if the film is no good); the longest ones first. Returns the scenes that got some."""
    scenes = data["scenes"]
    bare = [i for i, s in enumerate(scenes) if s["type"] == "footage" and (not clips.get(i) or s.get("general"))]
    if not bare or not (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")):
        return []
    bare.sort(key=lambda i: (bool(clips.get(i)), scenes[i]["start"] - scenes[i]["end"]))
    ready = {int(o["id"]): o for o in _orders(scenes, bare, title)}
    orders = [ready[i] for i in bare if i in ready][:MOST]
    if not orders:
        print("  no scene that AI should picture", flush=True)
        return []
    started = time.time()
    tag = f"{os.environ.get('GITHUB_RUN_ID', 'local')}-{uuid.uuid4().hex[:8]}"
    github.start_film(tag, orders)
    print(f"  AI film ordered for {len(orders)} of {len(bare)} scenes without a real picture of their own", flush=True)
    run = github.wait_film(tag, PATIENCE)
    if not run:
        print("  the AI film did not come in time", flush=True)
        return []
    workdir.mkdir(parents=True, exist_ok=True)
    got = []
    for n, order in enumerate(orders):
        i, file = int(order["id"]), workdir / f"ai{order['id']}.mp4"
        try:
            github.artifact_file(run, f"clip-{n}", "clip.mp4", file)
            frames = footage.frames(file, workdir / f"ai{i}")
            lit = steady(frames)
            if len(lit) < len(frames):
                print(f"  AI film for '{scenes[i].get('query')}' goes dark: {len(lit)} of {len(frames)} frames kept", flush=True)
            frames = lit
            if len(frames) > 30:
                got.append((i, frames))
        except Exception as e:
            print(f"  no AI film for '{scenes[i].get('query')}': {str(e)[:120]}", flush=True)
    good = _look(got, scenes, title, workdir) if got else set()
    for i, frames in got:
        if i not in good:
            continue
        s = scenes[i]
        need = int((s["end"] - s["start"] + 0.6) * 30)
        for ref in s.get("refs") or []:  # the general picture is not shown after all
            if ref in footage.USED_URLS and not any(ref in (o.get("refs") or []) for o in scenes if o is not s):
                footage.USED_URLS.remove(ref)
        clips[i] = stretch(frames, need)
        for key in ("label", "mark", "nasa", "art", "general"):
            s.pop(key, None)
        s.update(ai=True, own=True, refs=[f"{KIND}:{re.sub(r'[^a-z0-9]+', '-', str(s.get('query', '')).lower())}"])
    print(f"  AI film for {len(good)} scenes, {time.time() - started:.0f} s", flush=True)
    return sorted(good)


def steady(frames: list) -> list:
    """The clip up to where its picture falls apart into darkness; nothing if it is dark from the start."""
    from PIL import Image, ImageStat

    step, first = 5, None
    for k in range(0, len(frames), step):
        light = ImageStat.Stat(Image.open(frames[k]).convert("L").resize((64, 36) if config.WIDE else (36, 64))).mean[0]
        first = light if first is None else first
        if light < 14 or light < first * .45:
            return frames[:max(0, k - 2 * step)]
    return frames


def stretch(frames: list, need: int) -> list:
    """Fill the scene: a little slower at most, then back and forth."""
    slow = min(max(need / len(frames), 1.0), 1.35)
    out = [frames[min(int(k / slow), len(frames) - 1)] for k in range(int(len(frames) * slow))]
    while len(out) < need:
        out += out[::-1][1: need - len(out) + 1]
    return out[:need]
