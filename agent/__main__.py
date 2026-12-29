"""Command line: python -m agent <check|run|new|sample [job]|test-video>"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time

from . import animate, config, flow, nasa, seen, state as st, telegram as tg, video, writer

SAMPLE_SCRIPT = (
    "ভাবুন তো, সূর্য যদি হঠাৎ নিভে যায়, কী হবে? প্রথম আট মিনিট আপনি কিছুই টের পাবেন না। "
    "কারণ সূর্যের আলো পৃথিবীতে আসতে প্রায় আট মিনিট সময় নেয়। "
    "আপনার কী মনে হয়, তারপর কী হবে? কমেন্টে লিখুন!"
)


def _require(*names: str) -> None:
    missing = [n for n in names if not getattr(config, n)]
    if missing:
        sys.exit("Missing settings (add them as GitHub Secrets): " + ", ".join(missing))


def check() -> None:
    """Tell the workflow whether this run has anything to do, so idle runs finish in seconds."""
    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID and config.GEMINI_API_KEY):
        # not set up yet: finish quietly instead of failing (and emailing) every 15 minutes
        print("Secrets are not set yet; nothing to do.")
        work = False
    else:
        work = flow.has_work(st.load())
    build = work and flow.needs_tools(st.load())
    print(f"work={'true' if work else 'false'} build={'true' if build else 'false'}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"work={'true' if work else 'false'}\nbuild={'true' if build else 'false'}\n")


def bot_check() -> None:
    """Can this channel's bot reach you, and does it receive your messages? Sends nothing; the log
    is public, so it prints only yes/no and counts."""
    tg._call("getMe")
    print("  token works: yes")
    try:
        tg._call("getChat", chat_id=config.TELEGRAM_CHAT_ID)
        tg._call("sendChatAction", chat_id=config.TELEGRAM_CHAT_ID, action="typing")
        print("  can message you: yes")
    except tg.TelegramError as e:
        print(f"  can message you: NO ({e})")
    hook = tg._call("getWebhookInfo")
    print(f"  webhook set: {'YES' if hook.get('url') else 'no'}, messages waiting: {hook.get('pending_update_count')}")


def test_video() -> None:
    """Build a sample video with a test tone instead of a voice, to check images and Bangla subtitles."""
    workdir = config.WORK_DIR / "test"
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True)
    tone = workdir / "tone.wav"
    video.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=220:duration=18",
               "-af", "volume=0.2", str(tone)])
    images = nasa.fetch_images(["Sun", "Earth from space", "solar flare"], 3, workdir / "images")
    out = video.build(tone, images, SAMPLE_SCRIPT, "সূর্য নিভে গেলে কী হবে?", workdir)
    print(f"Built {out} ({out.stat().st_size / 1e6:.1f} MB)")
    if config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID:
        tg.send_video(out, caption="🧪 পরীক্ষার ভিডিও: বাংলা লেখা আর ছবি ঠিক দেখাচ্ছে কিনা দেখুন।")


def sample(job_id: str | None) -> None:
    """Remake an earlier video in the animated style, reusing its sound, and send it to Telegram.

    Changes nothing in the agent's memory: it is only for looking at the new style.
    """
    _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "GEMINI_API_KEY")
    jobs = st.load()["jobs"]
    if not job_id:
        made = [j for j in jobs.values() if j.get("video_file_id")]
        if not made:
            sys.exit("No earlier video to reuse")
        job_id = str(made[-1]["id"])
    job = jobs[job_id]
    workdir = config.WORK_DIR / "sample"
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True)
    script = dict(job["script"])
    script.pop("scenes", None)
    script.pop("thumbnail", None)
    if job.get("voice_parts") or job.get("voice_file_id"):  # the original recording: whole pipeline
        voice_file = flow.download_voice(job.get("voice_parts") or job["voice_file_id"], workdir)
        out = flow.build_animated(script, voice_file, workdir, variant=int(job_id))
    else:  # only the finished video is left: reuse its sound
        old = tg.download_file(job["video_file_id"], workdir / "old.mp4")
        audio = workdir / "sound.wav"
        video.run(["ffmpeg", "-y", "-i", str(old), "-vn", "-ar", "48000", "-ac", "2", str(audio)])
        audio = animate.pad(audio, workdir / "sound_padded.wav")
        plan = {"script": script["script"], "scenes": flow.scenes_for(script)}
        out = animate.build(audio, plan, workdir, end_card=animate.END_CARD)
    print("Scenes:", *[f"  {s['type']}: {s.get('heading') or s.get('text') or s.get('query') or ''}"
                       for s in script.get("scenes") or []], sep="\n", flush=True)
    tg.send_video(out, caption=f"🧪 নমুনা: ভিডিও #{job_id} নতুন করে।\n"
                               "এটা শুধু দেখার জন্য, আপলোডের জন্য না।")
    thumb = workdir / "thumbnail.jpg"
    if thumb.exists():
        tg.send_document(thumb, caption="🖼️ নমুনার থাম্বনেইল", mime="image/jpeg")


def voice_check() -> None:
    """Run the voice clean-up on a made-up noisy recording, to check every filter works here."""
    from . import voice

    workdir = config.WORK_DIR / "voicecheck"
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True)
    raw = workdir / "raw.wav"
    # "speech": a wobbling tone in bursts with gaps, plus fan-like noise
    video.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
               "aevalsrc='0.5*sin(2*PI*(180+40*sin(2*PI*3*t))*t)*gt(sin(2*PI*0.35*t),-0.2)':s=48000:d=12",
               "-f", "lavfi", "-i", "anoisesrc=color=pink:amplitude=0.05:d=12",
               "-filter_complex", "[0][1]amix=inputs=2:normalize=0", str(raw)])
    out = voice.enhance(raw, workdir / "clean.wav")
    print(f"voice-check ok: {out} ({video.duration(out):.1f} s), RNNoise model: {voice.RNNOISE_FILE.exists()}")


def make_thumbnail(job_id: str | None) -> None:
    """Make and send the thumbnail of a video that was made before thumbnails existed."""
    _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
    state = st.load()
    jobs = state["jobs"]
    if not job_id:
        made = [j for j in jobs.values() if j.get("video_file_id")]
        if not made:
            sys.exit("No video yet")
        job_id = str(made[-1]["id"])
    job = jobs[job_id]
    script = job["script"]
    if not script.get("thumbnail") and config.GEMINI_API_KEY:
        try:
            script["thumbnail"] = writer.storyboard(script)["thumbnail"]
        except writer.WriterError as e:
            print(f"Gemini failed, using the first scene: {e}", flush=True)
    thumb = writer.thumbnail_from(script, script.get("scenes") or [])
    print("Thumbnail:", thumb, flush=True)
    out = animate.thumbnail(thumb, config.WORK_DIR / f"job{job_id}" / "thumbnail.jpg")
    flow.send_thumbnail(job, out)
    st.save(state)


def details(job_id: str | None, thumb: bool = True) -> None:
    """Send a video's thumbnail (unless thumb is False) and copyable title/description again."""
    _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
    jobs = st.load()["jobs"]
    if not job_id:
        job_id = str([j for j in jobs.values() if j.get("video_file_id")][-1]["id"])
    job = jobs[job_id]
    if thumb and job.get("thumb_file_id"):
        tg.resend_document(job["thumb_file_id"], caption=f"🖼️ ভিডিও #{job_id}-এর থাম্বনেইল")
    flow.send_upload_text(job)


