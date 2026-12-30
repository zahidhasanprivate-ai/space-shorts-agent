"""What earlier videos have shown, on all the channels, so that no footage comes back in a new one.

Every channel keeps its own list (data/state_footage_<channel>.json): for each video, one line per file
shown: a short fingerprint of its address, one of what its page says, and one of how it looks. A video
is checked against the lists of all four channels."""
from __future__ import annotations

import hashlib
import json
import re

from . import config

REFS, ABOUTS, LOOKS = set(), set(), []  # what other videos have shown
SHOWN: dict = {}  # what this video shows: {ref: (about, look)}
CLOSE = 5  # of 128 points: two pictures that differ in no more than this are the same picture


def _file(channel: str):
    return config.DATA_DIR / f"state_footage_{channel}.json"


def _short(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:10]


def ref_key(ref: str) -> str:
    """The same for every size and address of one file."""
    parts = ref.split("?", 1)[0].rstrip("/").split("/")
    name = parts[-2] if "thumb" in parts and len(parts) > 2 else parts[-1]
    return _short(re.sub(r"~\w+(?=\.\w+$)|\.\w{3,4}$", "", re.sub(r"~\w+\.\w+$", "", name)).lower())


def about_key(about: str) -> str:
    """"" if there is too little text to know a file by."""
    letters = re.sub(r"[\W_]+", "", about[:60].lower())[:40]
    return _short(letters) if len(letters) >= 16 else ""


def _read(channel: str) -> dict:
    try:
        return json.loads(_file(channel).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def load(job_id: str = "", again: bool = False) -> None:
    """Remember what was shown before. A video that is only made again may keep its own pictures,
    unless other footage was asked for (again)."""
    REFS.clear(), ABOUTS.clear(), LOOKS.clear(), SHOWN.clear()
    for channel in config.CHANNELS:
        for job, rows in _read(channel).items():
            if channel == config.CHANNEL and job == str(job_id) and not again:
                continue
            for row in rows:
                ref, about, look = (row.split(":") + ["", "", ""])[:3]
                REFS.add(ref)
                if about:
                    ABOUTS.add(about)
                if look:
                    LOOKS.append(int(look, 16))
    REFS.discard("")
    print(f"  {len(REFS | ABOUTS)} marks of footage from earlier videos to stay away from", flush=True)


def more(rows: list) -> None:
    """What the earlier chapters of the same video show (lines as save() writes them)."""
    for row in rows:
        ref, about, look = (row.split(":") + ["", "", ""])[:3]
        REFS.add(ref)
        if about:
            ABOUTS.add(about)
        if look:
            LOOKS.append(int(look, 16))


def rows_now() -> list:
    return [f"{ref_key(ref)}:{about_key(about)}:{f'{number(bits):x}' if bits else ''}" for ref, (about, bits) in SHOWN.items()]


def known(ref: str, about: str = "") -> bool:
    return ref_key(ref) in REFS or (bool(about) and about_key(about) in ABOUTS)


def number(bits: list) -> int:
    return int("".join("1" if b else "0" for b in bits) or "0", 2)


def looks_known(bits: list) -> bool:
    """The same picture under another name."""
    n = number(bits)
    return len(bits) == 128 and any(bin(n ^ old).count("1") <= CLOSE for old in LOOKS)


def note(ref: str, about: str = "", bits: list | None = None) -> None:
    SHOWN[ref] = (about, bits or [])


def save(job_id: str, rows: list | None = None) -> None:
    """Add what this video shows to the channel's list."""
    if not SHOWN and not rows:
        return
    data = _read(config.CHANNEL)
    rows = rows or rows_now()
    data[str(job_id)] = list(dict.fromkeys(data.get(str(job_id), []) + rows))
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    _file(config.CHANNEL).write_text(json.dumps(data, indent=0) + "\n", encoding="utf-8")
