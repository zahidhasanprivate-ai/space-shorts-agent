"""Greeting videos for national days, with a fixed text and fixed pictures (nothing is left to Gemini)."""
from __future__ import annotations

from . import config

COMMONS = "https://upload.wikimedia.org/wikipedia/commons"

VICTORY_DAY = {
    "topic": "Victory Day of Bangladesh greeting 2026",
    "title": "মহাকাশ থেকে বাংলাদেশ 🇧🇩 মহান বিজয় দিবসের শুভেচ্ছা",
    "description": "১৬ ডিসেম্বর, মহান বিজয় দিবস। লাখো শহীদ আর বীর মুক্তিযোদ্ধাদের প্রতি গভীর শ্রদ্ধা। "
                   "অরবিট টেলস পরিবারের পক্ষ থেকে সবাইকে বিজয়ের শুভেচ্ছা।\n\n"
                   "সুর: ধন ধান্য পুষ্প ভরা (দ্বিজেন্দ্রলাল রায়)",
    "tags": ["বিজয় দিবস", "১৬ ডিসেম্বর", "Victory Day", "Bangladesh", "Bijoy Dibosh", "বাংলাদেশ", "মহাকাশ",
             "Bangladesh from space", "Orbit Tales"],
    "image_queries": ["Ganges River Delta"],
    "fixed": True,  # "new footage" keeps these scenes
    "end_note": "বিজয়ের শুভেচ্ছা",
    "tune": "dhono-dhanne",
    "end_card": 5.0,  # the song finishes its last line here
    "tts_style": """# AUDIO PROFILE
A warm, dignified Bangladeshi narrator with a deep love for his country.

## SCENE
Victory Day morning. He speaks softly and sincerely to his audience, with pride and with respect for
those who gave their lives.

### DIRECTOR'S NOTES
Style: heartfelt, calm and proud; solemn and slower when honouring the martyrs; warm, smiling and full
of hope in the final greeting. Never shouting, never playful, never like an advert.
Pace: measured, with a real pause at each full stop.
Accent: clear, natural Bangladeshi Bangla.

#### TRANSCRIPT
""",
    "scenes": [
        {"type": "footage", "say": "মহাকাশ থেকে তাকালে চোখে পড়ে, শত নদীর জালে আঁকা এক সবুজ দেশ। আমাদের বাংলাদেশ।",
         "heading": "মহাকাশ থেকে বাংলাদেশ", "body": "earth", "query": "Ganges River Delta",
         "photos": [{"nasa": "sts066-92-013"}]},
        {"type": "victory", "shot": "dawn", "heading": "১৬ ডিসেম্বর ১৯৭১",
         "say": "৫৫ বছর আগে, ১৯৭১ সালের ১৬ই ডিসেম্বর, নয় মাসের রক্তক্ষয়ী যুদ্ধের শেষে, এই আকাশে উঠেছিল বিজয়ের লাল সূর্য।"},
        {"type": "footage", "say": "লাখো শহীদ আর বীর মুক্তিযোদ্ধাদের আত্মত্যাগে আমরা পেয়েছি স্বাধীন দেশ। তাঁদের জানাই গভীর শ্রদ্ধা।",
         "heading": "গভীর শ্রদ্ধা", "body": "earth", "query": "Jatiyo Smriti Soudho",
         "photos": [{"url": f"{COMMONS}/a/a1/Jatiyo_Smriti_Soudho_%285963459115%29.jpg",
                     "credit": "Justin Brockie (CC BY 2.0), Jatiyo Smriti Soudho"},
                    {"url": f"{COMMONS}/8/86/Jatiyo_Smriti_Soudho_%287990697040%29.jpg",
                     "credit": "Justin Brockie (CC BY 2.0), Jatiyo Smriti Soudho"}]},
        {"type": "victory", "shot": "flag", "say": "পেয়েছি আমাদের গর্ব, এই লাল-সবুজ পতাকা।", "heading": ""},
        {"type": "footage", "say": "মহাবিশ্ব যত বড়ই হোক, আমাদের সবচেয়ে প্রিয় ঠিকানা একটাই, বাংলাদেশ।",
         "heading": "আমাদের প্রিয় ঠিকানা", "body": "earth", "query": "Bangladesh sunrise",
         "photos": [{"url": f"{COMMONS}/thumb/1/1e/Sunrise_in_Dohokula%2C_Kushtia_Sadar_Upazila.jpg/"
                            "1920px-Sunrise_in_Dohokula%2C_Kushtia_Sadar_Upazila.jpg",
                     "credit": "মোঃ সাকিবুল হাসান (CC BY 4.0), Sunrise in Dohokula, Kushtia"}]},
        {"type": "victory", "shot": "greeting", "heading": "মহান বিজয় দিবসের শুভেচ্ছা",
         "say": "অরবিট টেলস পরিবারের পক্ষ থেকে, সবাইকে মহান বিজয় দিবসের শুভেচ্ছা।"},
    ],
    "thumbnail": {"victory": True, "text": "মহান বিজয় দিবসের শুভেচ্ছা", "badge": "১৬ ডিসেম্বর", "body": "earth"},
}


