"""Long documentaries (8-15 minutes, 16:9) for the two Terra channels: python -m agent.longform <stage> [job]

  topics  : proposes topics to you on Telegram; nothing is made of them until you approve the list
  tick    : every few hours: starts whatever comes next for every approved video
  write   : reads the sources, writes the script in chapters, has it checked, plans every scene
  (voice) : voice-clone.yml, the same voice as in the Shorts
  chapter : makes one chapter of the film (one after another, so that no picture comes twice)
  join    : puts the chapters together, with music and subtitles, checks the film and sends it to you
  upload  : only after your ✅: YouTube, at the time in the plan

The plan is kept in data/long_<channel>.json, what a video says and shows in data/long/<channel>_<job>.json. Every stage
runs on a machine of its own, so both are read from and written to the repository directly."""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import shutil
import sys
import time
import traceback
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from . import config, github, state as st, telegram as tg, writer
from .flow import _bn

CHANNELS = ("terra_en", "terra_bn")
DAYS, CLOCK = (2, 6), "20:00"  # Wednesday and Sunday, when a video comes out
AHEAD = 6  # days before that, work on it begins
SHORTEST, LONGEST = 8 * 60, 15 * 60
CHAPTERS = 5
WORDS = {"bn": (1250, 1480), "en": (1420, 1680)}  # about ten to twelve minutes
END_CARD = 9.0  # seconds, room for YouTube's own end screen
# planned -> writing -> voicing -> building -> waiting -> uploaded (or rejected)
BUSY = ("writing", "voicing", "building")
TRIES = 4


# ---------- memory ----------

def _index() -> str:
    return f"data/long_{config.CHANNEL}.json"


def _script_file(job_id: str) -> str:
    return f"data/long/{config.CHANNEL}_{job_id}.json"


def empty() -> dict:
    return {"started": False, "next": 1, "proposal": None, "shorts": [], "topics_done": [], "jobs": {}}


def load() -> dict:
    text, _ = github.read_file(_index())
    return dict(empty(), **json.loads(text)) if text else empty()