def align_check(job_id: str | None) -> None:
    """Show what Whisper hears in a job's voice and how well it matches the script."""
    from . import align, voice

    jobs = st.load()["jobs"]
    job = jobs[job_id or str([j for j in jobs.values() if j.get("voice_file_id")][-1]["id"])]
    workdir = config.WORK_DIR / "aligncheck"
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True)
    raw = tg.download_file(job["voice_file_id"], workdir / "voice_in.ogg")
    clean = voice.enhance(raw, workdir / "voice.wav")
    words = align.word_times(clean, job["script"]["script"], video.duration(clean))
    for w in (words or [])[:40]:
        print(f"  {w['s']:6.2f} {w['e']:6.2f}  {w['w']}")
    if config.WHISPER_MODEL and words:  # how far off timing by the pauses alone would be
        guess = align.by_pauses(job["script"]["script"], align.speech_parts(clean)) or []
        off = [abs(a["s"] - b["s"]) for a, b in zip(words, guess)]
        if off:
            print(f"  pauses alone: {sum(off) / len(off):.2f} s off on average, {max(off):.2f} s at worst, "
                  f"{sum(o > 0.5 for o in off)} of {len(off)} words more than half a second off")


def _find_voice(job: dict) -> str | None:
    """The voice you sent for a job, found in the Telegram chat between the script and the video.

    The Bot API cannot read old messages, so each one is forwarded (to see what it is) and the
    copy is deleted straight away.
    """
    first, last = job.get("script_msg_id"), job.get("video_msg_id")
    if not first or not last:
        return None
    for mid in range(last - 1, first, -1):
        try:
            msg = tg._call("forwardMessage", chat_id=config.TELEGRAM_CHAT_ID,
                           from_chat_id=config.TELEGRAM_CHAT_ID, message_id=mid, disable_notification=True)
        except Exception:
            continue
        try:
            tg._call("deleteMessage", chat_id=config.TELEGRAM_CHAT_ID, message_id=msg["message_id"])
        except Exception:
            pass
        media = msg.get("voice") or msg.get("audio")
        if media:
            print(f"  found the voice in message {mid}", flush=True)
            return media["file_id"]
    return None


