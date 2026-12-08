import json
import socket

import pytest

from api import safe_fetch, scrape
from api.scrape import extract, page_from_html, parse_labeled_fields, parse_size_grams

BEANZ_HTML = """<html><head>
<title>San Antonio Huista - Guatemala Subscription | Panther | Beanz</title>
<meta property="og:title" content="San Antonio Huista - Guatemala Subscription | Panther | Beanz">
<meta property="og:image" content="https://assets.beanz.com/x/panther-12oz.png?pdp">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product","name":"San Antonio Huista - Guatemala",
 "brand":{"@type":"Thing","name":"panther"},"offers":[{"@type":"Offer","price":"24.00","priceCurrency":"USD"}]}</script>
<script id="__NEXT_DATA__" type="application/json">%s</script>
</head><body><nav>Single Origin</nav></body></html>""" % json.dumps({"props": {"pageProps": {"pdpData": {
    "productAttributes": {
        "name": "San Antonio Huista - Guatemala", "roasterName": "panther", "vendorName": "Panther",
        "PDP_IMG_PATH": "https://assets.beanz.com/x/panther-12oz.png?pdp", "productPrice": "24",
        "productDescriptions": "This medium roast single-origin filter coffee carries rich undertones of chocolate.",
        "WEB_COUNTRY": "Guatemala", "WEB_PROCESS_OPTION": "Washed", "WEB_ROASTLEVEL": "Medium Roast",
        "WEB_VARIETAL": "Bourbon",
        "WEB_ROASTERNOTES": "When we sip this we taste chocolate fudge up front and blackberry in the finish.",
        "WEB_TASTING_NOTES": "Chocolate Fudge, Hazelnut, Blackberry",
    },
    "mainSkuData": {"MBZ00180026012OZ": {"WEIGHT_IN_GRAMS": 340.194, "price": "24"}},
}}}})


def test_beanz_extraction():
    page = page_from_html('https://www.beanz.com/en-us/coffee/roasters/panther/x-00180026', BEANZ_HTML)
    result = extract(page)
    assert result['source'] == 'beanz'
    bev = result['beverage']
    assert bev['brand'] == 'Panther'
    assert bev['name'] == 'San Antonio Huista - Guatemala'
    assert bev['image_url'].startswith('https://assets.beanz.com/')
    assert bev['details'] == {
        'origin': 'Guatemala', 'varietal': 'Bourbon', 'process': 'Washed',
        'roast_level': 'Medium Roast', 'tasting_notes': 'Chocolate Fudge, Hazelnut, Blackberry',
    }
    assert result['bag'] == {
        'vendor': 'Beanz', 'url': 'https://www.beanz.com/en-us/coffee/roasters/panther/x-00180026',
        'price': 24.0, 'weight_g': 340,
    }


SHOPIFY_PRODUCT = {
    "title": "Repose Decaf",
    "vendor": "Methodical Coffee",
    "featured_image": "//methodicalcoffee.com/cdn/shop/files/repose.png",
    "description": "<p>A sweet, comforting decaf.</p><p><strong>Origin:</strong> Huila, Colombia</p>"
                   "<p><strong>Process:</strong> Sugarcane EA</p><p><strong>Varietal:</strong> Caturra, Castillo</p>"
                   "<p>Tasting Notes: Milk chocolate, brown sugar, red apple</p>",
    "variants": [
        {"title": "12 oz / Whole Bean", "price": 1950, "weight": 340, "available": True},
        {"title": "12 oz / Ground", "price": 1950, "weight": 340, "available": True},
        {"title": "2 lb / Whole Bean", "price": 4800, "weight": 907, "available": False},
    ],
}


def test_shopify_extraction():
    page = {'url': 'https://methodicalcoffee.com/products/repose-decaf', 'shopify': SHOPIFY_PRODUCT,
            'meta': {'og:site_name': 'Methodical Coffee'}}
    result = extract(page)
    assert result['source'] == 'shopify'
    bev = result['beverage']
    assert bev['brand'] == 'Methodical Coffee'
    assert bev['name'] == 'Repose Decaf'
    assert bev['image_url'] == 'https://methodicalcoffee.com/cdn/shop/files/repose.png'
    assert bev['details'] == {
        'origin': 'Huila, Colombia', 'process': 'Sugarcane EA', 'varietal': 'Caturra, Castillo',
        'tasting_notes': 'Milk chocolate, brown sugar, red apple',
    }
    # Grind variants of the same size collapse; first available is chosen.
    assert [(v['weight_g'], v['price']) for v in result['variants']] == [(340, 19.5), (907, 48.0)]
    assert result['bag']['price'] == 19.5
    assert result['bag']['weight_g'] == 340
    assert result['bag']['vendor'] == 'Methodical Coffee'


GENERIC_HTML = """<html><head><title>The Future Cherry Cobbler | Black &amp; White Coffee Roasters</title>
<meta property="og:site_name" content="Black &amp; White Coffee Roasters">
<meta property="og:image" content="https://example.com/cobbler.jpg">
<script type="application/ld+json">{"@context":"https://schema.org","@graph":[
  {"@type":"Organization","name":"Black & White"},
  {"@type":"Product","name":"The Future Cherry Cobbler | Black & White Coffee Roasters",
   "description":"A co-ferment that tastes like dessert.",
   "offers":{"@type":"Offer","price":"26.00","name":"10 oz"}}]}</script>
</head><body>
<ul class="menu"><li>Single Origin</li><li>Notes from the roastery</li></ul>
<dl><dt>Origin</dt><dd>Colombia</dd><dt>Producer</dt><dd>Wilton Benitez</dd>
<dt>Variety</dt><dd>Castillo</dd><dt>Process</dt><dd>Thermal shock, cherry co-ferment</dd></dl>
<div><span>Roast:</span> <span>Light</span></div>
<p>Tasting notes:</p><p>Cherry pie, vanilla, cinnamon</p>
</body></html>"""


