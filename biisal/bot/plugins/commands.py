import html
import logging
import re
import time

from pyrogram import filters
from pyrogram.errors import UserNotParticipant
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message

from biisal import StartTime
from biisal.bot import StreamBot
from biisal.utils.database import (
    DEFAULT_SOCIAL_LINKS,
    SOCIAL_LINK_LABELS,
    Database,
    normalize_social_url,
)
from biisal.utils.firebase_config import get_mrdb_download_url
from biisal.utils.human_readable import humanbytes
from biisal.utils.time_format import get_readable_time
from biisal.vars import Var, bot_name

logger = logging.getLogger(__name__)
db = Database(Var.DATABASE_URL, Var.name)

# Tracks owner user_id -> social key while waiting for a new URL reply
_pending_social_edit = {}

_MRDB_CODE_RE = re.compile(r"\b(MRDB-\d+-[A-Za-z0-9]+)\b", re.IGNORECASE)
_MRDB_CONNECT_RE = re.compile(r"^connect_([A-Za-z0-9_-]{8,80})$", re.IGNORECASE)

SRT_TXT = (
    "<b>Hey {}!</b>\n\n"
    "Send me any video or file and I'll instantly generate a <b>fast direct download</b> "
    "and <b>HD online stream link</b>.\n\n"
    "• Works in private chat & channels\n"
    "• Instant <code>MRDB</code> stream codes for the app\n"
    "• Tap <b>Help</b> below to learn more"
)


def _is_owner(user_id) -> bool:
    try:
        return bool(user_id is not None and int(user_id) in Var.OWNER_ID)
    except (TypeError, ValueError):
        return False


def _bot_username() -> str:
    return (getattr(StreamBot, "username", None) or "FileToSpeedLink_Bot").lstrip("@")


def _http_url_only(url: str) -> str:
    clean = (url or "").strip()
    if clean.lower().startswith(("http://", "https://", "tg://")):
        return clean
    return ""


async def _build_start_markup(user_id: int) -> InlineKeyboardMarkup:
    links = await db.get_social_links()
    app_download_url = await get_mrdb_download_url()

    row2 = [InlineKeyboardButton("👤 Developer", callback_data="aboutDev")]
    channel_url = _http_url_only(links.get("channel", ""))
    if channel_url:
        row2.append(InlineKeyboardButton("📢 Channel", url=channel_url))

    buttons = [
        [
            InlineKeyboardButton("ℹ️ About", callback_data="about"),
            InlineKeyboardButton("📖 Help", callback_data="help"),
        ],
        row2,
    ]
    if app_download_url:
        buttons.append(
            [InlineKeyboardButton("📱 Download MRDb App", url=app_download_url)]
        )
    if _is_owner(user_id):
        buttons.append(
            [InlineKeyboardButton("⚙️ Owner Panel", callback_data="owner_panel")]
        )
    return InlineKeyboardMarkup(buttons)


async def _build_dev_caption_and_markup():
    links = await db.get_social_links()
    tg_url = _http_url_only(links.get("telegram", ""))
    owner_name = html.escape(Var.OWNER_USERNAME or "nihh_all")
    owner_tag = (
        f"<a href='{tg_url}'>Nihal</a>" if tg_url else f"@{owner_name}"
    )
    email_raw = (links.get("email") or "").strip()
    email_line = ""
    if email_raw:
        clean_email = email_raw.replace("mailto:", "").split("?")[0]
        email_line = f"\n\nEmail: <code>{html.escape(clean_email)}</code>"

    caption = (
        f"<b>Developer:</b> {owner_tag}\n"
        f"Built with Python, Pyrogram, aiohttp, FFmpeg &amp; MongoDB."
        f"{email_line}"
    )

    btn_candidates = []
    for key, label in (
        ("instagram", "Instagram"),
        ("github", "GitHub"),
        ("telegram", "Telegram"),
        ("whatsapp", "WhatsApp"),
        ("channel", "Channel"),
        ("support", "Support"),
    ):
        url = _http_url_only(links.get(key, ""))
        if url:
            btn_candidates.append(InlineKeyboardButton(label, url=url))

    rows = [btn_candidates[i : i + 2] for i in range(0, len(btn_candidates), 2)]
    rows.append(
        [
            InlineKeyboardButton("🏠 Home", callback_data="start"),
            InlineKeyboardButton("✖ Close", callback_data="close_data"),
        ]
    )
    return caption, InlineKeyboardMarkup(rows)


