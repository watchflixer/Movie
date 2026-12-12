"""SQLite storage layer for DramaHub."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import time
from contextlib import contextmanager

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DRAMAHUB_DB", os.path.join(BASE, "data", "dramahub.db"))

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS titles (
    id            INTEGER PRIMARY KEY,
    slug          TEXT UNIQUE NOT NULL,
    title         TEXT NOT NULL,
    original_title TEXT DEFAULT '',
    synopsis      TEXT DEFAULT '',
    poster        TEXT DEFAULT '',
    backdrop      TEXT DEFAULT '',
    year          INTEGER,
    country       TEXT DEFAULT '',
    kind          TEXT DEFAULT 'series',      -- series | movie
    status        TEXT DEFAULT '',
    genres        TEXT DEFAULT '[]',          -- JSON array
    people        TEXT DEFAULT '[]',          -- JSON array of cast names
    rating        REAL DEFAULT 0,
    trailer       TEXT DEFAULT '',
    provider      TEXT DEFAULT 'local',
    provider_ref  TEXT DEFAULT '',
    featured      INTEGER DEFAULT 0,
    created_at    TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_titles_country ON titles(country);
CREATE INDEX IF NOT EXISTS idx_titles_year ON titles(year);

CREATE TABLE IF NOT EXISTS episodes (
    id          INTEGER PRIMARY KEY,
    title_id    INTEGER NOT NULL REFERENCES titles(id) ON DELETE CASCADE,
    season      INTEGER DEFAULT 1,
    number      INTEGER NOT NULL,
    name        TEXT DEFAULT '',
    runtime     INTEGER DEFAULT 0,
    air_date    TEXT DEFAULT '',
    provider_ref TEXT DEFAULT '',
    UNIQUE (title_id, season, number)
);

CREATE TABLE IF NOT EXISTS sources (
    id          INTEGER PRIMARY KEY,
    episode_id  INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    label       TEXT DEFAULT 'auto',
    quality     TEXT DEFAULT '720p',
    url         TEXT NOT NULL,
    kind        TEXT DEFAULT 'hls'            -- hls | mp4 | dash
);
CREATE INDEX IF NOT EXISTS idx_sources_ep ON sources(episode_id);

CREATE TABLE IF NOT EXISTS subtitles (
    id          INTEGER PRIMARY KEY,
    episode_id  INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    lang        TEXT NOT NULL,
    label       TEXT DEFAULT '',
    url         TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id          INTEGER PRIMARY KEY,
    email       TEXT UNIQUE NOT NULL,
    name        TEXT DEFAULT '',
    pw_hash     TEXT NOT NULL,
    is_admin    INTEGER DEFAULT 0,
    created_at  TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sessions (
    token       TEXT PRIMARY KEY,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  REAL NOT NULL,
    expires_at  REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS watchlist (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title_id    INTEGER NOT NULL REFERENCES titles(id) ON DELETE CASCADE,
    added_at    TEXT DEFAULT '',
    PRIMARY KEY (user_id, title_id)
);

CREATE TABLE IF NOT EXISTS progress (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    episode_id  INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    position    REAL DEFAULT 0,
    duration    REAL DEFAULT 0,
    updated_at  REAL NOT NULL,
    PRIMARY KEY (user_id, episode_id)
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(SCHEMA)


# ---------------------------------------------------------------- passwords
def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 260_000)
    return f"pbkdf2_sha256$260000${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _algo, _rounds, salt, _digest = stored.split("$")
    except ValueError:
        return False
    return secrets.compare_digest(hash_password(password, salt), stored)


# ---------------------------------------------------------------- sessions
SESSION_TTL = 60 * 60 * 24 * 30


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = time.time()
    conn.execute(
        "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?,?,?,?)",
        (token, user_id, now, now + SESSION_TTL),
    )
    return token


def user_from_token(conn: sqlite3.Connection, token: str | None):
    if not token:
        return None
    row = conn.execute(
        "SELECT u.id, u.email, u.name, u.is_admin FROM sessions s "
        "JOIN users u ON u.id = s.user_id WHERE s.token = ? AND s.expires_at > ?",
        (token, time.time()),
    ).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------- helpers
def title_to_card(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "slug": row["slug"],
        "title": row["title"],
        "poster": row["poster"],
        "year": row["year"],
        "country": row["country"],
        "kind": row["kind"],
        "rating": row["rating"],
        "episodes": row["ep_count"] if "ep_count" in row.keys() else None,
        "genres": json.loads(row["genres"] or "[]"),
    }
