GOLD_USD_KEYWORDS = [
    "cpi", "consumer price", "ppi", "producer price", "pce",
    "nonfarm", "non-farm", "payroll", "unemployment", "jobless", "adp",
    "fomc", "fed", "interest rate", "gdp", "retail sales"
]

OIL_KEYWORDS = [
    "crude oil", "oil inventories", "oil stocks", "eia", "api weekly"
]


def is_gold_relevant(ev: dict) -> tuple[bool, str]:
    currency = str(ev.get("currency", "")).upper()
    title = str(ev.get("title", "")).lower()
    impact = str(ev.get("impact", "")).lower()

    if currency == "USD":
        if "high" in impact or any(k in title for k in GOLD_USD_KEYWORDS):
            return True, "USD"

    if any(k in title for k in OIL_KEYWORDS) or currency in {"OIL", "WTI", "BRENT"}:
        return True, "OIL"

    return False, ""


def analyze_gold_driver(title: str, driver: str, forecast: str, previous: str, actual: str | None) -> dict:
    if actual in (None, ""):
        return {"summary": "Awaiting release ⏳"}

    t = title.lower()
    try:
        a = float(str(actual).replace("%", "").replace("M", "").replace("K", "").strip())
        f = float(str(forecast).replace("%", "").replace("M", "").replace("K", "").strip())
    except Exception:
        return {"summary": "Mixed / Watch XAU/USD reaction 👀"}

    if driver == "OIL":
        if a > f:
            return {"summary": "Higher Oil Stock (Bearish Oil) • Mild/Mixed pressure on Gold"}
        if a < f:
            return {"summary": "Lower Oil Stock (Bullish Oil) • Inflation watch for Gold 🔥"}

    inverse_gold = [
        "cpi", "consumer price", "ppi", "producer price", "pce",
        "nonfarm", "non-farm", "payroll", "gdp", "retail sales"
    ]
    if any(k in t for k in inverse_gold):
        if a > f:
            return {"summary": "Positive for USD 📉 Negative for Gold"}
        if a < f:
            return {"summary": "Negative for USD 📊 Positive for Gold 🔥"}

    direct_gold = ["unemployment", "jobless"]
    if any(k in t for k in direct_gold):
        if a > f:
            return {"summary": "Negative for USD 📊 Positive for Gold 🔥"}
        if a < f:
            return {"summary": "Positive for USD 📉 Negative for Gold"}

    return {"summary": "In line with forecast / Watch XAU/USD"}
