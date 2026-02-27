"""
Migration: Add send_mode column to legal_notices table.
Run: python migrate_legal_notice_send_mode.py
"""
import asyncio
import ssl
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text
from app.config import settings


async def migrate():
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE
    engine = create_async_engine(
        settings.async_database_url,
        connect_args={"ssl": ssl_ctx},
    )
    async with engine.begin() as conn:
        # Add send_mode column
        await conn.execute(text("""
            ALTER TABLE legal_notices
            ADD COLUMN IF NOT EXISTS send_mode VARCHAR(20) DEFAULT 'self';
        """))
        print("✅ Added send_mode column to legal_notices table")

    await engine.dispose()
    print("🎉 Migration complete!")

if __name__ == "__main__":
    asyncio.run(migrate())
