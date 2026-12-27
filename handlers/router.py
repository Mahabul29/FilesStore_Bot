"""One entry point per update type, so handler order can never break commands."""
import asyncio
from datetime import datetime

from pyrogram import filters
from pyrogram.errors import RPCError, UserIsBlocked, InputUserDeactivated
from pyrogram.handlers import MessageHandler, CallbackQueryHandler, ChatJoinRequestHandler

import config
from core import manager
from database import database as db
from handlers import clone, files
from helper_func import safe, keyboard, fill, is_admin, readable_time

collecting = {}  # (bot_id, user_id) -> state of /batch or /genlink
tasks = set()    # keep references to background tasks


async def private_message(bot, message):
    if not message.from_user:
        return
    if not bot.is_main and not bot.settings.get("ready"):
        return await safe(message.reply_text, "This bot is still being set up.")
    user_id = message.from_user.id
    key = (bot.bot_id, user_id)
    text = message.text or ""
    command = text.split()[0].split("@")[0].lower() if text.startswith("/") else None
    admin = is_admin(bot, user_id)

    if command == "/start":
        return await files.start(bot, message)
    if command == "/id":
        return await safe(message.reply_text, f"<b>Your User ID Is :</b> <code>{user_id}</code>")
    if command == "/cancel":
        collecting.pop(key, None)
        if bot.is_main:
            await clone.cancel(user_id)
        return await safe(message.reply_text, "Cancelled.")

    if bot.is_main:
        if command == "/clone":
            collecting.pop(key, None)
            return await clone.clone_command(bot, message)
        if command == "/myclones":
            return await clone.my_clones(bot, message)
        if user_id in clone.wizards and command in (None, "/done"):
            return await clone.wizard_message(bot, message)

    if not admin:
        return await safe(message.reply_text, config.USER_REPLY_TEXT)

    if command == "/stats":
        uptime = readable_time((datetime.now() - bot.started).total_seconds())
        users = len(await db.all_users(bot))
        return await safe(message.reply_text,
                          f"<b>BOT UPTIME :</b>\n{uptime}\n<b>Users:</b> {users}")
    if command == "/broadcast":
        if not message.reply_to_message:
            return await safe(message.reply_text, "<b>Reply to a message to broadcast it.</b>")
        task = asyncio.create_task(broadcast(bot, message))
        tasks.add(task)
        task.add_done_callback(tasks.discard)
        return
    if command in ("/batch", "/genlink"):
        collecting[key] = {"mode": command[1:], "items": []}
        if bot.is_main:
            which = "the First Message" if command == "/batch" else "a Message"
            prompt = f"Forward {which} From DB Channel (With Quotes) or send its post link."
        elif command == "/batch":
            prompt = "Send all the files now, then send /done"
        else:
            prompt = "Send the file."
        return await safe(message.reply_text, prompt + "\n\n/cancel to stop.")
    if bot.is_main and command == "/clones":
        lines = [f"<code>{c['_id']}</code> @{c['username']} — owner <code>{c['owner_id']}</code>"
                 for c in await db.list_clones()]
        return await safe(message.reply_text, "\n".join(lines) or "No clones.")
    if bot.is_main and command == "/delclone":
        parts = text.split()
        if len(parts) != 2 or not parts[1].isdigit():
            return await safe(message.reply_text, "Use: /delclone <bot id from /clones>")
        await manager.remove(int(parts[1]))
        return await safe(message.reply_text, "Removed.")

    state = collecting.get(key)
    if command == "/done":
        if state and state["mode"] == "batch" and state["items"]:
            collecting.pop(key)
            items = sorted(state["items"], key=lambda i: i["m"])
            return await files.reply_link(bot, message, {"items": items})
        return await safe(message.reply_text, "Nothing to save.")
    if command:
        return await safe(message.reply_text, "Unknown command.")

    if state and bot.is_main:
        return await collect_from_bin(bot, message, key, state)

    if not (files.media_of(message) or message.text):
        return await safe(message.reply_text, "This message type can't be stored.")
    if not bot.is_main and not state and not files.media_of(message):
        return await safe(message.reply_text, "Send me a file, or use /batch")
    if state and state["mode"] == "batch":
        if len(state["items"]) >= config.MAX_BATCH:
            return await safe(message.reply_text, "Batch is full. Send /done")
        state["items"].append(await files.store_upload(bot, message))
        return
    collecting.pop(key, None)
    try:
        item = await files.store_upload(bot, message)
    except RPCError as e:
        bot.log.warning("Store failed: %s", e)
        return await safe(message.reply_text, "Something Went Wrong..!")
    await files.reply_link(bot, message, {"items": [item]})