async def _render_socials_panel():
    links = await db.get_social_links()
    lines = ["<b>Edit Social Media Links</b>\n"]
    for key, label in SOCIAL_LINK_LABELS.items():
        val = (links.get(key) or "").strip()
        display = html.escape(val) if val else "<i>Hidden</i>"
        lines.append(f"• <b>{label}:</b> {display}")
    lines.append(
        "\nTap a button below to update it, or use:\n"
        "<code>/setsocial &lt;name&gt; &lt;url|off&gt;</code>"
    )

    edit_buttons = [
        InlineKeyboardButton(f"✏️ {label}", callback_data=f"edit_social_{key}")
        for key, label in SOCIAL_LINK_LABELS.items()
    ]
    rows = [edit_buttons[i : i + 2] for i in range(0, len(edit_buttons), 2)]
    rows.append(
        [
            InlineKeyboardButton("🔄 Reset Defaults", callback_data="reset_socials"),
            InlineKeyboardButton("⚙️ Owner Panel", callback_data="owner_panel"),
        ]
    )
    rows.append([InlineKeyboardButton("✖ Close", callback_data="close_data")])
    return "\n".join(lines), InlineKeyboardMarkup(rows)


async def _render_admin_panel():
    total_users = await db.total_users_count()
    total_videos = await db.total_videos_count()
    total_banned = await db.total_banned_count()
    uptime = get_readable_time(time.time() - StartTime)

    text = (
        f"<b>Owner Control Panel</b>\n\n"
        f"• Bot: @{_bot_username()}\n"
        f"• Uptime: <code>{uptime}</code>\n"
        f"• Users: <code>{total_users}</code>\n"
        f"• Indexed Videos: <code>{total_videos}</code>\n"
        f"• Banned IDs: <code>{total_banned}</code>\n\n"
        f"<b>Owner Commands:</b>\n"
        f"• <code>/socials</code> — Edit social media URLs\n"
        f"• <code>/broadcast</code> — Reply to a message to send to all users\n"
        f"• <code>/ban &lt;id&gt;</code> / <code>/unban &lt;id&gt;</code> — Manage bans\n"
        f"• <code>/users</code> — Quick user &amp; video count"
    )
    markup = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🔗 Edit Social Links", callback_data="manage_socials")],
            [
                InlineKeyboardButton("🔄 Refresh", callback_data="owner_panel"),
                InlineKeyboardButton("🏠 Home", callback_data="start"),
            ],
            [InlineKeyboardButton("✖ Close", callback_data="close_data")],
        ]
    )
    return text, markup


async def _check_updates_channel(b, m: Message) -> bool:
    """Returns True if the user is allowed to proceed, False if blocked/handled."""
    if Var.UPDATES_CHANNEL == "None":
        return True
    links = await db.get_social_links()
    support_url = (
        _http_url_only(links.get("support", ""))
        or _http_url_only(links.get("telegram", ""))
        or "https://t.me/nihh_all"
    )
    try:
        user = await b.get_chat_member(Var.UPDATES_CHANNEL, m.chat.id)
        if user.status == "kicked":
            await b.send_message(
                chat_id=m.chat.id,
                text=(
                    f"<b>You are banned from using this bot.</b>\n"
                    f"Contact <a href='{support_url}'>Support</a> for help."
                ),
                disable_web_page_preview=True,
            )
            return False
        return True
    except UserNotParticipant:
        await StreamBot.send_photo(
            chat_id=m.chat.id,
            photo="https://telegra.ph/file/d033d7ef1da414f32fb22.jpg",
            caption=(
                "<b>Join our updates channel to continue!</b>\n\n"
                "Only channel subscribers can use this bot. "
                "Tap <b>Join Now</b> and try again."
            ),
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "📢 Join Now", url=f"https://t.me/{Var.UPDATES_CHANNEL}"
                        ),
                        InlineKeyboardButton("💬 Support", url=support_url),
                    ]
                ]
            ),
        )
        return False
    except Exception:
        await b.send_message(
            chat_id=m.chat.id,
            text=f"<b>Something went wrong.</b> Contact <a href='{support_url}'>Support</a>.",
            disable_web_page_preview=True,
        )
        return False


