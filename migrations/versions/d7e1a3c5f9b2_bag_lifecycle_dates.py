"""Bag lifecycle dates are days, not timestamps

Revision ID: d7e1a3c5f9b2
Revises: c4d8f2a6b1e3
Create Date: 2026-12-08 17:00:00

ordered/received/frozen/thawed/opened/finished only ever mattered to the
day, like roast_date; store them as DATE, dropping the time of day.

Idempotent: columns already of type DATE are skipped. Downgrade is a no-op;
older code still works against DATE columns (Postgres casts the timestamps it
writes, and reads come back as dates).
"""
from alembic import op
import sqlalchemy as sa


revision = 'd7e1a3c5f9b2'
down_revision = 'c4d8f2a6b1e3'
branch_labels = None
depends_on = None

COLUMNS = ('ordered_at', 'received_at', 'frozen_at', 'thawed_at', 'opened_at', 'finished_at')


def upgrade():
    bind = op.get_bind()
    types = {c['name']: c['type'] for c in sa.inspect(bind).get_columns('bag')}
    todo = [c for c in COLUMNS if c in types and not (isinstance(types[c], sa.Date) and not isinstance(types[c], sa.DateTime))]
    if not todo:
        return

    if bind.dialect.name == 'postgresql':
        for column in todo:
            op.alter_column('bag', column, type_=sa.Date(), existing_nullable=True, postgresql_using=f'{column}::date')
    else:
        # SQLite doesn't enforce column types (and a table rebuild would CAST
        # the text to a number), so just trim the stored text to YYYY-MM-DD,
        # which is what a Date column reads back. Re-running is harmless.
        for column in todo:
            op.execute(sa.text(
                f'UPDATE bag SET {column} = substr({column}, 1, 10) '
                f"WHERE {column} IS NOT NULL AND length({column}) > 10"
            ))


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
