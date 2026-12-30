"""What the agent does on each run: send scripts on schedule, react to your Telegram messages."""
from __future__ import annotations

import os
import shutil
import threading
import time
import traceback
from contextlib import contextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

from . import animate, config, nasa, reading, seen, state as st, telegram as tg, video, writer

HELP = (
    f"🚀 {config.CHANNELS[config.CHANNEL]['name']}: Shorts এজেন্ট\n\n"
    "/new — এখনই নতুন একটা স্ক্রিপ্ট পাঠাও\n"
    "/status — কোন ভিডিও কোন অবস্থায় আছে\n\n"
    "স্ক্রিপ্ট পেলে ওই মেসেজে reply করে voice message পাঠান, অথবা ভাগে ভাগে: "
    "প্রতিটা ভাগের মেসেজে reply করে সেই ভাগটা।"
)


def _is_mine(chat: dict) -> bool:
    return str(chat.get("id")) == str(config.TELEGRAM_CHAT_ID)


# ---------- deciding whether there is anything to do (cheap, no installs needed) ----------

def _near(a: str, b: str) -> bool:
    """The same slot, also when its starting time was moved by up to two hours since."""
    h, m, h2, m2 = map(int, f"{a}:{b}".split(":"))
    return abs(h * 60 + m - h2 * 60 - m2) < 120


def due_slot(state: dict) -> str | None:
    now = datetime.now(ZoneInfo(config.SLOT_ZONE))
    today = now.strftime("%Y-%m-%d")
    done = state["slots_done"].get(today, [])
    clock = now.strftime("%H:%M")
    passed = [s for s in config.SLOTS if s <= clock < config.SLOT_LATEST[s] and not any(_near(s, d) for d in done)]
    tries = state.get("slot_tries") or {}
    if tries.get("day") == today and time.time() - tries.get("at", 0) < 600:
        return None  # the script could not be written just now: wait a little
    return passed[-1] if passed else None


def has_work(state: dict, thumbs: bool = True) -> bool:
    if due_slot(state) or state.get("held") or makes_video(state):
        return True
    if thumbs and thumbnails_due(state):
        return True
    return bool(tg.get_updates(state["telegram_offset"]))


def makes_video(state: dict) -> bool:
    """A video is waiting to be made (that needs the browser, ffmpeg and so on to be installed)."""
    return (any(j.get("queued_build") for j in state["jobs"].values())
            or any(clone_done(j) for j in st.jobs_with(state, st.CLONING)))


def needs_tools(state: dict) -> bool:
    """Does this run have a video to make? If it is only a click or a script, it starts much sooner
    without installing the browser and the rest."""
    if makes_video(state):
        return True
    for update in [*(state.get("held") or []), *tg.get_updates(state["telegram_offset"])]:
        action = ((update.get("callback_query") or {}).get("data") or "").partition(":")[0]
        msg = update.get("message") or {}
        if action in ("refootage", "voicefor") or any(msg.get(k) for k in ("voice", "audio", "document", "video_note")):
            return True
    return False


# ---------- your clicks while a video is being made ----------

QUICK = ("approve", "autoupload", "manual", "reject")  # buttons that can be answered at any moment


def _handle(state: dict, update: dict) -> None:
    try:
        if "callback_query" in update:
            on_button(state, update["callback_query"])
        elif "message" in update:
            on_message(state, update["message"])
    except Exception:
        traceback.print_exc()
        tg.send_message("⚠️ একটা সমস্যা হয়েছে:\n" + traceback.format_exc()[-1500:])