def rebuild(job_id: str) -> None:
    """Make a job's video again in the current style, from its original voice, for approval.
    job_id "5 keep": with the same storyboard, only finding the footage again."""
    job_id, _, how = job_id.partition(" ")
    _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "GEMINI_API_KEY")
    state = st.load()
    job = state["jobs"][job_id]
    voice_id = job.get("voice_parts") or job.get("voice_file_id") or _find_voice(job)
    if not voice_id:
        tg.send_message(f"⚠️ ভিডিও #{job_id}-এর voice খুঁজে পেলাম না। "
                        "ভিডিওটার reply হিসেবে voice আবার পাঠান, নতুন করে বানিয়ে দেব।")
        sys.exit(f"No voice found for job {job_id}")
    old = job.get("video_msg_id")
    if how != "keep":
        job["script"].pop("scenes", None)
        job["script"].pop("thumbnail", None)
    with flow.clicks(state):
        flow.build_video(job, voice_id, reply_to=old)
    if old:
        try:
            tg.remove_buttons(old)
        except Exception:
            pass
    st.save(state)


def inspect(span: str) -> None:
    """What the chat messages first-last are (forwarded to look at, then the copies deleted)."""
    first, last = (int(x) for x in span.split("-"))
    for mid in range(first, last + 1):
        try:
            msg = tg._call("forwardMessage", chat_id=config.TELEGRAM_CHAT_ID,
                           from_chat_id=config.TELEGRAM_CHAT_ID, message_id=mid, disable_notification=True)
        except Exception as e:
            print(f"  {mid}: -- ({str(e)[:60]})")
            continue
        try:
            tg._call("deleteMessage", chat_id=config.TELEGRAM_CHAT_ID, message_id=msg["message_id"])
        except Exception:
            pass
        origin = msg.get("forward_origin", {})
        who = "bot" if (origin.get("sender_user") or {}).get("is_bot") else "you"
        media = msg.get("voice") or msg.get("audio")
        what = (f"VOICE {media.get('duration')} s" if media else (msg.get("text") or msg.get("caption") or "?")[:70])
        print(f"  {mid}: {who}: {what}".replace("\n", " "), flush=True)


def resend(span: str) -> None:
    """Send again the bot's latest voice test (from its last 🧪 message on) found in messages first-last."""
    first, last = (int(x) for x in (span or "240-420").split("-"))
    found, misses = [], 0
    for mid in range(first, last + 1):
        try:
            msg = _forwarded(mid)
        except Exception:
            misses += 1
            if misses > 25 and found:
                break  # past the end of the chat
            continue
        misses = 0
        if (msg.get("forward_origin", {}).get("sender_user") or {}).get("is_bot"):
            found.append((mid, msg.get("text") or msg.get("caption") or ""))
    starts = [i for i, (_, text) in enumerate(found) if text.startswith("🧪")]
    if not starts:
        sys.exit("no voice test found in those messages")
    test = []
    for mid, text in found[starts[-1]:]:
        test.append(mid)
        if text.startswith("🎧"):
            break  # the test ends with its question
    for mid in test:
        tg._call("copyMessage", chat_id=config.TELEGRAM_CHAT_ID, from_chat_id=config.TELEGRAM_CHAT_ID,
                 message_id=mid)
        print(f"  sent message {mid} again", flush=True)


