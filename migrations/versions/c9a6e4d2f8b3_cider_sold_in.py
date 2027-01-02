"""Variety packs a cider is only sold in

Revision ID: c9a6e4d2f8b3
Revises: b8f5d3c1e7a2
Create Date: 2027-01-02 16:00:00

A list of pack names, on the cider itself: unlike bag.pack_id, it says nothing
about anyone's stock.

Idempotent: only adds what's missing. Downgrade is a no-op.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = 'c9a6e4d2f8b3'
down_revision = 'b8f5d3c1e7a2'
branch_labels = None
depends_on = None


def upgrade():
    if 'sold_in' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('cider_details')}:
        with op.batch_alter_table('cider_details') as batch_op:
            batch_op.add_column(sa.Column('sold_in', sa.JSON().with_variant(postgresql.JSONB(), 'postgresql'), nullable=True))


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
