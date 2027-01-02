"""Inventory. Every entry is a "bag", whatever it holds.

Coffee bags move wishlist → ordered → resting → frozen → open → finished.
Cider entries (some number of cans or bottles, drunk one at a time) and
whiskey bottles (with a rough fill level) are "stocked" when they arrive; see
BAG_TRANSITIONS.

For coffee, draws record coffee taken out of a bag (one dose at a
time) so remaining grams can be tracked without writing a review."""
from datetime import date, datetime

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from .extensions import db
from .models import BAG_TRANSITIONS, Bag, Beverage, CiderDetails, Draw, VarietyPack, VendorDiscount, active_vendor_discounts, bag_share, clear_vendor_discount_cache, viewer_can_access
from .sharing import default_share_users, sharing_partners

inventory_bp = Blueprint('inventory', __name__, url_prefix='/api')

DEFAULT_DOSE_G = 16.0

# Fields the client may set directly when creating or editing a bag.
_TEXT_FIELDS = ('vendor', 'url', 'notes', 'batch_number')
_FLOAT_FIELDS = ('price', 'discount_pct', 'weight_g', 'size_ml', 'abv')
_INT_FIELDS = ('rest_days', 'year')
# Lifecycle dates (day only, like roast_date; the names predate that).
_LIFECYCLE_FIELDS = (
    'ordered_at', 'received_at', 'frozen_at', 'thawed_at', 'opened_at', 'finished_at',
)
_DATE_FIELDS = ('roast_date',) + _LIFECYCLE_FIELDS


class BadRequest(ValueError):
    pass


def _error(message, status=400):
    return jsonify({"message": message}), status


def parse_datetime(raw, field='at'):
    """Accepts a naive 'YYYY-MM-DDTHH:MM' (what <input type=datetime-local>
    sends) or any ISO datetime. Times are stored naive in the browser's local
    time, matching how review timestamps are handled."""
    if raw in (None, ''):
        return None
    try:
        return datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        raise BadRequest(f"Invalid {field}: {raw!r}")


def parse_date(raw, field):
    if raw in (None, ''):
        return None
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        raise BadRequest(f"Invalid {field}: {raw!r}")


def _day(value):
    return value.date() if isinstance(value, datetime) else value


def _number(raw, field, cast):
    if raw in (None, ''):
        return None
    try:
        value = cast(raw)
    except (TypeError, ValueError):
        raise BadRequest(f"Invalid {field}: {raw!r}")
    if value < 0:
        raise BadRequest(f"{field} cannot be negative.")
    return value


def _apply_bag_fields(bag, data):
    for field in _TEXT_FIELDS:
        if field in data:
            value = data[field]
            setattr(bag, field, value.strip() if isinstance(value, str) and value.strip() else None)
    for field in _FLOAT_FIELDS:
        if field in data:
            setattr(bag, field, _number(data[field], field, float))
    if bag.discount_pct is not None and bag.discount_pct > 100:
        raise BadRequest("discount_pct can't be more than 100.")
    if bag.abv is not None and bag.abv > 100:
        raise BadRequest("That's stronger than pure alcohol (200 proof).")
    for field in _INT_FIELDS:
        if field in data:
            setattr(bag, field, _number(data[field], field, int))
    for field in _DATE_FIELDS:
        if field in data:
            setattr(bag, field, parse_date(data[field], field))
    if bag.beverage.type == 'cider':
        _apply_quantity(bag, data)
        _apply_pack(bag, data)
    if bag.beverage.type == 'whiskey' and 'fill_pct' in data:
        fill = _number(data['fill_pct'], 'fill_pct', int)
        if fill is not None and not 1 <= fill <= 100:
            raise BadRequest("fill_pct must be between 1 and 100.")
        bag.fill_pct = fill


def _pack_fields(pack, data):
    if 'name' in data:
        name = data['name'].strip() if isinstance(data['name'], str) else ''
        if not name:
            raise BadRequest("A variety pack needs a name.")
        pack.name = name
    if 'price' in data:
        pack.price = _number(data['price'], 'price', float)


def _apply_pack(bag, data):
    """Puts a cider in a variety pack: an existing one (`pack_id`, or null for
    none), or a new one (`new_pack`: its name and price)."""
    if new_pack := data.get('new_pack'):
        if not isinstance(new_pack, dict):
            raise BadRequest("new_pack must have a name.")
        pack = VarietyPack()
        _pack_fields(pack, {'name': None, **new_pack})
        bag.pack = pack
    elif 'pack_id' in data:
        pack = _get_pack(data['pack_id']) if data['pack_id'] is not None else None
        if data['pack_id'] is not None and not pack:
            raise BadRequest("That variety pack doesn't exist any more.")
        bag.pack = pack
    if bag.pack and type(data.get('pack_exclusive')) is bool:
        _set_exclusive(bag.beverage, bag.pack.name, data['pack_exclusive'])


