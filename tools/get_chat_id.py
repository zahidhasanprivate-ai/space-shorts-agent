"""Find your Telegram chat id. First send any message (e.g. "hi") to your bot, then run:

    python3 tools/get_chat_id.py <BOT_TOKEN>
"""
import sys

import requests

if len(sys.argv) != 2:
    sys.exit(__doc__)

resp = requests.get(f"https://api.telegram.org/bot{sys.argv[1]}/getUpdates", timeout=30).json()
if not resp.get("ok"):
    sys.exit(f"Telegram error: {resp.get('description')}")
seen = set()
for update in resp["result"]:
    chat = (update.get("message") or {}).get("chat")
    if chat and chat["id"] not in seen:
        seen.add(chat["id"])
        name = chat.get("first_name") or chat.get("title") or ""
        print(f"TELEGRAM_CHAT_ID = {chat['id']}   ({name})")
if not seen:
    print("কোনো মেসেজ পাইনি। আগে Telegram-এ আপনার bot-কে 'hi' লিখে পাঠান, তারপর আবার চালান।")
