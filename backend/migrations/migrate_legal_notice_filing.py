"""
Migration script: Add filing/delivery columns to legal_notices table.
"""
import asyncio
from app.models.database import engine
from sqlalchemy import text


async def migrate():
    async with engine.begin() as conn:
        print("Running migration: Add filing columns to legal_notices table...")

        columns = [
            ("filing_method", "VARCHAR(30)"),
            ("recipient_email", "VARCHAR(255)"),
            ("filed_at", "TIMESTAMP"),
            ("filing_assistance_requested", "BOOLEAN DEFAULT FALSE"),
            ("filing_assistance_requested_at", "TIMESTAMP"),
            ("filing_assistance_notes", "TEXT"),
        ]

        for col_name, col_type in columns:
            await conn.execute(text(f"""
                ALTER TABLE legal_notices
                ADD COLUMN IF NOT EXISTS {col_name} {col_type}
            """))
            print(f"  + Added {col_name} ({col_type})")

        # Verify
        result = await conn.execute(
            text("""
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns
                WHERE table_name = 'legal_notices'
                  AND column_name IN ('filing_method', 'recipient_email', 'filed_at',
                                      'filing_assistance_requested', 'filing_assistance_requested_at',
                                      'filing_assistance_notes')
                ORDER BY ordinal_position
            """)
        )
        rows = result.fetchall()
        print(f"\n  Verified {len(rows)} columns:")
        for row in rows:
            print(f"    ✓ {row[0]} ({row[1]}, nullable={row[2]})")

    await engine.dispose()
    print("\nMigration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
