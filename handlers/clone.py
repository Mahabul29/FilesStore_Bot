"""/clone wizard and clone management (main bot only)."""
import re

from pyrogram.errors import RPCError

import config
from core import manager
from database import database as db
from helper_func import safe, keyboard, check_channel, forwarded_chat_id, readable_time

TOKEN_RE = re.compile(r"\b(\d{6,}):[A-Za-z0-9_-]{30,}\b")
MAX_CHANNELS = 4
MAX_DELETE_MINUTES = 47 * 60  # bots cannot delete private messages older than 48 hours

wizards = {}  # user_id -> {"step", "bot_id", "new", "force_subs", ...}


async def clone_command(main, message):
    user_id = message.from_user.id
    if not config.CLONE_ENABLED:
        return await safe(message.reply_text, "Cloning is disabled.")
    await cancel(user_id)
    if len(await db.list_clones(user_id)) >= config.MAX_CLONES_PER_USER:
        return await safe(message.reply_text, "You reached your clone limit. See /myclones")
    if len(await db.list_clones()) >= config.MAX_CLONES:
        return await safe(message.reply_text, "No clone slots are free right now.")
    wizards[user_id] = {"step": "token"}
    await safe(message.reply_text,
               "<b>Clone this bot</b>\n\n1. Open @BotFather and send /newbot\n"
               "2. Send me the <b>API token</b> here\n\n"
               "<i>Files you store in your clone are also copied to this service's private "
               "storage channel.</i>\n\nSend /cancel to stop.")


async def cancel(user_id):
    state = wizards.pop(user_id, None)
    if state and state.get("new") and state.get("bot_id"):
        await manager.remove(state["bot_id"])  # unfinished new clone
    return state is not None


async def ask_channels(message, state):
    bot = manager.clones[state["bot_id"]]
    count = len(state["force_subs"])
    await safe(message.reply_text,
               f"<b>Force subscribe channels ({count}/{MAX_CHANNELS})</b>\n\n"
               f"First add @{bot.username} as <b>admin</b> in your channel (with <i>Invite Users</i>). "
               "Then send the channel ID (-100...), @username, or forward a post from it.\n\n"
               "Send /done when finished (or to skip).")


async def ask_time(message, state):
    state["step"] = "time"
    await safe(message.reply_text,
               "<b>Auto delete time</b>\n\nSend the number of <b>minutes</b>, or pick:",
               reply_markup=keyboard([("5 min", "wz:time:5"), ("10 min", "wz:time:10"),
                                      ("30 min", "wz:time:30")],
                                     [("1 hour", "wz:time:60"), ("Off", "wz:time:0")]))


async def set_time(message, state, minutes):
    if not 0 <= minutes <= MAX_DELETE_MINUTES:
        return await safe(message.reply_text, f"Send a number from 0 to {MAX_DELETE_MINUTES}.")
    state["delete_time"] = minutes * 60
    state["step"] = "forward"
    await safe(message.reply_text, "<b>Forwarding</b>\n\nCan users forward and save the files?",
               reply_markup=keyboard([("Forward ON", "wz:forward:on"),
                                      ("Forward OFF", "wz:forward:off")]))


