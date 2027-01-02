import base64
from datetime import date, datetime, timedelta
from typing import Any, Optional
from urllib.parse import urlsplit

from flask import g, has_app_context, has_request_context
from flask_login import UserMixin, current_user
from sqlalchemy import func
from sqlalchemy.dialects import sqlite
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db

JSON_VARIANT = JSONB().with_variant(sqlite.JSON(), 'sqlite')


# Options each user can set in Settings, with their allowed values.
USER_PREFERENCES = {
    # Whose ratings the stars on bag cards average: the viewer's or everyone's.
    'rating_scope': {'default': 'mine', 'choices': ('mine', 'everyone')},
}


class User(UserMixin, db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(unique=True, nullable=False)
    display_name: Mapped[Optional[str]]
    password_hash: Mapped[Optional[str]]
    authentik_sub: Mapped[Optional[str]] = mapped_column(unique=True, nullable=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    # Set from the Authentik admin group at each SSO login (or the CLI for
    # password accounts). Admins can read and triage everyone's feedback.
    is_admin: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=db.false())
    # Per-user display options, e.g. {"rating_scope": "mine" | "everyone"}.
    preferences: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON_VARIANT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        insert_default=func.now(),
        default=None,
        nullable=True
    )

    ratings: Mapped[list["Rating"]] = db.relationship(back_populates='user')

    def preference(self, key):
        return (self.preferences or {}).get(key, USER_PREFERENCES[key]['default'])

    def to_person(self) -> dict:
        """How this user appears to others."""
        return {"id": self.id, "name": self.display_name or self.email}

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return bool(self.password_hash) and check_password_hash(self.password_hash, password)


class Beverage(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(nullable=False)
    brand: Mapped[str]
    name: Mapped[str]
    description: Mapped[Optional[str]]
    # Photos are several MB each: only read one when it's actually used, or
    # listing the catalog pulls every photo into memory.
    image = mapped_column(db.LargeBinary, nullable=True, deferred=True)
    # Its size in bytes, which also tells browsers when a photo was replaced.
    image_size = db.column_property(func.length(image))
    created_at: Mapped[datetime] = mapped_column(
        insert_default=func.now(),
        default=None,
        nullable=True
    )

    ratings: Mapped[list["Rating"]] = db.relationship(back_populates='beverage')
    bags: Mapped[list["Bag"]] = db.relationship(
        back_populates='beverage',
        cascade="all, delete-orphan"
    )
    barcodes: Mapped[list["Barcode"]] = db.relationship(
        back_populates='beverage',
        cascade="all, delete-orphan"
    )

    __mapper_args__ = {
        "polymorphic_on": "type",
        "polymorphic_identity": "beverage",
    }

    @hybrid_property
    def average_rating(self) -> float:
        if self.ratings:
            return sum(r.score for r in self.ratings) / len(self.ratings)
        else:
            return None

    def type_details(self) -> dict:
        """Overridden by each subclass to return its own type-specific fields."""
        return {}

    def to_summary_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type,
            "brand": self.brand,
            "name": self.name,
            "barcodes": [
                {"id": barcode.id, "code": barcode.code}
                for barcode in self.barcodes
            ],
            "average_rating": self.average_rating,
        }

    def to_detail_dict(self) -> dict:
        image_base64 = None
        if self.image:
            image_base64 = base64.b64encode(self.image).decode('utf-8')

        data = self.to_summary_dict()
        data.update({
            "description": self.description,
            "image": image_base64,
            "ratings": [
                r.to_dict()
                for r in self.ratings
            ],
            "bags": [
                b.to_dict(include_beverage=False)
                for b in sorted(self.bags, key=lambda b: b.created_at or datetime.min, reverse=True)
                if viewer_can_access(b)
            ],
            "details": self.type_details(),
        })
        return data


