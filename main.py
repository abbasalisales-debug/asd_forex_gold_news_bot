import json
import os
import re
from datetime import datetime, timezone
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ.get("CHAT_ID", "").strip()
AR_CHAT_ID = os.environ.get("AR_CHAT_ID", "").strip()
NEWS_API_URL = os.environ.get("NEWS_API_URL", "").strip()
ONLY_HIGH_IMPACT = os.environ.get("ONLY_HIGH_IMPACT", "true").strip().lower() in ("1", "true", "yes")
ALERT_MINUTES = int(os.environ.get("ALERT_MINUTES", "5"))
ALERT_WINDOW = int(os.environ.get("ALERT_WINDOW", "2"))  # يقبل 3 إلى 7 دقائق حول 5 دقائق
STATE_FILE = os.environ.get("STATE_FILE", "sent_state.json")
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

OIL_KEYWORDS = ("oil", "crude", "eia", "inventories", "petroleum")
INVERSE_KEYWORDS = ("unemployment", "jobless", "initial claims", "continuing claims")


def load_state() -> dict:
    if not os.path.exists(STATE_FILE):
        return {"sent": []}
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("sent"), list):
                return data
    except Exception:
        pass
    return {"sent": []}


def save_state(state: dict) -> None:
    state["sent"] = state["sent"][-1000:]
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def parse_number(value) -> float | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.upper() in ("N/A", "NA", "-", "NONE", "PENDING", "غير متوفر"):
        return None
    match = re.search(r"[-+]?\d+(?:[.,]\d+)?", text.replace(",", ""))
    if not match:
        return None
    num_str = match.group(0)
    multiplier = 1.0
    lower = text.lower()
    if "k" in lower and "%" not in lower:
        multiplier = 1_000.0
    elif "m" in lower and "%" not in lower:
        multiplier = 1_000_000.0
    elif "b" in lower and "%" not in lower:
        multiplier = 1_000_000_000.0
    try:
        return float(num_str) * multiplier
    except ValueError:
        return None


def parse_event_time(item: dict) -> datetime | None:
    for key in ("timestamp", "time_utc", "datetime", "date", "time", "start_time"):
        val = item.get(key)
        if not val:
            continue
        s = str(val).strip().replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(s)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def event_key(item: dict) -> str:
    title = str(item.get("title") or item.get("event") or item.get("name") or "").strip().lower()
    dt = parse_event_time(item)
    t_str = dt.isoformat() if dt else str(item.get("date") or item.get("time") or "")
    return f"{title}|{t_str}"


def has_actual_release(item: dict) -> bool:
    return parse_number(item.get("actual")) is not None


def evaluate_item(item: dict) -> tuple[str, str, str, str] | None:
    title = str(item.get("title") or item.get("event") or item.get("name") or "").lower()
    actual = parse_number(item.get("actual"))
    forecast = parse_number(item.get("forecast"))
    previous = parse_number(item.get("previous"))

    if actual is None:
        return None

    benchmark = forecast if forecast is not None else previous
    is_oil = any(k in title for k in OIL_KEYWORDS)

    if is_oil:
        note_en = "Inventory drop is bullish, build is bearish for oil."
        note_ar = "نقص بالمخزون إيجابي، زيادة بالمخزون سلبي للنفط."
        if benchmark is None:
            return None
        diff = actual - benchmark
        if abs(diff) < 1e-9:
            return ("Neutral for US Oil .. 🇺🇸🛢", "محايد لأسعار النفط الأمريكي .. 🇺🇸🛢", note_en, note_ar)
        if diff < 0:
            return ("Positive for US Oil prices .. 🇺🇸🛢", "إيجابي لأسعار النفط الأمريكي .. 🇺🇸🛢", note_en, note_ar)
        return ("Negative for US Oil prices .. 🇺🇸🛢", "سلبي لأسعار النفط الأمريكي .. 🇺🇸🛢", note_en, note_ar)

    note_en = "Higher/stronger USD data pressures Gold; softer data supports Gold."
    note_ar = "قوة بيانات الدولار تضغط على الذهب، وضعفها يدعم الذهب."
    if benchmark is None:
        return None

    diff = actual - benchmark
    if abs(diff) < 1e-9:
        return ("Neutral USD / Gold .. 🇺🇸", "محايدة للدولار والذهب .. 🇺🇸", note_en, note_ar)

    is_inverse = any(k in title for k in INVERSE_KEYWORDS)
    usd_positive = (diff < 0) if is_inverse else (diff > 0)
    if usd_positive:
        return ("Positive USD / Negative Gold .. 🇺🇸", "إيجابية للدولار / سلبي للذهب .. 🇺🇸", note_en, note_ar)
    return ("Negative USD / Positive Gold .. 🇺🇸", "سلبي للدولار / إيجابي للذهب .. 🇺🇸", note_en, note_ar)