@contextmanager
def clicks(state: dict):
    """Making a video takes an hour: meanwhile a click on ✅ still uploads at once. Everything else
    you send is kept for when the video is done."""
    stop = threading.Event()

    def listen():
        while not stop.wait(8):
            try:
                updates = tg.get_updates(state["telegram_offset"])
            except Exception as e:
                print(f"  could not read Telegram: {str(e)[:120]}", flush=True)
                continue
            for update in updates:
                state["telegram_offset"] = update["update_id"] + 1
                data = (update.get("callback_query") or {}).get("data") or ""
                if data.partition(":")[0] in QUICK:
                    _handle(state, update)
                else:
                    state.setdefault("held", []).append(update)
                st.save(state)

    thread = threading.Thread(target=listen, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join()  # an upload that has begun is finished first


# ---------- thumbnails YouTube would not take yet ----------

THUMB_TRIES = 6
THUMB_GAP = 2 * 3600  # seconds between tries, once the channel is verified


def _thumbs_waiting(state: dict) -> list:
    now = time.time()
    return [j for j in state["jobs"].values()
            if j.get("thumb_pending") and j.get("youtube_id") and j.get("thumb_file_id")
            and j.get("thumb_tries", 0) < THUMB_TRIES and now - j.get("thumb_tried", 0) > THUMB_GAP]


def thumbnails_due(state: dict) -> bool:
    """A refused thumbnail is worth another try only once the channel's phone number is verified."""
    if not (_thumbs_waiting(state) and config.youtube_enabled()):
        return False
    from . import youtube

    try:
        return youtube.long_uploads() == "allowed"
    except Exception as e:
        print(f"could not ask YouTube about the channel: {str(e)[:200]}", flush=True)
        return False


def retry_thumbnails(state: dict) -> None:
    if not thumbnails_due(state):
        return
    from . import youtube

    for job in _thumbs_waiting(state):
        workdir = config.WORK_DIR / f"job{job['id']}"
        workdir.mkdir(parents=True, exist_ok=True)
        job["thumb_tries"] = job.get("thumb_tries", 0) + 1
        job["thumb_tried"] = int(time.time())
        link = f"https://youtube.com/shorts/{job['youtube_id']}"
        try:
            youtube.set_thumbnail(job["youtube_id"], tg.download_file(job["thumb_file_id"], workdir / "thumb.jpg"))
        except Exception as e:
            traceback.print_exc()
            if job["thumb_tries"] >= THUMB_TRIES:
                tg.send_message(f"⚠️ ভিডিও #{job['id']}-এর থাম্বনেইল বারবার চেষ্টা করেও বসানো যায়নি "
                                f"({youtube.explain(e)}).\n{link}")
        else:
            job.pop("thumb_pending", None)
            tg.send_message(f"🖼️ ভিডিও #{job['id']}-এর থাম্বনেইল বসে গেছে!\n{link}")
        st.save(state)


# ---------- the main run ----------

_defer_builds = False
BUILD_TRIES = 2
SLOT_TRIES = 5


def run(state: dict) -> None:
    global _defer_builds
    # read every new message first and only then make the videos, so a part that is sent again
    # (or a voice that comes right after another) doesn't make the same video twice
    _defer_builds = True
    try:
        while state.get("held"):  # sent while the last video was being made
            _handle(state, state["held"].pop(0))
            st.save(state)
        for update in tg.get_updates(state["telegram_offset"]):
            state["telegram_offset"] = update["update_id"] + 1
            _handle(state, update)
            st.save(state)  # save after every update so nothing is handled twice
        reading.report(state)
        if config.CAN_BUILD:
            check_clones(state)
        st.save(state)
    finally:
        _defer_builds = False
    if config.CAN_BUILD:  # otherwise this run was started quickly, for a click: the next one makes the video
        with clicks(state):
            build_queued(state)
    retry_thumbnails(state)

    slot = due_slot(state)
    if slot:
        today = datetime.now(ZoneInfo(config.SLOT_ZONE)).strftime("%Y-%m-%d")
        # mark every slot up to now as done, so a late run doesn't send a burst of scripts
        state["slots_done"][today] = [s for s in config.SLOTS if s <= slot] + [
            s for s in state["slots_done"].get(today, []) if s > slot
        ]
        if config.VOICE_MODE == "clone" or len(st.jobs_with(state, st.WAITING_VOICE)) < config.MAX_WAITING:
            tries = state.get("slot_tries") or {}
            count = tries.get("count", 0) if (tries.get("day"), tries.get("slot")) == (today, slot) else 0
            if send_new_script(state, quiet=count < SLOT_TRIES - 1):
                state.pop("slot_tries", None)
            elif count < SLOT_TRIES - 1:  # Gemini is busy: the slot stays open, try again in ten minutes
                state["slots_done"][today].remove(slot)
                state["slot_tries"] = {"day": today, "slot": slot, "count": count + 1, "at": int(time.time())}
        st.save(state)


def send_greeting(state: dict, name: str) -> None:
    """Start a greeting video (greetings.py): your voice, then the video for approval as usual."""
    import copy

    from .greetings import GREETINGS

    job = st.new_job(state, copy.deepcopy(GREETINGS[name]))
    msg = tg.send_message(f"🎬 ভিডিও #{job['id']}: {job['script']['title']}\n\n{job['script']['script']}")
    job["script_msg_id"] = msg["message_id"]
    job["parts"], job["part_voices"] = [], {}
    start_clone(job, config.CLONE_VOICE)


def _learned(state: dict) -> str:
    """What the viewers liked so far, for the writer; once a week you get it too."""
    import datetime as dt

    from . import learn

    if not config.youtube_enabled():
        return ""
    today = dt.date.today()
    if today.toordinal() - int(state.get("learned", 0)) >= 7:
        try:
            text = learn.report(state)
            if text:
                tg.send_message(text)
                state["learned"] = today.toordinal()
        except Exception as e:
            print(f"  no weekly look: {type(e).__name__}", flush=True)
    return learn.advice(state)


def send_new_script(state: dict, quiet: bool = False) -> bool:
    """False if no script could be written (quiet: without telling you, it is tried again soon)."""
    try:
        planned, long_ones = _planned(state)
        script = writer.write_script(state["topics_done"], [*long_ones, *_sister_topics()], planned + _learned(state))
    except writer.WriterError as e:
        print(f"Script writing failed: {e}", flush=True)
        if not quiet:
            tg.send_message(f"⚠️ স্ক্রিপ্ট লিখতে পারলাম না: {e}\nএকটু পরে /new লিখে আবার চেষ্টা করুন।")
        return False
    job = st.new_job(state, script)
    words = len(script["script"].split())
    if config.VOICE_MODE == "clone":
        msg = tg.send_message(
            f"🎬 ভিডিও #{job['id']}: {script['title']}\n\n{script['script']}\n\n"
            "🤖 আপনার গলায় ভয়েস আমি নিজেই বানাচ্ছি, তারপর ভিডিও বানিয়ে পাঠাব (২-৩ ঘণ্টা)।\n"
            "🎙️ নিজে পড়তে চাইলে এই মেসেজে reply করে voice পাঠান, সেটাই ব্যবহার হবে।",
            markup=tg.buttons([("🔄 অন্য বিষয়", f"another:{job['id']}"), ("❌ বাদ দিন", f"skip:{job['id']}")]),
        )
        job["script_msg_id"] = msg["message_id"]
        job["parts"], job["part_voices"] = [], {}
        start_clone(job, config.CLONE_VOICE)
        return True
    text = (
        f"🎬 ভিডিও #{job['id']}: {script['title']}\n"
        f"({words} শব্দ, পড়তে প্রায় {_minutes(words / 2.3)})\n\n"
        f"{script['script']}\n\n"
        "🎙️ পুরোটা একবারে পড়তে চাইলে এই মেসেজে reply করে voice message পাঠান।\n"
        "৩ মিনিটের মধ্যে রাখার চেষ্টা করুন (Shorts-এর সীমা)। একটু বেশি হলে আমি নিজেই হালকা দ্রুত করে দেব।"
    )
    parts = split_script(script["script"])
    if len(parts) > 1:
        text += (f"\n\n✂️ অথবা কয়েক ধাপে: নিচে স্ক্রিপ্টটা {_bn(len(parts))} ভাগে আছে। প্রতিটা ভাগের মেসেজে "
                 "reply করে সেই ভাগটা পড়ে পাঠান, যেকোনো ক্রমে। কোনো ভাগ খারাপ হলে ওই ভাগেই আবার reply করুন, "
                 "আগেরটা বদলে যাবে। সব ভাগ পেলে আমি জোড়া দিয়ে ভিডিও বানাব।")
    msg = tg.send_message(
        text,
        markup=tg.buttons(
            [("🔄 অন্য বিষয়", f"another:{job['id']}"), ("❌ বাদ দিন", f"skip:{job['id']}")]
        ),
    )
    job["script_msg_id"] = msg["message_id"]
    send_parts(job, parts)
    return True


def _bn(n) -> str:
    return str(n).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


def split_script(script: str, part_words: int = 95) -> list:
    """The script cut at sentence ends into parts of about 40 seconds each."""
    import re

    sentences = [x.strip() for x in re.split(r"(?<=[।?!.])\s+", script.strip()) if x.strip()]
    words = len(script.split())
    n = max(1, round(words / part_words))
    if n == 1:
        return [script.strip()]
    target = words / n
    parts, cur, count = [], [], 0
    for sent in sentences:
        w = len(sent.split())
        # close the part when adding this sentence would overshoot more than stopping short
        if cur and len(parts) < n - 1 and abs(count + w - target) > abs(count - target):
            parts.append(" ".join(cur))
            cur, count = [], 0
        cur.append(sent)
        count += w
    if cur:
        parts.append(" ".join(cur))
    return parts


def send_parts(job: dict, parts: list) -> None:
    job["parts"] = []
    job["part_voices"] = {}
    if len(parts) < 2:
        return
    for i, text in enumerate(parts):
        m = tg.send_message(f"🎙️ ভিডিও #{job['id']} · ভাগ {_bn(i + 1)}/{_bn(len(parts))}\n\n{text}\n\n"
                            "↩️ এই মেসেজে reply করে শুধু এই ভাগটা পড়ে পাঠান।")
        job["parts"].append({"text": text, "msg_id": m["message_id"]})


def on_message(state: dict, msg: dict) -> None:
    if not _is_mine(msg.get("chat", {})):
        return  # ignore strangers
    voice = msg.get("voice") or msg.get("audio")
    document = msg.get("document") or {}
    if (voice or (document.get("mime_type") or "").startswith("audio/")) and reading.take(state, msg):
        return
    if voice:
        on_voice(state, msg, voice)
        return
    text = (msg.get("text") or "").strip().lower()
    if text.startswith("/new"):
        send_new_script(state)
    elif text.startswith("/voice"):
        reading.start(state)
    elif text.startswith("/status"):
        tg.send_message(status_text(state))
    elif text.startswith(("/start", "/help")):
        tg.send_message(HELP)


def _job_for_voice(state: dict, msg: dict):
    waiting = st.jobs_with(state, st.WAITING_VOICE)
    reply_id = (msg.get("reply_to_message") or {}).get("message_id")
    if reply_id:
        for job in state["jobs"].values():
            if job["script_msg_id"] == reply_id and job["status"] in (st.WAITING_VOICE, st.CLONING):
                return job
            # a reply to a finished video (or its script) that isn't approved yet: make it again
            if (reply_id in (job["script_msg_id"], job.get("video_msg_id"))
                    and job["status"] == st.WAITING_APPROVAL):
                return job
    if len(waiting) == 1:
        return waiting[0]
    return None


def _part_for(state: dict, msg: dict, voice: dict):
    """(job, part index) if this voice is one part of a script read in parts, else None."""
    reply_id = (msg.get("reply_to_message") or {}).get("message_id")
    open_jobs = [j for j in state["jobs"].values()
                 if j["status"] in (st.WAITING_VOICE, st.WAITING_APPROVAL) and j.get("parts")]
    if reply_id:
        for job in open_jobs:
            for i, part in enumerate(job["parts"]):
                if part["msg_id"] == reply_id:
                    return job, i
        return None
    # not a reply: if exactly one script is being read in parts, it is its next missing part
    started = [j for j in open_jobs if j["status"] == st.WAITING_VOICE and j.get("part_voices")]
    if len(started) == 1:
        job = started[0]
        missing = [i for i in range(len(job["parts"])) if str(i) not in job["part_voices"]]
        if missing:
            return job, missing[0]
    # a short voice for the only waiting script, when that script has parts: its first missing part
    waiting = st.jobs_with(state, st.WAITING_VOICE)
    if len(waiting) == 1 and waiting[0].get("parts"):
        job = waiting[0]
        expected = len(job["script"]["script"].split()) / 2.3
        if voice.get("duration", expected) < expected * 0.6:
            missing = [i for i in range(len(job["parts"])) if str(i) not in job["part_voices"]]
            if missing:
                return job, missing[0]
    return None


def on_part(job: dict, index: int, file_id: str, msg_id: int) -> None:
    n = len(job["parts"])
    replaced = str(index) in job["part_voices"]
    job["part_voices"][str(index)] = file_id
    missing = [i for i in range(n) if str(i) not in job["part_voices"]]
    if missing:
        left = ", ".join(_bn(i + 1) for i in missing)
        tg.send_message(f"✅ ভিডিও #{job['id']}: ভাগ {_bn(index + 1)}/{_bn(n)} "
                        f"{'বদলে নিলাম' if replaced else 'পেয়েছি'}। বাকি ভাগ: {left}",
                        reply_to=msg_id)
        return
    if replaced:
        tg.send_message(f"✅ ভিডিও #{job['id']}: ভাগ {_bn(index + 1)}/{_bn(n)} বদলে নিলাম, "
                        "নতুন ভাগ দিয়ে ভিডিওটা আবার বানাচ্ছি।", reply_to=msg_id)
    else:
        tg.send_message(f"✅ ভিডিও #{job['id']}: সব {_bn(n)} ভাগ পেয়েছি, জোড়া দিচ্ছি।", reply_to=msg_id)
    build_video(job, [job["part_voices"][str(i)] for i in range(n)], msg_id)


def on_voice(state: dict, msg: dict, voice: dict) -> None:
    part = _part_for(state, msg, voice)
    if part:
        on_part(part[0], part[1], voice["file_id"], msg["message_id"])
        return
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
            state["pending_voices"] = [{"file_id": voice["file_id"], "msg_id": msg["message_id"],
                                        "duration": voice.get("duration")}]
            tg.send_message(
                "🤔 এখন কোনো স্ক্রিপ্ট voice-এর অপেক্ষায় নেই। এই voice দিয়ে কোন ভিডিওটা আবার বানাব?",
                markup=tg.buttons(*[
                    [(f"🔁 #{j['id']}: {j['script']['title'][:40]}", f"voicefor:{j['id']}")]
                    for j in remakes[-6:]
                ]),
                reply_to=msg["message_id"],
            )
            return
        # not a reply and several scripts are waiting: keep the voice (and any sent just before it)
        # and ask which script they are for
        pending = state.get("pending_voices") or []
        pending.append({"file_id": voice["file_id"], "msg_id": msg["message_id"],
                        "duration": voice.get("duration")})
        state["pending_voices"] = pending
        state.pop("pending_voice", None)
        if len(pending) > 1:
            return  # already asked; the answer covers all of them
        tg.send_message(
            "🤔 এই voice message কোন স্ক্রিপ্টের? নিচে বেছে দিন (কয়েক ভাগে পাঠালে সব ভাগ পাঠিয়ে তারপর বাছুন):",
            markup=tg.buttons(*[
                [(f"#{j['id']}: {j['script']['title'][:40]}", f"voicefor:{j['id']}")]
                for j in waiting[-6:]
            ]),
            reply_to=msg["message_id"],
        )
        return
    build_video(job, voice["file_id"], msg["message_id"])


def join_parts(files: list, dest):
    """Several recordings into one, each brought to the same loudness first."""
    wavs = []
    for i, f in enumerate(files):
        w = dest.with_name(f"part{i}.wav")
        video.run(["ffmpeg", "-y", "-i", str(f), "-af", "loudnorm=I=-18:TP=-2:LRA=11",
                   "-ar", "48000", "-ac", "1", str(w)])
        wavs.append(w)
    gap = dest.with_name("gap.wav")
    video.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono", "-t", "0.5", str(gap)])
    listing = dest.with_name("parts.txt")
    seq = []
    for w in wavs:
        seq += [w, gap]
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in seq[:-1]))
    video.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "pcm_s16le", str(dest)])
    print(f"  joined {len(files)} recorded parts", flush=True)
    return dest