class CiderDetails(Beverage):
    id: Mapped[int] = mapped_column(db.ForeignKey('beverage.id'), primary_key=True)
    abv: Mapped[Optional[float]]
    style: Mapped[Optional[str]]
    # Names of the variety packs it comes in, if it can't be bought on its own.
    # (Which pack someone's cans came from is Bag.pack.)
    sold_in: Mapped[Optional[list]] = mapped_column(JSON_VARIANT, nullable=True)

    __mapper_args__ = {"polymorphic_identity": "cider"}

    def type_details(self) -> dict:
        return {"abv": self.abv, "style": self.style, "sold_in": self.sold_in}


class WhiskeyDetails(Beverage):
    id: Mapped[int] = mapped_column(db.ForeignKey('beverage.id'), primary_key=True)
    abv: Mapped[Optional[float]]
    style: Mapped[Optional[str]]
    origin: Mapped[Optional[str]]
    age_years: Mapped[Optional[float]]
    # E.g. ["Single Barrel", "Cask Strength"].
    features: Mapped[Optional[list]] = mapped_column(JSON_VARIANT, nullable=True)
    # Unused: these are per bottle now (see Bag). Kept so the previous image
    # still works if it has to be rolled back to.
    year: Mapped[Optional[int]]
    batch_number: Mapped[Optional[str]]

    __mapper_args__ = {"polymorphic_identity": "whiskey"}

    def type_details(self) -> dict:
        return {
            "abv": self.abv,
            "style": self.style,
            "origin": self.origin,
            "age_years": self.age_years,
            "features": self.features,
        }


class CoffeeDetails(Beverage):
    id: Mapped[int] = mapped_column(db.ForeignKey('beverage.id'), primary_key=True)
    origin: Mapped[Optional[str]]
    roast_level: Mapped[Optional[str]]
    process: Mapped[Optional[str]]
    varietal: Mapped[Optional[str]]
    tasting_notes: Mapped[Optional[str]]

    __mapper_args__ = {"polymorphic_identity": "coffee"}

    def type_details(self) -> dict:
        return {
            "origin": self.origin,
            "roast_level": self.roast_level,
            "process": self.process,
            "varietal": self.varietal,
            "tasting_notes": self.tasting_notes,
        }


BEVERAGE_TYPES = {
    "cider": CiderDetails,
    "whiskey": WhiskeyDetails,
    "coffee": CoffeeDetails,
}


class Barcode(db.Model):
    id: Mapped[int] = mapped_column(primary_key=True)
    beverage_id: Mapped[int] = mapped_column(
        db.ForeignKey('beverage.id'),
        nullable=False
    )
    code: Mapped[str] = mapped_column(nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        insert_default=func.now(),
        default=None,
        nullable=True
    )

    beverage: Mapped["Beverage"] = db.relationship(back_populates="barcodes")


