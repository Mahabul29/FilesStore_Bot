import asyncio
import logging

from aiohttp import web
from pyrogram import idle

import config
from core import jobs, manager
from core.bot import start_bot
from database import database as db
from helper_func import check_channel, safe

log = logging.getLogger("main")


async def web_server():
    async def home(_):
        return web.json_response("Bot is Running")

    app = web.Application()
    app.router.add_get("/", home)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", config.PORT).start()


async def main():
    config.check()
    db.init()
    await web_server()

    settings = {"owner_id": config.OWNER_ID, "force_subs": [], "ready": True,
                "delete_time": config.FILE_AUTO_DELETE, "protect": config.PROTECT_CONTENT,
                "auto_accept": config.AUTO_ACCEPT}
    bot_id = int(config.BOT_TOKEN.split(":")[0])
    bot = manager.main = await start_bot(bot_id, config.BOT_TOKEN, settings, is_main=True)

    try:
        chat = await bot.get_chat(config.CHANNEL_ID)
        bot.bin_username = chat.username
        test = await bot.send_message(chat.id, "Hey 🖐")
        await test.delete()
    except Exception as e:
        raise SystemExit(f"Make the bot admin in the Bin channel and check CHANNEL_ID: {e}")

    for channel_id in config.FORCE_SUB_CHANNELS:
        try:
            settings["force_subs"].append(await safe(check_channel, bot, channel_id))
        except Exception as e:
            raise SystemExit(f"Force sub channel {channel_id} is not usable: {e}")

    await manager.load_all()
    loops = [asyncio.create_task(jobs.delete_loop()), asyncio.create_task(jobs.backup_loop())]
    log.info("@%s is running with %d clone(s)", bot.username, len(manager.clones))
    await idle()

    for task in loops:
        task.cancel()
    for clone_bot in list(manager.clones.values()):
        await clone_bot.stop()
    await bot.stop()


if __name__ == "__main__":
    asyncio.run(main())
