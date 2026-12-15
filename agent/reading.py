"""English reading session: the owner reads short texts aloud in Telegram, and the voice changer is
taught an English voice from them (.github/workflows/voice-train.yml).

/voice in Orbit Tales English's bot sends the texts; every recording sent as a reply is kept (only
Telegram's file id, in that channel's state). Both English channels use the voice this makes.
"""
from __future__ import annotations

from . import config, telegram as tg

CHANNEL = "orbit_en"  # the bot that collects the readings
STATE_FILE = config.DATA_DIR / f"state_{CHANNEL}.json"
BOT_TOKEN = config.env(f"TELEGRAM_BOT_TOKEN_{CHANNEL.upper()}")
ENOUGH = 10  # texts needed before training can start

# About 35 seconds each: calm telling, wonder, suspense, questions, numbers, long and short sentences
PASSAGES = [
    "Every night, the sky above you tells a story that began long before the Earth was born. The light from "
    "some of those stars left home thousands of years ago, when people were still building the first cities. "
    "It crossed the dark, year after year, without stopping. And tonight, after that enormous journey, it ends "
    "right here, in your eyes. When you look up, you are not seeing the universe as it is. You are looking at its past.",

    "Far beneath the ocean, where sunlight never reaches, the water is almost freezing and the pressure could "
    "crush a car. For a long time, scientists believed nothing could live there. They were wrong. In nineteen "
    "seventy-seven, a small submarine found cracks in the sea floor, pouring out water hotter than an oven. And "
    "around them, there was life. Giant worms, pale crabs, and thick carpets of bacteria, all living without the sun.",

    "What would happen if the Moon simply disappeared? At first, you might only notice how dark the nights are. "
    "Then the oceans would begin to change. The tides would shrink, and the animals that depend on them would "
    "struggle to survive. But the real danger would come much later. Without the Moon to hold it steady, our "
    "planet could slowly start to tilt, and the seasons we know would be gone.",

    "Listen carefully, because this is strange. There is a place in space so cold that it is colder than empty "
    "space itself. It is called the Boomerang Nebula, and it lies about five thousand light-years away. A dying "
    "star is blowing out gas there, faster than almost anything we have seen. As the gas expands, it cools. And "
    "it keeps cooling, until it is just one degree above the coldest temperature possible.",

    "Imagine standing on the edge of a volcano at midnight. The ground is warm under your shoes. The air smells "
    "like burnt matches. Below you, a lake of melted rock glows orange, moving slowly, almost like it is "
    "breathing. Every few seconds a bubble bursts, and the whole crater lights up. You want to step back. But "
    "you cannot look away, because you are watching the Earth build itself.",

    "Jupiter is so big that more than one thousand three hundred Earths could fit inside it. It has no ground "
    "to stand on. If you fell in, you would just keep falling, through yellow clouds, then brown clouds, then "
    "darkness. The wind would scream around you at four hundred miles per hour. The pressure would grow and "
    "grow. And somewhere far below, the gas around you would turn into a liquid that behaves like metal.",

    "Why do some animals glow in the dark? In the deep sea, light is a language. One fish uses it to hide. "
    "Another uses it to find a partner. And the anglerfish uses it to kill. It hangs a tiny lamp in front of "
    "its mouth and waits, perfectly still. A curious little fish swims closer. Closer. And then, in less than "
    "the blink of an eye, the light is the last thing it ever sees.",

    "In the summer of nineteen oh eight, something exploded above a quiet forest in Siberia. The blast knocked "
    "down around eighty million trees. People felt the heat from forty miles away, and one man was thrown from "
    "his chair. But when scientists finally reached the place, years later, they found no crater. No giant rock. "
    "Nothing at all. Most likely, it was a piece of space rock that burst apart before it ever touched the ground.",

    "Here is a number that is hard to believe. A spoonful of a neutron star would weigh about as much as a "
    "mountain. How is that possible? Well, most of an atom is empty space. But when a giant star dies, gravity "
    "squeezes it so hard that the empty space is gone. Everything that is left gets packed into a ball the size "
    "of a city. Small, silent, and heavier than our Sun.",

    "The Sahara was not always a desert. Only a few thousand years ago, it was green. There were lakes, "
    "grasslands, and rivers full of fish. Elephants and hippos walked where there is only sand today. We know "
    "this because people painted what they saw, on rocks that are still there. Then the rains moved away, and "
    "slowly the green turned to gold. And one day, perhaps, the rain will come back.",

    "Time does not move at the same speed everywhere. That sounds like science fiction, but we measure it every "
    "day. The clocks on our satellites run a little faster than the clocks on the ground, because gravity is "
    "weaker up there. If engineers did not correct for it, the map on your phone would be wrong by several "
    "miles within a single day. So yes, time really is bending. You just never notice.",

    "Deep inside a cave in Mexico, miners broke through a wall and found something from another world. Crystals, "
    "as tall as a four-story building, crossing the room like fallen trees. The cave was beautiful, and it was "
    "deadly. The air was hotter than a fever, and so wet that your lungs could not cool down. Without special "
    "suits, a person could only stay for about ten minutes.",

    "Voyager One left our planet in nineteen seventy-seven, carrying a golden record with music, laughter, and "
    "greetings in fifty-five languages. It flew past Jupiter. It flew past Saturn. And then it kept going. Today "
    "it is the most distant object humans have ever made. It is still out there, alone, quietly drifting between "
    "the stars. And long after we are gone, it may still be carrying our voices.",

    "Have you ever heard of a lake that turns animals into statues? In the north of Tanzania, the water of Lake "
    "Natron is red, warm, and filled with salt. Birds that die in it are slowly covered with minerals, until they "
    "look like stone. It seems like a place without hope. And yet, every year, millions of pink flamingos come "
    "here to raise their chicks, because almost no hunter dares to follow them.",

    "Black holes do not suck things in like a vacuum cleaner. That is a myth. From far away, a black hole pulls "
    "on you just like any star would. The trouble begins when you get too close. There is a line around it, and "
    "you cannot see it. You would not even feel it. But once you cross that line, every road leads inward. There "
    "is no turning around, and no calling for help.",

    "One of the loudest sounds in recorded history came from a small island called Krakatoa. In eighteen "
    "eighty-three, the volcano tore itself apart. People heard it nearly three thousand miles away, and thought "
    "it was the sound of distant guns. The pressure wave travelled around the whole planet, again and again. And "
    "for months afterwards, sunsets all over the world were painted a deep, burning red.",

    "Is anybody out there? Our galaxy has at least one hundred billion stars, and most of them have planets. "
    "Some of those planets are rocky. Some of them are warm. And some are billions of years older than ours. So "
    "where is everyone? Maybe they are too far away. Maybe they are too quiet. Or maybe we are the first ones to "
    "ask the question. Honestly, I don't know which answer is more frightening.",

    "So the next time you feel small, remember this. The iron in your blood, the calcium in your bones, and the "
    "oxygen you are breathing right now were all made inside stars. Those stars lived, and they died, and they "
    "scattered everything they had across the darkness. And after billions of years, some of that dust learned to "
    "walk, to wonder, and to look back up. You are not just in the universe. The universe is in you.",
]