def _set_exclusive(cider, pack_name, exclusive, old_name=None):
    """Records on the cider itself whether it's only sold in this pack."""
    names = [n for n in cider.sold_in or [] if n not in (pack_name, old_name)]
    cider.sold_in = names + [pack_name] * exclusive or None


def _get_pack(pack_id):
    pack = db.session.get(VarietyPack, pack_id) if type(pack_id) is int else None
    return pack if pack and any(can_access_bag(b) for b in pack.bags) else None


def _delete_empty_packs():
    """For when a pack's last cider was deleted or moved (caller commits)."""
    db.session.flush()
    VarietyPack.query.filter(~VarietyPack.bags.any()).delete(synchronize_session=False)


def _apply_quantity(bag, data):
    """Sets how many cans or bottles a cider entry is for, and has left."""
    before = (bag.quantity, bag.quantity_left)
    if 'quantity' in data or bag.quantity is None:
        quantity = _number(data.get('quantity'), 'quantity', int)
        quantity = 1 if quantity is None else quantity
        if quantity < 1:
            raise BadRequest("quantity must be at least 1.")
        if bag.quantity_left is None or bag.status != 'stocked' and bag.status != 'finished':
            bag.quantity_left = quantity
        else:
            # Correcting how many were bought changes how many are left too.
            bag.quantity_left = max(bag.quantity_left + quantity - bag.quantity, 0)
        bag.quantity = quantity
    if data.get('quantity_left') not in (None, ''):
        bag.quantity_left = _number(data['quantity_left'], 'quantity_left', int)
    if bag.quantity_left > bag.quantity:
        raise BadRequest("There can't be more left than you bought.")
    if bag.status == 'stocked' and bag.quantity_left < 1:
        raise BadRequest("At least one has to be left; mark it finished instead.")
    if before[0] is not None and before != (bag.quantity, bag.quantity_left):
        # Undoing an earlier drink would bring back the old count.
        bag.undo_stack = None
        if bag.quantity_cold:
            bag.quantity_cold = min(bag.quantity_cold, bag.quantity_left)


def _stamp_transition(bag, to, at):
    """Records when a bag reached a status. Arriving in the house for the
    first time (resting, frozen or open straight from wishlist/ordered) also
    stamps received_at, as does stocked; leaving the freezer stamps thawed_at."""
    at = _day(at)
    from_status = bag.status
    if from_status == 'stocked':
        bag.quantity_cold = None
    if from_status == 'wishlist' and to != 'cancelled':
        bag.lock_discount()
    if to == 'ordered':
        bag.ordered_at = at
    if to in ('resting', 'frozen', 'open', 'stocked') and from_status in ('wishlist', 'ordered'):
        bag.received_at = bag.received_at or at
    if from_status == 'frozen' and to in ('resting', 'open'):
        bag.thawed_at = at
    if to == 'frozen':
        bag.frozen_at = at
    if to == 'open':
        bag.opened_at = bag.opened_at or at
        if bag.beverage.type == 'whiskey':
            bag.fill_pct = bag.fill_pct or 100
    if to == 'finished':
        bag.finished_at = at
    if from_status == 'finished' and to in ('open', 'stocked'):
        bag.finished_at = None
        if to == 'stocked':
            bag.quantity_left = max(bag.quantity_left or 0, 1)
    bag.status = to


# Fields a status change can touch, and so what undo puts back.
_UNDO_FIELDS = _LIFECYCLE_FIELDS + ('discount_pct', 'quantity_left', 'quantity_cold', 'fill_pct')
_UNDO_DEPTH = 10


def _undo_value(value):
    return value.isoformat() if isinstance(value, date) else value


def _transition_with_undo(bag, to, at, action=None, **counts):
    """Changes status and remembers what it changed so undo can reverse it.
    `counts` are new values for a cider entry's counts, whose status may stay
    the same; `action` says what that was, to name it when undoing."""
    before = {f: getattr(bag, f) for f in _UNDO_FIELDS}
    from_status = bag.status
    for field, value in counts.items():
        setattr(bag, field, value)
    if to != from_status:
        _stamp_transition(bag, to, at)
    changed = {f: _undo_value(v) for f, v in before.items() if getattr(bag, f) != v}
    stack = list(bag.undo_stack or [])
    stack.append({
        "from": from_status, "to": to, "action": action, "fields": changed,
        "at": datetime.utcnow().isoformat(timespec='seconds'),
    })
    bag.undo_stack = stack[-_UNDO_DEPTH:]


