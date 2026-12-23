import json
import os
from datetime import datetime, timezone
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ.get("CHAT_ID", "").strip()
AR_CHAT_ID = os.environ.get("AR_CHAT_ID", "").strip()
NEWS_API_URL = os.environ.get("NEWS_API_URL", "").strip()
TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"


def send_debug(chat_id: str, text: str) -> None:
    if not chat_id:
        print("SKIP chat_id empty")
        return
    r = requests.post(
        TELEGRAM_URL,
        json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
        timeout=20,
    )
    print(f"TG {chat_id} -> {r.status_code} | {r.text[:200]}")


def main() -> None:
    now = datetime.now(timezone.utc)
    print("UTC:", now.isoformat())
    r = requests.get(
        NEWS_API_URL,
        headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        timeout=20,
    )
    print("API:", r.status_code)
    items = r.json() if r.status_code == 200 else []
    for it in items:
        if not isinstance(it, dict):
            continue
        title = str(it.get("title") or "")
        cur = str(it.get("currency") or "")
        if cur.upper() == "USD" and any(k in title.lower() for k in ("oil", "crude", "cpi", "gdp", "pce", "claim", "fomc", "nfp")):
            print(f"ITEM | {title} | date={it.get('date')} | actual={it.get('actual')}")


if __name__ == "__main__":
    main()
