"""When is each word of the script said? Listens to the voice with Whisper (free, runs on the CPU).

Whisper's Bangla transcript is not perfect, but its timing is. The script is matched to the
transcript letter by letter, so every script word gets the time of the sounds that match it;
words with no match are placed in between their neighbours.
"""
from __future__ import annotations

import difflib
import re
import subprocess
import time
from pathlib import Path

from . import config

_STRIP = re.compile(r"[^\w]", re.UNICODE)


def _letters(word: str) -> str:
    return _STRIP.sub("", word).replace("_", "").lower()


def transcribe(audio: Path) -> list:
    """[(word, start, end)] from Whisper, or [] if it is not installed."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        print("  faster-whisper is not installed; timing subtitles by word length", flush=True)
        return []
    started = time.time()
    model = WhisperModel(config.WHISPER_MODEL, device="cpu", compute_type="int8")
    # decode with ffmpeg ourselves (faster-whisper's own decoder breaks with some PyAV versions)
    import numpy as np

    raw = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", str(audio), "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
        capture_output=True, timeout=120, check=True,
    ).stdout
    samples = np.frombuffer(raw, dtype=np.float32)
    segments, _ = model.transcribe(samples, language=config.LANG, word_timestamps=True,
                                   vad_filter=False, beam_size=1, condition_on_previous_text=False)
    words = [(w.word.strip(), w.start, w.end) for seg in segments for w in (seg.words or [])]
    print(f"  whisper heard {len(words)} words in {time.time() - started:.0f} s: "
          + " ".join(w for w, _, _ in words[:25]), flush=True)
    return words


def align(script: str, heard: list, total: float) -> list | None:
    """Times for every script word: [{"w", "s", "e"}], or None if the match is too poor."""
    words = script.split()
    if not words or not heard:
        return None
    # script letters, each knowing its word
    s_chars, s_word = [], []
    for i, w in enumerate(words):
        for ch in _letters(w):
            s_chars.append(ch)
            s_word.append(i)
    # heard letters, each with a time spread evenly over its word
    h_chars, h_time = [], []
    for w, start, end in heard:
        letters = _letters(w)
        for k, ch in enumerate(letters):
            h_chars.append(ch)
            h_time.append(start + (end - start) * (k + 0.5) / len(letters))
    if not s_chars or not h_chars:
        return None
    matcher = difflib.SequenceMatcher(None, s_chars, h_chars, autojunk=False)
    first = [None] * len(words)
    last = [None] * len(words)
    matched = 0
    for a, b, n in matcher.get_matching_blocks():
        for k in range(n):
            wi, tt = s_word[a + k], h_time[b + k]
            first[wi] = tt if first[wi] is None else min(first[wi], tt)
            last[wi] = tt if last[wi] is None else max(last[wi], tt)
            matched += 1
    quality = matched / len(s_chars)
    print(f"  subtitle timing: {quality:.0%} of the script's letters matched the voice", flush=True)
    if quality < 0.3:
        return None

    # anchors: words with matched letters, kept in order (drop any that go backwards)
    anchors, prev = [], -1.0
    for i in range(len(words)):
        if first[i] is not None and first[i] >= prev:
            anchors.append(i)
            prev = first[i]
        else:
            first[i] = last[i] = None
    # fill the gaps: spread unmatched words by length between their neighbours
    weights = [len(_letters(w)) + 1 for w in words]
    starts = [0.0] * len(words)
    ends = [0.0] * len(words)
    bounds = [(-1, 0.0)] + [(i, first[i]) for i in anchors] + [(len(words), total)]
    for (ia, ta), (ib, tb) in zip(bounds, bounds[1:]):
        gap = list(range(ia + 1, ib))
        if ia >= 0:
            starts[ia] = ta
        if not gap:
            continue
        t0 = (last[ia] if ia >= 0 else ta)
        span = max(0.0, tb - t0)
        total_w = sum(weights[g] for g in gap)
        t = t0
        for g in gap:
            starts[g] = t
            t += span * weights[g] / total_w
    for i in range(len(words)):
        nxt = starts[i + 1] if i + 1 < len(words) else total
        end = last[i] + 0.12 if last[i] is not None else nxt
        ends[i] = max(starts[i] + 0.08, min(end, nxt))
    # show each word a moment before its sound, which feels in sync to the eye
    return [{"w": w, "s": round(max(0.0, starts[i] - 0.08), 3), "e": round(ends[i], 3)}
            for i, w in enumerate(words)]


# ---------- timing by the pauses in your voice (no speech recognition needed) ----------

PHRASE_END = ",;:—।?!."


def speech_parts(audio: Path) -> list:
    """Stretches of speech [(start, end)] between pauses of at least 0.18 s."""
    from .video import duration

    total = duration(audio)
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(audio),
         "-af", "silencedetect=noise=-34dB:duration=0.18", "-f", "null", "-"],
        capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL,
    )
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", proc.stderr)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", proc.stderr)]
    parts, t = [], 0.0
    for a, b in zip(starts, ends + [total] * (len(starts) - len(ends))):
        if a - t > 0.12:
            parts.append((t, a))
        t = b
    if total - t > 0.12:
        parts.append((t, total))
    return parts


def by_pauses(script: str, parts: list) -> list | None:
    """Match the script's phrases (split at punctuation) to the stretches of speech.

    A phrase usually ends where you pause, so the subtitles can't drift: every pause resets them.
    Dynamic programming finds the grouping of phrases and speech stretches whose lengths agree best.
    """
    import math

    words = script.split()
    if not words or not parts:
        return None
    weights = [len(_letters(w)) + 1.5 for w in words]
    phrases, cur = [], []
    for i, w in enumerate(words):
        cur.append(i)
        if w[-1] in PHRASE_END:
            phrases.append(cur)
            cur = []
    if cur:
        phrases.append(cur)
    pw = [sum(weights[i] for i in ph) for ph in phrases]
    sd = [b - a for a, b in parts]
    rate = sum(sd) / sum(pw)  # seconds of speech per unit of weight
    K, M, MAXRUN = len(phrases), len(parts), 5
    INF = float("inf")
    cost = [[INF] * (M + 1) for _ in range(K + 1)]
    back = [[None] * (M + 1) for _ in range(K + 1)]
    cost[0][0] = 0.0
    for i in range(1, K + 1):
        for j in range(1, M + 1):
            best, arg = INF, None
            for di in range(1, min(MAXRUN, i) + 1):
                want = sum(pw[i - di:i]) * rate
                for dj in range(1, min(MAXRUN, j) + 1):
                    prev = cost[i - di][j - dj]
                    if prev == INF:
                        continue
                    have = parts[j - 1][1] - parts[j - dj][0]  # includes inner pauses
                    speech = sum(sd[j - dj:j])
                    c = prev + math.log(max(speech, 0.05) / max(want, 0.05)) ** 2 + 0.15 * (di - 1) + 0.15 * (dj - 1)
                    if have > want * 3 + 2:
                        c += 5
                    if c < best:
                        best, arg = c, (di, dj)
            cost[i][j], back[i][j] = best, arg
    if cost[K][M] == INF:
        return None
    groups, i, j = [], K, M
    while i > 0:
        di, dj = back[i][j]
        groups.append((list(range(i - di, i)), list(range(j - dj, j))))
        i, j = i - di, j - dj
    groups.reverse()
    out = [None] * len(words)
    for ph_ids, part_ids in groups:
        idx = [w for p in ph_ids for w in phrases[p]]
        spans = [parts[k] for k in part_ids]
        speech = sum(b - a for a, b in spans)
        wsum = sum(weights[w] for w in idx)

        def at(x):  # x seconds into the speech of this group -> clock time (skips the pauses)
            for a, b in spans:
                if x <= b - a:
                    return a + x
                x -= b - a
            return spans[-1][1]

        acc = 0.0
        for w in idx:
            start = at(acc * speech / wsum)
            acc += weights[w]
            end = at(acc * speech / wsum)
            out[w] = {"w": words[w], "s": round(max(0.0, start - 0.08), 3), "e": round(end, 3)}
    print(f"  subtitle timing: {K} phrases matched to {M} stretches of speech", flush=True)
    return out


def word_times(audio: Path, script: str, total: float) -> list | None:
    """Word timings from the voice: Whisper if WHISPER_MODEL is set and it understands the voice,
    otherwise from the pauses."""
    if config.WHISPER_MODEL:
        try:
            words = align(script, transcribe(audio), total)
            if words:
                return words
        except Exception as e:  # never block the video
            print(f"  could not time the subtitles with whisper: {e}", flush=True)
    try:
        return by_pauses(script, speech_parts(audio))
    except Exception as e:
        print(f"  could not time the subtitles by pauses: {e}", flush=True)
        return None
