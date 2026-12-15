import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
import requests

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
GROUP_ID = os.environ.get("TELEGRAM_GROUP_ID", "-1005901346519")

WATCH_CURRENCIES_RAW = os.environ.get("WATCH_CURRENCIES", "USD,EUR,GBP,CAD,JPY,AUD,NZD,CHF")
ONLY_WATCHED = os.environ.get("ONLY_WATCHED", "false").lower() == "true"

ALERT_WINDOW_MINUTES = 30
STATE_FILE = "state.json"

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


def get_target_chat_ids() -> list[str]:
    targets = []
    for raw in (CHAT_ID, GROUP_ID):
        if raw:
            val = raw.strip()
            if val and val not in targets:
                targets.append(val)
    return targets


def load_state(today_str: str) -> dict:
    default_state = {
        "date": today_str,
        "sent_alerts": [],
        "eod_sent": False,
    }
    if not os.path.exists(STATE_FILE):
        return default_state
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if data.get("date") != today_str:
            return default_state
        return {
            "date": today_str,
            "sent_alerts": data.get("sent_alerts", []),
            "eod_sent": bool(data.get("eod_sent", False)),
        }
    except Exception as exc:
        print("Failed to load state:", exc)
        return default_state


def save_state(state: dict) -> None:
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def get_watched_set() -> set[str]:
    return {c.strip().upper() for c in WATCH_CURRENCIES_RAW.split(",") if c.strip()}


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

    f_num = parse_number(forecast_raw)
    p_num = parse_number(previous_raw)
    if f_num is not None and p_num is not None:
        if f_num > p_num:
            notes.append(f"پیش‌بینی ({forecast_raw}) بالاتر از قبلی ({previous_raw}) است.")
        elif f_num < p_num:
            notes.append(f"پیش‌بینی ({forecast_raw}) پایین‌تر از قبلی ({previous_raw}) است.")
        else:
            notes.append(f"پیش‌بینی ({forecast_raw}) هم‌سطح قبلی ({previous_raw}) است.")

    if any(k in title_l for k in ["cpi", "inflation", "pce"]):
        notes.append(f"تورم: عدد واقعی بالاتر از پیش‌بینی معمولاً به نفع {country} و پایین‌تر می‌تواند فشار کاهشی برای {country} ایجاد کند.")
    elif any(k in title_l for k in [
        "interest rate", "rate statement", "fomc", "monetary policy",
        "boe", "ecb", "boj", "rba", "rbnz", "boc", "snb"
    ]):
        notes.append(f"سیاست پولی/نرخ بهره: لحن/تصمیم هاوکیش معمولاً {country} را تقویت و لحن داویش می‌تواند آن را تضعیف کند.")
    elif any(k in title_l for k in ["non-farm", "nfp", "employment", "unemployment", "jobless", "claims"]):
        notes.append(f"بازار کار: کاهش نرخ بیکاری/مدعیان یا رشد اشتغال بالاتر از انتظار معمولاً از {country} حمایت می‌کند.")
    elif "gdp" in title_l:
        notes.append(f"رشد اقتصادی (GDP): رشد قوی‌تر از انتظار معمولاً به نفع {country} است.")
    elif any(k in title_l for k in ["pmi", "retail sales", "manufacturing", "services", "industrial"]):
        notes.append(f"فعالیت/خرده‌فروشی: اعداد بالاتر از انتظار معمولاً فضای مثبتی برای {country} می‌سازد.")
    else:
        notes.append(f"واکنش {country} به میزان انحراف عدد واقعی نسبت به پیش‌بینی و عدد قبلی بستگی دارد.")

    if impact == "High":
        notes.append("چک‌لیست ریسک (قرمز): حجم را کنترل کن و در ثانیه‌های اول انتشار به دلیل اسپیک/اسلیپیج محتاط باش.")
    elif impact == "Medium":
        notes.append("چک‌لیست ریسک (نارنجی): در صورت انحراف شدید از پیش‌بینی می‌تواند نوسان قابل توجه بدهد.")
    else:
        notes.append("چک‌لیست ریسک (زرد): معمولاً نوسان محدودی دارد مگر غافلگیری آماری بزرگ باشد.")

    return " ".join(notes)


