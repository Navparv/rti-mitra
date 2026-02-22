"""add attachment metadata and text_content

Revision ID: 0003_attachments_metadata_text
Revises: 0002_add_attachments
Create Date: 2026-02-21 21:10:00.000000
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0003_attachments_metadata_text'
down_revision = '0002_add_attachments'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('attachments', sa.Column('doc_name', sa.String(length=255), nullable=True))
    op.add_column('attachments', sa.Column('doc_description', sa.String(length=1000), nullable=True))
    op.add_column('attachments', sa.Column('text_content', sa.Text(), nullable=True))


def downgrade():
    op.drop_column('attachments', 'text_content')
    op.drop_column('attachments', 'doc_description')
    op.drop_column('attachments', 'doc_name')
