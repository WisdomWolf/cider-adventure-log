"""Whiskey origin, and strength per bottle

Revision ID: f3c8a1d5e9b2
Revises: e6b1d8f3a2c7
Create Date: 2026-12-29 18:00:00

`bag.abv` is for a bottle whose strength differs from the whiskey's usual one
(barrel-proof releases vary by batch); blank means the same.

Idempotent: only adds what's missing. Downgrade is a no-op.
"""
from alembic import op
import sqlalchemy as sa


revision = 'f3c8a1d5e9b2'
down_revision = 'e6b1d8f3a2c7'
branch_labels = None
depends_on = None


def upgrade():
    for table, column in (
        ('whiskey_details', sa.Column('origin', sa.String(), nullable=True)),
        ('bag', sa.Column('abv', sa.Float(), nullable=True)),
    ):
        if column.name not in {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}:
            with op.batch_alter_table(table) as batch_op:
                batch_op.add_column(column)


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
