"""
Migration: Add sharing columns to rti_applications, firs, and legal_notices tables.

Adds:
  - is_shared  BOOLEAN NOT NULL DEFAULT false
  - share_token VARCHAR(64) UNIQUE (nullable, indexed)

Run:  python migrations/migrate_add_sharing.py
"""

import asyncio
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import text
from app.models.database import engine


TABLES = ["rti_applications", "firs", "legal_notices"]


async def migrate():
    async with engine.begin() as conn:
        for table in TABLES:
            # is_shared
            result = await conn.execute(text(
                f"SELECT column_name FROM information_schema.columns "
                f"WHERE table_name = '{table}' AND column_name = 'is_shared'"
            ))
            if not result.fetchone():
                await conn.execute(text(
                    f"ALTER TABLE {table} ADD COLUMN is_shared BOOLEAN NOT NULL DEFAULT false"
                ))
                print(f"  ✅  {table}.is_shared added")
            else:
                print(f"  ⏭️  {table}.is_shared already exists")

            # share_token
            result = await conn.execute(text(
                f"SELECT column_name FROM information_schema.columns "
                f"WHERE table_name = '{table}' AND column_name = 'share_token'"
            ))
            if not result.fetchone():
                await conn.execute(text(
                    f"ALTER TABLE {table} ADD COLUMN share_token VARCHAR(64) UNIQUE"
                ))
                await conn.execute(text(
                    f"CREATE INDEX IF NOT EXISTS ix_{table}_share_token ON {table}(share_token)"
                ))
                print(f"  ✅  {table}.share_token added + indexed")
            else:
                print(f"  ⏭️  {table}.share_token already exists")

    print("\n🎉  Sharing migration complete.")


if __name__ == "__main__":
    asyncio.run(migrate())