# Bags are visible to their owner and whoever they're shared with. Every bag
# lookup goes through these helpers.

def accessible_bags():
    """Query of the bags the signed-in user has or that are shared with them."""
    shared = db.select(bag_share.c.bag_id).where(bag_share.c.user_id == current_user.id)
    return Bag.query.filter(db.or_(Bag.user_id == current_user.id, Bag.id.in_(shared)))


def can_access_bag(bag):
    return bag is not None and viewer_can_access(bag)


def _set_shared_with(bag, user_ids):
    """Shares a bag with exactly these people (the owner's connections)."""
    if not isinstance(user_ids, list) or any(type(i) is not int for i in user_ids):
        raise BadRequest("shared_with must be a list of user ids.")
    partners = sharing_partners()
    if any(i not in partners for i in user_ids):
        raise BadRequest("You can only share with people you're connected to in Settings.")
    bag.shared_with = [partners[i].other(current_user.id) for i in dict.fromkeys(user_ids)]


def _get_bag(bag_id):
    bag = db.session.get(Bag, bag_id)
    return bag if can_access_bag(bag) else None


def _get_draw(draw_id):
    draw = db.session.get(Draw, draw_id)
    return draw if draw and can_access_bag(draw.bag) else None


@inventory_bp.route('/bags', methods=['GET'])
@login_required
def list_bags():
    query = accessible_bags()
    if statuses := request.args.get('status'):
        query = query.filter(Bag.status.in_(statuses.split(',')))
    if beverage_id := request.args.get('beverage_id', type=int):
        query = query.filter(Bag.beverage_id == beverage_id)
    if beverage_type := request.args.get('type'):
        query = query.join(Bag.beverage).filter(Beverage.type == beverage_type)
    bags = query.order_by(Bag.created_at.desc(), Bag.id.desc()).all()
    return jsonify([b.to_dict() for b in bags])


@inventory_bp.route('/bags/counts', methods=['GET'])
@login_required
def count_bags():
    """How many inventory entries the user has per beverage type, including
    finished ones, e.g. {"coffee": 12, "cider": 3}."""
    rows = (
        accessible_bags()
        .join(Bag.beverage)
        .with_entities(Beverage.type, db.func.count(Bag.id))
        .group_by(Beverage.type)
    )
    return jsonify(dict(tuple(row) for row in rows))


@inventory_bp.route('/bags/<int:bag_id>', methods=['GET'])
@login_required
def get_bag(bag_id):
    bag = _get_bag(bag_id)
    if not bag:
        return _error("Bag not found", 404)
    return jsonify(bag.to_dict(include_draws=True))


@inventory_bp.route('/bags', methods=['POST'])
@login_required
def create_bag():
    data = request.get_json(silent=True) or {}
    beverage = db.session.get(Beverage, data.get('beverage_id') or 0)
    if not beverage:
        return _error("A valid beverage_id is required.")
    if beverage.type not in BAG_TRANSITIONS:
        return _error("Inventory tracking isn't available for this type of beverage.")

    try:
        bag = _new_bag(beverage, data)
    except BadRequest as e:
        db.session.rollback()
        return _error(str(e))
    db.session.commit()
    return jsonify(bag.to_dict()), 201


def _new_bag(beverage, data):
    """Adds a bag to the session (caller commits)."""
    status = data.get('status') or 'wishlist'
    if status not in BAG_TRANSITIONS[beverage.type]:
        raise BadRequest(f"Invalid status: {status!r}")

    active_vendor_discounts()  # load before the new bag joins the session
    bag = Bag(beverage=beverage, user_id=current_user.id)
    with db.session.no_autoflush:
        _apply_bag_fields(bag, data)
        if 'shared_with' in data:
            _set_shared_with(bag, data['shared_with'])
        else:
            bag.shared_with = default_share_users()
    at = parse_datetime(data.get('at')) or datetime.now()
    # Walk the new bag into its starting status so the usual timestamps get set
    # (e.g. adding a bag straight to "open" stamps received_at and opened_at),
    # without overwriting any timestamps the client supplied explicitly.
    bag.status = 'wishlist'
    if status != 'wishlist':
        explicit = {f: getattr(bag, f) for f in _LIFECYCLE_FIELDS}
        _stamp_transition(bag, status, at)
        for field, value in explicit.items():
            if value is not None:
                setattr(bag, field, value)
    db.session.add(bag)
    return bag


