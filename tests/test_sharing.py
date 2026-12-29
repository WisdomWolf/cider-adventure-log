import pytest

from api.extensions import db
from api.models import CiderDetails, User


@pytest.fixture
def cider(app):
    beverage = CiderDetails(brand='Eden', name='Harvest')
    db.session.add(beverage)
    db.session.commit()
    return beverage.id


@pytest.fixture
def third_client(app):
    user = User(email='ben@example.com', display_name='Ben')
    user.set_password('pw')
    db.session.add(user)
    db.session.commit()
    c = app.test_client()
    assert c.post('/api/auth/login', json={'email': 'ben@example.com', 'password': 'pw'}).status_code == 200
    return c


def me(client):
    return client.get('/api/auth/me').get_json()['id']


def connect(a, b):
    link = a.post('/api/sharing', json={'user_id': me(b)}).get_json()
    assert b.post(f"/api/sharing/{link['id']}/accept").status_code == 200
    return link['id']


def add(client, beverage, **fields):
    resp = client.post('/api/bags', json={'beverage_id': beverage, **fields})
    assert resp.status_code == 201, resp.json
    return resp.json


def ids(client):
    return {b['id'] for b in client.get('/api/bags').get_json()}


def test_invite_and_accept(client, other_client, third_client):
    state = client.get('/api/sharing').get_json()
    assert state['links'] == [] and [p['name'] for p in state['people']] == ['Ben', 'Other']
    assert 'email' not in state['people'][0]

    link = client.post('/api/sharing', json={'user_id': me(other_client)}).get_json()
    assert (link['status'], link['person']['name'], link['share_by_default']) == ('sent', 'Other', False)
    assert client.post('/api/sharing', json={'user_id': me(other_client)}).status_code == 409
    assert other_client.get('/api/sharing').get_json()['links'][0]['status'] == 'received'
    # Only the invited person can accept, and outsiders can't touch it.
    assert client.post(f"/api/sharing/{link['id']}/accept").status_code == 404
    assert third_client.post(f"/api/sharing/{link['id']}/accept").status_code == 404
    assert third_client.delete(f"/api/sharing/{link['id']}").status_code == 404
    assert client.put(f"/api/sharing/{link['id']}", json={'share_by_default': True}).status_code == 404
    assert other_client.post(f"/api/sharing/{link['id']}/accept").get_json()['status'] == 'accepted'
    assert client.post('/api/sharing', json={'user_id': me(client)}).status_code == 400
    assert client.post('/api/sharing', json={'user_id': 999}).status_code == 400


def test_inviting_someone_who_invited_you_accepts(client, other_client):
    client.post('/api/sharing', json={'user_id': me(other_client)})
    link = other_client.post('/api/sharing', json={'user_id': me(client)}).get_json()
    assert link['status'] == 'accepted'
    assert len(client.get('/api/sharing').get_json()['links']) == 1


def test_sharing_is_per_item(client, other_client, third_client, cider):
    connect(client, other_client)
    connect(third_client, client)
    private = add(client, cider)
    shared = add(client, cider, quantity=4, status='stocked', shared_with=[me(other_client)])
    assert private['shared_with'] == [] and [p['name'] for p in shared['shared_with']] == ['Other']
    assert ids(client) == {private['id'], shared['id']}
    assert ids(other_client) == {shared['id']} and ids(third_client) == set()
    assert other_client.get('/api/bags/counts').get_json() == {'cider': 1}
    assert [b['id'] for b in other_client.get(f'/api/beverages/{cider}').get_json()['bags']] == [shared['id']]

    url = f"/api/bags/{shared['id']}"
    seen = other_client.post(f'{url}/drink').get_json()
    assert seen['quantity_left'] == 3 and seen['owner']['name'] == 'Tester'
    assert client.get(url).get_json()['quantity_left'] == 3
    assert other_client.put(url, json={'notes': 'nice'}).status_code == 200
    # Deleting and sharing stay with the owner.
    assert other_client.put(url, json={'shared_with': []}).status_code == 403
    assert other_client.delete(url).status_code == 403
    assert third_client.get(url).status_code == 404

    assert client.put(url, json={'shared_with': []}).get_json()['shared_with'] == []
    assert ids(other_client) == set()
    client.put(url, json={'shared_with': [me(other_client)]})
    assert client.delete(url).status_code == 200


def test_default_is_per_person(client, other_client, third_client, cider, coffee):
    link = connect(client, other_client)
    connect(client, third_client)
    assert client.put(f'/api/sharing/{link}', json={'share_by_default': True}).get_json()['share_by_default'] is True
    assert client.put(f'/api/sharing/{link}', json={'share_by_default': 'yes'}).status_code == 400
    # My default doesn't change theirs.
    assert other_client.get('/api/sharing').get_json()['links'][0]['share_by_default'] is False

    assert [p['name'] for p in add(client, cider)['shared_with']] == ['Other']
    assert add(client, cider, shared_with=[])['shared_with'] == []
    assert add(other_client, cider)['shared_with'] == []
    assert [p['name'] for p in add(client, coffee)['shared_with']] == ['Other']


