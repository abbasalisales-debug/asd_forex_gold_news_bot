import json
import os
import re
from datetime import datetime, timezone
import requests

BOT_TOKEN = os.environ["BOT_TOKEN"]
CHAT_ID = os.environ.get("CHAT_ID", "").strip()
AR_CHAT_ID = os.environ.get("AR_CHAT_ID", "").strip()

NEWS_API_URL = os.environ.get("NEWS_API_URL", "").strip()
ACTUAL_API_URL = os.environ.get("ACTUAL_API_URL", "").strip()
SEND_RELEASE_WITHOUT_ACTUAL = os.environ.get("SEND_RELEASE_WITHOUT_ACTUAL", "false").strip().lower() in ("1", "true", "yes")

ALERT_MINUTES = int(os.environ.get("ALERT_MINUTES", "5"))
ALERT_WINDOW = int(os.environ.get("ALERT_WINDOW", "3"))
RELEASE_GRACE_MINUTES = int(os.environ.get("RELEASE_GRACE_MINUTES", "15"))

STATE_FILE = os.environ.get("STATE_FILE", "sent_state.json")
CACHE_FILE = os.environ.get("CACHE_FILE", "news_cache.json")
CACHE_TTL_MINUTES = int(os.environ.get("CACHE_TTL_MINUTES", "5"))
TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

USD_ALIASES = {"USD", "USA", "US", "UNITED STATES", "AMERICA"}

ALLOWED_KEYWORDS = (
    "cpi", "consumer price", "nfp", "non-farm", "nonfarm", "payroll",
    "ppi", "producer price", "fomc", "fed", "federal reserve", "powell",
    "interest rate", "rate decision", "unemployment", "jobless",
    "initial claims", "continuing claims", "employment", "jolts", "adp",
    "gdp", "gross domestic product", "retail sales", "pmi", "ism",
    "durable goods", "consumer confidence", "pce", "housing",
    "home sales", "building permits", "housing starts",
    "oil", "crude", "eia", "inventories", "petroleum",
)

OIL_KEYWORDS = ("oil", "crude", "eia", "inventories", "petroleum")
INVERSE_KEYWORDS = ("unemployment", "jobless", "initial claims", "continuing claims")

AR_TITLE_MAP = (
    ("initial jobless claims", "معدلات الشكاوى من البطالة"),
    ("unemployment claims", "معدلات الشكاوى من البطالة"),
    ("continuing jobless claims", "طلبات إعانة البطالة المستمرة"),
    ("unemployment rate", "معدل البطالة الأمريكي"),
    ("non-farm", "الوظائف غير الزراعية (NFP)"),
    ("nonfarm", "الوظائف غير الزراعية (NFP)"),
    ("adp", "التغير في وظائف القطاع الخاص (ADP)"),
    ("core cpi", "مؤشر أسعار المستهلك الأساسي (CPI)"),
    ("cpi", "مؤشر أسعار المستهلك (CPI)"),
    ("core ppi", "مؤشر أسعار المنتجين الأساسي (PPI)"),
    ("ppi", "مؤشر أسعار المنتجين (PPI)"),
    ("core pce", "مؤشر نفقات الاستهلاك الشخصي الأساسي (PCE)"),
    ("pce", "مؤشر نفقات الاستهلاك الشخصي (PCE)"),
    ("gdp", "الناتج الإجمالي المحلي"),
    ("gross domestic product", "الناتج الإجمالي المحلي"),
    ("interest rate", "قرار الفائدة الأمريكي"),
    ("rate decision", "قرار الفائدة الأمريكي"),
    ("fomc", "بيان الفيدرالي الأمريكي (FOMC)"),
    ("retail sales", "مبيعات التجزئة الأمريكية"),
    ("ism manufacturing", "مؤشر مديري المشتريات الصناعي (ISM)"),
    ("ism services", "مؤشر مديري المشتريات الخدمي (ISM)"),
    ("crude oil inventories", "مخزون النفط الأمريكي الخام"),
    ("oil inventories", "مخزون النفط الأمريكي الخام"),
    ("building permits", "تصاريح البناء الأمريكية"),
    ("new home sales", "مبيعات المنازل الجديدة"),
    ("existing home sales", "مبيعات المنازل القائمة"),
)


def translate_title_ar(item: dict) -> str:
    if item.get("title_ar"):
        return str(item["title_ar"]).strip()
    raw = str(item.get("title") or item.get("event") or "بيان اقتصادي").strip()
    lower = raw.lower()
    for key, ar_name in AR_TITLE_MAP:
        if key in lower:
            return ar_name
    return raw


