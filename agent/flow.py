"""What the agent does on each run: send scripts on schedule, react to your Telegram messages."""
from __future__ import annotations

import shutil
import traceback
from datetime import datetime
from zoneinfo import ZoneInfo

from . import animate, config, nasa, state as st, telegram as tg, video, writer

HELP = (
    "🚀 মহাকাশ Shorts এজেন্ট\n\n"
    "/new — এখনই নতুন একটা স্ক্রিপ্ট পাঠাও\n"
    "/status — কোন ভিডিও কোন অবস্থায় আছে\n\n"
    "স্ক্রিপ্ট পেলে ওই মেসেজে reply করে voice message পাঠান।"
)


def _is_mine(chat: dict) -> bool:
    return str(chat.get("id")) == str(config.TELEGRAM_CHAT_ID)


# ---------- deciding whether there is anything to do (cheap, no installs needed) ----------

def due_slot(state: dict) -> str | None:
    now = datetime.now(ZoneInfo(config.TIMEZONE))
    today = now.strftime("%Y-%m-%d")
    done = state["slots_done"].get(today, [])
    passed = [s for s in config.SLOTS if s <= now.strftime("%H:%M") and s not in done]
    return passed[-1] if passed else None


def has_work(state: dict) -> bool:
    if due_slot(state):
        return True
    return bool(tg.get_updates(state["telegram_offset"]))


# ---------- the main run ----------

def run(state: dict) -> None:
    for update in tg.get_updates(state["telegram_offset"]):
        state["telegram_offset"] = update["update_id"] + 1
        try:
            if "callback_query" in update:
                on_button(state, update["callback_query"])
            elif "message" in update:
                on_message(state, update["message"])
        except Exception:
            traceback.print_exc()
            tg.send_message("⚠️ একটা সমস্যা হয়েছে:\n" + traceback.format_exc()[-1500:])
        st.save(state)  # save after every update so nothing is handled twice

    slot = due_slot(state)
    if slot:
        today = datetime.now(ZoneInfo(config.TIMEZONE)).strftime("%Y-%m-%d")
        # mark every slot up to now as done, so a late run doesn't send a burst of scripts
        state["slots_done"][today] = [s for s in config.SLOTS if s <= slot] + [
            s for s in state["slots_done"].get(today, []) if s > slot
        ]
        if len(st.jobs_with(state, st.WAITING_VOICE)) < config.MAX_WAITING:
            send_new_script(state)
        st.save(state)


def send_new_script(state: dict) -> None:
    try:
        script = writer.write_script(state["topics_done"])
    except writer.WriterError as e:
        print(f"Script writing failed: {e}", flush=True)
        tg.send_message(f"⚠️ স্ক্রিপ্ট লিখতে পারলাম না: {e}\nএকটু পরে /new লিখে আবার চেষ্টা করুন।")
        return
    job = st.new_job(state, script)
    words = len(script["script"].split())
    text = (
        f"🎬 ভিডিও #{job['id']}: {script['title']}\n"
        f"({words} শব্দ, পড়তে প্রায় {_minutes(words / 2.3)})\n\n"
        f"{script['script']}\n\n"
        "🎙️ এই মেসেজে reply করে স্ক্রিপ্টটা পড়ে voice message পাঠান।\n"
        "৩ মিনিটের মধ্যে রাখার চেষ্টা করুন (Shorts-এর সীমা)। একটু বেশি হলে আমি নিজেই হালকা দ্রুত করে দেব।"
    )
    msg = tg.send_message(
        text,
        markup=tg.buttons(
            [("🔄 অন্য বিষয়", f"another:{job['id']}"), ("❌ বাদ দিন", f"skip:{job['id']}")]
        ),
    )
    job["script_msg_id"] = msg["message_id"]


def on_message(state: dict, msg: dict) -> None:
    if not _is_mine(msg.get("chat", {})):
        return  # ignore strangers
    voice = msg.get("voice") or msg.get("audio")
    if voice:
        on_voice(state, msg, voice)
        return
    text = (msg.get("text") or "").strip().lower()
    if text.startswith("/new"):
        send_new_script(state)
    elif text.startswith("/status"):
        tg.send_message(status_text(state))
    elif text.startswith(("/start", "/help")):
        tg.send_message(HELP)


