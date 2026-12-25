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

RSS_FEEDS = [
    ("هسن و فرانکفورت", "https://www.hessenschau.de/index.rss"),
    ("آلمان", "https://www.tagesschau.de/xml/rss2/"),
    ("ایران و ایرانیان", "https://rss.dw.com/xml/rss-fa-all"),
]

GEMINI_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
]


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"last_weather_date": "", "sent_links": []}


def save_state(state):
    state["sent_links"] = state.get("sent_links", [])[-200:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def send_telegram(text):
    if not TOKEN or not CHAT_ID:
        print("Missing Telegram token or chat id.")
        return False
    url = "https://api.telegram.org/bot" + TOKEN + "/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }
    data = json.dumps(payload).encode("utf-8")
    hdrs = {"Content-Type": "application/json"}
    req = urllib.request.Request(url, data=data, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status == 200
    except Exception as e:
        print(f"Telegram error: {e}")
        return False


def call_gemini(prompt):
    if not API_KEY:
        print("Missing GEMINI_API_KEY.")
        return None
    base = "https://generativelanguage.googleapis.com/v1beta/models/"
    for model in GEMINI_MODELS:
        url = base + model + ":generateContent?key=" + API_KEY
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        data = json.dumps(payload).encode("utf-8")
        hdrs = {"Content-Type": "application/json"}
        req = urllib.request.Request(url, data=data, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                raw = resp.read().decode("utf-8")
                result = json.loads(raw)
                cands = result.get("candidates", [])
                if cands:
                    parts = cands[0].get("content", {}).get("parts", [])
                    if parts:
                        return parts[0].get("text", "").strip()
        except Exception as e:
            print(f"Gemini error ({model}): {e}")
            continue
    return None


def fetch_weather():
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=50.1109&longitude=8.6821"
        "&daily=weather_code,temperature_2m_max,"
        "temperature_2m_min,precipitation_probability_max"
        "&timezone=Europe%2FBerlin&forecast_days=1"
    )
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            data = json.loads(raw)
    except Exception as e:
        print(f"Weather error: {e}")
        return None

    daily = data.get("daily", {})
    t_max = daily.get("temperature_2m_max", [None])[0]
    t_min = daily.get("temperature_2m_min", [None])[0]
    rain = daily.get("precipitation_probability_max", [0])[0]
    w_code = daily.get("weather_code", [0])[0]

    prompt = (
        "یک گزارش هواشناسی کوتاه، شیک و فارسی برای امروز "
        "فرانکفورت و ایالت هسن آلمان بنویس.\n"
        f"بیشینه دما: {t_max} درجه\n"
        f"کمینه دما: {t_min} درجه\n"
        f"احتمال بارش: {rain} درصد\n"
        f"کد وضعیت هوا (WMO): {w_code}\n"
        "فقط متن آماده انتشار در تلگرام را بنویس و در پایان بگذار:\n"
        "@HessenPersian"
    )
    return call_gemini(prompt)


def fetch_rss(feed_url):
    items = []
    hdrs = {"User-Agent": "Mozilla/5.0"}
    try:
        req = urllib.request.Request(feed_url, headers=hdrs)
        with urllib.request.urlopen(req, timeout=20) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        for item in root.findall(".//item")[:8]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = (item.findtext("description") or "").strip()
            if title and link:
                items.append({"title": title, "link": link, "desc": desc})
    except Exception as e:
        print(f"RSS error ({feed_url}): {e}")
    return items


def process_news(state):
    sent_links = set(state.get("sent_links", []))
    sent_count = 0
    max_per_run = 3

    for cat, feed_url in RSS_FEEDS:
        if sent_count >= max_per_run:
            break
        items = fetch_rss(feed_url)
        print(f"Fetched {len(items)} items from {cat}")
        cat_sent = False

        for item in items:
            if cat_sent or sent_count >= max_per_run:
                break
            link = item["link"]
            if link in sent_links:
                continue

            prompt = (
                f"تو سردبیر کانال خبری فارسی‌زبان ایرانیان هسن هستی.\n"
                f"دسته خبر: {cat}\n"
                f"عنوان: {item['title']}\n"
                f"خلاصه: {item['desc']}\n\n"
                "این خبر را در ۳ تا ۴ خط کوتاه، دقیق و روان به فارسی "
                "بنویس (یک تیتر کوتاه با ایموجی مناسب در خط اول بگذار).\n"
                "فقط اگر خبر کاملاً ورزشی یا تبلیغاتی است، "
                "تنها کلمه SKIP را بنویس."
            )

            summary = call_gemini(prompt)
            if not summary or summary.strip().upper() == "SKIP":
                print(f"Skipped ({cat}): {item['title']}")
                sent_links.add(link)
                continue

            msg = (
                f"{summary}\n\n"
                f'🔗 <a href="{link}">مشاهده منبع خبر</a>\n'
                f"📣 @HessenPersian"
            )
            if send_telegram(msg):
                print(f"Sent ({cat}): {item['title']}")
                sent_links.add(link)
                sent_count += 1
                cat_sent = True

    state["sent_links"] = list(sent_links)


def main():
    print("Bot started...")
    state = load_state()
    now = datetime.now(ZoneInfo("Europe/Berlin"))
    today = now.strftime("%Y-%m-%d")
    hour = now.hour

    if 6 <= hour <= 9 and state.get("last_weather_date") != today:
        w_text = fetch_weather()
        if w_text and send_telegram(w_text):
            print("Daily morning weather sent.")
            state["last_weather_date"] = today
    else:
        print(f"Weather skipped (hour={hour}).")

    process_news(state)
    save_state(state)
    print("Bot finished.")


if __name__ == "__main__":
    main()