class Rating(db.Model):
    # Each person can review a dose once.
    __table_args__ = (db.UniqueConstraint('draw_id', 'user_id', name='uq_rating_draw_user'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    beverage_id: Mapped[int] = mapped_column(
        db.ForeignKey('beverage.id'),
        nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        db.ForeignKey('user.id'),
        nullable=False
    )
    score: Mapped[int]
    comment: Mapped[Optional[str]]
    purchase_location: Mapped[Optional[str]]
    consumption_location: Mapped[Optional[str]]
    consumption_method: Mapped[Optional[str]]
    attributes: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON_VARIANT, nullable=True)
    # The cup this review is about, when it came out of a tracked bag. Null for
    # reviews of things not in inventory (cafe cups, samples) and for cider/whiskey.
    draw_id: Mapped[Optional[int]] = mapped_column(
        db.ForeignKey('draw.id', ondelete='SET NULL'),
        nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        insert_default=func.now(),
        default=None,
        nullable=True
    )

    beverage: Mapped["Beverage"] = db.relationship(back_populates="ratings")
    user: Mapped["User"] = db.relationship(back_populates="ratings")
    draw: Mapped[Optional["Draw"]] = db.relationship(back_populates="ratings")

    def to_dict(self) -> dict:
        bag = self.draw.bag if self.draw else None
        roast_date = bag.roast_date if bag else None
        days_off_roast = None
        if roast_date and self.created_at:
            days_off_roast = (self.created_at.date() - roast_date).days
        return {
            "id": self.id,
            "score": self.score,
            "comment": self.comment,
            "attributes": self.attributes,
            "consumption_location": self.consumption_location,
            "user_id": self.user_id,
            "taster": self.user.display_name or self.user.email,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "draw_id": self.draw_id,
            "draw_grams": self.draw.grams if self.draw else None,
            "bag_id": bag.id if bag else None,
            "roast_date": roast_date.isoformat() if roast_date else None,
            "days_off_roast": days_off_roast,
        }


# Bag lifecycle, per beverage type. Each status maps to the statuses it may
# move to next. "stocked" is a cider or whiskey that's in the house unopened.
BAG_TRANSITIONS = {
    "coffee": {
        "wishlist": {"ordered", "resting", "frozen", "open", "cancelled"},
        "ordered": {"resting", "frozen", "open", "cancelled", "wishlist"},
        "resting": {"frozen", "open", "finished"},
        "frozen": {"resting", "open", "finished"},
        "open": {"frozen", "finished"},
        "finished": {"open"},
        "cancelled": {"wishlist"},
    },
    # An entry is a number of identical cans or bottles, drunk one at a time.
    # While stocked, some or all of them may be in the fridge (quantity_cold).
    # "ordered" is only a way out for entries that already have that status.
    "cider": {
        "wishlist": {"stocked", "cancelled"},
        "ordered": {"stocked", "cancelled", "wishlist"},
        "stocked": {"finished"},
        "finished": {"stocked"},
        "cancelled": {"wishlist"},
    },
    # An entry is one bottle, with a rough fill level once it's open.
    # Bought in a store, so it goes from the wishlist straight into stock;
    # "ordered" is only a way out for bottles that already have that status.
    "whiskey": {
        "wishlist": {"stocked", "open", "cancelled"},
        "ordered": {"stocked", "open", "cancelled", "wishlist"},
        "stocked": {"open", "finished"},
        "open": {"finished"},
        "finished": {"open"},
        "cancelled": {"wishlist"},
    },
}


def _iso(value):
    return value.isoformat() if value else None


def _viewer_is(user_id) -> bool:
    return has_request_context() and current_user.is_authenticated and current_user.id == user_id


def viewer_can_access(bag) -> bool:
    """Bags are visible to their owner and anyone they're shared with; outside
    a request (CLI, migrations) show all."""
    if not has_request_context():
        return True
    return current_user.is_authenticated and (
        bag.user_id == current_user.id or any(u.id == current_user.id for u in bag.shared_with)
    )


# Who can use a bag besides its owner. See api/sharing.py.
bag_share = db.Table(
    'bag_share',
    db.Column('bag_id', db.ForeignKey('bag.id', ondelete='CASCADE'), primary_key=True),
    db.Column('user_id', db.ForeignKey('user.id', ondelete='CASCADE'), primary_key=True, index=True),
)


class VarietyPack(db.Model):
    """Several ciders bought as one box for one price. Each flavor is its own
    bag; whoever can use one of those can see and change the pack."""
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(nullable=False)
    price: Mapped[Optional[float]]

    bags: Mapped[list["Bag"]] = db.relationship(back_populates="pack", order_by="Bag.id", passive_deletes=True)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "price": self.price,
            # Cans or bottles in the whole pack, as bought.
            "quantity": sum(b.quantity or 0 for b in self.bags),
            "active": any(b.status not in ('finished', 'cancelled') for b in self.bags),
        }


