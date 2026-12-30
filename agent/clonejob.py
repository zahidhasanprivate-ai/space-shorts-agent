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
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import align, clonetest as ct, config, reading, state as st, telegram as tg
from .video import duration, run

PIECE = float(os.environ.get("CLONE_PIECE_SECONDS", "8"))
VOICE = os.environ.get("TTS_VOICE") or "Fenrir"
FT_MODEL = Path(os.environ.get("FT_MODEL_DIR", "/tmp/ft"))  # your fine-tuned model (voice-train.yml)


def _model(state: dict) -> str:
    """'ft' (the voice changer taught your voice) or 'base'."""
    want = os.environ.get("CLONE_MODEL", "").strip()
    if want:
        return want
    if config.LANG == "en":  # the English channels have their own taught voice
        return (state.get("settings") or {}).get("voice_model") or "ft"
    # your choice (the ক / খ buttons) is kept with Orbit Tales and counts for both Bangla channels
    for s in (state, st.load(config.OWNER_STATE_FILE)):
        if (s.get("settings") or {}).get("voice_model"):
            return s["settings"]["voice_model"]
    return "base"


def _long(job_id: str) -> bool:
    """A long 16:9 video (longform.py): its number begins with an L."""
    return job_id.startswith("L")


MAX_SOURCE = 170.0  # seconds of reading that still fit a Short with the end card


def _pieces(wav: Path, outdir: Path, first: int = 0) -> list:
    """Cut at the middle of pauses, each piece at most about PIECE seconds. first: the number of the first one."""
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
    for i, (a, b) in enumerate(zip(bounds, bounds[1:]), first):
        dest = outdir / f"piece{i:02d}.wav"
        run(["ffmpeg", "-nostdin", "-y", "-i", str(wav), "-ss", f"{a:.3f}", "-to", f"{b:.3f}", str(dest)])
        files.append(dest)
    return files


def _state_with(job_id: str) -> dict:
    """The agent's saved state once it holds this job (the run that made the job may still be
    saving it when this starts)."""
    import time

    from .github import text_id

    state = st.load()
    if _long(job_id):
        from . import longform

        state["jobs"][job_id] = {"id": job_id, "script": longform.script_of(job_id)}
        return state
    want = os.environ.get("CLONE_TEXT_ID", "").strip()  # the script may just have been corrected: wait for that version
    for _ in range(40):
        state = st.load()
        if job_id in state["jobs"] and want in ("", text_id(state["jobs"][job_id]["script"]["script"])):
            return state
        print(f"  waiting for job #{job_id} to be saved…", flush=True)
        time.sleep(30)
        subprocess.run(["git", "fetch", "-q", "--depth=1", "origin", os.environ.get("GITHUB_REF_NAME", "main")],
                       check=False)
        subprocess.run(["git", "checkout", "-q", "FETCH_HEAD", "--", str(config.STATE_FILE.relative_to(config.ROOT))],
                       check=False)
    raise SystemExit(f"job #{job_id} never appeared in the saved state")


def _announce(count: int) -> None:
    """Tell the workflow how many machines to start."""
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"pieces={json.dumps(list(range(count)))}\n")


def _reuse(outdir: Path, target: str, text: str, model: str) -> bool:
    """Go on with the reading an earlier run left in outdir, if it is whole and of this very text."""
    try:
        meta = json.loads((outdir / "meta.json").read_text())
        files = [outdir / "ref.wav"] + [outdir / f"piece{i:02d}.wav" for i in range(meta["pieces"])]
        if (meta["job"], meta["text"], meta["voice"]) != (target, text, VOICE) or not all(
                f.stat().st_size > 1000 for f in files):
            return False
        if not meta.get("shifts"):  # made before the pitch followed the reader
            return False
        if not _long(target) and meta.get("source_seconds", 0) > MAX_SOURCE * 1.05:  # read far too slowly: never again
            print(f"  the earlier reading is {meta['source_seconds']:.0f} s long: reading anew", flush=True)
            return False
        wrong = not _long(target) and (outdir / "source.wav").exists() and ct.misread(outdir / "source.wav", text, ct.dramatic_style())
        if wrong:
            print(f"  the earlier reading {wrong}: reading anew", flush=True)
            return False
    except (OSError, ValueError, KeyError):
        return False
    (outdir / "meta.json").write_text(json.dumps(dict(meta, model=model), ensure_ascii=False))
    print(f"  using the reading an earlier run made: {meta['pieces']} pieces", flush=True)
    _announce(meta["pieces"])
    return True


