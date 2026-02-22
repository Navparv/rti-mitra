"""add enquiries table

Revision ID: 0001_add_enquiries
Revises: 
Create Date: 2026-02-21 00:00:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0001_add_enquiries'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'enquiries',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True, server_default=sa.text('gen_random_uuid()')),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('organisation', sa.String(length=255), nullable=True),
        sa.Column('org_type', sa.String(length=100), nullable=True),
        sa.Column('org_size', sa.String(length=100), nullable=True),
        sa.Column('services', sa.JSON(), nullable=True),
        sa.Column('budget', sa.String(length=100), nullable=True),
        sa.Column('preferred_contact', sa.String(length=50), nullable=True),
        sa.Column('email', sa.String(length=255), nullable=False),
        sa.Column('phone', sa.String(length=40), nullable=True),
        sa.Column('message', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=30), nullable=True, server_default='new'),
        sa.Column('processed_by', sa.String(length=255), nullable=True),
        sa.Column('processed_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
    )


def downgrade():
    op.drop_table('enquiries')
