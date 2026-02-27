"""
Migration script: Add filing method, response tracking, and reminder tables.

New columns on rti_applications:
  - filing_method   (enum: self, email, efiling, post)
  - pio_email       (VARCHAR 255)
  - filed_at        (TIMESTAMP)
  - response_deadline (TIMESTAMP)

New tables:
  - rti_responses   — tracks PIO replies per application
  - reminder_logs   — prevents duplicate reminder emails/SMS
"""
import asyncio
from app.models.database import engine
from sqlalchemy import text


async def migrate():
    async with engine.begin() as conn:
        print("Running migration: Add filing/response/reminder features...\n")

        # ── 1. Create FilingMethod enum type (if not exists) ──
        await conn.execute(text("""
            DO $$
            BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'filingmethod') THEN
                    CREATE TYPE filingmethod AS ENUM ('self', 'email', 'efiling', 'post');
                END IF;
            END$$;
        """))
        print("  + Ensured filingmethod enum type exists")

        # ── 2. Add new columns to rti_applications ──
        await conn.execute(text("""
            ALTER TABLE rti_applications
            ADD COLUMN IF NOT EXISTS filing_method filingmethod
        """))
        print("  + Added filing_method column")

        await conn.execute(text("""
            ALTER TABLE rti_applications
            ADD COLUMN IF NOT EXISTS pio_email VARCHAR(255)
        """))
        print("  + Added pio_email column")

        await conn.execute(text("""
            ALTER TABLE rti_applications
            ADD COLUMN IF NOT EXISTS filed_at TIMESTAMP
        """))
        print("  + Added filed_at column")

        await conn.execute(text("""
            ALTER TABLE rti_applications
            ADD COLUMN IF NOT EXISTS response_deadline TIMESTAMP
        """))
        print("  + Added response_deadline column")

        # ── 3. Create rti_responses table ──
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS rti_responses (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                application_id UUID NOT NULL REFERENCES rti_applications(id),
                user_id UUID NOT NULL REFERENCES users(id),
                response_type VARCHAR(50) NOT NULL,
                received_date TIMESTAMP NOT NULL,
                summary TEXT,
                full_text TEXT,
                is_satisfactory BOOLEAN,
                notes TEXT,
                attachment_ids TEXT,
                created_at TIMESTAMP DEFAULT now(),
                updated_at TIMESTAMP DEFAULT now()
            )
        """))
        print("  + Created rti_responses table")

        # ── 4. Create reminder_logs table ──
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS reminder_logs (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                application_id UUID NOT NULL REFERENCES rti_applications(id),
                user_id UUID NOT NULL REFERENCES users(id),
                reminder_type VARCHAR(50) NOT NULL,
                channel VARCHAR(30) NOT NULL,
                sent_at TIMESTAMP DEFAULT now(),
                status VARCHAR(30) DEFAULT 'sent',
                error_message TEXT
            )
        """))
        print("  + Created reminder_logs table")

        # ── 5. Add indexes ──
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_rti_responses_app
                ON rti_responses(application_id)
        """))
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_reminder_logs_app
                ON reminder_logs(application_id)
        """))
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_reminder_logs_type
                ON reminder_logs(application_id, reminder_type)
        """))
        print("  + Created indexes")

        # ── 6. Verify ──
        result = await conn.execute(text("""
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_name = 'rti_applications'
              AND column_name IN ('filing_method', 'pio_email', 'filed_at', 'response_deadline')
            ORDER BY column_name
        """))
        for row in result.fetchall():
            print(f"  ✓ rti_applications.{row[0]} ({row[1]})")

        for tbl in ("rti_responses", "reminder_logs"):
            result = await conn.execute(text(f"""
                SELECT COUNT(*) FROM information_schema.tables
                WHERE table_name = '{tbl}'
            """))
            count = result.scalar()
            print(f"  ✓ Table {tbl}: {'exists' if count else 'MISSING'}")

    print("\nMigration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