def download_voice(voice, workdir):
    """voice: one Telegram file id, or a list of them (the parts, in order)."""
    if isinstance(voice, str):
        return tg.download_file(voice, workdir / "voice_in.ogg")
    files = [tg.download_file(fid, workdir / f"voice_part{i}.ogg") for i, fid in enumerate(voice)]
    return join_parts(files, workdir / "voice_in.wav")


CLONE_TRIES = 8  # about 25 minutes apart: long enough for the free readings to come back at 14:00
CLONE_WAIT_MINUTES = 200  # after this the voice run is counted as lost


def start_clone(job: dict, voice: str, quiet: bool = False) -> None:
    """Have the voice clone workflow read this job's script in your voice (it takes about an hour)."""
    from . import github

    try:
        github.dispatch(job["id"], voice, job["script"]["script"])
    except Exception as e:
        print(f"could not start the voice clone: {e}", flush=True)
        job["status"] = st.WAITING_VOICE
        tg.send_message(f"⚠️ ভিডিও #{job['id']}: আপনার গলায় ভয়েস বানানো শুরু করতে পারলাম না ({str(e)[:150]})।",
                        markup=tg.buttons([("🔁 আবার চেষ্টা", f"clone:{job['id']}")]))
        return
    job["clone"] = {"voice": voice, "requested": st.now_iso()}
    job["status"] = st.CLONING
    if quiet:  # another try on its own: you were told when it began
        return
    tg.send_message(f"🤖 ভিডিও #{job['id']}: {voice} কণ্ঠের পড়ার ধরনে আপনার গলায় ভয়েস বানানো শুরু হলো "
                    "(১-২ ঘণ্টা)। তৈরি হলে ভিডিও বানিয়ে পাঠাব।")