def _job_for_voice(state: dict, msg: dict):
    waiting = st.jobs_with(state, st.WAITING_VOICE)
    reply_id = (msg.get("reply_to_message") or {}).get("message_id")
    if reply_id:
        for job in state["jobs"].values():
            if job["script_msg_id"] == reply_id and job["status"] == st.WAITING_VOICE:
                return job
            # a reply to a finished video (or its script) that isn't approved yet: make it again
            if (reply_id in (job["script_msg_id"], job.get("video_msg_id"))
                    and job["status"] == st.WAITING_APPROVAL):
                return job
    if len(waiting) == 1:
        return waiting[0]
    return None


def on_voice(state: dict, msg: dict, voice: dict) -> None:
    job = _job_for_voice(state, msg)
    if job is None:
        waiting = st.jobs_with(state, st.WAITING_VOICE)
        if not waiting:
            remakes = st.jobs_with(state, st.WAITING_APPROVAL)
            if not remakes:
                tg.send_message("🤔 এখন কোনো স্ক্রিপ্ট voice-এর অপেক্ষায় নেই। নতুন স্ক্রিপ্টের জন্য /new লিখুন।",
                                reply_to=msg["message_id"])
                return
            # no script is waiting, but some videos are: offer to make one of them again
            state["pending_voice"] = {"file_id": voice["file_id"], "msg_id": msg["message_id"]}
            tg.send_message(
                "🤔 এখন কোনো স্ক্রিপ্ট voice-এর অপেক্ষায় নেই। এই voice দিয়ে কোন ভিডিওটা আবার বানাব?",
                markup=tg.buttons(*[
                    [(f"🔁 #{j['id']}: {j['script']['title'][:40]}", f"voicefor:{j['id']}")]
                    for j in remakes[-6:]
                ]),
                reply_to=msg["message_id"],
            )
            return
        # not a reply and several scripts are waiting: keep the voice and ask which one it is
        state["pending_voice"] = {"file_id": voice["file_id"], "msg_id": msg["message_id"]}
        tg.send_message(
            "🤔 এই voice message কোন স্ক্রিপ্টের? নিচে বেছে দিন:",
            markup=tg.buttons(*[
                [(f"#{j['id']}: {j['script']['title'][:40]}", f"voicefor:{j['id']}")]
                for j in waiting[-6:]
            ]),
            reply_to=msg["message_id"],
        )
        return
    build_video(job, voice["file_id"], msg["message_id"])


def build_video(job: dict, voice_file_id: str, reply_to: int | None) -> None:
    tg.send_message(f"⏳ ভিডিও #{job['id']} বানানো শুরু করলাম, কয়েক মিনিট লাগবে…",
                    reply_to=reply_to)
    workdir = config.WORK_DIR / f"job{job['id']}"
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True)
    job["voice_file_id"] = voice_file_id
    voice_file = tg.download_file(voice_file_id, workdir / "voice_in.ogg")
    script = job["script"]
    if config.STYLE == "slideshow":
        images = nasa.fetch_images(script["image_queries"], config.IMAGES_PER_VIDEO, workdir / "images")
        out = video.build(voice_file, images, script["script"], script["title"], workdir)
    else:
        out = build_animated(script, voice_file, workdir, variant=int(job["id"]))
    if config.youtube_enabled():
        caption = f"🎬 ভিডিও #{job['id']}: {script['title']}\n\nআপলোড করব?"
        approve = "✅ আপলোড"
    else:
        caption = (f"🎬 ভিডিও #{job['id']}: {script['title']}\n\n"
                   "নিচে থাম্বনেইল আর টাইটেল-বর্ণনা আছে। YouTube-এ আপলোড করে ✅ চাপুন।")
        approve = "✅ আপলোড করেছি"
    sent = tg.send_video(
        out,
        caption=caption,
        markup=tg.buttons(
            [(approve, f"approve:{job['id']}")],
            [("🎙️ আবার রেকর্ড করব", f"rerecord:{job['id']}"), ("❌ বাতিল", f"reject:{job['id']}")],
        ),
    )
    job["video_msg_id"] = sent["message_id"]
    job["video_file_id"] = sent["video"]["file_id"]
    job["status"] = st.WAITING_APPROVAL
    send_thumbnail(job, workdir / "thumbnail.jpg")
    if not config.youtube_enabled():
        send_upload_text(job)
    if config.VOICE_COMPARE:
        send_voice_comparison(workdir, sent["message_id"])


