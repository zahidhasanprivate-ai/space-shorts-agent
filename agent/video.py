"""Builds a vertical 1080x1920 Shorts video: your voice + NASA images + Bangla subtitles."""
from __future__ import annotations

import re
import subprocess
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageEnhance, ImageFilter

from . import config

W, H, FPS = config.WIDTH, config.HEIGHT, config.FPS
SCALE = 2  # compose frames at 2x so the slow zoom stays smooth
FADE = 0.5  # seconds of cross-fade between images
MAX_BYTES = 19_000_000  # Telegram bots can download at most 20 MB


def run(cmd: list, cwd: Path | None = None, timeout: int = 900) -> str:
    if cmd[0] == "ffmpeg":
        cmd = ["ffmpeg", "-nostdin", *cmd[1:]]  # never wait for keyboard input
    print(f"  $ {' '.join(str(c) for c in cmd)[:200]}", flush=True)
    proc = subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout,
        stdin=subprocess.DEVNULL,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed:\n{proc.stderr[-2000:]}")
    return proc.stdout


@lru_cache(maxsize=None)
def has_subtitles_filter() -> bool:
    out = run(["ffmpeg", "-hide_banner", "-filters"])
    return re.search(r"\sass\s", out) is not None


def duration(path: Path) -> float:
    out = run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1", str(path),
    ])
    return float(out.strip())


# ---------- audio ----------

def speech_bounds(src: Path, pad: float = 0.15) -> tuple:
    """Find where speech starts and ends, using silencedetect.

    (The silenceremove filter hangs forever in ffmpeg 6.1, the version on GitHub's Ubuntu.)
    """
    total = duration(src)
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(src),
         "-af", "silencedetect=noise=-45dB:duration=0.3", "-f", "null", "-"],
        capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
    )
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", proc.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", proc.stderr)]
    begin, finish = 0.0, total
    if starts and starts[0] <= 0.05 and ends:  # silence at the very beginning
        begin = max(0.0, ends[0] - pad)
    # silence that runs to the very end (newer ffmpeg also prints a silence_end at the end of file)
    if starts and (len(starts) > len(ends) or ends[-1] >= total - 0.1):
        finish = min(total, starts[-1] + pad)
    if finish - begin < 1.0:  # nothing sensible found: keep everything
        return 0.0, total
    return begin, finish


def clean_voice(src: Path, dest: Path) -> Path:
    """Trim silence at both ends, cut rumble and hiss, and even out the loudness."""
    begin, finish = speech_bounds(src)
    af = ",".join([
        f"atrim=start={begin:.3f}:end={finish:.3f}",
        "asetpts=PTS-STARTPTS",
        "highpass=f=80",
        "afftdn=nf=-25",
        "loudnorm=I=-14:TP=-1.5:LRA=11",
    ])
    run(["ffmpeg", "-y", "-i", str(src), "-af", af, "-ar", "48000", "-ac", "2", str(dest)],
        timeout=180)
    return dest


# ---------- images ----------

