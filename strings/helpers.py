# Authored By Certified Coders © 2025
# ───────────────────────────────────────────────────────────────────────
import re as _re

_SMALL_CAPS_MAP = str.maketrans(
    "abcdefghijklmnopqrstuvwxyz",
    "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡxʏᴢ",
)
_SC_STRUCT_RE = _re.compile(
    r"(<[^>]+>|&[a-zA-Z0-9#]+;|\{[a-zA-Z0-9_.:!-]*\})",
    _re.IGNORECASE,
)
_SC_SKIP_RE = _re.compile(
    r"(<[^>]+>|&[a-zA-Z0-9#]+;|\{[a-zA-Z0-9_.:!-]*\}|https?://\S+|(?:^|(?<=[\s(/|]))[/.][a-zA-Z0-9_]+|@[a-zA-Z0-9_]+)",
    _re.IGNORECASE,
)


def to_small_caps(text: str, *, keep_commands: bool = True) -> str:
    """Convert text to unified ᴡᴀɴɴᴀ Small-Caps while preserving HTML tags & commands."""
    raw = str(text or "")
    if not raw:
        return ""
    pattern = _SC_SKIP_RE if keep_commands else _SC_STRUCT_RE
    out: list[str] = []
    pos = 0
    for m in pattern.finditer(raw):
        if m.start() > pos:
            out.append(raw[pos : m.start()].lower().translate(_SMALL_CAPS_MAP))
        out.append(m.group(0))
        pos = m.end()
    if pos < len(raw):
        out.append(raw[pos:].lower().translate(_SMALL_CAPS_MAP))
    return "".join(out)


# ── inside helpers.py ────────────────────────────────────────────────
HELP_1_PROMO = """
<b><u>ᴘʀᴏᴍᴏᴛɪᴏɴ ⁄ ᴅᴇᴍᴏᴛɪᴏɴ</u></b>
ᴀᴠᴀɪʟᴀʙʟᴇ ᴄᴏᴍᴍᴀɴᴅꜱ ꜰᴏʀ ᴍᴏᴅᴇʀᴀᴛɪᴏɴ, ᴘʀᴏᴍᴏᴛɪᴏɴ (ᴀᴅᴍɪɴꜱ ᴏɴʟʏ):

• /promote &lt;ᴜꜱᴇʀ&gt;: ɢʀᴀɴᴛꜱ ʟɪᴍɪᴛᴇᴅ ᴀᴅᴍɪɴ ʀɪɢʜᴛꜱ. (ᴄᴀɴ ᴜꜱᴇ ʀᴇᴘʟʏ, @ᴜꜱᴇʀɴᴀᴍᴇ ᴏʀ ID)
• /fullpromote &lt;ᴜꜱᴇʀ&gt;: ɢʀᴀɴᴛꜱ ᴀʟʟ ᴘᴏꜱꜱɪʙʟᴇ ᴀᴅᴍɪɴ ᴘᴇʀᴍɪꜱꜱɪᴏɴꜱ ᴛᴏ ᴛʜᴇ ᴜꜱᴇʀ.
• /demote &lt;ᴜꜱᴇʀ&gt;: ʀᴇᴍᴏᴠᴇꜱ ᴀʟʟ ᴀᴅᴍɪɴ ᴘʀɪᴠɪʟᴇɢᴇꜱ ꜰʀᴏᴍ ᴛʜᴇ ᴜꜱᴇʀ.
• /tempadmin &lt;ᴜꜱᴇʀ&gt; x(ᴍ /ʜ /ᴅ): ᴛᴇᴍᴘᴏʀᴀʀʏ ᴘʀᴏᴍᴏᴛɪᴏɴ ꜰᴏʀ x ᴛɪᴍᴇ. ᴀᴜᴛᴏ-ᴅᴇᴍᴏᴛᴇꜱ ᴀꜰᴛᴇʀ x. (ᴇ.ɢ. • /tempadmin @ᴜꜱᴇʀ 3ʜ)

<b>➤ ᴀʟʟ ᴄᴏᴍᴍᴀɴᴅꜱ ꜱᴜᴘᴘᴏʀᴛ:</b> ʀᴇᴘʟʏ, @ᴜꜱᴇʀɴᴀᴍᴇ, ᴏʀ ᴜꜱᴇʀ ID

"""

HELP_1_PUNISH = """
<b><u>ᴘᴜɴɪꜱʜᴍᴇɴᴛ ⁄ ᴘᴏʟɪᴄɪɴɢ</u></b>
ᴀᴠᴀɪʟᴀʙʟᴇ ᴄᴏᴍᴍᴀɴᴅꜱ ꜰᴏʀ ᴍᴏᴅᴇʀᴀᴛɪᴏɴ, ᴘʀᴏᴍᴏᴛɪᴏɴ (ᴀᴅᴍɪɴꜱ ᴏɴʟʏ):

 • /ban &lt;ᴜꜱᴇʀ&gt;: ᴘᴇʀᴍᴀɴᴇɴᴛʟʏ ʙᴀɴꜱ ᴛʜᴇ ᴜꜱᴇʀ ꜰʀᴏᴍ ᴛʜᴇ ɢʀᴏᴜᴘ.
 • /unban &lt;ᴜꜱᴇʀ&gt;: ʀᴇᴠᴏᴋᴇꜱ ᴀ ʙᴀɴ.
 • /kick &lt;ᴜꜱᴇʀ&gt;: ᴛᴇᴍᴘᴏʀᴀʀɪʟʏ ʀᴇᴍᴏᴠᴇꜱ ᴀ ᴜꜱᴇʀ. (ᴀᴜᴛᴏ-ᴜɴʙᴀɴ ᴀꜰᴛᴇʀ 2ꜱ)
 • /kickme: ꜱᴇʟꜰ-ᴇᴊᴇᴄᴛ ꜰʀᴏᴍ ɢʀᴏᴜᴘ. (ᴀᴜᴛᴏ-ᴜɴʙᴀɴ ᴀꜰᴛᴇʀ 3ꜱ)
 • /mute &lt;ᴜꜱᴇʀ&gt;: ᴘʀᴇᴠᴇɴᴛꜱ ᴀ ᴜꜱᴇʀ ꜰʀᴏᴍ ꜱᴇɴᴅɪɴɢ ᴍᴇꜱꜱᴀɢᴇꜱ.
 • /tmute &lt;ᴜꜱᴇʀ&gt; x(ᴍ /ʜ /ᴅ): ᴛᴇᴍᴘ ᴍᴜᴛᴇ ꜰᴏʀ x ᴛɪᴍᴇ.
 • /unmute &lt;ᴜꜱᴇʀ&gt;: ʟɪꜰᴛꜱ ᴀ ᴍᴜᴛᴇ.
 • /tban &lt;ᴜꜱᴇʀ&gt; x(ᴍ /ʜ /ᴅ): ᴛᴇᴍᴘᴏʀᴀʀʏ ʙᴀɴ ᴡɪᴛʜ ᴅᴜʀᴀᴛɪᴏɴ.
 • /sban &lt;ᴜꜱᴇʀ&gt;: ꜱɪʟᴇɴᴛ ʙᴀɴ ᴡɪᴛʜᴏᴜᴛ ɴᴏᴛɪꜰɪᴄᴀᴛɪᴏɴ.
 • /dban (ʀᴇᴘʟʏ ᴏɴʟʏ): ᴅᴇʟᴇᴛᴇꜱ ᴀ ᴍᴇꜱꜱᴀɢᴇ ᴀɴᴅ ʙᴀɴꜱ ᴛʜᴇ ꜱᴇɴᴅᴇʀ.

 <b>➤ ᴀʟʟ ᴄᴏᴍᴍᴀɴᴅꜱ ꜱᴜᴘᴘᴏʀᴛ:</b> ʀᴇᴘʟʏ, @ᴜꜱᴇʀɴᴀᴍᴇ, ᴏʀ ᴜꜱᴇʀ ID

"""
# ────────────────────────────────────────────────────────────────────


