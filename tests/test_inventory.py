import pytest


def make_bag(client, coffee, **fields):
    resp = client.post('/api/bags', json={'beverage_id': coffee, **fields})
    assert resp.status_code == 201, resp.json
    return resp.json


def test_requires_login(app, coffee):
    assert app.test_client().get('/api/bags').status_code == 401


def test_wishlist_to_finished_stamps_timestamps(client, coffee):
    bag = make_bag(client, coffee, vendor='Beanz', url='https://example.com/x', price=24, weight_g=340)
    assert bag['status'] == 'wishlist'
    assert bag['beverage']['name'] == 'Repose Decaf'

    steps = [
        ('ordered', 'ordered_at', '2026-12-01T09:00'),
        ('resting', 'received_at', '2026-12-04T18:00'),
        ('frozen', 'frozen_at', '2026-12-05T08:00'),
        ('open', 'thawed_at', '2026-12-10T07:00'),
        ('finished', 'finished_at', '2026-12-20T07:00'),
    ]
    for to, field, at in steps:
        resp = client.post(f"/api/bags/{bag['id']}/transition", json={'to': to, 'at': at})
        assert resp.status_code == 200, resp.json
        assert resp.json['status'] == to
        assert resp.json[field] == at[:10]
    assert resp.json['opened_at'] == '2026-12-10'


def test_invalid_transition_rejected(client, coffee):
    bag = make_bag(client, coffee)
    resp = client.post(f"/api/bags/{bag['id']}/transition", json={'to': 'finished'})
    assert resp.status_code == 400


def test_create_directly_open_stamps_received_and_opened(client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=250, at='2026-12-08T07:30')
    assert bag['received_at'] == '2026-12-08'
    assert bag['opened_at'] == '2026-12-08'


def test_draws_track_remaining_grams_with_16g_default(client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=340)
    resp = client.post(f"/api/bags/{bag['id']}/draws", json={})
    assert resp.status_code == 201
    assert resp.json['draw']['grams'] == 16
    resp = client.post(f"/api/bags/{bag['id']}/draws", json={'grams': 18.5})
    assert resp.json['bag']['remaining_g'] == pytest.approx(340 - 16 - 18.5)
    assert resp.json['bag']['draw_count'] == 2

    draw_id = resp.json['draw']['id']
    resp = client.put(f'/api/draws/{draw_id}', json={'grams': 20})
    assert resp.json['bag']['remaining_g'] == pytest.approx(340 - 16 - 20)
    resp = client.delete(f'/api/draws/{draw_id}')
    assert resp.json['bag']['remaining_g'] == pytest.approx(340 - 16)


def test_cannot_draw_from_wishlist(client, coffee):
    bag = make_bag(client, coffee)
    assert client.post(f"/api/bags/{bag['id']}/draws", json={}).status_code == 400


def test_split_into_frozen_portions(client, coffee):
    bag = make_bag(client, coffee, status='resting', weight_g=340, roast_date='2026-11-30')
    resp = client.post(f"/api/bags/{bag['id']}/split", json={
        'portions': [{'weight_g': 64}, {'weight_g': 64}, {'weight_g': 64}],
        'at': '2026-12-08T08:00',
    })
    assert resp.status_code == 201, resp.json
    parent, children = resp.json['bag'], resp.json['children']
    assert parent['remaining_g'] == pytest.approx(340 - 192)
    assert len(parent['child_bag_ids']) == 3
    for child in children:
        assert child['status'] == 'frozen'
        assert child['weight_g'] == 64
        assert child['roast_date'] == '2026-11-30'
        assert child['parent_bag_id'] == parent['id']
        assert child['frozen_at'] == '2026-12-08'

    # A portion thaws and gets used on its own.
    child = children[0]
    resp = client.post(f"/api/bags/{child['id']}/transition", json={'to': 'open'})
    assert resp.json['thawed_at'] is not None
    resp = client.post(f"/api/bags/{child['id']}/draws", json={})
    assert resp.json['bag']['remaining_g'] == 48


def test_split_cannot_exceed_remaining(client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=100)
    resp = client.post(f"/api/bags/{bag['id']}/split", json={'portions': [{'weight_g': 64}, {'weight_g': 64}]})
    assert resp.status_code == 400


def test_delete_parent_with_children_blocked(client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=340)
    client.post(f"/api/bags/{bag['id']}/split", json={'portions': [{'weight_g': 64}]})
    assert client.delete(f"/api/bags/{bag['id']}").status_code == 409


