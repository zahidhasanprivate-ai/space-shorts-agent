"""Plays a song's melody itself (bamboo flute, plucked strings, soft string chords), with plain Python.

Only for songs whose composer died long ago, so the tune is free to use; no recording is copied.
Notes are sargam: S R G M P D N, a dot after the note = lower octave. "S2" = S for 2 beats; "-" lengthens
the bar with silence. Six beats of three make one half line.
"""
from __future__ import annotations

import math
import random
import wave
from array import array
from pathlib import Path

RATE = 32000
STEPS = {"S": 0, "R": 2, "G": 4, "M": 5, "P": 7, "D": 9, "N": 11}
SA = 466.16  # B flat: above the speaking voice, so both stay clear

# ধন ধান্য পুষ্প ভরা, words and music by Dwijendralal Ray (1863-1913): opening and refrain.
# Every row: 12 beats (4 groups of 3), with one chord per group (semitones of its root above Sa, minor?)
DHONO_DHANNE = [
    ("P.2 P.1 S2 S1 S2 S1 S2 S1", "I I I I"),
    ("S2 N.1 R2 R1 R1 G1 R1 S3", "V V V I"),
    ("S2 S1 G2 G1 G1 P1 M1 G1 R1 S.5 N..5", "I I IV V"),
    ("S2 S1 S2 G.5 R.5 M3 G2 G.5 G.5", "I I IV I"),
    ("R1 P1 P1 M2 G1 R1 G1 R1 S2 N.1", "V I V V"),
    ("P.2 N.1 S1 R1 G.5 R.5 N.3 S3", "V I V I"),
    ("P2 P1 P2 P1 P1 D1 P1 M2 G1", "I I IV I"),
    ("R2 R1 R1 G1 M1 G3 M2 M.5 G.5", "V V I IV"),
    ("M1 D1 P1 M1 G1 G1 R1 G1 R1 S2 N.1", "IV I V V"),
    ("P.2 N.1 S2 D.1 D.3 D.2 P.5 M.5", "V I IV IV"),
    ("G2 G1 R1 G1 M1 G1 R1 S1 N.2 N..5 S.5", "I V I V"),
    ("P.2 N.1 S2 R1 G1.5 R.5 N.1 S3", "V I V I"),
]
CHORDS = {"I": (0, 4, 7), "IV": (5, 9, 12), "V": (7, 11, 14)}
TUNES = {"dhono-dhanne": DHONO_DHANNE}


def _notes(row: str) -> list:
    """"N..5" is the low N for half a beat: the first dot belongs to the note, unless what follows
    it is the length itself ("S.5" = S for half a beat, "S.1" = low S for one beat)."""
    out = []
    for word in row.split():
        name, rest = word[0], word[1:]
        low = rest.startswith(".") and rest != ".5"
        if low:
            rest = rest[1:]
        out.append((STEPS[name] - (12 if low else 0), float(rest)))
    return out


def melody(tune: str) -> list:
    notes = []
    for row, _ in TUNES[tune]:
        bar = _notes(row)
        assert abs(sum(n[1] for n in bar) - 12) < 1e-6, row
        notes += bar
    return notes


