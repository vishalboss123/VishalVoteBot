from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from config import BOT_USERNAME, OWNER_ID
from pyrogram.enums import ButtonStyle

def _button(text: str, **kwargs):
    """Create an inline button with a semantic Telegram colour where appropriate."""
    callback = str(kwargs.get("callback_data", ""))
    label = str(text).strip().lower()

    danger_actions = (
        "end_giveaway:", "confirm_end:", "remove_votes:", "reject_purchase:",
        "cancel_giveaway"
    )
    success_actions = (
        "confirm_giveaway:", "join_giveaway:", "vote:", "approve_purchase:",
        "add_votes:", "buy_subscription", "renew_plan", "buy_plan:"
    )
    primary_actions = (
        "create_giveaway", "manage_giveaways", "manage_ga:", "leaderboard:",
        "manage_subscription", "upgrade_downgrade_plan", "main_menu",
        "select_channel:"
    )

    # Keep an explicitly selected style (used to balance colours in dynamic lists).
    if "style" not in kwargs:
        if callback.startswith(danger_actions) or label in {"no", "reject", "remove votes", "end giveaway"}:
            kwargs["style"] = ButtonStyle.DANGER
        elif callback.startswith(success_actions) or label in {"yes", "approve", "join here", "join giveaway", "vote"}:
            kwargs["style"] = ButtonStyle.SUCCESS
        elif callback.startswith(primary_actions) or label in {"create giveaway", "manage giveaways", "manage", "leaderboard"}:
            kwargs["style"] = ButtonStyle.PRIMARY

    return InlineKeyboardButton(text, **kwargs)



def main_menu_keyboard():
    return InlineKeyboardMarkup([
        [_button(
            " Add me to your channel",
            url=f"https://t.me/{BOT_USERNAME}?startchannel&admin=post_messages+edit_messages+manage_chat",
            icon_custom_emoji_id="5397916757333654639"
        )],
        [_button(" Create Giveaway", callback_data="create_giveaway", icon_custom_emoji_id="5461131730968651745", style=ButtonStyle.SUCCESS)],
        [_button(" Manage Giveaways", callback_data="manage_giveaways", icon_custom_emoji_id="5341715473882955310", style=ButtonStyle.PRIMARY)],
        [_button(" Manage Subscription", callback_data="manage_subscription", icon_custom_emoji_id="5332290778037235887", style=ButtonStyle.SUCCESS)]
    ])


def channel_list_keyboard(channels: list, prefix: str = "select_channel"):
    buttons = []
    list_styles = (ButtonStyle.PRIMARY, ButtonStyle.SUCCESS, ButtonStyle.DANGER)
    for i, ch in enumerate(channels):
        display_name = ch["channel_name"] or f"Channel {ch['channel_id']}"
        buttons.append([_button(
            f" {display_name}",
            callback_data=f"{prefix}:{ch['channel_id']}",
            icon_custom_emoji_id="5424818078833715060",
            style=list_styles[i % len(list_styles)]
        )])
    buttons.append([_button(" Back to Menu", callback_data="main_menu", icon_custom_emoji_id="5852498711577367193")])
    return InlineKeyboardMarkup(buttons)


def confirm_giveaway_keyboard(channel_id: int):
    return InlineKeyboardMarkup([
        [_button(" Yes", callback_data=f"confirm_giveaway:{channel_id}", icon_custom_emoji_id="5229085643082056010")],
        [_button(" No", callback_data="cancel_giveaway", icon_custom_emoji_id="5445080884132719243")]
    ])


def giveaway_created_keyboard(giveaway_id: str):
    return InlineKeyboardMarkup([
        [_button(" Manage", callback_data=f"manage_ga:{giveaway_id}", icon_custom_emoji_id="5341715473882955310")],
        [_button(" Main Menu", callback_data="main_menu", icon_custom_emoji_id="5416041192905265756")]
    ])


def giveaway_channel_post_keyboard(giveaway_id: str):
    return InlineKeyboardMarkup([
        [_button(
            " Join Here",
            url=f"https://t.me/{BOT_USERNAME}?start={giveaway_id}",
            icon_custom_emoji_id="5330312778093704176"
        )]
    ])


def giveaway_join_keyboard(giveaway_id: str):
    return InlineKeyboardMarkup([
        [_button(" Join Giveaway", callback_data=f"join_giveaway:{giveaway_id}", icon_custom_emoji_id="5461151367559141950")]
    ])


def giveaway_list_keyboard(giveaways: list):
    buttons = []
    list_styles = (ButtonStyle.PRIMARY, ButtonStyle.SUCCESS, ButtonStyle.DANGER)
    for i, ga in enumerate(giveaways):
        display_name = ga["channel_name"] or f"Channel {ga['channel_id']}"
        buttons.append([_button(
            f" {display_name}",
            callback_data=f"manage_ga:{ga['giveaway_id']}",
            icon_custom_emoji_id="5424818078833715060",
            style=list_styles[i % len(list_styles)]
        )])
    buttons.append([_button(" Back to Menu", callback_data="main_menu", icon_custom_emoji_id="5852498711577367193")])
    return InlineKeyboardMarkup(buttons)


def manage_giveaway_keyboard(giveaway_id: str):
    return InlineKeyboardMarkup([
        [_button(" Add Votes", callback_data=f"add_votes:{giveaway_id}", icon_custom_emoji_id="5397916757333654639")],
        [_button(" Remove Votes", callback_data=f"remove_votes:{giveaway_id}", icon_custom_emoji_id="6298394017155516458")],
        [_button(" Leaderboard", callback_data=f"leaderboard:{giveaway_id}", icon_custom_emoji_id="5231200819986047254")],
        [_button(" End Giveaway", callback_data=f"end_giveaway:{giveaway_id}", icon_custom_emoji_id="5395695537687123235")],
        [_button(" AI Analyser", callback_data=f"ai_analyser:{giveaway_id}", icon_custom_emoji_id="6294154167174831283")],
        [_button(" Back", callback_data="manage_giveaways", icon_custom_emoji_id="5852498711577367193")]
    ])


