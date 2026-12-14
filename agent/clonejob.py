"""Narration in the owner's voice, fast enough for a full video: the slow voice change is split
into short pieces that many GitHub machines convert at the same time (.github/workflows/voice-clone.yml).

  prepare : Gemini reads the text dramatically (voice Fenrir); the owner's reference recording is
            made studio-clean; the reading is cut at its pauses into pieces of about PIECE seconds.
  piece N : Seed-VC changes piece N into the owner's voice (one machine per piece).
  finish  : the pieces are joined, made studio-clean by the AI enhancer, and sent to Telegram.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import align, clonetest as ct, config, state as st, telegram as tg
from .video import duration, run

PIECE = float(os.environ.get("CLONE_PIECE_SECONDS", "8"))
VOICE = os.environ.get("TTS_VOICE", "Fenrir")


def _pieces(wav: Path, outdir: Path) -> list:
    """Cut at the middle of pauses, each piece at most about PIECE seconds."""
    total = duration(wav)
    speech = align.speech_parts(wav)
    gaps = [(a[1] + b[0]) / 2 for a, b in zip(speech, speech[1:])]
    cuts, start = [], 0.0
    while total - start > PIECE * 1.3:
        inside = [g for g in gaps if start + 2.0 < g <= start + PIECE]
        cut = inside[-1] if inside else min((g for g in gaps if g > start + 2.0), default=total)
        if cut >= total:
            break
        cuts.append(cut)
        start = cut
    bounds = [0.0, *cuts, total]
    files = []
    for i, (a, b) in enumerate(zip(bounds, bounds[1:])):
        dest = outdir / f"piece{i:02d}.wav"
        run(["ffmpeg", "-nostdin", "-y", "-i", str(wav), "-ss", f"{a:.3f}", "-to", f"{b:.3f}", str(dest)])
        files.append(dest)
    return files


def prepare(outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    state = st.load()
    job = ct._source_job(state)
    work = config.WORK_DIR / "clonejob"
    work.mkdir(parents=True, exist_ok=True)
    part0 = tg.download_file(job["voice_parts"][0], work / "part0.ogg")
    clean = ct._clean(part0, work / "part0.wav")
    ref, _ = ct.reference(clean, job["parts"][0]["text"], work, longest=25)
    ref = ct.ai_enhance(ref, work / "ref_studio.wav") or ref
    shutil.copy(ref, outdir / "ref.wav")

    text = os.environ.get("CLONE_TEXT") or ct._test_text(state, words=50)
    src = ct.gemini_speak(text, VOICE, outdir / "source.wav")
    # one pitch shift for every piece (from the source's pitch to yours), so all pieces match
    shift = round(12 * math.log2(ct._pitch(ref) / ct._pitch(src)))
    files = _pieces(src, outdir)
    meta = {"text": text, "pieces": len(files), "shift": shift, "source_seconds": duration(src)}
    (outdir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False))
    print(f"  {len(files)} pieces, pitch shift {shift} semitones", flush=True)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"pieces={json.dumps(list(range(len(files))))}\n")


def piece(index: int, indir: Path, outdir: Path) -> None:
    indir, outdir = indir.resolve(), outdir.resolve()  # Seed-VC runs in its own folder
    meta = json.loads((indir / "meta.json").read_text())
    src = indir / f"piece{index:02d}.wav"
    outdir.mkdir(parents=True, exist_ok=True)
    tmp = outdir / f"tmp{index:02d}"
    ct._patch_seed_vc()
    subprocess.run(
        [sys.executable, "inference.py", "--source", str(src), "--target", str(indir / "ref.wav"),
         "--output", str(tmp), "--diffusion-steps", os.environ.get("CLONE_STEPS", "40"),
         "--length-adjust", "1.0", "--inference-cfg-rate", "0.7", "--f0-condition", "True",
         "--auto-f0-adjust", "False", "--semi-tone-shift", str(meta["shift"]), "--fp16", "False"],
        cwd=ct.SEED_VC, check=True, timeout=3600,
    )
    made = sorted(tmp.glob("*.wav"))[-1]
    shutil.move(str(made), outdir / f"out{index:02d}.wav")
    shutil.rmtree(tmp, ignore_errors=True)


def finish(indir: Path, piecedir: Path) -> None:
    meta = json.loads((indir / "meta.json").read_text())
    work = config.WORK_DIR / "clonejob"
    work.mkdir(parents=True, exist_ok=True)
    outs = [next(piecedir.glob(f"**/out{i:02d}.wav"), None) for i in range(meta["pieces"])]
    missing = [i for i, p in enumerate(outs) if p is None]
    if missing:
        raise SystemExit(f"pieces missing: {missing}")
    lst = work / "pieces.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in outs))
    joined = run_concat(lst, work / "joined.wav")
    final = ct.ai_enhance(joined, work / "joined_ai.wav") or joined
    final = ct.studio(final, work / "final.wav")
    tg.send_message("🎙️ ১ নম্বর কণ্ঠের পড়া, আপনার গলায় বদলানো (পরিষ্কার রাখার পুরো ব্যবস্থাসহ)।\n\n"
                    + meta["text"])
    ct._send(indir / "source.wav", "বদলের আগে: ১ নম্বর কণ্ঠ", "👆 Gemini-র কণ্ঠ, বদলানোর আগে")
    ct._send(final, "আপনার গলায় (১ নম্বরের আবেগ)", "👆 একই পড়া, আপনার গলায়: ভিডিওতে এমনই যাবে।")
    tg.send_message("🎧 শুনে বলুন: আবেগ আর পরিষ্কার ভাব কি বদলের আগের মতোই আছে?")


def run_concat(lst: Path, dest: Path) -> Path:
    run(["ffmpeg", "-nostdin", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-ar", "44100",
         "-ac", "1", str(dest)])
    return dest


if __name__ == "__main__":
    step = sys.argv[1]
    if step == "prepare":
        prepare(Path(sys.argv[2]))
    elif step == "piece":
        piece(int(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
    elif step == "finish":
        finish(Path(sys.argv[2]), Path(sys.argv[3]))
