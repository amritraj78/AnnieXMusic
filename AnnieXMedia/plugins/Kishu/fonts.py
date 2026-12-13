# Authored By Certified Coders © 2025
import html
from collections import OrderedDict
from pyrogram import filters
from pyrogram.enums import ParseMode
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from AnnieXMedia.utils.errors import capture_callback_err, capture_err
from AnnieXMedia.utils.font_styles import Fonts
from AnnieXMedia import app
from config import BANNED_USERS


_SOURCE_TEXT: OrderedDict[tuple[int, int], str] = OrderedDict()
_MAX_SOURCE_CACHE = 1000


def _remember_source(chat_id: int, msg_id: int, text: str) -> None:
    key = (chat_id, msg_id)
    _SOURCE_TEXT[key] = text
    _SOURCE_TEXT.move_to_end(key)
    while len(_SOURCE_TEXT) > _MAX_SOURCE_CACHE:
        _SOURCE_TEXT.popitem(last=False)


def _format_code_safe(stylized: str) -> str:
    limit = min(len(stylized), 3900)
    while limit > 0:
        rendered = f"<code>{html.escape(stylized[:limit])}</code>"
        if len(rendered) <= 4096:
            return rendered
        limit = max(0, limit - 64)
    return "<code></code>"


@app.on_message(filters.command(["font", "fonts"]) & ~BANNED_USERS & ~filters.forwarded & ~filters.via_bot)
@capture_err
async def style_buttons(c, m, cb=False):
    if cb:
        if not m.message:
            return await m.answer()
    else:
        replied_txt = (
            (m.reply_to_message.text or m.reply_to_message.caption)
            if m.reply_to_message and not getattr(m.reply_to_message, "forum_topic_created", None)
            else None
        )
        parts = (m.text or m.caption or "").split(None, 1)
        if len(parts) >= 2 and parts[1].strip():
            text = parts[1].strip()[:1500]
        elif replied_txt and replied_txt.strip():
            text = replied_txt.strip()[:1500]
        else:
            return await m.reply(
                "❌ Please provide text to style.\n\nExample: <code>/font Hello World!</code>",
                parse_mode=ParseMode.HTML,
            )

    buttons = [
        [
            InlineKeyboardButton("𝚃𝚢𝚙𝚎𝚠𝚛𝚒𝚝𝚎𝚛", callback_data="style+typewriter"),
            InlineKeyboardButton("𝕆𝕦𝕥𝕝𝕚𝕟𝕖", callback_data="style+outline"),
            InlineKeyboardButton("𝐒𝐞𝐫𝐢𝐟", callback_data="style+serif"),
        ],
        [
            InlineKeyboardButton("𝑺𝒆𝒓𝒊𝒇", callback_data="style+bold_cool"),
            InlineKeyboardButton("𝑆𝑒𝑟𝑖𝑓", callback_data="style+cool"),
            InlineKeyboardButton("Sᴍᴀʟʟ Cᴀᴘs", callback_data="style+small_cap"),
        ],
        [
            InlineKeyboardButton("𝓈𝒸𝓇𝒾𝓅𝓉", callback_data="style+script"),
            InlineKeyboardButton("𝓼𝓬𝓻𝓲𝓹𝓽", callback_data="style+script_bolt"),
            InlineKeyboardButton("ᵗⁱⁿʸ", callback_data="style+tiny"),
        ],
        [
            InlineKeyboardButton("ᑕOᗰIᑕ", callback_data="style+comic"),
            InlineKeyboardButton("𝗦𝗮𝗻𝘀", callback_data="style+sans"),
            InlineKeyboardButton("𝙎𝙖𝙣𝙨", callback_data="style+slant_sans"),
        ],
        [
            InlineKeyboardButton("𝘚𝘢𝘯𝘴", callback_data="style+slant"),
            InlineKeyboardButton("𝖲𝖺𝗇𝗌", callback_data="style+sim"),
            InlineKeyboardButton("Ⓒ︎Ⓘ︎Ⓡ︎Ⓒ︎Ⓛ︎Ⓔ︎Ⓢ︎", callback_data="style+circles"),
        ],
        [
            InlineKeyboardButton("🅒︎🅘︎🅡︎🅒︎🅛︎🅔︎🅢︎", callback_data="style+circle_dark"),
            InlineKeyboardButton("𝔊𝔬𝔱𝔥𝔦𝔠", callback_data="style+gothic"),
            InlineKeyboardButton("𝕲𝖔𝖙𝖍𝖎𝖈", callback_data="style+gothic_bolt"),
        ],
        [
            InlineKeyboardButton("C͜͡l͜͡o͜͡u͜͡d͜͡s͜͡", callback_data="style+cloud"),
            InlineKeyboardButton("H̆̈ă̈p̆̈p̆̈y̆̈", callback_data="style+happy"),
            InlineKeyboardButton("S̑̈ȃ̈d̑̈", callback_data="style+sad"),
        ],
        [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close_reply"), InlineKeyboardButton("ɴᴇxᴛ ➻", callback_data="nxt")],
    ]

    if cb:
        try:
            await m.message.edit_reply_markup(InlineKeyboardMarkup(buttons))
        except Exception:
            pass
    else:
        sent = await m.reply_text(
            _format_code_safe(text),
            reply_markup=InlineKeyboardMarkup(buttons),
            parse_mode=ParseMode.HTML,
        )
        if sent and m.chat:
            _remember_source(m.chat.id, sent.id, text)



@app.on_callback_query(filters.regex("^nxt") & ~BANNED_USERS)
@capture_callback_err
async def nxt(c, m):
    if not m.message:
        return await m.answer()
    await m.answer()
    if m.data == "nxt":
        buttons = [
            [
                InlineKeyboardButton("🇸 🇵 🇪 🇨 🇮 🇦 🇱 ", callback_data="style+special"),
                InlineKeyboardButton("🅂🅀🅄🄰🅁🄴🅂", callback_data="style+squares"),
                InlineKeyboardButton("🆂︎🆀︎🆄︎🅰︎🆁︎🅴︎🆂︎", callback_data="style+squares_bold"),
            ],
            [
                InlineKeyboardButton("ꪖꪀᦔꪖꪶꪊᥴ𝓲ꪖ", callback_data="style+andalucia"),
                InlineKeyboardButton("爪卂几ᘜ卂", callback_data="style+manga"),
                InlineKeyboardButton("S̾t̾i̾n̾k̾y̾", callback_data="style+stinky"),
            ],
            [
                InlineKeyboardButton("B̥ͦu̥ͦb̥ͦb̥ͦl̥ͦe̥ͦs̥ͦ", callback_data="style+bubbles"),
                InlineKeyboardButton("U͟n͟d͟e͟r͟l͟i͟n͟e͟", callback_data="style+underline"),
                InlineKeyboardButton("꒒ꍏꀷꌩꌃꀎꁅ", callback_data="style+ladybug"),
            ],
            [
                InlineKeyboardButton("R҉a҉y҉s҉", callback_data="style+rays"),
                InlineKeyboardButton("B҈i҈r҈d҈s҈", callback_data="style+birds"),
                InlineKeyboardButton("S̸l̸a̸s̸h̸", callback_data="style+slash"),
            ],
            [
                InlineKeyboardButton("s⃠t⃠o⃠p⃠", callback_data="style+stop"),
                InlineKeyboardButton("S̺͆k̺͆y̺͆l̺͆i̺͆n̺͆e̺͆", callback_data="style+skyline"),
                InlineKeyboardButton("A͎r͎r͎o͎w͎s͎", callback_data="style+arrows"),
            ],
            [
                InlineKeyboardButton("ዪሀክቿነ", callback_data="style+qvnes"),
                InlineKeyboardButton("S̶t̶r̶i̶k̶e̶", callback_data="style+strike"),
                InlineKeyboardButton("F༙r༙o༙z༙e༙n༙", callback_data="style+frozen"),
            ],
            [InlineKeyboardButton("ᴄʟᴏsᴇ", callback_data="close_reply"), InlineKeyboardButton("ʙᴀᴄᴋ", callback_data="nxt+0")],
        ]
        try:
            await m.message.edit_reply_markup(InlineKeyboardMarkup(buttons))
        except Exception:
            pass
    else:
        await style_buttons(c, m, cb=True)

@app.on_callback_query(filters.regex(r"^style\+") & ~BANNED_USERS)
@capture_callback_err
async def style(c, m):
    if not m.message or "+" not in (m.data or ""):
        return await m.answer()
    await m.answer()
    _, style = m.data.split("+", 1)

    style_map = {
        "typewriter": Fonts.typewriter,
        "outline": Fonts.outline,
        "serif": Fonts.serief,
        "bold_cool": Fonts.bold_cool,
        "cool": Fonts.cool,
        "small_cap": Fonts.smallcap,
        "script": Fonts.script,
        "script_bolt": Fonts.bold_script,
        "tiny": Fonts.tiny,
        "comic": Fonts.comic,
        "sans": Fonts.san,
        "slant_sans": Fonts.slant_san,
        "slant": Fonts.slant,
        "sim": Fonts.sim,
        "circles": Fonts.circles,
        "circle_dark": Fonts.dark_circle,
        "gothic": Fonts.gothic,
        "gothic_bolt": Fonts.bold_gothic,
        "cloud": Fonts.cloud,
        "happy": Fonts.happy,
        "sad": Fonts.sad,
        "special": Fonts.special,
        "squares": Fonts.square,
        "squares_bold": Fonts.dark_square,
        "andalucia": Fonts.andalucia,
        "manga": Fonts.manga,
        "stinky": Fonts.stinky,
        "bubbles": Fonts.bubbles,
        "underline": Fonts.underline,
        "ladybug": Fonts.ladybug,
        "rays": Fonts.rays,
        "birds": Fonts.birds,
        "slash": Fonts.slash,
        "stop": Fonts.stop,
        "skyline": Fonts.skyline,
        "arrows": Fonts.arrows,
        "qvnes": Fonts.rvnes,
        "strike": Fonts.strike,
        "frozen": Fonts.frozen,
    }

    cls = style_map.get(style)
    if not cls:
        return await m.message.reply("❌ Unknown style type.")

    text = None
    msg_chat_id = m.message.chat.id if m.message.chat else None
    if msg_chat_id is not None:
        text = _SOURCE_TEXT.get((msg_chat_id, m.message.id))
    replied = m.message.reply_to_message
    replied_txt = (
        (replied.text or replied.caption)
        if replied and not getattr(replied, "forum_topic_created", None)
        else None
    )
    if not text and replied_txt:
        parts = replied_txt.split(None, 1)
        text = parts[1] if len(parts) > 1 and replied_txt.startswith(("/", ".")) else replied_txt
    elif not text and (m.message.text or m.message.caption):
        text = m.message.text or m.message.caption or ""
    if text and msg_chat_id is not None:
        _remember_source(msg_chat_id, m.message.id, text)

    if not text:
        return await m.message.reply("❌ No text found to stylize.")

    stylized = cls(text)
    try:
        await m.message.edit_text(
            _format_code_safe(stylized),
            reply_markup=m.message.reply_markup,
            parse_mode=ParseMode.HTML,
        )
    except Exception:
        pass


@app.on_callback_query(filters.regex("^close_reply$") & ~BANNED_USERS)
@capture_callback_err
async def close_reply_cb(c, m):
    if m.message:
        try:
            await m.message.delete()
        except Exception:
            pass
    try:
        await m.answer()
    except Exception:
        pass
