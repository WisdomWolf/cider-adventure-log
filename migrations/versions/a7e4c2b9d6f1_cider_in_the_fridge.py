"""How many of a cider entry are in the fridge

Revision ID: a7e4c2b9d6f1
Revises: f3c8a1d5e9b2
Create Date: 2027-01-02 14:00:00

Blank means none are.

Idempotent: only adds what's missing. Downgrade is a no-op.
"""
from alembic import op
import sqlalchemy as sa


revision = 'a7e4c2b9d6f1'
down_revision = 'f3c8a1d5e9b2'
branch_labels = None
depends_on = None


def upgrade():
    if 'quantity_cold' not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns('bag')}:
        with op.batch_alter_table('bag') as batch_op:
            batch_op.add_column(sa.Column('quantity_cold', sa.Integer(), nullable=True))


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