@inventory_bp.route('/bags/<int:bag_id>', methods=['PUT'])
@login_required
def update_bag(bag_id):
    bag = _get_bag(bag_id)
    if not bag:
        return _error("Bag not found", 404)
    data = request.get_json(silent=True) or {}
    if 'shared_with' in data and bag.user_id != current_user.id:
        return _error("Only the person who added this can change who it's shared with.", 403)
    try:
        _apply_bag_fields(bag, data)
        if 'shared_with' in data:
            _set_shared_with(bag, data['shared_with'])
    except BadRequest as e:
        db.session.rollback()
        return _error(str(e))
    _delete_empty_packs()
    db.session.commit()
    return jsonify(bag.to_dict())


@inventory_bp.route('/bags/wishlist-order', methods=['PUT'])
@login_required
def order_wishlist():
    """Saves the wishlist's order: `bag_ids`, highest priority first. Bags that
    have since left the wishlist are skipped, and ranked wishlist bags of the
    same type missing from the list (e.g. from a stale page) keep their order
    after the rest.

    A shared bag has one rank for everyone, so the order of shared bags is
    joint. The ranks already in use are dealt out again rather than starting
    from 0, so they stay about where they were among other people's own bags."""
    data = request.get_json(silent=True) or {}
    bag_ids = data.get('bag_ids')
    if not isinstance(bag_ids, list) or any(type(i) is not int for i in bag_ids):
        return _error("bag_ids must be a list of bag ids.")
    if len(set(bag_ids)) != len(bag_ids):
        return _error("bag_ids can't contain duplicates.")
    owned = {b.id: b for b in accessible_bags().filter(Bag.id.in_(bag_ids))}
    if len(owned) != len(bag_ids):
        return _error("Bag not found", 404)

    ordered = [owned[i] for i in bag_ids if owned[i].status == 'wishlist']
    types = {b.beverage.type for b in owned.values()}
    ordered += (
        accessible_bags()
        .join(Bag.beverage)
        .filter(Beverage.type.in_(types), Bag.status == 'wishlist', Bag.wishlist_rank.isnot(None), Bag.id.notin_(bag_ids))
        .order_by(Bag.wishlist_rank, Bag.created_at.desc(), Bag.id.desc())
        .all()
    )
    ranks = sorted({b.wishlist_rank for b in ordered if b.wishlist_rank is not None})
    start = ranks[0] if ranks else len(ordered)
    ranks = [*range(start - (len(ordered) - len(ranks)), start), *ranks]
    for rank, bag in zip(ranks, ordered):
        bag.wishlist_rank = rank
    db.session.commit()
    return jsonify({"bag_ids": [b.id for b in ordered]})


@inventory_bp.route('/bags/<int:bag_id>', methods=['DELETE'])
@login_required
def delete_bag(bag_id):
    bag = _get_bag(bag_id)
    if not bag:
        return _error("Bag not found", 404)
    if bag.user_id != current_user.id:
        return _error("Only the person who added this can delete it.", 403)
    if bag.children:
        return _error("Delete this bag's split portions first.", 409)
    db.session.delete(bag)
    _delete_empty_packs()
    db.session.commit()
    return jsonify({"message": "Bag deleted."})


@inventory_bp.route('/bags/<int:bag_id>/transition', methods=['POST'])
@login_required
def transition_bag(bag_id):
    bag = _get_bag(bag_id)
    if not bag:
        return _error("Bag not found", 404)
    data = request.get_json(silent=True) or {}
    to = data.get('to')
    if to not in BAG_TRANSITIONS[bag.beverage.type].get(bag.status, set()):
        return _error(f"Can't move a bag from {bag.status!r} to {to!r}.")
    try:
        at = parse_datetime(data.get('at')) or datetime.now()
    except BadRequest as e:
        return _error(str(e))
    _transition_with_undo(bag, to, at)
    db.session.commit()
    return jsonify(bag.to_dict())


def _lock_stocked_cider(bag):
    """For changing a cider entry's counts. Two people may tap at once, so
    this takes the current counts, locked."""
    db.session.refresh(bag, with_for_update=True)
    if bag.beverage.type != 'cider':
        raise BadRequest("Only cider is counted by the can or bottle.")
    if bag.status != 'stocked' or not bag.quantity_left:
        raise BadRequest("You don't have any of these in stock.")