def _victory_day() -> dict:
    """The same video for each channel, in its language and naming the channel."""
    import copy

    v = copy.deepcopy(VICTORY_DAY)
    sc = v["scenes"]
    if config.CHANNEL == "terra_bn":
        v["title"] = "শত নদীর দেশ বাংলাদেশ 🇧🇩 মহান বিজয় দিবসের শুভেচ্ছা"
        v["description"] = v["description"].replace("অরবিট টেলস", "টেরা টেলস বাংলা")
        v["tags"][-1] = "Terra Tales Bangla"
        sc[4]["say"] = "পৃথিবীতে কত সুন্দর দেশ আছে, তবু আমাদের সবচেয়ে প্রিয় ঠিকানা একটাই, বাংলাদেশ।"
        sc[5]["say"] = "টেরা টেলস বাংলা পরিবারের পক্ষ থেকে, সবাইকে মহান বিজয় দিবসের শুভেচ্ছা।"
    elif config.LANG == "en":
        space = config.TOPIC == "space"
        name = "Orbit Tales English" if space else "Terra Tales"
        v["title"] = ("Bangladesh From Space 🇧🇩 Happy Victory Day" if space
                      else "The Land of Hundreds of Rivers 🇧🇩 Happy Victory Day, Bangladesh")
        v["description"] = ("16 December is Victory Day in Bangladesh. With deep respect to the martyrs and the "
                            f"freedom fighters of 1971, warm Victory Day wishes from {name}.\n\n"
                            "Melody: Dhono Dhanne Pushpe Bhora (Dwijendralal Ray)")
        v["tags"] = ["Victory Day", "Bangladesh", "16 December", "Bijoy Dibosh", "Bangladesh from space", "1971", name]
        v["end_note"] = "Happy Victory Day"
        v["tts_style"] = STYLE_EN
        v["thumbnail"].update(text="Happy Victory Day Bangladesh", badge="16 December")
        says = [
            ("Look down from space, and you will see a green land, woven together by hundreds of rivers. "
             "This is Bangladesh.", "Bangladesh from space"),
            ("Fifty-five years ago, on the sixteenth of December, nineteen seventy-one, after nine long months of "
             "war, the red sun of victory rose over this land.", "16 December 1971"),
            ("We honor the martyrs and the brave freedom fighters, whose sacrifice gave us a free country.",
             "With deep respect"),
            ("And gave us our pride, this flag of red and green.", ""),
            (("The universe is endless, but" if space else "This planet is full of beautiful places, but")
             + " the place dearest to our hearts has a single name. Bangladesh.", "The place we call home"),
            (f"From all of us at {name}, happy Victory Day.", "Happy Victory Day"),
        ]
        for scene, (say, head) in zip(sc, says):
            scene["say"], scene["heading"] = say, head
        sc[5]["date"] = "16 December"
    v["script"] = " ".join(x["say"] for x in sc)
    return v


STYLE_EN = """# AUDIO PROFILE
A warm, dignified Bangladeshi narrator speaking English, with a deep love for his country.

## SCENE
Victory Day morning. He speaks softly and sincerely to viewers around the world.

### DIRECTOR'S NOTES
Style: natural, heartfelt, calm and proud; solemn and slower when honouring the martyrs; warm, smiling
and full of hope in the final greeting. Never shouting, never like an advert.
Keep the same voice, distance and loudness from the first word to the last.
Pace: measured, with a real pause at each full stop.
Accent: clear, neutral English. Pronounce every word fully.

#### TRANSCRIPT
"""

GREETINGS = {"victory-day": _victory_day()}
