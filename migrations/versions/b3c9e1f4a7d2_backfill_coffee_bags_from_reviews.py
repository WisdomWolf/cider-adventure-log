"""Backfill coffee bags from existing reviews' roast dates

Revision ID: b3c9e1f4a7d2
Revises: 81a65de7ee3a
Create Date: 2026-12-08 10:30:00

Before bags existed, coffee reviews stored the roast date in their JSON
attributes. Group those reviews by (coffee, roast date) into one bag each and
link every review to it through a dose (draw) record, so roast date lives in
one place. The bag is marked finished (or, if a bag of that coffee with that
roast date already exists, the reviews join it instead). Weight is unknown,
so these bags don't track remaining grams. Reviews without a roast date stay
unlinked.

Idempotent: only reviews not yet linked to a draw are touched, so re-running
is harmless. Downgrade is a no-op.
"""
import json
from collections import defaultdict
from datetime import date, datetime

from alembic import op
import sqlalchemy as sa


revision = 'b3c9e1f4a7d2'
down_revision = '81a65de7ee3a'
branch_labels = None
depends_on = None

DOSE_G = 16.0

beverage = sa.table('beverage', sa.column('id', sa.Integer), sa.column('type', sa.String))
rating = sa.table(
    'rating',
    sa.column('id', sa.Integer),
    sa.column('beverage_id', sa.Integer),
    sa.column('user_id', sa.Integer),
    sa.column('attributes', sa.JSON),
    sa.column('created_at', sa.DateTime),
    sa.column('draw_id', sa.Integer),
)
bag = sa.table(
    'bag',
    sa.column('id', sa.Integer),
    sa.column('beverage_id', sa.Integer),
    sa.column('status', sa.String),
    sa.column('roast_date', sa.Date),
    sa.column('notes', sa.String),
    sa.column('received_at', sa.DateTime),
    sa.column('opened_at', sa.DateTime),
    sa.column('finished_at', sa.DateTime),
    sa.column('created_at', sa.DateTime),
)
draw = sa.table(
    'draw',
    sa.column('id', sa.Integer),
    sa.column('bag_id', sa.Integer),
    sa.column('user_id', sa.Integer),
    sa.column('grams', sa.Float),
    sa.column('at', sa.DateTime),
)


def _attributes(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return None
    return value if isinstance(value, dict) else None


def _roast_date(attributes):
    raw = (attributes or {}).get('roast_date')
    if not raw:
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def upgrade():
    conn = op.get_bind()
    rows = conn.execute(
        sa.select(rating.c.id, rating.c.beverage_id, rating.c.user_id, rating.c.attributes, rating.c.created_at)
        .select_from(rating.join(beverage, rating.c.beverage_id == beverage.c.id))
        .where(beverage.c.type == 'coffee', rating.c.draw_id.is_(None))
    ).fetchall()

    groups = defaultdict(list)
    for row in rows:
        attributes = _attributes(row.attributes)
        roast_date = _roast_date(attributes)
        if roast_date:
            groups[(row.beverage_id, roast_date)].append((row, attributes))

    for (beverage_id, roast_date), reviews in groups.items():
        times = [r.created_at for r, _ in reviews if r.created_at]
        first, last = (min(times), max(times)) if times else (None, None)

        bag_id = conn.execute(
            sa.select(bag.c.id)
            .where(bag.c.beverage_id == beverage_id, bag.c.roast_date == roast_date)
            .order_by(bag.c.id)
            .limit(1)
        ).scalar()
        if bag_id is None:
            bag_id = conn.execute(
                bag.insert().values(
                    beverage_id=beverage_id,
                    status='finished',
                    roast_date=roast_date,
                    notes='Recreated from earlier reviews',
                    received_at=first,
                    opened_at=first,
                    finished_at=last,
                    created_at=first,
                ).returning(bag.c.id)
            ).scalar()

        for review, attributes in reviews:
            draw_id = conn.execute(
                draw.insert().values(
                    bag_id=bag_id,
                    user_id=review.user_id,
                    grams=DOSE_G,
                    at=review.created_at or first or datetime.now(),
                ).returning(draw.c.id)
            ).scalar()
            remaining = {k: v for k, v in attributes.items() if k != 'roast_date'}
            conn.execute(
                rating.update()
                .where(rating.c.id == review.id)
                .values(draw_id=draw_id, attributes=remaining if remaining else sa.null())
            )


def downgrade():
    # No-op by design: roll back by deploying the previous image.
    pass
