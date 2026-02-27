"""
Migration script: Create generated_documents table for Document Generator feature.
Supports Rent Agreements, Wills, POA, Affidavits, Partnership Deeds,
Promissory Notes, Gift Deeds, NDAs, and Employment Offer Letters.
"""
import asyncio
from app.models.database import engine
from sqlalchemy import text


async def migrate():
    async with engine.begin() as conn:
        print("Running migration: Create generated_documents table...")

        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS generated_documents (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                user_id UUID REFERENCES users(id),

                -- Document classification
                document_type VARCHAR(50) NOT NULL,

                -- Parties & context (JSON for flexibility across doc types)
                parties JSONB NOT NULL DEFAULT '{}',
                document_details JSONB NOT NULL DEFAULT '{}',

                -- General metadata
                title VARCHAR(500),
                language VARCHAR(30) DEFAULT 'English',
                state VARCHAR(100),
                city VARCHAR(100),

                -- AI output
                generated_text TEXT,
                clauses JSONB,
                legal_notes JSONB,
                stamp_duty_info TEXT,
                registration_info TEXT,
                ai_confidence FLOAT,

                -- Status
                status VARCHAR(30) DEFAULT 'draft',
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW()
            )
        """))
        print("  + Created generated_documents table")

        # Create indexes
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_generated_documents_user_id
            ON generated_documents(user_id)
        """))
        print("  + Created index on user_id")

        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_generated_documents_type
            ON generated_documents(document_type)
        """))
        print("  + Created index on document_type")

        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_generated_documents_created
            ON generated_documents(created_at DESC)
        """))
        print("  + Created index on created_at")

        # Add document_generator platform fee if fee_config table exists
        try:
            await conn.execute(text("""
                INSERT INTO fee_config (key, value) VALUES ('platform.document_generator', 5.00)
                ON CONFLICT (key) DO NOTHING
            """))
            print("  + Added document_generator fee to fee_config")
        except Exception as e:
            print(f"  ~ Fee config skip (table may not exist): {e}")

        # Verify
        result = await conn.execute(
            text("""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_name = 'generated_documents'
                ORDER BY ordinal_position
            """)
        )
        rows = result.fetchall()
        if rows:
            print(f"\n  ✓ Table verified with {len(rows)} columns:")
            for row in rows:
                print(f"    - {row[0]} ({row[1]})")
        else:
            print("  ✗ Table not found — migration may have failed")

    print("\nMigration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