def test_review_from_bag_creates_draw(client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=340, roast_date='2026-11-30')
    resp = client.post(f'/api/beverages/{coffee}/ratings', json={
        'score': 4, 'bag_id': bag['id'], 'created_at': '2026-12-08T07:45',
        'attributes': {'brew_method': 'V60'},
    })
    assert resp.status_code == 201, resp.json

    detail = client.get(f'/api/beverages/{coffee}').json
    rating = detail['ratings'][0]
    assert rating['bag_id'] == bag['id']
    assert rating['draw_grams'] == 16
    assert rating['roast_date'] == '2026-11-30'
    assert rating['days_off_roast'] == 8
    assert detail['bags'][0]['remaining_g'] == 324


def test_review_attaches_to_existing_draw(client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=340)
    draw = client.post(f"/api/bags/{bag['id']}/draws", json={'grams': 17}).json['draw']
    resp = client.post(f'/api/beverages/{coffee}/ratings', json={'score': 5, 'draw_id': draw['id']})
    assert resp.status_code == 201

    bag_after = client.get(f"/api/bags/{bag['id']}").json
    assert bag_after['remaining_g'] == 323  # no double count
    assert bag_after['draws'][0]['reviewed_by_me'] is True

    # The same dose can't be reviewed twice.
    resp = client.post(f'/api/beverages/{coffee}/ratings', json={'score': 3, 'draw_id': draw['id']})
    assert resp.status_code == 400


def test_review_without_inventory(client, coffee):
    resp = client.post(f'/api/beverages/{coffee}/ratings', json={
        'score': 4, 'consumption_location': 'Blue Bottle',
    })
    assert resp.status_code == 201
    rating = client.get(f'/api/beverages/{coffee}').json['ratings'][0]
    assert rating['draw_id'] is None
    assert rating['consumption_location'] == 'Blue Bottle'


def test_review_rejects_bag_of_other_coffee(client, coffee, app):
    from api.extensions import db
    from api.models import CoffeeDetails
    other = CoffeeDetails(brand='X', name='Y')
    db.session.add(other)
    db.session.commit()
    bag = make_bag(client, other.id, status='open', weight_g=100)
    resp = client.post(f'/api/beverages/{coffee}/ratings', json={'score': 4, 'bag_id': bag['id']})
    assert resp.status_code == 400
    assert client.get(f"/api/bags/{bag['id']}").json['draw_count'] == 0


def test_edit_review_detach_and_change_grams(client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=340)
    client.post(f'/api/beverages/{coffee}/ratings', json={'score': 4, 'bag_id': bag['id']})
    rating = client.get(f'/api/beverages/{coffee}').json['ratings'][0]

    resp = client.put(f"/api/ratings/{rating['id']}", json={'score': 4, 'draw_grams': 20})
    assert resp.status_code == 200
    assert client.get(f"/api/bags/{bag['id']}").json['remaining_g'] == 320

    resp = client.put(f"/api/ratings/{rating['id']}", json={'score': 4, 'draw_id': None, 'bag_id': None})
    assert resp.status_code == 200
    assert client.get(f'/api/beverages/{coffee}').json['ratings'][0]['draw_id'] is None


def test_deleting_beverage_removes_its_bags(client, coffee):
    make_bag(client, coffee, status='open', weight_g=100)
    assert client.delete(f'/api/beverages/{coffee}').status_code == 200
    assert client.get('/api/bags').json == []


def test_add_beverage_returns_id(client):
    resp = client.post('/api/beverages', data={'type': 'coffee', 'brand': 'Panther', 'name': 'Huista'})
    assert resp.status_code == 201
    assert isinstance(resp.json['id'], int)


def test_beverage_image_endpoint(client, app):
    from api.extensions import db
    from api.models import CoffeeDetails
    png = b'\x89PNG\r\n\x1a\n' + b'0' * 20
    beverage = CoffeeDetails(brand='A', name='B', image=png)
    db.session.add(beverage)
    db.session.commit()
    resp = client.get(f'/api/beverages/{beverage.id}/image')
    assert resp.status_code == 200
    assert resp.mimetype == 'image/png'
    assert resp.data == png

    plain = CoffeeDetails(brand='C', name='D')
    db.session.add(plain)
    db.session.commit()
    assert client.get(f'/api/beverages/{plain.id}/image').status_code == 404


