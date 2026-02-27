"""
Migration: Add FIR drafting platform fee + firs table.

Run: python migrations/migrate_add_fir_fee.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.models.database import engine
from sqlalchemy import text


FEES_TO_ADD = [
    (
        "platform.fir_drafting",
        2.00,
        "FIR Drafting Fee",
        "platform",
        "Fixed platform fee per AI-powered FIR draft generation with IPC/BNS section identification",
    ),
]

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS firs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    fir_type VARCHAR(50) NOT NULL,
    complainant_name VARCHAR(500) NOT NULL,
    complainant_address TEXT NOT NULL,
    complainant_contact VARCHAR(200),
    complainant_id_reference VARCHAR(200),
    accused_name VARCHAR(500),
    accused_description TEXT,
    incident_date VARCHAR(50),
    incident_time VARCHAR(50),
    incident_location TEXT NOT NULL,
    incident_state VARCHAR(100),
    facts TEXT NOT NULL,
    language VARCHAR(50) DEFAULT 'English',
    witnesses TEXT,
    property_involved TEXT,
    evidence_available TEXT,
    generated_fir TEXT,
    applicable_sections JSONB,
    offence_classification VARCHAR(200),
    jurisdiction_guidance TEXT,
    filing_steps JSONB,
    evidence_checklist JSONB,
    if_police_refuse TEXT,
    online_filing_info TEXT,
    ai_confidence FLOAT,
    important_timelines TEXT,
    status VARCHAR(20) DEFAULT 'draft',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
"""


async def migrate():
    async with engine.begin() as conn:
        # 1. Create firs table
        print("Creating firs table...")
        await conn.execute(text(CREATE_TABLE_SQL))
        print("  + firs table ready")

        # 2. Seed fee
        print("\nAdding fir_drafting fee to fee_config...\n")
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

        # 3. Verify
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
