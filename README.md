# 🚀 মহাকাশ Shorts এজেন্ট

এই এজেন্ট দিনে ২–৩ বার নিজে মহাকাশের একটা নতুন বিষয় বেছে বাংলায় গল্পের মতো স্ক্রিপ্ট লেখে আর Telegram-এ আপনাকে পাঠায়। আপনি voice message-এ স্ক্রিপ্টটা পড়ে পাঠান। এজেন্ট NASA-র ছবি, আপনার কণ্ঠ আর বাংলা subtitle মিলিয়ে একটা খাড়া (vertical) Shorts ভিডিও বানায়। আপনি ✅ চাপলে তবেই আপলোড হয়।

সবকিছু ফ্রি: GitHub Actions (public repo), Google Gemini-র ফ্রি API, NASA-র ফ্রি ছবি, Telegram bot।

```
স্ক্রিপ্ট (Gemini) → Telegram → আপনার voice → ভিডিও (ffmpeg + NASA) → Telegram-এ ✅/❌ → YouTube
```

---

## সেটআপ (একবারই করতে হবে, প্রায় ৩০ মিনিট)

### ধাপ ১: Telegram bot বানানো

1. Telegram-এ **@BotFather** খুঁজে বের করে চ্যাট খুলুন।
2. `/newbot` লিখুন। তারপর একটা নাম দিন (যেমন `মহাকাশ এজেন্ট`) আর একটা username দিন, যার শেষে `bot` থাকবে (যেমন `my_space_shorts_bot`)।
3. BotFather আপনাকে একটা **token** দেবে, দেখতে এরকম: `7123456789:AAH...`। এটা কোথাও লিখে রাখুন। **কাউকে দেবেন না।**
4. আপনার নতুন bot-এর চ্যাট খুলে **Start** চাপুন, তারপর `hi` লিখে পাঠান।
5. ব্রাউজারে নিচের ঠিকানাটা খুলুন (`<TOKEN>`-এর জায়গায় আপনার token বসান):
   `https://api.telegram.org/bot<TOKEN>/getUpdates`
6. লেখার মধ্যে `"chat":{"id":123456789` এরকম একটা অংশ খুঁজুন। এই সংখ্যাটাই আপনার **chat ID**। লিখে রাখুন।

### ধাপ ২: Gemini API key (স্ক্রিপ্ট লেখার জন্য, ফ্রি)

1. <https://aistudio.google.com/apikey> খুলে আপনার Google অ্যাকাউন্ট দিয়ে ঢুকুন।
2. **Create API key** চাপুন। যে key পাবেন সেটা লিখে রাখুন।

### ধাপ ৩: GitHub-এ repo বানানো আর কোড তোলা

1. GitHub-এ গিয়ে **New repository** চাপুন। নাম দিন `space-shorts-agent`, আর **Public** বেছে নিন (public হলে Actions পুরোপুরি ফ্রি)।
   > চিন্তা নেই: আপনার token আর key গুলো "Secrets"-এ থাকবে, public repo-তেও কেউ দেখতে পাবে না।
2. এই ফোল্ডার থেকে Terminal-এ চালান (`<USERNAME>`-এর জায়গায় আপনার GitHub username বসান):
   ```bash
   git init && git add . && git commit -m "Space Shorts agent" && git branch -M main
   git remote add origin https://github.com/<USERNAME>/space-shorts-agent.git && git push -u origin main
   ```

### ধাপ ৪: GitHub Secrets যোগ করা

repo-তে **Settings → Secrets and variables → Actions → New repository secret** চেপে এই তিনটা যোগ করুন:

| নাম | মান |
|---|---|
| `TELEGRAM_BOT_TOKEN` | ধাপ ১-এর token |
| `TELEGRAM_CHAT_ID` | ধাপ ১-এর chat ID |
| `GEMINI_API_KEY` | ধাপ ২-এর key |

### ধাপ ৫: পরীক্ষা

1. repo-তে **Actions** ট্যাবে যান। কিছু জিজ্ঞেস করলে workflow চালু (enable) করে দিন।
2. বাঁ পাশে **Space Shorts Agent** → **Run workflow** → `test-video` বেছে **Run workflow** চাপুন।
3. ২–৩ মিনিট পর Telegram-এ একটা পরীক্ষার ভিডিও আসবে। দেখুন **বাংলা লেখাগুলো ঠিকমতো (যুক্তাক্ষরসহ) দেখাচ্ছে কিনা।**
4. এবার আবার **Run workflow** চাপুন, এবার `new` বেছে নিন। Telegram-এ আপনার প্রথম আসল স্ক্রিপ্ট আসবে। 🎉