# Vendor discounts

def _beanz_discount(client, **overrides):
    body = {'vendor': 'Beanz', 'domain': 'https://www.beanz.com/en-us', 'percent': 25, **overrides}
    resp = client.post('/api/vendor-discounts', json=body)
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()


def test_vendor_discount_applies_live_to_wishlist(client, coffee):
    discount = _beanz_discount(client)
    assert discount['domain'] == 'beanz.com'
    bag = client.post('/api/bags', json={
        'beverage_id': coffee, 'url': 'https://www.beanz.com/en-us/coffee/x', 'price': 20,
    }).get_json()
    assert bag['effective_discount_pct'] == 25
    assert bag['discount_is_auto'] is True
    assert bag['effective_price'] == 15.0
    assert bag['discount_pct'] is None

    client.put(f"/api/vendor-discounts/{discount['id']}", json={'active': False})
    bag = client.get(f"/api/bags/{bag['id']}").get_json()
    assert bag['effective_discount_pct'] is None
    assert bag['effective_price'] == 20.0


def test_vendor_discount_locked_in_when_ordered(client, coffee):
    discount = _beanz_discount(client)
    bag = client.post('/api/bags', json={'beverage_id': coffee, 'vendor': 'beanz', 'price': 20}).get_json()
    bag = client.post(f"/api/bags/{bag['id']}/transition", json={'to': 'ordered'}).get_json()
    assert bag['discount_pct'] == 25
    client.put(f"/api/vendor-discounts/{discount['id']}", json={'active': False})
    bag = client.get(f"/api/bags/{bag['id']}").get_json()
    assert bag['effective_price'] == 15.0


def test_vendor_discount_locked_in_when_added_as_bought(client, coffee):
    _beanz_discount(client)
    bag = client.post('/api/bags', json={'beverage_id': coffee, 'vendor': 'Beanz', 'price': 20, 'status': 'frozen'}).get_json()
    assert bag['discount_pct'] == 25
    other = client.post('/api/bags', json={'beverage_id': coffee, 'vendor': 'Methodical', 'price': 20, 'status': 'open'}).get_json()
    assert other['discount_pct'] is None and other['effective_price'] == 20.0


def test_explicit_zero_discount_overrides_vendor(client, coffee):
    _beanz_discount(client)
    bag = client.post('/api/bags', json={'beverage_id': coffee, 'vendor': 'Beanz', 'price': 20, 'discount_pct': 0}).get_json()
    assert bag['effective_discount_pct'] == 0 and bag['effective_price'] == 20.0


def test_vendor_discount_validation(client):
    assert client.post('/api/vendor-discounts', json={'vendor': '', 'percent': 10}).status_code == 400
    assert client.post('/api/vendor-discounts', json={'vendor': 'X', 'percent': 150}).status_code == 400
    d = _beanz_discount(client)
    assert client.delete(f"/api/vendor-discounts/{d['id']}").status_code == 200
    assert client.get('/api/vendor-discounts').get_json() == []


def test_lifecycle_dates_are_days(client, coffee):
    bag = client.post('/api/bags', json={'beverage_id': coffee, 'status': 'frozen'}).get_json()
    resp = client.put(f"/api/bags/{bag['id']}", json={'received_at': '2026-11-20', 'frozen_at': '2026-11-27'})
    assert resp.status_code == 200
    bag = client.get(f"/api/bags/{bag['id']}").get_json()
    assert (bag['received_at'], bag['frozen_at']) == ('2026-11-20', '2026-11-27')
    # A full timestamp is accepted and kept as its day.
    bag = client.put(f"/api/bags/{bag['id']}", json={'frozen_at': '2026-11-28T21:15'}).get_json()
    assert bag['frozen_at'] == '2026-11-28'