def prepare(outdir: Path) -> None:
    state = st.load()
    target = os.environ.get("CLONE_JOB", "").strip()
    if target:
        state = _state_with(target)
        if _reuse(outdir, target, state["jobs"][target]["script"]["script"], _model(state)):
            return
    elif (outdir / "meta.json").exists():  # a sample with the reading of an earlier one: only the model differs
        meta = json.loads((outdir / "meta.json").read_text())
        if meta["job"]:
            raise SystemExit("that reading belongs to a video, not to a sample")
        (outdir / "meta.json").write_text(json.dumps(dict(meta, model=_model(state)), ensure_ascii=False))
        print(f"  the reading of an earlier sample: {meta['pieces']} pieces", flush=True)
        _announce(meta["pieces"])
        return
    shutil.rmtree(outdir, ignore_errors=True)
    outdir.mkdir(parents=True, exist_ok=True)
    work = config.WORK_DIR / "clonejob"
    work.mkdir(parents=True, exist_ok=True)
    # the sample of your voice: an English reading for the English channels once there is one,
    # otherwise an Orbit Tales recording, whichever channel this narration is for
    english = reading.recordings() if config.LANG == "en" else []
    if english:
        said, fid = english[0]
        token = reading.BOT_TOKEN
    else:
        job = ct._source_job(st.load(config.OWNER_STATE_FILE))
        said, fid, token = job["parts"][0]["text"], job["voice_parts"][0], config.OWNER_BOT_TOKEN
    part0 = tg.download_file(fid, work / "part0.ogg", token=token)
    clean = ct._clean(part0, work / "part0.wav")
    ref, _ = ct.reference(clean, said, work, longest=25)
    ref = ct.ai_enhance(ref, work / "ref_studio.wav") or ref
    shutil.copy(ref, outdir / "ref.wav")

    chapters = []  # a long video: the number of the first piece of every chapter
    if target and _long(target):
        script = state["jobs"][target]["script"]
        text, said = script["script"], [c["script"] for c in script["chapters"]]
        from .flow import split_script

        # the English reader gives no sound at all for a whole chapter: it gets halves
        bits = [[c] if config.LANG == "bn" else split_script(c, 200) for c in said]
        flat = [b for x in bits for b in x]
        read = [ct.usual_pace(p, c, work / f"paced{i}.wav") for i, (p, c) in enumerate(zip(ct.speak_all(flat, VOICE, work, ct.dramatic_style()), flat))]
        whole, at = [], 0
        for i, x in enumerate(bits):
            part = work / f"whole{i}.txt"
            for k, p in enumerate(read[at:at + len(x)]):
                run(["ffmpeg", "-nostdin", "-y", "-i", str(p), "-af", "apad=pad_dur=0.35" if k < len(x) - 1 else "anull", "-ar", "44100", "-ac", "1", str(work / f"bit{i}_{k}.wav")])
            part.write_text("".join(f"file '{(work / f'bit{i}_{k}.wav').resolve()}'\n" for k in range(len(x))))
            whole.append(run_concat(part, work / f"whole{i}.wav"))
            at += len(x)
        src = outdir / "source.wav"
        for i, part in enumerate(whole):  # a breath between two chapters
            run(["ffmpeg", "-nostdin", "-y", "-i", str(part), "-af", "apad=pad_dur=0.9", "-ar", "44100", "-ac", "1", str(work / f"chapter{i}.wav")])
        lst = work / "tts.txt"
        lst.write_text("".join(f"file '{(work / f'chapter{i}.wav').resolve()}'\n" for i in range(len(whole))))
        shutil.copy(run_concat(lst, work / "tts_joined.wav"), src)
    elif target:  # a real video: its whole script, read part by part, joined with short breaths
        from .flow import split_script

        script = state["jobs"][target]["script"]
        text = script["script"]
        # long parts: the free plan counts readings a day, and twelve videos need them
        parts = ct.speak_all(split_script(text, 200), VOICE, work, script.get("tts_style") or ct.dramatic_style(),
                             longest=0 if script.get("fixed") else MAX_SOURCE * 1.15)
        # part by part: one is often read faster than the next
        parts = [ct.usual_pace(p, c, work / f"paced{i}.wav") for i, (p, c) in enumerate(zip(parts, split_script(text, 200)))]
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
        src = shutil.copy(ct.speak_all([text], VOICE, work, ct.dramatic_style())[0], outdir / "source.wav")
    # from the source's pitch to yours. Every piece follows the pitch of the half minute around it: if the
    # reader slowly becomes higher or lower, the finished voice is still yours all along
    yours, track = ct._pitch(ref), ct.pitch_track(src)
    shift = round(12 * math.log2(yours / ct._pitch(src)))
    if target and _long(target):
        files, shifts, t = [], [], 0.0
        for i in range(len(state["jobs"][target]["script"]["chapters"])):
            chapters.append(len(files))
            files += _pieces(work / f"chapter{i}.wav", outdir, len(files))
    else:
        files, shifts, t = _pieces(src, outdir), [], 0.0
    for f in files:
        near = ct.pitch_near(track, t, t + duration(f))
        exact = 12 * math.log2(yours / near) if near else shift
        shifts.append(round(max(shift - 6, min(shift + 6, exact))))
        t += duration(f)
    meta = {"text": text, "pieces": len(files), "shift": shift, "shifts": shifts, "pitch": yours, "source_seconds": duration(src),
            "job": target, "voice": VOICE, "model": _model(state), "chapters": chapters}
    (outdir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False))
    print(f"  {len(files)} pieces, pitch shift {shift} semitones, piece by piece {shifts}", flush=True)
    _announce(len(files))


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
    command = (
        [sys.executable, "inference.py", "--source", str(src), "--target", str(indir / "ref.wav"),
         "--output", str(tmp), "--diffusion-steps", os.environ.get("CLONE_STEPS", "40"),
         "--length-adjust", "1.0", "--inference-cfg-rate", "0.7", "--f0-condition", "True",
         "--auto-f0-adjust", "False", "--semi-tone-shift", str((meta.get("shifts") or {index: meta["shift"]})[index]), "--fp16", "False", *model]
    )
    for attempt in (1, 2, 3):  # one machine that can't reach the model's page must not cost the whole voice
        try:
            subprocess.run(command, cwd=ct.SEED_VC, check=True, timeout=3600)
            break
        except subprocess.CalledProcessError:
            if attempt == 3:
                raise
            print(f"  attempt {attempt} failed; trying again in a minute", flush=True)
            time.sleep(60)
    made = sorted(tmp.glob("*.wav"))[-1]
    # the AI enhancer per piece (in parallel too): studio-clean, the lost high frequencies back
    better = ct.ai_enhance(made, outdir / f"ai{index:02d}.wav")
    shutil.move(str(better or made), outdir / f"out{index:02d}.wav")
    if better:
        (outdir / f"out{index:02d}.enhanced").write_text("1")
    shutil.rmtree(tmp, ignore_errors=True)


