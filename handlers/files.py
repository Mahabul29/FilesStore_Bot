"""Start command, file delivery, link creation."""
import asyncio

from pyrogram.errors import RPCError

import config
from database import database as db
from helper_func import (safe, keyboard, fill, readable_time, missing_channels,
                         decode_old_link, forwarded_chat_id, is_admin)

FILE_TYPES = ("document", "video", "audio", "photo", "voice", "animation", "video_note", "sticker")


def media_of(message):
    for name in FILE_TYPES:
        media = getattr(message, name, None)
        if media:
            return media
    return None


def share_link(bot, code):
    return f"https://t.me/{bot.username}?start={code}"


async def reply_link(bot, message, data):
    link = share_link(bot, await db.save_link(bot.bot_id, data))
    await safe(message.reply_text, f"<b>Here Is Your Link</b>\n\n{link}",
               reply_markup=keyboard([("🔁 Share URL", f"https://telegram.me/share/url?url={link}")]))


async def send_page(bot, message, text, photo, markup):
    if photo:
        try:
            return await safe(message.reply_photo, photo, caption=text, reply_markup=markup)
        except (RPCError, ValueError) as e:
            bot.log.warning("Could not send picture: %s", e)
    await safe(message.reply_text, text, reply_markup=markup)


async def start(bot, message):
    user = message.from_user
    parts = message.text.split(maxsplit=1)
    payload = parts[1] if len(parts) > 1 else None
    await db.add_user(bot, user.id)

    missing = [] if is_admin(bot, user.id) else await missing_channels(bot, user.id)
    if missing:
        buttons = [(f"Jᴏɪɴ Cʜᴀɴɴᴇʟ {n}", c["link"]) for n, c in enumerate(missing, 1)]
        rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
        if payload:
            rows.append([("Tʀʏ Aɢᴀɪɴ", share_link(bot, payload))])
        return await send_page(bot, message, fill(config.FORCE_MSG, user),
                               config.FORCE_PIC if bot.is_main else "", keyboard(*rows))

    if payload:
        return await deliver(bot, message, payload)

    await send_page(bot, message, fill(config.START_MSG, user),
                    config.START_PIC if bot.is_main else "",
                    keyboard([("Aʙᴏᴜᴛ Mᴇ", "about"), ("Cʟᴏsᴇ ✖️", "close")]))


async def resolve_items(bot, payload):
    """Turn a link payload into a list of items: {"c": chat, "m": msg, "f": file_id}."""
    link = await db.get_link(bot.bot_id, payload)
    if link:
        if "first" in link:
            return [{"c": config.CHANNEL_ID, "m": i} for i in range(link["first"], link["last"] + 1)]
        return link["items"]
    if bot.is_main and config.ALLOW_OLD_LINKS:
        ids = decode_old_link(payload, config.CHANNEL_ID)
        if ids:
            return [{"c": config.CHANNEL_ID, "m": i} for i in ids]
    return None


async def fetch_sources(bot, items):
    """Fetch original messages in groups of 200."""
    found = {}
    by_chat = {}
    for item in items:
        by_chat.setdefault(item["c"], []).append(item["m"])
    for chat, ids in by_chat.items():
        for i in range(0, len(ids), 200):
            try:
                messages = await safe(bot.get_messages, chat, ids[i:i + 200])
            except (RPCError, ValueError, KeyError) as e:
                bot.log.warning("Could not fetch from %s: %s", chat, e)
                continue
            for msg in messages:
                if msg and not msg.empty and not msg.service:
                    found[(chat, msg.id)] = msg
    return found


async def deliver(bot, message, payload):
    user_id = message.from_user.id
    items = await resolve_items(bot, payload)
    if not items:
        return await safe(message.reply_text, "❌ This link is invalid or expired.")

    wait = await safe(message.reply_text, "Pʟᴇᴀsᴇ Wᴀɪᴛ...")
    sources = await fetch_sources(bot, items)
    protect = bot.settings["protect"]
    sent = []
    for item in items:
        source = sources.get((item["c"], item["m"]))
        try:
            if source:
                extra = {}
                document = source.document
                if bot.is_main and config.CUSTOM_CAPTION and document:
                    extra["caption"] = config.CUSTOM_CAPTION.format(
                        previouscaption=source.caption.html if source.caption else "",
                        filename=document.file_name)
                copy = await safe(source.copy, user_id, protect_content=protect, **extra)
            elif item.get("f"):  # original was deleted: use the saved file id
                copy = await safe(bot.send_cached_media, user_id, item["f"],
                                  caption=item.get("cap", ""), protect_content=protect)
            else:
                continue
            sent.append(copy.id)
        except (RPCError, ValueError) as e:
            bot.log.warning("Could not send a file: %s", e)
        await asyncio.sleep(0.3)
    await safe(wait.delete)

    if not sent:
        return await safe(message.reply_text, "❌ Files are no longer available.")

    delay = bot.settings["delete_time"]
    if delay:
        notice = await safe(
            message.reply_text,
            "<b>❗️ <u>Dᴜᴇ ᴛᴏ Cᴏᴘʏʀɪɢʜᴛ ɪssᴜᴇs....</u></b>\n\n"
            f"<blockquote><b>Your files will be deleted in {readable_time(delay)}. "
            "Please save them somewhere else.</b></blockquote>")
        await db.add_delete_job(bot.bot_id, user_id, sent, notice.id,
                                share_link(bot, payload), delay)


# ---------- creating links ----------
def clone_item(message):
    media = media_of(message)
    item = {"c": message.chat.id, "m": message.id}
    if media:
        item["f"] = media.file_id
        item["cap"] = message.caption.html if message.caption else ""
    return item


async def store_upload(bot, message):
    """Save an admin's file. Main bot: copy to the Bin. Clone: keep it and queue a Bin backup."""
    if bot.is_main:
        post = await safe(message.copy, config.CHANNEL_ID, disable_notification=True)
        return {"c": config.CHANNEL_ID, "m": post.id}
    await db.add_backup(bot.bot_id, message.chat.id, message.id)
    return clone_item(message)


async def bin_message_id(bot, message):
    """Message id if `message` is a forward of, or a link to, a Bin channel post."""
    if message.forward_origin:
        if forwarded_chat_id(message) == config.CHANNEL_ID:
            return message.forward_origin.message_id
        return None
    parts = (message.text or "").strip().rstrip("/").split("/")
    if len(parts) < 3 or "t.me" not in parts or not parts[-1].isdigit():
        return None
    name = parts[-2]
    if name.isdigit():
        matches = f"-100{name}" == str(config.CHANNEL_ID)
    else:
        matches = name.lower() == (bot.bin_username or "").lower()
    return int(parts[-1]) if matches else None
