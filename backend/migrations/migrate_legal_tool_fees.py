"""
Migration: Seed fee_config rows for the 4 legal tools.
Uses INSERT ... ON CONFLICT DO NOTHING so it won't overwrite any existing values.
"""
import asyncio
from app.models.database import engine
from sqlalchemy import text


LEGAL_TOOL_FEES = [
    ("platform.legal_notice",     1.00, "Legal Notice Fee",     "platform", "Platform fee per legal notice generation"),
    ("platform.legal_advisor",    1.00, "Legal Advisor Fee",    "platform", "Platform fee per legal query analysis"),
    ("platform.complaint",        1.00, "Complaint Fee",        "platform", "Platform fee per complaint generation"),
    ("platform.legal_translator", 1.00, "Legal Translator Fee", "platform", "Platform fee per legal document translation"),
]


async def migrate():
    async with engine.begin() as conn:
        print("Running migration: seed legal tool platform fees...\n")

        for key, value, label, category, description in LEGAL_TOOL_FEES:
            await conn.execute(text("""
                INSERT INTO fee_config (key, value, label, category, description, updated_at)
                VALUES (:key, :value, :label, :category, :description, NOW())
                ON CONFLICT (key) DO NOTHING
            """), {"key": key, "value": value, "label": label, "category": category, "description": description})

        print(f"  + Seeded {len(LEGAL_TOOL_FEES)} legal tool fee entries")

        # Verify
        result = await conn.execute(text("""
            SELECT key, value FROM fee_config WHERE key LIKE 'platform.legal%' OR key = 'platform.complaint'
            ORDER BY key
        """))
        rows = result.fetchall()
        print(f"\n  Legal tool fees in DB ({len(rows)} rows):")
        for key, value in rows:
            print(f"    {key} = ₹{value:.2f}")

        print("\nDone!")


if __name__ == "__main__":
    asyncio.run(migrate())
