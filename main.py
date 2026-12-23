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
REQUIRE_FORECAST = os.environ.get("REQUIRE_FORECAST", "true").strip().lower() in ("1", "true", "yes")
ALERT_MINUTES = int(os.environ.get("ALERT_MINUTES", "5"))
ALERT_WINDOW = int(os.environ.get("ALERT_WINDOW", "2"))
STATE_FILE = os.environ.get("STATE_FILE", "sent_state.json")
CACHE_FILE = os.environ.get("CACHE_FILE", "news_cache.json")
CACHE_TTL_MINUTES = int(os.environ.get("CACHE_TTL_MINUTES", "15"))
TELEGRAM_URL = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

FLAGS = {
    "USD": "🇺🇸",
    "USA": "🇺🇸",
}

USD_ALIASES = {"USD", "USA", "US", "UNITED STATES", "AMERICA"}
HIGH_IMPACTS = {"HIGH", "RED", "3", "STRONG", "MAJOR", "MEDIUM", "ORANGE", "2"}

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
    "gdp",
    "gross domestic product",
    "retail sales",
    "pmi",
    "ism",
    "durable goods",
    "consumer confidence",
    "pce",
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
    state["sent"] = state["sent"][-1000:]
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


def evaluate_item(item: dict) -> tuple[str, str] | None:
    title = str(item.get("title") or item.get("event") or item.get("name") or "").lower()
    actual = parse_number(item.get("actual"))
    forecast = parse_number(item.get("forecast"))
    previous = parse_number(item.get("previous"))

    if actual is None:
        return None

    if REQUIRE_FORECAST and forecast is None:
        return None

    benchmark = forecast if forecast is not None else previous
    if benchmark is None:
        return None

    diff = actual - benchmark
    is_oil = any(k in title for k in OIL_KEYWORDS)

    if is_oil:
        if abs(diff) < 1e-9:
            return ("As expected for US Oil prices .. 🇺🇸🛢", "كما هو متوقع لأسعار النفط الأمريكي .. 🇺🇸🛢")
        if diff < 0:
            return ("Positive for US Oil prices .. 🇺🇸🛢", "إيجابي لأسعار النفط الأمريكي .. 🇺🇸🛢")
        return ("Negative for US Oil prices .. 🇺🇸🛢", "سلبي لأسعار النفط الأمريكي .. 🇺🇸🛢")

    if abs(diff) < 1e-9:
        return ("As expected for the US Dollar", "كما هو متوقع للدولار الأمريكي")

    is_inverse = any(k in title for k in INVERSE_KEYWORDS)
    usd_positive = (diff < 0) if is_inverse else (diff > 0)
    if usd_positive:
        return ("Positive USD / Negative Gold", "إيجابي للدولار / سلبي للذهب")
    return ("Negative USD / Positive Gold", "سلبي للدولار / إيجابي للذهب")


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
        f"🟥 Alert :\n\n"
        f"💠 USA - 🇺🇸\n"
        f"🔵 {title} in {minutes} minutes from now\n"
        f"@asdforexgold"
    )


