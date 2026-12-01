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
    re.compile(r"([?&](?:api|api_key|token|access_key|key|secret)=)([^&\s]+)", re.I),
)


class _SecretRedactingFilter(logging.Filter):
    """Mask DB passwords, bot tokens, and API query keys before hitting log files."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
            scrubbed = msg
            for pat in _LOG_SECRET_PATTERNS:
                if pat.groups >= 3:
                    scrubbed = pat.sub(r"\1***\3", scrubbed)
                elif pat.groups == 2:
                    scrubbed = pat.sub(r"\1***", scrubbed)
                else:
                    scrubbed = pat.sub("[REDACTED_TOKEN]", scrubbed)
            if scrubbed != msg:
                record.msg = scrubbed
                record.args = ()
        except Exception:
            pass
        return True


_stream_handler = logging.StreamHandler()
_stream_handler.addFilter(_SecretRedactingFilter())
_file_handler = RotatingFileHandler(LOG_FILE, maxBytes=10_000_000, backupCount=3, encoding="utf-8")
_file_handler.addFilter(_SecretRedactingFilter())

logging.basicConfig(
    level=LOG_LEVEL,
    format=FORMAT,
    datefmt=DATEFMT,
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