def test_undo_reverses_status_changes_one_at_a_time(client, coffee):
    bag = make_bag(client, coffee, status='resting', weight_g=340)
    child = client.post(f"/api/bags/{bag['id']}/split", json={
        'portions': [{'weight_g': 64}], 'at': '2026-12-01T08:00',
    }).get_json()['children'][0]
    assert child['undo'] is None

    # Accidentally thawed, then refrozen.
    child = client.post(f"/api/bags/{child['id']}/transition", json={'to': 'open', 'at': '2026-12-08T08:00'}).get_json()
    assert child['undo'] == {'from': 'frozen', 'to': 'open', 'recent': True}
    child = client.post(f"/api/bags/{child['id']}/transition", json={'to': 'frozen', 'at': '2026-12-08T09:00'}).get_json()
    assert child['frozen_at'] == '2026-12-08'

    child = client.post(f"/api/bags/{child['id']}/undo").get_json()
    assert child['status'] == 'open'
    assert child['frozen_at'] == '2026-12-01'
    child = client.post(f"/api/bags/{child['id']}/undo").get_json()
    assert child['status'] == 'frozen'
    assert child['frozen_at'] == '2026-12-01'
    assert child['thawed_at'] is None
    assert child['opened_at'] is None
    assert child['undo'] is None
    assert client.post(f"/api/bags/{child['id']}/undo").status_code == 409


def test_undo_unlocks_discount_and_keeps_unrelated_edits(client, coffee):
    _beanz_discount(client)
    bag = client.post('/api/bags', json={'beverage_id': coffee, 'vendor': 'Beanz', 'price': 20}).get_json()
    bag = client.post(f"/api/bags/{bag['id']}/transition", json={'to': 'ordered', 'at': '2026-12-02'}).get_json()
    assert bag['discount_pct'] == 25
    client.put(f"/api/bags/{bag['id']}", json={'notes': 'gift'})
    bag = client.post(f"/api/bags/{bag['id']}/undo").get_json()
    assert bag['status'] == 'wishlist'
    assert bag['ordered_at'] is None
    assert bag['discount_pct'] is None
    assert bag['discount_is_auto'] is True
    assert bag['notes'] == 'gift'


def test_undo_not_offered_after_status_edited_elsewhere(client, coffee, app):
    from api.extensions import db
    from api.models import Bag
    bag = make_bag(client, coffee, status='resting')
    client.post(f"/api/bags/{bag['id']}/transition", json={'to': 'open'})
    with app.app_context():
        db.session.get(Bag, bag['id']).status = 'finished'
        db.session.commit()
    assert client.get(f"/api/bags/{bag['id']}").get_json()['undo'] is None
    assert client.post(f"/api/bags/{bag['id']}/undo").status_code == 409


def test_merge_brands(client, coffee, app):
    from api.extensions import db
    from api.models import CoffeeDetails
    with app.app_context():
        for brand in ('Black & White', 'Black and White', 'Black & White Coffee Roasters'):
            db.session.add(CoffeeDetails(brand=brand, name=f'Coffee from {brand}'))
        db.session.commit()
    make_bag(client, coffee, vendor='Black and White')
    brands = {b['name']: b['count'] for b in client.get('/api/brands').get_json()}
    assert brands['Black and White'] == 1 and brands['Methodical'] == 1

    resp = client.post('/api/brands/merge', json={
        'brands': ['Black and White', 'Black & White Coffee Roasters'], 'into': 'Black & White',
    })
    assert resp.status_code == 200, resp.get_json()
    assert resp.get_json() == {'into': 'Black & White', 'beverages': 2, 'bags': 1}
    brands = {b['name']: b['count'] for b in client.get('/api/brands').get_json()}
    assert brands == {'Black & White': 3, 'Methodical': 1}
    assert client.get('/api/bags').get_json()[0]['vendor'] == 'Black & White'
    assert client.post('/api/brands/merge', json={'brands': ['x'], 'into': ' '}).status_code == 400


def test_bag_shows_coffee_average_rating(client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=340)
    assert bag['beverage']['average_rating'] is None
    for score in (4, 5):
        resp = client.post(f'/api/beverages/{coffee}/ratings', json={'score': score, 'use_inventory': False})
        assert resp.status_code in (200, 201), resp.get_json()
    bag = client.get(f"/api/bags/{bag['id']}").get_json()
    assert bag['beverage']['average_rating'] == 4.5
    assert bag['beverage']['rating_count'] == 2