def compose_frame(src: Path, dest: Path) -> Path:
    """Fit any image into 9:16: blurred, darkened copy behind, the full image in front."""
    w, h = W * SCALE, H * SCALE
    img = Image.open(src).convert("RGB")

    # background: cover the whole frame, blur and darken
    bg = img.copy()
    ratio = max(w / bg.width, h / bg.height)
    bg = bg.resize((int(bg.width * ratio) + 1, int(bg.height * ratio) + 1), Image.LANCZOS)
    left, top = (bg.width - w) // 2, (bg.height - h) // 2
    bg = bg.crop((left, top, left + w, top + h))
    bg = bg.filter(ImageFilter.GaussianBlur(40 * SCALE))
    bg = ImageEnhance.Brightness(bg).enhance(0.45)

    # foreground: whole image, as large as fits in the middle area
    box_w, box_h = w, int(h * 0.62)
    ratio = min(box_w / img.width, box_h / img.height)
    fg = img.resize((max(1, int(img.width * ratio)), max(1, int(img.height * ratio))), Image.LANCZOS)
    bg.paste(fg, ((w - fg.width) // 2, (h - fg.height) // 2))
    bg.save(dest, quality=92)
    return dest


# ---------- subtitles ----------

def _ass_escape(text: str) -> str:
    return text.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def _ass_time(t: float) -> str:
    cs = max(0, int(round(t * 100)))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def split_chunks(script: str, max_words: int = 4, max_chars: int = 26) -> list:
    """Split the script into short on-screen pieces; mark sentence ends for a slightly longer pause."""
    sentences = [s.strip() for s in re.split(r"(?<=[।?!])\s+", script.strip()) if s.strip()]
    chunks = []
    for sentence in sentences:
        words = sentence.split()
        current = []
        for word in words:
            if current and (len(current) >= max_words or len(" ".join(current + [word])) > max_chars):
                chunks.append((" ".join(current), False))
                current = []
            current.append(word)
        if current:
            chunks.append((" ".join(current), True))
    return chunks


def write_ass(script: str, title: str, total: float, dest: Path) -> Path:
    """Time each piece in proportion to its length, since you read the script as written."""
    chunks = split_chunks(script)
    weights = [len(text.replace(" ", "")) + (4 if end else 1) for text, end in chunks]
    scale = total / max(1, sum(weights))
    font = config.SUBTITLE_FONT
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
        "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Sub,{font},78,&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,"
        "-1,0,0,0,100,100,0,0,1,6,2,2,70,70,430,1",
        f"Style: Title,{font},62,&H0000E1FF,&H0000E1FF,&H00000000,&H64000000,"
        "-1,0,0,0,100,100,0,0,1,5,2,8,60,60,230,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        f"Dialogue: 0,{_ass_time(0)},{_ass_time(total)},Title,,0,0,0,,{_ass_escape(title)}",
    ]
    t = 0.0
    for (text, _), weight in zip(chunks, weights):
        end = t + weight * scale
        lines.append(
            f"Dialogue: 1,{_ass_time(t)},{_ass_time(end)},Sub,,0,0,0,,{_ass_escape(text)}"
        )
        t = end
    dest.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return dest


# ---------- putting it together ----------

def build(voice: Path, images: list, script: str, title: str, workdir: Path) -> Path:
    """Return the path of the finished MP4."""
    if not images:
        raise RuntimeError("No images to build the video from")
    workdir.mkdir(parents=True, exist_ok=True)
    audio = clean_voice(voice, workdir / "voice.wav")
    total = duration(audio)
    if config.MUSIC:
        from . import music

        bed = music.make(total, workdir / "music.wav")
        audio = music.mix(audio, bed, workdir / "mixed.wav", config.MUSIC_DB)

    frames = [compose_frame(img, workdir / f"frame{i:02d}.jpg") for i, img in enumerate(images)]
    n = len(frames)
    # each clip is long enough that, after cross-fades, the video matches the voice
    clip = (total + (n - 1) * FADE) / n + 0.05
    frames_per_clip = int(clip * FPS) + 1

    inputs = []
    filters = []
    for i, frame in enumerate(frames):
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{clip:.3f}", "-i", frame.name]
        zoom_in = i % 2 == 0
        z = (f"1.0+0.12*on/{frames_per_clip}" if zoom_in
             else f"1.12-0.12*on/{frames_per_clip}")
        filters.append(
            f"[{i}:v]zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d=1:s={W}x{H}:fps={FPS},setsar=1,format=yuv420p[v{i}]"
        )
    last = "v0"
    for i in range(1, n):
        offset = i * (clip - FADE)
        filters.append(
            f"[{last}][v{i}]xfade=transition=fade:duration={FADE}:offset={offset:.3f}[x{i}]"
        )
        last = f"x{i}"

    if has_subtitles_filter():
        write_ass(script, title, total, workdir / "subs.ass")
        # shaping=complex is needed for Bangla: without it the letters of conjuncts come apart
        filters.append(f"[{last}]ass=subs.ass:shaping=complex[vout]")
    else:
        print("WARNING: this ffmpeg has no 'ass' filter; building without subtitles")
        filters.append(f"[{last}]null[vout]")

    out = workdir / "final.mp4"
    bitrate = config.VIDEO_MAX_BITRATE
    for _ in range(3):
        run(
            ["ffmpeg", "-y", *inputs, "-i", audio.name,
             "-filter_complex", ";".join(filters),
             "-map", "[vout]", "-map", f"{n}:a",
             "-c:v", "libx264", "-preset", "medium", "-crf", "23",
             "-maxrate", bitrate, "-bufsize", "4000k", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "128k",
             "-t", f"{total:.3f}", "-movflags", "+faststart", out.name],
            cwd=workdir,
        )
        if out.stat().st_size <= MAX_BYTES:
            return out
        bitrate = f"{int(int(bitrate.rstrip('k')) * 0.7)}k"
    raise RuntimeError("Video is still larger than 20 MB; is the voice message very long?")