@inventory_bp.route('/bags/<int:bag_id>/drink', methods=['POST'])
@login_required
def drink_one(bag_id):
    """Takes one can or bottle off a cider entry; the last one finishes it.
    `cold` says whether it came out of the fridge; if left out, it did if any
    are in there."""
    bag = _get_bag(bag_id)
    if not bag:
        return _error("Bag not found", 404)
    try:
        _lock_stocked_cider(bag)
        data = request.get_json(silent=True) or {}
        at = parse_datetime(data.get('at')) or datetime.now()
        cold = data.get('cold')
        if cold is None:
            cold = bag.cold > 0
        if cold and not bag.cold:
            raise BadRequest("None of these are in the fridge any more.")
        if not cold and bag.cold == bag.quantity_left:
            raise BadRequest("The ones left are all in the fridge now.")
    except BadRequest as e:
        db.session.rollback()
        return _error(str(e))
    _transition_with_undo(
        bag, 'finished' if bag.quantity_left == 1 else 'stocked', at, action='drink',
        quantity_left=bag.quantity_left - 1, quantity_cold=bag.cold - (1 if cold else 0),
    )
    db.session.commit()
    return jsonify(bag.to_dict())


@inventory_bp.route('/bags/<int:bag_id>/fridge', methods=['POST'])
@login_required
def move_to_fridge(bag_id):
    """Puts `count` of a cider entry's cans or bottles in the fridge, or takes
    them out if it's negative."""
    bag = _get_bag(bag_id)
    if not bag:
        return _error("Bag not found", 404)
    try:
        _lock_stocked_cider(bag)
        count = (request.get_json(silent=True) or {}).get('count')
        if type(count) is not int or not count:
            raise BadRequest("count must be a whole number other than 0.")
        cold = bag.cold + count
        if cold < 0:
            raise BadRequest("There aren't that many in the fridge.")
        if cold > bag.quantity_left:
            raise BadRequest("There aren't that many left outside the fridge.")
    except BadRequest as e:
        db.session.rollback()
        return _error(str(e))
    _transition_with_undo(
        bag, 'stocked', datetime.now(), action='chill' if count > 0 else 'unchill', quantity_cold=cold,
    )
    db.session.commit()
    return jsonify(bag.to_dict())


@inventory_bp.route('/bags/<int:bag_id>/undo', methods=['POST'])
@login_required
def undo_transition(bag_id):
    """Reverses the bag's last status change: its old status comes back along
    with the dates (and locked-in discount) that change had set."""
    bag = _get_bag(bag_id)
    if not bag:
        return _error("Bag not found", 404)
    if not bag.undo_step():
        return _error("There's nothing to undo on this bag.", 409)
    stack = list(bag.undo_stack)
    step = stack.pop()
    for field, value in (step.get('fields') or {}).items():
        if field in _LIFECYCLE_FIELDS:
            value = parse_date(value, field)
        if field in _UNDO_FIELDS:
            setattr(bag, field, value)
    bag.status = step['from']
    bag.undo_stack = stack or None
    db.session.commit()
    return jsonify(bag.to_dict())


@inventory_bp.route('/bags/<int:bag_id>/split', methods=['POST'])
@login_required
def split_bag(bag_id):
    """Splits portions off a bag, e.g. three 64g jars of decaf for the
    freezer. Each portion becomes a child bag; its weight comes out of the
    parent's remaining grams."""
    bag = _get_bag(bag_id)
    if not bag:
        return _error("Bag not found", 404)
    if bag.beverage.type != 'coffee' or bag.status not in ('resting', 'frozen', 'open'):
        return _error("Only coffee bags you have on hand can be split.")

    data = request.get_json(silent=True) or {}
    portions = data.get('portions') or []
    if not portions:
        return _error("At least one portion is required.")

    try:
        weights = []
        for portion in portions:
            weight = _number(portion.get('weight_g'), 'weight_g', float)
            if not weight:
                raise BadRequest("Each portion needs a weight greater than 0.")
            status = portion.get('status') or 'frozen'
            if status not in ('resting', 'frozen', 'open'):
                raise BadRequest(f"Invalid portion status: {status!r}")
            weights.append((weight, status))
        at = parse_datetime(data.get('at')) or datetime.now()
    except BadRequest as e:
        return _error(str(e))

    total = sum(w for w, _ in weights)
    if bag.remaining_g is not None and total > bag.remaining_g + 0.01:
        return _error(
            f"Portions total {total:g}g but only {bag.remaining_g:g}g remain in this bag."
        )

    children = []
    for weight, status in weights:
        child = Bag(
            beverage_id=bag.beverage_id,
            parent=bag,
            user_id=bag.user_id,
            shared_with=list(bag.shared_with),
            status=status,
            vendor=bag.vendor,
            url=bag.url,
            weight_g=weight,
            roast_date=bag.roast_date,
            rest_days=bag.rest_days,
            ordered_at=bag.ordered_at,
            received_at=bag.received_at,
            opened_at=bag.opened_at,
        )
        if status == 'frozen':
            child.frozen_at = _day(at)
        elif status == 'open':
            child.opened_at = child.opened_at or _day(at)
        db.session.add(child)
        children.append(child)

    db.session.commit()
    return jsonify({
        "bag": bag.to_dict(),
        "children": [c.to_dict() for c in children],
    }), 201


