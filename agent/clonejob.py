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
VOICE = os.environ.get("TTS_VOICE") or "Fenrir"
FT_MODEL = Path(os.environ.get("FT_MODEL_DIR", "/tmp/ft"))  # your fine-tuned model (voice-train.yml)


def _model(state: dict) -> str:
    """'ft' (the voice changer taught your voice) or 'base'."""
    want = os.environ.get("CLONE_MODEL", "").strip()
    return want or (state.get("settings") or {}).get("voice_model", "base")
MAX_SOURCE = 170.0  # seconds of reading that still fit a Short with the end card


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


def _state_with(job_id: str) -> dict:
    """The agent's saved state once it holds this job (the run that made the job may still be
    saving it when this starts)."""
    import time

    for _ in range(40):
        state = st.load()
        if job_id in state["jobs"]:
            return state
        print(f"  waiting for job #{job_id} to be saved…", flush=True)
        time.sleep(30)
        subprocess.run(["git", "fetch", "-q", "--depth=1", "origin", os.environ.get("GITHUB_REF_NAME", "main")],
                       check=False)
        subprocess.run(["git", "checkout", "-q", "FETCH_HEAD", "--", str(config.STATE_FILE.relative_to(config.ROOT))],
                       check=False)
    raise SystemExit(f"job #{job_id} never appeared in the saved state")


