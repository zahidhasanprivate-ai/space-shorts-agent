"""Makes your recorded voice cleaner and nicer to listen to, with free ffmpeg filters.

1. cut the silence at the start and end
2. remove background noise (fans, AC, street) with RNNoise, a small speech-trained neural net
3. shorten long pauses between sentences
4. EQ: less muddiness, more clarity, a little warmth
5. de-esser: softer "স/শ" hiss
6. compressor: quiet and loud parts closer together, like a radio voice
7. a very light room echo (VOICE_ROOM=off to skip)
8. even loudness (-14 LUFS, what YouTube plays at)
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import requests

from . import config
from .video import duration, run, speech_bounds

# RNNoise weights "somnolent-hogwash" (speech with fans, AC, computers), pinned to one commit
RNNOISE_URL = ("https://raw.githubusercontent.com/GregorR/rnnoise-models/"
               "3eee541a283fd3b8f81b85b1748e3b9ccbefa04d/somnolent-hogwash-2018-09-01/sh.rnnn")
RNNOISE_FILE = config.WORK_DIR / "models" / "sh.rnnn"


def _rnnoise_model() -> Path | None:
    if RNNOISE_FILE.exists() and RNNOISE_FILE.stat().st_size > 100_000:
        return RNNOISE_FILE
    try:
        resp = requests.get(RNNOISE_URL, timeout=(10, 60))
        resp.raise_for_status()
        if len(resp.content) < 100_000:
            raise ValueError("file too small")
        RNNOISE_FILE.parent.mkdir(parents=True, exist_ok=True)
        RNNOISE_FILE.write_bytes(resp.content)
        return RNNOISE_FILE
    except (requests.RequestException, ValueError) as e:
        print(f"  RNNoise model not available ({e}); using the simpler noise filter", flush=True)
        return None


def _pauses(path: Path, longer_than: float = 0.55) -> list:
    """Silent stretches inside the speech, as (start, end)."""
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(path),
         "-af", f"silencedetect=noise=-38dB:duration={longer_than}", "-f", "null", "-"],
        capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
    )
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", proc.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", proc.stderr)]
    return [(s, e) for s, e in zip(starts, ends) if s > 0.05]


def enhance(src: Path, dest: Path, workdir: Path | None = None) -> Path:
    workdir = workdir or dest.parent
    begin, finish = speech_bounds(src)

    # pass 1: trim and remove noise
    model = _rnnoise_model()
    denoise = f"arnndn=m='{model}':mix=0.9" if model else "afftdn=nf=-25"
    stage1 = workdir / "voice_denoised.wav"
    run(["ffmpeg", "-y", "-i", str(src), "-af", ",".join([
        f"atrim=start={begin:.3f}:end={finish:.3f}", "asetpts=PTS-STARTPTS",
        "aresample=48000", "highpass=f=80", denoise, "afftdn=nf=-30",
    ]), "-ar", "48000", "-ac", "1", str(stage1)], timeout=300)

    # pass 2: shorten long pauses (keep about 0.45 s of each) and polish the sound
    cuts = [(s + 0.22, e - 0.22) for s, e in _pauses(stage1) if e - s > 0.6]
    filters = []
    if cuts:
        keep = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in cuts)
        filters += [f"aselect='not({keep})'", "asetpts=N/SR/TB"]
        saved = sum(b - a for a, b in cuts)
        print(f"  shortened {len(cuts)} long pauses (-{saved:.1f} s)", flush=True)
    filters += [
        "equalizer=f=250:t=q:w=1.2:g=-3",      # less boxy / muddy
        "equalizer=f=3500:t=q:w=1.4:g=3",      # clearer consonants
        "bass=g=2:f=110",                      # a little warmth
        "deesser=i=0.45:m=0.5:f=0.5",          # softer hiss on স/শ
        "acompressor=threshold=-20dB:ratio=3:attack=8:release=160:makeup=2",
    ]
    if config.VOICE_ROOM:
        filters.append("aecho=0.85:0.9:28|47:0.10|0.06")  # just a touch of space
    filters.append("loudnorm=I=-14:TP=-1.5:LRA=9")
    run(["ffmpeg", "-y", "-i", str(stage1), "-af", ",".join(filters),
         "-ar", "48000", "-ac", "2", str(dest)], timeout=300)
    print(f"  voice: {duration(src):.1f} s recorded -> {duration(dest):.1f} s cleaned", flush=True)
    return dest


def for_telegram(wav: Path, dest: Path) -> Path:
    """A small m4a copy, to send as a before/after sample."""
    run(["ffmpeg", "-y", "-i", str(wav), "-c:a", "aac", "-b:a", "128k", str(dest)])
    return dest