INTRO = (
    "🎙️ আপনার ইংরেজি ভয়েস শেখানোর পালা\n\n"
    "এরপর {n}টা ছোট ইংরেজি লেখা আসছে, প্রতিটা আধা মিনিটের মতো। প্রতিটা লেখায় reply করে সেটা পড়ে voice পাঠান।\n\n"
    "ভালো রেকর্ডের জন্য:\n"
    "• ছোট ঘরে, ফ্যান আর এসি বন্ধ করে, দরজা-জানালা লাগিয়ে\n"
    "• ফোন মুখ থেকে এক বিঘত দূরে, একটু পাশে, সব সময় একই দূরত্বে\n"
    "• বন্ধুকে গল্প বলার মতো করে, স্বাভাবিক গলায়। ভিডিওতে যেমন শুনতে চান তেমন করে পড়ুন\n"
    "• ভুল হলে বাক্যটা আবার পড়ে এগিয়ে যান, সমস্যা নেই\n"
    "• একই লেখা আবার পাঠালে আগেরটা বদলে যাবে\n\n"
    "আরও পরিষ্কার চাইলে ফোনের রেকর্ডার অ্যাপে রেকর্ড করে ফাইলটা reply হিসেবে পাঠান।\n"
    "একদিনে শেষ করতে হবে না। কতগুলো পেলাম আমি জানাব।"
)


