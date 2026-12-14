import os
import requests
from datetime import datetime, timezone, timedelta

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHANNEL_ID = os.environ.get("TELEGRAM_CHAT_ID")
GROUP_ID = os.environ.get("TELEGRAM_GROUP_ID") or "-1005901346519"
TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))


def last_sunday_of_month(year: int, month: int, utc_hour: int) -> datetime:
    if month == 12:
        next_month = datetime(year + 1, 1, 1, utc_hour, tzinfo=timezone.utc)
    else:
        next_month = datetime(year, month + 1, 1, utc_hour, tzinfo=timezone.utc)
    day = next_month - timedelta(days=1)
    offset = (day.weekday() + 1) % 7
    return day - timedelta(days=offset)


def nth_sunday_of_month(year: int, month: int, n: int, utc_hour: int) -> datetime:
    first = datetime(year, month, 1, utc_hour, tzinfo=timezone.utc)
    offset = (6 - first.weekday()) % 7
    return first + timedelta(days=offset + (n - 1) * 7)


def is_eu_dst(dt_utc: datetime) -> bool:
    start = last_sunday_of_month(dt_utc.year, 3, 1)
    end = last_sunday_of_month(dt_utc.year, 10, 1)
    return start <= dt_utc < end


def is_us_dst(dt_utc: datetime) -> bool:
    start = nth_sunday_of_month(dt_utc.year, 3, 2, 7)
    end = nth_sunday_of_month(dt_utc.year, 11, 1, 6)
    return start <= dt_utc < end


def get_session_open_hours_utc(dt_utc: datetime) -> dict[str, int]:
    eu_dst = is_eu_dst(dt_utc)
    us_dst = is_us_dst(dt_utc)
    return {
        "Sydney": 21 if us_dst else 20,
        "Tokyo": 0,
        "London": 7 if eu_dst else 8,
        "New York": 12 if us_dst else 13,
    }


SESSION_INFO = {
    "Sydney": {
        "fa_name": "سیدنی (استرالیا)",
        "emoji": "🇦🇺",
        "currencies": ["AUD (دلار استرالیا)", "NZD (دلار نیوزیلند)", "JPY (ین ژاپن)"],
        "pairs": ["AUD/USD", "NZD/USD", "AUD/JPY", "NZD/JPY"],
        "note": "آغاز هفته/روز معاملاتی اقیانوسیه؛ معمولاً نوسان آرام تا متوسط دارد.",
    },
    "Tokyo": {
        "fa_name": "توکیو (آسیا)",
        "emoji": "🇯🇵",
        "currencies": ["JPY (ین ژاپن)", "AUD (دلار استرالیا)", "NZD (دلار نیوزیلند)", "CNY/آسیایی"],
        "pairs": ["USD/JPY", "EUR/JPY", "GBP/JPY", "AUD/JPY", "AUD/USD"],
        "note": "آغاز سشن آسیا؛ اغلب محدوده‌های اولیه روز در این ساعات شکل می‌گیرند.",
    },
    "London": {
        "fa_name": "لندن (اروپا)",
        "emoji": "🇬🇧",
        "currencies": ["EUR (یورو)", "GBP (پوند انگلیس)", "CHF (فرانک سوئیس)"],
        "pairs": ["EUR/USD", "GBP/USD", "EUR/GBP", "EUR/JPY", "GBP/JPY", "USD/CHF"],
        "note": "ورود نقدینگی سنگین و افزایش نوسان؛ حرکت‌های شکست محدوده آسیایی رایج است.",
    },
    "New York": {
        "fa_name": "نیویورک (آمریکا)",
        "emoji": "🇺🇸",
        "currencies": ["USD (دلار آمریکا)", "CAD (دلار کانادا)", "EUR/GBP (در هم‌پوشانی)"],
        "pairs": ["EUR/USD", "GBP/USD", "USD/CAD", "USD/JPY", "USD/CHF", "XAU/USD"],
        "note": "پرنوسان‌ترین ساعات بازار (به‌ویژه هم‌پوشانی با لندن و انتشار داده‌های مهم آمریکا).",
    },
}


def send_to_chat(chat_id: str, label: str, text: str) -> None:
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }
    resp = requests.post(url, json=payload, timeout=20)
    print(f"Telegram [{label}] status:", resp.status_code, resp.text)
    resp.raise_for_status()


def broadcast_message(text: str) -> None:
    if not TOKEN:
        raise ValueError("TELEGRAM_TOKEN تنظیم نشده است.")

    targets = []
    if GROUP_ID and GROUP_ID.strip():
        targets.append(("Group", GROUP_ID.strip()))
    if CHANNEL_ID and CHANNEL_ID.strip():
        targets.append(("Channel", CHANNEL_ID.strip()))

    if not targets:
        raise ValueError("هیچ مقصد معتبری تنظیم نشده است.")

    errors = []
    for label, cid in targets:
        try:
            send_to_chat(cid, label, text)
        except Exception as exc:
            print(f"Failed sending to {label} ({cid}): {exc}")
            errors.append(f"{label}: {exc}")

    if errors and len(errors) == len(targets):
        raise RuntimeError("ارسال به همه مقصدها با خطا مواجه شد: " + " | ".join(errors))


def format_session_message(session_key: str, open_dt_tehran: datetime, open_dt_utc: datetime) -> str:
    info = SESSION_INFO[session_key]
    tehran_open_str = open_dt_tehran.strftime("%H:%M")
    utc_open_str = open_dt_utc.strftime("%H:%M")

    currencies_lines = "\n".join(f"  • {c}" for c in info["currencies"])
    pairs_text = "، ".join(info["pairs"])

    return (
        f"{info['emoji']} <b>بازگشایی سشن {info['fa_name']}</b>\n\n"
        f"🕒 <b>ساعت آغاز (تهران):</b> <code>{tehran_open_str}</code> (UTC: <code>{utc_open_str}</code>)\n\n"
        f"💵 <b>ارزهای مرتبط با سشن:</b>\n"
        f"{currencies_lines}\n\n"
        f"💱 <b>جفت‌ارزهای شاخص:</b> <code>{pairs_text}</code>\n"
        f"📌 <i>نکته:</i> {info['note']}"
    )


def main() -> None:
    now_utc = datetime.now(timezone.utc)
    now_tehran = now_utc.astimezone(TEHRAN_TZ)

    weekday = now_utc.weekday()  # Mon=0 ... Sun=6
    if weekday == 5:
        print("Market closed on Saturday.")
        return

    open_hours = get_session_open_hours_utc(now_utc)
    opened_now = []

    for session_key, open_hour in open_hours.items():
        if weekday == 6 and session_key != "Sydney":
            continue
        if now_utc.hour == open_hour and now_utc.minute < 15:
            opened_now.append((session_key, open_hour))

    print(
        f"UTC: {now_utc.strftime('%Y-%m-%d %H:%M')} | "
        f"Tehran: {now_tehran.strftime('%H:%M')} | "
        f"Opened: {[s for s, _ in opened_now]}"
    )

    if not opened_now:
        return

    for session_key, open_hour in opened_now:
        open_dt_utc = now_utc.replace(hour=open_hour, minute=0, second=0, microsecond=0)
        open_dt_tehran = open_dt_utc.astimezone(TEHRAN_TZ)
        msg = format_session_message(session_key, open_dt_tehran, open_dt_utc)
        broadcast_message(msg)


if __name__ == "__main__":
    main()
