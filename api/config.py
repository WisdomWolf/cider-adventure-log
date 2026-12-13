import os
from datetime import timedelta


def _bool_env(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {'1', 'true', 'yes', 'on'}


class BaseConfig:
    SECRET_KEY = os.environ.get('SECRET_KEY')
    SQLALCHEMY_DATABASE_URI = os.environ.get('FLASK_DB_URI', 'sqlite:///products.db')
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    DEBUG = _bool_env('FLASK_DEBUG')
    SESSION_COOKIE_SECURE = False

    # Server-side sessions (Flask-Session); the cookie only holds the session ID.
    SESSION_TYPE = 'sqlalchemy'
    SESSION_SQLALCHEMY_TABLE = 'sessions'
    # Stay signed in for a while rather than until the browser closes: a
    # home-screen app on a phone "closes" whenever it's swiped away, which
    # meant signing in through Authentik again almost every time. The expiry
    # slides forward on each visit, so only SESSION_LIFETIME_DAYS of not
    # opening the app at all signs you out.
    SESSION_PERMANENT = True
    PERMANENT_SESSION_LIFETIME = timedelta(days=int(os.environ.get('SESSION_LIFETIME_DAYS', '90')))
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = 'Lax'

    AUTHENTIK_ISSUER = os.environ.get('AUTHENTIK_ISSUER')
    AUTHENTIK_CLIENT_ID = os.environ.get('AUTHENTIK_CLIENT_ID')
    AUTHENTIK_CLIENT_SECRET = os.environ.get('AUTHENTIK_CLIENT_SECRET')
    AUTHENTIK_AUTO_PROVISION_GROUP = os.environ.get('AUTHENTIK_AUTO_PROVISION_GROUP')
    # Members of this Authentik group are app admins (e.g. the feedback inbox).
    AUTHENTIK_ADMIN_GROUP = os.environ.get('AUTHENTIK_ADMIN_GROUP', 'caskandcup-admins')
    OIDC_REDIRECT_URI = os.environ.get('AUTHENTIK_REDIRECT_URI')

    SSO_ENABLED = bool(
        AUTHENTIK_ISSUER and AUTHENTIK_CLIENT_ID and AUTHENTIK_CLIENT_SECRET and OIDC_REDIRECT_URI
    )


class DevelopmentConfig(BaseConfig):
    ENV_NAME = 'development'
    SECRET_KEY = BaseConfig.SECRET_KEY or 'dev-secret-key-change-me'


class ProductionConfig(BaseConfig):
    ENV_NAME = 'production'
    SESSION_COOKIE_SECURE = True


CONFIG_BY_NAME = {
    'development': DevelopmentConfig,
    'production': ProductionConfig,
}


def get_config():
    """Select the config class for APP_ENV, failing fast on missing prod requirements."""
    app_env = os.environ.get('APP_ENV', 'development')
    config_class = CONFIG_BY_NAME.get(app_env, DevelopmentConfig)

    if app_env == 'production':
        missing = [name for name in ('SECRET_KEY', 'FLASK_DB_URI') if not os.environ.get(name)]
        if missing:
            raise RuntimeError(
                f"Missing required environment variable(s) for production: {', '.join(missing)}"
            )

    return config_class
