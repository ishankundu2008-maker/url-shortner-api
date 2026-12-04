# URL Shortener API

A lightweight REST API built with FastAPI and SQLite. Create short links with
optional aliases and expirations, redirect through them, and inspect click
analytics. Link creation is limited to 10 requests per client IP per minute.

## Architecture

- `app/main.py` defines the HTTP API, redirect handling, lifespan initialization,
  and in-memory rate limiter.
- `app/database.py` owns SQLite schema setup and parameterized database operations.
- `app/models.py` contains the data models for stored links and clicks.
- `app/schemas.py` defines request and response payloads.
- `app/utils.py` provides URL validation, code generation, and UTC timestamps.
- SQLite stores links and click records in `shortener.db` by default. Set
  `URL_SHORTENER_DB_PATH` to use a different database file.

The limiter is process-local and resets when the server restarts. When running
multiple workers or instances, use a shared rate-limit store such as Redis.
Client IPs come from the direct ASGI connection; configure trusted proxy handling
at the deployment boundary if the service is behind a reverse proxy.

## Run locally

Python 3.10 or later is required.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

The interactive API documentation is available at
<http://localhost:8000/docs>.

## API

### `POST /shorten`

Creates a short link. `long_url` must be a valid HTTP or HTTPS URL. If omitted,
the short code is a random six-character alphanumeric value. Custom aliases may
contain 1–32 alphanumeric characters. `expires_in_hours` must be positive.

```bash
curl -X POST http://localhost:8000/shorten \
  -H 'Content-Type: application/json' \
  -d '{
    "long_url": "https://example.com/article",
    "custom_alias": "myarticle",
    "expires_in_hours": 24
  }'
```

Returns `201 Created` with the short code, short URL, original URL, and optional
expiration timestamp. Reusing an alias returns `409 Conflict`; malformed URLs or
invalid options return `400 Bad Request`. The 11th request from the same IP in a
60-second window returns `429 Too Many Requests`.

### `GET /{short_code}`

Redirects to the original URL with HTTP `307 Temporary Redirect`. A successful
redirect records the click timestamp, User-Agent, and client IP. Unknown codes
return `404 Not Found`; expired links return `410 Gone` and do not record a
click.

```bash
curl -i http://localhost:8000/myarticle
```

### `GET /analytics/{short_code}`

Returns the original URL, creation and expiration timestamps, whether the link
is expired, the total number of clicks, and up to 100 most recent click
timestamps and User-Agents. Unknown codes return `404 Not Found`.

```bash
curl http://localhost:8000/analytics/myarticle
```

## Error responses

Errors use FastAPI's JSON `detail` field, for example:

```json
{"detail": "Short code not found."}
```
