import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.models import Click, ShortUrl


def _database_path() -> Path:
    return Path(os.getenv("URL_SHORTENER_DB_PATH", "shortener.db"))


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(_database_path(), timeout=10)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


@contextmanager
def _connection() -> Iterator[sqlite3.Connection]:
    connection = _connect()
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database() -> None:
    with _connection() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS short_urls (
                short_code TEXT PRIMARY KEY,
                long_url TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT
            );

            CREATE TABLE IF NOT EXISTS clicks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                short_code TEXT NOT NULL,
                clicked_at TEXT NOT NULL,
                user_agent TEXT,
                ip_address TEXT,
                FOREIGN KEY (short_code) REFERENCES short_urls (short_code)
                    ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_clicks_short_code_clicked_at
                ON clicks (short_code, clicked_at DESC);
            """
        )


def insert_short_url(
    short_code: str,
    long_url: str,
    created_at: str,
    expires_at: str | None,
) -> bool:
    try:
        with _connection() as connection:
            connection.execute(
                """
                INSERT INTO short_urls (short_code, long_url, created_at, expires_at)
                VALUES (?, ?, ?, ?)
                """,
                (short_code, long_url, created_at, expires_at),
            )
        return True
    except sqlite3.IntegrityError:
        return False


def get_short_url(short_code: str) -> ShortUrl | None:
    with _connection() as connection:
        row = connection.execute(
            """
            SELECT short_code, long_url, created_at, expires_at
            FROM short_urls
            WHERE short_code = ?
            """,
            (short_code,),
        ).fetchone()
    if row is None:
        return None
    return ShortUrl(
        short_code=row["short_code"],
        long_url=row["long_url"],
        created_at=row["created_at"],
        expires_at=row["expires_at"],
    )


def record_click(
    short_code: str,
    clicked_at: str,
    user_agent: str | None,
    ip_address: str | None,
) -> None:
    with _connection() as connection:
        connection.execute(
            """
            INSERT INTO clicks (short_code, clicked_at, user_agent, ip_address)
            VALUES (?, ?, ?, ?)
            """,
            (short_code, clicked_at, user_agent, ip_address),
        )


def get_click_analytics(short_code: str, limit: int = 100) -> tuple[int, list[Click]]:
    with _connection() as connection:
        total_clicks = connection.execute(
            "SELECT COUNT(*) FROM clicks WHERE short_code = ?",
            (short_code,),
        ).fetchone()[0]
        rows = connection.execute(
            """
            SELECT id, short_code, clicked_at, user_agent, ip_address
            FROM clicks
            WHERE short_code = ?
            ORDER BY clicked_at DESC, id DESC
            LIMIT ?
            """,
            (short_code, limit),
        ).fetchall()
    return total_clicks, [
        Click(
            id=row["id"],
            short_code=row["short_code"],
            clicked_at=row["clicked_at"],
            user_agent=row["user_agent"],
            ip_address=row["ip_address"],
        )
        for row in rows
    ]