# ───────────────────────────────────────────────────────────────────────
HELP_2 = """
<b><u>ᴀᴅᴍɪɴ &amp; ᴀᴜᴅɪᴏ ꜱᴛᴜᴅɪᴏ :</u></b> (<b>c</b> = ᴄʜᴀɴɴᴇʟ)

• /pause | /resume | /skip (/next) | /stop (/end) | /voteskip
• /volume (/vol) &lt;10-200&gt; · /vquality · /247 · /autoplay (/smartradio)
• /sleeptimer (/stimer, /autostop) [ᴍɪɴ|ᴏꜰꜰ] · /radio (/vibes)
• /autolevel (/normalize) · /autotrim (/silencetrim) · /autodj (/djvoice)
• /autolyrics · /cleanmode (/cleanfilter) · /cleanplayer (/singlecard)
• /welcomesong (/welcomevc) · /blockword (/blockartist, /unblockword)
• /fairqueue · /requestmode (/djmode) · /partytime (/parties, /cancelparty)
• /partylink (/unpartylink) · /settings (/setting) · /reload (/admincache, /refresh) · /reboot
• /bass, /8d, /lofi, /vocal (/vocaloff), /slowed, /nightcore, /karaoke, /chipmunk, /concert, /vaporwave, /normal (/resetfx)
"""

# ───────────────────────────────────────────────────────────────────────
HELP_3 = """
<b><u>ᴀᴜᴛʜ ᴜꜱᴇʀꜱ :</u></b>

ᴀᴜᴛʜ ᴜꜱᴇʀꜱ ᴄᴀɴ ᴄᴏɴᴛʀᴏʟ ᴠᴄ ᴘʟᴀʏʙᴀᴄᴋ ᴡɪᴛʜᴏᴜᴛ ɢʀᴏᴜᴘ ᴀᴅᴍɪɴ ʀɪɢʜᴛꜱ.

• /auth [ʀᴇᴘʟʏ | @ᴜꜱᴇʀ | ɪᴅ] : ᴀᴜᴛʜᴏʀɪᴢᴇ ᴀ ᴜꜱᴇʀ.
• /unauth [ʀᴇᴘʟʏ | @ᴜꜱᴇʀ | ɪᴅ] : ʀᴇᴍᴏᴠᴇ ᴀᴜᴛʜᴏʀɪᴢᴀᴛɪᴏɴ.
• /authlist (/authusers) : ʟɪꜱᴛ ɢʀᴏᴜᴘ ᴀᴜᴛʜ ᴜꜱᴇʀꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_4 = """
<u><b>ᴄʜᴀᴛ ʙʟᴀᴄᴋʟɪꜱᴛ :</b></u> [ꜱᴜᴅᴏᴇʀꜱ]

ʀᴇꜱᴛʀɪᴄᴛ ᴜɴᴡᴀɴᴛᴇᴅ ᴄʜᴀᴛꜱ ꜰʀᴏᴍ ᴜꜱɪɴɢ ᴛʜᴇ ʙᴏᴛ.

• /blchat (/blacklistchat) [ᴄʜᴀᴛ_ɪᴅ] : ʙʟᴀᴄᴋʟɪꜱᴛ ᴀ ᴄʜᴀᴛ.
• /whitelistchat (/unblacklistchat, /unblchat) [ᴄʜᴀᴛ_ɪᴅ] : ᴡʜɪᴛᴇʟɪꜱᴛ ᴄʜᴀᴛ.
• /blchats (/blacklistedchats) : ʟɪꜱᴛ ʙʟᴀᴄᴋʟɪꜱᴛᴇᴅ ᴄʜᴀᴛꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_5 = """
<b><u>ʙʟᴏᴄᴋ ᴜꜱᴇʀꜱ :</u></b> [ꜱᴜᴅᴏᴇʀꜱ]

ɪɢɴᴏʀᴇ ʙʟᴏᴄᴋᴇᴅ ᴜꜱᴇʀꜱ ɢʟᴏʙᴀʟʟʏ ꜱᴏ ᴛʜᴇʏ ᴄᴀɴɴᴏᴛ ᴜꜱᴇ ᴄᴏᴍᴍᴀɴᴅꜱ.

• /block [ʀᴇᴘʟʏ | @ᴜꜱᴇʀ | ɪᴅ] : ʙʟᴏᴄᴋ ᴜꜱᴇʀ.
• /unblock [ʀᴇᴘʟʏ | @ᴜꜱᴇʀ | ɪᴅ] : ᴜɴʙʟᴏᴄᴋ ᴜꜱᴇʀ.
• /blocked (/blusers, /blockedusers) : ʟɪꜱᴛ ʙʟᴏᴄᴋᴇᴅ ᴜꜱᴇʀꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_6 = """
<b><u>ᴄʜᴀɴɴᴇʟ ᴘʟᴀʏ :</u></b>
ꜱᴛʀᴇᴀᴍ &amp; ᴄᴏɴᴛʀᴏʟ ᴀ ʟɪɴᴋᴇᴅ ᴄʜᴀɴɴᴇʟ ᴠᴄ:

