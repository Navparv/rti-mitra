"""
Migration: Add structured_data column to generated_documents table.
Stores JSON with preamble, party_details, definitions, signatories, etc.

Run with: python migrate_add_structured_data.py
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy import text
from app.models.database import engine


async def migrate():
    async with engine.begin() as conn:
        # Check if column already exists
        result = await conn.execute(text("""
            SELECT column_name FROM information_schema.columns
            WHERE table_name = 'generated_documents' AND column_name = 'structured_data'
        """))
        if result.fetchone():
            print("Column 'structured_data' already exists — skipping.")
            return

        await conn.execute(text("""
            ALTER TABLE generated_documents
            ADD COLUMN structured_data JSON DEFAULT NULL
        """))
        print("Added 'structured_data' column to generated_documents table.")


if __name__ == "__main__":
    asyncio.run(migrate())
