
import os
import json
import requests
from datetime import datetime, timezone, timedelta

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHANNEL_ID = os.environ.get("TELEGRAM_CHAT_ID")
GROUP_ID = os.environ.get("TELEGRAM_GROUP_ID")

SESSION_KEY = os.environ.get("SESSION_KEY", "").strip()

TEHRAN_TZ = timezone(timedelta(hours=3, minutes=30))
STATE_FILE = "sessions_state.json"

SESSIONS = {
    "Sydney": {
        "fa_name": "سیدنی (استرالیا)",
        "emoji": "🇦🇺",
        "open_tehran": (23, 30),
        "close_tehran": (8, 30),
        "currencies": [
            "AUD (دلار استرالیا)",
            "NZD (دلار نیوزیلند)",
            "JPY (ین ژاپن)"
        ],
        "pairs": [
            "AUD/USD", "NZD/USD",
            "AUD/JPY", "NZD/JPY"
        ],
        "note": "آغاز روز معاملاتی اقیانوسیه؛ معمولاً نوسان آرام تا متوسط دارد.",
    },

    "Tokyo": {
        "fa_name": "توکیو (آسیا)",
        "emoji": "🇯🇵",
        "open_tehran": (3, 30),
        "close_tehran": (12, 30),
        "currencies": [
            "JPY (ین ژاپن)",
            "AUD (دلار استرالیا)",
            "NZD (دلار نیوزیلند)",
            "CNY (یوان چین)"
        ],
        "pairs": [
            "USD/JPY", "EUR/JPY",
            "GBP/JPY", "AUD/JPY", "AUD/USD"
        ],
        "note": "آغاز سشن آسیا؛ اغلب محدوده‌های اولیه روز در این ساعات شکل می‌گیرند.",
    },

    "London": {
        "fa_name": "لندن (اروپا)",
        "emoji": "🇬🇧",
        "open_tehran": (11, 30),
        "close_tehran": (20, 30),
        "currencies": [
            "EUR (یورو)",
            "GBP (پوند انگلیس)",
            "CHF (فرانک سوئیس)"
        ],
        "pairs": [
            "EUR/USD", "GBP/USD",
            "EUR/GBP", "EUR/JPY",
            "GBP/JPY", "USD/CHF"
        ],
        "note": "ورود نقدینگی سنگین و افزایش نوسان؛ شکست محدوده آسیایی در این سشن رایج است.",
    },

    "New York": {
        "fa_name": "نیویورک (آمریکا)",
        "emoji": "🇺🇸",
        "open_tehran": (16, 30),
        "close_tehran": (1, 30),
        "currencies": [
            "USD (دلار آمریکا)",
            "CAD (دلار کانادا)",
            "EUR / GBP (هم‌پوشانی با لندن)"
        ],
        "pairs": [
            "EUR/USD", "GBP/USD",
            "USD/CAD", "USD/JPY",
            "USD/CHF", "XAU/USD (طلا)"
        ],
        "note": "پرنوسان‌ترین ساعات بازار؛ هم‌پوشانی با لندن و زمان انتشار اخبار مهم آمریکا.",
    },
}


def load_state():
    if not os.path.exists(STATE_FILE):
        return {"sent": []}

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data.get("sent"), list):
            return {"sent": []}

        return data

    except Exception as exc:
        print("State loading error:", exc)
        return {"sent": []}


def save_state(state):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)


def send_to_chat(chat_id, label, message):
    url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    response = requests.post(
        url,
        json=payload,
        timeout=20
    )

    print(
        f"Telegram [{label}]:",
        response.status_code,
        response.text[:500]
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise RuntimeError(f"Telegram error: {result}")


def broadcast_message(message):
    if not TOKEN:
        raise ValueError("TELEGRAM_TOKEN is missing.")

    targets = []

    if GROUP_ID and GROUP_ID.strip():
        targets.append(("Group", GROUP_ID.strip()))

    if CHANNEL_ID and CHANNEL_ID.strip():
        targets.append(("Channel", CHANNEL_ID.strip()))

    if not targets:
        raise ValueError("No Telegram destination configured.")

    errors = []

    for label, chat_id in targets:
        try:
            send_to_chat(chat_id, label, message)

        except Exception as exc:
            print(f"Failed sending to {label}: {exc}")
            errors.append(f"{label}: {exc}")

    if errors:
        raise RuntimeError(
            "Telegram delivery errors: " + " | ".join(errors)
        )


def format_session_message(session_key):
    info = SESSIONS[session_key]

    open_h, open_m = info["open_tehran"]
    close_h, close_m = info["close_tehran"]

    open_str = f"{open_h:02d}:{open_m:02d}"
    close_str = f"{close_h:02d}:{close_m:02d}"

    currencies = "\n".join(
        f"  • {currency}"
        for currency in info["currencies"]
    )

    pairs = "، ".join(info["pairs"])

    now = datetime.now(TEHRAN_TZ)

    return (
        f"{info['emoji']} <b>بازگشایی سشن "
        f"{info['fa_name']}</b>\n\n"

        f"🕒 <b>ساعت فعالیت (به وقت تهران):</b>\n"
        f"  • باز شدن: <code>{open_str}</code>\n"
        f"  • بسته شدن: <code>{close_str}</code>\n\n"

        f"💵 <b>ارزهای مرتبط با سشن:</b>\n"
        f"{currencies}\n\n"

        f"💱 <b>جفت‌ارزهای شاخص:</b> "
        f"<code>{pairs}</code>\n"

        f"📌 <i>نکته:</i> {info['note']}\n\n"

        f"🕓 <i>زمان اجرای گزارش: "
        f"{now.strftime('%H:%M')} تهران</i>"
    )


def main():
    if SESSION_KEY not in SESSIONS:
        raise ValueError(
            f"Invalid SESSION_KEY: {SESSION_KEY}"
        )

    now = datetime.now(TEHRAN_TZ)
    today = now.strftime("%Y-%m-%d")

    state = load_state()

    sent_key = f"{today}_{SESSION_KEY}"

    print("Tehran time:", now.strftime("%Y-%m-%d %H:%M:%S"))
    print("Selected session:", SESSION_KEY)

    if sent_key in state["sent"]:
        print("This session alert was already sent.")
        return

    message = format_session_message(SESSION_KEY)

    broadcast_message(message)

    state["sent"].append(sent_key)

    # Keep only recent records.
    state["sent"] = state["sent"][-100:]

    save_state(state)

    print("Session alert sent successfully:", SESSION_KEY)


if __name__ == "__main__":
    main()
