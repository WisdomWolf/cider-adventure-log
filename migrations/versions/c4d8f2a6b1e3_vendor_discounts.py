"""Vendor discounts, and the discount received on each bag

Revision ID: c4d8f2a6b1e3
Revises: b3c9e1f4a7d2
Create Date: 2026-12-08 15:00:00

Adds the vendor_discount table and bag.discount_pct, and starts with the
25% Beanz discount switched on (only when no Beanz discount exists yet).

Idempotent: every step checks whether it's already been done. Downgrade is a
no-op (roll back by deploying older code; the new table and nullable column
are harmless to it).
"""
from alembic import op
import sqlalchemy as sa


revision = 'c4d8f2a6b1e3'
down_revision = 'b3c9e1f4a7d2'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())

    if 'vendor_discount' not in inspector.get_table_names():
        op.create_table(
            'vendor_discount',
            sa.Column('id', sa.Integer(), nullable=False),
            sa.Column('vendor', sa.String(), nullable=False),
            sa.Column('domain', sa.String(), nullable=True),
            sa.Column('percent', sa.Float(), nullable=False),
            sa.Column('active', sa.Boolean(), nullable=False),
            sa.Column('created_at', sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint('id'),
        )

    if 'discount_pct' not in {c['name'] for c in inspector.get_columns('bag')}:
        with op.batch_alter_table('bag') as batch_op:
            batch_op.add_column(sa.Column('discount_pct', sa.Float(), nullable=True))

    discount = sa.table(
        'vendor_discount',
        sa.column('vendor', sa.String),
        sa.column('domain', sa.String),
        sa.column('percent', sa.Float),
        sa.column('active', sa.Boolean),
        sa.column('created_at', sa.DateTime),
    )
    conn = op.get_bind()
    exists = conn.execute(
        sa.select(sa.func.count()).select_from(discount).where(sa.func.lower(discount.c.vendor) == 'beanz')
    ).scalar()
    if not exists:
        conn.execute(discount.insert().values(
            vendor='Beanz', domain='beanz.com', percent=25.0, active=True, created_at=sa.func.now(),
        ))


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
