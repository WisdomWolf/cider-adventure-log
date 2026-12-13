import io
import json

import pytest
from PIL import Image

from api.extensions import db
from api.models import User


def _png(width=40, height=30, exif_gps=False):
    image = Image.new('RGB', (width, height), (200, 120, 40))
    buf = io.BytesIO()
    if exif_gps:
        exif = Image.Exif()
        exif[0x8825] = {2: (40.0, 44.0, 0.0)}  # GPSInfo
        image.save(buf, format='JPEG', exif=exif)
    else:
        image.save(buf, format='PNG')
    buf.seek(0)
    return buf


def _send(client, message='The thaw button did nothing', files=(), **fields):
    data = {'kind': 'bug', 'message': message,
            'context': json.dumps({'page': '/?type=coffee', 'build': '2026-12-10', 'secret': 'x'}), **fields}
    data['screenshots'] = [(f, f'shot{i}.png') for i, f in enumerate(files)]
    return client.post('/api/feedback', data=data, content_type='multipart/form-data')


@pytest.fixture
def admin_client(app):
    user = User(email='admin@example.com', display_name='Admin', is_admin=True)
    user.set_password('pw')
    db.session.add(user)
    db.session.commit()
    c = app.test_client()
    assert c.post('/api/auth/login', json={'email': 'admin@example.com', 'password': 'pw'}).status_code == 200
    return c


def test_send_and_list_my_feedback(client):
    resp = _send(client, files=[_png()])
    assert resp.status_code == 201, resp.get_json()
    item = resp.get_json()
    assert item['status'] == 'new' and item['kind'] == 'bug'
    assert item['context'] == {'page': '/?type=coffee', 'build': '2026-12-10'}  # unknown keys dropped
    assert len(item['attachment_ids']) == 1

    mine = client.get('/api/feedback/mine').get_json()
    assert [m['id'] for m in mine] == [item['id']]
    shot = client.get(f"/api/feedback/attachments/{item['attachment_ids'][0]}")
    assert shot.status_code == 200 and shot.mimetype == 'image/webp'


def test_screenshots_are_reencoded_without_exif(client):
    item = _send(client, files=[_png(exif_gps=True)]).get_json()
    data = client.get(f"/api/feedback/attachments/{item['attachment_ids'][0]}").data
    image = Image.open(io.BytesIO(data))
    assert image.format == 'WEBP'
    assert not image.getexif()


def test_feedback_validation(client):
    assert _send(client, message='  ').status_code == 400
    assert _send(client, kind='rant').status_code == 400
    assert _send(client, files=[_png() for _ in range(4)]).status_code == 400
    not_image = io.BytesIO(b'<html>nope</html>')
    assert _send(client, files=[not_image]).status_code == 400


def test_non_admins_cannot_triage_or_see_others(client, admin_client, other_feedback):
    assert client.get('/api/feedback').status_code == 403
    assert client.get('/api/feedback/summary').status_code == 403
    assert client.put(f"/api/feedback/{other_feedback['id']}", json={'status': 'done'}).status_code == 403
    assert client.get('/api/feedback/mine').get_json() == []
    assert client.get(f"/api/feedback/attachments/{other_feedback['attachment_ids'][0]}").status_code == 404


def test_admin_inbox(admin_client, other_feedback):
    assert admin_client.get('/api/auth/me').get_json()['is_admin'] is True
    assert admin_client.get('/api/feedback/summary').get_json() == {'new': 1}
    items = admin_client.get('/api/feedback').get_json()
    assert items[0]['sender'] == 'Other'
    assert admin_client.get(f"/api/feedback/attachments/{other_feedback['attachment_ids'][0]}").status_code == 200

    resp = admin_client.put(f"/api/feedback/{other_feedback['id']}", json={'status': 'planned'})
    assert resp.status_code == 200 and resp.get_json()['status'] == 'planned'
    assert admin_client.get('/api/feedback/summary').get_json() == {'new': 0}
    assert admin_client.get('/api/feedback?status=new').get_json() == []
    assert admin_client.put(f"/api/feedback/{other_feedback['id']}", json={'status': 'meh'}).status_code == 400


@pytest.fixture
def other_feedback(app):
    user = User(email='other@example.com', display_name='Other')
    user.set_password('pw')
    db.session.add(user)
    db.session.commit()
    c = app.test_client()
    assert c.post('/api/auth/login', json={'email': 'other@example.com', 'password': 'pw'}).status_code == 200
    resp = _send(c, files=[_png()])
    assert resp.status_code == 201
    return resp.get_json()


def test_admin_follows_authentik_group(app):
    from api.auth import _resolve_sso_user
    user = User(email='sso@example.com', display_name='SSO')
    db.session.add(user)
    db.session.commit()
    with app.test_request_context():
        assert _resolve_sso_user({'sub': 's1', 'email': 'sso@example.com', 'groups': ['caskandcup-admins']}).is_admin
        assert not _resolve_sso_user({'sub': 's1', 'email': 'sso@example.com', 'groups': ['homelab-users']}).is_admin


def test_logout_forgets_stored_sso_claims(admin_client):
    # A stale SSO session would make the next SSO login reuse old group claims.
    with admin_client.session_transaction() as sess:
        sess['userinfo'] = {'groups': ['old']}
        sess['id_token'] = {'groups': ['old']}
    assert admin_client.post('/api/auth/logout').status_code == 204
    with admin_client.session_transaction() as sess:
        assert 'userinfo' not in sess and 'id_token' not in sess


def test_login_cookie_outlives_the_browser_session(app):
    # A browser-session cookie is dropped whenever a phone kills the home-screen
    # app, forcing a fresh SSO login; the session cookie must carry an expiry.
    c = app.test_client()
    resp = c.post('/api/auth/login', json={'email': 'tester@example.com', 'password': 'pw'})
    assert resp.status_code == 200
    cookie = next(h for h in resp.headers.getlist('Set-Cookie') if h.startswith('session='))
    assert 'Expires=' in cookie and 'HttpOnly' in cookie