@inventory_bp.route('/bags/<int:bag_id>/draws', methods=['POST'])
@login_required
def add_draw(bag_id):
    bag = _get_bag(bag_id)
    if not bag:
        return _error("Bag not found", 404)
    data = request.get_json(silent=True) or {}
    try:
        draw = create_draw(bag, data.get('grams'), parse_datetime(data.get('at')))
    except BadRequest as e:
        return _error(str(e))
    db.session.commit()
    return jsonify({"draw": draw.to_dict(), "bag": bag.to_dict()}), 201


@inventory_bp.route('/draws/<int:draw_id>', methods=['PUT'])
@login_required
def update_draw(draw_id):
    draw = _get_draw(draw_id)
    if not draw:
        return _error("Draw not found", 404)
    data = request.get_json(silent=True) or {}
    try:
        if 'grams' in data:
            grams = _number(data['grams'], 'grams', float)
            if not grams:
                raise BadRequest("grams must be greater than 0.")
            draw.grams = grams
        if data.get('at'):
            draw.at = parse_datetime(data['at'])
    except BadRequest as e:
        return _error(str(e))
    db.session.commit()
    return jsonify({"draw": draw.to_dict(), "bag": draw.bag.to_dict()})


@inventory_bp.route('/draws/<int:draw_id>', methods=['DELETE'])
@login_required
def delete_draw(draw_id):
    draw = _get_draw(draw_id)
    if not draw:
        return _error("Draw not found", 404)
    bag = draw.bag
    for rating in list(draw.ratings):
        rating.draw = None
    db.session.delete(draw)
    db.session.commit()
    return jsonify({"bag": bag.to_dict()})


def create_draw(bag, grams=None, at=None):
    """Adds a draw to the session (caller commits)."""
    if bag.beverage.type != 'coffee':
        raise BadRequest("Doses are only tracked for coffee.")
    if bag.status not in ('resting', 'frozen', 'open'):
        raise BadRequest("You can only draw from a bag you have on hand.")
    grams = _number(grams, 'grams', float) if grams not in (None, '') else DEFAULT_DOSE_G
    if not grams:
        raise BadRequest("grams must be greater than 0.")
    draw = Draw(bag=bag, user_id=current_user.id, grams=grams)
    if at:
        draw.at = at
    else:
        draw.at = datetime.now()
    db.session.add(draw)
    return draw


def attach_review_draw(rating, beverage_id, data, at):
    """Links a review to the cup it's about. Accepts either an existing
    `draw_id` (a dose already logged with the -16g button) or a `bag_id`, in
    which case a new draw of `draw_grams` (default 16) is created. Neither
    means the cup didn't come out of inventory (cafe, sample)."""
    if draw_id := data.get('draw_id'):
        draw = _get_draw(draw_id)
        if not draw or draw.bag.beverage_id != beverage_id:
            raise BadRequest("That dose doesn't belong to this coffee.")
        if any(r.user_id == rating.user_id and r is not rating for r in draw.ratings):
            raise BadRequest("You've already reviewed that dose.")
        rating.draw = draw
    elif bag_id := data.get('bag_id'):
        bag = _get_bag(bag_id)
        if not bag or bag.beverage_id != beverage_id:
            raise BadRequest("That bag doesn't hold this coffee.")
        rating.draw = create_draw(bag, data.get('draw_grams'), at)


# Variety packs: ciders bought together for one price.