def test_bags_are_per_user(client, other_client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=340)
    draw = client.post(f"/api/bags/{bag['id']}/draws", json={}).get_json()['draw']

    assert other_client.get('/api/bags').get_json() == []
    for method, url, body in [
        ('get', f"/api/bags/{bag['id']}", None),
        ('put', f"/api/bags/{bag['id']}", {'notes': 'mine now'}),
        ('post', f"/api/bags/{bag['id']}/transition", {'to': 'finished'}),
        ('post', f"/api/bags/{bag['id']}/undo", {}),
        ('post', f"/api/bags/{bag['id']}/split", {'portions': [{'weight_g': 64}]}),
        ('post', f"/api/bags/{bag['id']}/draws", {}),
        ('put', f"/api/draws/{draw['id']}", {'grams': 30}),
        ('delete', f"/api/draws/{draw['id']}", None),
        ('delete', f"/api/bags/{bag['id']}", None),
    ]:
        resp = getattr(other_client, method)(url, json=body)
        assert resp.status_code == 404, (method, url, resp.status_code)

    # A review can't take a dose from someone else's bag either.
    resp = other_client.post(f'/api/beverages/{coffee}/ratings', json={'score': 4, 'bag_id': bag['id']})
    assert resp.status_code == 400

    # The owner's bag is untouched, and the shared coffee only lists your own bags.
    mine = client.get(f"/api/bags/{bag['id']}").get_json()
    assert mine['status'] == 'open' and mine['remaining_g'] == 324
    assert other_client.get(f'/api/beverages/{coffee}').get_json()['bags'] == []
    assert len(client.get(f'/api/beverages/{coffee}').get_json()['bags']) == 1


def test_split_portions_belong_to_the_owner(client, other_client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=340)
    resp = client.post(f"/api/bags/{bag['id']}/split", json={'portions': [{'weight_g': 64}, {'weight_g': 64}]})
    assert resp.status_code == 201
    assert len(client.get('/api/bags').get_json()) == 3
    assert other_client.get('/api/bags').get_json() == []


def test_vendor_discounts_are_per_user(client, other_client, coffee):
    discount = _beanz_discount(client)
    assert other_client.get('/api/vendor-discounts').get_json() == []
    assert other_client.put(f"/api/vendor-discounts/{discount['id']}", json={'active': False}).status_code == 404
    assert other_client.delete(f"/api/vendor-discounts/{discount['id']}").status_code == 404

    # My discount applies to my wishlist bag, not to theirs from the same shop.
    mine = make_bag(client, coffee, vendor='Beanz', price=20)
    theirs = make_bag(other_client, coffee, vendor='Beanz', price=20)
    assert mine['effective_discount_pct'] == discount['percent']
    assert not theirs['effective_discount_pct']


def test_rating_on_bag_defaults_to_mine_and_can_show_everyone(client, other_client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=340)
    assert client.post(f'/api/beverages/{coffee}/ratings', json={'score': 5, 'use_inventory': False}).status_code in (200, 201)
    assert other_client.post(f'/api/beverages/{coffee}/ratings', json={'score': 2, 'use_inventory': False}).status_code in (200, 201)

    assert client.get('/api/auth/me').get_json()['preferences'] == {'rating_scope': 'mine'}
    beverage = client.get(f"/api/bags/{bag['id']}").get_json()['beverage']
    assert (beverage['average_rating'], beverage['rating_count'], beverage['rating_scope']) == (5, 1, 'mine')

    resp = client.put('/api/auth/preferences', json={'rating_scope': 'everyone'})
    assert resp.status_code == 200 and resp.get_json()['preferences'] == {'rating_scope': 'everyone'}
    beverage = client.get(f"/api/bags/{bag['id']}").get_json()['beverage']
    assert (beverage['average_rating'], beverage['rating_count'], beverage['rating_scope']) == (3.5, 2, 'everyone')

    # Preferences are per user and validated.
    assert other_client.get('/api/auth/me').get_json()['preferences'] == {'rating_scope': 'mine'}
    assert client.put('/api/auth/preferences', json={'rating_scope': 'nobody'}).status_code == 400
    assert client.put('/api/auth/preferences', json={'colour': 'red'}).status_code == 400


def test_changing_a_dose_time_reorders_the_history(client, coffee):
    bag = make_bag(client, coffee, status='open', weight_g=340)
    url = f"/api/bags/{bag['id']}"
    first = client.post(f'{url}/draws', json={'at': '2026-12-25T10:05'}).json['draw']['id']
    second = client.post(f'{url}/draws', json={'at': '2026-12-25T21:22'}).json['draw']['id']

    resp = client.put(f'/api/draws/{second}', json={'at': '2026-12-24T08:00'})
    assert resp.status_code == 200
    assert resp.json['draw']['at'] == '2026-12-24T08:00:00' and resp.json['draw']['grams'] == 16
    assert resp.json['bag']['last_draw_at'] == '2026-12-25T10:05:00'
    assert [d['id'] for d in client.get(url).get_json()['draws']] == [second, first]
    assert client.put(f'/api/draws/{second}', json={'at': 'nope'}).status_code == 400


