import pytest

from api.extensions import db
from api.models import CiderDetails, WhiskeyDetails


@pytest.fixture
def cider(app):
    beverage = CiderDetails(brand='Eden', name='Harvest')
    db.session.add(beverage)
    db.session.commit()
    return beverage.id


@pytest.fixture
def whiskey(app):
    beverage = WhiskeyDetails(brand='Ardbeg', name='Ten')
    db.session.add(beverage)
    db.session.commit()
    return beverage.id


def make_bag(client, beverage, **fields):
    resp = client.post('/api/bags', json={'beverage_id': beverage, **fields})
    assert resp.status_code == 201, resp.json
    return resp.json


def move(client, bag, to, **data):
    return client.post(f"/api/bags/{bag['id']}/transition", json={'to': to, **data})


def test_cider_is_drunk_one_at_a_time_and_finishes_itself(client, cider):
    bag = make_bag(client, cider, quantity=2, size_ml=473)
    assert (bag['status'], bag['quantity'], bag['quantity_left'], bag['size_ml']) == ('wishlist', 2, 2, 473)
    drink = f"/api/bags/{bag['id']}/drink"
    assert client.post(drink).status_code == 400  # not in the house yet

    bag = move(client, bag, 'stocked', at='2026-12-20').json
    assert bag['received_at'] == '2026-12-20'
    bag = client.post(drink).json
    assert (bag['status'], bag['quantity_left'], bag['undo']['to']) == ('stocked', 1, 'stocked')
    bag = client.post(drink, json={'at': '2026-12-24T20:00'}).json
    assert (bag['status'], bag['quantity_left'], bag['finished_at']) == ('finished', 0, '2026-12-24')
    assert client.post(drink).status_code == 400

    undo = f"/api/bags/{bag['id']}/undo"
    bag = client.post(undo).json
    assert (bag['status'], bag['quantity_left'], bag['finished_at']) == ('stocked', 1, None)
    assert client.post(undo).json['quantity_left'] == 2


def test_cider_quantity_defaults_and_edits(client, cider):
    assert make_bag(client, cider)['quantity_left'] == 1
    bag = make_bag(client, cider, quantity=4)
    url = f"/api/bags/{bag['id']}"
    assert client.put(url, json={'quantity': 6}).json['quantity_left'] == 6
    move(client, bag, 'stocked')
    client.post(f'{url}/drink')

    # It was a 4-pack after all, with one gone.
    edited = client.put(url, json={'quantity': 4}).json
    assert (edited['quantity'], edited['quantity_left'], edited['undo']) == (4, 3, None)
    assert client.put(url, json={'quantity_left': 2}).json['quantity_left'] == 2
    for bad in ({'quantity': 0}, {'quantity': 'x'}, {'quantity_left': 9}, {'quantity_left': 0}, {'quantity': 2}):
        assert client.put(url, json=bad).status_code == 400, bad
    kept = client.put(url, json={'notes': 'dry'}).json
    assert (kept['quantity'], kept['quantity_left']) == (4, 2)


def test_finished_cider_can_go_back_in_stock(client, cider):
    bag = make_bag(client, cider, status='stocked')
    client.post(f"/api/bags/{bag['id']}/drink")
    bag = move(client, bag, 'stocked').json
    assert (bag['status'], bag['quantity_left'], bag['finished_at']) == ('stocked', 1, None)


def test_whiskey_fill_level(client, whiskey):
    bag = make_bag(client, whiskey, status='stocked', size_ml=750)
    assert bag['fill_pct'] is None and bag['quantity'] is None
    url = f"/api/bags/{bag['id']}"
    bag = move(client, bag, 'open', at='2026-12-24').json
    assert (bag['fill_pct'], bag['opened_at']) == (100, '2026-12-24')
    assert client.put(url, json={'fill_pct': 50}).json['fill_pct'] == 50
    for bad in (0, 101, 'half'):
        assert client.put(url, json={'fill_pct': bad}).status_code == 400
    move(client, bag, 'finished')
    assert move(client, bag, 'open').json['fill_pct'] == 50