class SharingLink(db.Model):
    """Two people sharing inventory, or an invitation to (not accepted yet)."""
    __table_args__ = (db.UniqueConstraint('inviter_id', 'invitee_id', name='uq_sharing_link_pair'),)

    id: Mapped[int] = mapped_column(primary_key=True)
    inviter_id: Mapped[int] = mapped_column(db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False, index=True)
    invitee_id: Mapped[int] = mapped_column(db.ForeignKey('user.id', ondelete='CASCADE'), nullable=False, index=True)
    accepted_at: Mapped[Optional[datetime]]
    # Whether each person's new bags are shared with the other from the start.
    inviter_default: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=db.false())
    invitee_default: Mapped[bool] = mapped_column(nullable=False, default=False, server_default=db.false())
    created_at: Mapped[datetime] = mapped_column(insert_default=func.now(), default=None, nullable=True)

    inviter: Mapped["User"] = db.relationship(foreign_keys=[inviter_id])
    invitee: Mapped["User"] = db.relationship(foreign_keys=[invitee_id])

    def other(self, user_id) -> "User":
        return self.invitee if self.inviter_id == user_id else self.inviter

    def shares_by_default(self, user_id) -> bool:
        return self.inviter_default if self.inviter_id == user_id else self.invitee_default

    def to_dict(self, viewer_id) -> dict:
        if self.accepted_at:
            status = "accepted"
        else:
            status = "sent" if self.inviter_id == viewer_id else "received"
        return {
            "id": self.id,
            "person": self.other(viewer_id).to_person(),
            "status": status,
            "share_by_default": self.shares_by_default(viewer_id),
        }


UNDO_RECENT_HOURS = 24


