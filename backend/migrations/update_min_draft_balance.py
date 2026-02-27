"""One-time migration: Update system.min_draft_balance from 5 to 10."""
import asyncio
from sqlalchemy import text
from app.models.database import engine


async def update():
    async with engine.begin() as conn:
        result = await conn.execute(
            text("SELECT value FROM fee_config WHERE key = 'system.min_draft_balance'")
        )
        row = result.scalar()
        print(f"Current min_draft_balance: {row}")

        await conn.execute(
            text("UPDATE fee_config SET value = 10.0, updated_at = NOW() WHERE key = 'system.min_draft_balance'")
        )

        result2 = await conn.execute(
            text("SELECT value FROM fee_config WHERE key = 'system.min_draft_balance'")
        )
        row2 = result2.scalar()
        print(f"Updated min_draft_balance: {row2}")


if __name__ == "__main__":
    asyncio.run(update())
