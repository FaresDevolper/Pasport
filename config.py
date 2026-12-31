import os

from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN", "")
MONGO_URI = os.getenv("MONGO_URI", "")
MONGO_DB = os.getenv("MONGO_DB", "rav_passport")
TRIGGER = "جوازي"
NOTIFY_CHANNEL_ID = int(os.getenv("NOTIFY_CHANNEL_ID") or 0)

if not TOKEN or not MONGO_URI:
    raise SystemExit("ضع DISCORD_TOKEN و MONGO_URI في ملف .env")
