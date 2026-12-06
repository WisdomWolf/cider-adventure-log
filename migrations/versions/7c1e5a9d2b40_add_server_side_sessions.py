"""Add sessions table for server-side sessions (Flask-Session)

Revision ID: 7c1e5a9d2b40
Revises: 0284c7492f4e
Create Date: 2026-12-06 15:40:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '7c1e5a9d2b40'
down_revision = '0284c7492f4e'
branch_labels = None
depends_on = None


def upgrade():
    # Flask-Session also creates this table on app start-up (checkfirst), and
    # `flask db upgrade` starts the app before migrating, so it may already exist.
    if sa.inspect(op.get_bind()).has_table('sessions'):
        return
    op.create_table(
        'sessions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('session_id', sa.String(length=255), nullable=True),
        sa.Column('data', sa.LargeBinary(), nullable=True),
        sa.Column('expiry', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('session_id'),
    )


def downgrade():
    op.drop_table('sessions')
