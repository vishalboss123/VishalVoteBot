import asyncio
from urllib.parse import urlparse

from pyrogram import Client, filters
from pyrogram.enums import ButtonStyle
from pyrogram.errors import FloodWait
from pyrogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

import database as db
from config import OWNER_ID
from utils.decorators import owner_only


_SEND_LOCK = asyncio.Lock()
_CANCEL_EVENT = asyncio.Event()
_STYLES = {
    "blue": ButtonStyle.PRIMARY, "primary": ButtonStyle.PRIMARY,
    "green": ButtonStyle.SUCCESS, "success": ButtonStyle.SUCCESS,
    "red": ButtonStyle.DANGER, "danger": ButtonStyle.DANGER,
}
_MAX_BUTTONS = 100
_MAX_PER_ROW = 8


def _keyboard(buttons):
    if not buttons:
        return None
    rows = {}
    for item in sorted(buttons, key=lambda b: (int(b.get("row", 1)), int(b.get("order", 0)))):
        kwargs = {"url": item["url"], "style": _STYLES[item["color"]]}
        if item.get("emoji_id"):
            kwargs["icon_custom_emoji_id"] = item["emoji_id"]
        rows.setdefault(int(item["row"]), []).append(InlineKeyboardButton(item["text"], **kwargs))
    return InlineKeyboardMarkup([rows[key] for key in sorted(rows)])


def _valid_url(value):
    parsed = urlparse(value)
    return parsed.scheme in ("https", "http") and bool(parsed.netloc)


async def _send_broadcast(client, owner_id, draft, status_message):
    if _SEND_LOCK.locked():
        await status_message.edit_text("⚠️ A broadcast is already running. Please wait.")
        return

    async with _SEND_LOCK:
        _CANCEL_EVENT.clear()
        sent = failed = skipped = 0
        total = 0
        cancelled = False
        try:
            await db.save_broadcast_draft(owner_id, {**draft, "status": "sending"})
            users = await db.get_broadcast_user_ids()
            total = len(users)
            keyboard = _keyboard(draft.get("buttons", []))
            await status_message.edit_text(
                f"📣 <b>Broadcast started</b>\\n\\nTotal registered users: <b>{total}</b>"
            )

            for user_id in users:
                if _CANCEL_EVENT.is_set():
                    cancelled = True
                    break
                if user_id == owner_id or await db.is_user_banned(user_id):
                    skipped += 1
                    continue

                while True:
                    try:
                        await client.copy_message(
                            chat_id=user_id,
                            from_chat_id=draft["source_chat_id"],
                            message_id=draft["source_message_id"],
                            reply_markup=keyboard
                        )
                        sent += 1
                        await asyncio.sleep(0.05)
                        break
                    except FloodWait as exc:
                        wait_seconds = max(1, int(getattr(exc, "value", 1)))
                        print(f"[BROADCAST] FloodWait {wait_seconds}s")
                        await asyncio.sleep(wait_seconds)
                    except Exception as exc:
                        failed += 1
                        print(f"[BROADCAST] Failed for {user_id}: {exc}")
                        break

            if cancelled:
                await db.save_broadcast_draft(owner_id, {**draft, "status": "draft"})
            else:
                await db.delete_broadcast_draft(owner_id)

            await status_message.edit_text(
                ("🛑 <b>Broadcast stopped</b>" if cancelled else "✅ <b>Broadcast completed</b>")
                + f"\\n\\n👥 Total users: <b>{total}</b>"
                + f"\\n✅ Sent: <b>{sent}</b>"
                + f"\\n❌ Failed: <b>{failed}</b>"
                + f"\\n⏭ Skipped (owner/banned): <b>{skipped}</b>"
                + ("\\nDraft preserved. Use /bcsend to send again." if cancelled else "\\n🏁 All recipients processed.")
            )
        except Exception as exc:
            print(f"[BROADCAST] Fatal error: {exc}")
            await db.save_broadcast_draft(owner_id, {**draft, "status": "draft"})
            try:
                await status_message.edit_text(
                    f"❌ <b>Broadcast paused due to an error.</b>\\n<code>{str(exc)[:300]}</code>\\n\\n"
                    "Your draft has been preserved. Fix the issue and use /bcsend again."
                )
            except Exception:
                pass
        finally:
            _CANCEL_EVENT.clear()