def load_json(path: str, default):
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, data) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_state() -> dict:
    data = load_json(STATE_FILE, {"sent": []})
    if isinstance(data, dict) and isinstance(data.get("sent"), list):
        return data
    return {"sent": []}


def save_state(state: dict) -> None:
    state["sent"] = state["sent"][-1500:]
    save_json(STATE_FILE, state)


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


def clean_display_value(value, fallback: str) -> str:
    if value is None:
        return fallback
    text = str(value).strip()
    if not text or text.upper() in ("N/A", "NA", "-", "NONE", "PENDING"):
        return fallback
    return text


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


def evaluate_item(item: dict) -> tuple[str, str]:
    title = str(item.get("title") or item.get("event") or item.get("name") or "").lower()
    actual = parse_number(item.get("actual"))
    forecast = parse_number(item.get("forecast"))
    previous = parse_number(item.get("previous"))
    is_oil = any(k in title for k in OIL_KEYWORDS)

    benchmark = forecast if forecast is not None else previous
    if actual is None or benchmark is None:
        return (
            ("Released for US Oil .. 🇺🇸🛢", "صدر خبر النفط الأمريكي .. 🇺🇸🛢")
            if is_oil
            else ("Released for USD / Gold", "صدر الخبر للدولار والذهب")
        )

    diff = actual - benchmark
    if is_oil:
        if abs(diff) < 1e-9:
            return ("As expected for US Oil prices .. 🇺🇸🛢", "كما هو متوقع لأسعار النفط الأمريكي .. 🇺🇸🛢")
        return (
            ("Positive for US Oil prices .. 🇺🇸🛢", "إيجابي لأسعار النفط الأمريكي .. 🇺🇸🛢")
            if diff < 0
            else ("Negative for US Oil prices .. 🇺🇸🛢", "سلبي لأسعار النفط الأمريكي .. 🇺🇸🛢")
        )

    if abs(diff) < 1e-9:
        return ("As expected for the US Dollar", "كما هو متوقع للدولار الأمريكي")

    is_inverse = any(k in title for k in INVERSE_KEYWORDS)
    usd_positive = (diff < 0) if is_inverse else (diff > 0)
    return (
        ("Positive USD / Negative Gold", "إيجابي للدولار / سلبي للذهب")
        if usd_positive
        else ("Negative USD / Positive Gold", "سلبي للدولار / إيجابي للذهب")
    )


def send_message(chat_id: str, text: str) -> None:
    if not chat_id:
        return
    resp = requests.post(
        TELEGRAM_URL,
        json={"chat_id": chat_id, "text": text, "disable_web_page_preview": True},
        timeout=20,
    )
    resp.raise_for_status()


def format_alert(title: str, minutes: int = 5) -> str:
    return (
        f"🟥 Alert :\n\n"
        f"💠 USA - 🇺🇸\n"
        f"🔵 {title} in {minutes} minutes from now\n"
        f"@asdforexgold"
    )


def format_alert_ar(title: str, minutes: int = 5) -> str:
    return (
        f"🟥 تنبيه الآن :\n\n"
        f"💠 أمريكا - 🇺🇸\n"
        f"🔵 {title} بعد {minutes} دقائق من الان\n"
        f"@asdforexgold_Arabic"
    )


def is_usd_news(item: dict) -> bool:
    raw = f"{item.get('currency', '')} {item.get('country', '')}".upper()
    tokens = {t.strip() for t in raw.replace("-", " ").replace("/", " ").split() if t.strip()}
    return bool(tokens & USD_ALIASES)


def matches_topics(item: dict) -> bool:
    title = str(item.get("title") or item.get("event") or item.get("name") or "").lower()
    return any(kw in title for kw in ALLOWED_KEYWORDS)


def format_news(item: dict, evaluation: tuple[str, str]) -> str:
    country = item.get("country") or item.get("currency") or "USA"
    title = item.get("title") or item.get("event") or "Economic Release"
    previous = clean_display_value(item.get("previous"), "N/A")
    forecast = clean_display_value(item.get("forecast"), "N/A")
    actual = clean_display_value(item.get("actual"), "Pending / Check feed")
    result_en, _ = evaluation
    return (
        f"🟥 Just released :\n\n"
        f"💠 {country} - 🇺🇸\n"
        f"🔵 {title}\n\n"
        f"▪️ Previous : {previous}\n"
        f"▪️ Forecast : {forecast}\n"
        f"▫️ Actual : {actual}\n\n"
        f"👈 Result : {result_en}\n"
        f"@asdforexgold"
    )


