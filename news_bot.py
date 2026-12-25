import os
import json
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "@HessenPersian").strip()
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()

STATE_FILE = "bot_state.json"

RSS_FEEDS = [
    "https://www.hessenschau.de/index.rss",      # اخبار هسن و فرانکفورت
    "https://www.tagesschau.de/xml/rss2/",       # اخبار سراسری آلمان
    "https://rss.dw.com/xml/rss-fa-all",         # دویچه وله فارسی (ایران و آلمان)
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


def send_telegram_message(text):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Error: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID is missing.")
        return False

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status == 200
    except Exception as e:
        print(f"Telegram send error: {e}")
        return False


def call_gemini(prompt):
    if not GEMINI_API_KEY:
        print("Error: GEMINI_API_KEY is missing.")
        return None

    for model in GEMINI_MODELS:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={GEMINI_API_KEY}"
        )
        payload = {"contents": [{"parts": [{"text": prompt}]}]}
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                candidates = result.get("candidates", [])
                if candidates:
                    return (
                        candidates[0]
                        .get("content", {})
                        .get("parts", [{}])[0]
                        .get("text", "")
                        .strip()
                    )
        except Exception as e:
            print(f"Gemini error with {model}: {e}")
            continue
    return None


def fetch_dwd_weather():
    url = (
        "https://api.open-meteo.com/v1/forecast?"
        "latitude=50.1109&longitude=8.6821"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
        "precipitation_probability_max&timezone=Europe%2FBerlin&forecast_days=1"
    )
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"Weather fetch error: {e}")
        return None

    daily = data.get("daily", {})
    t_max = daily.get("temperature_2m_max", [None])[0]
    t_min = daily.get("temperature_2m_min", [None])[0]
    rain = daily.get("precipitation_probability_max", [0])[0]
    w_code = daily.get("weather_code", [0])[0]

    prompt = (
        f"یک گزارش هواشناسی بسیار کوتاه، شیک و فارسی برای امروز شهر فرانکفورت "
        f"و ایالت هسن آلمان بنویس.\n"
        f"اطلاعات: بیشینه دما {t_max} درجه، کمینه دما {t_min} درجه، "
        f"احتمال بارش {rain} درصد، کد وضعیت هوا (WMO): {w_code}.\n"
        f"فقط متن آماده انتشار در تلگرام را برگردان و در پایان بنویس:\n"
        f"@HessenPersian"
    )
    return call_gemini(prompt)


def fetch_rss_items(feed_url):
    items = []
    try:
        req = urllib.request.Request(
            feed_url, headers={"User-Agent": "Mozilla/5.0"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        for item in root.findall(".//item")[:5]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = (item.findtext("description") or "").strip()
            if title and link:
                items.append({"title": title, "link": link, "desc": desc})
    except Exception as e:
        print(f"RSS error ({feed_url}): {e}")
    return items


def process_important_news(state):
    sent_links = set(state.get("sent_links", []))
    sent_count = 0
    max_news_per_run = 2  # حداکثر ۲ خبر مهم در هر اجرا

    for feed_url in RSS_FEEDS:
        if sent_count >= max_news_per_run:
            break

        for item in fetch_rss_items(feed_url):
            if sent_count >= max_news_per_run:
                break

            link = item["link"]
            if link in sent_links:
                continue

            prompt = (
                "تو سردبیر یک کانال خبری فارسی‌زبان برای ایرانیان مقیم ایالت هسن آلمان هستی.\n"
                "این خبر را بررسی کن:\n"
                f"عنوان: {item['title']}\n"
                f"خلاصه: {item['desc']}\n\n"
                "قانون بسیار مهم:\n"
                "فقط اگر این خبر واقعاً مهم، عمومی و کاربردی است — شامل: تغییر قوانین، خدمات آنلاین، "
                "دیجیتال و بانکی در آلمان، حمل‌ونقل و اعتصاب‌ها، هشدارهای جدی، رویدادهای بزرگ فرانکفورت و هسن، "
                "اخبار مهم اقتصادی و مهاجرتی، و همچنین اخبار مهم ایران یا جشن‌ها، مراسم و رویدادهای مرتبط با ایرانیان — "
                "آن را در ۳ تا ۴ خط کوتاه، دقیق و روان به فارسی بنویس (اگر متن اصلی فارسی است، همان را شیک و خلاصه بازنویسی کن).\n"
                "اگر خبر کم‌اهمیت، حوادث جزئی، ورزشی غیرمهم، یا تبلیغاتی است، "
                "فقط و فقط کلمه SKIP را بنویس و هیچ متن دیگری تولید نکن."
            )

            summary = call_gemini(prompt)
            if not summary or "SKIP" in summary.upper():
                print(f"Skipped (not important): {item['title']}")
                sent_links.add(link)
                continue

            message = (
                f"{summary}\n\n"
                f'🔗 <a href="{link}">مشاهده منبع خبر</a>\n'
                f"📣 @HessenPersian"
            )
            if send_telegram_message(message):
                print(f"Sent important news: {item['title']}")
                sent_links.add(link)
                sent_count += 1

    state["sent_links"] = list(sent_links)


def main():
    state = load_state()
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if state.get("last_weather_date") != today_str:
        weather_text = fetch_dwd_weather()
        if weather_text and send_telegram_message(weather_text):
            print("Daily weather sent successfully.")
            state["last_weather_date"] = today_str
    else:
        print("Weather already sent today. Skipping.")

    process_important_news(state)
    save_state(state)


if __name__ == "__main__":
    main()