• /channelplay [ᴄʜᴀɴɴᴇʟ|ᴅɪꜱᴀʙʟᴇ] · /cplay, /cvplay, /cplayforce, /cvplayforce
• /cplaynext, /cvplaynext, /cdedicate, /croulette, /csave, /csimilar
• /cclip, /clivecaption, /cpause, /cresume, /cskip, /cnext, /cstop, /cend
• /cvoteskip, /cqueue, /cplayer, /cplaying, /cremove, /cmove, /cjump, /c247
• /cautolevel, /cautotrim, /cautolyrics, /cvquality, /cfairqueue, /crequestmode
• /cvolume, /cvol, /csleeptimer, /cstimer, /cautostop, /cbass, /c8d, /clofi
• /cvocal, /ckaraoke, /cconcert, /cchipmunk, /cvaporwave, /cslowed, /cnightcore, /cnormal
"""

# ───────────────────────────────────────────────────────────────────────
HELP_7 = """
<b><u>ᴇxᴛʀᴀ ᴛᴏᴏʟꜱ &amp; ᴛᴛꜱ :</u></b>

• /tts &lt;ᴛᴇxᴛ | ʀᴇᴘʟʏ&gt; : ᴄᴏɴᴠᴇʀᴛ ᴛᴇxᴛ ᴛᴏ ᴀɪ ᴠᴏɪᴄᴇ.
• /voices | /voiceall : ꜱᴇʟᴇᴄᴛ ᴛᴛꜱ ʟᴀɴɢᴜᴀɢᴇ &amp; ꜱᴘᴇᴀᴋᴇʀ.
• /tr [ʟᴀɴɢ] &lt;ᴛᴇxᴛ | ʀᴇᴘʟʏ&gt; : ᴛʀᴀɴꜱʟᴀᴛᴇ ᴛᴇxᴛ.
• /short &lt;ᴜʀʟ&gt; | /unshort &lt;ᴜʀʟ&gt; : ꜱʜᴏʀᴛᴇɴ ᴏʀ ᴇxᴘᴀɴᴅ ʟɪɴᴋꜱ.
• /webdl &lt;ᴜʀʟ&gt; : ᴅᴏᴡɴʟᴏᴀᴅ ᴡᴇʙᴘᴀɢᴇ ʜᴛᴍʟ ꜱᴏᴜʀᴄᴇ.
• /tgm (/tgt, /telegraph) : ᴜᴘʟᴏᴀᴅ ᴍᴇᴅɪᴀ ᴛᴏ ᴄʟᴏᴜᴅ ʟɪɴᴋ.
• /phone &lt;ɴᴜᴍʙᴇʀ&gt; : ᴠᴀʟɪᴅᴀᴛᴇ ᴘʜᴏɴᴇ ɴᴜᴍʙᴇʀ ɪɴꜰᴏ.
• /bug &lt;ᴛᴇxᴛ&gt; : ʀᴇᴘᴏʀᴛ ᴀ ɢʀᴏᴜᴘ ʙᴜɢ ᴛᴏ ꜱᴜᴘᴘᴏʀᴛ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_8 = """
<b><u>ɢʟᴏʙᴀʟ ʙᴀɴ :</u></b> [ꜱᴜᴅᴏᴇʀꜱ]

• /gban (/globalban) [ʀᴇᴘʟʏ | @ᴜꜱᴇʀ] : ɢʟᴏʙᴀʟʟʏ ʙᴀɴ ᴀᴄʀᴏꜱꜱ ᴀʟʟ ꜱᴇʀᴠᴇᴅ ᴄʜᴀᴛꜱ.
• /ungban [ʀᴇᴘʟʏ | @ᴜꜱᴇʀ] : ɢʟᴏʙᴀʟʟʏ ᴜɴʙᴀɴ ᴀ ᴜꜱᴇʀ.
• /gbannedusers (/gbanlist) : ʟɪꜱᴛ ᴀʟʟ ɢʙᴀɴɴᴇᴅ ᴜꜱᴇʀꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_9 = """
<u><b>ʙʀᴏᴀᴅᴄᴀꜱᴛ :</b></u> [ꜱᴜᴅᴏᴇʀꜱ]

• /broadcast [ᴛᴇxᴛ ᴏʀ ʀᴇᴘʟʏ] : ʙʀᴏᴀᴅᴄᴀꜱᴛ ᴍᴇꜱꜱᴀɢᴇꜱ ᴛᴏ ᴄʜᴀᴛꜱ &amp; ᴜꜱᴇʀꜱ.

<u>ᴍᴏᴅᴇꜱ:</u>
<b>-pin</b> / <b>-pinloud</b> : ᴘɪɴ ɪɴ ᴄʜᴀᴛꜱ (ꜱɪʟᴇɴᴛ ᴏʀ ʟᴏᴜᴅ).
<b>-user</b> : ꜱᴇɴᴅ ᴛᴏ ᴀʟʟ ʙᴏᴛ ᴘᴍ ᴜꜱᴇʀꜱ.
<b>-assistant</b> : ꜱᴇɴᴅ ꜰʀᴏᴍ ᴀꜱꜱɪꜱᴛᴀɴᴛ ᴀᴄᴄᴏᴜɴᴛ.
<b>-nobot</b> : ꜱᴋɪᴘ ʙᴏᴛ ᴄʜᴀᴛꜱ (ᴀꜱꜱɪꜱᴛᴀɴᴛ ᴏɴʟʏ).