def _clone_run(job: dict):
    from . import github

    try:
        return github.find_run(job["id"], job["clone"]["requested"])
    except Exception as e:
        print(f"could not check the voice clone of #{job['id']}: {e}", flush=True)
        return None


def _minutes_since(iso: str) -> float:
    return (datetime.now(ZoneInfo("UTC")) - datetime.fromisoformat(iso)).total_seconds() / 60


def clone_done(job: dict) -> bool:
    """True when this job's voice run has finished (or is lost), so a run has work to do."""
    if not job.get("clone") or _minutes_since(job["clone"]["requested"]) < 20:
        return False
    run = _clone_run(job)
    if run is None:
        return _minutes_since(job["clone"]["requested"]) > 30
    return run.get("status") == "completed" or _minutes_since(job["clone"]["requested"]) > CLONE_WAIT_MINUTES


def check_clones(state: dict) -> None:
    from . import github

    for job in st.jobs_with(state, st.CLONING):
        if not clone_done(job):
            continue
        run = _clone_run(job)
        info = None
        if run and run.get("conclusion") == "success":
            try:
                info = github.artifact_json(run["id"], f"voice-{config.CHANNEL}-{job['id']}")
            except Exception as e:
                print(f"could not read the voice of #{job['id']}: {e}", flush=True)
        if info and info.get("file_id"):
            job["clone"]["file_id"] = info["file_id"]
            job["voice_cloned"] = True
            job["status"] = st.WAITING_VOICE  # until the video is made
            build_video(job, info["file_id"], info.get("message_id"))
            continue
        if run and run.get("status") == "completed" and run.get("conclusion") == "failure":
            try:
                if github.run_again(run):
                    continue
            except Exception as e:
                print(f"could not repeat the failed part: {str(e)[:150]}", flush=True)
        tries = int(job["clone"].get("tries", 0))
        if tries < CLONE_TRIES:  # more tries on its own: the free voice may be used up for a while
            voice = job["clone"]["voice"]
            start_clone(job, voice, quiet=True)
            job["clone"]["tries"] = tries + 1
            continue
        job["status"] = st.WAITING_VOICE
        tg.send_message(
            f"⚠️ ভিডিও #{job['id']}: আপনার গলায় ভয়েস বানাতে পারলাম না। আবার চেষ্টা করব, নাকি নিজে রেকর্ড করবেন?",
            markup=tg.buttons([("🔁 আবার চেষ্টা", f"clone:{job['id']}"),
                               ("🎙️ নিজে রেকর্ড করব", f"rerecord:{job['id']}")]),
        )


def build_video(job: dict, voice_file_id, reply_to: int | None) -> None:
    """Make the video now, or (while a run is still reading messages) once they are all read."""
    if _defer_builds:
        job["queued_build"] = {"voice": voice_file_id, "reply_to": reply_to, "tries": 0}
        return
    _build_now(job, voice_file_id, reply_to)


def _tell(text: str) -> None:
    try:
        tg.send_message(text)
    except Exception as e:  # Telegram itself may be what is failing
        print(f"could not send a message: {str(e)[:200]}", flush=True)


def build_queued(state: dict) -> None:
    """Make every video whose voice came in. A queued build stays saved until it is done, so a run
    that is cut off (time limit) tries again next time, at most BUILD_TRIES times."""
    for job in list(state["jobs"].values()):
        queued = job.get("queued_build")
        if not queued:
            continue
        if queued.get("tries", 0) >= BUILD_TRIES:
            job.pop("queued_build")
            tg.send_message(f"⚠️ ভিডিও #{job['id']} {_bn(BUILD_TRIES)} বার চেষ্টা করেও বানাতে পারিনি। "
                            "voice আবার পাঠিয়ে দেখুন।")
            st.save(state)
            continue
        queued["tries"] = queued.get("tries", 0) + 1
        st.save(state)
        try:
            _build_now(job, queued["voice"], queued.get("reply_to"))
        except Exception:
            traceback.print_exc()
            error = traceback.format_exc()[-1500:]
            if queued["tries"] < BUILD_TRIES:  # stays queued: the next run makes it again
                st.save(state)
                _tell(f"⚠️ ভিডিও #{job['id']} বানাতে সমস্যা হয়েছে। আমি নিজেই আর একবার চেষ্টা করছি, আপনাকে কিছু করতে হবে না।")
                continue
            _tell(f"⚠️ ভিডিও #{job['id']} {_bn(BUILD_TRIES)} বার চেষ্টা করেও বানাতে পারিনি:\n" + error)
        job.pop("queued_build", None)
        st.save(state)


def _build_now(job: dict, voice_file_id, reply_to: int | None) -> None:
    tg.send_message(f"⏳ ভিডিও #{job['id']} বানানো শুরু করলাম, কয়েক মিনিট লাগবে…",
                    reply_to=reply_to)
    workdir = config.WORK_DIR / f"job{job['id']}"
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True)
    if isinstance(voice_file_id, str):
        if voice_file_id != job.get("voice_file_id"):
            job["voice_cloned"] = voice_file_id == job.get("clone", {}).get("file_id")
        job["voice_file_id"] = voice_file_id
        job.pop("voice_parts", None)
    else:
        job["voice_parts"] = list(voice_file_id)
        job.pop("voice_file_id", None)
        job["voice_cloned"] = False
    voice_file = download_voice(voice_file_id, workdir)
    script = job["script"]
    if config.STYLE == "slideshow":
        images = nasa.fetch_images(script["image_queries"], config.IMAGES_PER_VIDEO, workdir / "images")
        out = video.build(voice_file, images, script["script"], script["title"], workdir)
    else:
        try:
            out = build_animated(script, voice_file, workdir, variant=int(job["id"]) + 1000 * int(job.get("look", 0)),
                                 cloned=bool(job.get("voice_cloned")))
        except TooLong as e:  # never send a video YouTube would not take as a Short
            print(f"  #{job['id']}: {e}; having it read again", flush=True)
            tg.send_message(f"⏳ ভিডিও #{job['id']}: ভয়েসটা ধীরে পড়া হয়েছে, ভিডিও ৩ মিনিটের বেশি হয়ে যেত। "
                            "তাই ভয়েসটা নতুন করে বানাচ্ছি, ১-২ ঘণ্টা লাগবে।")
            start_clone(job, job.get("clone", {}).get("voice") or config.CLONE_VOICE, quiet=True)
            return
    if job.get("youtube_id"):  # you approved the earlier version while this one was being made
        tg.send_message(f"ℹ️ ভিডিও #{job['id']}-এর আগের সংস্করণটা আপলোড হয়ে গেছে, তাই নতুনটা আর পাঠালাম না।")
        return
    checked, report = _look_over(out, script, workdir)
    if config.youtube_enabled():
        caption = f"🎬 ভিডিও #{job['id']}: {script['title']}\n\n{checked}\n\nআপলোড করব?"
        approve = "✅ আপলোড"
    else:
        caption = (f"🎬 ভিডিও #{job['id']}: {script['title']}\n\n"
                   f"{checked}\n\nনিচে থাম্বনেইল আর টাইটেল-বর্ণনা আছে। YouTube-এ আপলোড করে ✅ চাপুন।")
        approve = "✅ আপলোড করেছি"
    sent = tg.send_video(
        out,
        caption=caption,
        markup=tg.buttons(
            [(approve, f"approve:{job['id']}")],
            [("🎭 অন্য কণ্ঠে", f"voices:{job['id']}"), ("🎬 নতুন ফুটেজে", f"refootage:{job['id']}")],
            [("🎙️ নিজে রেকর্ড করব", f"rerecord:{job['id']}"), ("❌ বাতিল", f"reject:{job['id']}")],
        ),
    )
    seen.save(job["id"])
    credits = workdir / "credits.json"
    if credits.exists():
        import json as _json

        script["credits"] = _json.loads(credits.read_text())
    try:
        import json as _json

        rows = _json.loads((workdir / "shots.json").read_text(encoding="utf-8"))["rows"]
        script["ai"] = sum(r["real"].startswith("made by AI") for r in rows)
        script["photo_sites"] = [n for n, mark in (("Flickr", "flickr"), ("iNaturalist", "inaturalist")) if any(mark in r["source"] for r in rows)]
    except (OSError, KeyError, ValueError):
        script["ai"] = 0
    if config.youtube_enabled():
        deliver = config.WORK_DIR / "deliver" / f"job{job['id']}.mp4"
        deliver.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(out, deliver)
        job["video_run"] = os.environ.get("GITHUB_RUN_ID", "")
    job["video_msg_id"] = sent["message_id"]
    job["video_file_id"] = sent["video"]["file_id"]
    job["status"] = st.WAITING_APPROVAL
    # the button of a video sent before automatic uploads means "I uploaded it myself"
    job["auto_upload"] = config.youtube_enabled()
    send_thumbnail(job, workdir / "thumbnail.jpg")
    send_upload_text(job)  # always: you may want to post the video somewhere else yourself
    if report:
        try:
            tg.send_message(report.replace("{id}", str(job["id"])), markup=_choices(job))
        except Exception as e:  # never block the video for it
            print(f"Could not send the report: {e}", flush=True)
    if config.VOICE_COMPARE and not job.get("voice_cloned"):
        send_voice_comparison(workdir, sent["message_id"])


