from functools import wraps
import traceback

from config import OWNER_ID


def owner_only(func):
    @wraps(func)
    async def wrapper(client, update, *args, **kwargs):
        # Use the update's public attributes instead of strict isinstance checks.
        # This remains compatible with Pyrogram/Kurigram Message and CallbackQuery
        # objects even when they come from different re-exported class objects.
        sender = getattr(update, "from_user", None)
        user_id = getattr(sender, "id", None)

        try:
            owner_id = int(OWNER_ID)
        except (TypeError, ValueError):
            owner_id = 0

        if owner_id <= 0:
            print("[OWNER_AUTH] OWNER_ID is missing or invalid; owner command blocked.")
            reply = getattr(update, "reply", None)
            if callable(reply):
                await reply(
                    "⚠️ Owner commands are not configured. Set the correct numeric "
                    "<code>OWNER_ID</code> in the bot's deployment environment, then restart the bot."
                )
            else:
                answer = getattr(update, "answer", None)
                if callable(answer):
                    await answer("Owner commands are not configured.", show_alert=True)
            return

        if user_id != owner_id:
            print(
                f"[OWNER_AUTH] Blocked owner command from user_id={user_id}; "
                "configured OWNER_ID did not match."
            )
            reply = getattr(update, "reply", None)
            if callable(reply):
                await reply("❌ This command is restricted to the bot owner.")
            else:
                answer = getattr(update, "answer", None)
                if callable(answer):
                    await answer("❌ Owner only!", show_alert=True)
            return

        try:
            return await func(client, update, *args, **kwargs)
        except Exception as exc:
            print(f"[OWNER_COMMAND_ERROR] command={getattr(update, 'text', None)!r} user_id={user_id} error={type(exc).__name__}: {exc}")
            traceback.print_exc()
            reply = getattr(update, "reply", None)
            if callable(reply):
                try:
                    await reply(
                        "❌ <b>Command failed.</b> The bot caught an internal error. "
                        "Please check Heroku logs for the matching <code>[OWNER_COMMAND_ERROR]</code> entry."
                    )
                except Exception as reply_exc:
                    print(f"[OWNER_COMMAND_ERROR] Could not send error reply: {reply_exc}")
            else:
                answer = getattr(update, "answer", None)
                if callable(answer):
                    try:
                        await answer("Command failed. Check bot logs.", show_alert=True)
                    except Exception as reply_exc:
                        print(f"[OWNER_COMMAND_ERROR] Could not answer callback: {reply_exc}")
            return

    return wrapper