def here(channel: str) -> dict:
    """The plan as it was when this run began (no request to GitHub)."""
    try:
        return dict(empty(), **json.loads((config.DATA_DIR / f"long_{channel}.json").read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return empty()


def change(fn) -> dict:
    """fn changes the plan; if somebody else wrote it meanwhile, it is done again on the new one."""
    for attempt in range(8):
        text, mark = github.read_file(_index())
        plan = dict(empty(), **json.loads(text)) if text else empty()
        fn(plan)
        if github.write_file(_index(), json.dumps(plan, ensure_ascii=False, indent=1) + "\n", mark, "Update the plan of the long videos"):
            return plan
        time.sleep(2 + 3 * attempt)
    raise RuntimeError("the plan of the long videos could not be saved")


def set_job(job_id: str, **values) -> dict:
    return change(lambda p: p["jobs"][job_id].update(values))["jobs"][job_id]


def script_of(job_id: str) -> dict:
    text, _ = github.read_file(_script_file(job_id))
    if not text:
        raise RuntimeError(f"no script of {job_id}")
    return json.loads(text)


def save_script(job_id: str, script: dict) -> None:
    for _ in range(5):
        _, mark = github.read_file(_script_file(job_id))
        if github.write_file(_script_file(job_id), json.dumps(script, ensure_ascii=False, indent=1) + "\n", mark, f"Script of long video {job_id}"):
            return
        time.sleep(3)
    raise RuntimeError("the script could not be saved")


def topics_everywhere() -> list:
    """All topics of both Terra channels, long and short: the two never tell the same thing."""
    out = []
    for channel in CHANNELS:
        try:
            out += json.loads((config.DATA_DIR / f"state_{channel}.json").read_text(encoding="utf-8")).get("topics_done", [])
        except (OSError, ValueError):
            pass
        text, _ = github.read_file(f"data/long_{channel}.json")  # as it is now: the other channel may just have got a list
        plan = dict(empty(), **json.loads(text)) if text else empty()
        proposal = plan.get("proposal") or {}
        out += plan["topics_done"] + [t["topic"] for t in [*proposal.get("long", []), *proposal.get("shorts", [])]] + plan["shorts"]
    return list(dict.fromkeys(out))


# ---------- topics ----------

VIEWERS = {
    "bn": "viewers in Bangladesh and West Bengal who love strange countries and places they will never reach; what they already know (Bangladesh, India, the "
          "Bay of Bengal, the Himalaya, monsoon, village life) is a good measure for everything foreign. Prefer mysterious places, islands, lost or forbidden "
          "towns, and how people live there",
    "en": "viewers all over the world who love maps, borders and geography; prefer countries, borders, islands and the reasons in the land itself for why "
          "a place is the way it is",
}
TOPICS_PROMPT = """You plan the videos of a YouTube channel in {language} about {about}. Its viewers: {viewers}.

Propose {n_long} topics for documentaries of 10-12 minutes and {n_short} for Shorts of about 2 minutes. A long topic must carry five
chapters that each reveal something new, have much real film and many photos in free libraries (Wikimedia Commons, NASA), and be well described
in an encyclopedia. The two kinds must not share a topic. Not two of the same sort (two islands, two caves), and spread over different continents.
True things only: no myths sold as fact in a title or a question either (nobody "is forbidden to die" anywhere), no "scientists baffled". No current wars or politics; a disputed border only if it can be told neutrally.

Already made or planned, never again, also not from another side or under another name:
{done}

Score every topic from 1 (weak) to 10 (excellent), honestly and with different numbers: "curiosity", "audience" (how many would care), "search" (how much it is looked for),
"visual" (how much real footage exists), "story" (question, turns, answer), "competition" (10 = hardly anybody has covered it well), "originality".

Return ONLY JSON: {{"long": [{{"topic": "short English label", "article": "exact title of the English Wikipedia article about it", "title": "the {language} title, at most 70 characters, nothing it
cannot keep", "why": "one {language} sentence: the question that keeps people watching", "scores": {{"curiosity": 8, "audience": 7, "search": 6, "visual": 9, "story": 8, "competition": 5, "originality": 7}}}}],
"shorts": [the same fields]}}"""
SCORES = ("curiosity", "audience", "search", "visual", "story", "competition", "originality")


def _score(t: dict) -> float:
    return round(sum(max(1.0, min(10.0, float(t["scores"][k]))) for k in SCORES) / len(SCORES), 1)


def propose() -> None:
    """Send a list of topics to be approved."""
    done = topics_everywhere()

    def check(d):
        out = {}
        for key, count in (("long", 5), ("shorts", 7)):
            good = []
            for t in d[key]:
                t = {k: t[k] for k in ("topic", "article", "title", "why", "scores")}
                writer._right_letters([t["title"], t["why"]])
                old = writer.same_topic(str(t["topic"]), done + [x["topic"] for x in good] + [x["topic"] for x in out.get("long", [])])
                if old:
                    print(f"  '{t['topic']}' is like '{old}'", flush=True)
                    continue
                t["score"] = _score(t)
                good.append(t)
            if len(good) < count:
                raise writer.WriterError(f"only {len(good)} new topics of the kind {key}")
            out[key] = sorted(good, key=lambda t: -t["score"])[:count]
        return out

    found = writer._ask_gemini(TOPICS_PROMPT.format(viewers=VIEWERS[config.LANG], n_long=9, n_short=12, done="\n".join(f"- {t}" for t in done[-300:]) or "- (none)",
                                                     **writer._words()), check, "topics", best=True)
    change(lambda p: p.update(started=True, proposal=dict(found, at=st.now_iso())))
    send_proposal(found)


def send_proposal(found: dict) -> None:
    name = config.CHANNELS[config.CHANNEL]["name"]
    lines = [f"🗂️ {name}: নতুন বিষয়ের তালিকা", "", "🎬 লম্বা ভিডিও (৮-১৫ মিনিট):"]
    for n, (t, day) in enumerate(zip(found["long"], free_days(load(), len(found["long"]))), 1):
        lines += [f"{_bn(n)}. {t['title']}", f"   {t['topic']} · স্কোর {_bn(t['score'])}/১০ · {day_text(day)}", f"   {t['why']}"]
    if found.get("shorts"):
        lines += ["", "📱 Shorts:"]
        lines += [f"{_bn(n)}. {t['title']} (স্কোর {_bn(t['score'])})" for n, t in enumerate(found["shorts"], 1)]
    lines += ["", "✅ চাপলে এই বিষয়গুলো নিয়ে কাজ শুরু হবে। প্রতিটা ভিডিও তৈরি হলে আলাদা করে আপনার অনুমতি চাইব, তার আগে কিছু প্রকাশ হবে না।"]
    drop = [(f"❌ {_bn(n)}", f"long:drop{n}") for n in range(1, len(found["long"]) + 1)] if len(found["long"]) > 1 else []
    tg.send_message("\n".join(lines), markup=tg.buttons([("✅ তালিকা ঠিক আছে", "long:topics"), ("🔄 নতুন তালিকা", "long:again")], *([drop] if drop else [])))


DAY_NAMES = ("সোমবার", "মঙ্গলবার", "বুধবার", "বৃহস্পতিবার", "শুক্রবার", "শনিবার", "রবিবার")
MONTHS = ("জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর")


def day_text(day: str) -> str:
    d = dt.date.fromisoformat(day)
    return f"{DAY_NAMES[d.weekday()]}, {_bn(d.day)} {MONTHS[d.month - 1]}"


def today() -> dt.date:
    return dt.datetime.now(ZoneInfo(config.TIMEZONE)).date()


def free_days(plan: dict, count: int) -> list:
    """The next publishing days nothing is planned for; the first one leaves three days to make the video."""
    taken, out, d = {j["day"] for j in plan["jobs"].values() if j["status"] != "rejected"}, [], today() + dt.timedelta(days=3)
    while len(out) < count:
        if d.weekday() in DAYS and d.isoformat() not in taken:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def moment(job: dict) -> dt.datetime:
    """When the video is to come out."""
    h, m = map(int, CLOCK.split(":"))
    return dt.datetime.combine(dt.date.fromisoformat(job["day"]), dt.time(h, m), ZoneInfo(config.TIMEZONE))


# ---------- your buttons (called from flow.on_button, after it has made sure they are yours) ----------

def on_button(what: str, job_id: str) -> None:
    if what in ("topics", "again") or what.startswith("drop"):
        plan = load()
        found = plan.get("proposal")
        if not found:
            tg.send_message("ℹ️ এই তালিকাটা আর খোলা নেই।")
        elif what == "again":
            change(lambda p: p.update(proposal=None))
            github.start_long("topics")
            tg.send_message("🔄 নতুন তালিকা বানাচ্ছি, কয়েক মিনিট লাগবে।")
        elif what == "topics":
            approve_topics()
            github.start_long("tick")
        else:
            n = int(what[4:]) - 1
            if 0 <= n < len(found["long"]):
                found["long"].pop(n)
                change(lambda p: p.update(proposal=found))
            send_proposal(found)
        return
    job = load()["jobs"].get(job_id)
    if not job or job["status"] != "waiting":
        tg.send_message("ℹ️ এই ভিডিওটা এখন অনুমতির অপেক্ষায় নেই।")
    elif what in ("approve", "now"):
        set_job(job_id, status="approved", at_once=what == "now", stage=st.now_iso(), tries=0)
        github.start_long("upload", job_id)
        tg.send_message(f"⏫ লম্বা ভিডিও {job_id} YouTube-এ পাঠাচ্ছি…")
    elif what == "reject":
        set_job(job_id, status="rejected")
        tg.send_message(f"🗑️ লম্বা ভিডিও {job_id} বাতিল করলাম, আপলোড হবে না।")
    elif what == "revise":  # the same voice, other pictures
        set_job(job_id, status="building", stage=st.now_iso(), tries=0, look=int(job.get("look", 0)) + 1)
        github.start_long("build", job_id)
        tg.send_message(f"🎬 লম্বা ভিডিও {job_id}: একই ভয়েসে অন্য ফুটেজ দিয়ে আবার বানাচ্ছি, কয়েক ঘণ্টা লাগবে।")


def approve_topics() -> None:
    def fn(p):
        found = p.get("proposal")
        if not found:
            return
        for t, day in zip(found["long"], free_days(p, len(found["long"]))):
            job_id = f"L{p['next']}"
            p["next"] += 1
            p["jobs"][job_id] = {"id": job_id, "status": "planned", "day": day, "topic": t["topic"], "article": t["article"], "title": t["title"], "why": t["why"], "score": t["score"]}
            p["topics_done"].append(t["topic"])
        p["shorts"] += [t["topic"] for t in found.get("shorts", [])]
        p["proposal"] = None

    plan = change(fn)
    lines = [f"📅 {config.CHANNELS[config.CHANNEL]['name']}: লম্বা ভিডিওর পরিকল্পনা", ""]
    lines += [f"{j['id']} · {day_text(j['day'])}, রাত ৮টা: {j['title']}" for j in sorted(plan["jobs"].values(), key=lambda j: j["day"]) if j["status"] in ("planned", *BUSY, "waiting")]
    tg.send_message("\n".join(lines))


# ---------- research ----------

TRUSTED = re.compile(r"https?://([\w-]+\.)*(nasa\.gov|noaa\.gov|usgs\.gov|unesco\.org|un\.org|worldbank\.org|britannica\.com|nationalgeographic\.(com|org)|smithsonianmag\.com|si\.edu|"
                     r"nature\.com|science\.org|bbc\.(com|co\.uk)|iucn(redlist)?\.org|cia\.gov|loc\.gov|[\w-]+\.gov|[\w-]+\.gov\.[a-z]{2}|[\w-]+\.edu|[\w-]+\.ac\.[a-z]{2})/[^\s]+", re.I)


def _text_of(page: str) -> str:
    page = re.sub(r"(?is)<(script|style|nav|header|footer|noscript|svg|form)\b.*?</\1>", " ", page)
    paragraphs = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", p))).strip() for p in re.findall(r"(?is)<p\b[^>]*>(.*?)</p>", page)]
    return "\n".join(p for p in paragraphs if len(p) > 60)


def research(job: dict) -> list:
    """[{"n", "title", "url", "accessed", "text"}]: the encyclopedia's articles, then what trustworthy places they rest on say themselves."""
    from . import footage

    pages, links, wiki = [], [], footage.WIKIPEDIA
    names = [job["article"]]
    try:
        hits = footage._commons({"list": "search", "srsearch": job["topic"], "srlimit": 5}, (2, 5, 15, 0), wiki) or {}
        names += [h["title"] for h in hits.get("search", [])]
    except (requests.RequestException, KeyError, ValueError) as e:
        print(f"  no further articles: {str(e)[:100]}", flush=True)
    for name in list(dict.fromkeys(names))[:5]:
        try:
            got = footage._commons({"titles": name, "prop": "extracts|extlinks", "explaintext": 1, "redirects": 1, "ellimit": 200}, (2, 5, 15, 0), wiki) or {}
        except (requests.RequestException, ValueError) as e:
            print(f"  could not read '{name}': {str(e)[:100]}", flush=True)
            continue
        for p in got.get("pages", {}).values():
            if len(p.get("extract") or "") < 600 or p["title"] in [x["title"] for x in pages]:
                continue
            pages.append({"title": p["title"], "url": "https://en.wikipedia.org/wiki/" + p["title"].replace(" ", "_"), "text": p["extract"][: 24000 if not pages else 9000]})
            if len(pages) <= 2:
                links += [x.get("*") or x.get("url") or "" for x in p.get("extlinks") or []]
    if not pages:
        raise RuntimeError(f"no article about {job['topic']}")
    hosts, more = {}, 0
    for url in dict.fromkeys(u if u.startswith("http") else "https:" + u for u in links if u):
        host = re.sub(r"^www\.", "", url.split("/")[2]) if url.count("/") > 2 else ""
        if more >= 6 or not TRUSTED.match(url) or hosts.get(host, 0) >= 2 or re.search(r"\.(pdf|jpe?g|png|zip|xlsx?|csv)(\?|$)", url, re.I):
            continue
        try:
            resp = requests.get(url, headers=footage.UA, timeout=(8, 25))
            text = _text_of(resp.text) if resp.ok and "html" in resp.headers.get("content-type", "") else ""
        except (requests.RequestException, ValueError):
            continue
        if len(text) < 700:
            continue
        name = re.search(r"(?is)<title[^>]*>(.*?)</title>", resp.text)
        pages.append({"title": html.unescape(re.sub(r"\s+", " ", name.group(1))).strip()[:120] if name else host, "url": resp.url, "text": text[:6000]})
        hosts[host], more = hosts.get(host, 0) + 1, more + 1
    for n, p in enumerate(pages, 1):
        p.update(n=n, accessed=today().isoformat())
        print(f"  source {n}: {p['url']} ({len(p['text'])} letters)", flush=True)
    return pages


# ---------- script ----------

SCRIPT_PROMPT = """You write the narration of a long YouTube documentary in {language} about {about}.
Its viewers: {viewers}.

Topic: {topic}
Working title: {title}
What keeps people watching: {why}

Write {lo}-{hi} {language} words in exactly {chapters} chapters of about equal length ({each} words each, never fewer than {least}). Only one voice speaks, calmly and vividly.
1. The first chapter opens with the hook: 2-3 sentences that put the viewer inside the strangest true moment of the story (no greeting, no "in this video").
   Then the question the whole film turns on, and where on Earth we are.
2-4. The story, one discovery after another. Each chapter raises a question of its own, answers it, and ends with the reason to go on. One of them holds the most
   surprising fact of all; one explains the science or the history behind it, cause by cause, so that a child of twelve could retell it.
5. The answer to the question of the beginning, tied to the opening scene, and what it means. The last two sentences: a real question to the viewer and, in a few natural
   words, that more such places are coming.
Every 10-15 seconds something new: a fact, a picture, a turn. Write for the eye: every sentence describes something that can be shown. Make sizes felt by comparing them with things
people know, worked out from the real numbers. Short sentences. {voice_rules}
Never repeat a fact, a comparison or a phrase. No lists of dates. Name countries and places by their usual names.

Accuracy comes before suspense. Use ONLY what the sources below say. Every number, year, name and quote must stand in them. What is disputed or uncertain is told as
uncertain ("probably", "according to ..."); what no source says is left out. A disputed border or claim is told neutrally, with every side's view, no side called right.
Never copy sentences from the sources: tell it in your own words.

Sources:
{texts}

Return ONLY JSON:
{{"titles": ["3 {language} titles, best first, at most 70 characters, each true to the film"],
"chapters": [{{"title": "2-5 {language} words, for the list of chapters", "topic": "the chapter in 3-6 English words", "script": "its narration, sentences ending with {sentence_end}",
  "image_queries": ["6-8 English search terms of 1-3 plain words for real films and photos of what this chapter shows, different in every chapter"]}}],
"claims": [{{"claim": "every number, year, name or surprising statement of the narration, in English", "source": 1, "certain": true}}],
"description": "3-4 {language} sentences about the film, without telling its answer",
"tags": ["10-14 tags, {tag_mix}"],
"mood": "mystery, wonder, epic, tense, sad, calm or hopeful"}}"""

CHECK_PROMPT = """You are the fact checker of a documentary channel. Compare this {language} narration, sentence by sentence, with the sources.

{chapters}

Titles: {titles}
Description: {description}

Sources:
{texts}

For every number, year, name, size, comparison and cause: does a source say so? Work out comparisons again. A statement no source supports is taken out or replaced by one that is supported;
something disputed is told as disputed; a border or claim is told neutrally. Correct wrong or misspelt {language} words. Everything else stays word for word, and each chapter
keeps its length (within a tenth).

Return ONLY JSON: {{"problems": [{{"chapter": 1, "claim": "...", "truth": "...", "source": 1}}], "titles": ["the same number of titles"], "description": "...",
"chapters": ["the whole narration of chapter 1", "... of chapter 2", ...]}}"""


def write(job_id: str) -> None:
    """The free requests of a day may run out on the way: what is finished is kept, and the next try goes on from there."""
    try:
        script = script_of(job_id)
    except RuntimeError:
        script = write_text(job_id)
        save_script(job_id, script)
    plan_scenes(job_id, script)
    set_job(job_id, title=script["title"])
    send_research(job_id, script)
    start_voice(job_id, script)


def write_text(job_id: str) -> dict:
    job = load()["jobs"][job_id]
    pages = research(job)
    sources = "\n\n".join(f"[{p['n']}] {p['title']} ({p['url']})\n{p['text']}" for p in pages)
    words = writer._words()
    lo, hi = WORDS[config.LANG]
    short = []

    def check(d):
        parts = [dict(c, script=re.sub(r"\s+", " ", str(c["script"])).strip()) for c in d["chapters"]]
        if len(parts) != CHAPTERS:
            raise writer.WriterError(f"{len(parts)} chapters")
        for c in parts:
            writer._right_letters([c["script"], c["title"]])
            c["image_queries"] = [re.sub(r"[^A-Za-z0-9 \-]", "", str(q)).strip()[:40] for q in c.get("image_queries") or []][:8]
        writer._right_letters([*d["titles"], d["description"]])
        counts = [len(c["script"].split()) for c in parts]
        out = {"titles": [str(t).replace("#", "").strip()[:90] for t in d["titles"] if str(t).strip()][:3], "chapters": parts, "description": str(d["description"]).strip(),
               "tags": [str(t).strip() for t in d["tags"] if str(t).strip()][:15], "claims": [c for c in d.get("claims") or [] if isinstance(c, dict)],
               "mood": str(d.get("mood") or "wonder").strip().lower()}
        if not out["titles"]:
            raise writer.WriterError("no title")
        if sum(counts) < 0.86 * lo or min(counts) < 0.6 * lo / CHAPTERS:
            short.append((sum(counts), out))
            raise writer.WriterError(f"only {sum(counts)} words ({counts}), asked for {lo}-{hi}")
        if max(counts) > 420 or sum(counts) > 1.15 * hi:  # one reading cannot be much longer
            raise writer.WriterError(f"too long: {counts}")
        return out

    prompt = SCRIPT_PROMPT.format(viewers=VIEWERS[config.LANG], topic=job["topic"], title=job["title"], why=job["why"], lo=lo, hi=hi, chapters=CHAPTERS, each=(lo + hi) // 2 // CHAPTERS,
                                  least=int(lo / CHAPTERS * 0.9), texts=sources, **words)
    try:
        script = writer._ask_gemini(prompt, check, "long script", best=True)
    except writer.WriterError:
        least = SHORTEST * 2.05 if config.LANG == "bn" else SHORTEST * 2.35  # words that still make eight minutes
        if not short or max(short, key=lambda x: x[0])[0] < least:
            raise
        script = max(short, key=lambda x: x[0])[1]
    counts = [len(c["script"].split()) for c in script["chapters"]]
    print(f"  script of {sum(counts)} words: {counts}", flush=True)

    def checked(d):
        texts = [re.sub(r"\s+", " ", str(x["script"] if isinstance(x, dict) else x)).strip() for x in d["chapters"]]
        if len(texts) != CHAPTERS or any(not 0.85 * n <= len(t.split()) <= 1.15 * n for t, n in zip(texts, counts)):
            raise writer.WriterError("the check changed the length")
        writer._right_letters([*texts, *d["titles"], d["description"]])
        return dict(d, chapters=texts)

    done = writer._ask_gemini(CHECK_PROMPT.format(chapters="\n\n".join(f"Chapter {n}:\n{c['script']}" for n, c in enumerate(script["chapters"], 1)), titles=" | ".join(script["titles"]),
                                                  description=script["description"], texts=sources, **words), checked, "fact check of the long script", calm=True, best=True)
    for c, text in zip(script["chapters"], done["chapters"]):
        c["script"] = text
    script["titles"] = [str(t).replace("#", "").strip()[:90] for t in done["titles"] if str(t).strip()][:3] or script["titles"]
    script["description"], script["corrected"] = str(done["description"]).strip(), [p for p in done.get("problems") or [] if isinstance(p, dict)][:30]
    for p in script["corrected"]:
        print(f"  corrected: {str(p)[:240]}", flush=True)
    script.update(title=script["titles"][0], topic=job["topic"], script=" ".join(c["script"] for c in script["chapters"]),
                  sources=[{k: p[k] for k in ("n", "title", "url", "accessed")} for p in pages])
    return script


def plan_scenes(job_id: str, script: dict) -> None:
    from .flow import _recent_pictures

    recent = _recent_pictures({"topic": script["topic"]})  # what the Shorts have shown lately
    for n, c in enumerate(script["chapters"]):  # one after another: each knows what the ones before it show
        board = None if c.get("scenes") else writer.storyboard({"title": f"{script['title']}, chapter {n + 1} of {CHAPTERS}: {c['title']}", "script": c["script"], "topic": c.get("topic", "")}, recent)
        if board:
            c.update({k: board[k] for k in ("scenes", "mood", "setting")})
        if board and n == 0:
            script.update(thumbnail=board["thumbnail"], thumbnail2=board["thumbnail2"])
        recent["queries"] = (recent["queries"] + [s["query"] for s in c["scenes"] if s.get("query")])[-160:]
        kinds = [s["show"] for x in script["chapters"][:n + 1] for s in x["scenes"] if s["type"] == "explain"]
        recent.update(shows=sorted({k for k in kinds if kinds.count(k) > 1}), first=[], shots=[], thumbs=[])
        if board:
            save_script(job_id, script)


def research_text(job_id: str, script: dict) -> str:
    """The research document of a video."""
    where = {s["n"]: s for s in script["sources"]}
    lines = [f"# {script['title']} ({job_id})", "", f"Topic: {script['topic']}", "", "## Claims", ""]
    for c in script["claims"]:
        s = where.get(writer._num(c.get("source"), 0))
        lines.append(f"- {c.get('claim')} [{s['n'] if s else '?'}]{'' if c.get('certain', True) else ' (uncertain: told as uncertain)'}")
    if script.get("corrected"):
        lines += ["", "## Corrected by the fact check", ""] + [f"- Chapter {p.get('chapter')}: {p.get('claim')} -> {p.get('truth')} [{p.get('source', '?')}]" for p in script["corrected"]]
    lines += ["", "## Sources", ""] + [f"{s['n']}. {s['title']}: {s['url']} (read {s['accessed']})" for s in script["sources"]]
    lines += ["", "## Narration", ""] + [f"### {c['title']}\n\n{c['script']}\n" for c in script["chapters"]]
    return "\n".join(lines) + "\n"


def send_research(job_id: str, script: dict) -> None:
    file = config.WORK_DIR / f"{job_id}_research.md"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(research_text(job_id, script), encoding="utf-8")
    tg.send_document(file, f"📝 লম্বা ভিডিও {job_id}: {script['title']}\n\nস্ক্রিপ্ট লেখা আর যাচাই শেষ। এই ফাইলে তথ্য, উৎস আর পুরো লেখা আছে। এখন আপনার গলায় ভয়েস বানাচ্ছি।", mime="text/markdown")


def start_voice(job_id: str, script: dict) -> None:
    github.dispatch(job_id, config.CLONE_VOICE, script["script"])
    set_job(job_id, status="voicing", stage=st.now_iso())


# ---------- the film ----------

def _variant(job_id: str, job: dict) -> int:
    return 500 + int(job_id[1:]) + 1000 * int(job.get("look", 0))


def chapter(job_id: str, n: int) -> None:
    """Make chapter n (from 0). work/earlier/*.json: what the chapters before it show."""
    from . import animate, countries, flow, seen, video

    job, script = load()["jobs"][job_id], script_of(job_id)
    c, variant = script["chapters"][n], _variant(job_id, job)
    seen.load(job_id, again=bool(job.get("look")))
    for file in sorted((config.WORK_DIR / "earlier").rglob("seen*.json")):
        seen.more(json.loads(file.read_text()))
    workdir = config.WORK_DIR / f"{job_id}_{n}"
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True)
    whole = workdir / "whole.wav"
    video.run(["ffmpeg", "-y", "-i", str(tg.download_file(job["voice"]["file_id"], workdir / "voice.m4a")), "-af", "loudnorm=I=-16:TP=-1.5:LRA=9", "-ar", "48000", "-ac", "1", str(whole)])
    starts = [*job["voice"]["starts"], video.duration(whole)]
    voice, last = workdir / "voice.wav", n == len(script["chapters"]) - 1
    video.run(["ffmpeg", "-y", "-ss", f"{starts[n]:.3f}", "-to", f"{starts[n + 1]:.3f}", "-i", str(whole), str(voice)])
    end_card = END_CARD if last else 0.0
    audio = animate.pad(voice, workdir / "voice_padded.wav", end_card) if last else voice
    shown = {code for x in script["chapters"][:n] for code, _ in countries.find(x["script"])}
    plan = {"script": c["script"], "scenes": c["scenes"], "title": f"{script['title']}: {c['title']}", "variant": variant, "chapter": n, "lands_shown": sorted(shown),
            "thumbnail": script.get("thumbnail") if n == 0 else None, "thumbnail2": script.get("thumbnail2") if n == 0 else None,
            "setting": c.get("setting"), "image_queries": c.get("image_queries")}
    film = animate.build(audio, plan, workdir, end_card=end_card, voice=voice)
    _, report = flow._look_over(film, {"title": script["title"], "sources": [1]}, workdir)
    out = config.WORK_DIR / "chapter"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shutil.copy(film, out / f"chapter{n}.mp4")
    (out / f"seen{n}.json").write_text(json.dumps(seen.rows_now()))
    shots = json.loads((workdir / "shots.json").read_text(encoding="utf-8")) if (workdir / "shots.json").exists() else {"rows": [], "mended": []}
    info = {"captions": json.loads((workdir / "captions.json").read_text(encoding="utf-8")), "credits": json.loads((workdir / "credits.json").read_text()), "rows": shots["rows"], "report": report,
            "seconds": video.duration(film)}
    (out / f"info{n}.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    for name in ("thumbnail.jpg", "thumbnail2.jpg"):
        if (workdir / name).exists():
            shutil.copy(workdir / name, out / name)


def _clock(t: float, comma: bool = False) -> str:
    ms = int(round(t * 1000))
    h, m, s = ms // 3600000, ms // 60000 % 60, ms // 1000 % 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms % 1000:03d}" if comma else (f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}")


def srt(infos: list) -> str:
    """The subtitle file: up to two lines at a time."""
    from .animate import caption_groups

    rows, begin = [], 0.0
    for info in infos:
        words = [dict(w, s=w["s"] + begin, e=w["e"] + begin) for g in info["captions"] for w in g["words"]]
        rows += caption_groups(words, 16, 80)
        begin += info["seconds"]
    out = []
    for n, g in enumerate(rows, 1):
        end = min(g["e"], g["words"][-1]["e"] + 0.8, rows[n]["s"] if n < len(rows) else g["e"])
        words, line = [w["w"] for w in g["words"]], ""
        text = " ".join(words)
        if len(text) > 42:  # broken near the middle
            k = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(text) / 2))
            line = " ".join(words[:k]) + "\n" + " ".join(words[k:])
        out.append(f"{n}\n{_clock(g['s'], True)} --> {_clock(max(end, g['s'] + 0.3), True)}\n{line or text}\n")
    return "\n".join(out)


