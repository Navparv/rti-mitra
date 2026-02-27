"""
Migration: Add dispatch tracking columns to rti_applications.
  - courier_service (varchar 50, default 'india_post')
  - dispatch_notes  (text, nullable)

Run:
    python migrate_add_dispatch.py
"""

import asyncio
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.config import settings

DATABASE_URL = settings.async_database_url

STATEMENTS = [
    """
    ALTER TABLE rti_applications
    ADD COLUMN IF NOT EXISTS courier_service VARCHAR(50) DEFAULT 'india_post';
    """,
    """
    ALTER TABLE rti_applications
    ADD COLUMN IF NOT EXISTS dispatch_notes TEXT;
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
    print("Migration complete: dispatch columns added.")


if __name__ == "__main__":
    asyncio.run(main())
