import os
import requests
from datetime import datetime, timezone, timedelta

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"

IMPACT_EMOJI = {
    "High": "🔴",
    "Medium": "🟠",
    "Low": "🟡",
    "Holiday": "⚪"
}

def send_telegram_message(text):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML"
    }
    resp = requests.post(url, json=payload, timeout=20)
    print("Telegram status:", resp.status_code, resp.text)
    resp.raise_for_status()

def main():
    if not TOKEN or not CHAT_ID:
        raise ValueError("TELEGRAM_TOKEN یا TELEGRAM_CHAT_ID تنظیم نشده است.")

    headers = {"User-Agent": "Mozilla/5.0"}
    response = requests.get(FEED_URL, headers=headers, timeout=20)
    response.raise_for_status()
    events = response.json()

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

    print(f"Total events fetched: {len(events)} | Today High/Medium events: {len(selected)}")

    if not selected:
        send_telegram_message(f"📅 <b>تقویم اقتصادی امروز ({today_str})</b>\n\nخبر مهم یا متوسطی برای امروز ثبت نشده است.")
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