async def wizard_message(main, message):
    """Handle a text/forward while the user is in the wizard."""
    user_id = message.from_user.id
    state = wizards[user_id]
    step, text = state["step"], (message.text or "").strip()

    if step == "token":
        match = TOKEN_RE.search(text)
        if not match:
            return await safe(message.reply_text, "That is not a bot token. Try again or /cancel")
        token, bot_id = match.group(0), int(match.group(1))
        try:
            await safe(message.delete)  # don't leave the token in the chat
        except RPCError:
            pass
        if bot_id == main.bot_id or await db.get_clone(bot_id):
            return await safe(message.reply_text, "This bot is already in use. Send another token.")
        try:
            bot = await manager.add(bot_id, token, user_id)
        except Exception as e:  # bad/revoked token, network error
            main.log.warning("Clone start failed: %s", type(e).__name__)
            return await safe(message.reply_text, "Could not start that bot. Check the token.")
        state.update(step="channels", bot_id=bot_id, new=True, force_subs=[])
        await safe(message.reply_text, f"✅ Connected to @{bot.username}")
        return await ask_channels(message, state)

    if step == "channels":
        if text == "/done":
            return await ask_time(message, state)
        ref = forwarded_chat_id(message) or text
        if isinstance(ref, str) and ref.lstrip("-").isdigit():
            ref = int(ref)
        if not ref:
            return await ask_channels(message, state)
        try:
            channel = await check_channel(manager.clones[state["bot_id"]], ref)
        except (RPCError, ValueError, KeyError) as e:
            return await safe(message.reply_text,
                              "❌ I can't use that channel. Make your clone bot admin with "
                              f"'Invite Users' and try again.\n<code>{type(e).__name__}</code>")
        if all(c["id"] != channel["id"] for c in state["force_subs"]):
            state["force_subs"].append(channel)
        await safe(message.reply_text, f"✅ Added <b>{channel['title']}</b>")
        if len(state["force_subs"]) >= MAX_CHANNELS:
            return await ask_time(message, state)
        return await ask_channels(message, state)

    if step == "time":
        if not text.isdigit():
            return await safe(message.reply_text, "Send the time in minutes, e.g. 10")
        return await set_time(message, state, int(text))

    await safe(message.reply_text, "Please use the buttons above, or /cancel")


async def wizard_button(main, query):
    user_id = query.from_user.id
    state = wizards.get(user_id)
    _, step, value = query.data.split(":")
    if not state or state["step"] != step:
        return await query.answer("This step has expired.")
    await query.answer()
    message = query.message

    if step == "time":
        return await set_time(message, state, int(value))
    if step == "forward":
        state["protect"] = value == "off"
        state["step"] = "accept"
        return await safe(message.reply_text,
                          "<b>Auto accept join requests</b>\n\nShould your clone approve join "
                          "requests automatically in chats where it is admin?",
                          reply_markup=keyboard([("Auto Accept ON", "wz:accept:on"),
                                                 ("Auto Accept OFF", "wz:accept:off")]))
    # last step
    wizards.pop(user_id)
    settings = {"force_subs": state["force_subs"], "delete_time": state["delete_time"],
                "protect": state["protect"], "auto_accept": value == "on", "ready": True}
    bot = manager.clones.get(state["bot_id"])
    if not bot:
        return await safe(message.reply_text, "That clone no longer exists.")
    await db.save_clone(bot.bot_id, **settings)
    bot.settings.update(settings)
    await safe(message.reply_text, f"🎉 <b>@{bot.username} is ready!</b>\n\n{summary(settings)}\n\n"
                                   "Open your bot and send it a file to get a link.")


def summary(s):
    channels = ", ".join(c["title"] for c in s["force_subs"]) or "none"
    delete = readable_time(s["delete_time"]) if s["delete_time"] else "off"
    return (f"Force sub: {channels}\nAuto delete: {delete}\n"
            f"Forward: {'OFF' if s['protect'] else 'ON'}\n"
            f"Auto accept: {'ON' if s['auto_accept'] else 'OFF'}")


async def my_clones(main, message):
    clones = await db.list_clones(message.from_user.id)
    if not clones:
        return await safe(message.reply_text, "You have no clones. Use /clone")
    for c in clones:
        await safe(message.reply_text, f"<b>@{c['username']}</b>\n{summary(c)}",
                   reply_markup=keyboard([("⚙️ Settings", f"cl:edit:{c['_id']}"),
                                          ("🗑 Delete", f"cl:del:{c['_id']}")]))


async def clone_button(main, query):
    _, action, bot_id = query.data.split(":")
    bot_id = int(bot_id)
    clone = await db.get_clone(bot_id)
    user_id = query.from_user.id
    if not clone or clone["owner_id"] != user_id:
        return await query.answer("Not your clone.", show_alert=True)
    await query.answer()
    if action == "del":
        await cancel(user_id)
        await manager.remove(bot_id)
        return await safe(query.message.edit_text, f"Deleted @{clone['username']}")
    if bot_id not in manager.clones:
        return await safe(query.message.reply_text,
                          "That clone is offline (token revoked?). Delete it and /clone again.")
    await cancel(user_id)
    state = {"step": "channels", "bot_id": bot_id, "new": False, "force_subs": []}
    wizards[user_id] = state
    await ask_channels(query.message, state)
