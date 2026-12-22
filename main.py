import os
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
NEWS_API_URL = os.environ.get("NEWS_API_URL", "").strip()
TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"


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


def format_news(item: dict) -> str:
    return (
        f"⚡ Just released:\n\n"
        f"📍 {item['country']} - {item['flag']}\n"
        f"🗞️ {item['title']}\n\n"
        f"🔹 Previous: {item['previous']}\n"
        f"🔸 Forecast: {item['forecast']}\n"
        f"📉 Actual: {item['actual']}\n\n"
        f"🧭 Result: {item['result']}\n"
        f"@asdforexgold"
    )


def fetch_news() -> list[dict]:
    if not NEWS_API_URL:
        return []
    resp = requests.get(NEWS_API_URL, timeout=20)
    resp.raise_for_status()
    data = resp.json()
    return data if isinstance(data, list) else data.get("items", [])


def main() -> None:
    items = fetch_news()
    if not items:
        send_message(format_alert())
        return

    for item in items:
        if item.get("stage") == "pre_alert":
            send_message(format_alert(item.get("currency", "USD"), item.get("minutes", 5)))
        else:
            send_message(format_news(item))


if __name__ == "__main__":
    main()
