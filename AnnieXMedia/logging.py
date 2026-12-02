# Authored By Certified Coders © 2025
import logging
import re
from logging.handlers import RotatingFileHandler

LOG_FILE = "log.txt"
LOG_LEVEL = "INFO"

FORMAT = "[%(asctime)s - %(levelname)s] - %(name)s - %(message)s"
DATEFMT = "%d-%b-%y %H:%M:%S"

_LOG_SECRET_PATTERNS = (
    re.compile(r"(mongodb(?:\+srv)?://[^:\s]+:)([^@\s]+)(@)", re.I),
    re.compile(r"(https?://[^:\s/]+:)([^@\s]+)(@)", re.I),
    re.compile(r"\b(\d{8,12}:[A-Za-z0-9_-]{30,50})\b"),
    re.compile(r"\b(?:ghp|gho|ghu|ghs|github_pat)_[A-Za-z0-9_]{20,255}\b"),
    re.compile(r"(Authorization:\s*(?:Bearer|Basic)\s+)(\S+)", re.I),
    re.compile(r"([?&](?:api|api_key|apiKey|token|access_key|key|secret)=)([^&\s]+)", re.I),
)


def _scrub_secret_text(text: str) -> str:
    out = str(text or "")
    for pat in _LOG_SECRET_PATTERNS:
        if pat.groups >= 3:
            out = pat.sub(r"\1***\3", out)
        elif pat.groups == 2:
            out = pat.sub(r"\1***", out)
        else:
            out = pat.sub("[REDACTED_TOKEN]", out)
    return out


class _SecretRedactingFilter(logging.Filter):
    """Mask DB passwords, bot tokens, and API query keys before hitting log files."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            scrubbed = _scrub_secret_text(msg)
            if scrubbed != msg:
                record.msg = scrubbed
                record.args = ()
            if getattr(record, "exc_text", None):
                record.exc_text = _scrub_secret_text(record.exc_text)
        except Exception:
            pass
        return True


class _RedactingFormatter(logging.Formatter):
    """Ensure tracebacks (`exc_info`) are scrubbed before hitting console or log files."""

    def formatException(self, ei) -> str:
        return _scrub_secret_text(super().formatException(ei))


_formatter = _RedactingFormatter(FORMAT, datefmt=DATEFMT)
_stream_handler = logging.StreamHandler()
_stream_handler.setFormatter(_formatter)
_stream_handler.addFilter(_SecretRedactingFilter())
_file_handler = RotatingFileHandler(LOG_FILE, maxBytes=10_000_000, backupCount=3, encoding="utf-8")
_file_handler.setFormatter(_formatter)
_file_handler.addFilter(_SecretRedactingFilter())

logging.basicConfig(
    level=LOG_LEVEL,
    handlers=[_stream_handler, _file_handler],
)

for lib, level in [
    ("httpx", logging.ERROR),
    ("pyrogram", logging.ERROR),
    ("pytgcalls", logging.ERROR),
    ("pymongo", logging.ERROR),
    ("ntgcalls", logging.CRITICAL),
]:
    logging.getLogger(lib).setLevel(level)

def LOGGER(name: str) -> logging.Logger:
    return logging.getLogger(name)
