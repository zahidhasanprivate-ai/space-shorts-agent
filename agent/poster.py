"""Finds the real picture for each thumbnail: the one that shows at a glance what the video is about, and where in it."""
import io
import re
from pathlib import Path

from . import config, footage

ASK = """These numbered pictures could stand on the thumbnail of a short science video. The thumbnail is seen small, for half a second.

The video: {title}
{ideas}
For each thumbnail choose the ONE picture on which the thing it speaks of is itself to be seen, large, sharp and striking (the frog
itself, not the forest it lives in; the stone with its track, not the empty plain; glowing water, not a pipe). Colour, contrast and
something strange or dangerous going on count for much; empty, dark, flat or crowded pictures lose. Never one with letters, a
diagram, several pictures in one, or people who have nothing to do with it. Two different pictures for two thumbnails.

"strength": 5 = nobody could scroll past it, 4 = the thing is clearly seen, 3 = it is there but dull, 2 = only its surroundings, 1 = nothing fits.
"box": where that thing is in the picture, [left, top, right, bottom], each from 0 to 1000 across that one picture, close round it.

Return ONLY JSON: {{"thumbnails": [{{"thumbnail": 1, "picture": 3, "shows": "...", "strength": 4, "box": [200, 300, 700, 800]}}]}}"""


def _candidates(clips: dict, wishes: list, workdir: Path) -> list:
    """[(picture, reference or None)]: photos searched for the thumbnails, then what the film itself shows."""
    from PIL import Image

    found, used = [], set(footage.USED_URLS)
    for n, wish in enumerate(dict.fromkeys(w for w in wishes if w)):
        for k in range(3):
            before = len(footage.USED_URLS)
            try:
                file = footage.photo(wish, workdir / f"poster{n}_{k}.jpg", used)
                if not file:
                    break
                found.append((Image.open(file).convert("RGB"), footage.USED_URLS[before:]))
            except Exception as e:
                print(f"  no thumbnail photo for '{wish}': {type(e).__name__}", flush=True)
                break
            finally:
                del footage.USED_URLS[before:]  # only a chosen one counts as used
    film = [clips[i] for i in sorted(clips) if clips[i]]
    if len(film) > 18:
        film = film[::-(-len(film) // 18)]
    for frames in film:
        try:
            found.append((Image.open(frames[int(len(frames) * 0.4)]).convert("RGB"), []))
        except OSError:
            pass
    return found


def _sheet(pictures: list) -> bytes:
    """The whole pictures, uncut, with their numbers."""
    from PIL import Image, ImageDraw, ImageFont

    size, strip, cols = 380, 46, 5
    sheet = Image.new("RGB", (size * cols, (size + strip) * ((len(pictures) - 1) // cols + 1)), "#d8d8d8")
    pen = ImageDraw.Draw(sheet)
    for n, (img, _) in enumerate(pictures):
        small = img.copy()
        small.thumbnail((size - 8, size - 8))
        x, y = n % cols * size, n // cols * (size + strip)
        sheet.paste(small, (x + 4, y + strip))
        pen.text((x + 8, y + 2), str(n + 1), fill="black", font=ImageFont.load_default(size=38))
    data = io.BytesIO()
    sheet.save(data, "JPEG", quality=86)
    return data.getvalue()


def read(answer: dict, count: int, wanted: int) -> dict:
    """{thumbnail position: (picture position, [x0, y0, x1, y1] in parts of the picture)} of those good enough."""
    out, taken = {}, set()
    for row in answer["thumbnails"]:
        at, n = int(row["thumbnail"]) - 1, int(row.get("picture") or 0) - 1
        if not (0 <= at < wanted and 0 <= n < count) or n in taken or int(row.get("strength") or 0) < (3 if config.TOPIC == "earth" else 4):
            continue
        box = [min(1.0, max(0.0, float(v) / 1000)) for v in row["box"]]
        if len(box) != 4 or box[2] - box[0] < 0.03 or box[3] - box[1] < 0.03:
            box = [0.2, 0.2, 0.8, 0.8]
        taken.add(n)
        out[at] = (n, box)
        print(f"  thumbnail {at + 1}: picture {n + 1}, strength {row.get('strength')}: {str(row.get('shows', ''))[:90]}", flush=True)
    return out


def choose(data: dict, clips: dict, title: str, workdir: Path) -> None:
    """Puts the chosen pictures into data["pics"] and says in "thumb_own" / "thumb_own2" which they are."""
    from .imagery import _data_url
    from .writer import _ask_gemini

    # in space a 3D moment is the better poster, unless the story is about something people have photographed
    keys = [(k, own) for k, own in (("thumbnail", "thumb_own"), ("thumbnail2", "thumb_own2"))
            if data.get(k) and not (config.TOPIC == "space" and (data[k].get("scene") or not data[k].get("picture")))]
    if not keys:
        return
    pictures = _candidates(clips, [data[k].get("picture") for k, _ in keys], workdir)
    if not pictures:
        return
    ideas = "".join(f'Thumbnail {n}: the words "{data[k].get("text", "")}"; to be seen: {data[k].get("picture") or "what the words name"}\n'
                    for n, (k, _) in enumerate(keys, 1))
    chosen = _ask_gemini(ASK.format(title=re.sub(r"\s+", " ", title), ideas=ideas), lambda d: read(d, len(pictures), len(keys)),
                         "choice of the thumbnail pictures", images=[_sheet(pictures)], light=True, sharp=True)
    pics = data.setdefault("pics", [])
    for at, (n, box) in chosen.items():
        img, refs = pictures[n]
        img = img.copy()
        img.thumbnail((2400, 2400))
        pics.append(_data_url(img))
        data[keys[at][1]] = {"pic": len(pics) - 1, "box": box}
        footage.USED_URLS.extend(refs)