<b>ᴇxᴀᴍᴘʟᴇ:</b> <code>/broadcast -user -pin Hello!</code>
"""

# ───────────────────────────────────────────────────────────────────────
HELP_10 = """
<b><u>ɢᴀᴍᴇꜱ &amp; 13-ɪɴ-1 ᴀʀᴄᴀᴅᴇ :</u></b>
• /game (/arcade) · /challenge (/arcadebattle) [ɢᴀᴍᴇ] : 13-ɪɴ-1 ᴀʀᴄᴀᴅᴇ.
• /quiz (/musicquiz) · /lyricquiz (/finishlyric) : ᴍᴜꜱɪᴄ &amp; ʟʏʀɪᴄ ǫᴜɪᴢ (+xᴘ).
• /songbattle (/battle) &lt;ᴀ&gt; vs &lt;ʙ&gt; : ᴠᴏᴛᴇ ɴᴇxᴛ ꜱᴏɴɢ (+xᴘ).
• /twin (/compatibility, /musictwin) · /djboard (/halloffame) : ꜱᴛᴀᴛꜱ.
• /quests (/dailyquests) : ᴅᴀɪʟʏ ǫᴜᴇꜱᴛꜱ &amp; ᴛɪᴛʟᴇꜱ.
• /chess, /ludo, /ttt (/tictactoe), /shooter, /tetris, /stack, /wordle
• /rps · /wordchain (/antakshari, /stopwordchain) : ᴡᴏʀᴅ ᴄʜᴀɪɴ.
• /dice 🎲  /dart 🎯  /basket 🏀  /ball 🎳  /football ⚽  /jackpot 🎰
"""

# ───────────────────────────────────────────────────────────────────────
HELP_11 = """
<b><u>ᴏᴡɴᴇʀ &amp; ᴅᴇᴠ ᴄᴏᴍᴍᴀɴᴅꜱ :</u></b> [ᴏᴡɴᴇʀ]

• /addsudo | /delsudo (/rmsudo) : ᴀᴅᴅ ᴏʀ ʀᴇᴍᴏᴠᴇ ꜱᴜᴅᴏ ᴜꜱᴇʀꜱ.
• /delallsudo : ᴄʟᴇᴀʀ ᴀʟʟ ꜱᴜᴅᴏ ᴜꜱᴇʀꜱ.
• /sudolist (/listsudo, /sudoers) : ᴠɪᴇᴡ ꜱᴜᴅᴏᴇʀꜱ ʟɪꜱᴛ.
• /backup : ᴇxᴘᴏʀᴛ &amp; ꜱᴇɴᴅ ᴍᴏɴɢᴏᴅʙ ᴢɪᴘ ʙᴀᴄᴋᴜᴘ.
• /restore [ᴄʜᴇᴄᴋ|ᴀᴘᴘʟʏ] : ᴠᴇʀɪꜰʏ ᴏʀ ʀᴇꜱᴛᴏʀᴇ ᴍᴏɴɢᴏᴅʙ ꜰʀᴏᴍ ᴛᴇʟᴇɢʀᴀᴍ ɢʀᴏᴜᴘ ʙᴀᴄᴋᴜᴘ.
• /setcookies [ᴜʀʟ|ʀᴇᴘʟʏ] | /cookiestatus | /clearcookies : ᴘᴇʀꜱɪꜱᴛ ʏᴛ ᴄᴏᴏᴋɪᴇꜱ.
• /post [ᴄʜᴀᴛ_ɪᴅ] : ᴄᴏᴘʏ ʀᴇᴘʟɪᴇᴅ ᴍᴇꜱꜱᴀɢᴇ ᴛᴏ ᴛᴀʀɢᴇᴛ ᴄʜᴀᴛ.
• /botschk : ᴄʜᴇᴄᴋ ᴀʟɪᴠᴇ/ᴅᴇᴀᴅ ʙᴏᴛ ꜱᴛᴀᴛᴜꜱ ᴠɪᴀ ᴀꜱꜱɪꜱᴛᴀɴᴛ.
• /leavegroup : ᴍᴀᴋᴇ ʙᴏᴛ ʟᴇᴀᴠᴇ ᴄᴜʀʀᴇɴᴛ ɢʀᴏᴜᴘ.
• .leaveall : ᴀꜱꜱɪꜱᴛᴀɴᴛ ʟᴇᴀᴠᴇꜱ ɴᴏɴ-ᴀᴄᴛɪᴠᴇ ᴄʜᴀᴛꜱ.
• /eval | /sh : ʀᴜɴ ᴘʏᴛʜᴏɴ ᴏʀ ꜱʜᴇʟʟ ᴄᴏᴍᴍᴀɴᴅꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_12 = """
<b><u>ɪɴꜰᴏ &amp; ʟᴏᴏᴋᴜᴘ :</u></b>

• /id : ɢᴇᴛ ᴄʜᴀᴛ, ᴜꜱᴇʀ &amp; ʀᴇᴘʟɪᴇᴅ ᴍᴇꜱꜱᴀɢᴇ ɪᴅꜱ.
• /info (/userinfo, /whois) : ɢᴇᴛ ᴛᴇʟᴇɢʀᴀᴍ ᴜꜱᴇʀ ᴅᴇᴛᴀɪʟꜱ.
• /github (/git) &lt;ᴜꜱᴇʀ&gt; : ᴠɪᴇᴡ ɢɪᴛʜᴜʙ ᴘʀᴏꜰɪʟᴇ ꜱᴛᴀᴛꜱ.
• /sg [ʀᴇᴘʟʏ | @ᴜꜱᴇʀ | ɪᴅ] : ꜱᴀɴɢᴍᴀᴛᴀ ɴᴀᴍᴇ ʜɪꜱᴛᴏʀʏ.
• /groupdata : ᴅᴇᴛᴀɪʟᴇᴅ ɢʀᴏᴜᴘ ᴍᴇᴍʙᴇʀ/ᴀᴅᴍɪɴ ʙʀᴇᴀᴋᴅᴏᴡɴ.
• /vcinfo (/vcmembers) : ʟɪꜱᴛ ᴜꜱᴇʀꜱ ɪɴ ᴀᴄᴛɪᴠᴇ ᴠᴄ.
• /user : ᴇxᴘᴏʀᴛ ɢʀᴏᴜᴘ ᴍᴇᴍʙᴇʀꜱ (ᴄꜱᴠ / ᴛxᴛ).
"""

