"""Keeps track of the running bots."""
import logging

from core.bot import start_bot
from database import database as db

log = logging.getLogger("manager")
main = None
clones = {}  # bot_id -> Bot

DEFAULTS = {"force_subs": [], "delete_time": 600, "protect": False,
            "auto_accept": False, "ready": False}


async def add(bot_id, token, owner_id):
    settings = {**DEFAULTS, "owner_id": owner_id}
    bot = await start_bot(bot_id, token, settings)
    clones[bot_id] = bot
    await db.save_clone(bot_id, token=token, username=bot.username, **settings)
    return bot


async def load_all():
    for doc in await db.list_clones():
        if not doc.get("ready"):  # setup was interrupted
            await remove(doc["_id"])
            continue
        settings = {key: doc.get(key, value) for key, value in DEFAULTS.items()}
        settings["owner_id"] = doc["owner_id"]
        try:
            clones[doc["_id"]] = await start_bot(doc["_id"], doc["token"], settings)
        except Exception as e:  # one bad clone must not stop the others
            log.warning("Clone %s did not start: %s", doc["_id"], type(e).__name__)


async def remove(bot_id):
    bot = clones.pop(bot_id, None)
    if bot:
        try:
            await bot.stop()
        except Exception as e:
            log.warning("Clone %s did not stop cleanly: %s", bot_id, e)
    await db.delete_clone(bot_id)
    await db.delete_session(bot_id)
