"""What the viewers' reactions say about a channel's videos, for the next scripts and for you.

Views, likes and comments come with the permission every channel already has. When people stop watching
or look again needs one more permission (yt-analytics.readonly, see tools/get_youtube_token.py); until it is
given that part is left out. Those numbers are private: they go to Telegram and into the prompt, never into
the public log or the repository. With few videos everything here is a hint, and is called one."""
from __future__ import annotations

import datetime as dt

from . import config

ANALYTICS = "https://www.googleapis.com/auth/yt-analytics.readonly"
LEAST = 8  # videos old enough to compare
OLD = 3  # days a video needs before its views say anything


def _uploaded(state: dict) -> list:
    return [j for j in state["jobs"].values() if j.get("youtube_id") and not j["script"].get("fixed")][-50:]


def numbers(state: dict, now: dt.datetime | None = None) -> list:
    """[{"id", "topic", "title", "views", "daily", "likes", "comments", "days"}], best first."""
    from . import youtube

    jobs = {j["youtube_id"]: j for j in _uploaded(state)}
    if not jobs:
        return []
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for v in youtube._client().videos().list(part="statistics,snippet", id=",".join(jobs), maxResults=50).execute().get("items") or []:
        days = (now - dt.datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))).total_seconds() / 86400
        if days < OLD:
            continue
        s, n = jobs[v["id"]]["script"], v.get("statistics") or {}
        views = int(n.get("viewCount", 0))
        # a Short gets most of its views in its first days: older ones must not look bad for being old
        out.append({"id": v["id"], "topic": s.get("topic", ""), "title": s.get("title", ""), "views": views, "days": days,
                    "daily": views / min(days, 14), "likes": int(n.get("likeCount", 0)), "comments": int(n.get("commentCount", 0))})
    return sorted(out, key=lambda x: -x["daily"])


def _words_at(script: dict, share: float) -> str:
    words = script["script"].split()
    k = int(share * len(words))
    return " ".join(words[max(0, k - 5):k + 6])


def watching(state: dict, rows: list) -> list:
    """How people watched the best and the weakest videos; [] without the extra permission."""
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        api = build("youtubeAnalytics", "v2", cache_discovery=False, credentials=Credentials(
            token=None, refresh_token=config.YT_REFRESH_TOKEN, client_id=config.YT_CLIENT_ID,
            client_secret=config.YT_CLIENT_SECRET, token_uri="https://oauth2.googleapis.com/token", scopes=[ANALYTICS]))
        jobs, out = {j["youtube_id"]: j for j in _uploaded(state)}, []
        today = dt.date.today().isoformat()
        for r in [*rows[:3], *rows[-3:]]:
            ask = dict(ids="channel==MINE", startDate="2020-01-01", endDate=today, filters=f"video=={r['id']}")
            curve = [(float(a), float(b)) for a, b in api.reports().query(
                metrics="audienceWatchRatio", dimensions="elapsedVideoTimeRatio", **ask).execute().get("rows") or []]
            mean = (api.reports().query(metrics="averageViewPercentage", **ask).execute().get("rows") or [[0]])[0][0]
            if len(curve) < 20:
                continue  # too few viewers for YouTube to show a curve
            steps = [(b[1] - a[1], b[0]) for a, b in zip(curve, curve[1:])]
            drop, rise = min(steps[5:]), max(steps[5:])  # the first seconds always fall: counted on their own
            script = jobs[r["id"]]["script"]
            out.append({"title": r["title"], "topic": r["topic"], "average": float(mean),
                        "start": curve[min(len(curve) - 1, 3)][1] / max(curve[0][1], 0.01) * 100,  # still there after about 5 seconds
                        "lost": _words_at(script, drop[1]), "again": _words_at(script, rise[1]) if rise[0] > 0.02 else ""})
        return out
    except Exception as e:
        print(f"  no watching times: {type(e).__name__} {str(getattr(e, 'reason', ''))[:160]}", flush=True)
        return []


def _groups(rows: list) -> tuple:
    k = max(2, min(4, len(rows) // 4))
    return rows[:k], rows[-k:]


def advice(state: dict) -> str:
    """For the script writer; "" while there is too little to learn from."""
    try:
        rows = numbers(state)
    except Exception as e:
        print(f"  no numbers from YouTube: {str(e)[:120]}", flush=True)
        return ""
    if len(rows) < LEAST or rows[0]["daily"] < 2 * max(rows[-1]["daily"], 0.1):
        return ""
    best, weak = _groups(rows)
    lines = ["What viewers of this channel did so far (few videos: a hint, not a rule; never a reason to repeat a topic or to exaggerate):",
             "- watched most: " + "; ".join(f'"{r["title"]}" ({r["topic"]})' for r in best),
             "- watched least: " + "; ".join(f'"{r["title"]}" ({r["topic"]})' for r in weak),
             "Think about what the titles, openings and kinds of topic in the first group share, and learn from it."]
    for w in watching(state, rows):
        lines.append(f'- "{w["title"]}": {w["start"]:.0f}% were still there after the opening; most left at "{w["lost"]}"'
                     + (f'; watched again: "{w["again"]}"' if w["again"] else ""))
    return "\n".join(lines) + "\n\n"


def report(state: dict) -> str:
    """The weekly message; "" if there is nothing to compare yet."""
    rows = numbers(state)
    if len(rows) < LEAST:
        return ""
    best, weak = _groups(rows)

    def line(r):
        return f"• {r['title']}: {r['views']} ভিউ, {r['likes']} লাইক, {r['comments']} কমেন্ট ({r['days']:.0f} দিনে)"

    out = [f"📈 সাপ্তাহিক পর্যবেক্ষণ ({len(rows)}টা ভিডিও দেখে)", "", "সবচেয়ে ভালো চলেছে:", *map(line, best), "",
           "সবচেয়ে কম চলেছে:", *map(line, weak)]
    seen = watching(state, rows)
    if seen:
        out += ["", "কতক্ষণ দেখেছে:"]
        for w in seen:
            out.append(f"• {w['title']}: গড়ে {w['average']:.0f}% দেখেছে, শুরুর পর {w['start']:.0f}% ছিল। "
                       f"বেশি চলে গেছে এখানে: “{w['lost']}”" + (f" আবার দেখেছে: “{w['again']}”" if w["again"] else ""))
    else:
        out += ["", "কখন দর্শক চলে যায় তা দেখার অনুমতি (YouTube Analytics) এখনো নেই, বা দর্শক এত কম যে YouTube তা দেখায় না।"]
    out += ["", "পরের স্ক্রিপ্ট লেখার সময় এগুলো ইঙ্গিত হিসেবে ব্যবহার করছি। ভিডিও এখনো কম, তাই এটা নিশ্চিত সিদ্ধান্ত না।"]
    return "\n".join(out)[:4000]
