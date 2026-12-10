"""Feedback

Revision ID: b7d4f1a3c6e8
Revises: a5c3e7f9b1d2
Create Date: 2026-12-10 11:00:00

Adds user.is_admin (set from the Authentik admin group at SSO login) and the
feedback and feedback_attachment tables for the in-app feedback form.

Idempotent: each column and table is only created when missing. Downgrade is
a no-op (older code ignores them).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite


revision = 'b7d4f1a3c6e8'
down_revision = 'a5c3e7f9b1d2'
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    json_type = postgresql.JSONB().with_variant(sqlite.JSON(), 'sqlite')

    if 'is_admin' not in {c['name'] for c in inspector.get_columns('user')}:
        with op.batch_alter_table('user') as batch_op:
            batch_op.add_column(sa.Column('is_admin', sa.Boolean(), nullable=False, server_default=sa.false()))

    if 'feedback' not in tables:
        op.create_table(
            'feedback',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('user_id', sa.Integer(), sa.ForeignKey('user.id'), nullable=False),
            sa.Column('kind', sa.String(), nullable=False),
            sa.Column('message', sa.Text(), nullable=False),
            sa.Column('context', json_type, nullable=True),
            sa.Column('status', sa.String(), nullable=False),
            sa.Column('created_at', sa.DateTime(), server_default=sa.func.now(), nullable=True),
            sa.Column('updated_at', sa.DateTime(), nullable=True),
        )
        op.create_index('ix_feedback_user_id', 'feedback', ['user_id'])
        op.create_index('ix_feedback_status', 'feedback', ['status'])

    if 'feedback_attachment' not in tables:
        op.create_table(
            'feedback_attachment',
            sa.Column('id', sa.Integer(), primary_key=True),
            sa.Column('feedback_id', sa.Integer(), sa.ForeignKey('feedback.id', ondelete='CASCADE'), nullable=False),
            sa.Column('content_type', sa.String(), nullable=False),
            sa.Column('data', sa.LargeBinary(), nullable=False),
        )
        op.create_index('ix_feedback_attachment_feedback_id', 'feedback_attachment', ['feedback_id'])


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
