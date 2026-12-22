import os
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
NEWS_API_URL = os.environ.get("NEWS_API_URL", "").strip()
TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

FLAGS = {
    "USD": "🇺🇸",
    "USA": "🇺🇸",
    "EUR": "🇪🇺",
    "GBP": "🇬🇧",
    "JPY": "🇯🇵",
    "CAD": "🇨🇦",
    "AUD": "🇦🇺",
    "CHF": "🇨🇭",
    "CNY": "🇨🇳",
}


def send_message(text: str) -> None:
    resp = requests.post(
        TELEGRAM_URL,
        json={"chat_id": CHAT_ID, "text": text, "disable_web_page_preview": True},
        timeout=20,
    )
    resp.raise_for_status()


def format_alert(currency: str = "USD", minutes: int = 5) -> str:
    return (
        f"🚨 USD News Alert 🇺🇸\n"
        f"⏳ US Dollar ({currency}) news is coming in {minutes} minutes. Stay ready! 📊"
    )


def detect_flag(item: dict) -> str:
    if item.get("flag"):
        return str(item["flag"])
    code = str(item.get("currency") or item.get("country") or "USD").upper().strip()
    return FLAGS.get(code, "🏳️")


def format_news(item: dict) -> str:
    country = item.get("country") or item.get("currency") or "USA"
    flag = detect_flag(item)
    title = item.get("title") or item.get("event") or "Economic Release"
    previous = item.get("previous") or "N/A"
    forecast = item.get("forecast") or "N/A"
    actual = item.get("actual") or "N/A"
    result = item.get("result") or item.get("impact") or "Pending"

    return (
        f"⚡ Just released:\n\n"
        f"📍 {country} - {flag}\n"
        f"🗞️ {title}\n\n"
        f"🔹 Previous: {previous}\n"
        f"🔸 Forecast: {forecast}\n"
        f"📉 Actual: {actual}\n\n"
        f"🧭 Result: {result}\n"
        f"@asdforexgold"
    )


def fetch_news() -> list[dict]:
    if not NEWS_API_URL:
        return []
    resp = requests.get(NEWS_API_URL, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("items", "data", "news", "events"):
            if isinstance(data.get(key), list):
                return data[key]
    return []


def main() -> None:
    items = fetch_news()
    if not items:
        send_message(format_alert())
        return

    for item in items:
        if not isinstance(item, dict):
            continue
        if item.get("stage") == "pre_alert":
            send_message(format_alert(item.get("currency", "USD"), item.get("minutes", 5)))
        else:
            send_message(format_news(item))


if __name__ == "__main__":
    main()
