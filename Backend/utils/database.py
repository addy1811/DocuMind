import asyncio
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import asyncpg

_pool: Optional[asyncpg.Pool] = None
_UNSUPPORTED_PARAMS = {"channel_binding"}


def clean_dsn(url: str) -> str:
    """The same URL without the query parameters asyncpg cannot use. Host, user and password are untouched."""
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in _UNSUPPORTED_PARAMS]
    return urlunsplit(parts._replace(query=urlencode(query)))


async def init_db(database_url: str, retries: int = 3):
    """
    Open the pool, then make sure the tables exist.

    Neon suspends an idle database and wakes it on the next connection, so the very first connect after a quiet
    period can fail or take a moment. Retrying a few times with a short wait absorbs that. A wrong password is NOT
    retried: waiting will not fix it.

    Use the POOLED connection string (host contains "-pooler"): Neon's PgBouncer multiplexes many app connections
    over few real ones. Keep this pool small for the same reason.
    """
    global _pool
    dsn = clean_dsn(database_url)
    for attempt in range(1, retries + 1):
        try:
            _pool = await asyncpg.create_pool(
                dsn=dsn,
                min_size=1,
                max_size=10,
                command_timeout=60,
                max_inactive_connection_lifetime=60,   
            )
            break
        except asyncpg.InvalidPasswordError:
            raise
        except (OSError, asyncio.TimeoutError, asyncpg.PostgresError):
            if attempt == retries:
                raise
            await asyncio.sleep(2 * attempt)
    await create_tables()


async def get_pool() -> asyncpg.Pool:
    return _pool


async def close_db():
    if _pool:
        await _pool.close()


async def create_tables():
    async with _pool.acquire() as conn:
        await conn.execute("""
             CREATE TABLE IF NOT EXISTS users (
                id            TEXT PRIMARY KEY,
                name          TEXT NOT NULL,
                email         TEXT NOT NULL UNIQUE,
                password_hash TEXT,                          
                google_id     TEXT UNIQUE,                   
                avatar_url    TEXT,
                created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
 
            CREATE INDEX IF NOT EXISTS idx_users_email
                ON users(email);
 
            CREATE INDEX IF NOT EXISTS idx_users_google_id
                ON users(google_id);
                
            CREATE TABLE IF NOT EXISTS documents (
                doc_id      TEXT PRIMARY KEY,
                user_id     TEXT REFERENCES users(id) ON DELETE CASCADE,
                filename    TEXT NOT NULL,
                file_path   TEXT NOT NULL,
                chunk_count INTEGER NOT NULL DEFAULT 0,
                char_count  INTEGER NOT NULL DEFAULT 0,
                created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            CREATE INDEX IF NOT EXISTS idx_documents_user_id
                ON documents(user_id);
                
            CREATE TABLE IF NOT EXISTS chat_history (
                id          TEXT PRIMARY KEY,
                doc_id      TEXT NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
                question    TEXT NOT NULL,
                answer      TEXT NOT NULL,
                chunks_used INTEGER NOT NULL DEFAULT 0,
                created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );

            CREATE INDEX IF NOT EXISTS idx_chat_history_doc_id
                ON chat_history(doc_id);
        """)