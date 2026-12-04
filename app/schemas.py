from pydantic import BaseModel


class ShortenRequest(BaseModel):
    long_url: str
    custom_alias: str | None = None
    expires_in_hours: float | None = None


class ShortenResponse(BaseModel):
    short_code: str
    short_url: str
    long_url: str
    expires_at: str | None


class ClickResponse(BaseModel):
    clicked_at: str
    user_agent: str | None


class AnalyticsResponse(BaseModel):
    short_code: str
    long_url: str
    created_at: str
    expires_at: str | None
    is_expired: bool
    total_clicks: int
    recent_clicks: list[ClickResponse]
