"""The agent's memory, kept in data/state.json and committed back to the repo after each run."""
from __future__ import annotations

import json
import threading
import time
from datetime import datetime, timezone

from . import config

# Job statuses
WAITING_VOICE = "waiting_voice"
CLONING = "cloning"  # the agent is making the voice itself
WAITING_APPROVAL = "waiting_approval"
UPLOADED = "uploaded"
SENT_FOR_MANUAL_UPLOAD = "sent_for_manual_upload"
REJECTED = "rejected"

OPEN_STATUSES = (WAITING_VOICE, CLONING, WAITING_APPROVAL)


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def empty_state() -> dict:
    return {
        "telegram_offset": 0,
        "next_job_id": 1,
        "topics_done": [],  # every topic ever scripted, so none repeats
        "slots_done": {},  # {"2026-12-09": ["09:00", ...]}
        "jobs": {},  # {"12": {...}}
    }


def load(path=None) -> dict:
    path = path or config.STATE_FILE
    if not path.exists():
        return empty_state()
    data = json.loads(path.read_text(encoding="utf-8"))
    base = empty_state()
    base.update(data)
    return base


_lock = threading.RLock()


def save(state: dict) -> None:
    with _lock:  # the click listener saves too, while a video is being made
        for attempt in range(5):
            try:
                return _save(state)
            except RuntimeError:  # changed by the other thread while it was being written
                if attempt == 4:
                    raise
                time.sleep(0.2)


def _save(state: dict) -> None:
    # Keep the file small: drop finished jobs older than the newest 60
    jobs = state["jobs"]
    finished = sorted(
        (int(k) for k, j in jobs.items() if j["status"] not in OPEN_STATUSES)
    )
    for k in finished[:-60]:
        jobs.pop(str(k), None)
    # Only keep the last 7 days of slot bookkeeping
    for day in sorted(state["slots_done"])[:-7]:
        state["slots_done"].pop(day)
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    config.STATE_FILE.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def new_job(state: dict, script: dict) -> dict:
    job_id = str(state["next_job_id"])
    state["next_job_id"] += 1
    job = {
        "id": job_id,
        "status": WAITING_VOICE,
        "created": now_iso(),
        "script": script,
        "script_msg_id": None,
        "video_msg_id": None,
        "video_file_id": None,
        "youtube_id": None,
    }
    state["jobs"][job_id] = job
    state["topics_done"].append(script["topic"])
    return job


def jobs_with(state: dict, status: str) -> list:
    return sorted(
        (j for j in state["jobs"].values() if j["status"] == status),
        key=lambda j: int(j["id"]),
    )
