"""
Seed script: Insert sample lawyers from _lawyer_seed_data.py
Run: python seed_lawyers.py
"""

import asyncio
import sys
from pathlib import Path

_backend_dir = str(Path(__file__).resolve().parent)
if _backend_dir not in sys.path:
    sys.path.insert(0, _backend_dir)

from sqlalchemy import text
from app.models.database import engine
from app.routers._lawyer_seed_data import SEED_LAWYERS
import uuid


async def seed():
    async with engine.begin() as conn:
        # Check existing count
        result = await conn.execute(text("SELECT COUNT(*) FROM lawyers"))
        count = result.scalar()
        if count and count > 0:
            print(f"[SKIP] Already {count} lawyers in DB. Skipping seed.")
            return

        print(f"[*] Inserting {len(SEED_LAWYERS)} sample lawyers...")
        for i, lawyer in enumerate(SEED_LAWYERS):
            await conn.execute(text("""
                INSERT INTO lawyers (id, name, slug, email, phone, city, state, specializations, experience_years, consultation_fee, bio, photo_url, google_maps_link, languages, is_verified, is_active, rating, total_consultations)
                VALUES (:id, :name, :slug, :email, :phone, :city, :state, :specializations, :experience_years, :consultation_fee, :bio, :photo_url, :google_maps_link, :languages, :is_verified, :is_active, :rating, :total_consultations)
            """), {
                "id": str(uuid.uuid4()),
                "name": lawyer["name"],
                "slug": lawyer["slug"],
                "email": lawyer["email"],
                "phone": lawyer["phone"],
                "city": lawyer["city"],
                "state": lawyer["state"],
                "specializations": lawyer["specializations"],
                "experience_years": lawyer["experience_years"],
                "consultation_fee": lawyer["consultation_fee"],
                "bio": lawyer["bio"],
                "photo_url": lawyer.get("photo_url"),
                "google_maps_link": lawyer.get("google_maps_link"),
                "languages": lawyer["languages"],
                "is_verified": lawyer["is_verified"],
                "is_active": lawyer["is_active"],
                "rating": lawyer["rating"],
                "total_consultations": lawyer["total_consultations"],
            })
            print(f"   [{i+1}/{len(SEED_LAWYERS)}] {lawyer['name']} ({lawyer['city']})")

        print(f"[OK] Seeded {len(SEED_LAWYERS)} lawyers successfully!")

if __name__ == "__main__":
    asyncio.run(seed())