def _look_over(film, script: dict, workdir) -> tuple:
    """The check of the finished film: (lines for its message, the report without its number); ("", "") if it could not be made."""
    import json as _json

    from . import checks

    try:
        plan = _json.loads((workdir / "shots.json").read_text(encoding="utf-8"))
        rows, stills = plan["rows"], []
        for n, r in enumerate(rows):
            stills.append(workdir / f"end{n:02d}.jpg")
            video.run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-ss", f"{checks.look_at(r):.2f}", "-i", str(film), "-frames:v", "1",
                       "-vf", "scale=360:-2", str(stills[-1])])
        found = checks.review(stills, rows, script.get("title") or "", workdir)
        problems = checks.left_over(rows, found, checks.broken_picture(film), checks.sound_problem(film))
        return (checks.summary(rows, problems, len(plan["mended"]), script.get("sources") or []),
                checks.report("{id}", script, rows, problems, plan["mended"]))
    except Exception as e:  # never keeps a finished video from you
        print(f"  no check of the finished video: {str(e)[:200]}", flush=True)
        return "", ""


def _choices(job: dict):
    """Buttons for another title or the second thumbnail."""
    titles = job["script"].get("titles") or []
    rows = [[(f"শিরোনাম {_bn(n + 1)} নাও", f"title:{job['id']}:{n}") for n, t in enumerate(titles) if t != job["script"]["title"]]]
    if job.get("thumb2_file_id"):
        rows.append([("🖼️ অন্য থাম্বনেইলটা নাও", f"thumb2:{job['id']}")])
    rows = [x for x in rows if x]
    return tg.buttons(*rows) if rows else None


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
    text = _description(script)
    if len(text) > 3400:  # many credits: the description gets messages of its own
        tg.send_message(f"📋 ভিডিও #{job['id']}: ট্যাপ করলেই কপি হবে\n\n<b>টাইটেল:</b>\n"
                        f"<code>{escape(script['title'])}</code>", html=True)
        tg.send_message(f"<code>{escape(text[:3800])}</code>", html=True)
        return
    tg.send_message(
        f"📋 ভিডিও #{job['id']}: ট্যাপ করলেই কপি হবে\n\n"
        f"<b>টাইটেল:</b>\n<code>{escape(script['title'])}</code>\n\n"
        f"<b>বর্ণনা:</b>\n<code>{escape(text)}</code>",
        html=True,
    )


def send_thumbnail(job: dict, path) -> None:
    if not path.exists():
        return
    try:
        caption = (f"🖼️ ভিডিও #{job['id']}-এর থাম্বনেইল। আপলোডের সময় এজেন্ট নিজেই এটা বসাবে।"
                   if config.youtube_enabled() else THUMB_CAPTION.format(id=job["id"]))
        doc = tg.send_document(path, caption=caption, mime="image/jpeg")
        job["thumb_file_id"] = doc["document"]["file_id"]
        job.pop("thumb2_file_id", None)
        second = path.with_name("thumbnail2.jpg")
        if second.exists():
            doc = tg.send_document(second, caption=f"🖼️ ভিডিও #{job['id']}: দ্বিতীয় থাম্বনেইল। এটা চাইলে রিপোর্টের নিচের বাটনে চাপুন।", mime="image/jpeg")
            job["thumb2_file_id"] = doc["document"]["file_id"]
    except Exception as e:  # never block the video for it
        print(f"Could not send the thumbnail: {e}", flush=True)


def send_voice_comparison(workdir, reply_to: int) -> None:
    """The raw recording and the cleaned voice, to hear the difference."""
    try:
        from . import voice

        raw = workdir / "voice_in.ogg" if (workdir / "voice_in.ogg").exists() else workdir / "voice_in.wav"
        before = voice.for_telegram(raw, workdir / "before.m4a")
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
            board = writer.storyboard(script, _recent_pictures(script))
            script.update({k: board[k] for k in ("scenes", "thumbnail", "thumbnail2", "mood", "setting") if k in board})
        except writer.WriterError as e:
            print(f"Storyboard failed, using a simple one: {e}", flush=True)
            return writer.simple_storyboard(script)
    return script["scenes"]


SHORTS_LIMIT = 179.0  # YouTube Shorts can be at most 3 minutes


class TooLong(RuntimeError):
    """The voice cannot be made to fit a Short."""


def _fit_shorts(voice, strict: bool = False):
    """If the voice and end card would pass 3 minutes, speed the voice up a little (up to 12%).
    strict: a voice that is longer than that is refused (the agent can have it read again)."""
    room = SHORTS_LIMIT - animate.END_CARD
    length = video.duration(voice)
    if length <= room:
        return voice
    tempo = length / room
    if tempo > 1.12:
        if strict:
            raise TooLong(f"the voice is {length:.0f} s")
        print(f"  voice is {length:.0f} s: too long to fit 3 minutes even sped up; it stays long", flush=True)
        tempo = 1.12
    faster = voice.with_name("voice_fast.wav")
    video.run(["ffmpeg", "-y", "-i", str(voice), "-af", f"atempo={tempo:.4f}", str(faster)])
    faster.replace(voice)
    print(f"  voice was {length:.1f} s: sped up {tempo:.3f}x to fit a Short", flush=True)
    return voice


