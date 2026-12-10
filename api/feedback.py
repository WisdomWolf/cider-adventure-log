"""Feedback from users: bug reports and ideas, with optional screenshots.

Anyone signed in can send feedback and see what they've sent. Admins (the
Authentik admin group) see everything and set its status.
"""
import io
import json
from datetime import datetime
from functools import wraps

from flask import Blueprint, Response, jsonify, request
from flask_login import current_user, login_required
from PIL import Image, ImageOps, UnidentifiedImageError

from .extensions import db
from .models import FEEDBACK_KINDS, FEEDBACK_STATUSES, Feedback, FeedbackAttachment

feedback_bp = Blueprint('feedback', __name__, url_prefix='/api/feedback')

MAX_MESSAGE_CHARS = 5000
MAX_ATTACHMENTS = 3
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_IMAGE_SIDE = 2000
MAX_IMAGE_PIXELS = 60_000_000
# Context keys the client may send, with their maximum lengths.
CONTEXT_FIELDS = {
    'page': 300, 'view': 100, 'build': 60, 'user_agent': 400,
    'viewport': 30, 'screen': 30, 'theme': 40, 'language': 20,
}


def _error(message, status=400):
    return jsonify({"message": message}), status


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not current_user.is_admin:
            return _error("Admins only.", 403)
        return view(*args, **kwargs)
    return wrapped


def _clean_context(raw):
    try:
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except ValueError:
        return {}
    if not isinstance(data, dict):
        return {}
    return {
        key: str(data[key])[:limit]
        for key, limit in CONTEXT_FIELDS.items()
        if data.get(key) not in (None, '')
    }


def _reencode(upload):
    """Decode an uploaded image and save a fresh copy: bounded in size, with
    the photo's EXIF data (including any location) dropped."""
    raw = upload.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ValueError(f"{upload.filename or 'An image'} is too large.")
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            if probe.width * probe.height > MAX_IMAGE_PIXELS:
                raise ValueError(f"{upload.filename or 'An image'} is too large.")
            probe.verify()
        image = Image.open(io.BytesIO(raw))
        image = ImageOps.exif_transpose(image)
        image.thumbnail((MAX_IMAGE_SIDE, MAX_IMAGE_SIDE))
        if image.mode not in ('RGB', 'RGBA'):
            image = image.convert('RGBA' if 'transparency' in image.info or image.mode in ('LA', 'PA') else 'RGB')
        out = io.BytesIO()
        image.save(out, format='WEBP', quality=85, method=4)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise ValueError(f"{upload.filename or 'That file'} isn't an image we can read.") from e
    return out.getvalue()


@feedback_bp.route('', methods=['POST'])
@login_required
def create_feedback():
    """Multipart form: kind, message, context (JSON) and up to three
    `screenshots` files."""
    if request.content_length and request.content_length > MAX_UPLOAD_BYTES * MAX_ATTACHMENTS + 1024 * 1024:
        return _error("Those screenshots are too large.", 413)
    form = request.form if request.form else (request.get_json(silent=True) or {})
    kind = form.get('kind') or 'bug'
    if kind not in FEEDBACK_KINDS:
        return _error(f"Invalid kind: {kind!r}")
    message = (form.get('message') or '').strip()
    if not message:
        return _error("Please describe the problem or idea.")
    if len(message) > MAX_MESSAGE_CHARS:
        return _error(f"Please keep it under {MAX_MESSAGE_CHARS} characters.")

    uploads = [f for f in request.files.getlist('screenshots') if f and f.filename]
    if len(uploads) > MAX_ATTACHMENTS:
        return _error(f"Attach at most {MAX_ATTACHMENTS} screenshots.")
    try:
        images = [_reencode(f) for f in uploads]
    except ValueError as e:
        return _error(str(e))

    feedback = Feedback(
        user_id=current_user.id,
        kind=kind,
        message=message,
        context=_clean_context(form.get('context')),
        status='new',
    )
    feedback.attachments = [FeedbackAttachment(content_type='image/webp', data=data) for data in images]
    db.session.add(feedback)
    db.session.commit()
    return jsonify(feedback.to_dict()), 201


@feedback_bp.route('/mine', methods=['GET'])
@login_required
def my_feedback():
    items = (
        Feedback.query.filter_by(user_id=current_user.id)
        .order_by(Feedback.created_at.desc(), Feedback.id.desc())
        .all()
    )
    return jsonify([f.to_dict() for f in items])


@feedback_bp.route('', methods=['GET'])
@admin_required
def list_feedback():
    query = Feedback.query
    if status := request.args.get('status'):
        query = query.filter(Feedback.status.in_(status.split(',')))
    items = query.order_by(Feedback.created_at.desc(), Feedback.id.desc()).all()
    return jsonify([f.to_dict(include_sender=True) for f in items])


@feedback_bp.route('/summary', methods=['GET'])
@admin_required
def feedback_summary():
    return jsonify({"new": Feedback.query.filter_by(status='new').count()})


@feedback_bp.route('/<int:feedback_id>', methods=['PUT'])
@admin_required
def update_feedback(feedback_id):
    feedback = db.session.get(Feedback, feedback_id)
    if not feedback:
        return _error("Feedback not found", 404)
    status = (request.get_json(silent=True) or {}).get('status')
    if status not in FEEDBACK_STATUSES:
        return _error(f"Invalid status: {status!r}")
    feedback.status = status
    feedback.updated_at = datetime.now()
    db.session.commit()
    return jsonify(feedback.to_dict(include_sender=True))


@feedback_bp.route('/attachments/<int:attachment_id>', methods=['GET'])
@login_required
def get_attachment(attachment_id):
    attachment = db.session.get(FeedbackAttachment, attachment_id)
    if not attachment or not (current_user.is_admin or attachment.feedback.user_id == current_user.id):
        return _error("Not found", 404)
    response = Response(attachment.data, mimetype=attachment.content_type)
    response.headers['Cache-Control'] = 'private, max-age=3600'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return response
