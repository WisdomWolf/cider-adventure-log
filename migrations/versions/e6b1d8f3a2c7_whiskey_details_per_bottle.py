"""Whiskey age and features; year and batch number per bottle

Revision ID: e6b1d8f3a2c7
Revises: d4a9c6e1b3f8
Create Date: 2026-12-29 17:00:00

A whiskey's year and batch differ from bottle to bottle, so they move to the
bag. The old whiskey_details columns stay, unused, so the previous image keeps
working during a rollout or after a rollback.

Idempotent: only adds what's missing and only fills in blanks. Downgrade is a
no-op.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB


revision = 'e6b1d8f3a2c7'
down_revision = 'd4a9c6e1b3f8'
branch_labels = None
depends_on = None


def _add_missing(table, columns):
    existing = {c['name'] for c in sa.inspect(op.get_bind()).get_columns(table)}
    missing = [c for c in columns if c.name not in existing]
    if missing:
        with op.batch_alter_table(table) as batch_op:
            for column in missing:
                batch_op.add_column(column)
    return missing


def upgrade():
    _add_missing('whiskey_details', [
        sa.Column('age_years', sa.Float(), nullable=True),
        sa.Column('features', JSONB().with_variant(sa.JSON(), 'sqlite'), nullable=True),
    ])
    added = _add_missing('bag', [
        sa.Column('year', sa.Integer(), nullable=True),
        sa.Column('batch_number', sa.String(), nullable=True),
    ])
    # Only the first time: later, a blank on a bottle is there on purpose.
    for column in added:
        op.execute(f"""
            UPDATE bag SET {column.name} =
                (SELECT w.{column.name} FROM whiskey_details w WHERE w.id = bag.beverage_id)
            WHERE beverage_id IN (SELECT id FROM whiskey_details WHERE {column.name} IS NOT NULL)
        """)


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