def _planned(state: dict) -> tuple:
    """(the Shorts topics you approved that are not made yet, as a request to the writer; the topics of the long videos)"""
    if config.TOPIC != "earth":
        return "", []
    from . import longform

    plan, both = longform.here(config.CHANNEL), []
    for channel in longform.CHANNELS:
        both += longform.here(channel)["topics_done"]
    left = [t for t in plan["shorts"] if not writer.same_topic(t, state["topics_done"])]
    return (f'The owner of the channel has approved these topics; take the first one that is not among those already made: {"; ".join(left[:5])}.\n' if left else ""), both


def _sister_topics() -> list:
    """The latest topics of the channel about the same subject in the other language."""
    import json as _json

    for name, c in config.CHANNELS.items():
        if name != config.CHANNEL and c["topic"] == config.TOPIC:
            path = config.DATA_DIR / ("state.json" if name == "orbit_bn" else f"state_{name}.json")
            try:
                return _json.loads(path.read_text(encoding="utf-8")).get("topics_done", [])[-15:]
            except (OSError, ValueError):
                return []
    return []


def _recent_pictures(script: dict) -> dict:
    """What this channel's last videos showed, so that the next one looks different."""
    jobs = [j["script"] for j in sorted(st.load()["jobs"].values(), key=lambda j: int(j["id"]))
            if j["script"].get("scenes") and j["script"].get("topic") != script.get("topic")]
    queries = [s["query"] for x in jobs[-10:] for s in x["scenes"] if s.get("type") == "footage" and s.get("query")]
    shots = {}
    for x in jobs[-3:]:
        for s in x["scenes"]:
            if s.get("type") == "shot":
                name = " ".join(filter(None, (s.get("shot"), s.get("body"))))
                shots[name] = shots.get(name, 0) + 1

    shows = {}
    for x in jobs[-4:]:
        for s in x["scenes"]:
            if s.get("type") == "explain" and s.get("show"):
                shows[s["show"]] = shows.get(s["show"], 0) + 1

    def first(s):
        return s.get("query") or " ".join(filter(None, (s.get("shot") or s.get("show") or s["type"], s.get("body"))))

    return {"queries": list(dict.fromkeys(queries))[-120:], "shots": sorted(shots, key=lambda k: -shots[k])[:8],
            "shows": sorted((k for k, n in shows.items() if n > 2), key=lambda k: -shows[k])[:5],
            "first": list(dict.fromkeys(first(x["scenes"][0]) for x in jobs[-4:])),
            "thumbs": [x["thumbnail"]["body"] for x in jobs[-5:] if (x.get("thumbnail") or {}).get("body")] if config.TOPIC == "space" else []}


def _recent_music() -> list:
    """Titles of the music in this channel's latest videos."""
    jobs = sorted(st.load()["jobs"].values(), key=lambda j: int(j["id"]))[-6:]
    return [j["script"]["music"] for j in jobs if j["script"].get("music")]