THUMB_CAPTION = ("🖼️ ভিডিও #{id}-এর থাম্বনেইল।\n"
                 "YouTube অ্যাপে Short আপলোডের সময় ✏️ (edit) → Thumbnail → ফোন থেকে এই ছবিটা দিন।")


def _minutes(seconds: float) -> str:
    m, s = divmod(int(round(seconds)), 60)
    bn = str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯")
    return (f"{m} মিনিট {s} সেকেন্ড" if m else f"{s} সেকেন্ড").translate(bn)


def send_upload_text(job: dict) -> None:
    """Title and description, each in a box that copies itself when tapped."""
    from html import escape

    script = job["script"]
    tg.send_message(
        f"📋 ভিডিও #{job['id']}: ট্যাপ করলেই কপি হবে\n\n"
        f"<b>টাইটেল:</b>\n<code>{escape(script['title'])}</code>\n\n"
        f"<b>বর্ণনা:</b>\n<code>{escape(_description(script))}</code>",
        html=True,
    )


def send_thumbnail(job: dict, path) -> None:
    if not path.exists():
        return
    try:
        doc = tg.send_document(path, caption=THUMB_CAPTION.format(id=job["id"]), mime="image/jpeg")
        job["thumb_file_id"] = doc["document"]["file_id"]
    except Exception as e:  # never block the video for it
        print(f"Could not send the thumbnail: {e}", flush=True)


def send_voice_comparison(workdir, reply_to: int) -> None:
    """The raw recording and the cleaned voice, to hear the difference."""
    try:
        from . import voice

        before = voice.for_telegram(workdir / "voice_in.ogg", workdir / "before.m4a")
        after = voice.for_telegram(workdir / "voice.wav", workdir / "after.m4a")
        tg.send_audio(before, "আগে (আপনার রেকর্ড)", reply_to=reply_to)
        tg.send_audio(after, "পরে (পরিষ্কার করা)",
                      caption="🎧 আপনার voice আগে আর পরে। শুনে মিলিয়ে দেখুন।", reply_to=reply_to)
    except Exception as e:  # only a sample; never block the video for it
        print(f"Could not send the voice comparison: {e}", flush=True)


def scenes_for(script: dict) -> list:
    """The storyboard saved with the script, or a new one; a plain one if Gemini fails."""
    if not script.get("scenes"):
        try:
            board = writer.storyboard(script)
            script["scenes"], script["thumbnail"] = board["scenes"], board["thumbnail"]
        except writer.WriterError as e:
            print(f"Storyboard failed, using a simple one: {e}", flush=True)
            return writer.simple_storyboard(script)
    return script["scenes"]


SHORTS_LIMIT = 179.0  # YouTube Shorts can be at most 3 minutes


def _fit_shorts(voice):
    """If the voice and end card would pass 3 minutes, speed the voice up a little (up to 12%)."""
    room = SHORTS_LIMIT - animate.END_CARD
    length = video.duration(voice)
    if length <= room:
        return voice
    tempo = length / room
    if tempo > 1.12:
        print(f"  voice is {length:.0f} s: too long to fit 3 minutes even sped up; it stays long", flush=True)
        tempo = 1.12
    faster = voice.with_name("voice_fast.wav")
    video.run(["ffmpeg", "-y", "-i", str(voice), "-af", f"atempo={tempo:.4f}", str(faster)])
    faster.replace(voice)
    print(f"  voice was {length:.1f} s: sped up {tempo:.3f}x to fit a Short", flush=True)
    return voice


def build_animated(script: dict, voice_file, workdir, variant: int = 0):
    audio = video.clean_voice(voice_file, workdir / "voice.wav")
    audio = _fit_shorts(audio)
    audio = animate.pad(audio, workdir / "voice_padded.wav")  # room for the end card
    if config.MUSIC:
        from . import music

        bed = music.make(video.duration(audio), workdir / "music.wav")
        audio = music.mix(audio, bed, workdir / "mixed.wav", config.MUSIC_DB)
    scenes = scenes_for(script)
    plan = {"script": script["script"], "scenes": scenes, "title": script.get("title"), "variant": variant,
            "thumbnail": writer.thumbnail_from(script, scenes)}
    return animate.build(audio, plan, workdir, end_card=animate.END_CARD, voice=workdir / "voice.wav")


