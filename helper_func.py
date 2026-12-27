import asyncio
import base64
import html

from pyrogram.enums import ChatMemberStatus
from pyrogram.errors import FloodWait, UserNotParticipant, RPCError
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup

import config


async def safe(call, *args, **kwargs):
    """Run a Telegram call and wait out FloodWait."""
    while True:
        try:
            return await call(*args, **kwargs)
        except FloodWait as e:
            await asyncio.sleep(e.value + 1)


def keyboard(*rows):
    """keyboard([("Text", "callback_or_url")], ...)"""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(text, url=data) if data.startswith("https://")
         else InlineKeyboardButton(text, callback_data=data) for text, data in row]
        for row in rows
    ])


def is_admin(bot, user_id):
    if bot.is_main:
        return user_id in config.ADMINS
    return user_id == bot.settings["owner_id"]


def fill(template, user):
    return template.format(
        first=html.escape(user.first_name or ""),
        last=html.escape(user.last_name or ""),
        username=f"@{user.username}" if user.username else "",
        mention=user.mention,
        id=user.id,
    )


def readable_time(seconds):
    seconds = int(seconds)
    parts = []
    for size, name in ((86400, "day"), (3600, "hour"), (60, "minute"), (1, "second")):
        amount, seconds = divmod(seconds, size)
        if amount:
            parts.append(f"{amount} {name}{'s' if amount != 1 else ''}")
    return " ".join(parts) or "0 seconds"


def decode_old_link(payload, channel_id):
    """Old-format links: base64("get-<id*channel>[-<id*channel>]"). Returns message ids or None."""
    try:
        text = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)).decode("ascii")
        parts = text.split("-")
        if parts[0] != "get" or len(parts) not in (2, 3):
            return None
        ids = [int(p) // abs(channel_id) for p in parts[1:]]
    except (ValueError, UnicodeDecodeError):
        return None
    first, last = ids[0], ids[-1]
    if first < 1 or not 0 <= last - first < config.MAX_BATCH:
        return None
    return list(range(first, last + 1))


def forwarded_chat_id(message):
    origin = message.forward_origin
    chat = getattr(origin, "chat", None) or getattr(origin, "sender_chat", None)
    return getattr(chat, "id", None)


async def missing_channels(bot, user_id):
    """Force-sub channels the user has not joined."""
    missing = []
    for channel in bot.settings["force_subs"]:
        try:
            member = await safe(bot.get_chat_member, channel["id"], user_id)
        except UserNotParticipant:
            missing.append(channel)
            continue
        except RPCError as e:
            # e.g. bot was removed from the channel: don't lock every user out
            bot.log.warning("Force sub check failed for %s: %s", channel["id"], e)
            continue
        if member.status in (ChatMemberStatus.BANNED, ChatMemberStatus.LEFT) or (
                member.status == ChatMemberStatus.RESTRICTED and not member.is_member):
            missing.append(channel)
    return missing


async def check_channel(bot, chat_ref):
    """Make sure `bot` is an admin who can invite in the channel. Returns {id, link, title}."""
    chat = await safe(bot.get_chat, chat_ref)
    me = await safe(bot.get_chat_member, chat.id, "me")
    if me.status != ChatMemberStatus.ADMINISTRATOR or not (
            me.privileges and me.privileges.can_invite_users):
        raise ValueError("Bot must be admin with 'Invite Users via Link' permission.")
    invite = await safe(bot.create_chat_invite_link, chat.id)
    return {"id": chat.id, "link": invite.invite_link, "title": chat.title}
