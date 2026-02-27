"""
Migration: Create YouTube Agent tables
  - yt_videos
  - yt_comments
  - yt_drafted_replies
  - yt_audit_logs

Run: python migrate_yt_agent.py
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
        # Create YT Agent tables
        tables = ["yt_videos", "yt_comments", "yt_drafted_replies", "yt_audit_logs"]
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
            "WHERE table_schema = 'public' AND table_name LIKE 'yt_%' "
            "ORDER BY table_name"
        ))
        rows = result.fetchall()
        print(f"\n  YouTube Agent tables in DB: {[r[0] for r in rows]}")

    await engine.dispose()
    print("\n  Migration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