# ───────────────────────────────────────────────────────────────────────
HELP_13 = """
<b><u>ɪᴍᴀɢᴇ ᴀɪ &amp; ᴇᴅɪᴛ :</u></b>

• /getdraw &lt;ᴘʀᴏᴍᴘᴛ&gt; : ɢᴇɴᴇʀᴀᴛᴇ ᴀɪ ᴀʀᴛᴡᴏʀᴋ ꜰʀᴏᴍ ᴛᴇxᴛ.
• /upscale [ʀᴇᴘʟʏ] : ᴀɪ ᴜᴘꜱᴄᴀʟᴇ ʀᴇᴘʟɪᴇᴅ ɪᴍᴀɢᴇ ʀᴇꜱᴏʟᴜᴛɪᴏɴ.
• /rmbg [ʀᴇᴘʟʏ] : ʀᴇᴍᴏᴠᴇ ʙᴀᴄᴋɢʀᴏᴜɴᴅ ꜰʀᴏᴍ ʀᴇᴘʟɪᴇᴅ ᴘʜᴏᴛᴏ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_14 = """
<u><b>ʟᴏɢꜱ, ᴜᴘᴅᴀᴛᴇ &amp; ꜱᴜᴅᴏ :</b></u> [ꜱᴜᴅᴏᴇʀꜱ]

• /logs (/getlog, /getlogs) : ᴅᴏᴡɴʟᴏᴀᴅ ʀᴜɴᴛɪᴍᴇ ʙᴏᴛ ʟᴏɢꜱ.
• /logger &lt;ᴇɴᴀʙʟᴇ | ᴅɪꜱᴀʙʟᴇ&gt; : ᴛᴏɢɢʟᴇ ᴀᴄᴛɪᴠɪᴛʏ ʟᴏɢɢɪɴɢ.
• /maintenance &lt;ᴇɴᴀʙʟᴇ | ᴅɪꜱᴀʙʟᴇ&gt; : ᴛᴏɢɢʟᴇ ᴍᴀɪɴᴛᴇɴᴀɴᴄᴇ ᴍᴏᴅᴇ.
• /update (/gitpull) | /restart : ᴘᴜʟʟ ᴜᴘᴅᴀᴛᴇꜱ ᴏʀ ʀᴇꜱᴛᴀʀᴛ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_15 = """
<b><u>ʟᴏᴏᴘ :</u></b>
ʀᴇᴘᴇᴀᴛ ᴛʜᴇ ᴄᴜʀʀᴇɴᴛ ꜱᴛʀᴇᴀᴍ ᴀᴜᴛᴏᴍᴀᴛɪᴄᴀʟʟʏ.

• /loop [ᴇɴᴀʙʟᴇ | ᴅɪꜱᴀʙʟᴇ] : ᴛᴏɢɢʟᴇ ʟᴏᴏᴘ ᴍᴏᴅᴇ.
• /loop &lt;1..10&gt; : ʟᴏᴏᴘ ᴛʜᴇ ᴏɴɢᴏɪɴɢ ᴛʀᴀᴄᴋ x ᴛɪᴍᴇꜱ.
• /cloop : ꜱᴀᴍᴇ ᴄᴏɴᴛʀᴏʟ ꜰᴏʀ ʟɪɴᴋᴇᴅ ᴄʜᴀɴɴᴇʟ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_16 = """
<b><u>ɢʀᴏᴜᴘ ᴍᴀɴᴀɢᴇᴍᴇɴᴛ :</u></b>

• /pin | /unpin : ᴘɪɴ ᴏʀ ᴜɴᴘɪɴ ʀᴇᴘʟɪᴇᴅ ᴍᴇꜱꜱᴀɢᴇ.
• /admins (/staff) | /bots : ʟɪꜱᴛ ᴀᴅᴍɪɴꜱ &amp; ʙᴏᴛꜱ.
• /givelink : ɢᴇɴᴇʀᴀᴛᴇ ɢʀᴏᴜᴘ ɪɴᴠɪᴛᴇ ʟɪɴᴋ.
• /settitle | /setdescription (/setdiscription) : ᴜᴘᴅᴀᴛᴇ ɢʀᴏᴜᴘ ɪɴꜰᴏ.
• /setphoto | /removephoto : ᴄʜᴀɴɢᴇ ᴏʀ ʀᴇᴍᴏᴠᴇ ɢʀᴏᴜᴘ ᴘꜰᴘ.
• /welcome &lt;ᴏɴ | ᴏꜰꜰ&gt; : ᴛᴏɢɢʟᴇ ᴡᴇʟᴄᴏᴍᴇ ʙᴀɴɴᴇʀꜱ.
• /zombies : ꜱᴄᴀɴ &amp; ᴄʟᴇᴀɴ ᴅᴇʟᴇᴛᴇᴅ ᴀᴄᴄᴏᴜɴᴛꜱ.
• /imposter &lt;ᴏɴ | ᴏꜰꜰ&gt; : ᴡᴀᴛᴄʜ ɴᴀᴍᴇ/ᴜꜱᴇʀɴᴀᴍᴇ ᴄʜᴀɴɢᴇꜱ.
• /userbotjoin (/assistantjoin) | /userbotleave : ᴍᴀɴᴀɢᴇ ᴀꜱꜱɪꜱᴛᴀɴᴛ.
• /lang (/setlang, /language) : ᴄʜᴀɴɢᴇ ᴄʜᴀᴛ ʟᴀɴɢᴜᴀɢᴇ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_17 = """
<b><u>ᴍᴀꜱᴛɪ &amp; ᴀɴɪᴍᴇ ɢɪꜰꜱ :</u></b>

• /couple : ᴘɪᴄᴋ ᴛᴏᴅᴀʏ'ꜱ ɢʀᴏᴜᴘ ᴄᴏᴜᴘʟᴇ ᴘᴀɪʀ.
• /love [ʀᴇᴘʟʏ] | /wish &lt;ᴛᴇxᴛ&gt; | /cute : ꜰᴜɴ ᴄᴀʀᴅꜱ.
• /cutie, /hot, /sexy, /horny, /gay, /lesbian, /boob, /cock
• /truth | /dare | /bored : ᴘᴀʀᴛʏ ᴄʜᴀʟʟᴇɴɢᴇꜱ &amp; ɪᴅᴇᴀꜱ.
• /waifu : ʀᴀɴᴅᴏᴍ ᴀɴɪᴍᴇ ᴡᴀɪꜰᴜ ᴘʜᴏᴛᴏ.
• /hug, /kiss, /slap, /pat, /punch, /bite, /cuddle, /wink, /poke, /dance, /blush, /smug, /tickle, /yeet, /happy, /baka, /stare, /wave, /shrug, /sleep, /lurk, /highfive, /shoot, /nod, /nope, /feed, /nom, /yawn, /facepalm, /think, /peck, /smile
"""

