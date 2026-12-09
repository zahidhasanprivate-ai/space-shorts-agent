"""Makes a calm, spacey background music bed with ffmpeg alone: no samples, so no copyright worries.

Two soft chords slowly morph into each other over a low drone, with a faint "space wind" and a
long echo. Every video gets a random key and chord colour, so they don't all sound the same.
"""
from __future__ import annotations

import random
from pathlib import Path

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
         "[m][key]sidechaincompress=threshold=0.03:ratio=6:attack=30:release=600[ducked];"
         "[v][ducked]amix=inputs=2:duration=first:normalize=0,"
         "alimiter=limit=0.95[out]",
         "-map", "[out]", "-ar", "48000", "-ac", "2", str(dest)],
        timeout=300,
    )
    return dest