def join(job_id: str) -> None:
    from . import checks, music, seen, video

    job, script = load()["jobs"][job_id], script_of(job_id)
    src, work = config.WORK_DIR / "chapters", config.WORK_DIR / f"{job_id}_join"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    count = len(script["chapters"])
    films = [next(src.rglob(f"chapter{n}.mp4")) for n in range(count)]
    infos = [json.loads(next(src.rglob(f"info{n}.json")).read_text(encoding="utf-8")) for n in range(count)]
    lst = work / "films.txt"
    lst.write_text("".join(f"file '{f.resolve()}'\n" for f in films))
    video.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), "-map", "0:v", "-c", "copy", str(work / "picture.mp4")])
    video.run(["ffmpeg", "-y", *(x for f in films for x in ("-i", str(f))), "-filter_complex", "".join(f"[{n}:a]" for n in range(count)) + f"concat=n={count}:v=0:a=1[a]", "-map", "[a]", "-ar", "48000", str(work / "voice.wav")])
    # the music follows the story: a new piece where the mood of the chapters changes, and at least every other chapter
    groups = []
    for n, c in enumerate(script["chapters"]):
        if groups and len(groups[-1]) < 2 and script["chapters"][groups[-1][0]].get("mood") == c.get("mood"):
            groups[-1].append(n)
        else:
            groups.append([n])
    beds, titles = [], []
    for k, group in enumerate(groups):
        bed, seconds = work / f"music{k}.wav", sum(infos[n]["seconds"] for n in group)
        title = music.track(script["chapters"][group[0]].get("mood") or "wonder", int(job_id[1:]) * 3 + k, seconds, bed, avoid=titles + _music_before(job_id)) if config.MUSIC else None
        if not title:
            video.run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{seconds:.3f}", str(bed)])
        else:
            titles.append(title)
        beds.append(bed)
    lst.write_text("".join(f"file '{b.resolve()}'\n" for b in beds))
    video.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lst), str(work / "music.wav")])
    sound = music.mix(work / "voice.wav", work / "music.wav", work / "mixed.wav", config.MUSIC_DB)
    deliver = config.WORK_DIR / "deliver"
    deliver.mkdir(parents=True, exist_ok=True)
    film = deliver / f"{config.CHANNEL}_{job_id}.mp4"
    video.run(["ffmpeg", "-y", "-i", str(work / "picture.mp4"), "-i", str(sound), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest", "-movflags", "+faststart", str(film)], timeout=1800)
    total = video.duration(film)
    (deliver / f"{job_id}.srt").write_text(srt(infos), encoding="utf-8")
    thumbs = []
    for name in ("thumbnail.jpg", "thumbnail2.jpg"):
        found = next(src.rglob(name), None)
        if found:
            thumbs.append(deliver / f"{job_id}_{name}")
            video.run(["ffmpeg", "-y", "-i", str(found), "-vf", "scale=1280:720:flags=lanczos", "-q:v", "2", str(thumbs[-1])])
    begins = [sum(i["seconds"] for i in infos[:n]) for n in range(count)]
    rows = [r for i in infos for r in i["rows"]]
    script.update(music=titles, seconds=round(total, 1), credits=list(dict.fromkeys(c for i in infos for c in i["credits"])), ai=sum(r["real"].startswith("made by AI") for r in rows),
                  marks=[[_clock(t), c["title"]] for t, c in zip(begins, script["chapters"])],
                  photo_sites=[n for n, mark in (("Flickr", "flickr"), ("iNaturalist", "inaturalist")) if any(mark in r["source"] for r in rows)])
    problems = quality(film, total, checks)
    save_licences(job_id, script, infos, begins, deliver)
    save_script(job_id, script)
    save_seen(job_id, src)
    send_for_approval(job_id, job, script, film, total, thumbs, problems, infos, begins, deliver)


def _music_before(job_id: str) -> list:
    out = []
    for n in range(max(1, int(job_id[1:]) - 3), int(job_id[1:])):
        try:
            out += script_of(f"L{n}").get("music") or []
        except (RuntimeError, requests.RequestException):
            pass
    return out


def save_seen(job_id: str, src: Path) -> None:
    """So that no later video of any channel shows the same pictures."""
    from . import seen

    rows = [r for f in sorted(src.rglob("seen*.json")) for r in json.loads(f.read_text())]
    path = f"data/state_footage_{config.CHANNEL}.json"
    for _ in range(6):
        text, mark = github.read_file(path)
        data = json.loads(text) if text else {}
        data[job_id] = list(dict.fromkeys(rows))
        if github.write_file(path, json.dumps(data, indent=0) + "\n", mark, "Footage of a long video"):
            return
        time.sleep(4)
    print("  the list of footage could not be saved", flush=True)


def save_licences(job_id: str, script: dict, infos: list, begins: list, dest: Path) -> None:
    """Every picture, film and piece of music with its page, licence and the day it was fetched."""
    import csv

    from . import music

    with open(dest / f"{job_id}_licences.csv", "w", newline="", encoding="utf-8-sig") as f:
        out = csv.writer(f)
        out.writerow(["time", "what", "source", "licence", "credit", "fetched"])
        for info, begin in zip(infos, begins):
            for r in info["rows"]:
                credit = "; ".join(c for c in info["credits"] if any(part and part in r["source"] for part in re.findall(r"[\w-]{12,}", c)[:2]))
                out.writerow([_clock(begin + r["at"]), r["on screen"], r["source"], r["permission"], credit, today().isoformat()])
        for t in script.get("music") or []:
            out.writerow(["", f"music: {t}", "https://incompetech.com", "CC BY 4.0", music.credit(t), today().isoformat()])


def quality(film: Path, total: float, checks) -> list:
    """What a machine can find wrong with the finished file, in Bangla lines."""
    from .video import run

    lines = []
    if not SHORTEST <= total <= LONGEST:
        lines.append(f"দৈর্ঘ্য {_bn(_clock(total))}, ৮-১৫ মিনিটের বাইরে।")
    size = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(film)]).strip()
    if size != "1920,1080":
        lines.append(f"রেজোলিউশন {size}, ১৯২০×১০৮০ না।")
    lines += [f"{_bn(_clock(t))}: {'কালো ফ্রেম' if what == 'black' else 'ছবি থেমে আছে'}" for what, t in checks.broken_picture(film)[:5]]
    loud = checks.sound_problem(film)
    if loud:
        lines.append(f"{_bn(loud)}: শব্দ হঠাৎ জোরে।")
    return lines