# ───────────────────────────────────────────────────────────────────────
HELP_18 = """
<b><u>ᴍᴀꜱꜱ ᴀᴄᴛɪᴏɴꜱ :</u></b>
ʜᴇᴀᴠʏ ɢʀᴏᴜᴘ ᴍᴏᴅᴇʀᴀᴛɪᴏɴ (ɢʀᴏᴜᴘ ᴏᴡɴᴇʀ / ꜱᴜᴅᴏ).

• /deleteall : ᴄʟᴇᴀʀ ᴇɴᴛɪʀᴇ ɢʀᴏᴜᴘ ᴍᴇꜱꜱᴀɢᴇ ʜɪꜱᴛᴏʀʏ.
• /kickall : ᴋɪᴄᴋ ᴀʟʟ ɴᴏɴ-ᴀᴅᴍɪɴ ᴍᴇᴍʙᴇʀꜱ.
• /banall | /unbanall : ʙᴀɴ ᴏʀ ᴜɴʙᴀɴ ᴀʟʟ ᴍᴇᴍʙᴇʀꜱ.
• /muteall | /unmuteall : ᴍᴜᴛᴇ ᴏʀ ᴜɴᴍᴜᴛᴇ ᴀʟʟ ᴍᴇᴍʙᴇʀꜱ.
• /unpinall : ᴜɴᴘɪɴ ᴀʟʟ ᴘɪɴɴᴇᴅ ᴍᴇꜱꜱᴀɢᴇꜱ.
• /purge | /spurge | /del : ᴅᴇʟᴇᴛᴇ ʀᴇᴄᴇɴᴛ ᴏʀ ꜱɪɴɢʟᴇ ᴍᴇꜱꜱᴀɢᴇꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_19 = """
<b><u>ᴍɪɴɪ ᴀᴘᴘ, ᴘɪɴɢ &amp; ꜱᴛᴀᴛꜱ :</u></b>

• /start : ꜱᴛᴀʀᴛ ʙᴏᴛ &amp; ꜱʏꜱᴛᴇᴍ ᴏᴠᴇʀᴠɪᴇᴡ.
• /app (/webapp, /miniapp) : ᴏᴘᴇɴ ᴠᴇʟᴠᴇᴛ ᴀᴜʀᴏʀᴀ ᴍɪɴɪ ᴀᴘᴘ.
• /help | /commands (/allcmds) : ᴏᴘᴇɴ ɪɴᴛᴇʀᴀᴄᴛɪᴠᴇ ʜᴇʟᴘ &amp; ᴄᴏᴍᴍᴀɴᴅ ʜᴜʙ.
• /ping : ꜱʜᴏᴡ ʙᴏᴛ ʟᴀᴛᴇɴᴄʏ, ʀᴀᴍ &amp; ᴜᴘᴛɪᴍᴇ.
• /stats (/gstats) | /dbstats : ꜱᴇʀᴠᴇᴅ ᴄʜᴀᴛꜱ &amp; ᴅᴀᴛᴀʙᴀꜱᴇ ꜱᴛᴀᴛꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_20 = """
<b><u>ᴘʟᴀʏ &amp; ᴍᴏᴅᴇꜱ :</u></b> (<b>v</b>=ᴠɪᴅᴇᴏ · <b>c</b>=ᴄʜᴀɴɴᴇʟ · <b>force</b>=ɴᴏᴡ)

• /play, /vplay, /playforce, /vplayforce, /cplay, /cvplay
• /dedicate (/vdedicate) | /confess (/secretplay, /crushsong)
• /roulette (/mysteryplay) | /similar (/morelikethis)
• /save (/bookmark) | /favs (/saved) | /importplaylist (/saveplaylist)
• /playplaylist (/mylist) | /radio (/vibes) | /playmode (/mode)
• /gadd (/groupadd) | /gplaylist (/groupplaylist, /gplay) | /gremove (/groupremove)
• /livecaption (/lrc) | /clip (/ringtone) | /findsong (/identify, /voiceplay)
• /ambient (/focusmusic) | /pomodoro (/study) | /npcard (/storycard)
• /musicdna (/aura, /myaura) | /toptracks (/charts, /topsongs)
• /vibe (/like) | /wrapped (/mywrapped) | /lyrics (/lyric) | /song (/dl) | /artist (/singer)
"""

# ───────────────────────────────────────────────────────────────────────
HELP_21 = """
<b><u>ʀᴇᴘᴏ &amp; ᴅᴇᴠ ʟᴏᴏᴋᴜᴘ :</u></b>

• /repo : ᴠɪᴇᴡ ʙᴏᴛ ꜱᴏᴜʀᴄᴇ ʀᴇᴘᴏ &amp; ᴄʀᴇᴅɪᴛꜱ.
• /github (/git) &lt;ᴜꜱᴇʀɴᴀᴍᴇ&gt; : ɢɪᴛʜᴜʙ ᴜꜱᴇʀ ᴘʀᴏꜰɪʟᴇ ɪɴꜰᴏ.
• /allrepo &lt;ᴜꜱᴇʀɴᴀᴍᴇ&gt; : ʟɪꜱᴛ ᴀʟʟ ᴘᴜʙʟɪᴄ ɢɪᴛʜᴜʙ ʀᴇᴘᴏꜱ.
• /pypi &lt;ᴘᴀᴄᴋᴀɢᴇ&gt; : ɪɴꜱᴘᴇᴄᴛ ᴘʏᴛʜᴏɴ ᴘʏᴘɪ ᴘᴀᴄᴋᴀɢᴇ ꜱᴛᴀᴛꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_22 = """
<b><u>ꜱᴇᴀʀᴄʜ &amp; ɴᴇᴛᴡᴏʀᴋ ᴛᴏᴏʟꜱ :</u></b>

