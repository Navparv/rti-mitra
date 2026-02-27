"""
Migration script: Add signature_data column to users table.
"""
import asyncio
from app.models.database import engine
from sqlalchemy import text


async def migrate():
    async with engine.begin() as conn:
        print("Running migration: Add signature_data column to users table...")

        await conn.execute(text("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS signature_data TEXT
        """))
        print("  + Added signature_data column")

        # Verify
        result = await conn.execute(
            text("""
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns
                WHERE table_name = 'users'
                  AND column_name = 'signature_data'
            """)
        )
        row = result.fetchone()
        if row:
            print(f"  ✓ Verified: {row[0]} ({row[1]}, nullable={row[2]})")
        else:
            print("  ✗ Column not found — migration may have failed")

    print("\nMigration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
