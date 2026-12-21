# (c) @adarsh-goel
# (c) @biisal
import os
import time
import string
import random
import asyncio
import contextlib
import aiofiles
import datetime
from biisal.utils.broadcast_helper import send_msg
from biisal.utils.database import Database
from biisal.bot import StreamBot
from biisal.vars import Var
from pyrogram import filters, Client
from pyrogram.types import Message

db = Database(Var.DATABASE_URL, Var.name)
Broadcast_IDs = {}


@StreamBot.on_message(filters.command("users") & filters.private)
async def sts(c: Client, m: Message):
    if m.from_user and m.from_user.id in Var.OWNER_ID:
        total_users = await db.total_users_count()
        total_videos = await db.total_videos_count()
        await m.reply_text(
            text=(
                f"<b>Bot Statistics</b>\n\n"
                f"• Total Users: <code>{total_users}</code>\n"
                f"• Indexed Videos: <code>{total_videos}</code>"
            ),
            quote=True,
        )


@StreamBot.on_message(
    filters.command("broadcast") & filters.private & filters.user(list(Var.OWNER_ID))
)
async def broadcast_(c: Client, m: Message):
    if not m.reply_to_message:
        return await m.reply_text(
            "<b>How to broadcast:</b>\nReply to any message (text, photo, video, etc.) with <code>/broadcast</code>.",
            quote=True,
        )

    out = await m.reply_text(
        text="<b>Broadcast started...</b>\nSending to all users now.",
        quote=True,
    )
    all_users = await db.get_all_users()
    broadcast_msg = m.reply_to_message
    while True:
        broadcast_id = "".join(random.choice(string.ascii_letters) for _ in range(3))
        if not Broadcast_IDs.get(broadcast_id):
            break

    start_time = time.time()
    total_users = await db.total_users_count()
    done = 0
    failed = 0
    success = 0
    Broadcast_IDs[broadcast_id] = dict(
        total=total_users, current=done, failed=failed, success=success
    )
    log_path = f"broadcast_{broadcast_id}.txt"

    try:
        async with aiofiles.open(log_path, "w", encoding="utf-8") as broadcast_log_file:
            async for user in all_users:
                sts_code, msg = await send_msg(
                    user_id=int(user["id"]),
                    message=broadcast_msg,
                )
                if msg is not None:
                    await broadcast_log_file.write(msg)
                if sts_code == 200:
                    success += 1
                else:
                    failed += 1
                if sts_code == 400:
                    await db.delete_user(user["id"])
                done += 1
                if Broadcast_IDs.get(broadcast_id) is None:
                    break
                Broadcast_IDs[broadcast_id].update(
                    dict(current=done, failed=failed, success=success)
                )
                if done % 25 == 0:
                    with contextlib.suppress(Exception):
                        await out.edit_text(
                            f"<b>Broadcasting...</b>\n"
                            f"Progress: <code>{done}/{total_users}</code>\n"
                            f"Success: <code>{success}</code> • Failed: <code>{failed}</code>"
                        )
    finally:
        Broadcast_IDs.pop(broadcast_id, None)

    completed_in = datetime.timedelta(seconds=int(time.time() - start_time))
    await asyncio.sleep(1)
    with contextlib.suppress(Exception):
        await out.delete()

    summary = (
        f"<b>Broadcast Completed in</b> <code>{completed_in}</code>\n\n"
        f"• Total Users: <code>{total_users}</code>\n"
        f"• Delivered: <code>{success}/{done}</code>\n"
        f"• Failed: <code>{failed}</code>"
    )
    if failed == 0:
        await m.reply_text(text=summary, quote=True)
    else:
        await m.reply_document(document=log_path, caption=summary, quote=True)

    with contextlib.suppress(FileNotFoundError):
        os.remove(log_path)
