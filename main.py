import os
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ["CHAT_ID"]
NEWS_API_URL = os.environ.get("NEWS_API_URL", "").strip()
ONLY_HIGH_IMPACT = os.environ.get("ONLY_HIGH_IMPACT", "true").strip().lower() in ("1", "true", "yes")
TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

FLAGS = {
    "USD": "🇺🇸",
    "USA": "🇺🇸",
}

USD_ALIASES = {"USD", "USA", "US", "UNITED STATES", "AMERICA"}
HIGH_IMPACTS = {"HIGH", "RED", "3", "STRONG", "MAJOR"}

ALLOWED_KEYWORDS = (
    "cpi",
    "consumer price",
    "nfp",
    "non-farm",
    "nonfarm",
    "payroll",
    "ppi",
    "producer price",
    "fomc",
    "fed",
    "federal reserve",
    "powell",
    "interest rate",
    "rate decision",
    "unemployment",
    "jobless",
    "initial claims",
    "continuing claims",
    "employment",
    "jolts",
    "adp",
    "housing",
    "home sales",
    "building permits",
    "housing starts",
    "oil",
    "crude",
    "eia",
    "inventories",
    "petroleum",
)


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
    return FLAGS.get(code, "🇺🇸")


def is_usd_news(item: dict) -> bool:
    raw = f"{item.get('currency', '')} {item.get('country', '')}".upper()
    tokens = {t.strip() for t in raw.replace("-", " ").replace("/", " ").split() if t.strip()}
    return bool(tokens & USD_ALIASES)


def is_high_impact(item: dict) -> bool:
    if not ONLY_HIGH_IMPACT:
        return True
    impact = str(item.get("impact") or item.get("importance") or item.get("severity") or "").upper().strip()
    if not impact:
        return True
    return impact in HIGH_IMPACTS or "HIGH" in impact or "RED" in impact


def matches_topics(item: dict) -> bool:
    title = str(item.get("title") or item.get("event") or item.get("name") or "").lower()
    return any(kw in title for kw in ALLOWED_KEYWORDS)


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

    filtered = [
        item for item in items
        if isinstance(item, dict)
        and is_usd_news(item)
        and is_high_impact(item)
        and matches_topics(item)
    ]

    for item in filtered:
        if item.get("stage") == "pre_alert":
            send_message(format_alert(item.get("currency", "USD"), item.get("minutes", 5)))
        else:
            send_message(format_news(item))

    if not filtered:
        send_message("ℹ️ No matching USD high-impact news right now. @asdforexgold")


if __name__ == "__main__":
    main()