def _save_pack(pack, data):
    """Applies a pack's name, price and ciders. `bag_ids` replaces which of
    the ciders the user can see are in it; any they can't see stay.
    `exclusive_beverage_ids` are those of its ciders not sold any other way."""
    old_name = pack.name
    try:
        with db.session.no_autoflush:
            _pack_fields(pack, data)
            if 'bag_ids' in data:
                bag_ids = data['bag_ids']
                if not isinstance(bag_ids, list) or not bag_ids or any(type(i) is not int for i in bag_ids):
                    raise BadRequest("Pick at least one cider for the pack.")
                bags = accessible_bags().filter(Bag.id.in_(bag_ids)).all()
                if len(bags) != len(set(bag_ids)):
                    raise BadRequest("One of those ciders isn't in your inventory any more.")
                if any(b.beverage.type != 'cider' for b in bags):
                    raise BadRequest("Only ciders can be in a variety pack.")
                pack.bags = [b for b in pack.bags if not can_access_bag(b)] + bags
            exclusive = data.get('exclusive_beverage_ids')
            if exclusive is not None and not isinstance(exclusive, list):
                raise BadRequest("exclusive_beverage_ids must be a list.")
            for cider in {b.beverage for b in pack.bags}:
                if exclusive is not None and any(b.beverage is cider and can_access_bag(b) for b in pack.bags):
                    _set_exclusive(cider, pack.name, cider.id in exclusive, old_name)
                elif old_name in (cider.sold_in or []):
                    _set_exclusive(cider, pack.name, True, old_name)  # renamed
    except BadRequest as e:
        db.session.rollback()
        return _error(str(e))
    db.session.add(pack)
    _delete_empty_packs()
    db.session.commit()
    return jsonify(pack.to_dict())


@inventory_bp.route('/packs', methods=['GET'])
@login_required
def list_packs():
    """The user's variety packs, newest first."""
    ids = accessible_bags().filter(Bag.pack_id.isnot(None)).with_entities(Bag.pack_id)
    packs = VarietyPack.query.filter(VarietyPack.id.in_(ids)).order_by(VarietyPack.id.desc()).all()
    return jsonify([p.to_dict() for p in packs])


@inventory_bp.route('/packs', methods=['POST'])
@login_required
def create_pack():
    """Groups ciders already in the inventory (`bag_ids`), or adds a pack with
    all its `flavors` at once."""
    data = request.get_json(silent=True) or {}
    if 'flavors' not in data:
        return _save_pack(VarietyPack(), {'name': None, 'bag_ids': None, **data})
    try:
        pack = _add_pack(data)
    except BadRequest as e:
        db.session.rollback()
        return _error(str(e))
    db.session.commit()
    return jsonify(pack.to_dict()), 201


def _add_pack(data):
    """Each of `flavors` is a cider's beverage_id, or the name of one by
    `brand` (added if it's new), with its quantity and whether it's exclusive."""
    pack = VarietyPack()
    _pack_fields(pack, {'name': data.get('name'), 'price': data.get('price')})
    flavors = data['flavors']
    if not isinstance(flavors, list) or not flavors or any(not isinstance(f, dict) for f in flavors):
        raise BadRequest("Add at least one flavor.")
    brand = data['brand'].strip() if isinstance(data.get('brand'), str) else ''
    shared = {k: data[k] for k in ('status', 'size_ml', 'url', 'at') if k in data}
    seen = set()
    for flavor in flavors:
        if flavor.get('beverage_id'):
            cider = db.session.get(CiderDetails, flavor['beverage_id'])
            if not cider:
                raise BadRequest("One of those ciders doesn't exist any more.")
        else:
            name = flavor['name'].strip() if isinstance(flavor.get('name'), str) else ''
            if not name:
                raise BadRequest("Every flavor needs a name.")
            if not brand:
                raise BadRequest("Which cidery makes this pack?")
            cider = CiderDetails.query.filter(
                db.func.lower(CiderDetails.brand) == brand.lower(), db.func.lower(CiderDetails.name) == name.lower(),
            ).first()
            if not cider:
                cider = CiderDetails(brand=brand, name=name)
                db.session.add(cider)
                db.session.flush()
        if cider.id in seen:
            raise BadRequest(f"{cider.name} is listed twice.")
        seen.add(cider.id)
        bag = _new_bag(cider, {**shared, 'quantity': flavor.get('quantity')})
        bag.pack = pack
        if type(flavor.get('exclusive')) is bool:
            _set_exclusive(cider, pack.name, flavor['exclusive'])
    return pack


def _wishlisted(pack):
    return [b for b in pack.bags if b.status == 'wishlist' and can_access_bag(b)]


