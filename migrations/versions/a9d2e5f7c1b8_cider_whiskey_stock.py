"""Cider and whiskey stock

Revision ID: a9d2e5f7c1b8
Revises: f1a8c3d6e9b4
Create Date: 2026-12-29 12:00:00

Adds the bag columns cider and whiskey stock needs: container size, how many
were bought and are left (cider), and a rough fill level (whiskey).

Idempotent: skips columns that already exist. Downgrade is a no-op (older
code ignores the nullable columns).
"""
from alembic import op
import sqlalchemy as sa


revision = 'a9d2e5f7c1b8'
down_revision = 'f1a8c3d6e9b4'
branch_labels = None
depends_on = None


def upgrade():
    existing = {c['name'] for c in sa.inspect(op.get_bind()).get_columns('bag')}
    columns = [
        sa.Column('size_ml', sa.Float(), nullable=True),
        sa.Column('quantity', sa.Integer(), nullable=True),
        sa.Column('quantity_left', sa.Integer(), nullable=True),
        sa.Column('fill_pct', sa.Integer(), nullable=True),
    ]
    missing = [c for c in columns if c.name not in existing]
    if not missing:
        return
    with op.batch_alter_table('bag') as batch_op:
        for column in missing:
            batch_op.add_column(column)


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
