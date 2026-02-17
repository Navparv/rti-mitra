import asyncio
from app.models.database import engine
from sqlalchemy import text

async def test():
    async with engine.connect() as conn:
        # Check tables
        result = await conn.execute(
            text("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
        )
        tables = [row[0] for row in result]
        print("Tables:", tables)

        if "users" in tables:
            # Check users table columns
            result = await conn.execute(
                text("SELECT column_name, data_type, is_nullable FROM information_schema.columns WHERE table_name = 'users' ORDER BY ordinal_position")
            )
            print("\nUsers table columns:")
            for row in result:
                print(f"  {row[0]}: {row[1]} (nullable: {row[2]})")
        else:
            print("WARNING: 'users' table does NOT exist!")

asyncio.run(test())