def _loudness(wav: Path) -> float | None:
    proc = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", str(wav), "-af", "ebur128=framelog=quiet",
                           "-f", "null", "-"], capture_output=True, text=True, timeout=120)
    found = re.findall(r"I:\s+(-?[\d.]+) LUFS", proc.stderr)
    return float(found[-1]) if found and float(found[-1]) > -60 else None


def _level(made: Path, source: Path, dest: Path) -> Path:
    """Give a converted piece the loudness its source had: each machine returns its piece louder or
    quieter by itself (up to 8 dB apart), which sounds like the voice jumping every few seconds."""
    a, b = _loudness(made), _loudness(source)
    gain = max(-12.0, min(12.0, b - a)) if a is not None and b is not None else 0.0
    run(["ffmpeg", "-nostdin", "-y", "-i", str(made), "-af", f"volume={gain:.2f}dB", "-c:a", "pcm_f32le", str(dest)])
    return dest


def finish(indir: Path, piecedir: Path) -> None:
    meta = json.loads((indir / "meta.json").read_text())
    work = config.WORK_DIR / "clonejob"
    work.mkdir(parents=True, exist_ok=True)
    outs = [next(piecedir.glob(f"**/out{i:02d}.wav"), None) for i in range(meta["pieces"])]
    missing = [i for i, p in enumerate(outs) if p is None]
    if missing:
        raise SystemExit(f"pieces missing: {missing}")
    outs = [_level(p, indir / f"piece{i:02d}.wav", work / f"level{i:02d}.wav") for i, p in enumerate(outs)]
    lst = work / "pieces.txt"
    lst.write_text("".join(f"file '{p.resolve()}'\n" for p in outs))
    if meta.get("chapters"):  # where each chapter begins in the finished voice
        lengths = [duration(p) for p in outs]
        meta["starts"] = [round(sum(lengths[:k]), 3) for k in meta["chapters"]]
        print(f"  chapters begin at {meta['starts']}", flush=True)
    joined = run_concat(lst, work / "joined.wav")
    enhanced = all(next(piecedir.glob(f"**/out{i:02d}.enhanced"), None) for i in range(meta["pieces"]))
    final = joined if enhanced else (ct.ai_enhance(joined, work / "joined_ai.wav") or joined)
    final = ct.studio(final, work / "final.wav")
    if meta.get("pitch"):
        try:
            track, end = ct.pitch_track(final), duration(final)
            off = [round(ct.semitones(x, meta["pitch"]), 1) for t in range(0, max(1, int(end) - 15), 16)
                   if (x := ct.pitch_near(track, t, t + 16, 24))]
            print(f"  finished voice against yours, every 16 s, in semitones: {off}", flush=True)
        except Exception as e:
            print(f"  could not measure the finished voice: {str(e)[:120]}", flush=True)
    if meta.get("job"):
        return _deliver(meta, final, work)
    if config.LANG == "en":
        ct._send(final, "আপনার ইংরেজি ভয়েস", "👆 আপনার গলায় ইংরেজি ভয়েসের নমুনা। এখন থেকে দুই ইংরেজি চ্যানেলের "
                                             "ভিডিওতে এই ভয়েস যাবে। কেমন লাগলো জানাবেন।")
    elif meta.get("model") == "ft":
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
    run(["ffmpeg", "-nostdin", "-y", "-i", str(final), "-c:a", "aac", "-b:a", "144k" if _long(meta["job"]) else "192k", str(m4a)])  # bots can fetch 20 MB
    msg = tg.send_audio(m4a, f"ভিডিও #{meta['job']}-এর ভয়েস (আপনার গলায়)",
                        caption=f"🎙️ ভিডিও #{meta['job']}-এর ভয়েস তৈরি ({meta['voice']} কণ্ঠের পড়া, আপনার গলায়)। "
                                "এখন ভিডিও বানাচ্ছি…")
    info = {"job": meta["job"], "voice": meta["voice"], "file_id": msg["audio"]["file_id"],
            "message_id": msg["message_id"], "seconds": duration(final), **({"starts": meta["starts"]} if meta.get("starts") else {})}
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
