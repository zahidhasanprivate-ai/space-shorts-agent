"""Real NASA photographs (public domain) for the animated videos.

- planet_photos: a real photo for each planet/star/galaxy that appears, with the black sky made
  transparent, so the drawn planets are replaced by the real ones.
- backdrop: a real deep-space photo (Hubble / Webb / Spitzer) behind the whole video, a different
  one for every video.
"""
from __future__ import annotations

import base64
import io

import requests
from PIL import Image

ASSET = "https://images-api.nasa.gov/asset/{}"
TIMEOUT = (10, 40)

# hand-picked full-disk photos (checked by eye); the first that downloads is used
BODY_PHOTOS = {
    "earth": ["GSFC_20171208_Archive_e002131", "GSFC_20171208_Archive_e001386"],
    "moon": ["PIA00405", "S90-55757"],
    "mars": ["PIA00407", "PIA01249"],
    "jupiter": ["PIA22946", "PIA01262"],
    "saturn": ["PIA05982", "PIA01464"],
    "sun": ["PIA03149", "GSFC_20171208_Archive_e000759"],
    "uranus": ["PIA18182"],
    "neptune": ["PIA02210"],
    "venus": ["PIA00271"],
    "mercury": ["PIA15162"],
    "pluto": ["PIA19952"],
    "nebula": ["PIA03606"],
    "galaxy": ["PIA10200", "PIA15226"],
    "asteroid": ["PIA14894"],
    "rocket": ["NHQ202211160009"],
    "neutron_star": ["GSFC_20171208_Archive_e002159"],
    "universe": ["GSFC_20171208_Archive_e001061"],
    "red_star": ["PIA16680"],
}
# photos whose edges should fade out in a circle (glows, clouds, fields of stars)
ROUND_FADE = {"sun", "nebula", "galaxy", "neutron_star", "universe", "red_star"}

# real deep-space photos for the background; each video gets a different one
BACKDROPS = [
    "carina_nebula", "GSFC_20171208_Archive_e000842", "PIA03096", "GSFC_20171208_Archive_e002074",
    "PIA25433", "hubble-sees-a-legion-of-galaxies_25608651281_o", "GSFC_20171208_Archive_e001651",
    "PIA01322", "GSFC_20171208_Archive_e002105", "GSFC_20171208_Archive_e000118", "PIA14415",
    "PIA13118", "GSFC_20171208_Archive_e002020", "PIA23646", "PIA14728", "PIA13453",
    "GSFC_20171208_Archive_e000687", "GSFC_20171208_Archive_e000877", "PIA09108", "PIA15260",
    "PIA09107", "GSFC_20171208_Archive_e000191", "GSFC_20171208_Archive_e001677",
    "GSFC_20171208_Archive_e000282", "PIA12348", "PIA17563",
]


SKIES = ["Orion Nebula", "Carina Nebula", "Eagle Nebula", "Tarantula Nebula", "Lagoon Nebula", "Trifid Nebula", "Horsehead Nebula",
         "Helix Nebula", "Rosette Nebula", "Veil Nebula", "Whirlpool Galaxy", "Andromeda galaxy", "Pinwheel Galaxy",
         "Sombrero Galaxy", "spiral galaxy", "galaxy cluster", "globular cluster", "star cluster", "star forming region",
         "supernova remnant", "planetary nebula", "Magellanic Cloud", "Milky Way", "interacting galaxies", "Hubble deep field",
         "Webb nebula", "dwarf galaxy", "Cygnus", "Rho Ophiuchi", "Cassiopeia A"]


def _download(nasa_id: str, sizes=("~large.jpg", "~medium.jpg", "~orig.jpg")) -> Image.Image | None:
    try:
        files = requests.get(ASSET.format(nasa_id), timeout=TIMEOUT).json()["collection"]["items"]
        hrefs = [f["href"] for f in files]
        for size in sizes:
            pick = [h for h in hrefs if h.lower().endswith(size)]
            if pick:
                data = requests.get(pick[0].replace("http://", "https://").replace(" ", "%20"),
                                    timeout=TIMEOUT).content
                return Image.open(io.BytesIO(data)).convert("RGB")
    except (requests.RequestException, ValueError, KeyError, OSError) as e:
        print(f"  could not get NASA photo {nasa_id}: {e}", flush=True)
    return None


def _data_url(img: Image.Image, fmt: str = "JPEG") -> str:
    buf = io.BytesIO()
    if fmt == "PNG":
        img.save(buf, "PNG", optimize=True)
    else:
        img.save(buf, "JPEG", quality=88)
    return f"data:image/{fmt.lower()};base64," + base64.b64encode(buf.getvalue()).decode()


