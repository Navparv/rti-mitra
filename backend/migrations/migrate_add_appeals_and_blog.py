"""
Migration: Add appeal draft columns to rti_applications table.
Also adds blog_posts table for the blog/SEO engine.

Run: python migrate_add_appeals_and_blog.py
"""

import asyncio
import sys
from pathlib import Path

# Ensure the backend directory is on sys.path
_backend_dir = str(Path(__file__).resolve().parent.parent)
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from sqlalchemy import text
from app.models.database import engine


async def migrate():
    async with engine.begin() as conn:
        print("🔄 Running migration: appeals + blog...")

        # === Appeal columns on rti_applications ===
        for col_name, col_type in [
            ("first_appeal_draft", "TEXT"),
            ("second_appeal_draft", "TEXT"),
        ]:
            try:
                await conn.execute(text(
                    f"ALTER TABLE rti_applications ADD COLUMN IF NOT EXISTS {col_name} {col_type}"
                ))
                print(f"   ✅ Added column: rti_applications.{col_name}")
            except Exception as e:
                print(f"   ⚠️  Column {col_name} may already exist: {e}")

        # === Blog Posts table ===
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS blog_posts (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                slug VARCHAR(255) NOT NULL UNIQUE,
                title VARCHAR(500) NOT NULL,
                excerpt TEXT,
                content TEXT NOT NULL,
                category VARCHAR(100),
                tags TEXT[],
                meta_title VARCHAR(500),
                meta_description VARCHAR(500),
                featured_image VARCHAR(500),
                author VARCHAR(255) DEFAULT 'RTI Mitra',
                status VARCHAR(50) DEFAULT 'published',
                published_at TIMESTAMP DEFAULT NOW(),
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW()
            )
        """))
        print("   ✅ Created table: blog_posts")

        # Index for fast slug lookups
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_blog_slug ON blog_posts(slug)"
        ))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_blog_category ON blog_posts(category)"
        ))
        await conn.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_blog_status ON blog_posts(status)"
        ))
        print("   ✅ Created indexes on blog_posts")

    print("✅ Migration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
