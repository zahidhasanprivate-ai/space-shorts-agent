"""Makes a calm, spacey background music bed with ffmpeg alone: no samples, so no copyright worries.

Two soft chords slowly morph into each other over a low drone, with a faint "space wind" and a
long echo. Every video gets a random key and chord colour, so they don't all sound the same.
"""
from __future__ import annotations

import random
import urllib.parse
from pathlib import Path

# Real recorded music that fits the story's mood, by Kevin MacLeod (incompetech.com), free to use
# with credit (CC BY 4.0). Where the file's name differs from the title: "title|file name".
INCOMPETECH = "https://incompetech.com/music/royalty-free/mp3-royaltyfree/"
TRACKS = {
    "mystery": ["Magic Forest", "Penumbra", "Mirage", "Lost Frontier", "River of Io", "Ossuary 3 - Words",
                "Ossuary 7 - Resolve", "Vanishing", "Willow and the Light"],
    "wonder": ["Ascending the Vale", "Frozen Star", "Floating Cities", "Equatorial Complex", "Soaring", "Universal",
               "Odyssey", "Shores of Avalon", "Infinite Perspective", "Night Vigil"],
    "epic": ["Magistar", "Undaunted", "The Descent", "Hero Down", "Majestic Hills", "The Complex", "Stormfront",
             "Impact Lento"],
    "tense": ["Stay the Course", "Static Motion", "Satiate - only strings|Satiate Strings", "Symmetry", "Simplex",
              "Industrial Cinematic", "Redletter", "Crypto"],
    "sad": ["Disquiet", "Lost Time", "Immersed", "Heavy Heart", "The Parting", "At Rest", "Despair and Triumph",
            "SCP-x6x (Hopes)|SCP-x6x"],
    "calm": ["Dreams Become Real", "Reawakening", "Northern Glade|Magic Scout - Nothern Glade", "Airship Serenity",
             "Evening", "Fresh Air", "Jellyfish in Space"],
    "hopeful": ["Inspired", "Dream Culture", "Rumination", "Aretes", "Cipher|Cipher2"],
}
MOODS = list(TRACKS)


def track(mood: str, number: int, seconds: float, dest: Path, avoid: list | None = None) -> str | None:
    """Download a piece that fits the mood, cut to length; returns its title, or None if none could
    be had. number: the video's number; avoid: titles used in the channel's latest videos."""
    import requests

    from . import config
    from .video import duration, run

    names = TRACKS.get(mood) or TRACKS["wonder"]
    start = (number * 5 + 3 * list(config.CHANNELS).index(config.CHANNEL)) % len(names)
    order = names[start:] + names[:start]
    order.sort(key=lambda n: n.split("|")[0] in (avoid or []))  # the recently used ones last
    for entry in order[:4]:
        title, _, file = entry.partition("|")
        raw = dest.with_name("track.mp3")
        try:
            resp = requests.get(INCOMPETECH + urllib.parse.quote((file or title) + ".mp3"), timeout=(15, 120),
                                headers={"User-Agent": "Mozilla/5.0 (video maker)"})
            resp.raise_for_status()
            raw.write_bytes(resp.content)
            length = duration(raw)
            if length < 60:
                raise ValueError("too short")
            loop = ["-stream_loop", "2"] if length < seconds + 2 else []
            run(["ffmpeg", "-y", *loop, "-i", str(raw), "-af",
                 f"silenceremove=start_periods=1:start_threshold=-50dB,loudnorm=I=-24:TP=-3:LRA=8,"
                 f"afade=t=in:d=1.2,apad,atrim=0:{seconds:.3f},afade=t=out:st={max(0, seconds - 3):.2f}:d=3",
                 "-ar", "48000", "-ac", "2", str(dest)], timeout=300)
            print(f"  music: '{title}' by Kevin MacLeod, mood {mood}", flush=True)
            return title
        except (requests.RequestException, RuntimeError, ValueError, OSError) as e:
            print(f"  could not use music '{title}': {str(e)[:150]}", flush=True)
    return None


def credit(title: str) -> str:
    return f'"{title}" Kevin MacLeod (incompetech.com), CC BY 4.0: creativecommons.org/licenses/by/4.0/'

