import pytest

from api.extensions import db
from api.models import CiderDetails, VarietyPack
from test_sharing import add, connect, me


@pytest.fixture
def flavors(app):
    ciders = [CiderDetails(brand='Angry Orchard', name=n) for n in ('Crisp', 'Peach', 'Berry')]
    db.session.add_all(ciders)
    db.session.commit()
    return [c.id for c in ciders]


def get(client, bag):
    return client.get(f"/api/bags/{bag['id']}").get_json()


def test_group_existing_flavors(client, flavors, coffee):
    bags = [add(client, f, quantity=3, status='stocked') for f in flavors]
    ids = [b['id'] for b in bags]
    pack = client.post('/api/packs', json={'name': ' Mad Chill ', 'price': '18.99', 'bag_ids': ids}).get_json()
    assert pack == {'id': pack['id'], 'name': 'Mad Chill', 'price': 18.99, 'quantity': 9, 'active': True}
    assert all(get(client, b)['pack'] == pack for b in bags)
    assert client.get('/api/packs').get_json() == [pack]

    url = f"/api/packs/{pack['id']}"
    changed = client.put(url, json={'price': None, 'bag_ids': ids[:2]}).get_json()
    assert (changed['name'], changed['price'], changed['quantity']) == ('Mad Chill', None, 6)
    assert get(client, bags[2])['pack'] is None
    beans = add(client, coffee)
    for bad in ({'name': ' '}, {'price': -1}, {'price': 'x'}, {'bag_ids': []}, {'bag_ids': [999]}, {'bag_ids': [beans['id']]}):
        assert client.put(url, json=bad).status_code == 400, bad
    assert client.post('/api/packs', json={'name': 'X'}).status_code == 400
    assert client.post('/api/packs', json={'bag_ids': ids}).status_code == 400
    assert client.get('/api/packs').get_json() == [changed]

    assert client.delete(url).status_code == 200
    assert get(client, bags[0])['pack'] is None and client.get('/api/packs').get_json() == []


def test_pack_from_the_add_form(client, flavors):
    first = add(client, flavors[0], quantity=3, new_pack={'name': 'Mad Chill', 'price': 18.99})
    second = add(client, flavors[1], quantity=3, pack_id=first['pack']['id'])
    assert second['pack']['quantity'] == 6
    assert client.post('/api/bags', json={'beverage_id': flavors[2], 'new_pack': {'price': 5}}).status_code == 400
    assert client.post('/api/bags', json={'beverage_id': flavors[2], 'pack_id': 999}).status_code == 400
    assert len(client.get('/api/bags').get_json()) == 2
    # Other edits leave it alone; the pack goes when its last cider does.
    assert client.put(f"/api/bags/{first['id']}", json={'notes': 'x'}).get_json()['pack']
    assert client.put(f"/api/bags/{first['id']}", json={'pack_id': None}).get_json()['pack'] is None
    assert VarietyPack.query.count() == 1
    assert client.delete(f"/api/bags/{second['id']}").status_code == 200
    assert VarietyPack.query.count() == 0


def test_pack_follows_what_is_shared(client, other_client, flavors):
    connect(client, other_client)
    shared = add(client, flavors[0], shared_with=[me(other_client)])
    private = add(client, flavors[1])
    pack = client.post('/api/packs', json={'name': 'A', 'bag_ids': [private['id']]}).get_json()
    url = f"/api/packs/{pack['id']}"
    assert other_client.get('/api/packs').get_json() == []
    assert other_client.put(url, json={'name': 'B'}).status_code == other_client.delete(url).status_code == 404
    assert other_client.put(f"/api/bags/{shared['id']}", json={'pack_id': pack['id']}).status_code == 400

    client.put(url, json={'bag_ids': [private['id'], shared['id']]})
    theirs = add(other_client, flavors[2])
    assert other_client.put(url, json={'bag_ids': [private['id']]}).status_code == 400
    # Swapping what they can see keeps the one they can't.
    assert other_client.put(url, json={'price': 20, 'bag_ids': [theirs['id']]}).status_code == 200
    assert get(client, private)['pack']['price'] == 20
    assert get(client, shared)['pack'] is None


def sold_in(client, flavor):
    return client.get(f'/api/beverages/{flavor}').get_json()['details']['sold_in']


