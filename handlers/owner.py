import asyncio
import datetime
from pyrogram import Client, filters
from pyrogram.types import Message, CallbackQuery
import database as db
from utils.decorators import owner_only
from utils.helpers import generate_redeem_code, generate_sub_id
from config import OWNER_ID


def register_owner_handlers(app: Client):

    @app.on_message(filters.command("ownerhelp") & filters.private)
    @owner_only
    async def owner_help_cmd(client: Client, message: Message):
        await message.reply(
            "👑 <b>OWNER COMMANDS</b>\n\n"
            "🔹 <code>/ownerhelp</code> — Show this owner command guide.\n"
            "🔹 <code>/createplan &lt;name&gt; &lt;days&gt; &lt;max_ga&gt; &lt;price&gt;</code> — Create a subscription plan.\n"
            "🔹 <code>/deleteplan &lt;name&gt;</code> — Delete a plan.\n"
            "🔹 <code>/listplans</code> — List all plans.\n"
            "🔹 <code>/gencode &lt;plan_name&gt;</code> — Generate a redeem code (valid for 12 hours).\n"
            "🔹 <code>/listcodes</code> — List unused active redeem codes.\n"
            "🔹 <code>/unban &lt;user_id&gt;</code> — Remove a user's ban.\n"
            "🔹 <code>/stats</code> — Show bot statistics.\n"
            "🔹 <code>/pendingpayments</code> — List submitted payment requests.\n"
            "🔹 <code>/approve &lt;user_id&gt;</code> / <code>/reject &lt;user_id&gt;</code> — Review a payment.\n"
            "🔹 <code>/cancelpayment &lt;user_id&gt;</code> — Cancel a submitted request.\n"
            "🔹 <code>/paymentstats</code> — Show payment request totals.\n"
            "🔹 <code>/setqr</code> / <code>/showqr</code> / <code>/deleteqr</code> — Manage QR image.\n"
            "🔹 <code>/setupi</code> / <code>/showupi</code> / <code>/deleteupi</code> — Manage guardian-authorised UPI display.\n"
            "🔹 <code>/setpayinfo &lt;text&gt;</code> / <code>/payinfo</code> / <code>/deletepayinfo</code> — Manage instructions.\n"
            "📣 <b>Broadcast:</b> <code>/broadcast</code> start; <code>/bcaddbutton</code> add styled URL button; <code>/bclist</code> list; <code>/bcremove N</code> remove; <code>/bcpreview</code> preview; <code>/bcsend</code> confirm/send; <code>/bccancel</code> cancel.\n\n"
            "🔒 <b>Security:</b> These owner commands are restricted by the OWNER_ID check."
        )


    async def process_purchase_decision(client: Client, user_id: int, decision: str):
        purchase = await db.claim_purchase_decision(user_id, decision)
        if not purchase:
            return False, "No submitted payment request found for this user."

        if decision == "approved":
            plan = None
            if purchase.get("plan_id"):
                plan = await db.get_plan_by_id(purchase["plan_id"])
            if not plan:
                plan = await db.get_plan_by_name(purchase.get("plan_name", ""))
            if not plan:
                await db.purchase_requests_col.update_one(
                    {"_id": purchase["_id"], "status": "approved"},
                    {"$set": {"status": "submitted"}, "$unset": {"decided_at": ""}}
                )
                return False, "Plan not found; request returned to review queue."

            sub_id = generate_sub_id()
            await db.create_subscription(
                user_id=user_id, plan_name=plan["name"], sub_id=sub_id,
                duration_days=purchase.get("duration_days") or plan["duration_days"],
                max_giveaways=purchase.get("max_giveaways") or plan["max_giveaways"]
            )
            try:
                from utils.helpers import format_subscription_info
                info = format_subscription_info(await db.get_subscription_info(user_id))
                await client.send_message(
                    chat_id=user_id,
                    text=f"🎉 <b>Purchase Approved!</b>\n\nYour <b>{plan['name']}</b> plan is active.\n\n{info}"
                )
            except Exception as e:
                print(f"[ERROR] Failed to notify user {user_id}: {e}")
            return True, f"Approved and activated {plan['name']} for {user_id}."

        status = "rejected" if decision == "rejected" else "cancelled"
        try:
            await client.send_message(
                chat_id=user_id,
                text=f"❌ <b>Purchase Request {status.title()}</b>\n\nYour request was {status} by the bot owner. Contact the owner if you need help."
            )
        except Exception as e:
            print(f"[ERROR] Failed to notify user {user_id}: {e}")
        return True, f"Request {status} for {user_id}."


    @app.on_message(filters.command("pendingpayments") & filters.private)
    @owner_only
    async def pending_payments_cmd(client: Client, message: Message):
        items = await db.get_submitted_purchases()
        if not items:
            await message.reply("📭 No submitted payment requests awaiting review.")
            return
        lines = ["💳 <b>Pending Payment Requests</b>", ""]
        for item in items:
            stamp = item.get("submitted_at") or item.get("created_at")
            when = stamp.strftime("%d/%m/%Y %H:%M UTC") if stamp else "N/A"
            lines.append(
                f"• User: <code>{item['user_id']}</code> | Plan: <b>{item.get('plan_name', 'N/A')}</b>\n"
                f"  Price: {item.get('plan_price', 'N/A')} | {when}"
            )
        lines.append("\nUse /approve USER_ID or /reject USER_ID.")
        await message.reply("\n".join(lines))


    @app.on_message(filters.command("approve") & filters.private)
    @owner_only
    async def approve_payment_cmd(client: Client, message: Message):
        args = message.text.split()
        if len(args) != 2 or not args[1].isdigit():
            await message.reply("Usage: <code>/approve USER_ID</code>")
            return
        ok, result = await process_purchase_decision(client, int(args[1]), "approved")
        await message.reply(("✅ " if ok else "⚠️ ") + result)


    @app.on_message(filters.command("reject") & filters.private)
    @owner_only
    async def reject_payment_cmd(client: Client, message: Message):
        args = message.text.split()
        if len(args) != 2 or not args[1].isdigit():
            await message.reply("Usage: <code>/reject USER_ID</code>")
            return
        ok, result = await process_purchase_decision(client, int(args[1]), "rejected")
        await message.reply(("✅ " if ok else "⚠️ ") + result)


    @app.on_message(filters.command("cancelpayment") & filters.private)
    @owner_only
    async def cancel_payment_cmd(client: Client, message: Message):
        args = message.text.split()
        if len(args) != 2 or not args[1].isdigit():
            await message.reply("Usage: <code>/cancelpayment USER_ID</code>")
            return
        ok, result = await process_purchase_decision(client, int(args[1]), "cancelled")
        await message.reply(("✅ " if ok else "⚠️ ") + result)


    @app.on_message(filters.command("paymentstats") & filters.private)
    @owner_only
    async def payment_stats_cmd(client: Client, message: Message):
        stats = await db.get_purchase_stats()
        await message.reply(
            "📊 <b>Payment Request Statistics</b>\n\n"
            f"Total: <b>{stats.get('total', 0)}</b>\n"
            f"Waiting for screenshot: <b>{stats.get('pending', 0)}</b>\n"
            f"Awaiting review: <b>{stats.get('submitted', 0)}</b>\n"
            f"Approved: <b>{stats.get('approved', 0)}</b>\n"
            f"Rejected: <b>{stats.get('rejected', 0)}</b>\n"
            f"Cancelled: <b>{stats.get('cancelled', 0)}</b>"
        )


    @app.on_message(filters.command("setupi") & filters.private)
    @owner_only
    async def set_upi_cmd(client: Client, message: Message):
        args = message.text.split(maxsplit=1)
        if len(args) < 2 or not args[1].strip():
            await message.reply("Usage: <code>/setupi authorised_UPI_ID</code>")
            return
        await db.set_upi_id(args[1].strip())
        await message.reply("✅ Guardian-authorised payment UPI detail saved.")


    @app.on_message(filters.command("showupi") & filters.private)
    @owner_only
    async def show_upi_cmd(client: Client, message: Message):
        upi = await db.get_upi_id()
        await message.reply(f"Configured payment UPI: <code>{upi}</code>" if upi else "No payment UPI configured.")


    @app.on_message(filters.command("deleteupi") & filters.private)
    @owner_only
    async def delete_upi_cmd(client: Client, message: Message):
        await db.delete_upi_id()
        await message.reply("✅ Payment UPI detail deleted.")


    @app.on_message(filters.command("setpayinfo") & filters.private)
    @owner_only
    async def set_payment_info_cmd(client: Client, message: Message):
        args = message.text.split(maxsplit=1)
        if len(args) < 2 or not args[1].strip():
            await message.reply("Usage: <code>/setpayinfo payment instructions text</code>")
            return
        await db.set_payment_info(args[1].strip())
        await message.reply("✅ Payment instructions saved.")


    @app.on_message(filters.command("payinfo") & filters.private)
    @owner_only
    async def payment_info_cmd(client: Client, message: Message):
        info = await db.get_payment_info()
        await message.reply(info or "No payment instructions configured.")


    @app.on_message(filters.command("deletepayinfo") & filters.private)
    @owner_only
    async def delete_payment_info_cmd(client: Client, message: Message):
        await db.delete_payment_info()
        await message.reply("✅ Payment instructions deleted.")


    @app.on_message(filters.command("setqr") & filters.private)
    @owner_only
    async def set_qr_cmd(client: Client, message: Message):
        owner = getattr(getattr(message, "from_user", None), "id", None)
        print(f"[QR] STEP 1 handler entered owner_id={owner} message_id={getattr(message, 'id', None)}")
        try:
            replied = getattr(message, "reply_to_message", None)
            print(f"[QR] STEP 2 reply lookup complete has_reply={replied is not None}")
            if replied is None:
                await asyncio.wait_for(
                    message.reply("⚠️ QR image/photo par direct reply karke /setqr bhejo."),
                    timeout=12
                )
                print("[QR] STOP no replied message; instruction sent")
                return

            photo = getattr(replied, "photo", None)
            document = getattr(replied, "document", None)
            file_id = getattr(photo, "file_id", None) if photo else None
            media_kind = "photo" if file_id else "none"
            if not file_id and document:
                mime_type = (getattr(document, "mime_type", None) or "").lower()
                if mime_type.startswith("image/"):
                    file_id = getattr(document, "file_id", None)
                    media_kind = "image_document"

            print(f"[QR] STEP 3 media checked kind={media_kind} has_file_id={bool(file_id)}")
            if not file_id:
                await asyncio.wait_for(
                    message.reply("❌ Reply wali message mein valid photo/image nahi mili. Photo ya image file par direct reply karo."),
                    timeout=12
                )
                print("[QR] STOP unsupported reply; instruction sent")
                return

            print("[QR] STEP 4 saving file_id to MongoDB")
            await asyncio.wait_for(db.set_payment_qr_file_id(file_id), timeout=15)
            print("[QR] STEP 5 reading saved file_id from MongoDB")
            saved_file_id = await asyncio.wait_for(db.get_payment_qr_file_id(), timeout=15)
            if saved_file_id != file_id:
                raise RuntimeError("QR file_id verification failed after database save")
            print(f"[QR] STEP 6 saved and verified ({media_kind})")

            await asyncio.wait_for(
                message.reply("✅ QR image database mein save aur verify ho gayi. /showqr se check karo."),
                timeout=12
            )
            print("[QR] STEP 7 success reply sent")
        except Exception as exc:
            print(f"[QR_ERROR] {type(exc).__name__}: {exc}")
            import traceback
            traceback.print_exc()
            try:
                await asyncio.wait_for(
                    message.reply(
                        "❌ <b>/setqr failed.</b> "
                        "Heroku logs mein <code>[QR_ERROR]</code> ke baad wala error check karo."
                    ),
                    timeout=12
                )
            except Exception as reply_exc:
                print(f"[QR_ERROR] error reply failed: {type(reply_exc).__name__}: {reply_exc}")

    @app.on_message(filters.command("showqr") & filters.private)
    @owner_only
    async def show_qr_cmd(client: Client, message: Message):
        file_id = await db.get_payment_qr_file_id()
        if file_id:
            await message.reply_photo(file_id, caption="Configured payment QR")
            return
        import os
        from config import QR_IMAGE_PATH
        if os.path.exists(QR_IMAGE_PATH):
            await message.reply_photo(QR_IMAGE_PATH, caption="Configured payment QR (legacy local file)")
        else:
            await message.reply("No payment QR is configured.")


    @app.on_message(filters.command("deleteqr") & filters.private)
    @owner_only
    async def delete_qr_cmd(client: Client, message: Message):
        await db.delete_payment_qr_file_id()
        import os
        from config import QR_IMAGE_PATH
        if os.path.exists(QR_IMAGE_PATH):
            os.remove(QR_IMAGE_PATH)
        await message.reply("✅ Payment QR deleted.")


    @app.on_message(filters.command("createplan") & filters.private)
    @owner_only
    async def create_plan_cmd(client: Client, message: Message):
        args = message.text.split(maxsplit=4)
        if len(args) < 5:
            await message.reply(
                "❌ <b>Usage:</b> <code>/createplan &lt;name&gt; &lt;duration_days&gt; &lt;max_giveaways&gt; &lt;price_label&gt;</code>\n\n"
                "<b>Example:</b> <code>/createplan Premium 30 5 ₹499</code>\n\n"
                "<b>Parameters:</b>\n"
                "• <code>name</code> — Plan name (no spaces)\n"
                "• <code>duration_days</code> — Subscription duration in days\n"
                "• <code>max_giveaways</code> — Max simultaneous giveaways\n"
                "• <code>price_label</code> — Display price (e.g., ₹499, $5)"
            )
            return

        name = args[1].strip()
        try:
            duration = int(args[2].strip())
            max_ga = int(args[3].strip())
        except ValueError:
            await message.reply("❌ Duration and max giveaways must be numbers.")
            return

        price_label = args[4].strip()

        existing = await db.get_plan_by_name(name)
        if existing:
            await message.reply(f"❌ Plan <b>{name}</b> already exists!")
            return

        await db.create_plan(name, duration, max_ga, price_label)
        await message.reply(
            f"✅ <b>Plan Created!</b>\n\n"
            f"<b>Name:</b> {name}\n"
            f"<b>Duration:</b> {duration} days\n"
            f"<b>Max Giveaways:</b> {max_ga}\n"
            f"<b>Price:</b> {price_label}"
        )

    @app.on_message(filters.command("deleteplan") & filters.private)
    @owner_only
    async def delete_plan_cmd(client: Client, message: Message):
        args = message.text.split()
        if len(args) < 2:
            await message.reply("❌ <b>Usage:</b> <code>/deleteplan &lt;plan_name&gt;</code>")
            return

        name = args[1].strip()
        plan = await db.get_plan_by_name(name)
        if not plan:
            await message.reply(f"❌ Plan <b>{name}</b> not found.")
            return

        await db.delete_plan(name)
        await message.reply(f"✅ Plan <b>{name}</b> deleted successfully.")

    @app.on_message(filters.command("listplans") & filters.private)
    @owner_only
    async def list_plans_cmd(client: Client, message: Message):
        plans = await db.get_all_plans()
        if not plans:
            await message.reply("📭 No plans created yet. Use <code>/createplan</code> to create one.")
            return

        text = "📦 <b>All Plans</b>\n\n"
        for plan in plans:
            text += (
                f"<b>{plan['name']}</b> (ID: {plan['_id']})\n"
                f"   ├ Duration: {plan['duration_days']} days\n"
                f"   ├ Max Giveaways: {plan['max_giveaways']}\n"
                f"   └ Price: {plan['price_label']}\n\n"
            )
        await message.reply(text)

    @app.on_message(filters.command("gencode") & filters.private)
    @owner_only
    async def gencode_cmd(client: Client, message: Message):
        args = message.text.split()
        if len(args) < 2:
            await message.reply(
                "❌ <b>Usage:</b> <code>/gencode &lt;plan_name&gt;</code>\n\n"
                "<b>Example:</b> <code>/gencode Premium</code>"
            )
            return

        plan_name = args[1].strip()
        plan = await db.get_plan_by_name(plan_name)
        if not plan:
            await message.reply(f"❌ Plan <b>{plan_name}</b> not found. Use <code>/listplans</code> to see available plans.")
            return

        code = generate_redeem_code()

        while await db.get_redeem_code(code):
            code = generate_redeem_code()

        await db.create_redeem_code(code, plan["_id"])

        await message.reply(
            f"🎟 <b>Redeem Code Generated!</b>\n\n"
            f"<b>Code:</b> <code>{code}</code>\n"
            f"<b>Plan:</b> {plan['name']}\n"
            f"<b>Duration:</b> {plan['duration_days']} days\n"
            f"<b>Max Giveaways:</b> {plan['max_giveaways']}\n"
            f"<b>⏳ Expires in:</b> 12 hours\n\n"
            f"Share this code with the user. They can activate it with:\n"
            f"<code>/redeem {code}</code>"
        )

    @app.on_message(filters.command("listcodes") & filters.private)
    @owner_only
    async def list_codes_cmd(client: Client, message: Message):
        codes = await db.get_unused_codes()
        if not codes:
            await message.reply("📭 No unused redeem codes. Use <code>/gencode &lt;plan_name&gt;</code> to generate one.")
            return

        text = "🎟 <b>Unused Redeem Codes</b>\n\n"
        now = datetime.datetime.utcnow()
        for code in codes:
            plan_name = code.get("plan_name", "Unknown")
            expires_at = code.get("expires_at")
            if expires_at:
                remaining = expires_at - now
                hours = int(remaining.total_seconds() // 3600)
                mins = int((remaining.total_seconds() % 3600) // 60)
                expiry_text = f"⏳ {hours}h {mins}m"
            else:
                expiry_text = "⏳ N/A"
            text += f"• <code>{code['code']}</code> → <b>{plan_name}</b> ({expiry_text})\n"
        await message.reply(text)

    @app.on_message(filters.command("unban") & filters.private)
    @owner_only
    async def unban_cmd(client: Client, message: Message):
        args = message.text.split()
        if len(args) < 2:
            await message.reply("❌ <b>Usage:</b> <code>/unban &lt;user_id&gt;</code>")
            return

        try:
            target_id = int(args[1].strip())
        except ValueError:
            await message.reply("❌ User ID must be a number.")
            return

        ban_info = await db.get_ban_info(target_id)
        if not ban_info:
            await message.reply(f"ℹ️ User <code>{target_id}</code> is not banned.")
            return

        await db.unban_user(target_id)
        await message.reply(
            f"✅ <b>User Unbanned!</b>\n\n"
            f"<b>User ID:</b> <code>{target_id}</code>\n"
            f"<b>Was banned for:</b> {ban_info.get('reason', 'N/A')}\n\n"
            f"The user can now use the bot again."
        )

    @app.on_message(filters.command("stats") & filters.private)
    @owner_only
    async def stats_cmd(client: Client, message: Message):
        stats = await db.get_stats()
        await message.reply(
            f"📊 <b>Bot Statistics</b>\n\n"
            f"👥 Total Users: <b>{stats['total_users']}</b>\n"
            f"🎉 Active Giveaways: <b>{stats['active_giveaways']}</b>\n"
            f"📋 Total Giveaways: <b>{stats['total_giveaways']}</b>\n"
            f"💎 Active Subscriptions: <b>{stats['active_subscriptions']}</b>\n"
            f"🎟 Unused Codes: <b>{stats['unused_codes']}</b>\n"
            f"🚫 Banned Users: <b>{stats['banned_users']}</b>"
        )

    @app.on_callback_query(filters.regex(r"^approve_purchase:"))
    async def approve_purchase_cb(client: Client, callback_query: CallbackQuery):
        if callback_query.from_user.id != OWNER_ID:
            await callback_query.answer("Owner only!", show_alert=True)
            return
        await callback_query.answer()
        user_id = int(callback_query.data.split(":")[1])
        ok, result = await process_purchase_decision(client, user_id, "approved")
        try:
            await callback_query.message.edit_text(
                callback_query.message.text + ("\n\n✅ <b>APPROVED</b>" if ok else f"\n\n⚠️ {result}")
            )
        except Exception:
            pass


    @app.on_callback_query(filters.regex(r"^reject_purchase:"))
    async def reject_purchase_cb(client: Client, callback_query: CallbackQuery):
        if callback_query.from_user.id != OWNER_ID:
            await callback_query.answer("Owner only!", show_alert=True)
            return
        await callback_query.answer()
        user_id = int(callback_query.data.split(":")[1])
        ok, result = await process_purchase_decision(client, user_id, "rejected")
        try:
            await callback_query.message.edit_text(
                callback_query.message.text + ("\n\n❌ <b>REJECTED</b>" if ok else f"\n\n⚠️ {result}")
            )
        except Exception:
            pass


    @app.on_callback_query(filters.regex(r"^noop$"))
    async def noop_cb(client: Client, callback_query: CallbackQuery):
        await callback_query.answer()
