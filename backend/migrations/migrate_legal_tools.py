"""
Migration: Create Legal Tools tables
  - legal_notices
  - legal_queries
  - complaints
  - legal_translations

Run: python migrate_legal_tools.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.database import engine, Base
import app.models.rti_models  # noqa: F401 — ensures all models are registered


async def migrate():
    from sqlalchemy import text

    async with engine.begin() as conn:
        tables = ["legal_notices", "legal_queries", "complaints", "legal_translations"]
        for table_name in tables:
            table = Base.metadata.tables.get(table_name)
            if table is not None:
                await conn.run_sync(table.create, checkfirst=True)
                print(f"  [OK] Table '{table_name}' ensured")
            else:
                print(f"  [SKIP] Table '{table_name}' not found in metadata")

        # Verify
        result = await conn.execute(text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_name IN ('legal_notices', 'legal_queries', 'complaints', 'legal_translations') "
            "ORDER BY table_name"
        ))
        rows = result.fetchall()
        print(f"\n  Legal Tools tables in DB: {[r[0] for r in rows]}")

    await engine.dispose()
    print("\n  Migration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
