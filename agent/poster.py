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
Return ONLY JSON: {{"thumbnails": [{{"thumbnail": 1, "picture": 3, "shows": "...", "strength": 4}}]}}"""

FRAME = """Each numbered picture is one way to cut a photo for the thumbnail of a short video. The words will cover the dark part.

{ideas}
For each thumbnail choose, among its own numbers only, the frame in which the thing it speaks of is seen best at a glance on a phone:
as LARGE as possible, whole enough to be recognised at once, and in the bright part, not under the dark. A frame without that thing
is worthless, however pretty. "seen": true only if the thing itself is clearly in the bright part of that frame.

Return ONLY JSON: {{"thumbnails": [{{"thumbnail": 1, "frame": 7, "seen": true}}]}}"""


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
    """{thumbnail position: picture position} of those good enough."""
    out, taken = {}, set()
    for row in answer["thumbnails"]:
        at, n = int(row["thumbnail"]) - 1, int(row.get("picture") or 0) - 1
        if not (0 <= at < wanted and 0 <= n < count) or n in taken or int(row.get("strength") or 0) < (3 if config.TOPIC == "earth" else 4):
            continue
        taken.add(n)
        out[at] = n
        print(f"  thumbnail {at + 1}: picture {n + 1}, strength {row.get('strength')}: {str(row.get('shows', ''))[:90]}", flush=True)
    return out


def frames(width: int, height: int, over: bool) -> list:
    """Ways to put a picture behind the words: [(x, y, w, h)] of the whole thumbnail, in parts of the picture. A frame may
    reach beyond the picture above and below (the rest is filled with its own blur)."""
    w, h = 0.5625 * height / width, 1.0
    if w > 1:  # narrower than the thumbnail
        w, h = 1.0, width / 0.5625 / height
    clear = 0.64 if over else 0.36  # the middle of the part that stays free of words
    out = [(x * (1 - w) / 4, (1 - h) * 0.5, w, h) for x in (range(5) if w < 0.8 else (2,))]
    for wide in (1.7, 2.6):  # further back, for something long
        if w * wide <= 1.02:
            z = min(1.0, w * wide)
            out += [(x * (1 - z) / 2, 0.5 - h * wide * clear, z, h * wide) for x in range(3)]
    if min(width, height) >= 900:  # closer
        z = 0.6
        out += [(x * (1 - w * z) / 3, y * (1 - h * z) / 2, w * z, h * z) for y in range(3) for x in range(4)]
    return out


def _tiles(options: list) -> bytes:
    """The frames as they will look, the part under the words darkened. options: [(picture, frame, over)]."""
    from PIL import Image, ImageDraw, ImageFont

    wide, tall, strip, cols = 180, 320, 34, 8
    sheet = Image.new("RGB", (wide * cols, (tall + strip) * ((len(options) - 1) // cols + 1)), "#d8d8d8")
    pen = ImageDraw.Draw(sheet)
    for n, (img, (x, y, w, h), over) in enumerate(options):
        k = (wide - 6) / (w * img.width)
        tile = Image.new("RGB", (wide - 6, tall - 6), "#333")
        left, top, right, bottom = x * img.width, max(0.0, y) * img.height, (x + w) * img.width, min(1.0, y + h) * img.height
        part = img.crop((round(left), round(top), round(right), round(bottom)))
        part = part.resize((wide - 6, max(1, round((bottom - top) * k))))
        tile.paste(part, (0, round((top - y * img.height) * k)))
        zone = (0, 0, wide - 6, round(tall * 0.42)) if over else (0, round(tall * 0.57), wide - 6, tall)
        tile.paste(Image.eval(tile.crop(zone), lambda v: v // 5), zone[:2])
        px, py = n % cols * wide, n // cols * (tall + strip)
        sheet.paste(tile, (px + 3, py + strip))
        pen.text((px + 6, py), str(n + 1), fill="black", font=ImageFont.load_default(size=28))
    data = io.BytesIO()
    sheet.save(data, "JPEG", quality=86)
    return data.getvalue()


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
    ideas = [f'Thumbnail {n}: the words "{data[k].get("text", "")}"; to be seen: {data[k].get("picture") or "what the words name"}'
             for n, (k, _) in enumerate(keys, 1)]
    chosen = _ask_gemini(ASK.format(title=re.sub(r"\s+", " ", title), ideas="\n".join(ideas) + "\n"), lambda d: read(d, len(pictures), len(keys)),
                         "choice of the thumbnail pictures", images=[_sheet(pictures)], light=True, sharp=True)
    if not chosen:
        return
    options, mine = [], {}  # every way to cut each of them, looked at as it will be seen
    for at, n in sorted(chosen.items()):
        img, over = pictures[n][0], int(data[keys[at][0]].get("layout") or 0) % 2 == 1
        first = len(options)
        options += [(img, f, over) for f in frames(img.width, img.height, over)]
        mine[at] = range(first, len(options))

    def framed(d):
        out = {}
        for row in d["thumbnails"]:
            at, n = int(row["thumbnail"]) - 1, int(row.get("frame") or 0) - 1
            if at in mine and n in mine[at] and row.get("seen") is not False:
                out[at] = n
        if not out and any(r.get("seen") is not False for r in d["thumbnails"]):
            raise ValueError("a frame of the wrong picture")
        return out

    sheet = _tiles(options)
    (config.WORK_DIR / "sheet").mkdir(parents=True, exist_ok=True)
    (config.WORK_DIR / "sheet" / "frames.jpg").write_bytes(sheet)
    asked = "".join(f"{ideas[at]}. Its frames: {mine[at][0] + 1} to {mine[at][-1] + 1}.\n" for at in mine)
    best = _ask_gemini(FRAME.format(ideas=asked), framed, "framing of the thumbnails", images=[sheet], light=True, sharp=True)
    pics = data.setdefault("pics", [])
    for at, n in best.items():
        img, frame, _ = options[n]
        img = img.copy()
        img.thumbnail((2600, 2600))
        pics.append(_data_url(img))
        data[keys[at][1]] = {"pic": len(pics) - 1, "frame": [round(v, 4) for v in frame]}
        footage.USED_URLS.extend(pictures[chosen[at]][1])
        print(f"  thumbnail {at + 1}: frame {n + 1}", flush=True)