এর পর থেকে এজেন্ট নিজেই চলবে।

---

## প্রতিদিনের ব্যবহার

- **সকাল ৯টা, বিকেল ৩টা, রাত ৯টায়** (বাংলাদেশ সময়) Telegram-এ একটা করে স্ক্রিপ্ট আসবে।
- স্ক্রিপ্টের মেসেজে **reply** করে স্ক্রিপ্টটা পড়ে **voice message** পাঠান (৬০ সেকেন্ডের মধ্যে)।
- কয়েক মিনিট পর ভিডিও আসবে, সাথে বোতাম থাকবে:
  - **✅ আপলোড**: আপলোড করবে
  - **🎙️ আবার রেকর্ড করব**: আবার voice পাঠাতে পারবেন
  - **❌ বাতিল**: এই ভিডিও বাদ
- স্ক্রিপ্ট পছন্দ না হলে **🔄 অন্য বিষয়** চাপুন।
- Telegram-এ লিখতে পারেন: `/new` (এখনই নতুন স্ক্রিপ্ট), `/status` (কী অবস্থায় আছে)।

⏱️ **মনে রাখবেন:** এজেন্ট প্রতি ১৫ মিনিটে একবার Telegram চেক করে (GitHub কখনো কখনো আরো কয়েক মিনিট দেরি করে)। তাই voice বা বোতাম চাপার পর সাড়া পেতে ১৫–২০ মিনিট লাগতে পারে।

🎵 **Music:** এজেন্ট প্রতিটা ভিডিওর জন্য নিজেই মহাকাশের মতো একটা শান্ত music বানায় (কারো গান নয়, তাই copyright সমস্যা নেই)। আপনি কথা বললে music নিজে থেকে আস্তে হয়ে যায়।

📝 **Subtitle:** এজেন্ট ধরে নেয় আপনি স্ক্রিপ্ট হুবহু পড়ছেন। সময়টা লেখার দৈর্ঘ্য দেখে ভাগ করা হয়, তাই সমান গতিতে পড়লে subtitle সবচেয়ে ভালো মিলবে।

---

## ঠিক সময়ে চালানো: cron-job.org

GitHub নিজের নির্ধারিত সময়ের কাজ অনেক সময় ঘণ্টাখানেক দেরিতে চালায়। তাই **cron-job.org** প্রতি ১৫ মিনিটে GitHub-কে এজেন্ট চালানোর নির্দেশ পাঠায়।
- **কাজটা:** `POST https://api.github.com/repos/<USERNAME>/space-shorts-agent/actions/workflows/agent.yml/dispatches`
- **Headers:** `Accept: application/vnd.github+json`, `Authorization: Bearer <token>`, `X-GitHub-Api-Version: 2022-11-28`
- **Body:** `{"ref":"main","inputs":{"action":"run"}}`
- **token:** GitHub-এর fine-grained token, শুধু এই repo-র জন্য, শুধু **Actions: Read and write** অনুমতি।

⏰ **token-এর মেয়াদ ১ ডিসেম্বর ২০২৭ পর্যন্ত।** তার আগে নতুন token বানিয়ে cron-job.org-এর Authorization header বদলে দিতে হবে। GitHub মেয়াদ শেষের আগে ইমেইলে জানিয়ে দেয়।

---

## YouTube-এ সরাসরি আপলোড (পরের ধাপ)

YouTube-এর key না দেওয়া পর্যন্ত ✅ চাপলে এজেন্ট ভিডিওর **ফাইল, টাইটেল আর বর্ণনা Telegram-এ পাঠাবে**। আপনি ফোনের YouTube অ্যাপ থেকে সেটা আপলোড করবেন (প্রায় ১ মিনিটের কাজ)।

⚠️ **জরুরি:** YouTube-এর নিয়ম অনুযায়ী, নতুন Google Cloud project থেকে API দিয়ে আপলোড করা ভিডিও **Private হয়ে আটকে থাকে**, যতক্ষণ না YouTube আপনার project "audit" করে অনুমোদন দেয়। audit ফ্রি, কিন্তু কয়েক সপ্তাহ লাগতে পারে। তাই:

