"""Teach the voice changer the owner's own voice (.github/workflows/voice-train.yml).

Seed-VC alone copies a voice from one short sample, so the result only sounds roughly like you.
Fine-tuning it on every recording you have sent makes it sound much more like you.

  data  : every voice recording you sent for a video, cleaned and cut at pauses into 3-15 s clips
  train : Seed-VC (44 kHz, f0) fine-tuned on those clips on the CPU, then saved without the
          optimizer so the file stays small (it is kept encrypted in the Actions cache, never published)
"""
from __future__ import annotations

import glob
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from . import align, clonetest as ct, config, reading, state as st, telegram as tg
from .video import duration, run

CONFIG = "configs/presets/config_dit_mel_seed_uvit_whisper_base_f0_44k.yml"
MAX_DATA = 25 * 60  # seconds of your voice to learn from


def _recordings(state: dict) -> list:
    """(job id, file id) of every recording you made yourself, newest first."""
    out = []
    for job in sorted(state["jobs"].values(), key=lambda j: -int(j["id"])):
        made = (job.get("clone") or {}).get("file_id")
        for fid in job.get("voice_parts") or []:
            out.append((job["id"], fid))
        fid = job.get("voice_file_id")
        if fid and fid != made and not job.get("voice_cloned"):
            out.append((job["id"], fid))
    return out


def _sources() -> list:
    """[(what, file id, the bot that has it, make it studio-clean first?)], the most useful first.

    English voice: your English readings, made studio-clean so the clean sound itself is learned,
    then Bangla ones to show more of your voice. Bangla voice: the Bangla recordings."""
    bangla = [(f"#{job_id}", fid, config.OWNER_BOT_TOKEN, False)
              for job_id, fid in _recordings(st.load(config.OWNER_STATE_FILE))]
    if config.LANG != "en":
        return bangla
    english = [(f"reading {i + 1}", fid, reading.BOT_TOKEN, True) for i, (_, fid) in enumerate(reading.recordings())]
    if len(english) < reading.ENOUGH:
        raise SystemExit(f"only {len(english)} English readings so far; at least {reading.ENOUGH} are needed")
    return english + bangla


def data(outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    raw = outdir.parent / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    total, n = 0.0, 0
    main = 0.0  # seconds in this voice's own language
    for k, (what, fid, token, studio) in enumerate(_sources()):
        # Bangla only fills up: never more than the English it goes with
        if total >= MAX_DATA or (config.LANG == "en" and not studio and total >= main * 2):
            break
        try:
            got = tg.download_file(fid, raw / f"r{k:03d}.ogg", token=token)
        except Exception as e:  # an old file Telegram no longer has
            print(f"  skipped {what}: {e}", flush=True)
            continue
        wav = ct._clean(got, raw / f"r{k:03d}.wav")
        if studio:
            wav = ct.ai_enhance(wav, raw / f"s{k:03d}.wav") or wav
        before = total
        speech = align.speech_parts(wav)
        # clips of about 6-14 s that start and end in a pause
        start = None
        for i, (a, b) in enumerate(speech):
            start = a if start is None else start
            nxt_end = speech[i + 1][1] if i + 1 < len(speech) else None
            length = b - start
            if length > 15.0:
                start = None  # too long without a pause: skip this stretch
            elif length >= 6.0 or nxt_end is None or nxt_end - start > 14.0:
                if length >= 3.0:
                    s0, e0 = max(0.0, start - 0.1), b + 0.15
                    ct._cut(wav, outdir / f"c{n:04d}.wav", s0, e0)
                    total += e0 - s0
                    n += 1
                start = None
        if studio:
            main += total - before
    if config.LANG == "en":
        print(f"  {main / 60:.1f} minutes of it English", flush=True)
    print(f"  {n} clips, {total / 60:.1f} minutes of your voice", flush=True)
    if n < 5:
        raise SystemExit("not enough of your recordings to learn from")


def _patch_trainer() -> None:
    script = ct.SEED_VC / "train.py"
    code = script.read_text()
    fixed = re.sub(r'args\.device = f"cuda:\{args\.gpu\}" if args\.gpu else "cuda:0"', 'args.device = "cpu"', code)
    fixed = fixed.replace('args.device = "mps"', 'args.device = "cpu"')
    if fixed != code:
        script.write_text(fixed)


def train(datadir: Path, outdir: Path) -> None:
    """Fine-tune for as many steps as fit in the time given (TRAIN_MINUTES)."""
    import torch

    datadir, outdir = datadir.resolve(), outdir.resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    _patch_trainer()
    steps = os.environ.get("TRAIN_STEPS", "600")
    minutes = float(os.environ.get("TRAIN_MINUTES", "200"))
    torch.set_num_threads(os.cpu_count() or 4)
    t = time.time()
    try:
        subprocess.run(
            [sys.executable, "train.py", "--config", CONFIG, "--dataset-dir", str(datadir),
             "--run-name", "owner", "--batch-size", "2", "--max-steps", steps, "--max-epochs", "100000",
             "--save-every", "50", "--num-workers", "0"],
            cwd=ct.SEED_VC, check=True, timeout=minutes * 60,
        )
    except subprocess.TimeoutExpired:
        print(f"  time is up after {minutes:.0f} minutes: keeping the last saved step", flush=True)
    logdir = ct.SEED_VC / "runs" / "owner"
    final = logdir / "ft_model.pth"
    if not final.exists():
        saved = sorted(glob.glob(str(logdir / "DiT_epoch_*_step_*.pth")),
                       key=lambda p: int(p.split("_")[-1].split(".")[0]))
        if not saved:
            raise SystemExit("training saved nothing")
        final = Path(saved[-1])
    state = torch.load(final, map_location="cpu")
    torch.save({"net": state["net"]}, outdir / "ft_model.pth")
    (outdir / "config.yml").write_text((ct.SEED_VC / CONFIG).read_text())
    size = (outdir / "ft_model.pth").stat().st_size / 1e6
    print(f"  fine-tuned model from {final.name} ({size:.0f} MB) in {(time.time() - t) / 60:.0f} min", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "data":
        data(Path(sys.argv[2]))
    elif sys.argv[1] == "train":
        train(Path(sys.argv[2]), Path(sys.argv[3]))