async def _send_video_by_code(m: Message, code: str):
    doc = await db.get_video_by_code(code)
    if not doc:
        return await m.reply_text(
            f"No video found for code <code>{html.escape(code.upper())}</code>.",
            quote=True,
        )
    msg_id = doc.get("msg_id")
    file_hash = (doc.get("hash") or "").strip()
    file_name = doc.get("title") or doc.get("file_name") or f"video_{msg_id}.mkv"
    file_size = humanbytes(int(doc.get("file_size") or 0))
    stream_code = doc.get("stream_code") or f"MRDB-{msg_id}-{file_hash.upper()}"
    stream_link = f"{Var.URL}watch/{file_hash}{msg_id}"
    dl_link = f"{Var.URL}{file_hash}{msg_id}?dl=1"

    await m.reply_text(
        text=(
            f"<b>{html.escape(str(file_name))}</b>\n"
            f"Size: <code>{file_size}</code>\n"
            f"Code: <code>{html.escape(stream_code)}</code>"
        ),
        quote=True,
        disable_web_page_preview=True,
        reply_markup=InlineKeyboardMarkup(
            [
                [
                    InlineKeyboardButton("🎬 Watch Online", url=stream_link),
                    InlineKeyboardButton("📥 Download", url=dl_link),
                ]
            ]
        ),
    )


@StreamBot.on_message(filters.command("start") & filters.private)
async def start(b, m: Message):
    full_name = " ".join(
        p for p in [m.from_user.first_name, m.from_user.last_name] if p
    ).strip()
    uname = m.from_user.username or ""
    if not await db.is_user_exist(m.from_user.id):
        await db.add_user(m.from_user.id, name=full_name, username=uname)
        await b.send_message(
            Var.NEW_USER_LOG,
            f"**New User Joined:** [{m.from_user.first_name}](tg://user?id={m.from_user.id}) (`{m.from_user.id}`)",
        )
    else:
        await db.update_user_profile(m.from_user.id, name=full_name, username=uname)

    if not await _check_updates_channel(b, m):
        return

    # Support deep-link `/start connect_<token>` from MRDb app auth
    if len(m.command) > 1:
        arg = m.command[1].strip()
        m_connect = _MRDB_CONNECT_RE.match(arg)
        if m_connect:
            token = m_connect.group(1)
            await db.save_telegram_link_token(
                token=token,
                telegram_user_id=m.from_user.id,
                username=uname,
                first_name=m.from_user.first_name or "",
                last_name=m.from_user.last_name or "",
                is_owner=_is_owner(m.from_user.id),
            )
            return_url = f"{Var.URL}api/link/open?token={token}"
            return await m.reply_text(
                text=(
                    "<b>✅ MRDb Account Connected!</b>\n\n"
                    f"Linked Telegram user: <b>{html.escape(full_name or m.from_user.first_name or 'User')}</b> "
                    f"(<code>{m.from_user.id}</code>)\n\n"
                    "Tap <b>Open MRDb App</b> below (or switch back to MRDb) — it will auto-verify automatically.\n"
                    "Any movie or video file you send here will show up in your MRDb Cloud Stream."
                ),
                quote=True,
                disable_web_page_preview=True,
                reply_markup=InlineKeyboardMarkup(
                    [
                        [
                            InlineKeyboardButton(
                                "📱 Open MRDb App",
                                url=return_url,
                            )
                        ]
                    ]
                ),
            )

    # Support deep-link `/start MRDB-...`
    if len(m.command) > 1 and _MRDB_CODE_RE.match(m.command[1].strip()):
        return await _send_video_by_code(m, m.command[1].strip())

    markup = await _build_start_markup(m.from_user.id)
    await StreamBot.send_photo(
        chat_id=m.chat.id,
        photo="https://telegra.ph/file/c0da896e59beb1c30f585.jpg",
        caption=SRT_TXT.format(m.from_user.mention(style="html")),
        reply_markup=markup,
    )


