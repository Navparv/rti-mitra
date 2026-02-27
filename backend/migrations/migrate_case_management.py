"""
Migration: Create all case-management tables.

Tables created:
  - lawyer_profiles
  - clients
  - cases
  - hearings
  - case_notes
  - case_tasks
  - case_documents
  - time_entries
  - invoices
  - case_activities

Run:  python migrations/migrate_case_management.py
"""

import asyncio
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import text
from app.models.database import engine

# Import models so they are registered on Base.metadata
from app.models.case_models import (  # noqa
    LawyerProfile, Client, Case, Hearing, CaseNote,
    CaseTask, CaseDocument, TimeEntry, Invoice, CaseActivity,
)
from app.models.database import Base


TABLES = [
    "lawyer_profiles",
    "clients",
    "cases",
    "hearings",
    "case_notes",
    "case_tasks",
    "case_documents",
    "time_entries",
    "invoices",
    "case_activities",
]


async def migrate():
    async with engine.begin() as conn:
        # Check which tables already exist
        result = await conn.execute(text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public'"
        ))
        existing = {row[0] for row in result.fetchall()}
        print(f"Existing tables: {existing}\n")

        tables_to_create = [t for t in TABLES if t not in existing]

        if not tables_to_create:
            print("All case-management tables already exist.")
        else:
            # Use Base.metadata to create only the missing tables
            await conn.run_sync(
                Base.metadata.create_all,
                tables=[Base.metadata.tables[t] for t in tables_to_create if t in Base.metadata.tables]
            )

            for t in tables_to_create:
                print(f"  ✅  {t} created")

            already = [t for t in TABLES if t in existing]
            for t in already:
                print(f"  ⏭️  {t} already exists")

    # Create useful indexes that aren't part of the model definitions
    async with engine.begin() as conn:
        indexes = [
            "CREATE INDEX IF NOT EXISTS ix_cases_lawyer_id ON cases(lawyer_id)",
            "CREATE INDEX IF NOT EXISTS ix_cases_client_id ON cases(client_id)",
            "CREATE INDEX IF NOT EXISTS ix_cases_status ON cases(status)",
            "CREATE INDEX IF NOT EXISTS ix_cases_next_hearing ON cases(next_hearing_date)",
            "CREATE INDEX IF NOT EXISTS ix_hearings_case_id ON hearings(case_id)",
            "CREATE INDEX IF NOT EXISTS ix_hearings_date ON hearings(hearing_date)",
            "CREATE INDEX IF NOT EXISTS ix_case_tasks_lawyer ON case_tasks(lawyer_id)",
            "CREATE INDEX IF NOT EXISTS ix_case_tasks_due ON case_tasks(due_date)",
            "CREATE INDEX IF NOT EXISTS ix_clients_lawyer ON clients(lawyer_id)",
            "CREATE INDEX IF NOT EXISTS ix_invoices_client ON invoices(client_id)",
            "CREATE INDEX IF NOT EXISTS ix_case_activities_case ON case_activities(case_id)",
        ]
        for idx_sql in indexes:
            await conn.execute(text(idx_sql))
        print("\n  ✅  Additional indexes created")

    # Create sequence for internal case numbering
    async with engine.begin() as conn:
        await conn.execute(text(
            "CREATE SEQUENCE IF NOT EXISTS case_number_seq START 1"
        ))
        print("  ✅  case_number_seq sequence created")

    print("\n🎉  Case management migration complete!")


if __name__ == "__main__":
    asyncio.run(migrate())