def test_generic_jsonld_and_labels():
    page = page_from_html('https://www.blackwhiteroasters.com/products/r-the-future-cherry-cobbler', GENERIC_HTML)
    result = extract(page)
    bev = result['beverage']
    assert bev['name'] == 'The Future Cherry Cobbler'
    assert bev['brand'] == 'Black & White Coffee Roasters'
    assert bev['image_url'] == 'https://example.com/cobbler.jpg'
    assert bev['details'] == {
        'origin': 'Colombia', 'varietal': 'Castillo', 'process': 'Thermal shock, cherry co-ferment',
        'roast_level': 'Light', 'tasting_notes': 'Cherry pie, vanilla, cinnamon',
    }
    assert result['bag']['price'] == 26.0
    assert result['bag']['weight_g'] == 283


@pytest.mark.parametrize('text,grams', [
    ('12 oz / Whole Bean', 340), ('2lb', 907), ('250g', 250), ('1 kg bag', 1000), ('Whole Bean', None),
])
def test_parse_size(text, grams):
    assert parse_size_grams(text) == grams


def test_labels_ignore_unlabeled_menu_text():
    assert parse_labeled_fields('Shop\nSingle Origin\nBlends\nNotes from us') == {}


def _resolve_to(monkeypatch, address):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda host, port: [(None, None, None, '', (address, 0))])


@pytest.mark.parametrize('address', ['127.0.0.1', '10.0.0.5', '192.168.20.100', '169.254.169.254', '100.64.0.1', '::1'])
def test_safe_fetch_blocks_private_addresses(monkeypatch, address):
    _resolve_to(monkeypatch, address)
    with pytest.raises(safe_fetch.FetchError, match='private or local'):
        safe_fetch.safe_get('http://internal.example/', max_bytes=1000)


@pytest.mark.parametrize('url', ['file:///etc/passwd', 'ftp://example.com/x', 'http://example.com:8080/'])
def test_safe_fetch_rejects_schemes_and_ports(url):
    with pytest.raises(safe_fetch.FetchError):
        safe_fetch.safe_get(url, max_bytes=1000)


class FakeResponse:
    def __init__(self, status, body, url, content_type='text/html'):
        self.status_code = status
        self.content = body.encode()
        self.text = body
        self.url = url
        self.headers = {'Content-Type': content_type}

    def json(self):
        return json.loads(self.text)


def test_scrape_endpoint_fetches_and_matches_existing(client, coffee, monkeypatch):
    shopify_page = "<html><head><script src='https://cdn.shopify.com/x.js'></script></head><body></body></html>"

    def fake_get(url, **kwargs):
        if url.endswith('.js'):
            return FakeResponse(200, json.dumps({**SHOPIFY_PRODUCT, 'vendor': 'Methodical'}), url, 'application/json')
        return FakeResponse(200, shopify_page, url)

    monkeypatch.setattr(scrape, 'safe_get', fake_get)
    resp = client.post('/api/scrape', json={'url': 'methodicalcoffee.com/products/repose-decaf'})
    assert resp.status_code == 200, resp.json
    assert resp.json['source'] == 'shopify'
    assert resp.json['blocked'] is False
    assert resp.json['bag']['url'] == 'https://methodicalcoffee.com/products/repose-decaf'
    # The `coffee` fixture is Methodical — Repose Decaf.
    assert resp.json['match']['beverage_id'] == coffee


def test_scrape_endpoint_reports_bot_check(client, monkeypatch):
    challenge = '<html><head><title>Verifying your connection...</title></head></html>'
    monkeypatch.setattr(scrape, 'safe_get', lambda url, **kw: FakeResponse(403, challenge, url))
    resp = client.post('/api/scrape', json={'url': 'https://www.blackwhiteroasters.com/products/x'})
    assert resp.status_code == 200
    assert resp.json['blocked'] is True
    assert 'bookmarklet' in resp.json['message']


def test_scrape_endpoint_accepts_client_collected_page(client, monkeypatch):
    def no_fetch(*args, **kwargs):
        raise AssertionError('should not fetch when the page is supplied')

    monkeypatch.setattr(scrape, 'safe_get', no_fetch)
    resp = client.post('/api/scrape', json={
        'url': 'https://methodicalcoffee.com/products/repose-decaf',
        'page': {'shopify': SHOPIFY_PRODUCT, 'meta': {'og:site_name': 'Methodical Coffee'}, 'ld': 'not-a-list'},
    })
    assert resp.status_code == 200
    assert resp.json['beverage']['name'] == 'Repose Decaf'
    assert resp.json['bag']['weight_g'] == 340


def test_scrape_requires_login(app):
    assert app.test_client().post('/api/scrape', json={'url': 'https://example.com'}).status_code == 401


def test_add_beverage_image_url_blocks_private_address(client, monkeypatch):
    _resolve_to(monkeypatch, '10.1.2.3')
    resp = client.post('/api/beverages', data={
        'type': 'coffee', 'brand': 'A', 'name': 'B', 'image_url': 'http://internal.example/x.png',
    })
    assert resp.status_code == 400
    assert 'private or local' in resp.json['message']


def test_pipe_separated_spec_rows():
    text = 'Countries of Origin | Colombia | Ethiopia | Costa Rica\nProcesses | Thermal Shock | Natural\nVariety | Various'
    assert parse_labeled_fields(text) == {
        'origin': 'Colombia, Ethiopia, Costa Rica', 'process': 'Thermal Shock, Natural', 'varietal': 'Various',
    }