def test_who_bags_can_be_shared_with(client, other_client, cider):
    other = me(other_client)
    def create(**body):
        return client.post('/api/bags', json=body).status_code
    client.post('/api/sharing', json={'user_id': other})
    assert create(beverage_id=cider, shared_with=[other]) == 400  # not accepted yet
    other_client.post('/api/sharing', json={'user_id': me(client)})
    assert create(beverage_id=cider, shared_with=['x']) == 400
    assert create(beverage_id=cider, shared_with=[999]) == 400
    assert ids(client) == set()


def test_stopping_returns_items_to_whoever_added_them(client, other_client, third_client, cider):
    link = connect(client, other_client)
    connect(client, third_client)
    mine = add(client, cider, shared_with=[me(other_client), me(third_client)])
    theirs = add(other_client, cider, shared_with=[me(client)])
    assert ids(client) == ids(other_client) == {mine['id'], theirs['id']}

    assert other_client.delete(f'/api/sharing/{link}').status_code == 200
    assert ids(client) == {mine['id']} and ids(other_client) == {theirs['id']}
    assert ids(third_client) == {mine['id']}


def test_shared_wishlist_has_one_order(client, other_client, cider, coffee):
    connect(client, other_client)
    them, us = me(other_client), me(client)
    bean = add(client, coffee)['id']
    client.put('/api/bags/wishlist-order', json={'bag_ids': [bean]})
    a = add(client, cider, shared_with=[them])['id']
    b = add(other_client, cider, shared_with=[us])['id']
    own = add(other_client, cider)['id']

    def order(c):
        bags = c.get('/api/bags?type=cider').get_json()
        return [x['id'] for x in sorted(bags, key=lambda x: x['wishlist_rank'])]

    other_client.put('/api/bags/wishlist-order', json={'bag_ids': [own, a, b]})
    assert order(client) == [a, b]
    resp = client.put('/api/bags/wishlist-order', json={'bag_ids': [b, a]})
    assert resp.get_json()['bag_ids'] == [b, a]  # leaves my coffee wishlist alone
    # My change reorders the shared ones and leaves their own bag on top.
    assert order(other_client) == [own, b, a]


def test_shared_coffee_bag(client, other_client, coffee):
    connect(client, other_client)
    bag = add(client, coffee, status='open', weight_g=340, shared_with=[me(other_client)])
    url = f"/api/bags/{bag['id']}"
    draw = other_client.post(f'{url}/draws', json={}).get_json()['draw']
    assert draw['user'] == 'Other' and draw['is_mine'] is True
    seen = client.get(url).get_json()
    assert seen['remaining_g'] == 324 and seen['is_mine'] and seen['draws'][0]['is_mine'] is False
    assert other_client.get(url).get_json()['is_mine'] is False
    # Either can review a cup from it.
    resp = other_client.post(f'/api/beverages/{coffee}/ratings', json={'score': 4, 'bag_id': bag['id']})
    assert resp.status_code == 201

    # Portions belong to the bag's owner and are shared like the bag.
    portion = other_client.post(f'{url}/split', json={'portions': [{'weight_g': 64}]}).get_json()['children'][0]
    assert portion['owner']['name'] == 'Tester'
    assert [p['name'] for p in portion['shared_with']] == ['Other']


def test_everyone_can_review_the_same_cup(client, other_client, coffee):
    connect(client, other_client)
    bag = add(client, coffee, status='open', weight_g=340, shared_with=[me(other_client)])
    url = f"/api/bags/{bag['id']}"
    draw = client.post(f'{url}/draws', json={}).get_json()['draw']
    review = {'score': 4, 'draw_id': draw['id']}
    reviews = f'/api/beverages/{coffee}/ratings'

    # The one who didn't make it can review it first, then so can the maker.
    assert other_client.post(reviews, json=review).status_code == 201
    seen = client.get(url).get_json()['draws'][0]
    assert seen['reviewed_by_me'] is False and [p['name'] for p in seen['reviewed_by']] == ['Other']
    assert client.post(reviews, json=review).status_code == 201
    # But each only once, and it's still one dose.
    assert client.post(reviews, json=review).status_code == 400
    assert other_client.post(reviews, json=review).status_code == 400
    seen = client.get(url).get_json()
    assert seen['draw_count'] == 1 and seen['remaining_g'] == 324
    assert len(seen['draws'][0]['reviewed_by']) == 2

    # Deleting the dose keeps both reviews.
    assert client.delete(f"/api/draws/{draw['id']}").status_code == 200
    assert [r['draw_id'] for r in client.get(f'/api/beverages/{coffee}').get_json()['ratings']] == [None, None]
