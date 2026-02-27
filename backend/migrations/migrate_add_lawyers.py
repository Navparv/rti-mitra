"""
Migration: Add lawyers and lawyer_bookings tables.

Run: python migrate_add_lawyers.py
"""

import asyncio
import sys
from pathlib import Path

# Ensure the backend directory is on sys.path
_backend_dir = str(Path(__file__).resolve().parent.parent)
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from sqlalchemy import text
from app.models.database import engine


async def migrate():
    async with engine.begin() as conn:
        print("[*] Running migration: lawyers + lawyer_bookings...")

        # === lawyers table ===
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS lawyers (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                name VARCHAR(300) NOT NULL,
                slug VARCHAR(300) UNIQUE NOT NULL,
                email VARCHAR(320),
                phone VARCHAR(20),
                city VARCHAR(200) NOT NULL,
                state VARCHAR(200) NOT NULL,
                specializations TEXT[] DEFAULT '{}',
                experience_years INTEGER DEFAULT 0,
                consultation_fee FLOAT DEFAULT 500.0,
                bio TEXT,
                photo_url TEXT,
                google_maps_link TEXT,
                languages TEXT[] DEFAULT '{}',
                is_verified BOOLEAN DEFAULT FALSE,
                is_active BOOLEAN DEFAULT TRUE,
                rating FLOAT DEFAULT 0.0,
                total_consultations INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT NOW(),
                updated_at TIMESTAMP DEFAULT NOW()
            );
        """))
        print("   [OK] lawyers table ready")

        # Indexes
        for idx_name, idx_col in [
            ("ix_lawyers_slug", "slug"),
            ("ix_lawyers_state", "state"),
        ]:
            try:
                await conn.execute(text(f"CREATE INDEX IF NOT EXISTS {idx_name} ON lawyers ({idx_col});"))
            except Exception:
                pass

        # === lawyer_bookings table ===
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS lawyer_bookings (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                lawyer_id UUID NOT NULL REFERENCES lawyers(id),
                user_id UUID REFERENCES users(id),
                user_name VARCHAR(300),
                user_email VARCHAR(320),
                user_phone VARCHAR(20),
                amount FLOAT NOT NULL,
                status VARCHAR(30) DEFAULT 'pending',
                razorpay_order_id VARCHAR(100),
                razorpay_payment_id VARCHAR(100),
                notes TEXT,
                booked_at TIMESTAMP DEFAULT NOW(),
                confirmed_at TIMESTAMP
            );
        """))
        print("   [OK] lawyer_bookings table ready")

        print("[OK] Migration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
