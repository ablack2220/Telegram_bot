import os
import re
import time
import requests
from datetime import datetime, timezone, timedelta

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHANNEL_ID = os.environ.get("TELEGRAM_CHAT_ID")
GROUP_ID = os.environ.get("TELEGRAM_GROUP_ID")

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
    "High": "قرمز (بالا)",
    "Medium": "نارنجی (متوسط)",
    "Low": "زرد (پایین)",
}


def parse_number(val: str | None) -> float | None:
    if not val:
        return None
    cleaned = val.strip().replace(",", "")
    match = re.search(r"[-+]?\d*\.?\d+", cleaned)
    if not match:
        return None
    num = float(match.group())
    if cleaned.endswith(("K", "k")):
        return num * 1_000
    if cleaned.endswith(("M", "m")):
        return num * 1_000_000
    if cleaned.endswith(("B", "b")):
        return num * 1_000_000_000
    return num


def predict_currency_bias(ev: dict) -> dict:
    """
    برآورد جهتی اثر خبر روی ارز مربوطه بر اساس:
    1) مقایسه Forecast و Previous
    2) نوع شاخص اقتصادی (مثلاً تورم، نرخ بهره، بیکاری، اشتغال، GDP، PMI)
    """
    title_l = (ev.get("title") or "").strip().lower()
    country = (ev.get("country") or "").strip().upper() or "ارز"
    forecast_raw = (ev.get("forecast") or "").strip()
    previous_raw = (ev.get("previous") or "").strip()

    f_num = parse_number(forecast_raw)
    p_num = parse_number(previous_raw)

    # در شاخص بیکاری/مدعیان بیکاری، عدد کمتر یعنی بهبود وضعیت (مثبت برای ارز)
    is_inverse = any(k in title_l for k in ["unemployment", "jobless", "claims"])

    # تعیین جهت بر اساس مقایسه Forecast با Previous
    bias_direction = "نامشخص (نیاز به عدد واقعی)"
    bias_emoji = "⚖️"
    reason_parts = []

    if f_num is not None and p_num is not None:
        if f_num > p_num:
            if is_inverse:
                bias_direction = f"احتمال فشار نزولی روی {country}"
                bias_emoji = "📉"
                reason_parts.append(
                    f"پیش‌بینی ({forecast_raw}) از قبلی ({previous_raw}) بیشتر است؛ در شاخص‌های بیکاری/مطالبات بیکاری، افزایش عدد معمولاً به ضرر {country} است."
                )
            else:
                bias_direction = f"احتمال تمایل صعودی برای {country}"
                bias_emoji = "📈"
                reason_parts.append(
                    f"پیش‌بینی ({forecast_raw}) بالاتر از قبلی ({previous_raw}) است؛ رشد شاخص نسبت به دوره قبل معمولاً به نفع {country} عمل می‌کند."
                )
        elif f_num < p_num:
            if is_inverse:
                bias_direction = f"احتمال تمایل صعودی برای {country}"
                bias_emoji = "📈"
                reason_parts.append(
                    f"پیش‌بینی ({forecast_raw}) پایین‌تر از قبلی ({previous_raw}) است؛ کاهش نرخ بیکاری/مطالبات معمولاً {country} را تقویت می‌کند."
                )
            else:
                bias_direction = f"احتمال فشار نزولی روی {country}"
                bias_emoji = "📉"
                reason_parts.append(
                    f"پیش‌بینی ({forecast_raw}) پایین‌تر از قبلی ({previous_raw}) است؛ افت شاخص نسبت به قبل معمولاً فشار کاهشی روی {country} ایجاد می‌کند."
                )
        else:
            bias_direction = f"خنثی / حساس به غافلگیری برای {country}"
            bias_emoji = "⚖️"
            reason_parts.append(
                f"پیش‌بینی ({forecast_raw}) برابر با عدد قبلی ({previous_raw}) است؛ واکنش بازار بیشتر به اختلاف عدد واقعی (Actual) با این سطح بستگی دارد."
            )
    else:
        reason_parts.append(
            "عدد پیش‌بینی یا قبلی به صورت عددی مشخص نیست؛ جهت حرکت به لحن خبر یا عدد واقعی بستگی دارد."
        )

    # توضیح سناریوی انتشار عدد واقعی (Actual)
    if any(k in title_l for k in ["cpi", "inflation", "pce"]):
        scenario = f"اگر Actual > Forecast باشد معمولاً {country} تقویت می‌شود و اگر Actual < Forecast باشد {country} می‌تواند تضعیف شود."
    elif any(k in title_l for k in [
        "interest rate", "rate statement", "fomc", "monetary policy",
        "boe", "ecb", "boj", "rba", "rbnz", "boc", "snb"
    ]):
        scenario = f"پیام انقباضی/نرخ بالاتر معمولاً {country} را بالا می‌برد و پیام انبساطی/نرخ پایین‌تر می‌تواند {country} را پایین بکشد."
    elif is_inverse:
        scenario = f"اگر Actual کمتر از Forecast باشد معمولاً {country} صعودی‌تر می‌شود و اگر بیشتر باشد احتمال افت {country} بیشتر است."
    elif any(k in title_l for k in ["non-farm", "nfp", "employment", "gdp", "pmi", "retail sales", "manufacturing", "services"]):
        scenario = f"اگر Actual بالاتر از Forecast باشد معمولاً {country} تقویت می‌شود و اگر پایین‌تر باشد {country} می‌تواند افت کند."
    else:
        scenario = f"انحراف قوی Actual نسبت به Forecast تعیین‌کننده حرکت کوتاه‌مدت {country} خواهد بود."

    return {
        "bias_emoji": bias_emoji,
        "bias_direction": bias_direction,
        "detail": " ".join(reason_parts) + " " + scenario,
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
    targets = []
    if CHANNEL_ID and CHANNEL_ID.strip():
        targets.append(("Channel", CHANNEL_ID.strip()))
    if GROUP_ID and GROUP_ID.strip():
        targets.append(("Group", GROUP_ID.strip()))

    if not targets:
        raise ValueError("هیچ مقصد معتبری در TELEGRAM_CHAT_ID یا TELEGRAM_GROUP_ID تنظیم نشده است.")

    errors = []
    for label, cid in targets:
        try:
            send_to_chat(cid, label, text)
        except Exception as exc:
            print(f"Failed sending to {label} ({cid}): {exc}")
            errors.append(f"{label}: {exc}")

    if errors and len(errors) == len(targets):
        raise RuntimeError("ارسال به همه مقصدها با خطا مواجه شد: " + " | ".join(errors))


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
    if not TOKEN:
        raise ValueError("TELEGRAM_TOKEN تنظیم نشده است.")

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
        broadcast_message(
            f"📅 <b>تقویم اقتصادی امروز ({today_str})</b>\n\n"
            f"خبری با وضعیت زرد، نارنجی یا قرمز برای امروز ثبت نشده است."
        )
        return

    selected.sort(key=lambda x: x[0])
    blocks = [f"📊 <b>تقویم اقتصادی و برآورد اثر روی ارز ({today_str})</b>\n"]

    for dt, ev in selected:
        impact = ev.get("impact", "")
        emoji = IMPACT_EMOJI.get(impact, "🔹")
        level_text = IMPACT_LABEL.get(impact, impact)
        time_str = dt.strftime("%H:%M")
        country = ev.get("country", "")
        title = ev.get("title", "")
        forecast = ev.get("forecast") or "-"
        previous = ev.get("previous") or "-"
        pred = predict_currency_bias(ev)

        blocks.append(
            f"{emoji} <b>{time_str}</b> | <b>{country}</b> — <b>{title}</b>\n"
            f"   شدت خبر: <code>{level_text}</code>\n"
            f"   پیش‌بینی: <code>{forecast}</code> | قبلی: <code>{previous}</code>\n"
            f"   {pred['bias_emoji']} <b>پیش‌بینی جهت ارز:</b> <b>{pred['bias_direction']}</b>\n"
            f"   💡 <i>توضیح:</i> {pred['detail']}"
        )

    message = ""
    for block in blocks:
        candidate = f"{message}\n\n{block}" if message else block
        if len(candidate) > 3800:
            broadcast_message(message)
            message = block
        else:
            message = candidate

    if message:
        broadcast_message(message)


if __name__ == "__main__":
    main()