def description(script: dict) -> str:
    from . import music

    bn, lines = config.LANG == "bn", [script["description"], ""]
    lines += ["অধ্যায়:" if bn else "Chapters:", *(f"{at} {title}" for at, title in script.get("marks") or []), ""]
    lines += ["তথ্যসূত্র:" if bn else "Sources:", *(f"• {s['title']}: {s['url']}" for s in script["sources"]), ""]
    lines += [("মিউজিক" if bn else "Music") + ":", *(f"• {music.credit(t)}" for t in script.get("music") or []), ""] if script.get("music") else []
    if script.get("ai"):
        lines += ["কিছু দৃশ্যের আসল ভিডিও বা ছবি নেই, সেগুলো AI দিয়ে তৈরি।" if bn else "Some scenes, of which no real footage exists, were made with AI.", ""]
    lines += [("ফুটেজ" if bn else "Footage") + ": NASA, Wikimedia Commons" + "".join(f", {n}" for n in script.get("photo_sites") or [])]
    tags = " ".join("#" + t.replace(" ", "") for t in script["tags"][:4])
    room = 4850 - len("\n".join(lines)) - len(tags)
    for c in script.get("credits") or []:  # YouTube takes 5000 letters; the names of the people who must be credited come first
        if len(c) + 3 > room:
            print("  not every credit fits into the description", flush=True)
            break
        lines.append(f"• {c}")
        room -= len(c) + 3
    return "\n".join([*lines, "", tags])


