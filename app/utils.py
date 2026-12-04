import secrets
import string
from datetime import datetime, timezone
from urllib.parse import urlsplit


_SHORT_CODE_ALPHABET = string.ascii_letters + string.digits


def generate_short_code(length: int = 6) -> str:
    return "".join(secrets.choice(_SHORT_CODE_ALPHABET) for _ in range(length))


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def is_valid_url(value: str) -> bool:
    if not value or any(character.isspace() or ord(character) < 32 for character in value):
        return False

    try:
        parsed = urlsplit(value)
        hostname = parsed.hostname
        port = parsed.port
    except ValueError:
        return False

    return (
        parsed.scheme.lower() in {"http", "https"}
        and bool(parsed.netloc)
        and bool(hostname)
        and (port is None or 1 <= port <= 65535)
    )
