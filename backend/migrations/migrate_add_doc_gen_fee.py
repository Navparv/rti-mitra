"""
Migration: Add document_generator platform fee to fee_config table.
Seeds the fee entry so admins can configure it from the console.

Run: python migrations/migrate_add_doc_gen_fee.py
"""
import asyncio
import sys
from pathlib import Path

# Add backend root to path (this script lives in backend/migrations/)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.database import engine
from sqlalchemy import text


FEES_TO_ADD = [
    # (key, value, label, category, description)
    (
        "platform.document_generator",
        5.00,
        "Document Generator Fee",
        "platform",
        "Fixed platform fee per AI-powered legal document generation (Rent Agreement, Will, POA, Affidavit, NDA, etc.)",
    ),
]


async def migrate():
    async with engine.begin() as conn:
        print("Adding document_generator fee to fee_config...\n")

        for key, value, label, category, description in FEES_TO_ADD:
            await conn.execute(text("""
                INSERT INTO fee_config (key, value, label, category, description, updated_at)
                VALUES (:key, :value, :label, :category, :description, NOW())
                ON CONFLICT (key) DO NOTHING
            """), {
                "key": key,
                "value": value,
                "label": label,
                "category": category,
                "description": description,
            })
            print(f"  + Seeded: {key} = ₹{value}")

        # Verify
        result = await conn.execute(text(
            "SELECT key, value, label FROM fee_config WHERE key LIKE 'platform.%' ORDER BY key"
        ))
        rows = result.fetchall()
        print(f"\n  Platform fees in DB ({len(rows)} entries):")
        for row in rows:
            print(f"    {row[0]} = ₹{row[1]} ({row[2]})")

    await engine.dispose()
    print("\nMigration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
