import os, json, urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

FEED = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
TOKEN = os.environ["TELEGRAM_TOKEN"]
CHAT_ID = os.environ["TELEGRAM_CHAT_ID"]
TZ = ZoneInfo(os.environ.get("TZ_NAME", "Asia/Tehran"))
HOURS_AHEAD = 24
IMPACTS = {"High"}  # برای شامل شدن اخبار متوسط: {"High", "Medium"}

MARKETS = {
    "USD": "EURUSD, GBPUSD, USDJPY, طلا (XAUUSD)، شاخص‌های آمریکا",
    "EUR": "EURUSD, EURJPY, EURGBP, DAX",
    "GBP": "GBPUSD, GBPJPY, EURGBP, FTSE",
    "JPY": "USDJPY, EURJPY, GBPJPY, نیکی",
    "AUD": "AUDUSD, AUDJPY",
    "NZD": "NZDUSD, NZDJPY",
    "CAD": "USDCAD, نفت",
    "CHF": "USDCHF, EURCHF",
    "CNY": "AUDUSD, نفت، فلزات",
}
ICON = {"High": "🔴", "Medium": "🟠"}

def fetch():
    req = urllib.request.Request(FEED, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)
