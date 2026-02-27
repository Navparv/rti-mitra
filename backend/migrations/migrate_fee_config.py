"""
Migration: Create fee_config table + add review/response columns to rti_applications.
Seeds default fee values that admins can then adjust from the console.
"""
import asyncio
from app.models.database import engine
from sqlalchemy import text


# Default fees to seed
DEFAULT_FEES = [
    # Platform fees
    ("platform.draft_generation", 5.00, "Draft Generation Fee", "platform", "Fixed platform fee per AI draft generation"),
    ("platform.pio_ai_search", 2.00, "PIO AI Search Fee", "platform", "Fixed platform fee per AI-powered PIO lookup"),
    ("platform.pdf_generation", 0.00, "PDF Generation Fee", "platform", "Fee for PDF/DOCX/TXT download (currently free)"),

    # Physical service fees
    ("physical.printing", 15.00, "Printing Cost", "physical", "Cost of printing the RTI application"),
    ("physical.court_fee_stamp", 10.00, "Court Fee Stamp", "physical", "Mandatory ₹10 RTI fee stamp"),
    ("physical.registered_post", 50.00, "Registered Post", "physical", "India Post registered letter cost"),
    ("physical.packaging", 5.00, "Packaging & Handling", "physical", "Envelope and handling cost"),

    # Tier pricing (in INR, not paise)
    ("tier.full_service", 150.00, "Print & Post Price", "tier", "Full-service Print & Post price (2 copies: PIO + user)"),
    ("tier.enterprise", 1499.00, "Enterprise Monthly", "tier", "Enterprise/NGO monthly subscription price"),

    # System settings
    ("system.min_topup_inr", 20.00, "Minimum Top-Up", "system", "Minimum credit top-up amount in INR"),
    ("system.low_balance_threshold", 10.00, "Low Balance Alert", "system", "Threshold below which low balance warning appears"),
    ("system.gateway_fee_percent", 2.00, "Gateway Fee %", "system", "Razorpay payment gateway fee percentage"),
    ("system.min_draft_balance", 10.00, "Min Balance for Draft", "system", "Minimum credit balance required to generate a draft (below this, user sees top-up warning)"),
]


async def migrate():
    async with engine.begin() as conn:
        print("Running migration: fee_config table + review/response columns...\n")

        # 1. Create fee_config table
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS fee_config (
                key VARCHAR(100) PRIMARY KEY,
                value FLOAT NOT NULL,
                label VARCHAR(255) NOT NULL,
                category VARCHAR(50) NOT NULL,
                description TEXT,
                updated_at TIMESTAMP DEFAULT NOW()
            )
        """))
        print("  + Created fee_config table")

        # 2. Seed default fees (INSERT ... ON CONFLICT DO NOTHING — don't overwrite existing)
        for key, value, label, category, description in DEFAULT_FEES:
            await conn.execute(text("""
                INSERT INTO fee_config (key, value, label, category, description, updated_at)
                VALUES (:key, :value, :label, :category, :description, NOW())
                ON CONFLICT (key) DO NOTHING
            """), {"key": key, "value": value, "label": label, "category": category, "description": description})
        print(f"  + Seeded {len(DEFAULT_FEES)} default fee entries")

        # 3. Add review columns to rti_applications
        for col, dtype, default in [
            ("review_status", "VARCHAR(30)", "'not_required'"),
            ("reviewed_by", "VARCHAR(255)", None),
            ("reviewed_at", "TIMESTAMP", None),
            ("review_notes", "TEXT", None),
            ("pio_response_text", "TEXT", None),
            ("pio_response_date", "TIMESTAMP", None),
            ("pio_response_satisfied", "BOOLEAN", None),
        ]:
            default_clause = f" DEFAULT {default}" if default else ""
            await conn.execute(text(f"""
                ALTER TABLE rti_applications
                ADD COLUMN IF NOT EXISTS {col} {dtype}{default_clause}
            """))
        print("  + Added review + PIO response columns to rti_applications")

        # Verify
        result = await conn.execute(text("""
            SELECT COUNT(*) FROM fee_config
        """))
        count = result.scalar()
        print(f"\n  ✓ fee_config has {count} entries")

    print("\nMigration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