def test_flavors_only_sold_in_a_pack(client, flavors):
    bags = [add(client, f, quantity=3) for f in flavors]
    ids = [b['id'] for b in bags]
    body = {'name': 'Mad Chill', 'bag_ids': ids, 'exclusive_beverage_ids': flavors[1:]}
    pack = client.post('/api/packs', json=body).get_json()
    url = f"/api/packs/{pack['id']}"
    assert [sold_in(client, f) for f in flavors] == [None, ['Mad Chill'], ['Mad Chill']]
    # Renaming the pack carries over, as do other packs the cider comes in.
    client.put(f'/api/beverages/{flavors[1]}', data={'brand': 'Angry Orchard', 'name': 'Peach', 'sold_in': '["Fall Haul", "Mad Chill"]'})
    client.put(url, json={'name': 'Chill'})
    assert [sold_in(client, f) for f in flavors] == [None, ['Fall Haul', 'Chill'], ['Chill']]
    client.put(url, json={'exclusive_beverage_ids': [flavors[0]]})
    assert [sold_in(client, f) for f in flavors] == [['Chill'], ['Fall Haul'], None]
    assert client.put(url, json={'exclusive_beverage_ids': 5}).status_code == 400
    # It's about the cider, so it outlives the stock.
    client.delete(url)
    assert sold_in(client, flavors[0]) == ['Chill']


def test_exclusive_from_the_add_form(client, flavors):
    bag = add(client, flavors[0], new_pack={'name': 'Mad Chill'}, pack_exclusive=True)
    assert bag['beverage']['details']['sold_in'] == ['Mad Chill']
    url = f"/api/bags/{bag['id']}"
    assert client.put(url, json={'notes': 'x'}).get_json()['beverage']['details']['sold_in'] == ['Mad Chill']
    assert client.put(url, json={'pack_exclusive': False}).get_json()['beverage']['details']['sold_in'] is None
    assert add(client, flavors[1], pack_exclusive=True)['beverage']['details']['sold_in'] is None


def pack_bags(client, pack):
    bags = client.get('/api/bags').get_json()
    return sorted((b for b in bags if (b['pack'] or {}).get('id') == pack['id']), key=lambda b: b['id'])


def test_add_and_purchase_a_whole_pack(client, flavors):
    resp = client.post('/api/packs', json={
        'name': 'Mad Chill', 'brand': 'Angry Orchard', 'price': 18.99, 'size_ml': 355, 'url': 'https://x.example/p',
        'flavors': [
            {'beverage_id': flavors[0], 'quantity': 3, 'exclusive': False},
            {'name': ' peach ', 'quantity': '3', 'exclusive': True},
            {'name': 'Frost', 'quantity': 6, 'exclusive': True},
        ],
    })
    pack = resp.get_json()
    assert resp.status_code == 201 and pack['quantity'] == 12
    bags = pack_bags(client, pack)
    assert [(b['beverage']['name'], b['quantity'], b['status'], b['beverage']['details']['sold_in']) for b in bags] == [
        ('Crisp', 3, 'wishlist', None), ('Peach', 3, 'wishlist', ['Mad Chill']), ('Frost', 6, 'wishlist', ['Mad Chill'])]
    assert bags[1]['beverage_id'] == flavors[1] and {b['size_ml'] for b in bags} == {355}

    url = f"/api/packs/{pack['id']}"
    bought = client.post(f'{url}/purchase', json={'at': '2027-01-02T10:00'}).get_json()
    assert {(b['status'], b['received_at']) for b in bought} == {('stocked', '2027-01-02')} and len(bought) == 3
    assert client.post(f'{url}/purchase').status_code == 409
    for b in bought[:2]:
        assert client.post(f"/api/bags/{b['id']}/undo").get_json()['status'] == 'wishlist'
    # Only what's still on the wishlist goes.
    assert client.delete(f'{url}/wishlist').status_code == 200
    assert [b['status'] for b in pack_bags(client, pack)] == ['stocked']


def test_adding_a_pack_is_all_or_nothing(client, flavors):
    good = {'name': 'P', 'brand': 'New Cidery', 'flavors': [{'name': 'One'}]}
    for bad in (
        {'name': ''}, {'brand': ''}, {'flavors': []}, {'flavors': ['x']}, {'price': -1}, {'status': 'open'},
        {'flavors': [{'name': 'One'}, {'name': ' '}]}, {'flavors': [{'name': 'One'}, {'name': 'one'}]},
        {'flavors': [{'name': 'One'}, {'beverage_id': 999}]}, {'flavors': [{'name': 'One'}, {'name': 'Two', 'quantity': 0}]},
    ):
        assert client.post('/api/packs', json={**good, **bad}).status_code == 400, bad
    assert client.get('/api/bags').get_json() == [] and VarietyPack.query.count() == 0
    assert CiderDetails.query.count() == 3
    assert client.post('/api/packs', json={**good, 'status': 'stocked'}).status_code == 201


def test_shared_wishlist_pack(client, other_client, flavors):
    connect(client, other_client)
    bag = add(client, flavors[0], shared_with=[me(other_client)], new_pack={'name': 'A'})
    hidden = add(client, flavors[1], pack_id=bag['pack']['id'])
    url = f"/api/packs/{bag['pack']['id']}"
    assert other_client.delete(f'{url}/wishlist').status_code == 403
    assert [b['id'] for b in other_client.post(f'{url}/purchase').get_json()] == [bag['id']]
    assert get(client, hidden)['status'] == 'wishlist'
