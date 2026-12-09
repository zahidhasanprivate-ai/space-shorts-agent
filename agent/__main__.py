"""Command line: python -m agent <check|run|new|test-video>"""
from __future__ import annotations

import os
import shutil
import sys

from . import config, flow, nasa, state as st, telegram as tg, video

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
    print(f"work={'true' if work else 'false'}")
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a") as f:
            f.write(f"work={'true' if work else 'false'}\n")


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
    elif cmd == "test-video":
        test_video()
    else:
        sys.exit(f"Unknown command: {cmd}")


if __name__ == "__main__":
    main()