@StreamBot.on_message(filters.command("help") & filters.private)
async def help_cd(b, m: Message):
    if not await db.is_user_exist(m.from_user.id):
        await db.add_user(m.from_user.id)
        await b.send_message(
            Var.NEW_USER_LOG,
            f"**New User Joined:** [{m.from_user.first_name}](tg://user?id={m.from_user.id}) (`{m.from_user.id}`)",
        )
    if not await _check_updates_channel(b, m):
        return

    links = await db.get_social_links()
    row1 = []
    channel_url = _http_url_only(links.get("channel", ""))
    support_url = _http_url_only(links.get("support", "")) or _http_url_only(
        links.get("telegram", "")
    )
    if channel_url:
        row1.append(InlineKeyboardButton("📢 Channel", url=channel_url))
    if support_url:
        row1.append(InlineKeyboardButton("💬 Support", url=support_url))

    rows = []
    if row1:
        rows.append(row1)
    rows.append([InlineKeyboardButton("🏠 Home", callback_data="start")])

    await StreamBot.send_photo(
        chat_id=m.chat.id,
        photo="https://telegra.ph/file/d033d7ef1da414f32fb22.jpg",
        caption=(
            "<b>How to Use This Bot</b>\n\n"
            "1. Send or forward any video/file here for instant <b>Watch Online</b> &amp; <b>Direct Download</b> links.\n"
            "2. Add me as Admin in your channel (with Edit Messages permission) to attach links automatically.\n"
            "3. Send any <code>MRDB-...</code> stream code here to quickly fetch its Watch &amp; Download buttons.\n\n"
            "Useful commands: /ping • /myid • /code"
        ),
        reply_markup=InlineKeyboardMarkup(rows),
    )


@StreamBot.on_message(filters.command("ping") & filters.private)
async def ping_cmd(b, m: Message):
    t0 = time.monotonic()
    sent = await m.reply_text("Checking...", quote=True)
    ms = int((time.monotonic() - t0) * 1000)
    uptime = get_readable_time(time.time() - StartTime)
    await sent.edit_text(
        f"<b>Pong!</b> <code>{ms} ms</code>\n"
        f"• Bot: @{_bot_username()}\n"
        f"• Uptime: <code>{uptime}</code>"
    )


@StreamBot.on_message(filters.command("myid") & filters.private)
async def myid_cmd(b, m: Message):
    uname = f"@{m.from_user.username}" if m.from_user.username else "None"
    await m.reply_text(
        f"<b>Your Telegram Info</b>\n"
        f"• User ID: <code>{m.from_user.id}</code>\n"
        f"• Username: <code>{html.escape(uname)}</code>",
        quote=True,
    )


@StreamBot.on_message(filters.command("code") & filters.private)
async def code_cmd(b, m: Message):
    if len(m.command) < 2:
        return await m.reply_text(
            "Send a stream code like:\n<code>/code MRDB-123-ABCDEF</code>\n"
            "Or just paste the code directly in chat!",
            quote=True,
        )
    await _send_video_by_code(m, m.command[1].strip())


@StreamBot.on_message(
    filters.command(["admin", "stats"]) & filters.private & filters.user(list(Var.OWNER_ID))
)
async def admin_panel_cmd(b, m: Message):
    text, markup = await _render_admin_panel()
    await m.reply_text(text=text, reply_markup=markup, quote=True)


@StreamBot.on_message(
    filters.command(["socials", "setlinks"]) & filters.private & filters.user(list(Var.OWNER_ID))
)
async def socials_cmd(b, m: Message):
    _pending_social_edit.pop(m.from_user.id, None)
    text, markup = await _render_socials_panel()
    await m.reply_text(
        text=text,
        reply_markup=markup,
        disable_web_page_preview=True,
        quote=True,
    )


