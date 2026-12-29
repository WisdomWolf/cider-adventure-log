"""Several reviews per dose

Revision ID: d4a9c6e1b3f8
Revises: c2f7b4e8d1a6
Create Date: 2026-12-29 14:00:00

A dose could have one review in total. With shared bags, each person can
review the same cup: uniqueness moves from draw_id to (draw_id, user_id).

Idempotent: checks which constraints exist. Downgrade is a no-op.
"""
from alembic import op
import sqlalchemy as sa


revision = 'd4a9c6e1b3f8'
down_revision = 'c2f7b4e8d1a6'
branch_labels = None
depends_on = None


def upgrade():
    names = {u['name'] for u in sa.inspect(op.get_bind()).get_unique_constraints('rating')}
    if 'uq_rating_draw_id' not in names and 'uq_rating_draw_user' in names:
        return
    with op.batch_alter_table('rating') as batch_op:
        if 'uq_rating_draw_id' in names:
            batch_op.drop_constraint('uq_rating_draw_id', type_='unique')
        if 'uq_rating_draw_user' not in names:
            batch_op.create_unique_constraint('uq_rating_draw_user', ['draw_id', 'user_id'])


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