def format_alert_ar(title: str = "أخبار دولار المهم", minutes: int = 5) -> str:
    return (
        f"🟥 تنبيه الآن :\n\n"
        f"💠 أمريكا - 🇺🇸\n"
        f"🔵 {title} بعد {minutes} دقائق من الان\n"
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


def format_news(item: dict, evaluation: tuple[str, str]) -> str:
    country = item.get("country") or item.get("currency") or "USA"
    flag = detect_flag(item)
    title = item.get("title") or item.get("event") or "Economic Release"
    previous = clean_display_value(item.get("previous"), "N/A")
    forecast = clean_display_value(item.get("forecast"), "N/A")
    actual = clean_display_value(item.get("actual"), "N/A")
    result_en, _ = evaluation

    return (
        f"🟥 Just released :\n\n"
        f"💠 {country} - {flag}\n"
        f"🔵 {title}\n\n"
        f"▪️ Previous : {previous}\n"
        f"▪️ Forecast : {forecast}\n"
        f"▫️ Actual : {actual}\n\n"
        f"👈 Result : {result_en}\n"
        f"@asdforexgold"
    )


def format_news_ar(item: dict, evaluation: tuple[str, str]) -> str:
    country = item.get("country") or item.get("currency") or "أمريكا"
    flag = detect_flag(item)
    title = translate_title_ar(item)
    previous = clean_display_value(item.get("previous"), "غير متوفر")
    forecast = clean_display_value(item.get("forecast"), "غير متوفر")
    actual = clean_display_value(item.get("actual"), "غير متوفر")
    _, result_ar = evaluation

    return (
        f"🟥 صدر الآن :\n\n"
        f"💠 {country} - {flag}\n"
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


def has_active_release_window(cached_items: list[dict], sent_set: set[str], now: datetime) -> bool:
    for item in cached_items:
        if not (isinstance(item, dict) and is_usd_news(item) and is_high_impact(item) and matches_topics(item)):
            continue
        if f"rel:{event_key(item)}" in sent_set:
            continue
        dt = parse_event_time(item)
        if dt is None:
            continue
        mins_since = (now - dt).total_seconds() / 60.0
        if -0.5 <= mins_since <= 25.0:
            return True
    return False


def fetch_news(sent_set: set[str], now: datetime) -> list[dict]:
    if not NEWS_API_URL:
        print("NEWS_API_URL is empty.")
        return []

    cache = load_json(CACHE_FILE, {})
    cached_items = cache.get("items", []) if isinstance(cache, dict) else []
    fetched_at_str = cache.get("fetched_at") if isinstance(cache, dict) else None

    cache_fresh = False
    if fetched_at_str and cached_items:
        try:
            fetched_at = datetime.fromisoformat(fetched_at_str)
            age_mins = (now - fetched_at).total_seconds() / 60.0
            if age_mins < CACHE_TTL_MINUTES:
                cache_fresh = True
        except ValueError:
            pass

    need_live = (not cache_fresh) or has_active_release_window(cached_items, sent_set, now)
    if not need_live and cached_items:
        print(f"Using cached items ({len(cached_items)} items).")
        return cached_items

    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; ASDForexNewsBot/1.0)",
        "Accept": "application/json",
    }
    try:
        resp = requests.get(NEWS_API_URL, headers=headers, timeout=20)
        print(f"API HTTP status: {resp.status_code}")
        if resp.status_code == 429:
            print("Rate limited (429), using cached items.")
            return cached_items
        resp.raise_for_status()
        items = extract_items(resp.json())
        print(f"Fetched {len(items)} items from API.")
        if items:
            save_json(CACHE_FILE, {"fetched_at": now.isoformat(), "items": items})
            return items
        return cached_items
    except Exception as exc:
        print(f"Fetch warning: {exc}; falling back to cache.")
        return cached_items


def main() -> None:
    state = load_state()
    sent_set = set(state["sent"])
    now = datetime.now(timezone.utc)
    print(f"Run UTC: {now.isoformat()}")

    items = fetch_news(sent_set, now)
    if not items:
        print("No items available.")
        return

    changed = False
    usd_items = [i for i in items if isinstance(i, dict) and is_usd_news(i)]
    print(f"USD items count: {len(usd_items)}")

    for item in usd_items:
        title_en = str(item.get("title") or item.get("event") or "Important US Dollar news")
        impact = item.get("impact") or item.get("importance") or ""
        dt = parse_event_time(item)
        actual_raw = item.get("actual")
        forecast_raw = item.get("forecast")
        prev_raw = item.get("previous")
        print(f"- USD Event: '{title_en}' | impact={impact} | time={dt} | prev={prev_raw} | fcst={forecast_raw} | act={actual_raw}")

        if not is_high_impact(item):
            print("  -> skipped: not high impact")
            continue
        if not matches_topics(item):
            print("  -> skipped: topic not in ALLOWED_KEYWORDS")
            continue

        key = event_key(item)
        title_ar = translate_title_ar(item)

        pre_key = f"pre:{key}"
        if dt is not None and pre_key not in sent_set:
            minutes_left = (dt - now).total_seconds() / 60.0
            if (ALERT_MINUTES - ALERT_WINDOW) <= minutes_left <= (ALERT_MINUTES + ALERT_WINDOW):
                send_message(CHAT_ID, format_alert(title_en, ALERT_MINUTES))
                send_message(AR_CHAT_ID, format_alert_ar(title_ar, ALERT_MINUTES))
                sent_set.add(pre_key)
                state["sent"].append(pre_key)
                changed = True
                print("  -> SENT pre-alert")

        rel_key = f"rel:{key}"
        if rel_key not in sent_set and has_actual_release(item):
            evaluation = evaluate_item(item)
            if evaluation is not None:
                send_message(CHAT_ID, format_news(item, evaluation))
                send_message(AR_CHAT_ID, format_news_ar(item, evaluation))
                sent_set.add(rel_key)
                state["sent"].append(rel_key)
                changed = True
                print("  -> SENT release")
            else:
                print("  -> skipped release: missing forecast/previous benchmark")

    if changed:
        save_state(state)


if __name__ == "__main__":
    main()
