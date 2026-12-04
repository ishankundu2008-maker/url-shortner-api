import asyncio
import math
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from threading import Lock

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import RedirectResponse

from app.database import (
    get_click_analytics,
    get_short_url,
    initialize_database,
    insert_short_url,
    record_click,
)
from app.schemas import AnalyticsResponse, ShortenRequest, ShortenResponse
from app.utils import generate_short_code, is_valid_url, utc_now


_ALIAS_PATTERN = re.compile(r"^[A-Za-z0-9]{1,32}$")
_RATE_LIMIT = 10
_RATE_WINDOW_SECONDS = 60


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self._requests: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    async def check(self, request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with self._lock:
            timestamps = self._requests[client_ip]
            while timestamps and now - timestamps[0] >= _RATE_WINDOW_SECONDS:
                timestamps.popleft()
            if len(timestamps) >= _RATE_LIMIT:
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Try again in a minute.",
                    headers={"Retry-After": str(_RATE_WINDOW_SECONDS)},
                )
            timestamps.append(now)


rate_limiter = InMemoryRateLimiter()


@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(initialize_database)
    yield


app = FastAPI(
    title="URL Shortener API",
    description="A URL shortener with expiration, click analytics, and rate limiting.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.post(
    "/shorten",
    response_model=ShortenResponse,
    status_code=201,
    dependencies=[Depends(rate_limiter.check)],
)
async def shorten_url(payload: ShortenRequest, request: Request) -> ShortenResponse:
    if not is_valid_url(payload.long_url):
        raise HTTPException(status_code=400, detail="Invalid URL. Use a valid http or https URL.")

    if payload.custom_alias is not None and not _ALIAS_PATTERN.fullmatch(payload.custom_alias):
        raise HTTPException(
            status_code=400,
            detail="Custom aliases must contain 1-32 alphanumeric characters.",
        )
    if payload.expires_in_hours is not None and (
        not math.isfinite(payload.expires_in_hours) or payload.expires_in_hours <= 0
    ):
        raise HTTPException(status_code=400, detail="expires_in_hours must be a finite positive number.")

    created_at = utc_now()
    try:
        expires_at = (
            created_at + timedelta(hours=payload.expires_in_hours)
            if payload.expires_in_hours is not None
            else None
        )
    except OverflowError as error:
        raise HTTPException(
            status_code=400,
            detail="expires_in_hours is too large.",
        ) from error
    short_code = payload.custom_alias or generate_short_code()
    inserted = await asyncio.to_thread(
        insert_short_url,
        short_code,
        payload.long_url,
        created_at.isoformat(),
        expires_at.isoformat() if expires_at else None,
    )

    if not inserted:
        if payload.custom_alias:
            raise HTTPException(status_code=409, detail="Custom alias is already in use.")
        for _ in range(5):
            short_code = generate_short_code()
            inserted = await asyncio.to_thread(
                insert_short_url,
                short_code,
                payload.long_url,
                created_at.isoformat(),
                expires_at.isoformat() if expires_at else None,
            )
            if inserted:
                break
        if not inserted:
            raise HTTPException(status_code=500, detail="Could not generate a unique short code.")

    return ShortenResponse(
        short_code=short_code,
        short_url=str(request.base_url).rstrip("/") + f"/{short_code}",
        long_url=payload.long_url,
        expires_at=expires_at.isoformat() if expires_at else None,
    )


@app.get("/analytics/{short_code}", response_model=AnalyticsResponse)
async def get_analytics(short_code: str) -> AnalyticsResponse:
    link = await asyncio.to_thread(get_short_url, short_code)
    if link is None:
        raise HTTPException(status_code=404, detail="Short code not found.")

    now = utc_now()
    expires_at = link.expires_at
    is_expired = expires_at is not None and now >= datetime.fromisoformat(expires_at)
    total_clicks, clicks = await asyncio.to_thread(get_click_analytics, short_code)
    return AnalyticsResponse(
        short_code=short_code,
        long_url=link.long_url,
        created_at=link.created_at,
        expires_at=expires_at,
        is_expired=is_expired,
        total_clicks=total_clicks,
        recent_clicks=[
            {"clicked_at": click.clicked_at, "user_agent": click.user_agent}
            for click in clicks
        ],
    )


@app.get("/{short_code}")
async def redirect_short_url(short_code: str, request: Request) -> Response:
    link = await asyncio.to_thread(get_short_url, short_code)
    if link is None:
        raise HTTPException(status_code=404, detail="Short code not found.")

    if link.expires_at is not None:
        if utc_now() >= datetime.fromisoformat(link.expires_at):
            raise HTTPException(status_code=410, detail="This short link has expired.")

    await asyncio.to_thread(
        record_click,
        short_code,
        utc_now().isoformat(),
        request.headers.get("user-agent"),
        request.client.host if request.client else None,
    )
    return RedirectResponse(url=link.long_url, status_code=307)
