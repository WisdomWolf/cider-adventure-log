import flask
from flask import Blueprint, current_app, jsonify, redirect, request
from flask_login import current_user, login_required, login_user, logout_user
from flask_pyoidc import OIDCAuthentication
from flask_pyoidc.provider_configuration import ClientMetadata, ProviderConfiguration
from flask_pyoidc.user_session import UserSession

from .extensions import db, login_manager
from .models import USER_PREFERENCES, User

auth_bp = Blueprint('auth', __name__, url_prefix='/api/auth')


def _serialize_user(user):
    return {
        "id": user.id,
        "email": user.email,
        "display_name": user.display_name,
        "is_admin": bool(user.is_admin),
        "preferences": {key: user.preference(key) for key in USER_PREFERENCES},
    }


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


@login_manager.unauthorized_handler
def unauthorized():
    return jsonify({"message": "Authentication required."}), 401


@auth_bp.route('/login', methods=['POST'])
def login():
    data = request.get_json(silent=True) or {}
    email = (data.get('email') or '').strip().lower()
    password = data.get('password') or ''

    user = User.query.filter_by(email=email).first() if email else None
    if not user:
        return jsonify({"message": "Invalid email or password."}), 401
    if not user.password_hash:
        return jsonify({"message": "This account uses SSO login only."}), 401
    if not user.check_password(password):
        return jsonify({"message": "Invalid email or password."}), 401

    login_user(user)
    return jsonify(_serialize_user(user))


@auth_bp.route('/logout', methods=['POST'])
@login_required
def logout():
    logout_user()
    # Also drop the stored SSO session (tokens and claims). Otherwise the next
    # "Log in with SSO" reuses the old claims instead of asking Authentik
    # again, so group changes (e.g. the admin group) never take effect.
    flask.session.clear()
    return '', 204


@auth_bp.route('/me', methods=['GET'])
@login_required
def me():
    return jsonify(_serialize_user(current_user))


@auth_bp.route('/preferences', methods=['PUT'])
@login_required
def update_preferences():
    data = request.get_json(silent=True) or {}
    prefs = dict(current_user.preferences or {})
    for key, value in data.items():
        spec = USER_PREFERENCES.get(key)
        if spec is None:
            return jsonify({"message": f"Unknown preference: {key!r}"}), 400
        if value not in spec['choices']:
            return jsonify({"message": f"Invalid value for {key}: {value!r}"}), 400
        prefs[key] = value
    current_user.preferences = prefs  # reassign so the JSON change is saved
    db.session.commit()
    return jsonify(_serialize_user(current_user))


@auth_bp.route('/config', methods=['GET'])
def auth_config():
    return jsonify({"sso_enabled": current_app.config.get('SSO_ENABLED', False)})


@auth_bp.route('/users', methods=['GET'])
@login_required
def list_users():
    users = User.query.order_by(User.display_name, User.email).all()
    return jsonify([_serialize_user(u) for u in users])


def _resolve_sso_user(claims):
    """Look up a local User for the given OIDC claims, auto-provisioning
    only if the user belongs to AUTHENTIK_AUTO_PROVISION_GROUP. Returns
    None if no account exists and auto-provisioning doesn't apply."""
    sub = claims.get('sub')
    email = (claims.get('email') or '').strip().lower()

    user = User.query.filter_by(authentik_sub=sub).first() if sub else None
    if user is None and email:
        user = User.query.filter_by(email=email).first()

    if user is None:
        auto_group = current_app.config.get('AUTHENTIK_AUTO_PROVISION_GROUP')
        groups = claims.get('groups') or []
        if not email or not auto_group or auto_group not in groups:
            return None
        user = User(email=email, display_name=claims.get('name') or email, authentik_sub=sub)
        db.session.add(user)

    if sub and not user.authentik_sub:
        user.authentik_sub = sub

    # Admin rights follow the Authentik group, re-checked at every SSO login.
    admin_group = current_app.config.get('AUTHENTIK_ADMIN_GROUP')
    user.is_admin = bool(admin_group and admin_group in (claims.get('groups') or []))

    db.session.commit()
    return user


def init_oidc(app):
    """Register Authentik SSO routes. Only called when SSO_ENABLED is true."""
    provider_config = ProviderConfiguration(
        issuer=app.config['AUTHENTIK_ISSUER'],
        client_metadata=ClientMetadata(
            client_id=app.config['AUTHENTIK_CLIENT_ID'],
            client_secret=app.config['AUTHENTIK_CLIENT_SECRET'],
        ),
        auth_request_params={'scope': ['openid', 'email', 'profile', 'groups']},
    )
    oidc_auth = OIDCAuthentication({'default': provider_config}, app)

    @app.route('/api/auth/sso/login')
    @oidc_auth.oidc_auth('default')
    def sso_login():
        session = UserSession(flask.session)
        claims = dict(session.userinfo or session.id_token or {})
        user = _resolve_sso_user(claims)
        if user is None:
            return redirect('/?error=no_account')
        login_user(user)
        return redirect('/')

    @app.route('/api/auth/sso/logout')
    @oidc_auth.oidc_logout
    def sso_logout():
        logout_user()
        return redirect('/')

    return oidc_auth