def prepare(outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    state = st.load()
    # your voice sample comes from Orbit Tales, whichever channel this narration is for
    job = ct._source_job(st.load(config.OWNER_STATE_FILE))
    work = config.WORK_DIR / "clonejob"
    work.mkdir(parents=True, exist_ok=True)
    part0 = tg.download_file(job["voice_parts"][0], work / "part0.ogg", token=config.OWNER_BOT_TOKEN)
    clean = ct._clean(part0, work / "part0.wav")
    ref, _ = ct.reference(clean, job["parts"][0]["text"], work, longest=25)
    ref = ct.ai_enhance(ref, work / "ref_studio.wav") or ref
    shutil.copy(ref, outdir / "ref.wav")

    target = os.environ.get("CLONE_JOB", "").strip()
    if target:
        state = _state_with(target)  # a real video: its whole script, read part by part, joined with short breaths
        from .flow import split_script

        text = state["jobs"][target]["script"]["script"]
        models = ct.tts_models()
        parts = []
        for i, chunk in enumerate(split_script(text)):
            parts.append(ct.gemini_speak(chunk, VOICE, work / f"tts{i}.wav", style=ct.dramatic_style(),
                                         models=models))
        gap = work / "gap.wav"
        run(["ffmpeg", "-nostdin", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "0.35", str(gap)])
        lst = work / "tts.txt"
        lst.write_text("".join(f"file '{p.resolve()}'\nfile '{gap.resolve()}'\n" for p in parts))
        joined = run_concat(lst, work / "tts_joined.wav")
        # a Short is at most 3 minutes: speed up the reading itself if it is too long (cleaner than later)
        length = duration(joined)
        if length > MAX_SOURCE:
            factor = min(1.35, length / MAX_SOURCE)
            run(["ffmpeg", "-nostdin", "-y", "-i", str(joined), "-af", f"atempo={factor:.4f}",
                 str(outdir / "source.wav")])
            print(f"  reading was {length:.1f} s: sped up {factor:.3f}x", flush=True)
        else:
            shutil.copy(joined, outdir / "source.wav")
        src = outdir / "source.wav"
    else:
        text = os.environ.get("CLONE_TEXT") or ct._test_text(state, words=50)
        src = ct.gemini_speak(text, VOICE, outdir / "source.wav", style=ct.dramatic_style())
    # one pitch shift for every piece (from the source's pitch to yours), so all pieces match
    shift = round(12 * math.log2(ct._pitch(ref) / ct._pitch(src)))
    files = _pieces(src, outdir)
    meta = {"text": text, "pieces": len(files), "shift": shift, "source_seconds": duration(src),
            "job": target, "voice": VOICE, "model": _model(state)}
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
    model = []
    if meta.get("model") == "ft":
        if (FT_MODEL / "ft_model.pth").exists():
            model = ["--checkpoint", str(FT_MODEL / "ft_model.pth"), "--config", str(FT_MODEL / "config.yml")]
            print("  using the voice changer taught your voice", flush=True)
        else:
            print("  your fine-tuned model is missing: using the general one", flush=True)
    subprocess.run(
        [sys.executable, "inference.py", "--source", str(src), "--target", str(indir / "ref.wav"),
         "--output", str(tmp), "--diffusion-steps", os.environ.get("CLONE_STEPS", "40"),
         "--length-adjust", "1.0", "--inference-cfg-rate", "0.7", "--f0-condition", "True",
         "--auto-f0-adjust", "False", "--semi-tone-shift", str(meta["shift"]), "--fp16", "False", *model],
        cwd=ct.SEED_VC, check=True, timeout=3600,
    )
    made = sorted(tmp.glob("*.wav"))[-1]
    # the AI enhancer per piece (in parallel too): studio-clean, the lost high frequencies back
    better = ct.ai_enhance(made, outdir / f"ai{index:02d}.wav")
    shutil.move(str(better or made), outdir / f"out{index:02d}.wav")
    if better:
        (outdir / f"out{index:02d}.enhanced").write_text("1")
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
    enhanced = all(next(piecedir.glob(f"**/out{i:02d}.enhanced"), None) for i in range(meta["pieces"]))
    final = joined if enhanced else (ct.ai_enhance(joined, work / "joined_ai.wav") or joined)
    final = ct.studio(final, work / "final.wav")
    if meta.get("job"):
        return _deliver(meta, final, work)
    if meta.get("model") == "ft":
        ct._send(final, "খ: নতুন (আপনার গলায় শেখানো)",
                 "👆 খ: নতুন পদ্ধতি: আপনার সব রেকর্ডিং থেকে আপনার গলা শিখে বানানো।")
        tg.send_message("🎧 ক আর খ শুনে বলুন, কোনটা আপনার গলার মতো বেশি লাগছে? এখন থেকে সেটাই ব্যবহার হবে।",
                        markup=tg.buttons([("ক: আগের মতো", "vmodel:base"), ("খ: নতুন", "vmodel:ft")]))
    else:
        tg.send_message("🎙️ আপনার গলার দুইটা সংস্করণ আসছে (একই লেখা):\n\n" + meta["text"])
        ct._send(final, "ক: আগের পদ্ধতি", "👆 ক: এখন ভিডিওতে যেমন যাচ্ছে।")


def _deliver(meta: dict, final: Path, work: Path) -> None:
    """Keep the finished voice in Telegram (so the agent can use it any time) and tell the agent
    where it is, in a small file the agent's run picks up."""
    m4a = work / "voice_clone.m4a"
    run(["ffmpeg", "-nostdin", "-y", "-i", str(final), "-c:a", "aac", "-b:a", "192k", str(m4a)])
    msg = tg.send_audio(m4a, f"ভিডিও #{meta['job']}-এর ভয়েস (আপনার গলায়)",
                        caption=f"🎙️ ভিডিও #{meta['job']}-এর ভয়েস তৈরি ({meta['voice']} কণ্ঠের পড়া, আপনার গলায়)। "
                                "এখন ভিডিও বানাচ্ছি…")
    info = {"job": meta["job"], "voice": meta["voice"], "file_id": msg["audio"]["file_id"],
            "message_id": msg["message_id"], "seconds": duration(final)}
    out = config.ROOT / "work" / "clone_result"
    out.mkdir(parents=True, exist_ok=True)
    (out / "voice.json").write_text(json.dumps(info))
    print(f"  voice for #{meta['job']} sent to Telegram: {info['seconds']:.1f} s", flush=True)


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
