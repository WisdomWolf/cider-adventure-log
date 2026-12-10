"""Per-user inventory

Revision ID: a5c3e7f9b1d2
Revises: e2b6c8d4a1f7
Create Date: 2026-12-10 09:00:00

Bags and shop discounts become per user, and users get a preferences column
(e.g. whose ratings the stars on bag cards average).

Adds bag.user_id, vendor_discount.user_id and user.preferences when missing,
then assigns an owner to any bag or discount that has none:
  1. a bag goes to whoever logged the most doses from it;
  2. a portion with no doses goes to its parent bag's owner;
  3. anything left goes to the household's main user: whoever logged the
     most doses overall, else the user with the lowest id.

Idempotent: columns are only added when missing and only rows without an
owner are touched. Downgrade is a no-op (older code ignores the columns).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql, sqlite


revision = 'a5c3e7f9b1d2'
down_revision = 'e2b6c8d4a1f7'
branch_labels = None
depends_on = None


def _columns(inspector, table):
    return {c['name'] for c in inspector.get_columns(table)}


def _indexes(inspector, table):
    return {i['name'] for i in inspector.get_indexes(table)}


def _add_owner_column(inspector, table):
    if 'user_id' in _columns(inspector, table):
        return
    with op.batch_alter_table(table) as batch_op:
        batch_op.add_column(sa.Column('user_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(f'fk_{table}_user_id_user', 'user', ['user_id'], ['id'])
    if f'ix_{table}_user_id' not in _indexes(sa.inspect(op.get_bind()), table):
        op.create_index(f'ix_{table}_user_id', table, ['user_id'])


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    _add_owner_column(inspector, 'bag')
    _add_owner_column(inspector, 'vendor_discount')
    if 'preferences' not in _columns(inspector, 'user'):
        json_type = postgresql.JSONB().with_variant(sqlite.JSON(), 'sqlite')
        with op.batch_alter_table('user') as batch_op:
            batch_op.add_column(sa.Column('preferences', json_type, nullable=True))

    user = sa.table('user', sa.column('id', sa.Integer))
    bag = sa.table(
        'bag',
        sa.column('id', sa.Integer),
        sa.column('user_id', sa.Integer),
        sa.column('parent_bag_id', sa.Integer),
    )
    draw = sa.table('draw', sa.column('bag_id', sa.Integer), sa.column('user_id', sa.Integer))
    discount = sa.table('vendor_discount', sa.column('id', sa.Integer), sa.column('user_id', sa.Integer))

    # 1. Whoever logged the most doses from the bag.
    unowned = bind.execute(sa.select(bag.c.id).where(bag.c.user_id.is_(None))).scalars().all()
    for bag_id in unowned:
        owner = bind.execute(
            sa.select(draw.c.user_id)
            .where(draw.c.bag_id == bag_id)
            .group_by(draw.c.user_id)
            .order_by(sa.func.count().desc(), draw.c.user_id)
            .limit(1)
        ).scalar()
        if owner is not None:
            bind.execute(bag.update().where(bag.c.id == bag_id).values(user_id=owner))

    # 2. Portions follow their parent (repeat for portions of portions).
    parent = bag.alias('parent')
    for _ in range(10):
        rows = bind.execute(
            sa.select(bag.c.id, parent.c.user_id)
            .join(parent, parent.c.id == bag.c.parent_bag_id)
            .where(bag.c.user_id.is_(None), parent.c.user_id.is_not(None))
        ).all()
        if not rows:
            break
        for bag_id, owner in rows:
            bind.execute(bag.update().where(bag.c.id == bag_id).values(user_id=owner))

    # 3. Everything else goes to the main user.
    main_user = bind.execute(
        sa.select(draw.c.user_id)
        .group_by(draw.c.user_id)
        .order_by(sa.func.count().desc(), draw.c.user_id)
        .limit(1)
    ).scalar()
    if main_user is None:
        main_user = bind.execute(sa.select(sa.func.min(user.c.id))).scalar()
    if main_user is not None:
        bind.execute(bag.update().where(bag.c.user_id.is_(None)).values(user_id=main_user))
        bind.execute(discount.update().where(discount.c.user_id.is_(None)).values(user_id=main_user))


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
