"""
Migration: Add filing assistance request columns to rti_applications.

New columns:
  - filing_assistance_requested   (BOOLEAN, default false)
  - filing_assistance_requested_at (TIMESTAMP)
  - filing_assistance_notes       (TEXT)
"""
import asyncio
from app.models.database import engine
from sqlalchemy import text


async def migrate():
    async with engine.begin() as conn:
        print("Running migration: Add filing assistance columns...\n")

        await conn.execute(text("""
            ALTER TABLE rti_applications
            ADD COLUMN IF NOT EXISTS filing_assistance_requested BOOLEAN NOT NULL DEFAULT false
        """))
        print("  + Added filing_assistance_requested column")

        await conn.execute(text("""
            ALTER TABLE rti_applications
            ADD COLUMN IF NOT EXISTS filing_assistance_requested_at TIMESTAMP
        """))
        print("  + Added filing_assistance_requested_at column")

        await conn.execute(text("""
            ALTER TABLE rti_applications
            ADD COLUMN IF NOT EXISTS filing_assistance_notes TEXT
        """))
        print("  + Added filing_assistance_notes column")

        print("\n✅ Migration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