def register_broadcast_handlers(app: Client):

    @app.on_message(filters.command("broadcast") & filters.private)
    @owner_only
    async def broadcast_start(client: Client, message: Message):
        print(f"[BROADCAST] STEP 1 /broadcast handler entered owner_id={getattr(getattr(message, 'from_user', None), 'id', None)}")
        try:
            print("[BROADCAST] STEP 2 saving awaiting_content draft")
            await asyncio.wait_for(db.save_broadcast_draft(OWNER_ID, {
                "status": "awaiting_content", "buttons": [],
                "source_chat_id": None, "source_message_id": None
            }), timeout=15)
            print("[BROADCAST] STEP 3 draft saved")
            await asyncio.wait_for(message.reply(
                "📣 <b>Broadcast setup started</b>\n\n"
                "Ab apna text/photo/video ya supported media message bhejo. "
                "Uske baad buttons add kar sakte ho.\n\nCancel: <code>/bccancel</code>"
            ), timeout=12)
            print("[BROADCAST] STEP 4 setup reply sent")
        except Exception as exc:
            print(f"[BROADCAST_ERROR] {type(exc).__name__}: {exc}")
            import traceback
            traceback.print_exc()
            try:
                await asyncio.wait_for(message.reply(
                    "❌ <b>/broadcast start failed.</b> Heroku logs mein "
                    "<code>[BROADCAST_ERROR]</code> check karo."
                ), timeout=12)
            except Exception as reply_exc:
                print(f"[BROADCAST_ERROR] error reply failed: {type(reply_exc).__name__}: {reply_exc}")

    # Keep this handler broad at registration time and authorize dynamically.
    # This avoids a stale/invalid OWNER_ID filter silently preventing capture.
    @app.on_message(filters.private, group=10)
    async def capture_broadcast_content(client: Client, message: Message):
        sender = getattr(message, "from_user", None)
        try:
            owner_id = int(OWNER_ID)
        except (TypeError, ValueError):
            owner_id = 0
        if not owner_id or not sender or getattr(sender, "id", None) != owner_id:
            return

        print(f"[BROADCAST] CAPTURE STEP 1 owner message_id={getattr(message, 'id', None)}")
        try:
            text_content = getattr(message, "text", None)
            if text_content and text_content.lstrip().startswith("/"):
                return
            print("[BROADCAST] CAPTURE STEP 2 reading draft")
            draft = await asyncio.wait_for(db.get_broadcast_draft(owner_id), timeout=15)
            print(f"[BROADCAST] CAPTURE STEP 3 draft status={(draft or {}).get('status')}")
            if not draft or draft.get("status") != "awaiting_content":
                return

            media = getattr(message, "media", None)
            has_supported_media = any(
                getattr(message, field, None) is not None
                for field in ("photo", "document", "video", "animation", "audio", "voice", "video_note", "sticker")
            )
            if not (text_content or getattr(message, "caption", None) or media or has_supported_media):
                await message.reply("❌ Text ya supported media message bhejo.")
                return

            chat = getattr(message, "chat", None)
            message_id = getattr(message, "id", None) or getattr(message, "message_id", None)
            if chat is None or message_id is None:
                await message.reply("❌ Message details read nahi ho paaye. Dobara content bhejo.")
                return
            await asyncio.wait_for(db.save_broadcast_draft(owner_id, {
                **draft, "source_chat_id": chat.id,
                "source_message_id": message_id, "status": "draft"
            }), timeout=15)
            print("[BROADCAST] CAPTURE STEP 4 draft content saved")
            await message.reply(
                "✅ <b>Broadcast content saved.</b>\n\n"
                "Button add karne ke liye:\n"
                "<code>/bcaddbutton Text | https://example.com | blue | 1 | emoji_id</code>\n"
                "Colour: blue / green / red. Emoji ID optional hai.\n"
                "Commands: /bclist, /bcremove, /bcpreview, /bcsend, /bccancel"
            )
        except Exception as exc:
            print(f"[BROADCAST_CAPTURE_ERROR] {type(exc).__name__}: {exc}")
            import traceback
            traceback.print_exc()
            try:
                await message.reply(
                    "❌ <b>Broadcast content save failed.</b> "
                    "Draft preserve karne ki koshish ki gayi. Heroku logs mein "
                    "<code>[BROADCAST_CAPTURE_ERROR]</code> check karo."
                )
            except Exception as reply_exc:
                print(f"[BROADCAST_CAPTURE_ERROR] Could not send error reply: {reply_exc}")

    @app.on_message(filters.command("bcaddbutton") & filters.private)
    @owner_only
    async def bc_add_button(client: Client, message: Message):
        draft = await db.get_broadcast_draft(OWNER_ID)
        if not draft or draft.get("status") != "draft":
            await message.reply("Pehle /broadcast start karke content bhejo.")
            return
        raw = message.text.split(maxsplit=1)
        if len(raw) < 2:
            await message.reply("Usage: <code>/bcaddbutton Text | URL | blue/green/red | row | emoji_id</code>")
            return
        parts = [part.strip() for part in raw[1].split("|")]
        if len(parts) < 3 or len(parts) > 5:
            await message.reply("Format: <code>/bcaddbutton Text | URL | blue/green/red | row | emoji_id</code>")
            return
        label, url, color = parts[:3]
        row_text = parts[3] if len(parts) >= 4 and parts[3] else "1"
        emoji_id = parts[4] if len(parts) == 5 else ""
        color = color.lower()
        try:
            row = int(row_text)
        except ValueError:
            await message.reply("❌ Row number numeric hona chahiye.")
            return
        buttons = list(draft.get("buttons", []))
        if not label or len(label) > 64 or not _valid_url(url):
            await message.reply("❌ Button text max 64 characters aur URL valid http/https hona chahiye.")
            return
        if color not in _STYLES or row < 1 or row > 100 or (emoji_id and not emoji_id.isdigit()):
            await message.reply("❌ Colour blue/green/red, row 1-100 aur numeric emoji ID use karo.")
            return
        if len(buttons) >= _MAX_BUTTONS:
            await message.reply("❌ Telegram button limit reached (100).")
            return
        if sum(1 for b in buttons if int(b.get("row", 1)) == row) >= _MAX_PER_ROW:
            await message.reply("❌ Ek row mein maximum 8 buttons allowed hain.")
            return
        buttons.append({
            "text": label, "url": url, "color": color, "row": row,
            "emoji_id": emoji_id or None, "order": len(buttons)
        })
        await db.save_broadcast_draft(OWNER_ID, {**draft, "buttons": buttons})
        await message.reply(f"✅ Button #{len(buttons)} added ({color}, row {row}).")

    @app.on_message(filters.command("bclist") & filters.private)
    @owner_only
    async def bc_list(client: Client, message: Message):
        draft = await db.get_broadcast_draft(OWNER_ID)
        if not draft:
            await message.reply("No active draft. Use /broadcast.")
            return
        buttons = draft.get("buttons", [])
        if not buttons:
            await message.reply("Abhi koi button add nahi hai.")
            return
        lines = ["🔘 <b>Broadcast buttons</b>"]
        for i, item in enumerate(buttons, 1):
            lines.append(f"{i}. {item['text']} — {item['color']} — row {item['row']}\n   {item['url']}")
        await message.reply("\n".join(lines))

    @app.on_message(filters.command("bcremove") & filters.private)
    @owner_only
    async def bc_remove(client: Client, message: Message):
        draft = await db.get_broadcast_draft(OWNER_ID)
        args = message.text.split()
        if not draft or len(args) != 2 or not args[1].isdigit():
            await message.reply("Usage: <code>/bcremove BUTTON_NUMBER</code>")
            return
        buttons = list(draft.get("buttons", []))
        index = int(args[1]) - 1
        if index < 0 or index >= len(buttons):
            await message.reply("Button number nahi mila.")
            return
        buttons.pop(index)
        for i, item in enumerate(buttons):
            item["order"] = i
        await db.save_broadcast_draft(OWNER_ID, {**draft, "buttons": buttons})
        await message.reply("✅ Button removed.")

    @app.on_message(filters.command("bcpreview") & filters.private)
    @owner_only
    async def bc_preview(client: Client, message: Message):
        draft = await db.get_broadcast_draft(OWNER_ID)
        if not draft or not draft.get("source_message_id"):
            await message.reply("Pehle /broadcast mein content bhejo.")
            return
        await message.reply("👁 <b>Broadcast preview:</b>")
        await client.copy_message(
            chat_id=message.chat.id, from_chat_id=draft["source_chat_id"],
            message_id=draft["source_message_id"], reply_markup=_keyboard(draft.get("buttons", []))
        )

    @app.on_message(filters.command("bcsend") & filters.private)
    @owner_only
    async def bc_send_prompt(client: Client, message: Message):
        draft = await db.get_broadcast_draft(OWNER_ID)
        if not draft or not draft.get("source_message_id"):
            await message.reply("Pehle /broadcast mein content bhejo.")
            return
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ Confirm Broadcast", callback_data="broadcast_confirm"),
            InlineKeyboardButton("❌ Cancel", callback_data="broadcast_cancel")
        ]])
        await message.reply(
            "⚠️ <b>Final confirmation</b>\nBroadcast registered bot users ko bheja jayega. "
            "Confirm karne ke baad sending start hogi.", reply_markup=keyboard
        )

    @app.on_callback_query(filters.regex(r"^broadcast_(confirm|cancel)$"))
    async def bc_confirm_callback(client: Client, query: CallbackQuery):
        if query.from_user.id != int(OWNER_ID):
            await query.answer("Owner only!", show_alert=True)
            return
        await query.answer()
        if query.data == "broadcast_cancel":
            await query.message.edit_text("Broadcast confirmation cancelled. Draft safe hai.")
            return
        draft = await db.get_broadcast_draft(OWNER_ID)
        if not draft or not draft.get("source_message_id") or draft.get("status") == "sending":
            await query.message.edit_text("❌ Draft unavailable or already sending.")
            return
        await _send_broadcast(client, OWNER_ID, draft, query.message)

    @app.on_message(filters.command("bccancel") & filters.private)
    @owner_only
    async def bc_cancel(client: Client, message: Message):
        draft = await db.get_broadcast_draft(OWNER_ID)
        if draft and draft.get("status") == "sending":
            if _SEND_LOCK.locked():
                _CANCEL_EVENT.set()
                await message.reply("🛑 Cancellation requested. Current send will stop safely.")
            else:
                await db.save_broadcast_draft(OWNER_ID, {**draft, "status": "draft"})
                await message.reply("✅ Stale broadcast state recovered. Draft is ready again.")
            return
        await db.delete_broadcast_draft(OWNER_ID)
        await message.reply("✅ Broadcast draft cancelled.")
