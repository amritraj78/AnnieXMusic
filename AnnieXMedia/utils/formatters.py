# Authored By Certified Coders © 2025
import json
import subprocess

def get_readable_time(seconds: int) -> str:
    try:
        seconds = max(0, int(seconds))
    except (TypeError, ValueError):
        return "0s"
    if seconds == 0:
        return "0s"
    count = 0
    ping_time = ""
    time_list = []
    time_suffix_list = ["s", "ᴍ", "ʜ", "ᴅᴀʏs"]
    while count < 4:
        count += 1
        if count < 3:
            remainder, result = divmod(seconds, 60)
        elif count == 3:
            remainder, result = divmod(seconds, 24)
        else:
            remainder, result = 0, seconds
        time_list.append(int(result))
        seconds = int(remainder)
        if seconds == 0:
            break
    for i in range(len(time_list)):
        time_list[i] = str(time_list[i]) + time_suffix_list[i]
    if len(time_list) == 4:
        ping_time += time_list.pop() + ", "
    time_list.reverse()
    ping_time += ":".join(time_list)
    return ping_time


def convert_bytes(size: float) -> str:
    """humanize size"""
    if not size:
        return "0.00 B"
    power = 1024
    t_n = 0
    power_dict = {0: " ", 1: "Ki", 2: "Mi", 3: "Gi", 4: "Ti", 5: "Pi"}
    while size >= power and t_n < 5:
        size /= power
        t_n += 1
    return "{:.2f} {}B".format(size, power_dict[t_n])


async def int_to_alpha(user_id: int) -> str:
    alphabet = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]
    text = ""
    user_id = str(user_id)
    for i in user_id:
        text += alphabet[int(i)]
    return text


async def alpha_to_int(user_id_alphabet: str) -> int:
    alphabet = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]
    user_id = ""
    for i in user_id_alphabet:
        index = alphabet.index(i)
        user_id += str(index)
    user_id = int(user_id)
    return user_id


_TIME_WEIGHTS = (1, 60, 3600, 86400)


def time_to_seconds(time):
    try:
        parts = str(time).strip().split(":")
        return sum(
            int(float(x)) * _TIME_WEIGHTS[i]
            for i, x in enumerate(reversed(parts))
            if i < len(_TIME_WEIGHTS)
        )
    except Exception:
        return 0


def seconds_to_min(seconds):
    try:
        if seconds is not None:
            seconds = int(float(seconds))
            d, h, m, s = (
                seconds // (3600 * 24),
                seconds // 3600 % 24,
                seconds % 3600 // 60,
                seconds % 3600 % 60,
            )
            if d > 0:
                return "{:02d}:{:02d}:{:02d}:{:02d}".format(d, h, m, s)
            elif h > 0:
                return "{:02d}:{:02d}:{:02d}".format(h, m, s)
            elif m > 0:
                return "{:02d}:{:02d}".format(m, s)
            elif s > 0:
                return "00:{:02d}".format(s)
            else:
                return "00:00"
    except Exception:
        pass
    return "-"


def speed_converter(seconds, speed):
    try:
        spd = float(speed)
        if spd <= 0:
            spd = 1.0
        seconds = max(0, int(float(seconds or 0) / spd))
    except Exception:
        return "00:00", 0

    d, h, m, s = (
        seconds // (3600 * 24),
        seconds // 3600 % 24,
        seconds % 3600 // 60,
        seconds % 3600 % 60,
    )
    if d > 0:
        return "{:02d}:{:02d}:{:02d}:{:02d}".format(d, h, m, s), seconds
    elif h > 0:
        return "{:02d}:{:02d}:{:02d}".format(h, m, s), seconds
    elif m > 0:
        return "{:02d}:{:02d}".format(m, s), seconds
    else:
        return "00:{:02d}".format(s), seconds


def check_duration(file_path):
    command = [
        "ffprobe",
        "-loglevel",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        "-i",
        file_path,
    ]

    try:
        with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as pipe:
            try:
                out, _ = pipe.communicate(timeout=15)
            except subprocess.TimeoutExpired:
                pipe.kill()
                pipe.communicate()
                return "Unknown"
        _json = json.loads(out)

        if "format" in _json and "duration" in _json["format"]:
            raw = str(_json["format"]["duration"]).strip()
            if raw and raw.upper() != "N/A":
                return float(raw)

        if "streams" in _json:
            for s in _json["streams"]:
                if "duration" in s:
                    raw = str(s["duration"]).strip()
                    if raw and raw.upper() != "N/A":
                        return float(raw)
    except Exception:
        pass

    return "Unknown"


formats = [
    "webm",
    "mkv",
    "flv",
    "vob",
    "ogv",
    "ogg",
    "rrc",
    "gifv",
    "mng",
    "mov",
    "avi",
    "qt",
    "wmv",
    "yuv",
    "rm",
    "asf",
    "amv",
    "mp4",
    "m4p",
    "m4v",
    "mpg",
    "mp2",
    "mpeg",
    "mpe",
    "mpv",
    "m4v",
    "svi",
    "3gp",
    "3g2",
    "mxf",
    "roq",
    "nsv",
    "flv",
    "f4v",
    "f4p",
    "f4a",
    "f4b",
  ]
