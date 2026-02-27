"""
Migration: Add missing columns to token_usage table.
  - cost_inr     (float, default 0.0)
  - request_id   (varchar 50, nullable)
  - duration_ms  (integer, nullable)
  - created_at   (timestamp, default now)

Run:
    python migrate_add_token_usage_cols.py
"""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.config import settings

DATABASE_URL = settings.async_database_url

STATEMENTS = [
    """
    ALTER TABLE token_usage
    ADD COLUMN IF NOT EXISTS cost_inr FLOAT DEFAULT 0.0;
    """,
    """
    ALTER TABLE token_usage
    ADD COLUMN IF NOT EXISTS request_id VARCHAR(50);
    """,
    """
    ALTER TABLE token_usage
    ADD COLUMN IF NOT EXISTS duration_ms INTEGER;
    """,
    """
    ALTER TABLE token_usage
    ADD COLUMN IF NOT EXISTS created_at TIMESTAMP DEFAULT NOW();
    """,
]


async def main():
    if not DATABASE_URL:
        print("ERROR: DATABASE_URL not set")
        return
    engine = create_async_engine(DATABASE_URL, echo=True)
    async with engine.begin() as conn:
        for stmt in STATEMENTS:
            await conn.execute(text(stmt))
    await engine.dispose()
    print("Migration complete: token_usage columns added.")


if __name__ == "__main__":
    asyncio.run(main())