def _bn(n) -> str:
    return str(n).translate(str.maketrans("0123456789", "০১২৩৪৫৬৭৮৯"))


def start(state: dict) -> None:
    """Send the texts (only those not recorded yet if a session is already open)."""
    if config.CHANNEL != CHANNEL:
        tg.send_message("🎙️ ইংরেজি ভয়েস শেখানোর কাজটা Orbit Tales English-এর bot-এ হয়। সেখানে /voice লিখুন।")
        return
    r = state.setdefault("reading", {"msgs": {}, "files": {}})
    tg.send_message(INTRO.format(n=_bn(len(PASSAGES))))
    for i, text in enumerate(PASSAGES):
        if str(i) in r["files"]:
            continue
        msg = tg.send_message(f"🎙️ {_bn(i + 1)}/{_bn(len(PASSAGES))}\n\n{text}")
        r["msgs"][str(msg["message_id"])] = i


def take(state: dict, msg: dict) -> bool:
    """Keep a recording that answers one of the texts. False: it is not for the reading session."""
    r = state.get("reading")
    reply_id = str((msg.get("reply_to_message") or {}).get("message_id") or "")
    if not r or reply_id not in r["msgs"]:
        return False
    audio = msg.get("voice") or msg.get("audio") or msg.get("document")
    i = r["msgs"][reply_id]
    if (audio.get("file_size") or 0) > 20_000_000:
        tg.send_message("⚠️ ফাইলটা ২০ MB-র বেশি, Telegram থেকে নামাতে পারব না। ছোট ফাইল বা সাধারণ voice message পাঠান।",
                        reply_to=msg["message_id"])
        return True
    if audio.get("duration") and audio["duration"] < 12:
        tg.send_message(f"🤔 {_bn(i + 1)} নম্বরটা খুব ছোট এসেছে, পুরো লেখাটা পড়ে আবার পাঠান।",
                        reply_to=msg["message_id"])
        return True
    r["files"][str(i)] = audio["file_id"]
    r["news"] = True
    return True


def report(state: dict) -> None:
    """One message per run about what arrived; training starts by itself when every text is in."""
    r = state.get("reading")
    if not r or not r.pop("news", False):
        return
    missing = [i + 1 for i in range(len(PASSAGES)) if str(i) not in r["files"]]
    got = len(PASSAGES) - len(missing)
    if not missing:
        tg.send_message(f"🎉 {_bn(got)}টা রেকর্ডিং-ই পেয়েছি!")
        train(state)
        return
    text = f"✅ {_bn(got)}/{_bn(len(PASSAGES))}টা রেকর্ডিং পেয়েছি। বাকি: {', '.join(_bn(i) for i in missing)}"
    markup = None
    if got >= ENOUGH:
        text += "\n\nচাইলে এগুলো দিয়েই শেখানো শুরু করা যায়, তবে সবগুলো দিলে ফল ভালো হবে।"
        markup = tg.buttons([("🎓 এখনই শেখানো শুরু", "vtrain:go")])
    tg.send_message(text, markup=markup)


def train(state: dict) -> None:
    from . import github

    if len((state.get("reading") or {}).get("files") or {}) < ENOUGH:
        tg.send_message(f"শেখানোর জন্য অন্তত {_bn(ENOUGH)}টা রেকর্ডিং লাগবে।")
        return
    try:
        github.start_training()
    except Exception as e:
        print(f"could not start the training: {e}", flush=True)
        tg.send_message("⚠️ শেখানো শুরু করতে পারলাম না। একটু পরে আবার চেষ্টা করুন।",
                        markup=tg.buttons([("🔁 আবার চেষ্টা", "vtrain:go")]))
        return
    tg.send_message("🎓 আপনার ইংরেজি গলা শেখানো শুরু হলো। ৪-৫ ঘণ্টা লাগবে। শেষ হলে একটা নমুনা পাঠাব।")


def recordings() -> list:
    """[(text, file id)] of everything read so far, whichever channel asks."""
    from . import state as st

    files = (st.load(STATE_FILE).get("reading") or {}).get("files") or {}
    return [(PASSAGES[int(i)], fid) for i, fid in sorted(files.items(), key=lambda x: int(x[0]))]