@inventory_bp.route('/packs/<int:pack_id>/purchase', methods=['POST'])
@login_required
def purchase_pack(pack_id):
    """Moves all of a pack's ciders from the wishlist into stock."""
    pack = _get_pack(pack_id)
    if not pack:
        return _error("Variety pack not found", 404)
    try:
        at = parse_datetime((request.get_json(silent=True) or {}).get('at')) or datetime.now()
    except BadRequest as e:
        return _error(str(e))
    bags = _wishlisted(pack)
    if not bags:
        return _error("That pack isn't on your wishlist any more.", 409)
    for bag in bags:
        _transition_with_undo(bag, 'stocked', at)
    db.session.commit()
    return jsonify([b.to_dict() for b in bags])


@inventory_bp.route('/packs/<int:pack_id>/wishlist', methods=['DELETE'])
@login_required
def delete_wishlisted_pack(pack_id):
    """Takes a pack off the wishlist, deleting its ciders' entries there."""
    pack = _get_pack(pack_id)
    if not pack:
        return _error("Variety pack not found", 404)
    bags = _wishlisted(pack)
    if any(b.user_id != current_user.id for b in bags):
        return _error("Only the person who added these can delete them.", 403)
    for bag in bags:
        db.session.delete(bag)
    _delete_empty_packs()
    db.session.commit()
    return jsonify({"message": "Variety pack deleted."})


@inventory_bp.route('/packs/<int:pack_id>', methods=['PUT'])
@login_required
def update_pack(pack_id):
    pack = _get_pack(pack_id)
    if not pack:
        return _error("Variety pack not found", 404)
    return _save_pack(pack, request.get_json(silent=True) or {})


@inventory_bp.route('/packs/<int:pack_id>', methods=['DELETE'])
@login_required
def delete_pack(pack_id):
    """Ungroups the pack; its ciders stay in the inventory, and keep any note
    that they're only sold in it."""
    pack = _get_pack(pack_id)
    if not pack:
        return _error("Variety pack not found", 404)
    for bag in list(pack.bags):
        bag.pack = None
    db.session.flush()
    db.session.delete(pack)
    db.session.commit()
    return jsonify({"message": "Variety pack removed."})


# Standing vendor discounts, per user like the inventory.

def _get_discount(discount_id):
    discount = db.session.get(VendorDiscount, discount_id)
    return discount if discount and discount.user_id == current_user.id else None


def _discount_fields(discount, data):
    if 'vendor' in data:
        vendor = (data.get('vendor') or '').strip()
        if not vendor:
            raise BadRequest("vendor is required.")
        discount.vendor = vendor
    if 'domain' in data:
        domain = (data.get('domain') or '').strip().lower()
        domain = domain.removeprefix('https://').removeprefix('http://').removeprefix('www.').split('/')[0]
        discount.domain = domain or None
    if 'percent' in data:
        percent = _number(data.get('percent'), 'percent', float)
        if percent is None or not 0 < percent <= 100:
            raise BadRequest("percent must be between 0 and 100.")
        discount.percent = percent
    if 'active' in data:
        discount.active = bool(data['active'])


@inventory_bp.route('/vendor-discounts', methods=['GET'])
@login_required
def list_vendor_discounts():
    discounts = VendorDiscount.query.filter_by(user_id=current_user.id).order_by(VendorDiscount.id).all()
    return jsonify([d.to_dict() for d in discounts])


@inventory_bp.route('/vendor-discounts', methods=['POST'])
@login_required
def create_vendor_discount():
    data = request.get_json(silent=True) or {}
    discount = VendorDiscount(active=True, user_id=current_user.id)
    try:
        _discount_fields(discount, {'vendor': None, 'percent': None, **data})
    except BadRequest as e:
        return _error(str(e))
    db.session.add(discount)
    db.session.commit()
    clear_vendor_discount_cache()
    return jsonify(discount.to_dict()), 201


@inventory_bp.route('/vendor-discounts/<int:discount_id>', methods=['PUT'])
@login_required
def update_vendor_discount(discount_id):
    discount = _get_discount(discount_id)
    if not discount:
        return _error("Discount not found", 404)
    try:
        _discount_fields(discount, request.get_json(silent=True) or {})
    except BadRequest as e:
        return _error(str(e))
    db.session.commit()
    clear_vendor_discount_cache()
    return jsonify(discount.to_dict())


@inventory_bp.route('/vendor-discounts/<int:discount_id>', methods=['DELETE'])
@login_required
def delete_vendor_discount(discount_id):
    discount = _get_discount(discount_id)
    if not discount:
        return _error("Discount not found", 404)
    db.session.delete(discount)
    db.session.commit()
    clear_vendor_discount_cache()
    return jsonify({"message": "Discount deleted."})