def test_each_type_has_its_own_statuses(client, coffee, cider, whiskey):
    def create(beverage, status):
        return client.post('/api/bags', json={'beverage_id': beverage, 'status': status}).status_code
    assert create(cider, 'open') == create(cider, 'frozen') == create(whiskey, 'resting') == 400
    assert create(coffee, 'stocked') == 400
    bottle = make_bag(client, whiskey, status='open')
    assert move(client, bottle, 'frozen').status_code == 400
    # Doses, portions and single drinks don't apply to a bottle.
    url = f"/api/bags/{bottle['id']}"
    assert client.post(f'{url}/draws', json={}).status_code == 400
    assert client.post(f'{url}/split', json={'portions': [{'weight_g': 64}]}).status_code == 400
    assert client.post(f'{url}/drink').status_code == 400


def test_list_and_counts_by_type(client, other_client, coffee, cider, whiskey):
    make_bag(client, coffee)
    make_bag(client, cider)
    make_bag(client, cider, status='finished')
    make_bag(other_client, whiskey)
    assert client.get('/api/bags/counts').get_json() == {'coffee': 1, 'cider': 2}
    assert len(client.get('/api/bags').get_json()) == 3
    bags = client.get('/api/bags?type=cider').get_json()
    assert [b['beverage_type'] for b in bags] == ['cider', 'cider']


def test_others_cannot_drink_my_cider(client, other_client, cider):
    bag = make_bag(client, cider, status='stocked', quantity=4)
    assert other_client.post(f"/api/bags/{bag['id']}/drink").status_code == 404


def test_vendor_discount_covers_whiskey(client, whiskey):
    client.post('/api/vendor-discounts', json={'vendor': 'Astor', 'percent': 10})
    bag = make_bag(client, whiskey, vendor='Astor', price=50)
    assert bag['effective_price'] == 45


def test_lookup_for_whiskey(client, coffee, whiskey):
    page = {
        'title': 'Ten',
        'meta': {'og:title': 'Ten', 'og:description': 'Smoky. Origin: Islay. 46% ABV.', 'product:price:amount': '59.99'},
        'ld': [{'@type': 'Product', 'name': 'Ten', 'brand': 'Ardbeg'}],
    }
    body = {'url': 'https://shop.example/ten', 'page': page, 'type': 'whiskey'}
    data = client.post('/api/scrape', json=body).get_json()
    assert data['beverage']['details'] == {'abv': 46.0}
    assert data['bag']['price'] == 59.99 and 'weight_g' not in data['bag']
    assert data['match']['beverage_id'] == whiskey
    # The same page looked up as a coffee doesn't match the whiskey.
    assert client.post('/api/scrape', json={**body, 'type': 'coffee'}).get_json()['match'] is None
    assert client.post('/api/scrape', json={**body, 'type': 'tea'}).status_code == 400


def test_whiskey_goes_from_wishlist_to_stock(client, whiskey):
    bag = make_bag(client, whiskey, status='wishlist')
    url = f"/api/bags/{bag['id']}/transition"
    assert client.post(url, json={'to': 'ordered'}).status_code == 400
    bought = client.post(url, json={'to': 'stocked'}).get_json()
    assert bought['status'] == 'stocked' and bought['received_at']


@pytest.mark.parametrize('text, abv', [
    ('Bottled at 92 proof.', 46.0), ('Proof: 117.3', 58.65), ('100-proof rye', 50.0),
    ('45% ABV (90 proof)', 45.0), ('Proofed slowly in 2019', None),
])
def test_strength_from_proof(text, abv):
    from api.scrape import _find_abv
    assert _find_abv([None, text]) == abv


def test_whiskey_age_and_features(client, whiskey):
    import json
    url = f'/api/beverages/{whiskey}'

    def save(**fields):
        assert client.put(url, data={'brand': 'Ardbeg', 'name': 'Ten', **fields}).status_code == 200
        return client.get(url).get_json()['details']

    details = save(age_years='10', style='Single Malt Scotch',
                   features=json.dumps(['Cask Strength', ' Small Batch ', 'Cask Strength', '', 3]))
    assert details['age_years'] == 10 and details['features'] == ['Cask Strength', 'Small Batch']
    assert save(proof='x')['features'] == ['Cask Strength', 'Small Batch']  # left alone
    assert save(features='[]', age_years='')['features'] is None
    assert save(features='oops')['features'] is None
    assert 'year' not in details and 'batch_number' not in details


