import os
import requests
from datetime import datetime, timezone, timedelta

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHANNEL_ID = os.environ.get("TELEGRAM_CHAT_ID")
GROUP_ID = os.environ.get("TELEGRAM_GROUP_ID")
TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))

# ساعت باز شدن و بسته شدن دقیق سشن‌ها به وقت تهران
SESSIONS = {
    "Sydney": {
        "fa_name": "سیدنی (استرالیا)",
        "emoji": "🇦🇺",
        "open_tehran": (23, 30),
        "close_tehran": (8, 30),
        "currencies": ["AUD (دلار استرالیا)", "NZD (دلار نیوزیلند)", "JPY (ین ژاپن)"],
        "pairs": ["AUD/USD", "NZD/USD", "AUD/JPY", "NZD/JPY"],
        "note": "آغاز روز معاملاتی اقیانوسیه؛ معمولاً نوسان آرام تا متوسط دارد.",
    },
    "Tokyo": {
        "fa_name": "توکیو (آسیا)",
        "emoji": "🇯🇵",
        "open_tehran": (3, 30),
        "close_tehran": (12, 30),
        "currencies": ["JPY (ین ژاپن)", "AUD (دلار استرالیا)", "NZD (دلار نیوزیلند)", "CNY (یوان چین)"],
        "pairs": ["USD/JPY", "EUR/JPY", "GBP/JPY", "AUD/JPY", "AUD/USD"],
        "note": "آغاز سشن آسیا؛ اغلب محدوده‌های اولیه (رنج) روز در این ساعات شکل می‌گیرند.",
    },
    "London": {
        "fa_name": "لندن (اروپا)",
        "emoji": "🇬🇧",
        "open_tehran": (11, 30),
        "close_tehran": (20, 30),
        "currencies": ["EUR (یورو)", "GBP (پوند انگلیس)", "CHF (فرانک سوئیس)"],
        "pairs": ["EUR/USD", "GBP/USD", "EUR/GBP", "EUR/JPY", "GBP/JPY", "USD/CHF"],
        "note": "ورود نقدینگی سنگین و افزایش نوسان؛ شکست محدوده آسیایی در این سشن رایج است.",
    },
    "New York": {
        "fa_name": "نیویورک (آمریکا)",
        "emoji": "🇺🇸",
        "open_tehran": (16, 30),
        "close_tehran": (1, 30),
        "currencies": ["USD (دلار آمریکا)", "CAD (دلار کانادا)", "EUR / GBP (هم‌پوشانی با لندن)"],
        "pairs": ["EUR/USD", "GBP/USD", "USD/CAD", "USD/JPY", "USD/CHF", "XAU/USD (طلا)"],
        "note": "پرنوسان‌ترین ساعات بازار؛ هم‌پوشانی با لندن و زمان انتشار اخبار مهم آمریکا.",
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


def format_session_message(session_key: str) -> str:
    info = SESSIONS[session_key]
    open_h, open_m = info["open_tehran"]
    close_h, close_m = info["close_tehran"]

    open_str = f"{open_h:02d}:{open_m:02d}"
    close_str = f"{close_h:02d}:{close_m:02d}"

    currencies_lines = "\n".join(f"  • {c}" for c in info["currencies"])
    pairs_text = "، ".join(info["pairs"])

    return (
        f"{info['emoji']} <b>بازگشایی سشن {info['fa_name']}</b>\n\n"
        f"🕒 <b>ساعت فعالیت (به وقت تهران):</b>\n"
        f"  • باز شدن: <code>{open_str}</code>\n"
        f"  • بسته شدن: <code>{close_str}</code>\n\n"
        f"💵 <b>ارزهای مرتبط با سشن:</b>\n"
        f"{currencies_lines}\n\n"
        f"💱 <b>جفت‌ارزهای شاخص:</b> <code>{pairs_text}</code>\n"
        f"📌 <i>نکته:</i> {info['note']}"
    )


def is_market_closed_tehran(dt_tehran: datetime) -> bool:
    """
    تعطیلات فارکس به وقت تهران:
    - از بامداد شنبه (ساعت 01:30 به بعد) تا یکشنبه ساعت 23:29 بازار بسته است.
    - یکشنبه ساعت 23:30 سشن سیدنی باز می‌شود.
    """
    weekday = dt_tehran.weekday()  # Mon=0 ... Fri=4, Sat=5, Sun=6
    minutes_of_day = dt_tehran.hour * 60 + dt_tehran.minute

    # شنبه از ساعت 01:30 به بعد تعطیل است (00:00 تا 01:30 ادامه سشن جمعه نیویورک است)
    if weekday == 5 and minutes_of_day >= 90:
        return True

    # یکشنبه تا قبل از 23:30 تعطیل است
    if weekday == 6 and minutes_of_day < (23 * 60 + 30):
        return True

    return False


def main() -> None:
    now_utc = datetime.now(timezone.utc)
    now_tehran = now_utc.astimezone(TEHRAN_TZ)

    if is_market_closed_tehran(now_tehran):
        print(f"Tehran: {now_tehran.strftime('%Y-%m-%d %H:%M')} | Market closed (Weekend).")
        return

    now_total_minutes = now_tehran.hour * 60 + now_tehran.minute
    opened_now = []

    for session_key, info in SESSIONS.items():
        open_h, open_m = info["open_tehran"]
        open_total_minutes = open_h * 60 + open_m

        # محاسبه اختلاف زمانی در مدار 24 ساعت (1440 دقیقه) برای مدیریت صحیح عبور از 00:00
        diff = (now_total_minutes - open_total_minutes) % (24 * 60)

        # بازه 0 تا 75 دقیقه برای پوشش اجراهای راس ساعت (مثل 00:30 تهران) و تأخیرهای احتمالی GitHub Actions
        if 0 <= diff <= 75:
            opened_now.append(session_key)

    print(
        f"UTC: {now_utc.strftime('%Y-%m-%d %H:%M')} | "
        f"Tehran: {now_tehran.strftime('%Y-%m-%d %H:%M')} | "
        f"Opened: {opened_now}"
    )

    if not opened_now:
        return

    for session_key in opened_now:
        msg = format_session_message(session_key)
        broadcast_message(msg)


if __name__ == "__main__":
    main()
