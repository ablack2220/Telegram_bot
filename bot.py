import os
import time
import requests
from datetime import datetime, timezone, timedelta

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

FEED_URLS = [
    "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
    "https://cdn-nfs.faireconomy.media/ff_calendar_thisweek.json",
]

IMPACT_EMOJI = {
    "High": "🔴",
    "Medium": "🟠",
    "Low": "🟡",
    "Holiday": "⚪",
}


def send_telegram_message(text: str) -> None:
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    resp = requests.post(url, json=payload, timeout=20)
    print("Telegram status:", resp.status_code, resp.text)
    resp.raise_for_status()


def fetch_events() -> list:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json,text/plain,*/*",
        "Accept-Language": "en-US,en;q=0.9",
        "Connection": "close",
    }

    last_error = None
    for feed_url in FEED_URLS:
        for attempt in range(1, 3):
            try:
                print(f"Fetching {feed_url} (attempt {attempt})...")
                resp = requests.get(feed_url, headers=headers, timeout=20)
                print("Feed status:", resp.status_code)
                resp.raise_for_status()
                data = resp.json()
                if isinstance(data, list):
                    return data
                raise ValueError("Unexpected JSON structure from feed")
            except Exception as exc:
                last_error = exc
                print(f"Attempt {attempt} failed for {feed_url}: {exc}")
                time.sleep(2)

    raise RuntimeError(f"All feed endpoints failed. Last error: {last_error}")


def main() -> None:
    if not TOKEN or not CHAT_ID:
        raise ValueError("TELEGRAM_TOKEN یا TELEGRAM_CHAT_ID تنظیم نشده است.")

    events = fetch_events()

    tehran_tz = timezone(timedelta(hours=3, minutes=30))
    now_tehran = datetime.now(tehran_tz)
    today_str = now_tehran.strftime("%Y-%m-%d")

    selected = []
    for ev in events:
        if ev.get("impact") not in ("High", "Medium"):
            continue
        dt = datetime.fromisoformat(ev["date"]).astimezone(tehran_tz)
        if dt.strftime("%Y-%m-%d") == today_str:
            selected.append((dt, ev))

    print(f"Total events: {len(events)} | Today High/Medium: {len(selected)}")

    if not selected:
        send_telegram_message(
            f"📅 <b>تقویم اقتصادی امروز ({today_str})</b>\n\n"
            f"خبر مهم یا متوسطی برای امروز ثبت نشده است."
        )
        return

    selected.sort(key=lambda x: x[0])
    lines = [f"📊 <b>اخبار اقتصادی مهم امروز ({today_str})</b>\n"]

    for dt, ev in selected:
        emoji = IMPACT_EMOJI.get(ev.get("impact", ""), "🔹")
        time_str = dt.strftime("%H:%M")
        country = ev.get("country", "")
        title = ev.get("title", "")
        forecast = ev.get("forecast") or "-"
        previous = ev.get("previous") or "-"
        lines.append(
            f"{emoji} <b>{time_str}</b> | <b>{country}</b> — {title}\n"
            f"   پیش‌بینی: <code>{forecast}</code> | قبلی: <code>{previous}</code>"
        )

    send_telegram_message("\n\n".join(lines))


if __name__ == "__main__":
    main()