• /anime &lt;ɴᴀᴍᴇ&gt; : ꜱᴇᴀʀᴄʜ ᴍʏᴀɴɪᴍᴇʟɪꜱᴛ ᴅᴇᴛᴀɪʟꜱ.
• /movie &lt;ɴᴀᴍᴇ&gt; : ꜱᴇᴀʀᴄʜ ᴛᴍᴅʙ ᴍᴏᴠɪᴇ ᴅᴇᴛᴀɪʟꜱ.
• /weather &lt;ᴄɪᴛʏ&gt; : ʟɪᴠᴇ ᴡᴇᴀᴛʜᴇʀ ꜰᴏʀᴇᴄᴀꜱᴛ.
• /ip &lt;ɪᴘ&gt; | /domain &lt;ʜᴏꜱᴛ&gt; : ɢᴇᴏ-ɪᴘ, ᴡʜᴏɪꜱ &amp; ᴅɴꜱ ʟᴏᴏᴋᴜᴘ.
• /mongochk &lt;ᴜʀɪ&gt; : ᴛᴇꜱᴛ ᴍᴏɴɢᴏᴅʙ ᴄᴏɴɴᴇᴄᴛɪᴏɴ &amp; ꜱᴛᴀᴛꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_23 = """
<b><u>ꜱᴇᴇᴋ :</u></b>
ᴊᴜᴍᴘ ꜰᴏʀᴡᴀʀᴅ ᴏʀ ʙᴀᴄᴋᴡᴀʀᴅ ɪɴ ᴛʜᴇ ᴀᴄᴛɪᴠᴇ ꜱᴛʀᴇᴀᴍ.

• /seek &lt;ꜱᴇᴄᴏɴᴅꜱ&gt; : ꜰᴏʀᴡᴀʀᴅ ꜱᴇᴇᴋ ᴄᴜʀʀᴇɴᴛ ᴛʀᴀᴄᴋ.
• /seekback &lt;ꜱᴇᴄᴏɴᴅꜱ&gt; : ʀᴇᴡɪɴᴅ ᴄᴜʀʀᴇɴᴛ ᴛʀᴀᴄᴋ.
• /cseek | /cseekback : ꜱᴇᴇᴋ ɪɴ ʟɪɴᴋᴇᴅ ᴄʜᴀɴɴᴇʟ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_24 = """
<b><u>ꜱʜᴜꜰꜰʟᴇ &amp; ǫᴜᴇᴜᴇ :</u></b>
ᴍᴀɴᴀɢᴇ, ʀᴇᴏʀᴅᴇʀ &amp; ᴊᴜᴍᴘ ᴛᴏ ᴜᴘᴄᴏᴍɪɴɢ ᴛʀᴀᴄᴋꜱ.

• /playnext &lt;ꜱᴏɴɢ&gt; : ɪɴꜱᴇʀᴛ ᴀᴛ #1 ᴜᴘ ɴᴇxᴛ (ᴀʟꜱᴏ /vplaynext, /cplaynext).
• /remove (/qdel) &lt;# | last&gt; · /move &lt;ꜰʀᴏᴍ&gt; &lt;ᴛᴏ&gt; · /jump &lt;#&gt; : ᴇᴅɪᴛ ǫᴜᴇᴜᴇ.
• /shuffle | /cshuffle : ꜱʜᴜꜰꜰʟᴇ ᴛʜᴇ ǫᴜᴇᴜᴇ.
• /queue | /cqueue : ᴠɪᴇᴡ ɴᴏᴡ ᴘʟᴀʏɪɴɢ &amp; ǫᴜᴇᴜᴇ.
• /player (/playing) | /cplayer (/cplaying) : ᴏᴘᴇɴ ɪɴᴛᴇʀᴀᴄᴛɪᴠᴇ ᴘʟᴀʏᴇʀ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_25 = """
<b><u>ᴠᴏɪᴄᴇ &amp; ᴍᴇᴅɪᴀ ᴛᴏᴏʟꜱ :</u></b>

• /tts &lt;ᴛᴇxᴛ&gt; : ɴᴀᴛᴜʀᴀʟ ᴀɪ ᴛᴇxᴛ-ᴛᴏ-ꜱᴘᴇᴇᴄʜ ᴀᴜᴅɪᴏ.
• /voices | /voiceall : ᴄʜᴏᴏꜱᴇ ᴛᴛꜱ ʟᴀɴɢᴜᴀɢᴇ &amp; ᴠᴏɪᴄᴇ.
• /extract [ʀᴇᴘʟʏ ᴠɪᴅᴇᴏ] : ᴇxᴛʀᴀᴄᴛ ᴀᴜᴅɪᴏ ꜰʀᴏᴍ ᴠɪᴅᴇᴏ.
• /movie &lt;ᴛɪᴛʟᴇ&gt; | /anime &lt;ᴛɪᴛʟᴇ&gt; : ᴍᴇᴅɪᴀ ɪɴꜰᴏ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_26 = """
<b><u>ꜱᴘᴇᴇᴅ :</u></b>
ᴄʜᴀɴɢᴇ ᴘʟᴀʏʙᴀᴄᴋ ꜱᴘᴇᴇᴅ ᴅʏɴᴀᴍɪᴄᴀʟʟʏ.