async def collect_from_bin(bot, message, key, state):
    """Main bot /batch and /genlink: pick existing posts from the Bin channel."""
    msg_id = await files.bin_message_id(bot, message)
    if not msg_id:
        return await safe(message.reply_text, "❌ That is not a post from my DB Channel.")
    if state["mode"] == "genlink":
        collecting.pop(key)
        return await files.reply_link(bot, message,
                                      {"items": [{"c": config.CHANNEL_ID, "m": msg_id}]})
    if "first" not in state:
        state["first"] = msg_id
        return await safe(message.reply_text, "Now forward the Last Message (or send its link).")
    first, last = sorted((state["first"], msg_id))
    if last - first >= config.MAX_BATCH:
        return await safe(message.reply_text, f"Maximum is {config.MAX_BATCH} posts.")
    collecting.pop(key)
    await files.reply_link(bot, message, {"first": first, "last": last})


async def broadcast(bot, message):
    status = await safe(message.reply_text, "<i>📢 Broadcasting... Please wait.</i>")
    success = removed = failed = 0
    users = await db.all_users(bot)
    for user_id in users:
        try:
            await safe(message.reply_to_message.copy, user_id)
            success += 1
        except (UserIsBlocked, InputUserDeactivated):
            await db.del_user(bot, user_id)
            removed += 1
        except Exception as e:
            bot.log.warning("Broadcast to %s failed: %s", user_id, e)
            failed += 1
        await asyncio.sleep(0.05)
    await safe(status.edit_text,
               f"<b>📢 Broadcast Completed</b>\n\nTotal: {len(users)}\nSuccess: {success}\n"
               f"Blocked/Deleted: {removed}\nFailed: {failed}")


async def callback(bot, query):
    data = query.data
    if bot.is_main and data.startswith("wz:"):
        return await clone.wizard_button(bot, query)
    if bot.is_main and data.startswith("cl:"):
        return await clone.clone_button(bot, query)
    await query.answer()
    if data == "close":
        return await safe(query.message.delete)
    if data == "about":
        text, rows = config.ABOUT_MSG, [("Bᴀᴄᴋ", "back"), ("Cʟᴏsᴇ ✖️", "close")]
    elif data == "back":
        text = fill(config.START_MSG, query.from_user)
        rows = [("Aʙᴏᴜᴛ Mᴇ", "about"), ("Cʟᴏsᴇ ✖️", "close")]
    else:
        return
    edit = query.message.edit_caption if query.message.photo else query.message.edit_text
    await safe(edit, text, reply_markup=keyboard(rows))


async def join_request(bot, request):
    if not bot.settings["auto_accept"]:
        return
    try:
        await safe(bot.approve_chat_join_request, request.chat.id, request.from_user.id)
    except RPCError as e:
        bot.log.warning("Auto accept failed: %s", e)


async def channel_post(bot, message):
    """Add a share button to new Bin channel posts (main bot)."""
    if config.DISABLE_CHANNEL_BUTTON or message.service:
        return
    code = await db.save_link(bot.bot_id, {"items": [{"c": config.CHANNEL_ID, "m": message.id}]})
    link = files.share_link(bot, code)
    try:
        await safe(message.edit_reply_markup,
                   keyboard([("🔁 Share URL", f"https://telegram.me/share/url?url={link}")]))
    except RPCError as e:
        bot.log.warning("Could not add button: %s", e)


def register(bot):
    bot.add_handler(MessageHandler(private_message, filters.private & filters.incoming))
    bot.add_handler(CallbackQueryHandler(callback))
    bot.add_handler(ChatJoinRequestHandler(join_request))
    if bot.is_main:
        bot.add_handler(MessageHandler(channel_post, filters.chat(config.CHANNEL_ID)
                                       & filters.channel & filters.incoming))