def _wishlist_ranks(client):
    return {b['id']: b['wishlist_rank'] for b in client.get('/api/bags?status=wishlist').get_json()}


def test_wishlist_order_is_saved(client, coffee):
    a, b, c = (make_bag(client, coffee)['id'] for _ in range(3))
    assert _wishlist_ranks(client) == {a: None, b: None, c: None}

    resp = client.put('/api/bags/wishlist-order', json={'bag_ids': [b, c, a]})
    assert resp.status_code == 200 and resp.json['bag_ids'] == [b, c, a]
    assert _wishlist_ranks(client) == {b: 0, c: 1, a: 2}

    # A bag added later stays unranked; a ranked one left out goes last.
    d = make_bag(client, coffee)['id']
    resp = client.put('/api/bags/wishlist-order', json={'bag_ids': [a, b]})
    assert resp.json['bag_ids'] == [a, b, c]
    assert _wishlist_ranks(client) == {a: 0, b: 1, c: 2, d: None}


def test_wishlist_order_skips_bags_no_longer_wished_for(client, coffee):
    a, b = (make_bag(client, coffee)['id'] for _ in range(2))
    client.post(f'/api/bags/{a}/transition', json={'to': 'ordered'})
    resp = client.put('/api/bags/wishlist-order', json={'bag_ids': [a, b]})
    assert resp.status_code == 200 and resp.json['bag_ids'] == [b]


def test_wishlist_order_rejects_bad_input_and_other_users(client, other_client, coffee):
    mine = make_bag(client, coffee)['id']
    theirs = make_bag(other_client, coffee)['id']
    url = '/api/bags/wishlist-order'
    for body in ({}, {'bag_ids': 'x'}, {'bag_ids': ['1']}, {'bag_ids': [mine, mine]}):
        assert client.put(url, json=body).status_code == 400
    assert client.put(url, json={'bag_ids': [mine, theirs]}).status_code == 404
    assert _wishlist_ranks(client) == {mine: None}
    assert _wishlist_ranks(other_client) == {theirs: None}


def test_lists_do_not_read_photos(client, coffee):
    """Loading every photo for each list request ran the server out of memory."""
    from sqlalchemy import event
    from api.models import Beverage, db
    client.post('/api/bags', json={'beverage_id': coffee, 'status': 'open', 'weight_g': 340})
    with client.application.app_context():
        db.session.get(Beverage, coffee).image = b'\xff\xd8photo'
        db.session.commit()
        engine = db.engine
    seen = []

    def record(conn, cursor, statement, *args):
        seen.append(statement)
    event.listen(engine, 'before_cursor_execute', record)
    try:
        assert client.get('/api/beverages').status_code == 200
        assert client.get('/api/bags').get_json()[0]['beverage']['has_image'] is True
    finally:
        event.remove(engine, 'before_cursor_execute', record)
    assert seen and not any('beverage_image' in s for s in seen)
    assert client.get(f'/api/beverages/{coffee}/image').data == b'\xff\xd8photo'


def test_replace_photo(client, coffee):
    import io
    from PIL import Image

    def photo(size):
        out = io.BytesIO()
        Image.new('RGB', (size, size), 'red').save(out, 'JPEG')
        return out.getvalue()

    def put(data, beverage_id=coffee):
        return client.put(f'/api/beverages/{beverage_id}/image', data={'image': (io.BytesIO(data), 'photo.jpg')})

    bag = client.post('/api/bags', json={'beverage_id': coffee, 'status': 'open'}).get_json()
    assert bag['beverage']['has_image'] is False
    versions = set()
    for data in (photo(20), photo(400)):
        assert put(data).status_code == 200
        beverage = client.get(f"/api/bags/{bag['id']}").get_json()['beverage']
        assert beverage['has_image'] is True
        versions.add(beverage['image_version'])
        assert client.get(f'/api/beverages/{coffee}/image').data == data
    assert len(versions) == 2  # so browsers fetch the new one
    assert put(b'<svg onload="x()"/>').status_code == 400
    assert put(b'').status_code == 400
    assert put(photo(20), 99999).status_code == 404
    assert client.get(f'/api/beverages/{coffee}/image').data == photo(400)