@StreamBot.on_message(
    filters.command("setsocial") & filters.private & filters.user(list(Var.OWNER_ID))
)
async def setsocial_cmd(b, m: Message):
    parts = m.text.split(None, 2)
    if len(parts) < 3:
        keys = ", ".join(SOCIAL_LINK_LABELS.keys())
        return await m.reply_text(
            f"<b>Usage:</b> <code>/setsocial &lt;platform&gt; &lt;url|off&gt;</code>\n"
            f"<b>Platforms:</b> <code>{keys}</code>\n"
            f"<b>Example:</b> <code>/setsocial instagram @nihh____al</code>\n"
            f"Or use /socials for interactive buttons.",
            quote=True,
        )
    key = parts[1].strip().lower()
    raw_val = parts[2].strip()
    if key not in DEFAULT_SOCIAL_LINKS:
        keys = ", ".join(SOCIAL_LINK_LABELS.keys())
        return await m.reply_text(
            f"Unknown platform <code>{html.escape(key)}</code>.\nAvailable: <code>{keys}</code>",
            quote=True,
        )
    try:
        normalized = normalize_social_url(key, raw_val)
    except ValueError as err:
        return await m.reply_text(f"<b>Invalid value:</b> {html.escape(str(err))}", quote=True)

    await db.save_social_links({key: normalized})
    label = SOCIAL_LINK_LABELS[key]
    status_txt = f"<code>{html.escape(normalized)}</code>" if normalized else "<i>Hidden</i>"
    await m.reply_text(
        f"✅ Updated <b>{label}</b> → {status_txt}",
        disable_web_page_preview=True,
        quote=True,
    )


@StreamBot.on_message(filters.command("ban") & filters.user(Var.OWNER_ID))
async def do_ban(bot, message: Message):
    userid = message.text.split(" ", 2)[1] if len(message.text.split(" ", 1)) > 1 else None
    reason = message.text.split(" ", 2)[2] if len(message.text.split(" ", 2)) > 2 else None
    if not userid:
        return await message.reply(
            "<b>Please provide a user or channel ID:</b>\n"
            "<code>/ban 1234567899 [optional reason]</code>"
        )
    text = await message.reply("<b>Checking...</b>")
    banSts = await db.ban_user(userid)
    if banSts is True:
        await text.edit(
            text=(
                f"<b><code>{userid}</code> has been banned.</b>\n\n"
                f"Send a ban alert to this user?"
            ),
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "Yes ✅",
                            callback_data=f"sendAlert_{userid}_{reason if reason else 'no reason provided'}",
                        ),
                        InlineKeyboardButton("No ❌", callback_data=f"noAlert_{userid}"),
                    ],
                ]
            ),
        )
    else:
        await text.edit(f"<b><code>{userid}</code> is already banned.</b>")


@StreamBot.on_message(filters.command("unban") & filters.user(Var.OWNER_ID))
async def do_unban(bot, message: Message):
    userid = message.text.split(" ", 2)[1] if len(message.text.split(" ", 1)) > 1 else None
    if not userid:
        return await message.reply("Provide an ID: <code>/unban 1234567899</code>")
    text = await message.reply("<b>Checking...</b>")
    unban_chk = await db.is_unbanned(userid)
    if unban_chk is True:
        await text.edit(
            text=f"<b><code>{userid}</code> has been unbanned.</b>\nSend an unban alert?",
            reply_markup=InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "Yes ✅", callback_data=f"sendUnbanAlert_{userid}"
                        ),
                        InlineKeyboardButton(
                            "No ❌", callback_data=f"NoUnbanAlert_{userid}"
                        ),
                    ],
                ]
            ),
        )
    elif unban_chk is False:
        await text.edit("<b>User is not banned.</b>")
    else:
        await text.edit(f"<b>Failed to unban:</b> {unban_chk}")


