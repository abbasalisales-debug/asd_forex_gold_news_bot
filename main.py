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
    return bool(tokens & USD
