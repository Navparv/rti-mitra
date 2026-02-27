"""
Migration: Add version tracking to generated documents and other AI-generated content

Adds:
- parent_id: UUID reference to the original document (NULL for originals)
- version_number: Integer version (1 for original, 2+ for regenerations)
- quality_mode: The generation quality preset used
- generation_metadata: JSON with tokens used, model, etc.

Run with: python migrate_add_versions.py
"""

import asyncio
import os
import sys

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.models.database import engine as async_engine


MIGRATIONS = [
    # GeneratedDocument versions
    """
    ALTER TABLE generated_documents 
    ADD COLUMN IF NOT EXISTS parent_id UUID REFERENCES generated_documents(id) ON DELETE SET NULL;
    """,
    """
    ALTER TABLE generated_documents 
    ADD COLUMN IF NOT EXISTS version_number INTEGER DEFAULT 1;
    """,
    """
    ALTER TABLE generated_documents 
    ADD COLUMN IF NOT EXISTS quality_mode VARCHAR(30) DEFAULT 'standard';
    """,
    """
    ALTER TABLE generated_documents 
    ADD COLUMN IF NOT EXISTS generation_metadata JSON;
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_generated_documents_parent_id ON generated_documents(parent_id);
    """,
    
    # RTI Applications versions
    """
    ALTER TABLE rti_applications 
    ADD COLUMN IF NOT EXISTS parent_id UUID REFERENCES rti_applications(id) ON DELETE SET NULL;
    """,
    """
    ALTER TABLE rti_applications 
    ADD COLUMN IF NOT EXISTS version_number INTEGER DEFAULT 1;
    """,
    """
    ALTER TABLE rti_applications 
    ADD COLUMN IF NOT EXISTS quality_mode VARCHAR(30) DEFAULT 'standard';
    """,
    """
    ALTER TABLE rti_applications 
    ADD COLUMN IF NOT EXISTS generation_metadata JSON;
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_rti_applications_parent_id ON rti_applications(parent_id);
    """,
    
    # FIR versions
    """
    ALTER TABLE firs 
    ADD COLUMN IF NOT EXISTS parent_id UUID REFERENCES firs(id) ON DELETE SET NULL;
    """,
    """
    ALTER TABLE firs 
    ADD COLUMN IF NOT EXISTS version_number INTEGER DEFAULT 1;
    """,
    """
    ALTER TABLE firs 
    ADD COLUMN IF NOT EXISTS quality_mode VARCHAR(30) DEFAULT 'standard';
    """,
    """
    ALTER TABLE firs 
    ADD COLUMN IF NOT EXISTS generation_metadata JSON;
    """,
    """
    CREATE INDEX IF NOT EXISTS idx_firs_parent_id ON firs(parent_id);
    """,
    
    # Legal Notices versions (if table exists)
    """
    DO $$
    BEGIN
        IF EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'legal_notices') THEN
            ALTER TABLE legal_notices 
            ADD COLUMN IF NOT EXISTS parent_id UUID REFERENCES legal_notices(id) ON DELETE SET NULL;
            ALTER TABLE legal_notices 
            ADD COLUMN IF NOT EXISTS version_number INTEGER DEFAULT 1;
            ALTER TABLE legal_notices 
            ADD COLUMN IF NOT EXISTS quality_mode VARCHAR(30) DEFAULT 'standard';
            ALTER TABLE legal_notices 
            ADD COLUMN IF NOT EXISTS generation_metadata JSON;
        END IF;
    END $$;
    """,
    
    # Complaints versions (if table exists)
    """
    DO $$
    BEGIN
        IF EXISTS (SELECT FROM information_schema.tables WHERE table_name = 'complaints') THEN
            ALTER TABLE complaints 
            ADD COLUMN IF NOT EXISTS parent_id UUID REFERENCES complaints(id) ON DELETE SET NULL;
            ALTER TABLE complaints 
            ADD COLUMN IF NOT EXISTS version_number INTEGER DEFAULT 1;
            ALTER TABLE complaints 
            ADD COLUMN IF NOT EXISTS quality_mode VARCHAR(30) DEFAULT 'standard';
            ALTER TABLE complaints 
            ADD COLUMN IF NOT EXISTS generation_metadata JSON;
        END IF;
    END $$;
    """,
]


async def run_migrations():
    """Execute all version-tracking migrations."""
    async with async_engine.begin() as conn:
        for i, migration in enumerate(MIGRATIONS, 1):
            try:
                await conn.execute(text(migration))
                print(f"✓ Migration {i}/{len(MIGRATIONS)} completed")
            except Exception as e:
                if "already exists" in str(e).lower() or "duplicate" in str(e).lower():
                    print(f"⊘ Migration {i}/{len(MIGRATIONS)} skipped (already applied)")
                else:
                    print(f"✗ Migration {i}/{len(MIGRATIONS)} failed: {e}")
    
    print("\n✅ Version tracking migration complete!")


if __name__ == "__main__":
    asyncio.run(run_migrations())