def delete(span: str) -> None:
    """Delete the bot's own messages first-last (for cleaning up mistakes; Telegram allows 48 h)."""
    first, last = (int(x) for x in span.split("-"))
    for mid in range(first, last + 1):
        try:
            tg._call("deleteMessage", chat_id=config.TELEGRAM_CHAT_ID, message_id=mid)
            print(f"  deleted {mid}", flush=True)
        except Exception as e:
            print(f"  {mid}: {str(e)[:80]}", flush=True)


def thumbs_check(job_id: str) -> None:
    """New thumbnails for an earlier video, only to look at them (sends nothing). Takes three small questions."""
    from . import animate, footage, poster

    script, sheet = st.load()["jobs"][job_id]["script"], config.WORK_DIR / "sheet"
    sheet.mkdir(parents=True, exist_ok=True)
    data = dict(writer.thumbnails(script), topic=config.TOPIC, style=int(job_id))
    for n, key in enumerate(("thumbnail", "thumbnail2")):
        data[key].update(layout=(int(job_id) + 2 * n) % animate.THUMB_LAYOUTS, second=n == 1)
        print("  asked for:", data[key], flush=True)
    poster.choose(data, {}, script["title"], sheet)
    extra = {k: v for k, v in data.items() if not k.startswith("thumbnail")}
    for key in ("thumbnail", "thumbnail2"):
        animate.thumbnail(data[key], sheet / f"{key}.jpg", extra)


def footage_check(job_id: str) -> None:
    """Make a new storyboard for a job and fetch its footage, to see what it finds (sends nothing)."""
    from . import footage, imagery

    state = st.load()
    if job_id:
        script = dict(state["jobs"][job_id]["script"])
    else:  # no job yet (a new channel): write a new script just for this check
        script = writer.write_script(state["topics_done"])
        print(f"  new script: {script['title']}\n{script['script']}\n  tags: {script['tags']}", flush=True)
    keep = config.CHANNEL == "terra_bn" and script.get("scenes")
    board = {k: script[k] for k in ("scenes", "thumbnail", "thumbnail2") if k in script} if keep else None
    script.pop("scenes", None), script.pop("thumbnail", None)
    board = board or writer.storyboard(script, flow._recent_pictures(script))
    seen.load(job_id, again=True)
    print("  thumbnail:", board["thumbnail"], flush=True)
    for s in board["scenes"]:
        print("   ", json.dumps(s, ensure_ascii=False)[:420], flush=True)
    kinds = {}
    for s in board["scenes"]:
        kinds[s.get("show") or s.get("shot") or s["type"]] = kinds.get(s.get("show") or s.get("shot") or s["type"], 0) + 1
    print(f"  {len(board['scenes'])} scenes: {kinds}", flush=True)
    # the whole film without a voice, two pictures a second: enough to see what will be on screen
    from . import animate, video

    work = config.WORK_DIR / "footcheck"
    work.mkdir(parents=True, exist_ok=True)
    silence = work / "silence.wav"
    video.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anoisesrc=a=0.001:d="
               + str(round(len(script["script"].split()) / 2.15)), str(silence)])
    config.FPS = 2
    film = animate.build(silence, dict(script, **board, variant=int(job_id or 7) + 1000), work)
    print(*flow._look_over(film, dict(script, **board), work), sep="\n\n", flush=True)
    sheet = config.WORK_DIR / "sheet"
    sheet.mkdir(parents=True, exist_ok=True)
    video.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", str(film), "-vf",
               "fps=1/2,scale=216:-1,tile=10x5:padding=4", str(sheet / "check%d.jpg")])
    for file in work.glob("thumbnail*.jpg"):
        (sheet / file.name).write_bytes(file.read_bytes())


def _forwarded(mid: int) -> dict:
    msg = tg._call("forwardMessage", chat_id=config.TELEGRAM_CHAT_ID,
                   from_chat_id=config.TELEGRAM_CHAT_ID, message_id=mid, disable_notification=True)
    try:
        tg._call("deleteMessage", chat_id=config.TELEGRAM_CHAT_ID, message_id=msg["message_id"])
    except Exception:
        pass
    return msg