def send_for_approval(job_id: str, job: dict, script: dict, film: Path, total: float, thumbs: list, problems: list, infos: list, begins: list, deliver: Path) -> None:
    from html import escape

    from . import video

    small = config.WORK_DIR / f"{job_id}_preview.mp4"
    kbps = int(min(1500, 46_000_000 * 8 / total / 1000 - 100))  # a bot may send 50 MB
    video.run(["ffmpeg", "-y", "-i", str(film), "-vf", "scale=854:-2", "-c:v", "libx264", "-preset", "medium", "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.4)}k", "-bufsize", f"{kbps * 2}k",
               "-c:a", "aac", "-b:a", "96k", "-movflags", "+faststart", str(small)], timeout=3000)
    if small.stat().st_size > 49_000_000:
        again = small.with_name("smaller.mp4")
        video.run(["ffmpeg", "-y", "-i", str(small), "-b:v", f"{int(kbps * 0.75)}k", "-c:a", "copy", "-movflags", "+faststart", str(again)], timeout=3000)
        small = again
    when, late = moment(job), moment(job) <= dt.datetime.now(ZoneInfo(config.TIMEZONE)) + dt.timedelta(minutes=30)
    real = sum(r["real"] == "real" for i in infos for r in i["rows"])
    scenes = sum(len(i["rows"]) for i in infos)
    caption = "\n".join([
        f"📺 {config.CHANNELS[config.CHANNEL]['name']}", f"🎬 {job_id}: {script['title']}", "", "ধরন: লম্বা ভিডিও (১৬:৯)", f"দৈর্ঘ্য: {_bn(_clock(total))}", "রেজোলিউশন: ১৯২০×১০৮০ (এখানে ছোট কপি)",
        f"প্রকাশের সময়: {day_text(job['day'])}, রাত ৮টা", f"দৃশ্য: {_bn(scenes)}টা, আসল ফুটেজ {_bn(real)}টায়" + (f", AI {_bn(script['ai'])}টায়" if script["ai"] else ""),
        *(f"⚠️ {p}" for p in problems[:4]), "", "এই ভিডিওটা প্রকাশের অনুমতি দিচ্ছেন?"])
    first = ("✅ অনুমোদন, এখনই প্রকাশ", f"long:now:{job_id}") if late else ("✅ অনুমোদন, সময়মতো প্রকাশ", f"long:approve:{job_id}")
    for n, t in enumerate(thumbs, 1):
        doc = tg.send_document(t, f"🖼️ {job_id}: থাম্বনেইল {_bn(n)}" + (" (এটা বসবে)" if n == 1 else ""), mime="image/jpeg")
        if n == 1:
            job["thumb"] = doc["document"]["file_id"]
    text = description(script)
    tg.send_message(f"📋 {job_id}: টাইটেল আর বর্ণনা\n\n<code>{escape(script['title'])}</code>", html=True)
    for k in range(0, len(text), 3600):
        tg.send_message(f"<code>{escape(text[k:k + 3600])}</code>", html=True)
    tg.send_document(deliver / f"{job_id}.srt", "💬 সাবটাইটেল ফাইল (SRT)", mime="application/x-subrip")
    tg.send_document(deliver / f"{job_id}_licences.csv", "📄 কোন ছবি-ভিডিও কোথা থেকে, কোন লাইসেন্সে", mime="text/csv")
    notes = [f"অধ্যায় {_bn(n + 1)} ({_bn(_clock(t))} থেকে): " + "; ".join(re.findall(r"^[•⚠️ ]*(.+(?:মিল কম|একই ছবি|ফ্রেম|থেমে|জোরে|অন্ধকার|সন্দেহজনক|অস্বাভাবিক|স্পষ্ট না).*)$", i.get("report") or "", re.M)[:3])
             for n, (i, t) in enumerate(zip(infos, begins))]
    notes = [x for x in notes if not x.endswith(": ")]
    if notes:
        tg.send_message((f"🔍 {job_id}: নিজে দেখে যা পেয়েছি\n(সময়গুলো অধ্যায়ের শুরু থেকে)\n\n" + "\n".join(notes))[:4000])
    sent = tg.send_video(small, caption, markup=tg.buttons([first], *([] if late else [[("⏩ এখনই প্রকাশ", f"long:now:{job_id}")]]),
                                                            [("🎬 অন্য ফুটেজে আবার", f"long:revise:{job_id}"), ("❌ বাতিল", f"long:reject:{job_id}")]))
    set_job(job_id, status="waiting", video_run=os.environ.get("GITHUB_RUN_ID", ""), message=sent["message_id"], thumb=job.get("thumb"), seconds=round(total), stage=st.now_iso())


