import os
import re
import time
import requests
from datetime import datetime, timezone, timedelta

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")

FEED_URLS = [
    "https://nfs.faireconomy.media/ff_calendar_thisweek.json",
    "https://cdn-nfs.faireconomy.media/ff_calendar_thisweek.json",
]

ALLOWED_IMPACTS = ("Low", "Medium", "High")

IMPACT_EMOJI = {
    "High": "🔴",
    "Medium": "🟠",
    "Low": "🟡",
}

IMPACT_LABEL = {
    "High": "اهمیت بالا (قرمز)",
    "Medium": "اهمیت متوسط (نارنجی)",
    "Low": "اهمیت پایین (زرد)",
}


def parse_number(val: str | None) -> float | None:
    if not val:
        return None
    cleaned = val.strip().replace(",", "")
    match = re.search(r"[-+]?\d*\.?\d+", cleaned)
    if not match:
        return None
    num = float(match.group())
    if "%" in cleaned:
        return num
    if cleaned.endswith(("K", "k")):
        return num * 1_000
    if cleaned.endswith(("M", "m")):
        return num * 1_000_000
    if cleaned.endswith(("B", "b")):
        return num * 1_000_000_000
    return num


def analyze_event(ev: dict) -> str:
    title = (ev.get("title") or "").strip()
    title_l = title.lower()
    country = (ev.get("country") or "").upper()
    impact = ev.get("impact") or ""
    forecast_raw = (ev.get("forecast") or "").strip()
    previous_raw = (ev.get("previous") or "").strip()

    notes = []

    # 1. مقایسه پیش‌بینی با عدد قبلی
    f_num = parse_number(forecast_raw)
    p_num = parse_number(previous_raw)
    if f_num is not None and p_num is not None:
        if f_num > p_num:
            notes.append(f"پیش‌بینی ({forecast_raw}) بالاتر از قبلی ({previous_raw}) است؛ انتظار رشد شاخص نسبت به دوره قبل وجود دارد.")
        elif f_num < p_num:
            notes.append(f"پیش‌بینی ({forecast_raw}) پایین‌تر از قبلی ({previous_raw}) است؛ انتظار افت شاخص نسبت به دوره قبل وجود دارد.")
        else:
            notes.append(f"پیش‌بینی ({forecast_raw}) هم‌سطح عدد قبلی ({previous_raw}) است.")

    # 2. تحلیل موضوع خبر و واکنش احتمالی ارز
    if any(k in title_l for k in ["cpi", "inflation", "pce"]):
        notes.append(
            f"موضوع تورم: انتشار عدد واقعی بالاتر از پیش‌بینی معمولاً به نفع {country} است (تقویت احتمال سیاست انقباضی) و عدد پایین‌تر می‌تواند {country} را تحت فشار کاهشی قرار دهد."
        )
    elif any(k in title_l for k in [
        "interest rate", "rate statement", "fomc", "monetary policy",
        "boe", "ecb", "boj", "rba", "rbnz", "boc", "snb"
    ]):
        notes.append(
            f"موضوع سیاست پولی/نرخ بهره: تصمیم یا لحن انقباضی‌تر (Hawkish) معمولاً {country} را تقویت می‌کند و لحن انبساطی‌تر (Dovish) می‌تواند {country} را تضعیف کند."
        )
    elif any(k in title_l for k in ["non-farm", "nfp", "employment", "unemployment", "jobless", "claims"]):
        notes.append(
            f"موضوع بازار کار: برای شاخص‌های بیکاری/مدعیان بیکاری، عدد کمتر و برای ایجاد شغل، عدد بالاتر از انتظار معمولاً از {country} حمایت می‌کند."
        )
    elif "gdp" in title_l:
        notes.append(
            f"موضوع رشد اقتصادی (GDP): رشد قوی‌تر از پیش‌بینی معمولاً نشانه سلامت اقتصاد و حمایت از {country} است."
        )
    elif any(k in title_l for k in ["pmi", "retail sales", "manufacturing", "services", "industrial"]):
        notes.append(
            f"موضوع فعالیت اقتصادی/خرده‌فروشی: اعداد بالاتر از انتظار معمولاً فضای مثبتی برای {country} ایجاد می‌کنند و اعداد ضعیف‌تر می‌توانند فشار کاهشی بیاورند."
        )
    else:
        notes.append(
            f"واکنش {country} به میزان انحراف عدد واقعی (Actual) از پیش‌بینی بازار و عدد قبلی وابسته است."
        )

    # 3. وضعیت نوسان بر اساس رنگ خبر
    if impact == "High":
        notes.append("سطح ریسک بالا (قرمز): احتمال نوسان سریع، اسپیک و افزایش اسپرد در زمان انتشار وجود دارد.")
    elif impact == "Medium":
        notes.append("سطح ریسک متوسط (نارنجی): در صورت اختلاف محسوس عدد واقعی با پیش‌بینی می‌تواند نوسان ایجاد کند.")
    elif impact == "Low":
        notes.append("سطح ریسک پایین (زرد): معمولاً نوسان محدودی دارد مگر اینکه غافلگیری آماری بزرگی رخ دهد.")

    return " ".join(notes)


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
        impact = ev.get("impact")
        if impact not in ALLOWED_IMPACTS:
            continue
        dt = datetime.fromisoformat(ev["date"]).astimezone(tehran_tz)
        if dt.strftime("%Y-%m-%d") == today_str:
            selected.append((dt, ev))

    print(f"Total events: {len(events)} | Today Low/Medium/High: {len(selected)}")

    if not selected:
        send_telegram_message(
            f"📅 <b>تقویم اقتصادی امروز ({today_str})</b>\n\n"
            f"خبری با وضعیت زرد، نارنجی یا قرمز برای امروز ثبت نشده است."
        )
        return

    selected.sort(key=lambda x: x[0])
    blocks = [f"📊 <b>تقویم اقتصادی و تحلیل اخبار امروز ({today_str})</b>\n"]

    for dt, ev in selected:
        impact = ev.get("impact", "")
        emoji = IMPACT_EMOJI.get(impact, "🔹")
        level_text = IMPACT_LABEL.get(impact, impact)
        time_str = dt.strftime("%H:%M")
        country = ev.get("country", "")
        title = ev.get("title", "")
        forecast = ev.get("forecast") or "-"
        previous = ev.get("previous") or "-"
        analysis = analyze_event(ev)

        blocks.append(
            f"{emoji} <b>{time_str}</b> | <b>{country}</b> — <b>{title}</b>\n"
            f"   وضعیت: <code>{level_text}</code>\n"
            f"   پیش‌بینی: <code>{forecast}</code> | قبلی: <code>{previous}</code>\n"
            f"   📌 <b>متن و تحلیل خبر:</b> {analysis}"
        )

    message = ""
    for block in blocks:
        candidate = f"{message}\n\n{block}" if message else block
        if len(candidate) > 3800:
            send_telegram_message(message)
            message = block
        else:
            message = candidate

    if message:
        send_telegram_message(message)


if __name__ == "__main__":
    main()