def participant_list_keyboard(participants: list, giveaway_id: str, action: str):
    buttons = []
    for p in participants:
        display = p["first_name"] or p["username"] or f"User {p['user_id']}"
        buttons.append([_button(
            f" {display} (Votes: {p['votes']})",
            callback_data=f"{action}_user:{giveaway_id}:{p['user_id']}",
            icon_custom_emoji_id="6294017458365799635"
        )])
    buttons.append([_button(" Back", callback_data=f"manage_ga:{giveaway_id}", icon_custom_emoji_id="5852498711577367193")])
    return InlineKeyboardMarkup(buttons)


def vote_button_keyboard(giveaway_id: str, user_id: int, votes: int):
    return InlineKeyboardMarkup([
        [_button(
            f" Vote - {votes}",
            callback_data=f"vote:{giveaway_id}:{user_id}",
            icon_custom_emoji_id="5325547803936572038"
        )]
    ])


def subscription_keyboard(has_plan: bool, can_renew: bool = False):
    buttons = []
    if not has_plan:
        buttons.append([_button(" Buy Subscription", callback_data="buy_subscription", icon_custom_emoji_id="5226656353744862682")])
    else:
        if can_renew:
            buttons.append([_button(" Renew Plan", callback_data="renew_plan", icon_custom_emoji_id="5332290778037235887")])
        buttons.append([_button(" Upgrade / Downgrade Plan", callback_data="upgrade_downgrade_plan", icon_custom_emoji_id="5226656353744862682")])
    buttons.append([_button(" Back to Menu", callback_data="main_menu", icon_custom_emoji_id="5852498711577367193")])
    return InlineKeyboardMarkup(buttons)


def plans_list_keyboard(plans: list):
    buttons = []
    for plan in plans:
        buttons.append([_button(
            f" {plan['name']} - {plan['price_label']} ({plan['duration_days']} days)",
            callback_data=f"buy_plan:{plan['_id']}",
            icon_custom_emoji_id="5229173741451230931"
        )])
    buttons.append([_button(" Back", callback_data="manage_subscription", icon_custom_emoji_id="5852498711577367193")])
    return InlineKeyboardMarkup(buttons)


def buy_plan_redirect_keyboard(plan_name: str):
    return InlineKeyboardMarkup([
        [_button(
            " Contact Owner to Buy",
            url=f"https://t.me/{BOT_USERNAME}",
            icon_custom_emoji_id="5454014806950429357"
        )],
        [_button(" Back", callback_data="buy_subscription", icon_custom_emoji_id="5852498711577367193")]
    ])


def confirm_end_giveaway_keyboard(giveaway_id: str):
    return InlineKeyboardMarkup([
        [_button(" Yes, End It", callback_data=f"confirm_end:{giveaway_id}", icon_custom_emoji_id="6296577138615125756")],
        [_button(" No, Go Back", callback_data=f"manage_ga:{giveaway_id}", icon_custom_emoji_id="5462882007451185227")]
    ])


def back_to_menu_keyboard():
    return InlineKeyboardMarkup([
        [_button(" Main Menu", callback_data="main_menu", icon_custom_emoji_id="5416041192905265756")]
    ])


def create_giveaway_keyboard():
    return InlineKeyboardMarkup([
        [_button(" Create Giveaway", callback_data="create_giveaway", icon_custom_emoji_id="5461151367559141950")],
        [_button(" Back to Menu", callback_data="main_menu", icon_custom_emoji_id="5852498711577367193")]
    ])


def purchase_approve_reject_keyboard(user_id: int, plan_name: str):
    return InlineKeyboardMarkup([
        [
            _button(" Approve", callback_data=f"approve_purchase:{user_id}:{plan_name}", icon_custom_emoji_id="6296577138615125756"),
            _button(" Reject", callback_data=f"reject_purchase:{user_id}", icon_custom_emoji_id="5462882007451185227")
        ]
    ])


def paginated_participant_list_keyboard(participants: list, giveaway_id: str,
                                         action: str, page: int = 0, per_page: int = 10):
    total = len(participants)
    total_pages = max(1, (total + per_page - 1) // per_page)
    page = max(0, min(page, total_pages - 1))

    start_idx = page * per_page
    end_idx = min(start_idx + per_page, total)
    page_participants = participants[start_idx:end_idx]

    buttons = []
    for p in page_participants:
        display = p["first_name"] or p["username"] or f"User {p['user_id']}"
        buttons.append([_button(
            f" {display} (Votes: {p['votes']})",
            callback_data=f"{action}_user:{giveaway_id}:{p['user_id']}",
            icon_custom_emoji_id="6294017458365799635"
        )])

    nav_buttons = []
    if page > 0:
        nav_buttons.append(_button(
            "Back",
            callback_data=f"{action}_page:{giveaway_id}:{page - 1}"
        ))
    if page < total_pages - 1:
        nav_buttons.append(_button(
            "Next",
            callback_data=f"{action}_page:{giveaway_id}:{page + 1}"
        ))
    if nav_buttons:
        buttons.append(nav_buttons)

    if total_pages > 1:
        buttons.append([_button(
            f" Page {page + 1}/{total_pages}",
            callback_data="noop",
            icon_custom_emoji_id="5229121484584139947"
        )])

    buttons.append([_button(" Back", callback_data=f"manage_ga:{giveaway_id}", icon_custom_emoji_id="5852498711577367193")])
    return InlineKeyboardMarkup(buttons)
