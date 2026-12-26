import os
import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from zoneinfo import ZoneInfo

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "@HessenPersian").strip()
API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
STATE_FILE = "bot_state.json"

RSS_PLAN = [
    ("Hessen", "https://www.hessenschau.de/index.rss", 2),
    ("Germany", "https://www.tagesschau.de/inland/index~rss2.xml", 2),
    ("Iran", "https://rss.dw.com/xml/rss-fa-all", 1),
]
MODELS = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"last_weather_date": "", "sent_links": []}


def save_state(state):
    state["sent_links"] = state.get("sent_links", [])[-300:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def post_json(url, payload, timeout=25):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8")


def send_telegram(text):
    if not TOKEN or not CHAT_ID:
        return False
    url = "https://api.telegram.org/bot" + TOKEN + "/sendMessage"
    payload = {"chat_id": CHAT_ID, "text": text, "parse_mode": "HTML"}
    try:
        status, _ = post_json(url, payload, 20)
        return status == 200
    except Exception as e:
        print("TG error:", e)
        return False


def call_gemini(prompt):
    if not API_KEY:
        return None
    base = "https://generativelanguage.googleapis.com/v1beta/models/"
    payload = {"contents": [{"parts": [{"text": prompt}]}]}
    for m in MODELS:
        url = base + m + ":generateContent?key=" + API_KEY
        try:
            _, raw = post_json(url, payload, 30)
            res = json.loads(raw)
            return res["candidates"][0]["content"]["parts"][0]["text"].strip()
        except Exception as e:
            print("Gemini error:", m, e)
    return None


def fetch_weather():
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=50.1109&longitude=8.6821"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
        "precipitation_probability_max&timezone=Europe%2FBerlin&forecast_days=1"
    )
    try:
        with urllib.request.urlopen(url, timeout=15) as r:
            d = json.loads(r.read().decode("utf-8"))["daily"]
    except Exception as e:
        print("Weather error:", e)
        return None
    tmax = d["temperature_2m_max"][0]
    tmin = d["temperature_2m_min"][0]
    rain = d["precipitation_probability_max"][0]
    code = d["weather_code"][0]
    p = (
        "Write a short, neat Telegram weather report IN PERSIAN for today in "
        "Frankfurt and Hessen, Germany.\n"
        f"Max temp: {tmax} C | Min temp: {tmin} C\n"
        f"Rain chance: {rain}% | WMO code: {code}\n"
        "End the message with: @HessenPersian"
    )
    return call_gemini(p)


def fetch_rss(url):
    out = []
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            root = ET.fromstring(r.read())
        for item in root.findall(".//item")[:12]:
            t = (item.findtext("title") or "").strip()
            l = (item.findtext("link") or "").strip()
            ds = (item.findtext("description") or "").strip()
            if t and l:
                out.append((t, l, ds))
    except Exception as e:
        print("RSS error:", url, e)
    return out


def make_prompt(cat, title, desc):
    rules = {
        "Hessen": (
            "If this news is about Hessen or Frankfurt (transit, local laws, "
            "important events), write a 3-line summary IN PERSIAN with a short "
            "emoji headline on the first line. Otherwise reply only SKIP."
        ),
        "Germany": (
            "If this news is about important domestic laws, economy, migration, "
            "or major events INSIDE Germany, write a 3-line summary IN PERSIAN "
            "with a short emoji headline on the first line. For sports or other "
            "countries (like Chile), reply only SKIP."
        ),
        "Iran": (
            "If this news is a very important political, economic, or social "
            "news about Iran, write a 3-line summary IN PERSIAN with a short "
            "emoji headline on the first line. Otherwise reply only SKIP."
        ),
    }
    return f"Category: {cat}\nTitle: {title}\nSummary: {desc}\n\n{rules[cat]}"


def main():
    state = load_state()
    now = datetime.now(ZoneInfo("Europe/Berlin"))
    today = now.strftime("%Y-%m-%d")
    if 6 <= now.hour <= 10 and state.get("last_weather_date") != today:
        w = fetch_weather()
        if w and send_telegram(w):
            state["last_weather_date"] = today

    sent = list(state.get("sent_links", []))
    for cat, url, quota in RSS_PLAN:
        n = 0
        for title, link, desc in fetch_rss(url):
            if n >= quota:
                break
            if link in sent:
                continue
            txt = call_gemini(make_prompt(cat, title, desc))
            if not txt:
                continue
            if "SKIP" in txt.upper():
                sent.append(link)
                continue
            msg = f'{txt}\n\n<a href="{link}">Source</a>\n@HessenPersian'
            if send_telegram(msg):
                sent.append(link)
                n += 1

    state["sent_links"] = sent
    save_state(state)


if __name__ == "__main__":
    main()
