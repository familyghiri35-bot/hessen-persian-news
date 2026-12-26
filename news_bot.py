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
    ("هسن و فرانکفورت", "https://www.hessenschau.de/index.rss", 2),
    ("آلمان", "https://www.tagesschau.de/inland/index~rss2.xml", 2),
    ("ایران", "https://rss.dw.com/xml/rss-fa-all", 1),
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
    state["sent_links"] = state.get("sent_links", [])[-300:]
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
        "