1. শুরুতে উপরের মতো নিজে আপলোড করুন।
2. পাশাপাশি নিচের ধাপগুলো করে audit-এর আবেদন করুন।
3. অনুমোদন পেলে তিনটা YouTube secret যোগ করুন। এর পর থেকে ✅ চাপলেই এজেন্ট নিজে আপলোড করবে।

**Google Cloud সেটআপ:**

1. <https://console.cloud.google.com> → নতুন project বানান (চ্যানেলের Google অ্যাকাউন্ট দিয়ে)।
2. **APIs & Services → Library** → `YouTube Data API v3` খুঁজে **Enable** চাপুন।
3. **OAuth consent screen**: User type **External** দিন, অ্যাপের নাম দিন, আপনার ইমেইল দিন। শেষে **Publish app** চেপে "In production" করে দিন। (না করলে প্রতি ৭ দিনে অনুমতি বাতিল হয়ে যায়।)
4. **Credentials → Create credentials → OAuth client ID → Desktop app**। তারপর JSON ফাইলটা download করুন।
5. এই ফোল্ডারে Terminal খুলে চালান:
   ```bash
   pip3 install -r requirements.txt && python3 tools/get_youtube_token.py ~/Downloads/client_secret_XXXX.json
   ```
   ব্রাউজার খুলবে। চ্যানেলের অ্যাকাউন্ট বেছে অনুমতি দিন ("Google hasn't verified this app" দেখালে **Advanced → Go to ... (unsafe)** চাপুন, কারণ অ্যাপটা আপনার নিজের)।
6. যে তিনটা মান দেখাবে, সেগুলো GitHub Secret হিসেবে যোগ করুন: `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`।
7. audit-এর আবেদন: <https://support.google.com/youtube/contact/yt_api_form>

---

## ইচ্ছেমতো বদলানো (ঐচ্ছিক)

repo-তে **Settings → Secrets and variables → Actions → Variables** ট্যাবে যোগ করুন:

| নাম | কী করে | ডিফল্ট |
|---|---|---|
| `SLOTS` | কখন কখন স্ক্রিপ্ট আসবে | `09:00,15:00,21:00` |
| `TIMEZONE` | সময় অঞ্চল | `Asia/Dhaka` |
| `GEMINI_MODEL` | কোন Gemini মডেল দিয়ে লিখবে | খালি রাখলে সবচেয়ে নতুন Flash মডেল নিজে বেছে নেয় |
| `YT_PRIVACY` | `public`, `unlisted` বা `private` | `public` |
| `MUSIC` | পেছনের music বন্ধ করতে `off` লিখুন | চালু |
| `MUSIC_DB` | music-এর জোর: জোরে `-3`, আস্তে `-10` | `-6` |
| `STYLE` | ভিডিওর ধরন: `animated` (আঁকা animation, বড় সংখ্যা, শব্দ ধরে সাবটাইটেল) বা `slideshow` (NASA-র ছবি) | `animated` |
| `CHANNEL_NAME` | কোণের লোগোর পাশে চ্যানেলের নাম | (খালি) |
| `SFX_DB` | sound effect-এর জোর: জোরে `-2`, আস্তে `-12`, বন্ধ `-60` | `-5` |
| `VOICE_ROOM` | voice-এ খুব হালকা প্রতিধ্বনি; বন্ধ করতে `off` | `on` |
| `VOICE_COMPARE` | প্রতিটা ভিডিওর সাথে voice-এর আগে/পরে অডিও পাঠানো; বন্ধ করতে `off` | `on` |
| `WHISPER_MODEL` | সাবটাইটেলের সময় মেলাতে speech recognition (যেমন `large-v3`); খালি থাকলে voice-এর বিরতি মেপে মেলানো হয় | (খালি) |

---

## সমস্যা হলে

- **কিছুই আসছে না:** Actions ট্যাবে সর্বশেষ run খুলে লাল ❌ চিহ্ন দেওয়া ধাপটা দেখুন। Secrets-এর নাম আর মান ঠিক আছে কিনা মিলিয়ে নিন।
- **"Gemini error 404":** `GEMINI_MODEL` variable-এ দেওয়া মডেলের নাম পুরোনো হয়ে গেছে। variable-টা মুছে দিন, এজেন্ট নিজেই নতুন মডেল বেছে নেবে।
- **state.json push করতে পারছে না:** Settings → Actions → General → Workflow permissions → **Read and write permissions** বেছে Save করুন।
- **GitHub ইমেইলে বলছে workflow বন্ধ হয়ে গেছে:** Actions ট্যাবে গিয়ে আবার **Enable** চাপুন।
