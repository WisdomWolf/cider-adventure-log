"""Bag undo stack

Revision ID: e2b6c8d4a1f7
Revises: d7e1a3c5f9b2
Create Date: 2026-12-08 18:00:00

Adds bag.undo_stack, the recent status changes that can be undone.

Idempotent: skipped when the column already exists. Downgrade is a no-op
(older code ignores the nullable column).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite


revision = 'e2b6c8d4a1f7'
down_revision = 'd7e1a3c5f9b2'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    if 'undo_stack' in {c['name'] for c in inspector.get_columns('bag')}:
        return
    json_type = postgresql.JSONB().with_variant(sqlite.JSON(), 'sqlite')
    with op.batch_alter_table('bag') as batch_op:
        batch_op.add_column(sa.Column('undo_stack', json_type, nullable=True))


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