def cutout(img: Image.Image, size: int = 720) -> Image.Image:
    """Crop to the object, square, with the black sky turned transparent."""
    lum = img.convert("L")
    box = lum.point(lambda v: 255 if v > 28 else 0).getbbox()
    if box:
        img = img.crop(box)
    w, h = img.size
    side = max(w, h)
    square = Image.new("RGB", (side, side))
    square.paste(img, ((side - w) // 2, (side - h) // 2))
    square = square.resize((size, size), Image.LANCZOS)
    alpha = square.convert("L").point(lambda v: min(255, max(0, (v - 6) * 9)))
    out = square.convert("RGBA")
    out.putalpha(alpha)
    return out


def _round_fade(img: Image.Image, inner: float = 0.78) -> Image.Image:
    """Fade the corners out in a circle (for the Sun's glow and nebulae)."""
    size = img.size[0]
    mask = Image.radial_gradient("L").resize((size, size))  # 0 in the middle, 255 at the corners
    edge = mask.point(lambda v: 255 if v < 128 * inner else max(0, int(255 - (v - 128 * inner) * 255 / (128 * (1 - inner) + 1))))
    from PIL import ImageChops
    img.putalpha(ImageChops.multiply(img.getchannel("A"), edge))
    return img


def planet_photos(names: set) -> dict:
    """{body name: PNG data URL} for the bodies that have a real photo."""
    out = {}
    for name in sorted(names):
        for nasa_id in BODY_PHOTOS.get(name, []):
            img = _download(nasa_id, ("~medium.jpg", "~large.jpg", "~orig.jpg"))
            if img and min(img.size) >= 300:
                cut = cutout(img)
                if name in ROUND_FADE:
                    cut = _round_fade(cut)
                out[name] = _data_url(cut, "PNG")
                print(f"  real photo for {name}: NASA {nasa_id}", flush=True)
                break
    return out


# Earth channels: real photos of Earth taken from orbit instead of deep space
EARTH_BACKDROPS = ["Earth at night from ISS", "aurora from space station", "Sahara desert from space",
                   "Himalayas from space", "ocean from space station", "Earth limb sunrise",
                   "hurricane from space station", "Amazon river from space"]


def _earth_backdrop(variant: int) -> str | None:
    q = EARTH_BACKDROPS[variant % len(EARTH_BACKDROPS)]
    try:
        items = requests.get("https://images-api.nasa.gov/search", params={"q": q, "media_type": "image"},
                             timeout=TIMEOUT).json()["collection"]["items"][:20]
    except (requests.RequestException, ValueError, KeyError):
        return None
    for item in items[(variant // len(EARTH_BACKDROPS)) % 5:]:
        img = _download(item["data"][0]["nasa_id"])
        if img and min(img.size) >= 700:
            img.thumbnail((1600, 1600))
            print(f"  background photo: NASA {item['data'][0]['nasa_id']} ({q})", flush=True)
            return _data_url(img)
    return None


def backdrop(variant: int) -> str | None:
    """A real deep-space photo (Earth channels: Earth from orbit) as a JPEG data URL; consecutive
    video numbers never share one."""
    from . import config

    if config.TOPIC == "earth":
        found = _earth_backdrop(variant)
        if found:
            return found
    from . import footage, seen

    start = (variant * 7) % len(BACKDROPS)
    choice = [b for k in range(len(BACKDROPS)) if not seen.known(b := BACKDROPS[(start + k) % len(BACKDROPS)]) and b not in seen.SHOWN]
    for k in range(3):  # all of those have been in a video: others like them, never shown before
        if len(choice) >= 3:
            break
        try:
            choice += [i for i, _ in footage._nasa_photos(SKIES[(variant + k * 5) % len(SKIES)]) if i not in seen.SHOWN]
        except (requests.RequestException, ValueError, KeyError) as e:
            print(f"  no photos of the sky: {e}", flush=True)
    for nasa_id in [*choice[:6], BACKDROPS[start]]:
        img = _download(nasa_id)
        if img and min(img.size) >= 500:
            img.thumbnail((1600, 1600))
            seen.note(nasa_id)
            print(f"  background photo: NASA {nasa_id}", flush=True)
            return _data_url(img)
    return None


# Maps of whole planets, to wrap round the 3D globes: Solar System Scope, CC BY 4.0 (made from NASA
# data), from Wikimedia Commons.
TEXTURES = {"earth": "earth_daymap", "moon": "moon", "mercury": "mercury", "venus": "venus_atmosphere", "mars": "mars",
            "jupiter": "jupiter", "saturn": "saturn", "uranus": "uranus", "neptune": "neptune", "sun": "sun",
            "earth_clouds": "earth_clouds", "earth_night": "earth_nightmap"}  # so that the Earth can look different
TEXTURE_CREDIT = "Planet maps: Solar System Scope, CC BY 4.0"


def planet_textures(names) -> dict:
    """{name: data URL}; whatever can't be had is drawn without a map."""
    import time

    from . import config

    keep = config.ROOT / ".textures"  # kept between runs by the workflow: Wikimedia limits how often we may ask
    keep.mkdir(exist_ok=True)
    out = {}
    names = set(names) | ({"earth_clouds", "earth_night"} if "earth" in names else set())
    for name in sorted(n for n in names if n in TEXTURES):
        file = keep / f"{name}.jpg"
        url = f"https://commons.wikimedia.org/wiki/Special:FilePath/Solarsystemscope_texture_2k_{TEXTURES[name]}.jpg"
        for attempt in range(2 if "_" in name else 4):
            if file.exists():
                break
            try:
                time.sleep(2 + 12 * attempt)
                resp = requests.get(url, headers={"User-Agent": "space-video-maker/1.0"}, timeout=60)
                resp.raise_for_status()
                if not resp.headers.get("content-type", "").startswith("image/"):
                    raise ValueError("not a picture")
                file.write_bytes(resp.content)
            except (requests.RequestException, ValueError) as e:
                print(f"  map of {name}: {str(e)[:120]}", flush=True)
        if file.exists():
            out[name] = "data:image/jpeg;base64," + base64.b64encode(file.read_bytes()).decode()
    print(f"  {len(out)} planet maps", flush=True)
    return out