def upload(job_id: str) -> None:
    """Only a video you have approved."""
    from . import youtube

    job = load()["jobs"][job_id]
    if job["status"] != "approved":
        raise SystemExit(f"{job_id} is not approved ({job['status']})")
    if job.get("youtube_id"):
        raise SystemExit(f"{job_id} is on YouTube already")
    script, work = script_of(job_id), config.WORK_DIR / f"{job_id}_upload"
    work.mkdir(parents=True, exist_ok=True)
    when = moment(job)
    wait = not job.get("at_once") and when > dt.datetime.now(ZoneInfo(config.TIMEZONE)) + dt.timedelta(minutes=20)
    try:
        film = github.artifact_file(job["video_run"], f"long-{config.CHANNEL}-{job_id}", f"{config.CHANNEL}_{job_id}.mp4", work / "film.mp4")
        video_id = youtube.upload(film, script["title"], description(script), script["tags"], ai=bool(script.get("ai")), category="27",
                                  publish_at=when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if wait else "")
    except Exception as e:
        traceback.print_exc()
        set_job(job_id, status="waiting")
        tg.send_message(f"⚠️ লম্বা ভিডিও {job_id} আপলোড হয়নি: {youtube.explain(e)}\n\nআবার চেষ্টা করার আগে YouTube Studio-তে দেখে নিন ভিডিওটা চলে গেছে কিনা।",
                        markup=tg.buttons([("🔁 আবার চেষ্টা", f"long:{'now' if job.get('at_once') else 'approve'}:{job_id}")]))
        raise SystemExit(1)
    set_job(job_id, status="uploaded", youtube_id=video_id)
    note = ""
    if job.get("thumb"):
        try:
            youtube.set_thumbnail(video_id, tg.download_file(job["thumb"], work / "thumb.jpg"), wait=2400)
        except Exception as e:
            traceback.print_exc()
            note = f"\n\n⚠️ থাম্বনেইল বসানো যায়নি ({youtube.explain(e)})। উপরের থাম্বনেইলটা YouTube Studio থেকে বসিয়ে দিন।"
    text = (f"✅ লম্বা ভিডিও {job_id} YouTube-এ উঠেছে। {day_text(job['day'])} রাত ৮টায় নিজে থেকেই সবার জন্য খুলবে।\nhttps://studio.youtube.com/video/{video_id}/edit" if wait
            else f"✅ লম্বা ভিডিও {job_id} প্রকাশ হয়েছে!\nhttps://youtu.be/{video_id}")
    tg.send_message(text + note)