ROOTS = [82.41, 87.31, 98.00, 110.00, 116.54, 130.81]  # E2 F2 G2 A2 Bb2 C3
# chord shapes in semitones above the root (open, airy voicings)
SHAPES = [
    [0, 7, 12, 15, 19],  # minor
    [0, 7, 12, 14, 19],  # sus2
    [0, 7, 12, 16, 23],  # major 7
    [0, 7, 14, 15, 22],  # minor 9
]
# the second chord, in semitones from the first chord's root
MOVES = [-4, -2, 3, 5, -5]


def _hz(root: float, semitones: float) -> float:
    return root * 2 ** (semitones / 12)


def make(seconds: float, dest: Path, seed: int | None = None) -> Path:
    """Write a stereo WAV music bed of the given length."""
    from .video import run

    rnd = random.Random(seed)
    root = rnd.choice(ROOTS)
    chord_a = [_hz(root, s) for s in rnd.choice(SHAPES)]
    root_b = _hz(root, rnd.choice(MOVES))
    chord_b = [_hz(root_b, s) for s in rnd.choice(SHAPES)]
    period = rnd.choice([12, 16, 20])  # seconds for a full A -> B -> A cycle
    dur = seconds + 1

    parts = []
    labels = []

    def note(freq: float, weight_expr: str, level: float) -> None:
        i = len(labels)
        # two slightly detuned sines make a soft, moving "chorus" sound
        parts.append(
            f"sine=frequency={freq:.3f}:sample_rate=48000:duration={dur:.2f}[n{i}a];"
            f"sine=frequency={freq * 1.004:.3f}:sample_rate=48000:duration={dur:.2f}[n{i}b];"
            f"[n{i}a][n{i}b]amix=inputs=2:normalize=0,"
            f"tremolo=f={rnd.uniform(0.1, 0.3):.3f}:d={rnd.uniform(0.2, 0.5):.2f},"
            f"volume=eval=frame:volume='{level}*({weight_expr})'[n{i}]"
        )
        labels.append(f"[n{i}]")

    fade_a = f"0.5+0.5*cos(2*PI*t/{period})"
    fade_b = f"0.5-0.5*cos(2*PI*t/{period})"
    for f in chord_a:
        note(f, fade_a, 0.10)
    for f in chord_b:
        note(f, fade_b, 0.10)
    note(root / 2, "1", 0.16)  # low drone under everything

    i = len(labels)
    parts.append(
        f"anoisesrc=color=pink:amplitude=0.25:sample_rate=48000:duration={dur:.2f}:seed={rnd.randint(1, 99999)},"
        f"lowpass=f=500,highpass=f=80,"
        f"volume=eval=frame:volume='0.12*(0.6+0.4*sin(2*PI*t/{rnd.choice([7, 9, 11])}))'[n{i}]"
    )
    labels.append(f"[n{i}]")

    fade_out_start = max(0.0, seconds - 3.0)
    parts.append(
        "".join(labels)
        + f"amix=inputs={len(labels)}:normalize=0,"
        "lowpass=f=1800,"
        "aecho=0.8:0.7:700|1300:0.35|0.25,"  # big, spacey echo
        "aformat=channel_layouts=stereo,"
        f"afade=t=in:d=3,afade=t=out:st={fade_out_start:.2f}:d=3,"
        f"atrim=0:{seconds:.3f},"
        "loudnorm=I=-26:TP=-3:LRA=11[out]"
    )
    run(
        ["ffmpeg", "-y", "-filter_complex", ";".join(parts), "-map", "[out]",
         "-ar", "48000", str(dest)],
        timeout=300,
    )
    return dest


def mix(voice: Path, music: Path, dest: Path, music_db: float = -6.0) -> Path:
    """Put the music under the voice; it ducks further whenever you speak."""
    from .video import run

    run(
        ["ffmpeg", "-y", "-i", str(voice), "-i", str(music), "-filter_complex",
         f"[1]volume={music_db}dB[m];"
         "[0]asplit=2[v][key];"
         "[m][key]sidechaincompress=threshold=0.04:ratio=3.5:attack=80:release=900[ducked];"
         "[v][ducked]amix=inputs=2:duration=first:normalize=0,"
         "alimiter=limit=0.95[out]",
         "-map", "[out]", "-ar", "48000", "-ac", "2", str(dest)],
        timeout=300,
    )
    return dest