def send_telegram_message(text: str) -> None:
    targets = get_target_chat_ids()
    if not targets:
        raise ValueError("هیچ مقصد معتبری در TELEGRAM_CHAT_ID یا GROUP_ID پیدا نشد.")

    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    for chat_id in targets:
        payload = {
            "chat_id": chat_id,
            "text": text,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        resp = requests.post(url, json=payload, timeout=20)
        print(f"Telegram status for {chat_id}:", resp.status_code, resp.text)
        resp.raise_for_status()


def send_chunked(blocks: list[str]) -> None:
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


def format_event_block(dt: datetime, ev: dict, watched_set: set[str]) -> str:
    impact = ev.get("impact", "")
    emoji = IMPACT_EMOJI.get(impact, "🔹")
    level_text = IMPACT_LABEL.get(impact, impact)
    time_str = dt.strftime("%H:%M")
    country = (ev.get("country") or "").upper()
    star = " ⭐" if country in watched_set else ""
    title = ev.get("title", "")
    forecast = ev.get("forecast") or "-"
    previous = ev.get("previous") or "-"
    analysis = analyze_event(ev)

    return (
        f"{emoji} <b>{time_str}</b> | <b>{country}{star}</b> — <b>{title}</b>\n"
        f"   وضعیت: <code>{level_text}</code>\n"
        f"   پیش‌بینی: <code>{forecast}</code> | قبلی: <code>{previous}</code>\n"
        f"   📌 <b>تحلیل و چک‌لیست:</b> {analysis}"
    )


def main() -> None:
    if not TOKEN or not get_target_chat_ids():
        raise ValueError("TELEGRAM_TOKEN یا آیدی مقصد تنظیم نشده است.")

    events = fetch_events()
    tehran_tz = timezone(timedelta(hours=3, minutes=30))
    now_tehran = datetime.now(tehran_tz)
    today_str = now_tehran.strftime("%Y-%m-%d")
    watched_set = get_watched_set()
    state = load_state(today_str)
    mode = os.environ.get("RUN_MODE", "periodic").lower()

    today_events = []
    for ev in events:
        impact = ev.get("impact")
        if impact not in ALLOWED_IMPACTS:
            continue
        country = (ev.get("country") or "").upper()
        if ONLY_WATCHED and watched_set and country not in watched_set:
            continue
        dt = datetime.fromisoformat(ev["date"]).astimezone(tehran_tz)
        if dt.strftime("%Y-%m-%d") == today_str:
            today_events.append((dt, ev))

    today_events.sort(key=lambda x: x[0])

    upcoming_alerts = []
    new_alert_keys = []
    for dt, ev in today_events:
        if ev.get("impact") != "High":
            continue
        diff_minutes = (dt - now_tehran).total_seconds() / 60.0
        event_key = f"{dt.isoformat()}_{ev.get('country','')}_{ev.get('title','')}"
        if 0 <= diff_minutes <= ALERT_WINDOW_MINUTES and event_key not in state["sent_alerts"]:
            mins_left = max(1, int(round(diff_minutes)))
            country = (ev.get("country") or "").upper()
            title = ev.get("title", "")
            forecast = ev.get("forecast") or "-"
            previous = ev.get("previous") or "-"
            upcoming_alerts.append(
                f"🚨 <b>هشدار خبر مهم در ~{mins_left} دقیقه دیگر!</b>\n"
                f"🕒 ساعت: <b>{dt.strftime('%H:%M')}</b> | ارز: <b>{country}</b>\n"
                f"📰 خبر: <b>{title}</b>\n"
                f"📊 پیش‌بینی: <code>{forecast}</code> | قبلی: <code>{previous}</code>\n"
                f"🛡️ <i>چک‌لیست:</i> وضعیت حد ضرر و حجم را بررسی کن؛ از ورود هیجانی در ثانیه‌های اول بپرهیز."
            )
            new_alert_keys.append(event_key)

    print(
        f"Tehran time: {now_tehran.strftime('%Y-%m-%d %H:%M:%S')} | "
        f"RUN_MODE: {mode} | "
        f"Today events: {len(today_events)} | "
        f"Upcoming alerts found: {len(upcoming_alerts)}"
    )

    if upcoming_alerts:
        send_chunked(upcoming_alerts)
        state["sent_alerts"].extend(new_alert_keys)

    if mode == "periodic":
        slot_label = now_tehran.strftime("%H:%M")
        if not today_events:
            send_telegram_message(
                f"📅 <b>تقویم اقتصادی امروز ({today_str}) — نوبت {slot_label}</b>\n\n"
                f"خبری با وضعیت زرد، نارنجی یا قرمز برای امروز ثبت نشده است."
            )
        else:
            blocks = [f"📊 <b>تقویم اقتصادی و تحلیل امروز ({today_str}) — نوبت {slot_label}</b>\n"]
            for dt, ev in today_events:
                blocks.append(format_event_block(dt, ev, watched_set))
            send_chunked(blocks)

    if (now_tehran.hour > 22 or (now_tehran.hour == 22 and now_tehran.minute >= 30)) and not state["eod_sent"]:
        high_count = sum(1 for _, e in today_events if e.get("impact") == "High")
        med_count = sum(1 for _, e in today_events if e.get("impact") == "Medium")
        low_count = sum(1 for _, e in today_events if e.get("impact") == "Low")
        eod_text = (
            f"📓 <b>گزارش پایان‌روز و ژورنال معاملاتی ({today_str})</b>\n\n"
            f"• تعداد کل خبرهای بررسی‌شده: <b>{len(today_events)}</b>\n"
            f"• قرمز (High): <b>{high_count}</b> | نارنجی (Medium): <b>{med_count}</b> | زرد (Low): <b>{low_count}</b>\n\n"
            f"✍️ <i>نکته مرور روز:</i> ببین کدام خبرها باعث حرکت واقعی روند شدند و در کدام‌ها پایبندی به مدیریت ریسک بهتر بود."
        )
        send_telegram_message(eod_text)
        state["eod_sent"] = True

    save_state(state)


if __name__ == "__main__":
    main()
