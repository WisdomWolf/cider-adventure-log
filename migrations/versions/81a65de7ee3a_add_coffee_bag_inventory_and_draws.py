"""Add coffee bag inventory (bag, draw) and link ratings to draws

Revision ID: 81a65de7ee3a
Revises: 7c1e5a9d2b40
Create Date: 2026-12-08 09:02:04.236225

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '81a65de7ee3a'
down_revision = '7c1e5a9d2b40'
branch_labels = None
depends_on = None


def upgrade():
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
    with op.batch_alter_table('bag', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_bag_beverage_id'), ['beverage_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_bag_parent_bag_id'), ['parent_bag_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_bag_status'), ['status'], unique=False)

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
    with op.batch_alter_table('draw', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_draw_bag_id'), ['bag_id'], unique=False)

    with op.batch_alter_table('rating', schema=None) as batch_op:
        batch_op.add_column(sa.Column('draw_id', sa.Integer(), nullable=True))
        batch_op.create_unique_constraint('uq_rating_draw_id', ['draw_id'])
        batch_op.create_foreign_key('fk_rating_draw_id_draw', 'draw', ['draw_id'], ['id'], ondelete='SET NULL')



def downgrade():
    with op.batch_alter_table('rating', schema=None) as batch_op:
        batch_op.drop_constraint('fk_rating_draw_id_draw', type_='foreignkey')
        batch_op.drop_constraint('uq_rating_draw_id', type_='unique')
        batch_op.drop_column('draw_id')

    with op.batch_alter_table('draw', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_draw_bag_id'))

    op.drop_table('draw')
    with op.batch_alter_table('bag', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_bag_status'))
        batch_op.drop_index(batch_op.f('ix_bag_parent_bag_id'))
        batch_op.drop_index(batch_op.f('ix_bag_beverage_id'))

    op.drop_table('bag')
