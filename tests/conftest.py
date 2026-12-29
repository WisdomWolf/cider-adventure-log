import os
import tempfile

import pytest
from flask.testing import FlaskClient

# api.app builds the app at import time, so point it at a throwaway SQLite
# database before it's imported.
_db_fd, _db_path = tempfile.mkstemp(suffix='.db')
os.environ['FLASK_DB_URI'] = f'sqlite:///{_db_path}'
os.environ['APP_ENV'] = 'development'
for _var in ('AUTHENTIK_ISSUER', 'AUTHENTIK_CLIENT_ID', 'AUTHENTIK_CLIENT_SECRET', 'AUTHENTIK_REDIRECT_URI'):
    os.environ.pop(_var, None)

from api.app import app as flask_app  # noqa: E402
from api.extensions import db  # noqa: E402
from api.models import CoffeeDetails, User  # noqa: E402


class _Client(FlaskClient):
    """The fixtures keep one app context open for the whole test, so
    Flask-Login's per-request user cache (g._login_user) would leak between
    requests from different clients. Drop it before each request."""

    def open(self, *args, **kwargs):
        from flask import g
        g.pop('_login_user', None)
        return super().open(*args, **kwargs)


flask_app.test_client_class = _Client


@pytest.fixture
def app():
    flask_app.config.update(TESTING=True)
    with flask_app.app_context():
        db.drop_all()
        db.create_all()
        user = User(email='tester@example.com', display_name='Tester')
        user.set_password('pw')
        db.session.add(user)
        db.session.commit()
        yield flask_app
        db.session.remove()


@pytest.fixture
def client(app):
    client = app.test_client()
    resp = client.post('/api/auth/login', json={'email': 'tester@example.com', 'password': 'pw'})
    assert resp.status_code == 200
    return client


@pytest.fixture
def other_client(app):
    """A second household member, signed in on their own client."""
    from api.extensions import db
    from api.models import User
    user = User(email='other@example.com', display_name='Other')
    user.set_password('pw')
    db.session.add(user)
    db.session.commit()
    other = app.test_client()
    assert other.post('/api/auth/login', json={'email': 'other@example.com', 'password': 'pw'}).status_code == 200
    return other


@pytest.fixture
def coffee(app):
    beverage = CoffeeDetails(brand='Methodical', name='Repose Decaf', origin='Colombia')
    db.session.add(beverage)
    db.session.commit()
    return beverage.id


def pytest_sessionfinish(session, exitstatus):
    os.close(_db_fd)
    os.unlink(_db_path)
