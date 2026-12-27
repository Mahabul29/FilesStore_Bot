import os
import logging
from logging.handlers import RotatingFileHandler


def _int(name, default=0):
    value = os.environ.get(name, "").strip()
    return int(value) if value else default


def _bool(name, default=False):
    value = os.environ.get(name, "").strip().lower()
    return value in ("true", "1", "yes", "on") if value else default


# --- Required ---
API_ID = _int("API_ID")
API_HASH = os.environ.get("API_HASH", "")
BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = _int("OWNER_ID")
DB_URL = os.environ.get("DB_URL", "")
DB_NAME = os.environ.get("DB_NAME", "madflixbotz")
CHANNEL_ID = _int("CHANNEL_ID")  # your Bin / database channel

ADMINS = {OWNER_ID} | {int(x) for x in os.environ.get("ADMINS", "").split()}

# --- Main bot options ---
FORCE_SUB_CHANNELS = [
    _int(name) for name in
    ("FORCE_SUB_CHANNEL", "FORCE_SUB_CHANNEL_2", "FORCE_SUB_CHANNEL_3", "FORCE_SUB_CHANNEL_4")
    if _int(name)
]
FILE_AUTO_DELETE = _int("FILE_AUTO_DELETE", 600)  # seconds, 0 = off
PROTECT_CONTENT = _bool("PROTECT_CONTENT")
AUTO_ACCEPT = _bool("AUTO_ACCEPT")
DISABLE_CHANNEL_BUTTON = _bool("DISABLE_CHANNEL_BUTTON", True)
CUSTOM_CAPTION = os.environ.get("CUSTOM_CAPTION") or None
START_PIC = os.environ.get("START_PIC", "")
FORCE_PIC = os.environ.get("FORCE_PIC", "")

# --- Clone options ---
CLONE_ENABLED = _bool("CLONE_ENABLED", True)
MAX_CLONES = _int("MAX_CLONES", 20)               # total (each clone uses memory)
MAX_CLONES_PER_USER = _int("MAX_CLONES_PER_USER", 3)
BACKUP_MAX_MB = _int("BACKUP_MAX_MB", 2000)       # bigger clone files are not copied to the Bin

# --- Links ---
MAX_BATCH = _int("MAX_BATCH", 500)
# Old "get-..." links can be forged by anyone. Keep False unless you must support them.
ALLOW_OLD_LINKS = _bool("ALLOW_OLD_LINKS")

PORT = _int("PORT", 8080)
WORKERS = _int("TG_BOT_WORKERS", 4)

START_MSG = os.environ.get("START_MESSAGE", "<b>🍁 Hᴇʏ {mention}</b>\n\n<b>ɪ ᴀᴍ ᴀ ꜰɪʟᴇ ꜱᴛᴏʀᴇ ʙᴏᴛ!..ɪ ᴄᴀɴ ᴘʀᴏᴠɪᴅᴇ ᴘʀɪᴠᴀᴛᴇ ꜰɪʟᴇꜱ ᴛʜʀᴏᴜɢʜ ᴀ ꜱᴘᴇᴄɪꜰɪᴄ ʟɪɴᴋ....</b>\n\n<b>ᴘᴏᴡᴇʀᴇᴅ ʙʏ - @EvaLinks</b>")
FORCE_MSG = os.environ.get("FORCE_SUB_MESSAGE", "<b>🍁 Hᴇʏ {mention}</b>\n\n<b>Yᴏᴜ Mᴜsᴛ Jᴏɪɴ Oᴜʀ Oғғɪᴄɪᴀʟ Cʜᴀɴɴᴇʟs Tᴏ Usᴇ Tʜɪs Bᴏᴛ...</b>")
ABOUT_MSG = (
    "<b>Sᴇʀᴠᴇʀ :</b> <a href='https://app.koyeb.com/'><b>Kᴏʏᴇʙ</b></a>\n"
    "<b>Dᴇᴠᴇʟᴏᴘᴇʀ :</b> <a href='https://t.me/Mahabul201'><b>@Mᴀʜᴀʙᴜʟ201</b></a>\n"
    "<b>Cʜᴀɴɴᴇʟ :</b> <a href='https://t.me/EvaLinks'><b>Eᴠᴀ Lɪɴᴋs</b></a>"
)
USER_REPLY_TEXT = "❌Don't Send Me Messages Directly I'm Only File Share Bot !"


def check():
    missing = [n for n in ("API_ID", "API_HASH", "BOT_TOKEN", "OWNER_ID", "DB_URL", "CHANNEL_ID")
               if not globals()[n]]
    if missing:
        raise SystemExit("Missing environment variables: " + ", ".join(missing))


logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s - %(levelname)s] - %(name)s - %(message)s",
    datefmt="%d-%b-%y %H:%M:%S",
    handlers=[RotatingFileHandler("filesharingbot.txt", maxBytes=5_000_000, backupCount=2),
              logging.StreamHandler()],
)
logging.getLogger("pyrogram").setLevel(logging.WARNING)
