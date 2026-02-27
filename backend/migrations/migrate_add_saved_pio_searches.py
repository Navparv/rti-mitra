"""
Migration: Add saved_pio_searches table.
Stores complete AI PIO search results (query, summary, guidance, citations, PIO list)
so users can save and revisit full searches.

Also adds 'source' column to pio_directory to track AI-inserted entries.

Run: python migrate_add_saved_pio_searches.py
"""

import asyncio
from sqlalchemy import text
from app.models.database import engine

MIGRATION_SQL = """
-- Saved PIO Searches table
CREATE TABLE IF NOT EXISTS saved_pio_searches (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    query VARCHAR(500) NOT NULL,
    state VARCHAR(100),
    district VARCHAR(100),
    grievance TEXT,
    summary TEXT,
    guidance TEXT,
    appellate_authority TEXT,
    citations JSONB,
    results JSONB,
    label VARCHAR(255),
    created_at TIMESTAMP DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_saved_pio_searches_user_id ON saved_pio_searches(user_id);

-- Add source column to pio_directory to distinguish manual vs AI-inserted
ALTER TABLE pio_directory ADD COLUMN IF NOT EXISTS source VARCHAR(50) DEFAULT 'manual';
"""


async def main():
    async with engine.begin() as conn:
        for stmt in MIGRATION_SQL.strip().split(";"):
            stmt = stmt.strip()
            if stmt:
                await conn.execute(text(stmt))
        print("Migration complete: saved_pio_searches table created, pio_directory.source column added.")


if __name__ == "__main__":
    asyncio.run(main())
