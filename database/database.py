import secrets
import time

from pymongo import AsyncMongoClient

from config import DB_URL, DB_NAME

db = None


def init():
    global db
    db = AsyncMongoClient(DB_URL)[DB_NAME]


# ---------- users (main bot keeps the old "users" collection) ----------
def _users(bot):
    if bot.is_main:
        return db["users"], {}
    return db["clone_users"], {"bot_id": bot.bot_id}


async def add_user(bot, user_id):
    col, extra = _users(bot)
    key = user_id if bot.is_main else f"{bot.bot_id}:{user_id}"
    await col.update_one({"_id": key}, {"$set": {"user_id": user_id, **extra}}, upsert=True)


async def all_users(bot):
    col, query = _users(bot)
    return [doc.get("user_id", doc["_id"]) async for doc in col.find(query)]


async def del_user(bot, user_id):
    col, _ = _users(bot)
    await col.delete_one({"_id": user_id if bot.is_main else f"{bot.bot_id}:{user_id}"})


# ---------- links ----------
async def save_link(bot_id, data):
    code = secrets.token_urlsafe(12)  # random, so links cannot be guessed
    await db["links"].insert_one({"_id": code, "bot_id": bot_id, **data})
    return code


async def get_link(bot_id, code):
    return await db["links"].find_one({"_id": code, "bot_id": bot_id})


# ---------- clones ----------
async def get_clone(bot_id):
    return await db["clones"].find_one({"_id": bot_id})


async def save_clone(bot_id, **fields):
    await db["clones"].update_one({"_id": bot_id}, {"$set": fields}, upsert=True)


async def delete_clone(bot_id):
    await db["clones"].delete_one({"_id": bot_id})


async def list_clones(owner_id=None):
    query = {} if owner_id is None else {"owner_id": owner_id}
    return [doc async for doc in db["clones"].find(query)]


# ---------- saved login sessions (avoids login flood-waits after restarts) ----------
async def get_session(bot_id):
    doc = await db["sessions"].find_one({"_id": bot_id})
    return doc["session"] if doc else None


async def save_session(bot_id, session):
    await db["sessions"].update_one({"_id": bot_id}, {"$set": {"session": session}}, upsert=True)


async def delete_session(bot_id):
    await db["sessions"].delete_one({"_id": bot_id})


# ---------- auto delete (survives restarts) ----------
async def add_delete_job(bot_id, chat_id, message_ids, notice_id, link, delay):
    await db["delete_jobs"].insert_one({
        "_id": secrets.token_hex(12), "bot_id": bot_id, "chat_id": chat_id,
        "message_ids": message_ids, "notice_id": notice_id, "link": link,
        "due": time.time() + delay,
    })


async def due_delete_jobs():
    return [doc async for doc in db["delete_jobs"].find({"due": {"$lte": time.time()}})]


async def remove_delete_job(job_id):
    await db["delete_jobs"].delete_one({"_id": job_id})


# ---------- clone file backups to the Bin channel ----------
async def add_backup(bot_id, chat_id, message_id):
    await db["backups"].insert_one({
        "_id": secrets.token_hex(12), "bot_id": bot_id, "chat_id": chat_id,
        "message_id": message_id, "tries": 0, "at": time.time(),
    })


async def next_backup(bot_ids):
    query = {"bot_id": {"$in": list(bot_ids)}, "at": {"$lte": time.time()}}
    return await db["backups"].find_one(query, sort=[("at", 1)])


async def retry_backup(job):
    tries = job["tries"] + 1
    if tries >= 3:
        await remove_backup(job["_id"])
    else:
        await db["backups"].update_one({"_id": job["_id"]},
                                       {"$set": {"tries": tries, "at": time.time() + 60 * tries}})


async def remove_backup(job_id):
    await db["backups"].delete_one({"_id": job_id})
