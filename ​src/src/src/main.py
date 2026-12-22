import json
import os
from datetime import datetime, timezone
from dateutil import parser
import requests

from analyzer import is_gold_relevant, analyze_gold_driver
from card_generator import generate_square_news_card
from telegram_sender import send_photo, send_text

STATE_FILE = "state/sent_events.json"
BRAND_NAME = "ASAD Forex Gold Bot"


def load_state() -> dict:
    if not os.path.exists(STATE_FILE):
        return {"pre_sent": [], "result_sent": []}
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_state(state: dict):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def fetch_events(api_url: str) -> list[dict]:
    if not api_url:
        return []
    r = requests.get(api_url, timeout=30)
    r.raise_for_status()
    data = r.json()
    return data if isinstance(data, list) else data.get("events", [])


def main():
    token = os.environ.get("BOT_TOKEN", "").strip()
    chat_id = os.environ.get("CHAT_ID", "").strip()
    api_url = os.environ.get("NEWS_API_URL", "").strip()

    state = load_state()
    events = fetch_events(api_url)
    now = datetime.now(timezone.utc)

    for ev in events:
        relevant, driver = is_gold_relevant(ev)
        if not relevant:
            continue

        title = str(ev.get("title", "Economic Event"))
        date_str = str(ev.get("date", ""))
        forecast = str(ev.get("forecast", "-"))
        previous = str(ev.get("previous", "-"))
        actual = ev.get("actual")
        impact = str(ev.get("impact", "HIGH")).upper()

        try:
            ev_time = parser.isoparse(date_str).astimezone(timezone.utc)
        except Exception:
            continue

        event_id = f"{title}_{date_str}"
        diff_minutes = (ev_time - now).total_seconds() / 60.0

        # المرحلة 1: بطاقة قبل الخبر بـ 15 دقيقة
        if 0 < diff_minutes <= 15 and event_id not in state["pre_sent"]:
            img_path = "out_card.png"
            flag_path = "assets/flags/US.png" if driver == "USD" else None
            generate_square_news_card(
                output_path=img_path,
                brand_name=BRAND_NAME,
                title=title,
                subtitle="XAU/USD • USD & Energy Impact Alert",
                time_gmt=ev_time.strftime("%H:%M"),
                forecast=forecast,
                previous=previous,
                impact=f"{impact} IMPACT",
                minutes_left=max(1, int(round(diff_minutes))),
                flag_path=flag_path,
                logo_path="assets/logo.png",
            )
            caption = (
                f"<b>{BRAND_NAME}</b>\n"
                f"📌 <b>{title}</b>\n"
                f"🕒 Time (UTC): {ev_time.strftime('%Y-%m-%d %H:%M')}\n"
                f"Forecast: {forecast} | Previous: {previous}\n"
                f"⚠️ High volatility expected on XAU/USD."
            )
            if token and chat_id:
                send_photo(token, chat_id, img_path, caption)
            state["pre_sent"].append(event_id)

        # المرحلة 2: ملخص نصي فور صدور النتيجة
        if diff_minutes <= 0 and actual not in (None, "") and event_id not in state["result_sent"]:
            analysis = analyze_gold_driver(title, driver, forecast, previous, actual)
            msg = (
                f"{BRAND_NAME} — Release Update\n"
                f"• Event: {title}\n"
                f"• Actual: {actual} | Forecast: {forecast} | Previous: {previous}\n"
                f"• XAU/USD View: {analysis['summary']}\n"
                f"• Risk Disclaimer: Educational market update only, not financial advice."
            )
            if token and chat_id:
                send_text(token, chat_id, msg)
            state["result_sent"].append(event_id)

    save_state(state)


if __name__ == "__main__":
    main()