def test_year_and_batch_are_per_bottle(client, whiskey):
    a = make_bag(client, whiskey, year='2023', batch_number=' C923 ')
    b = make_bag(client, whiskey)
    assert (a['year'], a['batch_number']) == (2023, 'C923')
    assert (b['year'], b['batch_number']) == (None, None)
    b = client.put(f"/api/bags/{b['id']}", json={'year': 2024}).get_json()
    assert b['year'] == 2024 and client.get(f"/api/bags/{a['id']}").get_json()['year'] == 2023
    assert client.put(f"/api/bags/{b['id']}", json={'year': 'soon'}).status_code == 400


def test_origin_and_bottle_strength(client, whiskey):
    url = f'/api/beverages/{whiskey}'
    client.put(url, data={'brand': 'Ardbeg', 'name': 'Ten', 'origin': 'Scotland', 'abv': '46'})
    bag = make_bag(client, whiskey, abv=65.55)
    assert bag['abv'] == 65.55 and make_bag(client, whiskey)['abv'] is None
    details = client.get(url).get_json()['details']
    assert details['origin'] == 'Scotland' and details['abv'] == 46
    assert client.put(f"/api/bags/{bag['id']}", json={'abv': 120}).status_code == 400
    assert client.put(f"/api/bags/{bag['id']}", json={'abv': None}).get_json()['abv'] is None


def test_cider_goes_from_wishlist_to_stock(client, cider):
    bag = make_bag(client, cider)
    assert move(client, bag, 'ordered').status_code == 400
    assert move(client, bag, 'stocked').json['received_at']


def test_some_of_a_cider_can_be_in_the_fridge(client, other_client, cider, whiskey):
    bag = make_bag(client, cider, quantity=6)
    url = f"/api/bags/{bag['id']}"

    def fridge(count, who=client):
        return who.post(f'{url}/fridge', json={'count': count})

    def counts(data):
        return data['quantity_left'], data['quantity_cold']

    assert fridge(1).status_code == 400  # not bought yet
    assert counts(move(client, bag, 'stocked').json) == (6, 0)
    assert client.post(f'{url}/drink', json={'cold': True}).status_code == 400
    assert counts(fridge(2).json) == (6, 2)
    assert counts(fridge(1).json) == (6, 3)
    for bad in (4, -4, 0, 1.5, 'x', None, True):
        assert fridge(bad).status_code == 400, bad
    assert fridge(1, other_client).status_code == 404

    assert counts(client.post(f'{url}/drink', json={'cold': True}).json) == (5, 2)
    assert counts(client.post(f'{url}/drink', json={'cold': False}).json) == (4, 2)
    assert counts(client.post(f'{url}/drink').json) == (3, 1)  # the cold one first
    out = fridge(-1).json
    assert counts(out) == (3, 0) and out['undo']['action'] == 'unchill'
    seen = [counts(client.post(f'{url}/undo').json) for _ in range(6)]
    assert seen == [(3, 1), (4, 2), (5, 2), (6, 3), (6, 2), (6, 0)]

    bottle = make_bag(client, whiskey, status='stocked')
    assert client.post(f"/api/bags/{bottle['id']}/fridge", json={'count': 1}).status_code == 400


def test_fridge_count_follows_the_stock(client, cider):
    bag = make_bag(client, cider, status='stocked', quantity=4)
    url = f"/api/bags/{bag['id']}"
    client.post(f'{url}/fridge', json={'count': 4})
    assert client.post(f'{url}/drink', json={'cold': False}).status_code == 400
    assert client.put(url, json={'quantity_left': 1}).json['quantity_cold'] == 1
    last = client.post(f'{url}/drink', json={'cold': True}).json
    assert (last['status'], last['quantity_left'], last['quantity_cold']) == ('finished', 0, 0)
    back = client.post(f'{url}/undo').json
    assert (back['status'], back['quantity_left'], back['quantity_cold']) == ('stocked', 1, 1)
    move(client, bag, 'finished')
    assert move(client, bag, 'stocked').json['quantity_cold'] == 0
