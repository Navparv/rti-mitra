"""
Migration: Add lawyer self-service columns to the 'lawyers' table.
  - user_id (FK to users.id, unique) — links lawyer profile to a user account
  - bar_council_id, enrollment_year — for verification
  - address — office/chamber address
  - services (JSONB) — structured list of services/rates
"""
import asyncio
from app.models.database import engine
from sqlalchemy import text


async def migrate():
    async with engine.begin() as conn:
        print("Running migration: lawyer self-service columns...\n")

        columns = [
            ("user_id", "UUID REFERENCES users(id)", None),
            ("bar_council_id", "VARCHAR(100)", None),
            ("enrollment_year", "INTEGER", None),
            ("address", "TEXT", None),
            ("services", "JSONB", None),
        ]

        for col, dtype, default in columns:
            default_clause = f" DEFAULT {default}" if default else ""
            await conn.execute(text(f"""
                ALTER TABLE lawyers
                ADD COLUMN IF NOT EXISTS {col} {dtype}{default_clause}
            """))
            print(f"  + Added column: {col} ({dtype})")

        # Add unique index on user_id (one profile per user)
        await conn.execute(text("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_lawyers_user_id
            ON lawyers (user_id) WHERE user_id IS NOT NULL
        """))
        print("  + Created unique index on lawyers.user_id")

        # Verify
        result = await conn.execute(text("""
            SELECT column_name, data_type FROM information_schema.columns
            WHERE table_name = 'lawyers'
            ORDER BY ordinal_position
        """))
        rows = result.fetchall()
        print(f"\n  lawyers table columns ({len(rows)}):")
        for col_name, dtype in rows:
            print(f"    {col_name}: {dtype}")

        print("\nDone!")


if __name__ == "__main__":
    asyncio.run(migrate())
