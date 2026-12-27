"""Background loops: auto delete and copying clone files into the Bin channel."""
import asyncio
import logging
import os
import shutil

from pyrogram.errors import RPCError

import config
from core import manager
from database import database as db
from handlers.files import media_of
from helper_func import safe, keyboard

log = logging.getLogger("jobs")
TMP = os.path.abspath("backup_tmp")


async def delete_once():
    for job in await db.due_delete_jobs():
        bot = manager.main if job["bot_id"] == manager.main.bot_id else manager.clones.get(job["bot_id"])
        if bot:
            try:
                await safe(bot.delete_messages, job["chat_id"], job["message_ids"])
                await safe(bot.edit_message_text, job["chat_id"], job["notice_id"],
                           "<b>Previous files were deleted</b> 🗑️\n\nClick below to get them again:",
                           reply_markup=keyboard([("Get Files Again 🔄", job["link"]),
                                                  ("Cʟᴏsᴇ ✖️", "close")]))
            except (RPCError, ValueError, KeyError) as e:
                log.warning("Auto delete failed: %s", e)
        await db.remove_delete_job(job["_id"])


async def backup_once():
    """Copy one queued clone file to the Bin. The clone never gets access to the Bin."""
    job = await db.next_backup(manager.clones)
    if not job:
        return False
    bot = manager.clones[job["bot_id"]]
    try:
        msg = await safe(bot.get_messages, job["chat_id"], job["message_id"])
        media = None if msg.empty else media_of(msg)
        note = f"Clone: @{bot.username} | Owner: <code>{bot.settings['owner_id']}</code>"
        if media and (media.file_size or 0) <= config.BACKUP_MAX_MB * 1024 * 1024:
            os.makedirs(TMP, exist_ok=True)
            path = await safe(bot.download_media, msg, file_name=TMP + os.sep)
            if not path:
                raise OSError("download failed")
            caption = f"{note}\n\n{msg.caption.html}" if msg.caption else note
            await safe(manager.main.send_document, config.CHANNEL_ID, path,
                       caption=caption[:1024], force_document=True)
        elif media:
            await safe(manager.main.send_message, config.CHANNEL_ID,
                       f"{note}\nSkipped a file larger than {config.BACKUP_MAX_MB} MB.")
        await db.remove_backup(job["_id"])
    except Exception as e:
        log.warning("Backup failed: %s", e)
        await db.retry_backup(job)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    return True


async def delete_loop():
    while True:
        try:
            await delete_once()
        except Exception:
            log.exception("delete loop")
        await asyncio.sleep(10)


async def backup_loop():
    while True:
        try:
            busy = await backup_once()
        except Exception:
            log.exception("backup loop")
            busy = False
        await asyncio.sleep(2 if busy else 10)