• /speed | /cspeed : ꜱᴘᴇᴇᴅ ᴜᴘ ᴘʟᴀʏʙᴀᴄᴋ.
• /slow | /cslow : ꜱʟᴏᴡ ᴅᴏᴡɴ ᴘʟᴀʏʙᴀᴄᴋ.
• /playback | /cplayback : ɪɴᴛᴇʀᴀᴄᴛɪᴠᴇ 0.5x–2.0x ᴘʀᴇꜱᴇᴛꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_27 = """
<b><u>ꜱᴛɪᴄᴋᴇʀ &amp; ᴍᴇᴍᴇꜱ :</u></b>

• /kang [ʀᴇᴘʟʏ] : ᴀᴅᴅ ꜱᴛɪᴄᴋᴇʀ/ɪᴍᴀɢᴇ ᴛᴏ ʏᴏᴜʀ ᴘᴀᴄᴋ.
• /packkang [ʀᴇᴘʟʏ] : ᴄʟᴏɴᴇ ꜰᴜʟʟ ꜱᴛɪᴄᴋᴇʀ ᴘᴀᴄᴋ.
• /mmf &lt;ᴛᴇxᴛ&gt; [ʀᴇᴘʟʏ] : ᴀᴅᴅ ᴍᴇᴍᴇ ᴛᴇxᴛ ᴛᴏ ɪᴍᴀɢᴇ/ꜱᴛɪᴄᴋᴇʀ.
• /tiny [ʀᴇᴘʟʏ] : ᴍᴀᴋᴇ ᴛɪɴʏ ꜱᴛɪᴄᴋᴇʀ.
• /stickerid (/stid) | /stdl : ɢᴇᴛ ɪᴅ ᴏʀ ᴅᴏᴡɴʟᴏᴀᴅ ꜱᴛɪᴄᴋᴇʀ.
• /meme : ꜰᴇᴛᴄʜ ᴀ ʀᴀɴᴅᴏᴍ ᴍᴇᴍᴇ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_28 = """
<b><u>ᴛᴀɢ-ᴀʟʟ :</u></b>
ᴍᴇɴᴛɪᴏɴ ɢʀᴏᴜᴘ ᴍᴇᴍʙᴇʀꜱ (ᴀᴅᴍɪɴꜱ).

• /utag (/mention, /all) &lt;ᴛᴇxᴛ&gt; : ᴛᴀɢ ᴍᴇᴍʙᴇʀꜱ ɪɴ ʙᴀᴛᴄʜᴇꜱ.
• /cancel (/ustop) : ꜱᴛᴏᴘ /utag ʟᴏᴏᴘ.
• /tagall | /gmtag | /gntag | /hitag | /lifetag | /shayari
• /tagstop (/tagoff, /gmstop, /gnstop, /histop, /lifestop, /shayarioff) : ꜱᴛᴏᴘ ꜰᴜɴ ᴛᴀɢ ʟᴏᴏᴘꜱ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_29 = """
<b><u>ᴛᴇxᴛ, ǫᴜᴏᴛᴇ &amp; ᴄᴏᴅᴇ ᴛᴏᴏʟꜱ :</u></b>

• /font (/fonts) &lt;ᴛᴇxᴛ&gt; : 35+ ꜱᴛʏʟɪꜱʜ ꜰᴏɴᴛꜱ.
• /encode | /decode &lt;ᴛᴇxᴛ&gt; : ʜᴇxᴀᴅᴇᴄɪᴍᴀʟ ᴇɴᴄᴏᴅᴇ/ᴅᴇᴄᴏᴅᴇ.
• /genpw (/genpassword) : ɢᴇɴᴇʀᴀᴛᴇ ꜱᴛʀᴏɴɢ ʀᴀɴᴅᴏᴍ ᴘᴀꜱꜱᴡᴏʀᴅ.
• /write &lt;ᴛᴇxᴛ&gt; : ɴᴏᴛᴇʙᴏᴏᴋ ʜᴀɴᴅᴡʀɪᴛɪɴɢ ɪᴍᴀɢᴇ.
• /day &lt;ᴅᴅ/ᴍᴍ/ʏʏʏʏ&gt; : ꜰɪɴᴅ ᴡᴇᴇᴋᴅᴀʏ ꜰᴏʀ ᴀ ᴅᴀᴛᴇ.
• /qr &lt;ᴛᴇxᴛ&gt; : ɢᴇɴᴇʀᴀᴛᴇ ᴄᴜꜱᴛᴏᴍ ǫʀ ᴄᴏᴅᴇ.
• /q [ᴄᴏᴜɴᴛ] [r] : ᴄʀᴇᴀᴛᴇ ǫᴜᴏᴛʟʏ ꜱᴛɪᴄᴋᴇʀ ꜰʀᴏᴍ ʀᴇᴘʟɪᴇᴅ ᴍᴇꜱꜱᴀɢᴇ.
"""

# ───────────────────────────────────────────────────────────────────────
HELP_30 = """
<b><u>ꜱᴇʟꜰ-ʜᴇᴀʟ &amp; ᴀᴜᴛᴏᴍᴀᴛɪᴏɴ :</u></b> [ꜱᴜᴅᴏᴇʀꜱ]

• /auto (/autopilot, /allcmds) : ᴏᴡɴᴇʀ ᴀᴜᴛᴏ-ᴘɪʟᴏᴛ &amp; ᴄᴏᴍᴍᴀɴᴅ ᴄᴇɴᴛᴇʀ.
• /selfheal (/heal, /cachestats) [ɴᴏᴡ] : ʟɪᴠᴇ ᴡᴀᴛᴄʜᴅᴏɢ &amp; ᴏɴ-ᴅᴇᴍᴀɴᴅ ʜᴇᴀʟ.
• /storage (/cleanstorage) [ɴᴏᴡ] : ᴅɪꜱᴋ/ʀᴀᴍ ꜱᴛᴀᴛꜱ + ᴄʟᴇᴀɴᴜᴘ.
• /autoupdate [ᴏɴ | ᴏꜰꜰ | ɴᴏᴡ] : ɪᴅʟᴇ-ꜱᴀꜰᴇ ɢɪᴛ ᴀᴜᴛᴏ-ᴜᴘᴅᴀᴛᴇ.
• /autoend [ᴇɴᴀʙʟᴇ | ᴅɪꜱᴀʙʟᴇ] : ᴀᴜᴛᴏ-ʟᴇᴀᴠᴇ ᴇᴍᴘᴛʏ ᴠᴄ.
• /activevc (/activevoice, /vc) | /activev (/activevideo, /avc)
• /ac | /av | /speedtest (/spt) | /setmenubutton | /link (/invitelink)
"""
# ───────────────────────────────────────────────────────────────────────