def adopt(spec: str) -> None:
    """Repair: make a job from a script message the agent sent but lost, and the voices read for it.

    spec: "<job> <script message> <first voice>-<last voice> [<first>-<last> messages to unbutton]"
    """
    import re

    _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "GEMINI_API_KEY")
    bits = spec.split()
    job_id, script_mid = bits[0], int(bits[1])
    v1, v2 = (int(x) for x in bits[2].split("-"))
    state = st.load()
    job = state["jobs"][job_id]
    head = _forwarded(script_mid)["text"]
    title = head.split("\n", 1)[0].split(":", 1)[1].strip()
    first_part = _forwarded(script_mid + 1)["text"]
    n = int(re.search(r"ভাগ \S+/(\S+)", first_part).group(1).translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")))
    parts = []
    for k in range(n):
        text = first_part if k == 0 else _forwarded(script_mid + 1 + k)["text"]
        body = text.split("\n\n", 1)[1].rsplit("\n\n↩️", 1)[0].strip()
        parts.append({"text": body, "msg_id": script_mid + 1 + k})
    voices = []
    for mid in range(v1, v2 + 1):
        m = _forwarded(mid)
        media = m.get("voice") or m.get("audio")
        if media:
            voices.append(media["file_id"])
    print(f"  adopting '{title}': {n} parts, {len(voices)} voices", flush=True)
    job["script"]["title"] = title
    job["script"]["script"] = " ".join(p["text"] for p in parts)
    job["script"].pop("scenes", None)
    job["script"].pop("thumbnail", None)
    job["script_msg_id"] = script_mid
    job["parts"] = parts
    job["part_voices"] = {str(i): fid for i, fid in enumerate(voices[:n])}
    state.pop("pending_voice", None)
    state.pop("pending_voices", None)
    if len(bits) > 3:
        b1, b2 = (int(x) for x in bits[3].split("-"))
        for mid in range(b1, b2 + 1):
            tg.remove_buttons(mid)
    st.save(state)
    if len(voices) >= n:
        tg.send_message(f"✅ ভিডিও #{job_id}: আপনার পাঠানো {_bn(n)} ভাগ খুঁজে পেয়েছি, জোড়া দিয়ে বানাচ্ছি।")
        flow.build_video(job, voices[:n], v2)
        st.save(state)


def _bn(n) -> str:
    return str(n).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "run"
    if cmd == "check":
        check()
    elif cmd == "run":
        _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "GEMINI_API_KEY")
        flow.run(st.load())
    elif cmd == "new":
        _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "GEMINI_API_KEY")
        state = st.load()
        flow.send_new_script(state)
        st.save(state)
    elif cmd == "sample":
        sample(sys.argv[2] if len(sys.argv) > 2 else os.environ.get("JOB_ID", "").strip() or None)
    elif cmd == "adopt":
        adopt(os.environ["JOB_ID"].strip())
    elif cmd == "inspect":
        inspect(os.environ["JOB_ID"].strip())
    elif cmd == "rebuild":
        rebuild(sys.argv[2] if len(sys.argv) > 2 else os.environ["JOB_ID"].strip())
    elif cmd == "align-check":
        align_check(sys.argv[2] if len(sys.argv) > 2 else os.environ.get("JOB_ID", "").strip() or None)
    elif cmd == "details":
        details(sys.argv[2] if len(sys.argv) > 2 else os.environ.get("JOB_ID", "").strip() or None)
    elif cmd == "caption":
        details(sys.argv[2] if len(sys.argv) > 2 else os.environ.get("JOB_ID", "").strip() or None, thumb=False)
    elif cmd == "thumbnail":
        make_thumbnail(sys.argv[2] if len(sys.argv) > 2 else os.environ.get("JOB_ID", "").strip() or None)
    elif cmd == "voice-check":
        voice_check()
    elif cmd == "test-video":
        test_video()
    elif cmd == "delete":
        delete(os.environ["JOB_ID"].strip())
    elif cmd == "resend":
        resend(os.environ.get("JOB_ID", "").strip())
    elif cmd == "bot-check":
        _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
        bot_check()
    elif cmd == "youtube-check":
        from . import youtube

        if not config.youtube_enabled():
            sys.exit("no YouTube permission saved for this channel yet")
        youtube.check_channel(youtube._client())
        print(f"  YouTube permission is right for {config.CHANNEL}; uploads are {config.YT_PRIVACY}")
        print(f"  phone verified (long uploads): {youtube.long_uploads()}")
        from . import learn  # only counts here: the numbers themselves are private and this log is public

        rows = learn.numbers(st.load())
        print(f"  {len(rows)} videos old enough to learn from; watching times of {len(learn.watching(st.load(), rows))} of the best and weakest; "
              f"advice for the next script: {'yes' if learn.advice(st.load()) else 'not yet'}")
    elif cmd == "footage-check" and os.environ.get("JOB_ID", "").strip().endswith("t"):  # e.g. 34t: only the thumbnails
        _require("GEMINI_API_KEY")
        thumbs_check(os.environ["JOB_ID"].strip()[:-1])
    elif cmd == "footage-check":
        footage_check(os.environ.get("JOB_ID", "").strip())
    elif cmd == "voice-read":
        _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
        from . import reading

        state = st.load()
        reading.start(state)
        st.save(state)
    elif cmd == "set-thumbnail":  # the owner asked for it: "34 <run>" = video 34 gets thumbnail.jpg of that trial run
        import subprocess
        from . import youtube

        job_id, run_id = os.environ["JOB_ID"].split()
        job = st.load()["jobs"][job_id]
        if job["status"] != st.UPLOADED or not job.get("youtube_id"):
            sys.exit(f"#{job_id} is not on YouTube")
        got = config.WORK_DIR / "new_thumbnail"
        subprocess.run(["gh", "run", "download", str(int(run_id)), "-n", f"sheet-{config.CHANNEL}", "-D", str(got)], check=True)
        youtube.check_channel(youtube._client())
        youtube.set_thumbnail(job["youtube_id"], got / "thumbnail.jpg")
        print(f"  #{job_id}: new thumbnail set on {job['youtube_id']}", flush=True)
    elif cmd == "upload":  # the owner asked for this upload in so many words
        _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
        state = st.load()
        job = state["jobs"][os.environ["JOB_ID"].strip()]
        if job["status"] == st.UPLOADED and job.get("youtube_id"):  # again, only if the owner deleted it there
            from . import youtube

            if not youtube.is_gone(job["youtube_id"]):
                sys.exit(f"#{job['id']} is still on YouTube")
            job.setdefault("deleted_ids", []).append(job.pop("youtube_id"))
            job["status"] = st.WAITING_APPROVAL
        if job["status"] != st.WAITING_APPROVAL or job.get("youtube_id"):
            sys.exit(f"#{job['id']} is not waiting to be uploaded")
        try:
            tg.remove_buttons(job["video_msg_id"])
        except Exception as e:  # they are gone already
            print(f"  buttons: {str(e)[:100]}", flush=True)
        flow.publish(job)
        st.save(state)
    elif cmd == "greeting":
        _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
        state = st.load()
        flow.send_greeting(state, os.environ["JOB_ID"].strip())
        st.save(state)
    elif cmd == "clone-job":
        _require("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "GEMINI_API_KEY")
        state = st.load()
        job = state["jobs"][os.environ["JOB_ID"].strip()]
        if not job["script"].get("fixed"):
            before = job["script"]["script"]
            job["script"] = writer.check_script(job["script"])
            if job["script"]["script"] != before:
                tg.send_message(f"✏️ ভিডিও #{job['id']}-এর স্ক্রিপ্টে ভুল ঠিক করলাম:\n\n{job['script']['script']}")
            job["script"].pop("scenes", None)  # a new storyboard: more real footage
            job["script"].pop("thumbnail", None)
        if job.get("youtube_id"):  # a better version of an uploaded video: offered again, and put in its place
            job["replaces"] = job.pop("youtube_id")
        flow.start_clone(job, config.CLONE_VOICE)
        st.save(state)
    elif cmd == "voice-styles":
        from . import clonetest

        clonetest.styles()
    elif cmd == "voice-clone-test":
        from . import clonetest

        clonetest.main()
    else:
        sys.exit(f"Unknown command: {cmd}")


if __name__ == "__main__":
    main()
