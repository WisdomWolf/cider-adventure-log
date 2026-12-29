"""Shared inventory

Revision ID: c2f7b4e8d1a6
Revises: a9d2e5f7c1b8
Create Date: 2026-12-29 13:00:00

Adds sharing_link (two people who agreed to share) and bag_share (who else
can see and use a bag besides its owner).

Idempotent: skips tables that already exist. Downgrade is a no-op (older code
ignores the tables; shared bags are then only visible to their owner).
"""
from alembic import op
import sqlalchemy as sa


revision = 'c2f7b4e8d1a6'
down_revision = 'a9d2e5f7c1b8'
branch_labels = None
depends_on = None


def upgrade():
    tables = set(sa.inspect(op.get_bind()).get_table_names())

    if 'sharing_link' not in tables:
        op.create_table(
            'sharing_link',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('inviter_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('invitee_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), nullable=False),
            sa.Column('accepted_at', sa.DateTime(), nullable=True),
            sa.Column('inviter_default', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('invitee_default', sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=True),
            sa.UniqueConstraint('inviter_id', 'invitee_id', name='uq_sharing_link_pair'),
        )
        op.create_index('ix_sharing_link_inviter_id', 'sharing_link', ['inviter_id'])
        op.create_index('ix_sharing_link_invitee_id', 'sharing_link', ['invitee_id'])

    if 'bag_share' not in tables:
        op.create_table(
            'bag_share',
            sa.Column('bag_id', sa.Integer(), sa.ForeignKey('bag.id', ondelete='CASCADE'), primary_key=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('user.id', ondelete='CASCADE'), primary_key=True),
        )
        op.create_index('ix_bag_share_user_id', 'bag_share', ['user_id'])


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