def format_news_ar(item: dict, evaluation: tuple[str, str]) -> str:
    country = item.get("country") or item.get("currency") or "أمريكا"
    title = translate_title_ar(item)
    previous = clean_display_value(item.get("previous"), "غير متوفر")
    forecast = clean_display_value(item.get("forecast"), "غير متوفر")
    actual = clean_display_value(item.get("actual"), "بانتظار التحديث من المصدر")
    _, result_ar = evaluation
    return (
        f"🟥 صدر الآن :\n\n"
        f"💠 {country} - 🇺🇸\n"
        f"🔵 {title}\n\n"
        f"▪️ السابق : {previous}\n"
        f"▪️ التقدير : {forecast}\n"
        f"▫️ الحالي : {actual}\n\n"
        f"👈 النتيجة : {result_ar}\n"
        f"@asdforexgold_Arabic"
    )


def extract_items(data) -> list[dict]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("items", "data", "news", "events"):
            if isinstance(data.get(key), list):
                return data[key]
    return []


def fetch_url_cached(url: str, cache_key: str, now: datetime) -> list[dict]:
    if not url:
        return []
    cache = load_json(CACHE_FILE, {})
    slot = cache.get(cache_key, {}) if isinstance(cache, dict) else {}
    cached_items = slot.get("items", [])
    fetched_at_str = slot.get("fetched_at")

    if fetched_at_str and cached_items:
        try:
            age_mins = (now - datetime.fromisoformat(fetched_at_str)).total_seconds() / 60.0
            if age_mins < CACHE_TTL_MINUTES:
                return cached_items
        except ValueError:
            pass

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; ASDForexNewsBot/1.0)",
        "Accept": "application/json",
    }
    try:
        resp = requests.get(url, headers=headers, timeout=20)
        print(f"API [{cache_key}] HTTP status: {resp.status_code}")
        if resp.status_code == 429:
            return cached_items
        resp.raise_for_status()
        items = extract_items(resp.json())
        if items:
            cache[cache_key] = {"fetched_at": now.isoformat(), "items": items}
            save_json(CACHE_FILE, cache)
            return items
        return cached_items
    except Exception as exc:
        print(f"Fetch warning [{cache_key}]: {exc}")
        return cached_items


def merge_actuals(items: list[dict], actual_items: list[dict]) -> list[dict]:
    if not actual_items:
        return items
    by_key = {}
    for a in actual_items:
        if isinstance(a, dict):
            by_key[event_key(a)] = a

    merged = []
    for item in items:
        copy_item = dict(item)
        match = by_key.get(event_key(item))
        if match:
            for field in ("actual", "forecast", "previous"):
                if match.get(field) not in (None, ""):
                    copy_item[field] = match[field]
        merged.append(copy_item)
    return merged


def main() -> None:
    state = load_state()
    sent_set = set(state["sent"])
    now = datetime.now(timezone.utc)
    print(f"Run UTC: {now.isoformat()}")

    items = fetch_url_cached(NEWS_API_URL, "schedule", now)
    if not items:
        print("No items available.")
        return

    actual_items = fetch_url_cached(ACTUAL_API_URL, "actuals", now) if ACTUAL_API_URL else []
    items = merge_actuals(items, actual_items)

    changed = False
    matched = [i for i in items if isinstance(i, dict) and is_usd_news(i) and matches_topics(i)]
    print(f"Matched USD topic items: {len(matched)}")

    for item in matched:
        title_en = str(item.get("title") or item.get("event") or "Important US Dollar news")
        title_ar = translate_title_ar(item)
        dt = parse_event_time(item)
        key = event_key(item)

        pre_key = f"pre:{key}"
        if dt is not None and pre_key not in sent_set:
            minutes_left = (dt - now).total_seconds() / 60.0
            if (ALERT_MINUTES - ALERT_WINDOW) <= minutes_left <= (ALERT_MINUTES + ALERT_WINDOW):
                send_message(CHAT_ID, format_alert(title_en, ALERT_MINUTES))
                send_message(AR_CHAT_ID, format_alert_ar(title_ar, ALERT_MINUTES))
                sent_set.add(pre_key)
                state["sent"].append(pre_key)
                changed = True
                print(f"SENT pre-alert: {title_en}")

        rel_key = f"rel:{key}"
        if rel_key not in sent_set:
            has_act = has_actual_release(item)
            past_release = dt is not None and 0 <= (now - dt).total_seconds() / 60.0 <= RELEASE_GRACE_MINUTES
            if has_act or (SEND_RELEASE_WITHOUT_ACTUAL and past_release):
                evaluation = evaluate_item(item)
                send_message(CHAT_ID, format_news(item, evaluation))
                send_message(AR_CHAT_ID, format_news_ar(item, evaluation))
                sent_set.add(rel_key)
                state["sent"].append(rel_key)
                changed = True
                print(f"SENT release: {title_en} (actual={has_act})")

    if changed:
        save_state(state)


if __name__ == "__main__":
    main()
