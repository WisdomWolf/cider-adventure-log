"""Add coffee bag inventory (bag, draw) and link ratings to draws

Revision ID: 81a65de7ee3a
Revises: 7c1e5a9d2b40
Create Date: 2026-12-08 09:02:04.236225

Idempotent: each step checks whether it has already been applied, so a
partially applied run can simply be re-run. Downgrade is a no-op (roll back
by deploying older code; the new tables and nullable column are harmless).
"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '81a65de7ee3a'
down_revision = '7c1e5a9d2b40'
branch_labels = None
depends_on = None


def _inspector():
    return sa.inspect(op.get_bind())


def _has_index(table, name):
    return any(ix['name'] == name for ix in _inspector().get_indexes(table))


def upgrade():
    tables = set(_inspector().get_table_names())

    if 'bag' not in tables:
        op.create_table('bag',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('beverage_id', sa.Integer(), nullable=False),
        sa.Column('parent_bag_id', sa.Integer(), nullable=True),
        sa.Column('status', sa.String(), nullable=False),
        sa.Column('vendor', sa.String(), nullable=True),
        sa.Column('url', sa.String(), nullable=True),
        sa.Column('price', sa.Float(), nullable=True),
        sa.Column('weight_g', sa.Float(), nullable=True),
        sa.Column('roast_date', sa.Date(), nullable=True),
        sa.Column('rest_days', sa.Integer(), nullable=True),
        sa.Column('notes', sa.String(), nullable=True),
        sa.Column('ordered_at', sa.DateTime(), nullable=True),
        sa.Column('received_at', sa.DateTime(), nullable=True),
        sa.Column('frozen_at', sa.DateTime(), nullable=True),
        sa.Column('thawed_at', sa.DateTime(), nullable=True),
        sa.Column('opened_at', sa.DateTime(), nullable=True),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['beverage_id'], ['beverage.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['parent_bag_id'], ['bag.id'], ),
        sa.PrimaryKeyConstraint('id')
        )
    for column in ('beverage_id', 'parent_bag_id', 'status'):
        name = f'ix_bag_{column}'
        if not _has_index('bag', name):
            op.create_index(name, 'bag', [column], unique=False)

    if 'draw' not in tables:
        op.create_table('draw',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('bag_id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('grams', sa.Float(), nullable=False),
        sa.Column('at', sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(['bag_id'], ['bag.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['user.id'], ),
        sa.PrimaryKeyConstraint('id')
        )
    if not _has_index('draw', 'ix_draw_bag_id'):
        op.create_index('ix_draw_bag_id', 'draw', ['bag_id'], unique=False)

    inspector = _inspector()
    rating_columns = {c['name'] for c in inspector.get_columns('rating')}
    has_unique = any(u['name'] == 'uq_rating_draw_id' for u in inspector.get_unique_constraints('rating'))
    has_fk = any(fk['name'] == 'fk_rating_draw_id_draw' for fk in inspector.get_foreign_keys('rating'))
    if 'draw_id' not in rating_columns or not has_unique or not has_fk:
        with op.batch_alter_table('rating', schema=None) as batch_op:
            if 'draw_id' not in rating_columns:
                batch_op.add_column(sa.Column('draw_id', sa.Integer(), nullable=True))
            if not has_unique:
                batch_op.create_unique_constraint('uq_rating_draw_id', ['draw_id'])
            if not has_fk:
                batch_op.create_foreign_key('fk_rating_draw_id_draw', 'draw', ['draw_id'], ['id'], ondelete='SET NULL')


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