def send_message(chat_id: str, text: str) -> None:
    if not chat_id:
        return
    resp = requests.post(
        TELEGRAM_URL,
        json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
        timeout=20,
    )
    resp.raise_for_status()


def format_alert(title: str = "Important US Dollar news", minutes: int = 5) -> str:
    return (
        f"🟥 Alert :\n"
        f"⭕ USA - 🇺🇸\n"
        f"⬅️ {title} in {minutes} minutes from now ..\n"
        f"@asdforexgold"
    )


def format_alert_ar(title: str = "أخبار دولار المهم", minutes: int = 5) -> str:
    return (
        f"🟥 تنبيه الآن :\n"
        f"⭕ أمريكا - 🇺🇸\n"
        f"⬅️ {title} بعد {minutes} دقائق من الان ..\n"
        f"@asdforexgold_Arabic"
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


def format_news(item: dict, evaluation: tuple[str, str, str, str]) -> str:
    country = item.get("country") or item.get("currency") or "USA"
    flag = detect_flag(item)
    title = item.get("title") or item.get("event") or "Economic Release"
    previous = item.get("previous") or "N/A"
    forecast = item.get("forecast") or "N/A"
    actual = item.get("actual")
    result_en, _, note_en, _ = evaluation

    return (
        f"🟥 Just released :\n\n"
        f"⭕ {country} - {flag}\n"
        f"⬅️ {title}\n\n"
        f"▪️ Previous : {previous}\n"
        f"▪️ Forecast : {forecast}\n"
        f"▫️ Actual : {actual}\n\n"
        f"👈 Result : {result_en}\n\n"
        f"💡 Note :\n"
        f"- {note_en}\n"
        f"@asdforexgold"
    )


def format_news_ar(item: dict, evaluation: tuple[str, str, str, str]) -> str:
    country = item.get("country") or item.get("currency") or "أمريكا"
    flag = detect_flag(item)
    title = item.get("title") or item.get("event") or "بيان اقتصادي"
    previous = item.get("previous") or "غير متوفر"
    forecast = item.get("forecast") or "غير متوفر"
    actual = item.get("actual")
    _, result_ar, _, note_ar = evaluation

    return (
        f"🟥 صدر الآن :\n\n"
        f"⭕ {country} - {flag}\n"
        f"⬅️ {title}\n\n"
        f"▪️ السابق : {previous}\n"
        f"▪️ التقدير : {forecast}\n"
        f"▫️ الحالي : {actual}\n\n"
        f"👈 النتيجة : {result_ar}\n\n"
        f"💡 ملاحظة :\n"
        f"- {note_ar}\n"
        f"@asdforexgold_Arabic"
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
        return

    state = load_state()
    sent_set = set(state["sent"])
    now = datetime.now(timezone.utc)
    changed = False

    filtered = [
        item for item in items
        if isinstance(item, dict)
        and is_usd_news(item)
        and is_high_impact(item)
        and matches_topics(item)
    ]

    for item in filtered:
        key = event_key(item)
        title_en = str(item.get("title") or item.get("event") or "Important US Dollar news")
        title_ar = str(item.get("title_ar") or item.get("title") or "أخبار دولار المهم")
        event_dt = parse_event_time(item)

        # 1) تنبيه قبل الخبر بـ 5 دقائق
        pre_key = f"pre:{key}"
        if event_dt is not None and pre_key not in sent_set:
            minutes_left = (event_dt - now).total_seconds() / 60.0
            if (ALERT_MINUTES - ALERT_WINDOW) <= minutes_left <= (ALERT_MINUTES + ALERT_WINDOW):
                send_message(CHAT_ID, format_alert(title_en, ALERT_MINUTES))
                send_message(AR_CHAT_ID, format_alert_ar(title_ar, ALERT_MINUTES))
                sent_set.add(pre_key)
                state["sent"].append(pre_key)
                changed = True

        # 2) رسالة الصدور بعد توفر الرقم الفعلي فقط
        rel_key = f"rel:{key}"
        if rel_key not in sent_set and has_actual_release(item):
            evaluation = evaluate_item(item)
            if evaluation is not None:
                send_message(CHAT_ID, format_news(item, evaluation))
                send_message(AR_CHAT_ID, format_news_ar(item, evaluation))
                sent_set.add(rel_key)
                state["sent"].append(rel_key)
                changed = True

    if changed:
        save_state(state)


if __name__ == "__main__":
    main()