def make(tune: str, seconds: float, dest: Path) -> Path:
    """The tune stretched to end, on its home note, as the video ends."""
    from .video import run

    rnd = random.Random(16)
    notes = melody(tune)
    beats = sum(n[1] for n in notes)
    tail = 1.6  # the last note rings
    beat = (seconds - tail) / beats
    n = int(seconds * RATE)
    flute, pluck, pad = (array("d", bytes(8 * n)) for _ in range(3))

    # flute: one breath, gliding a little between notes
    phase, t0, freq, breath = 0.0, 0.0, SA * 2 ** (notes[0][0] / 12), 0.0
    for k, (semi, length) in enumerate(notes):
        target = SA * 2 ** (semi / 12)
        last = k == len(notes) - 1
        a, b = int(t0 * RATE), min(n, int((t0 + length * beat + (tail if last else 0)) * RATE))
        same = k > 0 and notes[k - 1][0] == semi
        size = max(1, b - a)
        for i in range(a, b):
            q = (i - a) / RATE
            freq += (target - freq) * 0.0011
            vib = 1 + 0.0045 * min(1.0, max(0.0, (q - 0.22) / 0.35)) * math.sin(2 * math.pi * 5.1 * i / RATE)
            phase += 2 * math.pi * freq * vib / RATE
            env = min(1.0, (0.12 if same else 0.5) + q / 0.07)
            left = (b - i) / RATE
            env *= min(1.0, left / 1.5) if last else min(1.0, 0.45 + left / 0.06)
            env *= 0.86 + 0.14 * math.sin(math.pi * (i - a) / size)
            breath += (rnd.uniform(-1, 1) - breath) * 0.35
            flute[i] = env * (math.sin(phase) + 0.30 * math.sin(2 * phase + 0.4) + 0.13 * math.sin(3 * phase)
                              + 0.04 * math.sin(4 * phase) + 0.035 * breath)
        t0 += length * beat

    # plucked strings: low-high-high on each group of three; soft chords under them
    group = 0
    roots = [c for _, chords in TUNES[tune] for c in chords.split()]
    for name in roots:
        start = group * 3 * beat
        chord = CHORDS[name]
        for j, semi in enumerate((chord[0] - 24, chord[1] - 12, chord[2] - 12)):
            _string(pluck, start + j * beat, SA * 2 ** (semi / 12), 0.9 if j == 0 else 0.5, rnd)
        end = start + 3 * beat + (tail if group == len(roots) - 1 else 0.25)
        a, b = int(start * RATE), min(n, int(end * RATE))
        for semi in chord:
            f = SA / 2 * 2 ** (semi / 12)
            f = f / 2 if f > 420 else f
            w1, w2 = 2 * math.pi * f * 1.0015 / RATE, 2 * math.pi * f * 0.9985 / RATE
            for i in range(a, b):
                env = min(1.0, (i - a) / (0.3 * RATE), (b - i) / (0.25 * RATE if b < n else 1.4 * RATE))
                p1, p2 = w1 * i, w2 * i
                pad[i] += env * (math.sin(p1) + math.sin(p2) + 0.4 * math.sin(2 * p1) + 0.2 * math.sin(3 * p2))
        group += 1

    left, right = array("h"), array("h")
    frames = array("h")
    for i in range(n):
        base = 0.40 * flute[i] + 0.035 * pad[i]
        frames.append(int(max(-1, min(1, 0.6 * (base + 0.20 * pluck[i]))) * 32000))
        frames.append(int(max(-1, min(1, 0.6 * (base + 0.32 * pluck[i]))) * 32000))
    dry = dest.with_name("tune_dry.wav")
    with wave.open(str(dry), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(RATE)
        w.writeframes(frames.tobytes())
    # a warm hall
    run(["ffmpeg", "-y", "-i", str(dry), "-af",
         "lowpass=f=7000,aecho=0.8:0.75:41|67|97|139|211:0.28|0.24|0.2|0.16|0.12,"
         "loudnorm=I=-19:TP=-2:LRA=9,afade=t=in:d=0.3", "-ar", "48000", "-ac", "2", "-t", f"{seconds:.3f}", str(dest)])
    print(f"  played '{tune}': {beats:.0f} beats, {beat * 3:.2f} s per group", flush=True)
    return dest


def _string(out: array, at: float, freq: float, gain: float, rnd: random.Random) -> None:
    """A plucked string (Karplus-Strong)."""
    size = max(2, int(RATE / freq))
    ring = [rnd.uniform(-1, 1) for _ in range(size)]
    for _ in range(2):  # a soft finger, not a pick
        ring = [(ring[k] + ring[k - 1]) / 2 for k in range(size)]
    start = int(at * RATE)
    for i in range(start, min(len(out), start + int(1.8 * RATE))):
        k = (i - start) % size
        v = ring[k]
        ring[k] = 0.4985 * (v + ring[(k + 1) % size])
        out[i] += gain * v


def mix(voice: Path, tune: Path, dest: Path) -> Path:
    """The song stays clearly audible under the voice and rises when it pauses."""
    from .video import run

    run(["ffmpeg", "-y", "-i", str(voice), "-i", str(tune), "-filter_complex",
         "[0]asplit=2[v][key];[1]volume=-1dB[m];"
         "[m][key]sidechaincompress=threshold=0.03:ratio=3:attack=60:release=700[ducked];"
         "[v][ducked]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]",
         "-map", "[out]", "-ar", "48000", "-ac", "2", str(dest)], timeout=300)
    return dest
