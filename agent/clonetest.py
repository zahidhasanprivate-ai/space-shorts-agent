"""Try making the narration in the owner's own voice, without them recording it.

Two ways, both free and run on the GitHub machine (CPU only):
  A. IndicF5 (AI4Bharat): Bangla text-to-speech that copies the voice of a short reference clip.
     Its model needs a free Hugging Face account: set the HF_TOKEN secret to enable it.
  B. A Bangla computer voice (Microsoft Edge's free voices) turned into the owner's voice by Seed-VC.

The reference is cut from voices the owner already recorded for an earlier video, so nothing new
has to be recorded. The results go to Telegram next to a clip of the real voice, to compare.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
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


def _test_text(state: dict, words: int = 38) -> str:
    """About 25-30 seconds of a script the owner never recorded, ending at a sentence."""
    job = state["jobs"].get("11") or max(state["jobs"].values(), key=lambda j: int(j["id"]))
    out = []
    for w in job["script"]["script"].split():
        out.append(w)
        if len(out) >= words and w[-1] in "।?!.":
            break
    return " ".join(out)


ENHANCER = Path(os.environ.get("ENHANCER", "/tmp/re/bin/resemble-enhance"))


def _clean(src: Path, dest: Path) -> Path:
    from .voice import _rnnoise_model

    model = _rnnoise_model()
    denoise = f"arnndn=m='{model}':mix=0.9," if model else ""
    run(["ffmpeg", "-nostdin", "-y", "-i", str(src), "-af",
         f"highpass=f=80,{denoise}afftdn=nf=-28,loudnorm=I=-18:TP=-2:LRA=11", "-ar", "44100", "-ac", "1",
         str(dest)])
    return dest


def ai_enhance(src: Path, dest: Path) -> Path | None:
    """Resemble Enhance: an AI model that removes noise and rebuilds the high frequencies a phone
    recording (and Telegram's voice compression) lose, so a voice sounds like a studio microphone."""
    if not ENHANCER.exists():
        print("  AI enhancer is not installed", flush=True)
        return None
    indir, outdir = dest.parent / f"{dest.stem}_in", dest.parent / f"{dest.stem}_out"
    shutil.rmtree(indir, ignore_errors=True)
    shutil.rmtree(outdir, ignore_errors=True)
    indir.mkdir(parents=True)
    shutil.copy(src, indir / "a.wav")
    t = time.time()
    try:
        subprocess.run([str(ENHANCER), str(indir), str(outdir), "--device", "cpu", "--nfe", "32",
                        "--lambd", "0.9", "--tau", "0.5"], check=True, timeout=1200)
    except (subprocess.SubprocessError, OSError) as e:
        print(f"  AI enhancer failed: {e!r}", flush=True)
        return None
    found = list(outdir.glob("**/*.wav"))
    if not found:
        return None
    shutil.move(str(found[0]), dest)
    print(f"  AI enhancer cleaned {duration(dest):.1f} s in {time.time() - t:.0f} s", flush=True)
    return dest


def studio(src: Path, dest: Path) -> Path:
    """A radio/studio voice chain: cut rumble and mud, add presence and air, soften harsh s-sounds,
    even out the loudness."""
    run(["ffmpeg", "-nostdin", "-y", "-i", str(src), "-af", ",".join([
        "highpass=f=75",
        "equalizer=f=250:t=q:w=1.2:g=-3",     # less boxy / muddy
        "equalizer=f=3500:t=q:w=1.0:g=3",     # presence: words come forward
        "highshelf=f=9000:g=3",               # air: the 'expensive microphone' brightness
        "deesser=i=0.4",
        "acompressor=threshold=-20dB:ratio=3:attack=8:release=120:makeup=2",
        "loudnorm=I=-16:TP=-1.5:LRA=9",
    ]), "-ar", "48000", "-ac", "1", str(dest)])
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


def pitch_track(wav: Path):
    """The pitch of every voiced moment: (seconds, Hz) as two arrays."""
    import librosa

    y, sr = librosa.load(str(wav), sr=16000)
    f0, voiced, _ = librosa.pyin(y, fmin=60, fmax=400, sr=sr)
    return librosa.times_like(f0, sr=sr)[voiced], f0[voiced]


def pitch_near(track, start: float, end: float, wide: float = 32.0) -> float | None:
    """The usual pitch around start-end: over at least `wide` seconds, so that one excited sentence
    keeps its excitement, but a voice that has slowly become another one is noticed."""
    import numpy as np

    times, hz = track
    extra = max(0.0, wide - (end - start)) / 2
    a, b = start - extra, end + extra
    if a < times[0]:
        a, b = times[0], b + times[0] - a
    if b > times[-1]:
        a, b = a - (b - times[-1]), times[-1]
    near = hz[(times >= a) & (times <= b)]
    return float(np.median(near)) if len(near) > 60 else None


def semitones(a: float, b: float) -> float:
    import math

    return 12 * math.log2(a / b)


# The reader of every video. Gemini's models read one and the same "Fenrir" in different voices: 2.5 at about 122 Hz,
# 3.1 at 180-300 Hz. Changed to the owner's voice those still sound like two people, so each language keeps to one model
# (each may read about 15 times a day for free; the two channels of a language need about 10).
HOME = {"bn": "gemini-2.5-flash", "en": "gemini-3.1-flash"}
HOUSE_HZ, MOST_APART = {"bn": 122.0, "en": 120.0}, 5.0  # the reader's usual pitch, and how many semitones a reading may be off
HOUSE_PACE = {"bn": 10.6, "en": 11.2}  # letters a second


def uneven(wavs: list) -> str:
    """Is a reading one voice, at an even flow? "" if it is, otherwise what is wrong."""
    return heard_voice(wavs)[0]


def heard_voice(wavs: list) -> tuple[str, float]:
    """(what is wrong with the voice of a reading or "", how far it is from the reader the viewers know). On 22 December 2026
    gemini-3.8-flash-tts read #40 in a high voice for a minute and a low one afterwards, halting after every
    few words: two different people, once it was changed to the owner's voice."""
    from .align import speech_parts

    try:
        levels, silent, stops, total = [], 0.0, 0, 0.0
        for wav in wavs:
            track, length = pitch_track(wav), duration(wav)
            levels += [x for t in range(0, max(1, int(length) - 15), 8) if (x := pitch_near(track, t, t + 8, 24))]
            speech = speech_parts(wav)
            silent += max(0.0, length - sum(b - a for a, b in speech))
            stops += len(speech) - 1
            total += length
        drift = semitones(max(levels), min(levels)) if levels else 0.0
        apart = abs(semitones(sorted(levels)[len(levels) // 2], HOUSE_HZ[config.LANG])) if levels else 0.0
        print(f"  evenness: pitch {min(levels):.0f}-{max(levels):.0f} Hz ({drift:.1f} semitones), "
              f"{apart:.1f} from the usual reader, {stops / total * 60:.0f} pauses a minute, {silent / total:.0%} silent", flush=True)
    except Exception as e:  # an extra check only
        print(f"  could not measure the reading: {str(e)[:150]}", flush=True)
        return "", 0.0
    far = 2 * max(0.0, apart - MOST_APART) + max(0.0, drift - MOST_DRIFT) + 40 * max(0.0, silent / total - MOST_SILENT[config.LANG])
    if apart > MOST_APART:
        return f"sounds like another reader ({apart:.1f} semitones off)", far
    if drift > MOST_DRIFT:
        return f"the voice changes on the way ({drift:.1f} semitones)", far
    if silent / total > MOST_SILENT[config.LANG]:
        return f"halts too often ({silent / total:.0%} silent)", far
    return "", 0.0


def usual_pace(wav: Path, text: str, dest: Path) -> Path:
    """The same speed in every video: a reading that is a little fast or slow is brought to the reader's usual pace."""
    pace = len(re.sub(r"\s", "", text)) / duration(wav)
    factor = max(0.9, min(1.12, HOUSE_PACE[config.LANG] / pace))
    print(f"  pace {pace:.1f} letters a second, {factor:.3f}x", flush=True)
    if abs(factor - 1) < 0.02:
        return wav
    run(["ffmpeg", "-nostdin", "-y", "-i", str(wav), "-af", f"atempo={factor:.4f}", str(dest)])
    return dest


MOST_DRIFT, MOST_SILENT = 6.0, {"bn": 0.19, "en": 0.26}  # the calm English reading pauses more; a smaller drift is taken out piece by piece (clonejob.prepare)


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


LISTENER = {}  # the Whisper model, once loaded
# for a model that reads long director's notes aloud: one plain request, the form Google's own examples use
SHORT_STYLE = {"bn": "Read aloud in a warm, low, natural storytelling voice, in Bangladeshi Bangla:\n\n",
               "en": "Read aloud in a warm, natural storytelling tone:\n\n"}

DRAMATIC = """# AUDIO PROFILE
The one and only narrator of a Bangladeshi YouTube Shorts channel about space: a warm man of about thirty with a
naturally low, relaxed voice. Listeners know him from every video.

## SCENE
He sits close to the microphone in a quiet studio, telling a good friend an amazing true story.

### DIRECTOR'S NOTES
Voice: always this same man, in his normal, rather low speaking voice. Never high, never shouting, never
whispering, never acting out other characters.
Style: natural storytelling with real feeling that follows the words: curious at a question, quieter just before
a surprise, delighted or awed at the surprise itself. The feeling is in the emphasis and the small pauses, not in a
different voice. Stress the one word that matters in a sentence.
Keep the same voice, distance, loudness and speed from the first word to the last.
Pace: lively and steady, like a good conversation; short pause at each full stop.
Accent: clear, natural Bangladeshi Bangla.

#### TRANSCRIPT
"""


DRAMATIC_EN = """# AUDIO PROFILE
The narrator of an award-winning documentary channel about space: a warm, confident male storyteller.

## SCENE
He sits close to the microphone in a quiet studio, telling one curious friend an amazing true story.

### DIRECTOR'S NOTES
Style: natural and human, like a real person talking, never like an announcer or an advert. Calm and
intimate, with genuine wonder that grows toward the surprising facts. Let the pitch rise and fall
naturally; stress only the one word that matters in a sentence. No shouting, no whispering, no
exaggerated excitement, no sing-song.
Keep the same voice, distance, energy and loudness from the first word to the last.
Pace: steady and conversational, with a short pause at each full stop.
Accent: clear, natural, neutral American English. Pronounce every word fully.

#### TRANSCRIPT
"""


def dramatic_style() -> str:
    """The director's notes for the reading, in the channel's language and subject."""
    s = DRAMATIC if config.LANG == "bn" else DRAMATIC_EN
    if config.TOPIC == "earth":
        s = s.replace("channel about space", "channel about the mysteries and wonders of planet Earth")
    return s


def tts_models() -> list:
    """Gemini's speech models this key can use: Flash first, newest first."""
    import requests

    from .writer import API, _version

    names = [m["name"].split("/", 1)[1] for m in requests.get(
        f"{API}/models", params={"key": config.GEMINI_API_KEY, "pageSize": 1000}, timeout=60
    ).json().get("models", []) if "tts" in m["name"] and "lite" not in m["name"]]
    # the reader of this language first, the other language's reader late, so that its free readings are left for it;
    # 3.8 last: since 18 December 2026 it reads the notes aloud, halts, or changes its voice on the way
    home = HOME[config.LANG]
    names.sort(key=lambda n: (not n.startswith(home), "flash" not in n, "3.8" in n, [-x for x in _version(n)]))
    print(f"  Gemini speech models: {names}", flush=True)
    return names


def misread(wav: Path, text: str, style: str) -> str:
    """Listen to a reading: "" if it says the script, otherwise what is wrong. Since 18 December 2026
    gemini-3.8-flash-tts sometimes reads the director's notes aloud before the script."""
    import difflib

    from .align import _letters

    try:
        import numpy as np
        from faster_whisper import WhisperModel

        raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", str(wav), "-f", "f32le", "-ac", "1",
                              "-ar", "16000", "-"], capture_output=True, timeout=120, check=True).stdout
        if "model" not in LISTENER:
            LISTENER["model"] = WhisperModel("small.en", device="cpu", compute_type="int8")
        # the notes are English in every channel; a Bangla script is only checked for them, at its start
        samples = np.frombuffer(raw, dtype=np.float32)
        if config.LANG != "en":
            samples = samples[:16000 * 25]
        segments, _ = LISTENER["model"].transcribe(samples, beam_size=1, condition_on_previous_text=False)
        heard = " ".join(s.text for s in segments)
    except Exception as e:  # listening is an extra check: without it the length still tells a lot
        print(f"  could not listen to the reading: {str(e)[:150]}", flush=True)
        return ""
    print(f"  heard: {heard.strip()[:160]}", flush=True)
    if config.LANG != "en":
        wrong = _misread_bangla(raw, text)
        if wrong:
            return wrong
    words, notes = [[x for x in map(_letters, t.split()) if x] for t in (heard, style)]
    phrases = {tuple(notes[i:i + 4]) for i in range(len(notes) - 3)}
    said = sum(tuple(words[i:i + 4]) in phrases for i in range(len(words) - 3))
    if said >= 3:
        return "read the director's notes aloud"
    if config.LANG == "en":
        script = [x for x in map(_letters, text.split()) if x]
        same = sum(m.size for m in difflib.SequenceMatcher(None, script, words, autojunk=False).get_matching_blocks())
        if same < 0.75 * len(script) or same < 0.75 * len(words):
            return f"does not say the script (only {same} of {len(script)} words, {len(words)} heard)"
    return ""


LEAST_BANGLA, SURE_BANGLA = 0.5, 0.7  # of the letters
MOST_ADDED = 45  # letters, about five seconds


def added(script: str, said: str) -> str:
    """The longest stretch that was said but is not in the script ("" if there is none). On 22 December 2026
    gemini-3.8-flash-tts opened #40 with half a minute of its own about another planet."""
    import difflib

    worst, a, b = "", 0, 0
    blocks = [m for m in difflib.SequenceMatcher(None, script, said, autojunk=False).get_matching_blocks() if m.size > 2]
    for x, y, n in [*((m.a, m.b, m.size) for m in blocks), (len(script), len(said), 0)]:
        more = (y - b) - (x - a)  # a misheard sentence is about as long as the one in the script
        if more >= MOST_ADDED and y - b > len(worst):
            worst = said[b:y]
        a, b = x + n, y + n
    return worst


def _misread_bangla(raw: bytes, text: str) -> str:
    """The whole Bangla reading against the script, letter by letter (small.en only knows English)."""
    import difflib

    from .align import _letters

    try:
        import numpy as np
        from faster_whisper import WhisperModel

        if "bangla" not in LISTENER:
            LISTENER["bangla"] = WhisperModel("large-v3-turbo", device="cpu", compute_type="int8")
        began, samples, script = time.time(), np.frombuffer(raw, dtype=np.float32), _letters(text)

        def listen(part):
            segments, _ = LISTENER["bangla"].transcribe(part, language="bn", beam_size=1,
                                                        condition_on_previous_text=False)
            return " ".join(s.text for s in segments)

        def count(heard):
            blocks = difflib.SequenceMatcher(None, script, _letters(heard), autojunk=False).get_matching_blocks()
            return sum(m.size for m in blocks)

        heard = listen(samples)
        same, extra = count(heard), added(script, _letters(heard))
        if extra or same < SURE_BANGLA * len(script):  # the listener itself sometimes leaves out half a minute of Bangla
            print(f"  {same / max(1, len(script)):.0%} heard at once; listening again in pieces", flush=True)
            step = 16000 * 14
            again = " ".join(listen(samples[i:i + step]) for i in range(0, len(samples), step))
            extra = extra and added(script, _letters(again))  # heard both times: really said
            if count(again) > same:
                heard, same = again, count(again)
        said = _letters(heard)
        if os.environ.get("LISTEN_ALL"):
            print("  ALL " + heard, flush=True)
    except Exception as e:
        print(f"  could not listen to the Bangla: {str(e)[:150]}", flush=True)
        return ""
    print(f"  {same / max(1, len(script)):.0%} of the Bangla letters heard, {len(said)} for {len(script)}, "
          f"in {time.time() - began:.0f} s: {heard.strip()[:120]}", flush=True)
    if extra:
        return f"says things that are not in the script ({len(extra)} letters: {extra[:60]})"
    if same < LEAST_BANGLA * len(script):
        return f"does not say the script (only {same / len(script):.0%} of its letters)"
    return ""


class Misread(RuntimeError):
    """The reading says something else than the script, or is so long that it must."""


LONG_READINGS = 4  # free readings a long video may take in one day


def speak_all(chunks: list, voice: str, workdir: Path, style: str, longest: float = 0) -> list:
    """Every part of a script read by one and the same Gemini model: two models in one video sound
    like two different readers. A model that is only busy is waited for; if it can't read every part,
    the next model reads them all from the start. longest: seconds all parts together may take; some
    models now and then read at half speed, which no speeding up can hide. The reader of this language
    gets a second turn before anybody else is asked."""
    spare, least = None, 0.0  # whole and correct, but not quite the usual voice: better than no video
    errors, words, models = [], max(1, sum(len(c.split()) for c in chunks)), tts_models()
    # a long video (KEEP): only the usual reader, and what it has read is kept for the next try, on another day if need be
    keep = Path(os.environ["TTS_KEEP"]) if os.environ.get("TTS_KEEP") else None
    if keep:
        keep.mkdir(parents=True, exist_ok=True)
        models = models[:1]
    asked = 0
    for turn, model in enumerate(models[:1] + models):
        if turn == 1 and spare is None:
            continue  # it could not read the script at all: no use asking again
        parts, notes = [], style
        for i, chunk in enumerate(chunks):
            kept = keep / f"{hashlib.sha1(f'{model}|{voice}|{chunk}'.encode()).hexdigest()[:16]}.wav" if keep else None
            if kept and kept.exists() and not (turn and spare):
                print(f"  part {i + 1} was read before", flush=True)
                parts.append(Path(shutil.copy(kept, workdir / f"tts{i}.wav")))
                continue
            for attempt in range(5):
                if keep:  # the Shorts of the day need the free readings too
                    if asked >= LONG_READINGS:
                        raise RuntimeError(f"{asked} readings for the long video today, the rest tomorrow")
                    asked += 1
                try:
                    wav = gemini_speak(chunk, voice, workdir / f"tts{i}.wav", style=notes, models=[model])
                    if duration(wav) < len(chunk.split()) / 3.8:  # nobody reads that fast: it stopped early
                        raise RuntimeError(f"{model}: the reading was cut short")
                    if longest and duration(wav) > longest * len(chunk.split()) / words:
                        raise Misread(f"{model}: read far too slowly ({duration(wav):.0f} s for {len(chunk.split())} words)")
                    wrong = misread(wav, chunk, notes)
                    if wrong:
                        raise Misread(f"{model}: {wrong}")
                    parts.append(wav)
                    if kept:
                        shutil.copy(wav, kept)
                    break
                except RuntimeError as e:
                    errors.append(str(e))
                    print(f"  {str(e)[:120]}", flush=True)
                    if isinstance(e, Misread):
                        if notes == SHORT_STYLE[config.LANG] and not os.environ.get("CLONE_JOB", "").strip():
                            notes = ""  # a sample: nothing but the text, so that nothing else can be read aloud
                        elif notes in (SHORT_STYLE[config.LANG], ""):
                            break  # not even with the short request: the next model
                        else:
                            notes = SHORT_STYLE[config.LANG]
                    if attempt == 4 or ("429" in str(e) and "PerDay" in str(e)):
                        break  # used up for today, or never free
                    time.sleep(45)  # the free plan allows only a few readings a minute
            if len(parts) <= i:
                break
        if len(parts) == len(chunks):
            wrong, far = heard_voice(parts)
            if not wrong:
                return parts
            errors.append(f"{model}: {wrong}")
            print(f"  {errors[-1]}; trying again", flush=True)
            if spare is None or far < least:
                spare, least = [p.replace(p.with_name(f"spare{i}.wav")) for i, p in enumerate(parts)], far
            continue
        print(f"  {model} could not read the whole script; trying the next one", flush=True)
    if spare:
        print("  nobody read it in the usual voice: using the reading that comes nearest", flush=True)
        return spare
    raise RuntimeError("no Gemini voice could read the whole script: " + " | ".join(errors[-2:])[:400])


def gemini_speak(text: str, voice: str, dest: Path, style: str = DRAMATIC, models=None) -> Path:
    """Expressive Bangla speech from Gemini's text-to-speech (same free API key as the scripts)."""
    import base64

    import requests

    from .writer import API

    errors = []
    for model in models or tts_models():
        for attempt in range(2):
            resp = requests.post(
                f"{API}/models/{model}:generateContent", params={"key": config.GEMINI_API_KEY},
                timeout=300,
                json={"contents": [{"parts": [{"text": style + text}]}],
                      "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {
                          "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}},
            )
            if resp.status_code == 200:
                break
            day = " PerDay" if "PerDay" in resp.text else ""
            errors.append(f"{model}: {resp.status_code}{day} {resp.text[:150]}")
            print(f"  {errors[-1]}", flush=True)
            if resp.status_code < 500:
                break
            time.sleep(10)
        if resp.status_code != 200:
            continue
        try:
            part = resp.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
        except (KeyError, IndexError) as e:
            errors.append(f"{model}: no audio ({e})")
            continue
        raw = dest.with_suffix(".pcm")
        raw.write_bytes(base64.b64decode(part["data"]))
        run(["ffmpeg", "-nostdin", "-y", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(raw),
             "-ar", "44100", str(dest)])
        print(f"  Gemini speech from {model} ({voice}): {duration(dest):.1f} s", flush=True)
        return dest
    raise RuntimeError("Gemini text-to-speech failed: " + " | ".join(errors[-2:]))


def gemini_tts(text: str, female: bool, dest: Path) -> Path:
    return gemini_speak(text, os.environ.get("TTS_VOICE") or ("Aoede" if female else "Fenrir"), dest)


# male voices Google describes as lively / excitable / upbeat / breathy-soft
STYLE_VOICES = [("Fenrir", "উত্তেজিত"), ("Puck", "প্রাণবন্ত"), ("Sadachbia", "চঞ্চল"), ("Enceladus", "রহস্যময়, ফিসফিসে")]


def styles() -> None:
    """Quick: the same lines read by several Gemini voices with dramatic directions, not yet in
    your voice, to choose the most emotional reading (changing it to your voice keeps the emotion)."""
    state = st.load()
    workdir = config.WORK_DIR / "styles"
    workdir.mkdir(parents=True, exist_ok=True)
    text = _test_text(state, words=50)
    models = tts_models()
    tg.send_message("🎭 আবেগের পরীক্ষা: একই লেখা ৪টা কণ্ঠে, নাটকীয়ভাবে পড়ানো। এগুলো এখনো আপনার গলায় "
                    "বদলানো হয়নি, শুধু পড়ার ধরন আর আবেগ শুনুন। যেটা বাছবেন, সেটাকে আপনার গলায় বদলাব "
                    "(বদলালেও পড়ার ধরন একই থাকে)।\n\n" + text)
    sent = 0
    for i, (voice, mood) in enumerate(STYLE_VOICES, 1):
        try:
            wav = gemini_speak(text, voice, workdir / f"style{i}.wav", models=models)
            _send(wav, f"{_bn_digit(i)}. {voice} ({mood})", f"👆 কণ্ঠ {_bn_digit(i)}: {mood}")
            sent += 1
        except Exception as e:
            print(f"  {voice} failed: {e!r}", flush=True)
    if not sent:
        raise SystemExit("no voice worked")
    tg.send_message("🎧 কোন নম্বরের পড়ার ধরন আর আবেগ সবচেয়ে ভালো লাগল? নম্বরটা লিখে জানান।")


def _bn_digit(n: int) -> str:
    return str(n).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


def way_b(text: str, ref: Path, workdir: Path) -> tuple[Path, Path]:
    hz = _pitch(ref)
    female = hz > 165
    print(f"  your voice's pitch is about {hz:.0f} Hz", flush=True)
    src = workdir / "tts.wav"
    try:
        gemini_tts(text, female, src)
    except Exception as e:
        print(f"  {e}; using Edge's voice instead", flush=True)
        voice = "bn-BD-NabanitaNeural" if female else "bn-BD-PradeepNeural"
        tts = workdir / "tts.mp3"
        run([sys.executable, "-m", "edge_tts", "--voice", voice, "--rate=-5%", "--text", text,
             "--write-media", str(tts)])
        run(["ffmpeg", "-nostdin", "-y", "-i", str(tts), "-ar", "44100", "-ac", "1", str(src)])
    outdir = workdir / "seedvc"
    _patch_seed_vc()
    t = time.time()
    # the 44.1 kHz model that follows the source's pitch: clearer sound, and it keeps the ups and
    # downs (the emotion) of the expressive source voice, moved to your voice's pitch
    subprocess.run(
        [sys.executable, "inference.py", "--source", str(src), "--target", str(ref),
         "--output", str(outdir), "--diffusion-steps", "30", "--length-adjust", "1.0",
         "--inference-cfg-rate", "0.7", "--f0-condition", "True", "--auto-f0-adjust", "True",
         "--fp16", "False"],
        cwd=SEED_VC, check=True, timeout=2400,
    )
    out = sorted(outdir.glob("*.wav"), key=lambda p: p.stat().st_mtime)[-1]
    print(f"  Seed-VC changed {duration(src):.1f} s of voice in {time.time() - t:.0f} s", flush=True)
    return src, out


def _send(path: Path, title: str, caption: str = "") -> None:
    from . import voice

    tg.send_audio(voice.for_telegram(path, path.with_suffix(".m4a")), title, caption=caption)


def check_reading(folder: Path) -> None:
    """Measure and listen to a reading an earlier run made (voice-listen.yml); sends nothing."""
    import json

    text = json.loads((folder / "meta.json").read_text())["text"]
    wav = folder / "source.wav"
    print(f"  {duration(wav):.0f} s, {len(text.split())} words, your pitch {_pitch(folder / 'ref.wav'):.0f} Hz", flush=True)
    print("  uneven:", uneven([wav]) or "no", flush=True)
    print("  misread:", misread(wav, text, dramatic_style()) or "no", flush=True)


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
        "(যেটা আপনি কখনো পড়েননি) আপনার গলায় বানানোর চেষ্টা করেছি। এবার আরও পরিষ্কার, "
        "স্টুডিও মাইকের মতো করার চেষ্টা:\n\n" + text
    )
    if os.environ.get("SEND_REAL", "0") == "1":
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
        # the voice model copies everything in the reference, the phone microphone's dullness too:
        # give it a studio-quality version of your voice to copy
        ref = ai_enhance(ref, workdir / "ref_studio.wav") or ref
        src, out = way_b(text, ref, workdir)
        plain = studio(out, workdir / "way_b_studio.wav")
        _send(plain, "ক. আপনার গলা (স্টুডিও সাউন্ড)",
              "👆 ক: পরিষ্কার করা নমুনা থেকে বদলানো, তারপর স্টুডিও-মাইকের মতো সাউন্ড।")
        sent += 1
        ai = ai_enhance(out, workdir / "way_b_ai.wav")
        if ai:
            _send(studio(ai, workdir / "way_b_ai_studio.wav"), "খ. আপনার গলা (AI দিয়ে স্টুডিও মান)",
                  "👆 খ: একই, কিন্তু শেষে AI দিয়ে আরও পরিষ্কার করা (হারানো উঁচু শব্দ ফিরিয়ে আনা)।")
    except Exception as e:
        print(f"  way B failed: {e!r}", flush=True)
        tg.send_message(f"⚠️ উপায় ২ কাজ করেনি: {str(e)[:300]}")
    if sent:
        tg.send_message("🎧 শুনে বলুন কোনটা বেশি পরিষ্কার লাগছে।")
    else:
        raise SystemExit("no way worked")


if __name__ == "__main__":
    check_reading(Path(sys.argv[2])) if sys.argv[1:2] == ["check"] else main()
