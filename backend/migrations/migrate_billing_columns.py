"""
Migration: Create invoices table (if not exists) with full GST/TDS billing columns.

Run once:
    cd backend
    python migrations/migrate_billing_columns.py
"""

import asyncio
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import text
from app.models.database import engine as async_engine


# Create the invoices table if it doesn't exist
CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS invoices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    invoice_number VARCHAR(30) NOT NULL UNIQUE,
    case_id UUID REFERENCES cases(id) ON DELETE SET NULL,
    client_id UUID NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    lawyer_id UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,

    -- Dates
    invoice_date DATE NOT NULL,
    due_date DATE NOT NULL,

    -- GST compliance
    financial_year VARCHAR(10),
    place_of_supply VARCHAR(100),
    sac_code VARCHAR(10) DEFAULT '998211',
    supplier_gstin VARCHAR(20),
    recipient_gstin VARCHAR(20),
    is_reverse_charge BOOLEAN DEFAULT FALSE,

    -- Line items
    items JSONB,
    subtotal FLOAT DEFAULT 0,
    discount FLOAT DEFAULT 0,
    discount_type VARCHAR(10) DEFAULT 'flat',

    -- Tax breakdown
    tax_rate FLOAT DEFAULT 18,
    tax_amount FLOAT DEFAULT 0,
    cgst_rate FLOAT DEFAULT 9,
    cgst_amount FLOAT DEFAULT 0,
    sgst_rate FLOAT DEFAULT 9,
    sgst_amount FLOAT DEFAULT 0,
    igst_rate FLOAT DEFAULT 0,
    igst_amount FLOAT DEFAULT 0,
    is_igst BOOLEAN DEFAULT FALSE,

    -- TDS
    tds_applicable BOOLEAN DEFAULT FALSE,
    tds_rate FLOAT DEFAULT 10,
    tds_amount FLOAT DEFAULT 0,

    -- Totals
    total FLOAT DEFAULT 0,
    net_payable FLOAT DEFAULT 0,

    -- Notes & terms
    notes TEXT,
    payment_terms TEXT,

    -- Status
    status VARCHAR(20) DEFAULT 'draft',
    invoice_type VARCHAR(20) DEFAULT 'tax_invoice',

    -- Payment
    paid_amount FLOAT DEFAULT 0,
    paid_date DATE,
    payment_mode VARCHAR(30),
    payment_reference VARCHAR(100),

    -- Timestamps
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

-- Create index on invoice_number
CREATE INDEX IF NOT EXISTS idx_invoices_invoice_number ON invoices(invoice_number);
-- Create index on client_id
CREATE INDEX IF NOT EXISTS idx_invoices_client_id ON invoices(client_id);
-- Create index on lawyer_id
CREATE INDEX IF NOT EXISTS idx_invoices_lawyer_id ON invoices(lawyer_id);
-- Create index on case_id
CREATE INDEX IF NOT EXISTS idx_invoices_case_id ON invoices(case_id);
"""

# Add any missing columns (for existing tables)
ADD_COLUMNS_SQL = """
-- GST compliance columns
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS financial_year VARCHAR(10);
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS place_of_supply VARCHAR(100);
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS sac_code VARCHAR(10) DEFAULT '998211';
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS supplier_gstin VARCHAR(20);
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS recipient_gstin VARCHAR(20);
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS is_reverse_charge BOOLEAN DEFAULT FALSE;

-- Tax breakdown
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS cgst_rate FLOAT DEFAULT 9;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS cgst_amount FLOAT DEFAULT 0;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS sgst_rate FLOAT DEFAULT 9;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS sgst_amount FLOAT DEFAULT 0;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS igst_rate FLOAT DEFAULT 0;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS igst_amount FLOAT DEFAULT 0;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS is_igst BOOLEAN DEFAULT FALSE;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS discount_type VARCHAR(10) DEFAULT 'flat';

-- TDS
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS tds_applicable BOOLEAN DEFAULT FALSE;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS tds_rate FLOAT DEFAULT 10;
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS tds_amount FLOAT DEFAULT 0;

-- Net payable
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS net_payable FLOAT DEFAULT 0;

-- Invoice type & payment reference
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS invoice_type VARCHAR(20) DEFAULT 'tax_invoice';
ALTER TABLE invoices ADD COLUMN IF NOT EXISTS payment_reference VARCHAR(100);
"""


async def run_migration():
    async with async_engine.begin() as conn:
        # Step 1: Create table if not exists
        print("📦 Creating invoices table if not exists...")
        for statement in CREATE_TABLE_SQL.strip().split(";"):
            stmt = statement.strip()
            if stmt and not stmt.startswith("--"):
                await conn.execute(text(stmt))
        print("✅ Invoices table ready!")

        # Step 2: Add any missing columns (for existing tables)
        print("🔧 Adding any missing columns...")
        for statement in ADD_COLUMNS_SQL.strip().split(";"):
            stmt = statement.strip()
            if stmt and not stmt.startswith("--"):
                await conn.execute(text(stmt))
        print("✅ All billing columns ensured!")


if __name__ == "__main__":
    # --- DB CONNECTION DETAILS ---
    url = async_engine.url
    print("-" * 50)
    print("DEBUG: DATABASE CONNECTION DETAILS")
    print(f"HOST:     {url.host}")
    print(f"PORT:     {url.port}")
    print(f"DATABASE: {url.database}")
    print(f"USER:     {url.username}")
    print("-" * 50)
    asyncio.run(run_migration())