@StreamBot.on_message(
    filters.private & filters.text & ~filters.regex(r"^/"),
    group=2,
)
async def private_text_handler(client, m: Message):
    if not m.from_user or not m.text:
        return
    uid = m.from_user.id

    # 1. Handle interactive owner social-link edit
    if uid in _pending_social_edit and _is_owner(uid):
        key = _pending_social_edit[uid]
        raw_val = m.text.strip()
        if raw_val.lower() in ("cancel", "/cancel"):
            _pending_social_edit.pop(uid, None)
            text, markup = await _render_socials_panel()
            return await m.reply_text(
                f"Cancelled.\n\n{text}",
                reply_markup=markup,
                disable_web_page_preview=True,
                quote=True,
            )
        try:
            normalized = normalize_social_url(key, raw_val)
        except ValueError as err:
            return await m.reply_text(
                f"<b>Invalid input:</b> {html.escape(str(err))}\n"
                "Try again, or send <code>cancel</code>.",
                quote=True,
            )
        _pending_social_edit.pop(uid, None)
        await db.save_social_links({key: normalized})
        text, markup = await _render_socials_panel()
        label = SOCIAL_LINK_LABELS.get(key, key)
        return await m.reply_text(
            f"✅ <b>{label}</b> updated!\n\n{text}",
            reply_markup=markup,
            disable_web_page_preview=True,
            quote=True,
        )

    # 2. Quick lookup when a user pastes an MRDB stream code
    match = _MRDB_CODE_RE.search(m.text)
    if match:
        await _send_video_by_code(m, match.group(1))


async def _edit_cb_message(query, text: str, markup: InlineKeyboardMarkup):
    """Works cleanly whether the callback message has a photo caption or plain text."""
    if query.message and query.message.caption is not None:
        await query.message.edit_caption(caption=text, reply_markup=markup)
    elif query.message:
        await query.message.edit_text(
            text=text, reply_markup=markup, disable_web_page_preview=True
        )


