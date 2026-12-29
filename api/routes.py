import io
import json
from datetime import datetime

from flask import Blueprint, Response, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import IntegrityError

from .extensions import db
from .inventory import BadRequest, attach_review_draw
from .models import BEVERAGE_TYPES, Barcode, Beverage, Rating
from .safe_fetch import MAX_IMAGE_BYTES, FetchError, fetch_image

main_bp = Blueprint('main', __name__)


@main_bp.route('/api/health', methods=['GET'])
def health():
    """Liveness check: process is up. Deliberately does not touch the
    database, so DB latency or a brief outage never causes the kubelet to
    kill and restart this container. Readiness (/api/beverages) is what
    reflects whether the app can actually serve requests."""
    return jsonify({"status": "ok"}), 200


class InvalidCreatedAt(ValueError):
    pass


def _parse_created_at(data):
    """Parses an optional client-supplied `created_at` (a naive
    'YYYY-MM-DDTHH:MM' or ISO datetime string, no timezone) so reviews can be
    backdated. Returns None if the field wasn't supplied."""
    raw = data.get('created_at')
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        raise InvalidCreatedAt(f"Invalid created_at timestamp: {raw!r}")


def _type_field_types(model_class) -> dict:
    """Maps each column name local to a Beverage subclass's own table (i.e.
    excluding inherited base-table columns) to its Python type, so incoming
    form values can be coerced correctly."""
    mapper = sa_inspect(model_class)
    return {
        column.name: column.type.python_type
        for column in mapper.local_table.columns
        if column.name != 'id'
    }


def _parse_labels(raw):
    """A JSON list of short texts, tidied; None if empty or malformed."""
    try:
        labels = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(labels, list):
        return None
    labels = [label.strip() for label in labels if isinstance(label, str) and label.strip()]
    return list(dict.fromkeys(labels)) or None


def _extract_detail_kwargs(model_class, data) -> dict:
    kwargs = {}
    for field, python_type in _type_field_types(model_class).items():
        if field not in data:
            continue
        raw = data.get(field)
        if raw is None or raw == '':
            kwargs[field] = None
            continue
        if python_type is dict:  # a JSON column, holding a list of labels
            kwargs[field] = _parse_labels(raw)
            continue
        try:
            kwargs[field] = python_type(raw)
        except (TypeError, ValueError):
            kwargs[field] = raw
    return kwargs


@main_bp.route('/api/beverages/<int:beverage_id>', methods=['GET'])
def get_beverage_details(beverage_id):
    beverage = Beverage.query.get(beverage_id)
    if not beverage:
        return jsonify({"message": "Beverage not found"}), 404

    return jsonify(beverage.to_detail_dict())


def _image_mimetype(data: bytes) -> str:
    if data.startswith(b'\x89PNG'):
        return 'image/png'
    if data.startswith(b'GIF8'):
        return 'image/gif'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    return 'image/jpeg'


@main_bp.route('/api/beverages/<int:beverage_id>/image', methods=['GET'])
def get_beverage_image(beverage_id):
    """Raw image bytes, so list views (e.g. inventory cards) can use a plain
    <img src> instead of embedding base64 for every item."""
    beverage = db.session.get(Beverage, beverage_id)
    if not beverage or not beverage.image:
        return jsonify({"message": "No image"}), 404
    response = Response(beverage.image, mimetype=_image_mimetype(beverage.image))
    response.headers['Cache-Control'] = 'private, max-age=300'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return response


@main_bp.route('/api/beverages/<int:beverage_id>/image', methods=['PUT'])
@login_required
def set_beverage_image(beverage_id):
    """Replaces just the photo, from an uploaded file."""
    from PIL import Image
    beverage = db.session.get(Beverage, beverage_id)
    if not beverage:
        return jsonify({"message": "Beverage not found"}), 404
    file = request.files.get('image')
    data = file.read(MAX_IMAGE_BYTES + 1) if file else b''
    if not data:
        return jsonify({"message": "Choose a photo first."}), 400
    if len(data) > MAX_IMAGE_BYTES:
        return jsonify({"message": "That photo is too large."}), 400
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
    except Exception:
        return jsonify({"message": "That file isn't a photo we can read."}), 400
    beverage.image = data
    db.session.commit()
    return jsonify({"message": "Photo updated."})


@main_bp.route('/api/ratings/last-attributes', methods=['GET'])
@login_required
def last_rating_attributes():
    """Latest rating's attributes for a given beverage type, used to default
    fields (e.g. coffee grind size/brew method) to whatever was last used,
    regardless of which beverage it was for."""
    beverage_type = request.args.get('type')
    if not beverage_type:
        return jsonify({"message": "Missing required 'type' query param."}), 400

    rating = (
        Rating.query.join(Beverage, Rating.beverage_id == Beverage.id)
        .filter(Beverage.type == beverage_type)
        .order_by(Rating.created_at.desc(), Rating.id.desc())
        .first()
    )
    return jsonify(rating.attributes if rating and rating.attributes else {})


