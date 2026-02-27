"""
Migration: Add credit system columns and table.

Run this after deploying:
  python migrate_add_credits.py

Adds:
  - users.credit_balance (float, default 0)
  - users.drafts_generated (int, default 0)
  - credit_transactions table
"""

import asyncio
import sys
from pathlib import Path

# Ensure backend dir is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text
from app.models.database import engine


async def migrate():
    async with engine.begin() as conn:
        # Add credit_balance to users
        await conn.execute(text("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS credit_balance FLOAT DEFAULT 0.0 NOT NULL
        """))
        print("✅ Added users.credit_balance")

        # Add drafts_generated to users
        await conn.execute(text("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS drafts_generated INTEGER DEFAULT 0 NOT NULL
        """))
        print("✅ Added users.drafts_generated")

        # Create credit_transactions table
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS credit_transactions (
                id UUID PRIMARY KEY,
                user_id UUID NOT NULL REFERENCES users(id),
                type VARCHAR(20) NOT NULL,
                amount FLOAT NOT NULL,
                balance_after FLOAT NOT NULL,
                description VARCHAR(500),
                feature VARCHAR(50),
                razorpay_payment_id VARCHAR(100),
                created_at TIMESTAMP DEFAULT NOW()
            )
        """))
        print("✅ Created credit_transactions table")

        # Add index on user_id
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS ix_credit_transactions_user_id
            ON credit_transactions(user_id)
        """))
        print("✅ Added index on credit_transactions.user_id")

    print("\n🎉 Migration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
