"""Variety packs

Revision ID: b8f5d3c1e7a2
Revises: a7e4c2b9d6f1
Create Date: 2027-01-02 15:00:00

Adds variety_pack (a name and one price) and bag.pack_id, for cider entries
that were bought together.

Idempotent: only adds what's missing. Downgrade is a no-op (older code ignores
them).
"""
from alembic import op
import sqlalchemy as sa


revision = 'b8f5d3c1e7a2'
down_revision = 'a7e4c2b9d6f1'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if 'variety_pack' not in inspector.get_table_names():
        op.create_table(
            'variety_pack',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('name', sa.String(), nullable=False),
            sa.Column('price', sa.Float(), nullable=True),
        )
    if 'pack_id' not in {c['name'] for c in inspector.get_columns('bag')}:
        with op.batch_alter_table('bag') as batch_op:
            batch_op.add_column(sa.Column('pack_id', sa.Integer(), nullable=True))
            batch_op.create_foreign_key('bag_pack_id_fkey', 'variety_pack', ['pack_id'], ['id'], ondelete='SET NULL')
            batch_op.create_index('ix_bag_pack_id', ['pack_id'])


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