@main_bp.route('/api/beverages', methods=['GET'])
def get_beverages():
    query = Beverage.query
    beverage_type = request.args.get('type')
    if beverage_type:
        query = query.filter_by(type=beverage_type)

    beverages = query.all()
    return jsonify([b.to_summary_dict() for b in beverages])


@main_bp.route('/api/brands', methods=['GET'])
@login_required
def list_brands():
    rows = (
        db.session.query(Beverage.brand, Beverage.type, db.func.count(Beverage.id))
        .group_by(Beverage.brand, Beverage.type)
        .all()
    )
    brands = {}
    for brand, beverage_type, count in rows:
        entry = brands.setdefault(brand, {"name": brand, "count": 0, "types": []})
        entry["count"] += count
        entry["types"].append(beverage_type)
    return jsonify(sorted(brands.values(), key=lambda b: (b["name"] or "").lower()))


@main_bp.route('/api/brands/merge', methods=['POST'])
@login_required
def merge_brands():
    """Renames every beverage under the given brands to one brand name, e.g.
    "Black and White" and "Black & White Coffee Roasters" into
    "Black & White". Bags bought from a shop with one of those names move to
    the new name too."""
    from .models import Bag
    data = request.get_json(silent=True) or {}
    names = [n for n in (data.get('brands') or []) if isinstance(n, str)]
    into = (data.get('into') or '').strip()
    if not names:
        return jsonify({"message": "Pick at least one brand."}), 400
    if not into:
        return jsonify({"message": "The merged brand needs a name."}), 400
    beverages = Beverage.query.filter(Beverage.brand.in_(names)).all()
    for beverage in beverages:
        beverage.brand = into
    bags = Bag.query.filter(Bag.vendor.in_(names)).all()
    for bag in bags:
        bag.vendor = into
    db.session.commit()
    return jsonify({"into": into, "beverages": len(beverages), "bags": len(bags)})


@main_bp.route('/api/beverages', methods=['POST'])
@login_required
def add_beverage():
    data = request.form
    beverage_type = data.get('type')
    model_class = BEVERAGE_TYPES.get(beverage_type)
    if not model_class:
        return jsonify({"message": "Invalid or missing beverage type."}), 400

    image = None

    # Handle image upload
    if 'image' in request.files:
        image_file = request.files['image']
        if image_file:
            image = image_file.read()

    # Handle image URL
    if 'image_url' in data and data['image_url']:
        try:
            image = fetch_image(data['image_url'])
        except FetchError as e:
            return jsonify({"message": f"Failed to fetch image from URL: {e}"}), 400

    beverage = model_class(
        brand=data['brand'],
        name=data['name'],
        description=data.get('description'),
        image=image,
        **_extract_detail_kwargs(model_class, data),
    )

    db.session.add(beverage)

    if barcode := data.get('barcode'):
        new_barcode = Barcode(code=barcode, beverage=beverage)
        db.session.add(new_barcode)

    db.session.commit()
    return jsonify({"message": "Beverage added successfully!", "id": beverage.id}), 201


@main_bp.route('/api/beverages/<int:beverage_id>/ratings', methods=['POST'])
@login_required
def add_rating(beverage_id):
    beverage = Beverage.query.get(beverage_id)
    if not beverage:
        return jsonify({"message": "Beverage not found"}), 404

    data = request.json
    score = data.get('score')
    comment = data.get('comment', '')
    attributes = data.get('attributes') or None

    if not score or not (1 <= score <= 5):
        return jsonify({"message": "Invalid rating score. Must be between 1 and 5."}), 400

    try:
        created_at = _parse_created_at(data)
    except InvalidCreatedAt as e:
        return jsonify({"message": str(e)}), 400

    rating = Rating(
        score=score,
        comment=comment,
        beverage_id=beverage_id,
        user_id=current_user.id,
        attributes=attributes,
        consumption_location=data.get('consumption_location') or None,
        **({"created_at": created_at} if created_at else {}),
    )
    try:
        attach_review_draw(rating, beverage_id, data, created_at)
    except BadRequest as e:
        db.session.rollback()
        return jsonify({"message": str(e)}), 400
    db.session.add(rating)
    db.session.commit()

    return jsonify({"message": "Rating added successfully!"}), 201