# ---------- what comes next ----------

def _hours(iso: str) -> float:
    return (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(iso)).total_seconds() / 3600


def fresh_quota() -> bool:
    """The free requests of the good Gemini models start anew at midnight in California and are gone some hours later."""
    return dt.datetime.now(ZoneInfo("America/Los_Angeles")).hour < 8


def _quota_day(iso: str) -> str:
    return dt.datetime.fromisoformat(iso).astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()


def _again(job: dict, start) -> None:
    """A stage that ended badly is started once more; after some tries you are told."""
    tries = int(job.get("tries", 0)) + 1
    set_job(job["id"], tries=tries, stage=st.now_iso())
    if tries == TRIES:
        tg.send_message(f"⚠️ লম্বা ভিডিও {job['id']} ({job['title']}): একটা ধাপ {_bn(tries)} বার আটকে গেছে ({job['status']})। আমি চেষ্টা চালিয়ে যাচ্ছি।")
    if tries < 3 * TRIES:
        start()


def tick() -> None:
    plan = load()
    jobs = sorted(plan["jobs"].values(), key=lambda j: j["day"])
    for job in jobs:
        if job["status"] == "approved" and _hours(job["stage"]) > 3:  # the upload never ended: it may be on YouTube or not
            set_job(job["id"], status="waiting")
            tg.send_message(f"⚠️ লম্বা ভিডিও {job['id']}-এর আপলোড শেষ হয়েছে কিনা জানতে পারিনি। YouTube Studio-তে দেখে নিন; না গিয়ে থাকলে আবার চাপুন।",
                            markup=tg.buttons([("🔁 আবার আপলোড", f"long:{'now' if job.get('at_once') else 'approve'}:{job['id']}")]))
        if job["status"] not in BUSY:
            continue
        since = _hours(job["stage"])
        if job["status"] == "voicing":
            run = github.find_run(job["id"], job["stage"])
            if run and run.get("status") == "completed" and run.get("conclusion") == "success":
                voice = github.artifact_json(run["id"], f"voice-{config.CHANNEL}-{job['id']}")
                if voice and voice.get("starts"):
                    set_job(job["id"], status="building", stage=st.now_iso(), tries=0, voice={k: voice[k] for k in ("file_id", "starts", "seconds")})
                    github.start_long("build", job["id"])
                    continue
            if run and run.get("status") == "completed":
                if not github.has_artifact(run["id"], "clone-in"):  # not read to the end: some of it every day, when the free readings are new
                    if fresh_quota() and _quota_day(job["stage"]) != _quota_day(st.now_iso()):
                        set_job(job["id"], stage=st.now_iso())
                        github.dispatch(job["id"], config.CLONE_VOICE, script_of(job["id"])["script"])
                elif not github.run_again(run) and since > 3:
                    _again(job, lambda: github.dispatch(job["id"], config.CLONE_VOICE, script_of(job["id"])["script"]))
            elif not run and since > 1:
                _again(job, lambda: github.dispatch(job["id"], config.CLONE_VOICE, script_of(job["id"])["script"]))
            continue
        action = {"writing": "write", "building": "build"}[job["status"]]
        run = github.find_long(action, job["id"], job["stage"])
        if (run and run.get("status") == "completed") or (not run and since > 1):
            if run and action == "build" and run.get("conclusion") != "success" and github.run_again(run):
                continue
            if since > 1 and (action != "write" or fresh_quota()):
                _again(job, lambda: github.start_long(action, job["id"]))
    if fresh_quota() and not any(j["status"] in BUSY for j in jobs):  # one long video at a time on each channel
        soon = [j for j in jobs if j["status"] == "planned" and dt.date.fromisoformat(j["day"]) - today() <= dt.timedelta(days=AHEAD)]
        if soon:
            job = soon[0]
            if dt.date.fromisoformat(job["day"]) - today() < dt.timedelta(days=2):  # too late for that day
                change(lambda p: p["jobs"][job["id"]].update(day=free_days(p, 1)[0]))
            set_job(job["id"], status="writing", stage=st.now_iso(), tries=0)
            github.start_long("write", job["id"])
    if fresh_quota() and plan["started"] and not plan["proposal"] and sum(j["status"] == "planned" for j in jobs) < 2:
        propose()


def main() -> None:
    action, job_id = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ""
    if config.CHANNEL not in CHANNELS:
        raise SystemExit(f"no long videos on {config.CHANNEL}")
    if action == "chapter":
        chapter(job_id, int(sys.argv[3]))
    elif action in ("write", "join", "upload"):
        {"write": write, "join": join, "upload": upload}[action](job_id)
    elif action == "topics" and job_id == "show":  # the open list once more
        send_proposal(load()["proposal"])
    elif action == "topics":
        propose()
    elif action == "tick":
        tick()
    else:
        raise SystemExit(f"unknown stage {action}")


if __name__ == "__main__":
    main()
