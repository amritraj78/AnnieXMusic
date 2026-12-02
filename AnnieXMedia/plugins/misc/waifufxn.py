# Authored By Certified Coders © 2025
import html
from pyrogram import Client, filters
from pyrogram.types import Message
from pyrogram.enums import ParseMode
from AnnieXMedia import app
from AnnieXMedia.logging import LOGGER
from AnnieXMedia.utils.errors import capture_err
from config import BANNED_USERS

_LOGGER = LOGGER(__name__)
_neko_client = None


def _get_neko_client():
    global _neko_client
    if _neko_client is None:
        from nekosbest import Client as NekoClient

        _neko_client = NekoClient()
    return _neko_client

commands = {
    "punch": {"emoji": "💥", "text": "punched"},
    "slap": {"emoji": "😒", "text": "slapped"},
    "hug": {"emoji": "🤗", "text": "hugged"},
    "bite": {"emoji": "😈", "text": "bit"},
    "kiss": {"emoji": "😘", "text": "kissed"},
    "highfive": {"emoji": "🙌", "text": "high-fived"},
    "shoot": {"emoji": "🔫", "text": "shot"},
    "dance": {"emoji": "💃", "text": "danced"},
    "happy": {"emoji": "😊", "text": "was happy"},
    "baka": {"emoji": "😡", "text": "called you a baka"},
    "pat": {"emoji": "👋", "text": "patted"},
    "nod": {"emoji": "👍", "text": "nodded"},
    "nope": {"emoji": "👎", "text": "said nope"},
    "cuddle": {"emoji": "🤗", "text": "cuddled"},
    "feed": {"emoji": "🍴", "text": "fed"},
    "nom": {"emoji": "😋", "text": "nommed"},
    "yawn": {"emoji": "😪", "text": "yawned"},
    "facepalm": {"emoji": "🤦", "text": "facepalmed"},
    "tickle": {"emoji": "😆", "text": "tickled"},
    "yeet": {"emoji": "💨", "text": "yeeted"},
    "think": {"emoji": "🤔", "text": "thought"},
    "blush": {"emoji": "😊", "text": "blushed"},
    "smug": {"emoji": "😏", "text": "was smug"},
    "wink": {"emoji": "😉", "text": "winked"},
    "peck": {"emoji": "😘", "text": "pecked"},
    "smile": {"emoji": "😄", "text": "smiled"},
    "wave": {"emoji": "👋", "text": "waved"},
    "poke": {"emoji": "👉", "text": "poked"},
    "stare": {"emoji": "👀", "text": "stared"},
    "shrug": {"emoji": "🤷", "text": "shrugged"},
    "sleep": {"emoji": "😴", "text": "slept"},
    "lurk": {"emoji": "👤", "text": "is lurking"}
}


def _html_mention(user, fallback: str = "Admin") -> str:
    if not user:
        return html.escape(fallback)
    name = html.escape(str(getattr(user, "first_name", None) or fallback))
    return f"<a href='tg://user?id={user.id}'>{name}</a>"


async def get_animation(action: str):
    try:
        result = await _get_neko_client().get_image(action)
        url = getattr(result, "url", None)
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            return url
        return None
    except Exception as e:
        _LOGGER.warning("NekoClient error: %s", e)
        return None


@app.on_message(
    filters.command(list(commands.keys()))
    & ~BANNED_USERS
    & ~filters.forwarded
    & ~filters.via_bot
)
@capture_err
async def animation_command(client: Client, message: Message):
    command = message.command[0].lower()

    if command not in commands:
        return await message.reply_text("⚠️ That command is not supported.")

    gif_url = await get_animation(command)
    if not gif_url:
        return await message.reply_text("❌ Couldn't fetch the animation. Please try again later.")

    sender = _html_mention(message.from_user, "Admin")

    replied = message.reply_to_message
    if replied and getattr(replied, "forum_topic_created", None):
        replied = None

    if replied and replied.from_user:
        target = _html_mention(replied.from_user, "User")
    else:
        target = sender

    action_text = html.escape(commands[command]['text'])
    emoji = commands[command]['emoji']

    caption = f"<b>{sender} {action_text} {target}!</b> {emoji}"[:1024]

    try:
        await message.reply_animation(
            animation=gif_url,
            caption=caption,
            parse_mode=ParseMode.HTML
        )
    except Exception:
        await message.reply_text(caption, parse_mode=ParseMode.HTML)
