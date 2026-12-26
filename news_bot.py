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