@main_bp.route('/api/ratings/<int:rating_id>', methods=['PUT'])
@login_required
def update_rating(rating_id):
    rating = Rating.query.get_or_404(rating_id)
    data = request.json or {}
    score = data.get('score')

    if not score or not (1 <= score <= 5):
        return jsonify({"message": "Invalid rating score. Must be between 1 and 5."}), 400

    try:
        created_at = _parse_created_at(data)
    except InvalidCreatedAt as e:
        return jsonify({"message": str(e)}), 400

    rating.score = score
    rating.comment = data.get('comment', '')
    rating.attributes = data.get('attributes') or None
    if 'consumption_location' in data:
        rating.consumption_location = data.get('consumption_location') or None
    if created_at:
        rating.created_at = created_at

    # Re-pointing a review at a different bag/dose, or detaching it from
    # inventory. A dose created by the original review stays logged.
    if any(key in data for key in ('draw_id', 'bag_id')):
        current = rating.draw
        wanted_draw = data.get('draw_id')
        wanted_bag = data.get('bag_id')
        unchanged = (
            (wanted_draw and current and current.id == wanted_draw)
            or (not wanted_draw and wanted_bag and current and current.bag_id == wanted_bag)
        )
        if not unchanged:
            rating.draw = None
            try:
                attach_review_draw(rating, rating.beverage_id, data, created_at or rating.created_at)
            except BadRequest as e:
                db.session.rollback()
                return jsonify({"message": str(e)}), 400
    if rating.draw and data.get('draw_grams') not in (None, ''):
        try:
            rating.draw.grams = float(data['draw_grams'])
        except (TypeError, ValueError):
            return jsonify({"message": "Invalid draw_grams."}), 400
    db.session.commit()

    return jsonify({"message": "Rating updated successfully!"}), 200


@main_bp.route('/api/ratings/<int:rating_id>', methods=['DELETE'])
@login_required
def delete_rating(rating_id):
    rating = Rating.query.get_or_404(rating_id)
    db.session.delete(rating)
    db.session.commit()
    return jsonify({"message": "Rating deleted successfully!"}), 200


@main_bp.route('/api/beverages/<int:beverage_id>', methods=['DELETE'])
@login_required
def delete_beverage(beverage_id):
    beverage = Beverage.query.get(beverage_id)
    if beverage:
        db.session.delete(beverage)
        db.session.commit()
        return jsonify({"message": "Beverage deleted successfully!"}), 200
    return jsonify({"message": "Beverage not found"}), 404


@main_bp.route('/api/beverages/<int:beverage_id>/barcodes', methods=['POST'])
@login_required
def add_barcode(beverage_id):
    data = request.json
    beverage = Beverage.query.get_or_404(beverage_id)
    new_barcode = Barcode(code=data['code'], beverage=beverage)
    try:
        db.session.add(new_barcode)
        db.session.commit()
        return jsonify({"id": new_barcode.id, "code": new_barcode.code}), 201
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "This barcode already exists."}), 400


@main_bp.route('/api/barcodes/<int:barcode_id>', methods=['DELETE'])
@login_required
def delete_barcode(barcode_id):
    barcode = Barcode.query.get_or_404(barcode_id)
    db.session.delete(barcode)
    db.session.commit()
    return jsonify({"message": "Barcode deleted successfully!"}), 200


@main_bp.route('/api/scan', methods=['POST'])
@login_required
def scan_barcode():
    from pyzbar.pyzbar import decode
    from PIL import Image
    import io

    file = request.files['image']
    image = Image.open(io.BytesIO(file.read()))
    decoded_objects = decode(image)
    if decoded_objects:
        return jsonify({"barcode": decoded_objects[0].data.decode('utf-8')})
    return jsonify({"message": "No barcode detected"}), 400


@main_bp.route('/api/beverages/<int:beverage_id>', methods=['PUT'])
@login_required
def update_beverage(beverage_id):
    beverage = Beverage.query.get_or_404(beverage_id)
    data = request.form

    # Update basic beverage information
    beverage.brand = data['brand']
    beverage.name = data['name']
    beverage.description = data.get('description')

    for field, value in _extract_detail_kwargs(type(beverage), data).items():
        setattr(beverage, field, value)

    # Handle image update
    if 'image' in request.files:
        image_file = request.files['image']
        if image_file:
            beverage.image = image_file.read()
    elif 'image_url' in data and data['image_url']:
        try:
            beverage.image = fetch_image(data['image_url'])
        except FetchError as e:
            return jsonify({"message": f"Failed to fetch image from URL: {e}"}), 400

    # Handle barcode update if provided
    if barcode := data.get('barcode'):
        # Remove existing barcodes
        for existing_barcode in beverage.barcodes:
            db.session.delete(existing_barcode)
        # Add new barcode
        new_barcode = Barcode(code=barcode, beverage=beverage)
        db.session.add(new_barcode)

    try:
        db.session.commit()
        return jsonify({"message": "Beverage updated successfully!"}), 200
    except Exception as e:
        db.session.rollback()
        return jsonify({"message": "Failed to update beverage", "error": str(e)}), 400
