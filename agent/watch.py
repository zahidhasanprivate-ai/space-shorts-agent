"""Waits for your clicks: python -m agent.watch <minutes>

One small machine listens to the bots of all four channels. As soon as there is something to do (a
click, a message, a script that is due, a voice that is ready) it starts that channel's run, so an
upload begins within about a minute of your ✅. It never handles the messages itself.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time

EVERY = 8  # seconds between looks at Telegram
FULL = 90  # seconds between looks at everything else
THUMBS = 900
AGAIN = 90  # seconds before the same channel may be started again


def one(minutes: float) -> None:
    """One channel (the CHANNEL setting)."""
    from . import config, flow, github, state as st, telegram as tg

    if not (config.TELEGRAM_BOT_TOKEN and config.TELEGRAM_CHAT_ID and config.GEMINI_API_KEY):
        return
    end, state, looked, thumbs, started = time.time() + minutes * 60, None, 0.0, 0.0, 0.0
    while time.time() < end:
        try:
            now = time.time()
            if state is None or now - looked >= FULL:
                state, looked = dict(st.empty_state(), **github.latest_state()), now
                with_thumbs = now - thumbs >= THUMBS
                thumbs = now if with_thumbs else thumbs
                work = flow.has_work(state, thumbs=with_thumbs)
            else:
                work = bool(tg.get_updates(state["telegram_offset"]))
            if work and now - started >= AGAIN and not github.agent_active():
                # the run before may just have dealt with it: look again at the newest memory
                state = dict(st.empty_state(), **github.latest_state())
                if flow.has_work(state, thumbs=with_thumbs):
                    github.start_agent()
                    started = time.time()
                    print(f"{time.strftime('%H:%M:%S')} {config.CHANNEL}: started", flush=True)
        except Exception as e:  # a run in progress reads the same bot: Telegram may refuse one of the two
            print(f"{config.CHANNEL}: {type(e).__name__} {str(e)[:120]}", flush=True)
        time.sleep(EVERY)


def main() -> None:
    minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 14
    if os.environ.get("WATCH_ONE"):
        one(minutes)
        return
    from .config import CHANNELS

    children = [subprocess.Popen([sys.executable, "-m", "agent.watch", str(minutes)],
                                 env=dict(os.environ, CHANNEL=c, WATCH_ONE="1")) for c in CHANNELS]
    for child in children:
        child.wait()


if __name__ == "__main__":
    main()
