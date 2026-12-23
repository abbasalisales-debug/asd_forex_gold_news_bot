import os
import requests

NEWS_API_URL = os.environ.get("NEWS_API_URL", "").strip()


def main() -> None:
    if not NEWS_API_URL:
        print("NEWS_API_URL is empty")
        return

    resp = requests.get(
        NEWS_API_URL,
        headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        timeout=20,
    )
    print("HTTP:", resp.status_code)
    data = resp.json()
    print("TYPE:", type(data).__name__)

    items = data if isinstance(data, list) else data.get("items") or data.get("events") or data.get("data") or []
    print("COUNT:", len(items))
    if items:
        print("SAMPLE_KEYS:", list(items[0].keys()))

    for it in items:
        if not isinstance(it, dict):
            continue
        cur = str(it.get("currency") or it.get("country") or "").upper()
        title = str(it.get("title") or it.get("event") or "")
        if "USD" in cur or "US" in cur:
            print(f"{cur} | {title} | date={it.get('date')} | impact={it.get('impact')} | actual={it.get('actual')}")


if __name__ == "__main__":
    main()
