"""Bag wishlist rank

Revision ID: f1a8c3d6e9b4
Revises: b7d4f1a3c6e8
Create Date: 2026-12-25 12:00:00

Adds bag.wishlist_rank, the owner's own ordering of their wishlist.

Idempotent: skipped when the column already exists. Downgrade is a no-op
(older code ignores the nullable column).
"""
from alembic import op
import sqlalchemy as sa


revision = 'f1a8c3d6e9b4'
down_revision = 'b7d4f1a3c6e8'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if 'wishlist_rank' in {c['name'] for c in inspector.get_columns('bag')}:
        return
    with op.batch_alter_table('bag') as batch_op:
        batch_op.add_column(sa.Column('wishlist_rank', sa.Integer(), nullable=True))


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
