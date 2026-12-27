import logging
from datetime import datetime

from pyrogram import Client
from pyrogram.enums import ParseMode
from pyrogram.errors import Unauthorized

import config
from database import database as db


class Bot(Client):
    """Used for both the main bot and every clone."""

    def __init__(self, bot_id, token, settings, is_main=False, session=None):
        kwargs = dict(name=f"bot_{bot_id}", api_id=config.API_ID, api_hash=config.API_HASH,
                      in_memory=True, parse_mode=ParseMode.HTML,
                      workers=config.WORKERS if is_main else 2)
        if session:
            kwargs["session_string"] = session
        else:
            kwargs["bot_token"] = token
        super().__init__(**kwargs)
        self.bot_id = bot_id
        self.settings = settings
        self.is_main = is_main
        self.bin_username = None
        self.log = logging.getLogger(f"bot.{bot_id}")


async def start_bot(bot_id, token, settings, is_main=False):
    """Create, register handlers and log in. Reuses the saved session when possible."""
    from handlers.router import register

    session = await db.get_session(bot_id)
    bot = Bot(bot_id, token, settings, is_main, session)
    register(bot)
    try:
        await bot.start()
    except Unauthorized:
        if not session:
            raise
        await db.delete_session(bot_id)  # saved session expired: log in with the token
        return await start_bot(bot_id, token, settings, is_main)
    bot.username = bot.me.username
    bot.started = datetime.now()
    if not session:
        await db.save_session(bot_id, await bot.export_session_string())
    return bot
