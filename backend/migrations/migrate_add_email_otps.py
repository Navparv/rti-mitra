"""
Migration: Create email_otps table for OTP-based authentication.
Run: python migrate_add_email_otps.py
"""
import asyncio
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from app.models.database import engine


CREATE_SQL = """
CREATE TABLE IF NOT EXISTS email_otps (
    id UUID PRIMARY KEY,
    email VARCHAR(255) NOT NULL,
    otp_code VARCHAR(6) NOT NULL,
    purpose VARCHAR(30) NOT NULL DEFAULT 'login',
    full_name VARCHAR(255),
    attempts INTEGER NOT NULL DEFAULT 0,
    is_used BOOLEAN NOT NULL DEFAULT FALSE,
    expires_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_email_otps_email ON email_otps (email);
CREATE INDEX IF NOT EXISTS ix_email_otps_expires_at ON email_otps (expires_at);
"""


async def run():
    async with engine.begin() as conn:
        for stmt in CREATE_SQL.strip().split(";"):
            stmt = stmt.strip()
            if stmt:
                await conn.execute(__import__("sqlalchemy").text(stmt))
                print(f"OK: {stmt[:60]}...")
    print("\nMigration complete -- email_otps table created.")


if __name__ == "__main__":
    asyncio.run(run())
