"""
Fix task status - reset all tasks to 'pending'
"""
import asyncio
import os
import sys

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.models.database import engine as async_engine


async def main():
    async with async_engine.begin() as conn:
        # Reset all tasks to pending
        result = await conn.execute(text("""
            UPDATE case_tasks 
            SET status = 'pending', completed_at = NULL
        """))
        print(f"Reset {result.rowcount} tasks to 'pending' status")
        
        # Also set default for future inserts
        await conn.execute(text("""
            ALTER TABLE case_tasks ALTER COLUMN status SET DEFAULT 'pending'
        """))
        print("Set default status to 'pending' for case_tasks table")
    
    await async_engine.dispose()
    print("Migration completed successfully!")


if __name__ == "__main__":
    asyncio.run(main())