def build_animated(script: dict, voice_file, workdir, variant: int = 0, cloned: bool = False):
    seen.load(str(variant % 1000), again=variant >= 1000)
    if cloned:  # already studio-clean: only level it
        audio = workdir / "voice.wav"
        video.run(["ffmpeg", "-y", "-i", str(voice_file), "-af", "loudnorm=I=-16:TP=-1.5:LRA=9",
                   "-ar", "48000", "-ac", "1", str(audio)])
    else:
        audio = video.clean_voice(voice_file, workdir / "voice.wav")
    audio = _fit_shorts(audio, strict=cloned and not script.get("fixed"))
    if script.get("fixed"):  # a greeting: its music and ending may have changed since it was started
        from .greetings import GREETINGS

        for g in GREETINGS.values():
            if g["topic"] == script.get("topic"):
                script.update({k: g[k] for k in ("tune", "end_card", "description") if k in g})
    end_card = float(script.get("end_card") or animate.END_CARD)
    audio = animate.pad(audio, workdir / "voice_padded.wav", end_card)  # room for the end card
    if script.get("tune"):
        from . import tunes

        bed = tunes.make(script["tune"], video.duration(audio), workdir / "music.wav")
        audio = tunes.mix(audio, bed, workdir / "mixed.wav")
    elif config.MUSIC:
        from . import music

        scenes_for(script)  # the storyboard says what mood the story has
        bed, length = workdir / "music.wav", video.duration(audio)
        title = music.track(script.get("mood") or "wonder", variant % 1000 + variant // 1000, length, bed, avoid=_recent_music())
        if title:
            script["music"] = title
        else:
            script.pop("music", None)
            bed = music.make(length, bed)
        audio = music.mix(audio, bed, workdir / "mixed.wav", config.MUSIC_DB)
    scenes = scenes_for(script)
    plan = {"script": script["script"], "scenes": scenes, "title": script.get("title"), "variant": variant,
            "thumbnail": writer.thumbnail_from(script, scenes), "thumbnail2": script.get("thumbnail2"), "end_note": script.get("end_note"),
            "setting": script.get("setting"), "image_queries": script.get("image_queries")}
    out = animate.build(audio, plan, workdir, end_card=end_card, voice=workdir / "voice.wav")
    # a page of stills, kept with the run, to check the video without watching it
    sheet = config.WORK_DIR / "sheet" / f"{config.CHANNEL}.jpg"
    try:
        sheet.parent.mkdir(parents=True, exist_ok=True)
        step = video.duration(out) / 40
        video.run(["ffmpeg", "-y", "-i", str(out), "-vf",
                   f"fps=1/{step:.3f},scale=240:-2,tile=10x4", "-frames:v", "1", str(sheet)])
        if (workdir / "thumbnail.jpg").exists():
            shutil.copy(workdir / "thumbnail.jpg", sheet.with_name(f"{config.CHANNEL}_thumbnail.jpg"))
    except Exception as e:  # only a check sheet
        print(f"no check sheet: {e}", flush=True)
    return out


def on_button(state: dict, cb: dict) -> None:
    msg = cb.get("message") or {}
    if not _is_mine(msg.get("chat", {})):
        return
    action, _, rest = (cb.get("data") or "").partition(":")
    job_id, _, arg = rest.partition(":")
    if action == "vtrain":  # teach the English voice from the readings so far
        tg.remove_buttons(msg.get("message_id"))
        tg.answer_callback(cb["id"], "ঠিক আছে")
        reading.train(state)
        return
    if action == "vmodel":  # which voice changer to use from now on
        tg.remove_buttons(msg.get("message_id"))
        tg.answer_callback(cb["id"], "ঠিক আছে")
        state.setdefault("settings", {})["voice_model"] = "ft" if job_id == "ft" else "base"
        tg.send_message("✅ এখন থেকে " + ("নতুন (আপনার গলায় শেখানো) পদ্ধতিতে" if job_id == "ft" else "আগের পদ্ধতিতে")
                        + " ভয়েস বানাব।")
        return
    if action == "long":  # the long videos of the Terra channels have a plan of their own
        from . import longform

        tg.remove_buttons(msg.get("message_id"))
        tg.answer_callback(cb["id"], "ঠিক আছে")
        try:
            longform.on_button(job_id, arg)
        except Exception as e:
            print(f"long video button: {type(e).__name__} {str(e)[:200]}", flush=True)
            tg.send_message("⚠️ কাজটা এখন করতে পারলাম না, একটু পরে আবার চেষ্টা করুন।", markup=tg.buttons([("🔁 আবার চেষ্টা", cb["data"])]))
        return
    job = state["jobs"].get(job_id)
    tg.remove_buttons(msg.get("message_id"))
    if job is None:
        tg.answer_callback(cb["id"], "এই ভিডিওটা আর নেই")
        return
    tg.answer_callback(cb["id"], "ঠিক আছে")

    if action == "voicefor" and job["status"] in (st.WAITING_VOICE, st.WAITING_APPROVAL):
        pending = state.pop("pending_voices", None) or (
            [state["pending_voice"]] if state.get("pending_voice") else [])
        state.pop("pending_voice", None)
        if len(pending) > 1 and job.get("parts"):  # several voices: the parts, in the order sent
            for p in pending:
                missing = [i for i in range(len(job["parts"])) if str(i) not in job["part_voices"]]
                if missing:
                    job["part_voices"][str(missing[0])] = p["file_id"]
            got = len(job["part_voices"])
            if got >= len(job["parts"]):
                build_video(job, [job["part_voices"][str(i)] for i in range(len(job["parts"]))],
                            pending[-1]["msg_id"])
            else:
                tg.send_message(f"✅ ভিডিও #{job_id}: {_bn(got)}/{_bn(len(job['parts']))} ভাগ পেয়েছি, "
                                "বাকিগুলো পাঠান।")
        elif pending:
            build_video(job, pending[-1]["file_id"], pending[-1]["msg_id"])
        else:
            tg.send_message("🤔 voice message-টা আর খুঁজে পাচ্ছি না। স্ক্রিপ্টের মেসেজে reply করে আবার পাঠান।")
    elif action in ("skip", "another") and job["status"] in (st.WAITING_VOICE, st.CLONING):
        job["status"] = st.REJECTED
        tg.send_message(f"🗑️ ভিডিও #{job_id} বাদ দিলাম।")
        if action == "another":
            send_new_script(state)
    elif action in ("title", "thumb2") and job["status"] != st.WAITING_APPROVAL:
        tg.send_message(f"ℹ️ ভিডিও #{job_id} এখন আর অনুমোদনের অপেক্ষায় নেই, তাই বদলালাম না।")
    elif action == "title":
        titles = job["script"].get("titles") or []
        if arg.isdigit() and int(arg) < len(titles):
            job["script"]["title"] = titles[int(arg)]
            tg.send_message(f"✅ ভিডিও #{job_id}-এর শিরোনাম এখন: {titles[int(arg)]}\n\nআপলোড করতে ভিডিওর নিচের ✅ চাপুন।", markup=_choices(job))
    elif action == "thumb2" and job.get("thumb2_file_id"):
        job["thumb_file_id"], job["thumb2_file_id"] = job["thumb2_file_id"], job["thumb_file_id"]
        tg.send_message(f"✅ ভিডিও #{job_id}: অন্য থাম্বনেইলটা বসবে।\n\nআপলোড করতে ভিডিওর নিচের ✅ চাপুন।", markup=_choices(job))
    elif action == "reject" and job["status"] == st.WAITING_APPROVAL:
        job["status"] = st.REJECTED
        tg.send_message(f"🗑️ ভিডিও #{job_id} বাতিল করলাম, আপলোড হবে না।")
    elif action == "rerecord" and job["status"] in (st.WAITING_APPROVAL, st.WAITING_VOICE, st.CLONING):
        job["status"] = st.WAITING_VOICE
        again = tg.send_message(
            f"🎙️ ভিডিও #{job_id}: এই মেসেজে reply করে নতুন voice message পাঠান।\n\n"
            + job["script"]["script"],
        )
        job["script_msg_id"] = again["message_id"]
        if job.get("parts"):
            tg.send_message("✂️ শুধু কোনো একটা ভাগ বদলাতে চাইলে আগের ভাগের মেসেজেই reply করে নতুন করে পাঠান; "
                            "বাকি ভাগগুলো যেমন আছে থাকবে।")
        else:
            send_parts(job, split_script(job["script"]["script"]))
    elif action == "approve" and job["status"] == st.WAITING_APPROVAL:
        publish(job)
    elif action == "manual" and job["status"] == st.WAITING_APPROVAL:
        _uploaded_by_hand(job)
    elif action == "autoupload" and not job.get("youtube_id") and config.youtube_enabled() \
            and job["status"] in (st.WAITING_APPROVAL, st.SENT_FOR_MANUAL_UPLOAD):
        job["auto_upload"] = True
        publish(job)
    elif action == "voices" and job["status"] == st.WAITING_APPROVAL:
        tg.send_message(
            f"🎭 ভিডিও #{job_id}: কোন কণ্ঠের পড়ার ধরনে (আপনার গলায়) আবার বানাব?",
            markup=tg.buttons(*[[(f"{name} ({mood})", f"clonevoice:{job_id}:{name}")]
                                for name, mood in config.CLONE_VOICES]),
        )
    elif action == "clonevoice" and job["status"] in (st.WAITING_APPROVAL, st.WAITING_VOICE):
        start_clone(job, arg or config.CLONE_VOICE)
    elif action == "refootage" and job["status"] == st.WAITING_APPROVAL:
        voice = job.get("voice_file_id") or job.get("voice_parts")
        if not voice:
            tg.send_message("🤔 এই ভিডিওর ভয়েস খুঁজে পাচ্ছি না।")
            return
        job["look"] = int(job.get("look", 0)) + 1  # a new storyboard and other footage
        if not job["script"].get("fixed"):
            job["script"].pop("scenes", None)
            for k in ("thumbnail", "thumbnail2", "mood", "setting"):
                job["script"].pop(k, None)
        tg.send_message(f"🎬 ভিডিও #{job_id}: একই ভয়েসে নতুন দৃশ্য আর অন্য ফুটেজ দিয়ে আবার বানাচ্ছি।")
        build_video(job, voice, msg.get("message_id"))
    elif action == "clone" and job["status"] in (st.WAITING_VOICE, st.WAITING_APPROVAL, st.CLONING):
        start_clone(job, job.get("clone", {}).get("voice") or config.CLONE_VOICE)


def _description(script: dict) -> str:
    tags = " ".join("#" + t.replace(" ", "") for t in script["tags"][:5])
    lines = [script["description"], ""]
    if config.STYLE == "slideshow":
        lines += ["ছবি: NASA (images.nasa.gov)" if config.LANG == "bn" else "Images: NASA (images.nasa.gov)", ""]
    elif any(s.get("type") == "footage" for s in script.get("scenes") or []):
        where = "NASA (images.nasa.gov), Wikimedia Commons" + (", Pexels" if config.TOPIC == "earth" and config.env("PEXELS_API_KEY") else "") + "".join(f", {n}" for n in script.get("photo_sites") or [])
        lines += [("ফুটেজ" if config.LANG == "bn" else "Footage") + ": " + where]
        lines += [f"• {c}" for c in script.get("credits") or []]
        if script.get("ai"):
            lines.append("কিছু দৃশ্যের আসল ভিডিও বা ছবি নেই, সেগুলো AI দিয়ে তৈরি।" if config.LANG == "bn"
                         else "Some scenes, of which no real footage exists, were made with AI.")
        lines.append("")
    if script.get("sources"):
        lines += ["তথ্যসূত্র:" if config.LANG == "bn" else "Read more:", *(f"• {u}" for u in script["sources"]), ""]
    if script.get("music"):
        from . import music

        lines += [("মিউজিক" if config.LANG == "bn" else "Music") + ": " + music.credit(script["music"]), ""]
    lines.append("#Shorts " + tags)
    return "\n".join(lines)


def _uploaded_by_hand(job: dict) -> None:
    job["status"] = st.SENT_FOR_MANUAL_UPLOAD
    offer = config.youtube_enabled() and not job.get("youtube_id")
    tg.send_message(
        f"👍 ভিডিও #{job['id']} আপলোড হয়েছে বলে লিখে রাখলাম।"
        + ("\n\nএখনো আপলোড না করে থাকলে নিচের বাটনে চাপুন, আমি করে দেব।" if offer else ""),
        markup=tg.buttons([("⏫ এজেন্ট আপলোড করুক", f"autoupload:{job['id']}")]) if offer else None,
    )


def _finished_video(job: dict, dest):
    """The video as it was made: from this run, from the run that made it, or (small ones) Telegram."""
    here = config.WORK_DIR / "deliver" / f"job{job['id']}.mp4"
    if here.exists():
        return here
    if job.get("video_run"):
        from . import github

        try:
            return github.artifact_file(job["video_run"], f"video-{config.CHANNEL}", f"job{job['id']}.mp4", dest)
        except Exception as e:
            print(f"could not get the video from run {job['video_run']}: {e}", flush=True)
    return tg.download_file(job["video_file_id"], dest)


def publish(job: dict) -> None:
    script = job["script"]
    if not (config.youtube_enabled() and job.get("auto_upload")):
        # you uploaded it yourself; video, thumbnail and text were sent with the video
        _uploaded_by_hand(job)
        return

    from . import youtube  # imported only when needed

    if job.get("replaces"):  # the same story twice on the channel helps nobody: the old one goes first
        again = tg.buttons([("✅ মুছেছি, নতুনটা আপলোড করুন", f"approve:{job['id']}")])
        try:
            gone = youtube.is_gone(job["replaces"])
        except Exception as e:
            print(f"could not ask YouTube about {job['replaces']}: {e}", flush=True)
            tg.send_message(f"⚠️ ভিডিও #{job['id']}: আগেরটা মোছা হয়েছে কিনা YouTube থেকে জানতে পারলাম না। "
                            "একটু পরে আবার চাপুন।", markup=again)
            return
        if not gone:
            tg.send_message(f"ℹ️ ভিডিও #{job['id']}-এর আগের সংস্করণটা এখনো YouTube-এ আছে:\n"
                            f"https://youtube.com/shorts/{job['replaces']}\n\n"
                            "আগে YouTube থেকে ওটা মুছে দিন, তারপর নিচের বাটনে চাপুন।",
                            markup=again)
            return
        job.setdefault("deleted_ids", []).append(job.pop("replaces"))
    workdir = config.WORK_DIR / f"job{job['id']}"
    workdir.mkdir(parents=True, exist_ok=True)
    tg.send_message(f"⏫ ভিডিও #{job['id']} YouTube-এ আপলোড হচ্ছে…")
    try:
        path = _finished_video(job, workdir / "upload.mp4")
        video_id = youtube.upload(path, script["title"], _description(script), script["tags"], ai=bool(script.get("ai")))
    except Exception as e:
        traceback.print_exc()
        job["status"] = st.WAITING_APPROVAL
        tg.send_message(
            f"⚠️ ভিডিও #{job['id']} আপলোড হয়নি:\n{youtube.explain(e)}\n\n"
            "আবার চেষ্টা করার আগে YouTube Studio-তে একবার দেখে নিন ভিডিওটা চলে গেছে কিনা। "
            "চাইলে উপরের ভিডিও আর নিচের লেখা দিয়ে নিজেও আপলোড করতে পারেন।",
            markup=tg.buttons([("🔁 আবার চেষ্টা", f"autoupload:{job['id']}"),
                               ("✅ নিজে আপলোড করেছি", f"manual:{job['id']}")]),
        )
        send_upload_text(job)
        return

    job["youtube_id"] = video_id
    job["status"] = st.UPLOADED
    note = ""
    if job.get("thumb_file_id"):
        try:
            youtube.set_thumbnail(video_id, tg.download_file(job["thumb_file_id"], workdir / "upload.jpg"))
        except Exception as e:  # the video is up; a missing thumbnail is easy to add by hand
            traceback.print_exc()
            job["thumb_pending"] = True  # tried again by itself, see retry_thumbnails
            if "doesn't have permissions to upload and set custom video thumbnails" in str(e):
                note = (f"\n\n⚠️ থাম্বনেইল এখনো বসেনি: {config.CHANNELS[config.CHANNEL]['name']} চ্যানেলের ফোন নম্বর "
                        "যাচাই করা নেই। YouTube-এ এই চ্যানেলে ঢুকে https://www.youtube.com/verify খুলে যাচাই করুন। "
                        "তারপর এজেন্ট নিজেই থাম্বনেইল বসিয়ে জানাবে।")
            else:
                note = f"\n\n⚠️ থাম্বনেইল বসানো যায়নি ({youtube.explain(e)})। এজেন্ট নিজেই আবার চেষ্টা করবে।"
    if config.YT_PRIVACY == "public":
        text = f"✅ আপলোড হয়ে গেছে!\nhttps://youtube.com/shorts/{video_id}"
    else:
        text = (f"✅ আপলোড হয়েছে, তবে এখন {config.YT_PRIVACY} হিসেবে আছে। দেখে নিয়ে এখান থেকে Public করুন:\n"
                f"https://studio.youtube.com/video/{video_id}/edit")
    tg.send_message(text + note)


def status_text(state: dict) -> str:
    names = {
        st.WAITING_VOICE: "🎙️ আপনার voice-এর অপেক্ষায়",
        st.CLONING: "🤖 আপনার গলায় ভয়েস তৈরি হচ্ছে",
        st.WAITING_APPROVAL: "👀 আপনার অনুমতির অপেক্ষায়",
    }
    open_jobs = [j for j in state["jobs"].values() if j["status"] in names]
    uploaded = sum(1 for j in state["jobs"].values() if j["status"] == st.UPLOADED)
    lines = [f"📊 এ পর্যন্ত বিষয়: {len(state['topics_done'])}, আপলোড: {uploaded}"]
    for j in sorted(open_jobs, key=lambda j: int(j["id"])):
        lines.append(f"#{j['id']} {j['script']['title']}: {names[j['status']]}")
    if not open_jobs:
        lines.append("এখন কোনো কাজ বাকি নেই।")
    lines.append(f"প্রতিদিন ভিডিও তৈরি থাকবে: {', '.join(config.READY)} ({config.SLOT_ZONE})")
    return "\n".join(lines)
