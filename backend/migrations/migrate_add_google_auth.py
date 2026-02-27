"""
Migration script: Add missing Google OAuth columns to users table.
"""
import asyncio
from app.models.database import engine
from sqlalchemy import text

async def migrate():
    async with engine.begin() as conn:
        print("Running migration: Add Google OAuth columns to users table...")

        # 1. Add google_id column
        await conn.execute(text("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS google_id VARCHAR(255) UNIQUE
        """))
        print("  + Added google_id column")

        # 2. Add picture_url column
        await conn.execute(text("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS picture_url VARCHAR(500)
        """))
        print("  + Added picture_url column")

        # 3. Add auth_provider column
        await conn.execute(text("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS auth_provider VARCHAR(50) DEFAULT 'local'
        """))
        print("  + Added auth_provider column")

        # 4. Fix phone column — make it nullable (Google users don't have phone)
        await conn.execute(text("""
            ALTER TABLE users ALTER COLUMN phone DROP NOT NULL
        """))
        print("  + Made phone column nullable")

        # 5. Create index on google_id for fast lookups
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_users_google_id ON users (google_id)
        """))
        print("  + Created index on google_id")

        # Verify
        result = await conn.execute(
            text("SELECT column_name, data_type, is_nullable FROM information_schema.columns WHERE table_name = 'users' ORDER BY ordinal_position")
        )
        print("\nUpdated users table schema:")
        for row in result:
            print(f"  {row[0]}: {row[1]} (nullable: {row[2]})")

    print("\nMigration complete!")

asyncio.run(migrate())
