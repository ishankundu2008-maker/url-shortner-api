from dataclasses import dataclass


@dataclass(frozen=True)
class ShortUrl:
    short_code: str
    long_url: str
    created_at: str
    expires_at: str | None


@dataclass(frozen=True)
class Click:
    id: int
    short_code: str
    clicked_at: str
    user_agent: str | None
    ip_address: str | None