def on_button(state: dict, cb: dict) -> None:
    msg = cb.get("message") or {}
    if not _is_mine(msg.get("chat", {})):
        return
    action, _, job_id = (cb.get("data") or "").partition(":")
    job = state["jobs"].get(job_id)
    tg.remove_buttons(msg.get("message_id"))
    if job is None:
        tg.answer_callback(cb["id"], "এই ভিডিওটা আর নেই")
        return
    tg.answer_callback(cb["id"], "ঠিক আছে")

    if action == "voicefor" and job["status"] in (st.WAITING_VOICE, st.WAITING_APPROVAL):
        pending = state.pop("pending_voice", None)
        if pending:
            build_video(job, pending["file_id"], pending["msg_id"])
        else:
            tg.send_message("🤔 voice message-টা আর খুঁজে পাচ্ছি না। স্ক্রিপ্টের মেসেজে reply করে আবার পাঠান।")
    elif action in ("skip", "another") and job["status"] == st.WAITING_VOICE:
        job["status"] = st.REJECTED
        tg.send_message(f"🗑️ ভিডিও #{job_id} বাদ দিলাম।")
        if action == "another":
            send_new_script(state)
    elif action == "reject" and job["status"] == st.WAITING_APPROVAL:
        job["status"] = st.REJECTED
        tg.send_message(f"🗑️ ভিডিও #{job_id} বাতিল করলাম, আপলোড হবে না।")
    elif action == "rerecord" and job["status"] == st.WAITING_APPROVAL:
        job["status"] = st.WAITING_VOICE
        again = tg.send_message(
            f"🎙️ ভিডিও #{job_id}: এই মেসেজে reply করে নতুন voice message পাঠান।\n\n"
            + job["script"]["script"],
        )
        job["script_msg_id"] = again["message_id"]
    elif action == "approve" and job["status"] == st.WAITING_APPROVAL:
        publish(job)


def _description(script: dict) -> str:
    tags = " ".join("#" + t.replace(" ", "") for t in script["tags"][:5])
    lines = [script["description"], ""]
    if config.STYLE == "slideshow":
        lines += ["ছবি: NASA (images.nasa.gov)", ""]
    elif any(s.get("type") == "footage" for s in script.get("scenes") or []):
        lines += ["ফুটেজ: NASA (svs.gsfc.nasa.gov, images.nasa.gov)", ""]
    lines.append("#Shorts " + tags)
    return "\n".join(lines)


def publish(job: dict) -> None:
    script = job["script"]
    if not config.youtube_enabled():
        # you uploaded it yourself; video, thumbnail and text were sent with the video
        job["status"] = st.SENT_FOR_MANUAL_UPLOAD
        tg.send_message(f"👍 ভিডিও #{job['id']} আপলোড হয়েছে বলে লিখে রাখলাম।")
        return

    workdir = config.WORK_DIR / f"job{job['id']}"
    workdir.mkdir(parents=True, exist_ok=True)
    path = tg.download_file(job["video_file_id"], workdir / "upload.mp4")
    title = script["title"]
    description = _description(script)

    tg.send_message(f"⏫ ভিডিও #{job['id']} YouTube-এ আপলোড হচ্ছে…")
    video_id = youtube_upload(path, title, description, script["tags"])
    job["youtube_id"] = video_id
    job["status"] = st.UPLOADED
    tg.send_message(f"✅ আপলোড হয়ে গেছে!\nhttps://youtube.com/shorts/{video_id}")


def youtube_upload(path, title, description, tags) -> str:
    from . import youtube  # imported only when needed

    return youtube.upload(path, title, description, tags)


def status_text(state: dict) -> str:
    names = {
        st.WAITING_VOICE: "🎙️ আপনার voice-এর অপেক্ষায়",
        st.WAITING_APPROVAL: "👀 আপনার অনুমতির অপেক্ষায়",
    }
    open_jobs = [j for j in state["jobs"].values() if j["status"] in names]
    uploaded = sum(1 for j in state["jobs"].values() if j["status"] == st.UPLOADED)
    lines = [f"📊 এ পর্যন্ত বিষয়: {len(state['topics_done'])}, আপলোড: {uploaded}"]
    for j in sorted(open_jobs, key=lambda j: int(j["id"])):
        lines.append(f"#{j['id']} {j['script']['title']}: {names[j['status']]}")
    if not open_jobs:
        lines.append("এখন কোনো কাজ বাকি নেই।")
    lines.append(f"পরের স্ক্রিপ্টের সময়: {', '.join(config.SLOTS)} ({config.TIMEZONE})")
    return "\n".join(lines)