class Bag(db.Model):
    """Something in a user's inventory (or wished for), from wishlist through
    to finished: a bag of coffee, some cans or bottles of a cider, or a bottle
    of whiskey. Splitting a bag creates child bags (e.g. decaf portioned into
    jars for the freezer) whose weight comes out of the parent."""
    id: Mapped[int] = mapped_column(primary_key=True)
    beverage_id: Mapped[int] = mapped_column(
        db.ForeignKey('beverage.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )
    parent_bag_id: Mapped[Optional[int]] = mapped_column(
        db.ForeignKey('bag.id'),
        nullable=True,
        index=True
    )
    # Whose bag this is. Others only see it if it's in their bag_share.
    user_id: Mapped[Optional[int]] = mapped_column(
        db.ForeignKey('user.id'),
        nullable=True,
        index=True
    )
    status: Mapped[str] = mapped_column(nullable=False, default="wishlist", index=True)
    vendor: Mapped[Optional[str]]
    url: Mapped[Optional[str]]
    # List price. discount_pct, once set, is the discount actually received;
    # while it's unset, a wishlist bag shows any active vendor discount.
    price: Mapped[Optional[float]]
    discount_pct: Mapped[Optional[float]]
    weight_g: Mapped[Optional[float]]
    # Cider and whiskey: the size of one can or bottle.
    size_ml: Mapped[Optional[float]]
    # Whiskey: this bottle's strength, if it isn't the whiskey's usual one.
    abv: Mapped[Optional[float]]
    # Whiskey: which release this particular bottle is from.
    year: Mapped[Optional[int]]
    batch_number: Mapped[Optional[str]]
    # Cider: how many this entry was for, and how many haven't been drunk.
    quantity: Mapped[Optional[int]]
    quantity_left: Mapped[Optional[int]]
    # Cider: how many of those left are in the fridge. Read it through `cold`.
    quantity_cold: Mapped[Optional[int]]
    # Cider: the variety pack it came in, which has the price instead.
    pack_id: Mapped[Optional[int]] = mapped_column(
        db.ForeignKey('variety_pack.id', ondelete='SET NULL'),
        nullable=True,
        index=True
    )
    # Whiskey: roughly how full the bottle is, once open.
    fill_pct: Mapped[Optional[int]]
    roast_date: Mapped[Optional[date]]
    rest_days: Mapped[Optional[int]]
    notes: Mapped[Optional[str]]
    # Position in the owner's wishlist (lowest first); unset until they
    # arrange it by hand. Unranked bags are listed first, newest first.
    wishlist_rank: Mapped[Optional[int]]
    ordered_at: Mapped[Optional[date]]
    received_at: Mapped[Optional[date]]
    frozen_at: Mapped[Optional[date]]
    thawed_at: Mapped[Optional[date]]
    opened_at: Mapped[Optional[date]]
    finished_at: Mapped[Optional[date]]
    # Recent status changes, newest last, so a mis-tap can be undone:
    # [{"from": status, "to": status, "fields": {field: old value}}].
    undo_stack: Mapped[Optional[list]] = mapped_column(JSON_VARIANT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        insert_default=func.now(),
        default=None,
        nullable=True
    )

    beverage: Mapped["Beverage"] = db.relationship(back_populates="bags")
    pack: Mapped[Optional["VarietyPack"]] = db.relationship(back_populates="bags")
    owner: Mapped[Optional["User"]] = db.relationship()
    shared_with: Mapped[list["User"]] = db.relationship(secondary=bag_share, order_by="User.id")
    parent: Mapped[Optional["Bag"]] = db.relationship(
        back_populates="children",
        remote_side="Bag.id"
    )
    children: Mapped[list["Bag"]] = db.relationship(back_populates="parent")
    draws: Mapped[list["Draw"]] = db.relationship(
        back_populates="bag",
        cascade="all, delete-orphan",
        order_by="Draw.at"
    )

    @property
    def used_g(self) -> float:
        return sum(d.grams for d in self.draws)

    @property
    def split_g(self) -> float:
        return sum(c.weight_g or 0 for c in self.children)

    @property
    def remaining_g(self) -> Optional[float]:
        if self.weight_g is None:
            return None
        return max(self.weight_g - self.used_g - self.split_g, 0)

    @property
    def cold(self) -> int:
        """Cans or bottles in the fridge, ready to drink."""
        return min(self.quantity_cold or 0, self.quantity_left or 0) if self.status == 'stocked' else 0

    @property
    def ready_on(self) -> Optional[date]:
        if self.roast_date and self.rest_days is not None:
            return self.roast_date + timedelta(days=self.rest_days)
        return None

    def vendor_discount(self) -> Optional["VendorDiscount"]:
        """The active vendor discount that applies to this bag, if any."""
        with db.session.no_autoflush:
            return next(
                (d for d in active_vendor_discounts() if d.user_id == self.user_id and d.matches(self)),
                None
            )

    @property
    def effective_discount_pct(self) -> Optional[float]:
        if self.discount_pct is not None:
            return self.discount_pct
        if self.status == 'wishlist':
            discount = self.vendor_discount()
            return discount.percent if discount else None
        return None

    def lock_discount(self):
        """Records the vendor discount in effect when the bag is bought, so
        later turning the discount off doesn't change what was paid."""
        if self.discount_pct is None:
            discount = self.vendor_discount()
            if discount:
                self.discount_pct = discount.percent

    def undo_step(self) -> Optional[dict]:
        """The status change that undo would reverse, if it still applies."""
        step = (self.undo_stack or [None])[-1]
        if not (step and step.get('to') == self.status):
            return None
        # Recent changes get an Undo button right on the bag's card; older
        # ones stay undoable from its menu.
        recent = True
        if step.get('at'):
            try:
                recent = datetime.utcnow() - datetime.fromisoformat(step['at']) < timedelta(hours=UNDO_RECENT_HOURS)
            except ValueError:
                pass
        undo = {"from": step.get('from'), "to": step.get('to'), "recent": recent}
        if step.get('action'):
            undo["action"] = step['action']
        return undo

    def _rating_summary(self) -> dict:
        """The coffee's average score, over the viewer's own ratings or
        everyone's, per the viewer's rating_scope preference."""
        ratings = self.beverage.ratings
        scope = 'everyone'
        if has_request_context() and current_user.is_authenticated:
            scope = current_user.preference('rating_scope')
            if scope == 'mine':
                ratings = [r for r in ratings if r.user_id == current_user.id]
        return {
            "average_rating": sum(r.score for r in ratings) / len(ratings) if ratings else None,
            "rating_count": len(ratings),
            "rating_scope": scope,
        }

    def to_dict(self, include_beverage=True, include_draws=False) -> dict:
        discount = self.effective_discount_pct
        paid = None
        if self.price is not None:
            paid = round(self.price * (1 - (discount or 0) / 100), 2)
        data = {
            "id": self.id,
            "beverage_id": self.beverage_id,
            "beverage_type": self.beverage.type,
            "owner": self.owner.to_person() if self.owner else None,
            "is_mine": _viewer_is(self.user_id),
            "shared_with": [u.to_person() for u in self.shared_with],
            "parent_bag_id": self.parent_bag_id,
            "child_bag_ids": [c.id for c in self.children],
            "status": self.status,
            "vendor": self.vendor,
            "url": self.url,
            "price": self.price,
            "discount_pct": self.discount_pct,
            "effective_discount_pct": discount,
            "discount_is_auto": self.discount_pct is None and discount is not None,
            "effective_price": paid,
            "weight_g": self.weight_g,
            "size_ml": self.size_ml,
            "abv": self.abv,
            "year": self.year,
            "batch_number": self.batch_number,
            "quantity": self.quantity,
            "quantity_left": self.quantity_left,
            "quantity_cold": self.cold,
            "pack": self.pack.to_dict() if self.pack else None,
            "fill_pct": self.fill_pct,
            "used_g": self.used_g,
            "split_g": self.split_g,
            "remaining_g": self.remaining_g,
            "roast_date": _iso(self.roast_date),
            "rest_days": self.rest_days,
            "ready_on": _iso(self.ready_on),
            "notes": self.notes,
            "wishlist_rank": self.wishlist_rank,
            "ordered_at": _iso(self.ordered_at),
            "received_at": _iso(self.received_at),
            "frozen_at": _iso(self.frozen_at),
            "thawed_at": _iso(self.thawed_at),
            "opened_at": _iso(self.opened_at),
            "finished_at": _iso(self.finished_at),
            "created_at": _iso(self.created_at),
            "draw_count": len(self.draws),
            "last_draw_at": _iso(self.draws[-1].at) if self.draws else None,
            "undo": self.undo_step(),
        }
        if include_beverage:
            data["beverage"] = {
                "id": self.beverage.id,
                "type": self.beverage.type,
                "brand": self.beverage.brand,
                "name": self.beverage.name,
                "has_image": bool(self.beverage.image_size),
                "image_version": self.beverage.image_size,
                **self._rating_summary(),
                "details": self.beverage.type_details(),
            }
        if include_draws:
            data["draws"] = [d.to_dict() for d in self.draws]
        return data


class Draw(db.Model):
    """Coffee taken out of a bag, one dose at a time. Logged on its own with
    one tap, or created alongside a review."""
    id: Mapped[int] = mapped_column(primary_key=True)
    bag_id: Mapped[int] = mapped_column(
        db.ForeignKey('bag.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )
    user_id: Mapped[int] = mapped_column(db.ForeignKey('user.id'), nullable=False)
    grams: Mapped[float] = mapped_column(nullable=False)
    at: Mapped[datetime] = mapped_column(insert_default=func.now(), default=None, nullable=False)

    bag: Mapped["Bag"] = db.relationship(back_populates="draws")
    user: Mapped["User"] = db.relationship()
    # Whoever made the cup, anyone who tasted it can review it.
    ratings: Mapped[list["Rating"]] = db.relationship(back_populates="draw", order_by="Rating.id")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "bag_id": self.bag_id,
            "user_id": self.user_id,
            "user": self.user.display_name or self.user.email,
            "is_mine": _viewer_is(self.user_id),
            "grams": self.grams,
            "at": _iso(self.at),
            "reviewed_by_me": any(_viewer_is(r.user_id) for r in self.ratings),
            "reviewed_by": [r.user.to_person() for r in self.ratings],
        }


class VendorDiscount(db.Model):
    """A standing discount at a shop (e.g. 25% at Beanz until a credit runs
    out). Applies to bags whose vendor or product URL matches, while active."""
    id: Mapped[int] = mapped_column(primary_key=True)
    vendor: Mapped[str] = mapped_column(nullable=False)
    domain: Mapped[Optional[str]]
    # Discounts are per user: they apply to that user's bags only.
    user_id: Mapped[Optional[int]] = mapped_column(
        db.ForeignKey('user.id'),
        nullable=True,
        index=True
    )
    percent: Mapped[float] = mapped_column(nullable=False)
    active: Mapped[bool] = mapped_column(nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        insert_default=func.now(),
        default=None,
        nullable=True
    )

    def matches(self, bag) -> bool:
        if bag.vendor and bag.vendor.strip().lower() == self.vendor.strip().lower():
            return True
        if self.domain and bag.url:
            host = (urlsplit(bag.url).hostname or '').lower()
            domain = self.domain.strip().lower()
            return host == domain or host.endswith('.' + domain)
        return False

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "vendor": self.vendor,
            "domain": self.domain,
            "percent": self.percent,
            "active": self.active,
        }


def active_vendor_discounts() -> list[VendorDiscount]:
    """Active discounts, looked up once per request."""
    if has_app_context():
        if '_vendor_discounts' not in g:
            g._vendor_discounts = VendorDiscount.query.filter_by(active=True).order_by(VendorDiscount.id).all()
        return g._vendor_discounts
    return VendorDiscount.query.filter_by(active=True).order_by(VendorDiscount.id).all()


def clear_vendor_discount_cache():
    if has_app_context():
        g.pop('_vendor_discounts', None)


FEEDBACK_KINDS = ('bug', 'idea', 'other')
FEEDBACK_STATUSES = ('new', 'planned', 'done', 'wontfix')


class Feedback(db.Model):
    """A bug report or idea sent from the app's feedback form."""
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(db.ForeignKey('user.id'), nullable=False, index=True)
    kind: Mapped[str] = mapped_column(nullable=False, default='bug')
    message: Mapped[str] = mapped_column(db.Text, nullable=False)
    # What the app knew when it was sent: page, build, browser, screen size.
    context: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON_VARIANT, nullable=True)
    status: Mapped[str] = mapped_column(nullable=False, default='new', index=True)
    created_at: Mapped[datetime] = mapped_column(insert_default=func.now(), default=None, nullable=True)
    updated_at: Mapped[Optional[datetime]]

    user: Mapped["User"] = db.relationship()
    attachments: Mapped[list["FeedbackAttachment"]] = db.relationship(
        back_populates="feedback",
        cascade="all, delete-orphan",
        order_by="FeedbackAttachment.id"
    )

    def to_dict(self, include_sender=False) -> dict:
        data = {
            "id": self.id,
            "kind": self.kind,
            "message": self.message,
            "context": self.context or {},
            "status": self.status,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
            "attachment_ids": [a.id for a in self.attachments],
        }
        if include_sender:
            data["sender"] = self.user.display_name or self.user.email
        return data


class FeedbackAttachment(db.Model):
    """A screenshot attached to feedback, re-encoded on upload."""
    id: Mapped[int] = mapped_column(primary_key=True)
    feedback_id: Mapped[int] = mapped_column(
        db.ForeignKey('feedback.id', ondelete='CASCADE'),
        nullable=False,
        index=True
    )
    content_type: Mapped[str] = mapped_column(nullable=False)
    data = mapped_column(db.LargeBinary, nullable=False)

    feedback: Mapped["Feedback"] = db.relationship(back_populates="attachments")