@StreamBot.on_callback_query()
async def cb_handler(client, query):
    data = query.data
    uid = query.from_user.id if query.from_user else 0

    if data == "close_data":
        _pending_social_edit.pop(uid, None)
        await query.message.delete()
        return

    if data == "start":
        markup = await _build_start_markup(uid)
        await _edit_cb_message(
            query, SRT_TXT.format(query.from_user.mention(style="html")), markup
        )

    elif data == "about":
        links = await db.get_social_links()
        tg_url = _http_url_only(links.get("telegram", ""))
        owner_tag = (
            f"<a href='{tg_url}'>Nihal</a>"
            if tg_url
            else f"@{html.escape(Var.OWNER_USERNAME or 'nihh_all')}"
        )
        await _edit_cb_message(
            query,
            (
                f"<b>{html.escape(bot_name)}</b> (@{_bot_username()})\n\n"
                f"• Owner: {owner_tag}\n"
                f"• Engine: Python 3 + Pyrogram + aiohttp + FFmpeg\n"
                f"• Database: MongoDB\n"
                f"• Features: Instant Direct Download (?dl=1), Adaptive Web Player &amp; MRDb App Sync"
            ),
            InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("🏠 Home", callback_data="start"),
                        InlineKeyboardButton("✖ Close", callback_data="close_data"),
                    ]
                ]
            ),
        )

    elif data == "help":
        await _edit_cb_message(
            query,
            "Where would you like to use this bot?",
            InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("📢 In a Channel", callback_data="channeluse"),
                        InlineKeyboardButton("💬 Private Chat", callback_data="usehere"),
                    ],
                    [
                        InlineKeyboardButton("🏠 Home", callback_data="start"),
                        InlineKeyboardButton("✖ Close", callback_data="close_data"),
                    ],
                ]
            ),
        )

    elif data == "usehere":
        await _edit_cb_message(
            query,
            (
                "<b>Private Chat Usage</b>\n\n"
                "1. Send or forward any video or document here.\n"
                "2. Tap <b>Watch Online</b> to stream in your browser or <b>Download</b> for instant download.\n"
                "3. Or paste an <code>MRDB-...</code> code anytime to pull up its links."
            ),
            InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton("⬅ Back", callback_data="help"),
                        InlineKeyboardButton("✖ Close", callback_data="close_data"),
                    ]
                ]
            ),
        )

    elif data == "channeluse":
        await _edit_cb_message(
            query,
            (
                "<b>Channel Usage</b>\n\n"
                "Add me to your channel as <b>Admin</b> with permission to <b>Edit Messages</b>.\n"
                "Every video/file posted there will automatically get Watch &amp; Download buttons."
            ),
            InlineKeyboardMarkup(
                [
                    [
                        InlineKeyboardButton(
                            "➕ Add Me to Channel",
                            url=f"https://t.me/{_bot_username()}?startchannel=true",
                        )
                    ],
                    [
                        InlineKeyboardButton("⬅ Back", callback_data="help"),
                        InlineKeyboardButton("✖ Close", callback_data="close_data"),
                    ],
                ]
            ),
        )

    elif data == "aboutDev":
        caption, markup = await _build_dev_caption_and_markup()
        await _edit_cb_message(query, caption, markup)

    elif data == "owner_panel":
        if not _is_owner(uid):
            return await query.answer("Owner only.", show_alert=True)
        _pending_social_edit.pop(uid, None)
        text, markup = await _render_admin_panel()
        await _edit_cb_message(query, text, markup)

    elif data == "manage_socials":
        if not _is_owner(uid):
            return await query.answer("Owner only.", show_alert=True)
        _pending_social_edit.pop(uid, None)
        text, markup = await _render_socials_panel()
        await _edit_cb_message(query, text, markup)

    elif data == "reset_socials":
        if not _is_owner(uid):
            return await query.answer("Owner only.", show_alert=True)
        _pending_social_edit.pop(uid, None)
        await db.reset_social_links()
        text, markup = await _render_socials_panel()
        await _edit_cb_message(query, f"✅ Reset to defaults.\n\n{text}", markup)

    elif data.startswith("edit_social_"):
        if not _is_owner(uid):
            return await query.answer("Owner only.", show_alert=True)
        key = data[len("edit_social_") :]
        if key not in DEFAULT_SOCIAL_LINKS:
            return await query.answer("Unknown social key.", show_alert=True)
        _pending_social_edit[uid] = key
        label = SOCIAL_LINK_LABELS[key]
        hint = {
            "whatsapp": "a WhatsApp URL (https://wa.me/...) or phone number with country code",
            "email": "an email address (e.g. you@gmail.com)",
            "telegram": "a Telegram URL or @username",
            "channel": "a Channel URL or @username",
            "support": "a Support URL or @username",
            "instagram": "an Instagram URL or @username",
            "github": "a GitHub URL or @username",
        }.get(key, "a valid URL")
        await query.message.reply_text(
            f"Send the new <b>{label}</b> link ({hint}).\n\n"
            f"• Send <code>off</code> to hide this button\n"
            f"• Send <code>cancel</code> to abort",
            quote=True,
        )
        await query.answer()

    elif data.startswith("sendAlert"):
        if not _is_owner(uid):
            return await query.answer("Owner only.", show_alert=True)
        parts = data.split("_", 2)
        user_id = int(parts[1].strip())
        reason = parts[2] if len(parts) > 2 else "no reason provided"
        if user_id > 0:
            try:
                await client.send_message(
                    user_id,
                    f"<b>You have been banned by the admin.</b>\nReason: {reason}",
                )
                await query.message.edit(
                    f"<b>Alert sent to <code>{user_id}</code></b>\nReason: {reason}"
                )
            except Exception as e:
                await query.message.edit(f"<b>Could not send alert:</b> {e}")
        else:
            await query.message.edit("<b>Channel IDs cannot receive private alerts.</b>")

    elif data.startswith("noAlert"):
        if not _is_owner(uid):
            return await query.answer("Owner only.", show_alert=True)
        user_id = int(data.split("_")[1].strip())
        await query.message.edit(f"<b><code>{user_id}</code> banned silently.</b>")

    elif data.startswith("sendUnbanAlert"):
        if not _is_owner(uid):
            return await query.answer("Owner only.", show_alert=True)
        user_id = int(data.split("_")[1].strip())
        if user_id > 0:
            try:
                await client.send_message(
                    user_id, "<b>Good news! You have been unbanned by the admin.</b>"
                )
                await query.message.edit(
                    f"<b>Unban alert sent to <code>{user_id}</code>.</b>"
                )
            except Exception as e:
                await query.message.edit(f"<b>Could not send alert:</b> {e}")
        else:
            await query.message.edit("<b>Channel IDs cannot receive private alerts.</b>")

    elif data.startswith("NoUnbanAlert"):
        if not _is_owner(uid):
            return await query.answer("Owner only.", show_alert=True)
        user_id = int(data.split("_")[1].strip())
        await query.message.edit(f"<b><code>{user_id}</code> unbanned silently.</b>")
