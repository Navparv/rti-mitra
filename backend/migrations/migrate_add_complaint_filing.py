"""
Migration: Add filing/delivery fields to complaints table.
Mirrors the same fields already present on legal_notices.
"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.models.database import engine
from sqlalchemy import text


STATEMENTS = [
    "ALTER TABLE complaints ADD COLUMN IF NOT EXISTS important_deadlines TEXT;",
    "ALTER TABLE complaints ADD COLUMN IF NOT EXISTS filing_method VARCHAR(30);",
    "ALTER TABLE complaints ADD COLUMN IF NOT EXISTS recipient_email VARCHAR(255);",
    "ALTER TABLE complaints ADD COLUMN IF NOT EXISTS filed_at TIMESTAMP;",
    "ALTER TABLE complaints ADD COLUMN IF NOT EXISTS filing_assistance_requested BOOLEAN DEFAULT FALSE;",
    "ALTER TABLE complaints ADD COLUMN IF NOT EXISTS filing_assistance_requested_at TIMESTAMP;",
    "ALTER TABLE complaints ADD COLUMN IF NOT EXISTS filing_assistance_notes TEXT;",
]


async def main():
    async with engine.begin() as conn:
        for stmt in STATEMENTS:
            print(f"  → {stmt.strip()[:80]}...")
            await conn.execute(text(stmt))
    print("\n✅ Complaint filing columns added successfully.")


if __name__ == "__main__":
    asyncio.run(main())
