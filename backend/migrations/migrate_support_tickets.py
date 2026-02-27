"""
Migration: Create support_tickets and ticket_messages tables for feedback/support system.

Run once:
    cd backend
    python migrations/migrate_support_tickets.py
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import text
from app.models.database import engine as async_engine


SQL_STATEMENTS = [
    # Support Tickets Table
    """
    CREATE TABLE IF NOT EXISTS support_tickets (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        ticket_number VARCHAR(20) NOT NULL UNIQUE,
        user_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        type VARCHAR(30) NOT NULL DEFAULT 'feedback',
        subject VARCHAR(300) NOT NULL,
        description TEXT NOT NULL,
        status VARCHAR(20) NOT NULL DEFAULT 'open',
        priority VARCHAR(20) DEFAULT 'medium',
        assigned_to UUID REFERENCES users(id) ON DELETE SET NULL,
        chat_unlocked BOOLEAN DEFAULT FALSE,
        tags JSONB DEFAULT '[]'::jsonb,
        metadata JSONB DEFAULT '{}'::jsonb,
        resolution_notes TEXT,
        resolved_at TIMESTAMP,
        resolved_by UUID REFERENCES users(id) ON DELETE SET NULL,
        created_at TIMESTAMP DEFAULT NOW(),
        updated_at TIMESTAMP DEFAULT NOW()
    )
    """,
    # Ticket Messages Table
    """
    CREATE TABLE IF NOT EXISTS ticket_messages (
        id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
        ticket_id UUID NOT NULL REFERENCES support_tickets(id) ON DELETE CASCADE,
        sender_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        is_admin BOOLEAN DEFAULT FALSE,
        message TEXT NOT NULL,
        attachments JSONB DEFAULT '[]'::jsonb,
        is_read BOOLEAN DEFAULT FALSE,
        read_at TIMESTAMP,
        is_internal BOOLEAN DEFAULT FALSE,
        created_at TIMESTAMP DEFAULT NOW()
    )
    """,
    # Indexes
    "CREATE INDEX IF NOT EXISTS idx_support_tickets_user_id ON support_tickets(user_id)",
    "CREATE INDEX IF NOT EXISTS idx_support_tickets_status ON support_tickets(status)",
    "CREATE INDEX IF NOT EXISTS idx_support_tickets_type ON support_tickets(type)",
    "CREATE INDEX IF NOT EXISTS idx_support_tickets_priority ON support_tickets(priority)",
    "CREATE INDEX IF NOT EXISTS idx_support_tickets_assigned_to ON support_tickets(assigned_to)",
    "CREATE INDEX IF NOT EXISTS idx_support_tickets_created_at ON support_tickets(created_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_ticket_messages_ticket_id ON ticket_messages(ticket_id)",
    "CREATE INDEX IF NOT EXISTS idx_ticket_messages_sender_id ON ticket_messages(sender_id)",
    "CREATE INDEX IF NOT EXISTS idx_ticket_messages_created_at ON ticket_messages(created_at)",
    "CREATE INDEX IF NOT EXISTS idx_ticket_messages_unread ON ticket_messages(ticket_id, is_read) WHERE is_read = FALSE",
]


async def main():
    print("Creating support ticket tables...")
    
    async with async_engine.begin() as conn:
        for i, sql in enumerate(SQL_STATEMENTS):
            await conn.execute(text(sql))
            if i == 0:
                print("✓ Created support_tickets table")
            elif i == 1:
                print("✓ Created ticket_messages table")
        print("✓ Created indexes")
    
    await async_engine.dispose()
    print("\n✅ Migration completed successfully!")


if __name__ == "__main__":
    asyncio.run(main())
