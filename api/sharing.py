"""Sharing inventory between people.

Two people connect once (one invites, the other accepts). After that, each
picks per bag who it's shared with; a per-person default covers new bags.
Anyone a bag is shared with can use and edit it, but only its owner can delete
it or change who it's shared with."""
from datetime import datetime

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from .extensions import db
from .models import Bag, SharingLink, User, bag_share

sharing_bp = Blueprint('sharing', __name__, url_prefix='/api/sharing')


def _error(message, status=400):
    return jsonify({"message": message}), status


def _my_links():
    return SharingLink.query.filter(
        db.or_(SharingLink.inviter_id == current_user.id, SharingLink.invitee_id == current_user.id)
    )


def _get_link(link_id):
    return _my_links().filter(SharingLink.id == link_id).first()


def sharing_partners():
    """People the signed-in user is connected to: {user_id: link}."""
    return {
        link.other(current_user.id).id: link
        for link in _my_links().filter(SharingLink.accepted_at.isnot(None))
    }


def default_share_users():
    """Who the signed-in user's new bags are shared with."""
    return [link.other(current_user.id) for link in sharing_partners().values() if link.shares_by_default(current_user.id)]


@sharing_bp.route('', methods=['GET'])
@login_required
def list_sharing():
    links = _my_links().order_by(SharingLink.id).all()
    connected = {current_user.id} | {link.other(current_user.id).id for link in links}
    people = User.query.filter(User.is_active, User.id.notin_(connected)).all()
    return jsonify({
        "links": [link.to_dict(current_user.id) for link in links],
        # Who could still be invited.
        "people": sorted((p.to_person() for p in people), key=lambda p: p["name"].lower()),
    })


@sharing_bp.route('', methods=['POST'])
@login_required
def invite():
    user_id = (request.get_json(silent=True) or {}).get('user_id')
    user = db.session.get(User, user_id) if type(user_id) is int else None
    if not user or not user.is_active or user.id == current_user.id:
        return _error("Pick someone to share with.")
    link = next((l for l in _my_links() if l.other(current_user.id).id == user.id), None)
    if link and link.accepted_at is None and link.invitee_id == current_user.id:
        link.accepted_at = datetime.utcnow()  # they had already invited me
    elif link:
        return _error("You've already invited them." if link.accepted_at is None else "You're already sharing.", 409)
    else:
        link = SharingLink(inviter=db.session.get(User, current_user.id), invitee=user)
        db.session.add(link)
    db.session.commit()
    return jsonify(link.to_dict(current_user.id)), 201


@sharing_bp.route('/<int:link_id>/accept', methods=['POST'])
@login_required
def accept(link_id):
    link = _get_link(link_id)
    if not link or link.invitee_id != current_user.id:
        return _error("Invitation not found", 404)
    link.accepted_at = link.accepted_at or datetime.utcnow()
    db.session.commit()
    return jsonify(link.to_dict(current_user.id))


@sharing_bp.route('/<int:link_id>', methods=['PUT'])
@login_required
def update_link(link_id):
    """Sets whether my new items are shared with this person by default."""
    link = _get_link(link_id)
    if not link or not link.accepted_at:
        return _error("You aren't sharing with them.", 404)
    value = (request.get_json(silent=True) or {}).get('share_by_default')
    if not isinstance(value, bool):
        return _error("share_by_default must be true or false.")
    if link.inviter_id == current_user.id:
        link.inviter_default = value
    else:
        link.invitee_default = value
    db.session.commit()
    return jsonify(link.to_dict(current_user.id))


@sharing_bp.route('/<int:link_id>', methods=['DELETE'])
@login_required
def remove_link(link_id):
    """Stops sharing, or cancels or declines an invitation. Every bag stays
    with its owner and disappears from the other person's inventory."""
    link = _get_link(link_id)
    if not link:
        return _error("You aren't sharing with them.", 404)
    for owner_id, other_id in ((link.inviter_id, link.invitee_id), (link.invitee_id, link.inviter_id)):
        owned = db.select(Bag.id).where(Bag.user_id == owner_id)
        db.session.execute(
            bag_share.delete().where(bag_share.c.user_id == other_id, bag_share.c.bag_id.in_(owned))
        )
    db.session.delete(link)
    db.session.commit()
    return jsonify({"message": "Sharing stopped."})
