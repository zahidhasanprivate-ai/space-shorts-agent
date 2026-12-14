"""Try making the narration in the owner's own voice, without them recording it.

Two ways, both free and run on the GitHub machine (CPU only):
  A. IndicF5 (AI4Bharat): Bangla text-to-speech that copies the voice of a short reference clip.
     Its model needs a free Hugging Face account: set the HF_TOKEN secret to enable it.
  B. A Bangla computer voice (Microsoft Edge's free voices) turned into the owner's voice by Seed-VC.

The reference is cut from voices the owner already recorded for an earlier video, so nothing new
has to be recorded. The results go to Telegram next to a clip of the real voice, to compare.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from . import align, config, state as st, telegram as tg
from .video import duration, run

SEED_VC = Path(os.environ.get("SEED_VC_DIR", "/tmp/seed-vc"))
PHRASE_END = "।?!.,;"


def _source_job(state: dict) -> dict:
    """The latest job whose voice was recorded in parts (each part's text is known exactly)."""
    want = os.environ.get("JOB_ID", "").strip()
    jobs = [j for j in state["jobs"].values() if j.get("voice_parts") and j.get("parts")]
    if want:
        jobs = [j for j in jobs if j["id"] == want]
    if not jobs:
        raise SystemExit("no recorded voice in parts to learn from")
    return max(jobs, key=lambda j: int(j["id"]))


def _test_text(state: dict, words: int = 60) -> str:
    """About 25-30 seconds of a script the owner never recorded, ending at a sentence."""
    job = state["jobs"].get("11") or max(state["jobs"].values(), key=lambda j: int(j["id"]))
    out = []
    for w in job["script"]["script"].split():
        out.append(w)
        if len(out) >= words and w[-1] in "।?!":
            break
    return " ".join(out)


def _clean(src: Path, dest: Path) -> Path:
    run(["ffmpeg", "-nostdin", "-y", "-i", str(src), "-af",
         "highpass=f=80,afftdn=nf=-25,loudnorm=I=-18:TP=-2:LRA=11", "-ar", "24000", "-ac", "1", str(dest)])
    return dest


def _cut(src: Path, dest: Path, start: float, end: float) -> Path:
    run(["ffmpeg", "-nostdin", "-y", "-i", str(src), "-ss", f"{start:.3f}", "-to", f"{end:.3f}",
         "-af", "afade=t=in:d=0.05,areverse,afade=t=in:d=0.08,areverse", str(dest)])
    return dest


def reference(wav: Path, text: str, workdir: Path, longest: float) -> tuple[Path, str]:
    """A clip of the start of a recording that ends in a pause, and exactly the words said in it."""
    words = align.by_pauses(text, align.speech_parts(wav))
    if not words:
        raise RuntimeError("could not line up the recording with its text")
    best = None
    for i, w in enumerate(words[:-1]):
        if w["e"] > longest:
            break
        if w["w"][-1] in PHRASE_END and w["e"] > 5:
            best = i
    if best is None:
        best = max(i for i, w in enumerate(words) if w["e"] <= longest)
    end = (words[best]["e"] + words[best + 1]["s"]) / 2 if best + 1 < len(words) else words[best]["e"]
    clip = _cut(wav, workdir / f"ref_{int(longest)}s.wav", 0.0, end + 0.1)
    said = " ".join(w["w"] for w in words[: best + 1])
    print(f"  reference: {duration(clip):.1f} s: {said}", flush=True)
    return clip, said


def _pitch(wav: Path) -> float:
    import librosa
    import numpy as np

    y, sr = librosa.load(str(wav), sr=16000)
    f0, voiced, _ = librosa.pyin(y, fmin=60, fmax=400, sr=sr)
    return float(np.nanmedian(f0[voiced])) if voiced.any() else 150.0


def way_a(text: str, ref: Path, ref_text: str, workdir: Path) -> Path:
    import numpy as np
    import soundfile as sf
    from transformers import AutoModel

    model = AutoModel.from_pretrained("ai4bharat/IndicF5", trust_remote_code=True,
                                      token=os.environ.get("HF_TOKEN"))
    t = time.time()
    audio = model(text, ref_audio_path=str(ref), ref_text=ref_text)
    if audio.dtype == np.int16:
        audio = audio.astype(np.float32) / 32768.0
    out = workdir / "way_a.wav"
    sf.write(str(out), np.array(audio, dtype=np.float32), samplerate=24000)
    print(f"  IndicF5 made {duration(out):.1f} s of voice in {time.time() - t:.0f} s", flush=True)
    return out


def _patch_seed_vc() -> None:
    """New torchaudio saves files only through torchcodec: write the result with soundfile."""
    script = SEED_VC / "inference.py"
    code = script.read_text()
    fixed = re.sub(r"torchaudio\.save\((.+), vc_wave\.cpu\(\), sr\)",
                   r'__import__("soundfile").write(\1, vc_wave.cpu().numpy().T, sr)', code)
    if fixed != code:
        script.write_text(fixed)


def way_b(text: str, ref: Path, workdir: Path) -> tuple[Path, Path]:
    hz = _pitch(ref)
    voice = "bn-BD-NabanitaNeural" if hz > 165 else "bn-BD-PradeepNeural"
    print(f"  your voice's pitch is about {hz:.0f} Hz: starting from {voice}", flush=True)
    tts = workdir / "tts.mp3"
    run([sys.executable, "-m", "edge_tts", "--voice", voice, "--rate=-5%", "--text", text,
         "--write-media", str(tts)])
    src = workdir / "tts.wav"
    run(["ffmpeg", "-nostdin", "-y", "-i", str(tts), "-ar", "22050", "-ac", "1", str(src)])
    outdir = workdir / "seedvc"
    _patch_seed_vc()
    t = time.time()
    subprocess.run(
        [sys.executable, "inference.py", "--source", str(src), "--target", str(ref),
         "--output", str(outdir), "--diffusion-steps", "30", "--length-adjust", "1.0",
         "--inference-cfg-rate", "0.7", "--f0-condition", "False", "--auto-f0-adjust", "False",
         "--fp16", "False"],
        cwd=SEED_VC, check=True, timeout=2400,
    )
    out = sorted(outdir.glob("*.wav"), key=lambda p: p.stat().st_mtime)[-1]
    print(f"  Seed-VC changed {duration(src):.1f} s of voice in {time.time() - t:.0f} s", flush=True)
    return src, out


def _send(path: Path, title: str, caption: str = "") -> None:
    from . import voice

    tg.send_audio(voice.for_telegram(path, path.with_suffix(".m4a")), title, caption=caption)


def main() -> None:
    state = st.load()
    job = _source_job(state)
    workdir = config.WORK_DIR / "clonetest"
    workdir.mkdir(parents=True, exist_ok=True)
    parts = [tg.download_file(fid, workdir / f"part{i}.ogg") for i, fid in enumerate(job["voice_parts"])]
    first = _clean(parts[0], workdir / "part0.wav")
    second = _clean(parts[1], workdir / "part1.wav")
    text = _test_text(state)
    print(f"  test text ({len(text.split())} words): {text}", flush=True)

    tg.send_message(
        "🧪 আপনার গলায় ভয়েস বানানোর পরীক্ষা\n\n"
        f"ভিডিও #{job['id']}-এর জন্য আপনার পাঠানো রেকর্ড থেকে আপনার গলা শিখে, নিচের লেখাটা "
        "(যেটা আপনি কখনো পড়েননি) আপনার গলায় বানানোর চেষ্টা করেছি:\n\n" + text
    )
    real, _ = reference(second, job["parts"][1]["text"], workdir, longest=25)
    _send(real, "১. আপনার আসল গলা", "👆 মিলিয়ে দেখার জন্য: আপনার আসল রেকর্ড থেকে একটু অংশ।")

    sent = 0
    if os.environ.get("HF_TOKEN"):
        try:
            ref, ref_text = reference(first, job["parts"][0]["text"], workdir, longest=12)
            _send(way_a(text, ref, ref_text, workdir), "২. উপায় ১ (IndicF5)",
                  "👆 উপায় ১: সরাসরি আপনার গলা নকল করে বাংলা পড়া।")
            sent += 1
        except Exception as e:
            print(f"  way A failed: {e!r}", flush=True)
            tg.send_message(f"⚠️ উপায় ১ (IndicF5) কাজ করেনি: {str(e)[:300]}")
    try:
        ref, _ = reference(first, job["parts"][0]["text"], workdir, longest=25)
        src, out = way_b(text, ref, workdir)
        _send(src, "৩. কম্পিউটার-ভয়েস (বদলের আগে)", "👆 উপায় ২-এর শুরু: Microsoft-এর বাংলা কম্পিউটার-ভয়েস।")
        _send(out, "৪. উপায় ২ (আপনার গলায় বদলানো)",
              "👆 উপায় ২: ওই কম্পিউটার-ভয়েসটাকেই আপনার গলায় বদলানো।")
        sent += 1
    except Exception as e:
        print(f"  way B failed: {e!r}", flush=True)
        tg.send_message(f"⚠️ উপায় ২ কাজ করেনি: {str(e)[:300]}")
    if sent:
        tg.send_message("🎧 শুনে বলুন কোনটা আপনার গলার সবচেয়ে কাছাকাছি লাগছে।")
    else:
        raise SystemExit("no way worked")


if __name__ == "__main__":
    main()
