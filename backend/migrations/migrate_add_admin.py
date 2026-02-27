"""
Migration: Add is_admin column to users table.
Run: python migrate_add_admin.py
"""

import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text
from app.models.database import engine


async def migrate():
    async with engine.begin() as conn:
        await conn.execute(text("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS is_admin BOOLEAN DEFAULT FALSE NOT NULL
        """))
        print("✅ Added users.is_admin column")

    await engine.dispose()
    print("\n🎉 Admin migration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
