"""Best-effort beverage details from a product page URL.

Extraction works on a small normalized "page" dict so the same logic serves
two sources: pages fetched server-side here, and data a bookmarklet / iOS
Shortcut collected in the user's own browser (for roasters whose bot
protection blocks server fetches). Page dict keys, all optional:

    url           the product page URL
    title         <title> text
    meta          {"og:title": ..., "og:image": ..., "product:price:amount": ...}
    ld            list of JSON-LD objects found on the page
    beanz         Beanz's Next.js pdpData ({"productAttributes", "mainSkuData"})
    shopify       Shopify product JSON from /products/<handle>.js
    text          visible page text, newline-separated
"""
import html
import json
import re
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlunsplit

from flask import Blueprint, jsonify, request
from flask_login import login_required

from .models import BEVERAGE_TYPES, Bag, Beverage
from .safe_fetch import FetchError, safe_get

scrape_bp = Blueprint('scrape', __name__, url_prefix='/api')

MAX_PAGE_BYTES = 4 * 1024 * 1024
MAX_TEXT_CHARS = 40_000
MAX_JSON_CHARS = 300_000
GRAMS_PER_OZ = 28.3495


# --- HTML → page -----------------------------------------------------------

_BLOCK_TAGS = {
    'p', 'div', 'br', 'li', 'tr', 'td', 'th', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'section', 'article', 'dt', 'dd', 'ul', 'ol', 'table',
}
# Inline tags get a space so adjacent cells like <span>Origin</span><span>Peru</span>
# don't run together.
_INLINE_TAGS = {'span', 'strong', 'b', 'em', 'i', 'a', 'label'}


class _PageParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.meta = {}
        self.scripts = []  # (attrs, text)
        self.title = ''
        self.text_parts = []
        self._script_attrs = None
        self._script_text = []
        self._skip_depth = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta':
            key = attrs.get('property') or attrs.get('name') or attrs.get('itemprop')
            if key and attrs.get('content') is not None:
                self.meta.setdefault(key.lower(), attrs['content'])
        elif tag == 'script':
            self._script_attrs = attrs
            self._script_text = []
        elif tag in ('style', 'noscript', 'svg', 'template'):
            self._skip_depth += 1
        elif tag == 'title':
            self._in_title = True
        if tag in _BLOCK_TAGS:
            self.text_parts.append('\n')
        elif tag in _INLINE_TAGS:
            self.text_parts.append(' ')

    def handle_endtag(self, tag):
        if tag == 'script' and self._script_attrs is not None:
            self.scripts.append((self._script_attrs, ''.join(self._script_text)))
            self._script_attrs = None
        elif tag in ('style', 'noscript', 'svg', 'template'):
            self._skip_depth = max(0, self._skip_depth - 1)
        elif tag == 'title':
            self._in_title = False
        if tag in _BLOCK_TAGS:
            self.text_parts.append('\n')

    def handle_data(self, data):
        if self._script_attrs is not None:
            self._script_text.append(data)
        elif self._in_title:
            self.title += data
        elif not self._skip_depth:
            self.text_parts.append(data)


def _clean_text(text: str) -> str:
    lines = (re.sub(r'[ \t ]+', ' ', line).strip() for line in text.splitlines())
    return '\n'.join(line for line in lines if line)[:MAX_TEXT_CHARS]


def html_to_text(fragment: str) -> str:
    parser = _PageParser()
    parser.feed(fragment or '')
    return _clean_text(''.join(parser.text_parts))


def _flatten_ld(data):
    """JSON-LD may be an object, a list, or an @graph container."""
    if isinstance(data, list):
        for item in data:
            yield from _flatten_ld(item)
    elif isinstance(data, dict):
        if '@graph' in data:
            yield from _flatten_ld(data['@graph'])
        else:
            yield data


def page_from_html(url: str, body: str) -> dict:
    parser = _PageParser()
    parser.feed(body)
    page = {
        'url': url,
        'title': parser.title.strip(),
        'meta': parser.meta,
        'ld': [],
        'text': _clean_text(''.join(parser.text_parts)),
    }
    for attrs, text in parser.scripts:
        script_type = (attrs.get('type') or '').lower()
        if script_type == 'application/ld+json':
            try:
                page['ld'].extend(_flatten_ld(json.loads(text)))
            except ValueError:
                continue
        elif attrs.get('id') == '__NEXT_DATA__':
            try:
                pdp = json.loads(text)['props']['pageProps']['pdpData']
                page['beanz'] = {
                    'productAttributes': pdp.get('productAttributes') or {},
                    'mainSkuData': pdp.get('mainSkuData') or {},
                }
            except (ValueError, KeyError, TypeError):
                continue
    return page


# --- extraction ------------------------------------------------------------

# Spec labels roasters use, mapped to our coffee fields. Matched at the start
# of a line, followed by ":" (or on its own line, with the value on the next).
_LABELS = [
    ('origin', r'origins?|countr(?:y|ies)(?: of origin)?'),
    ('region', r'regions?'),
    ('varietal', r'varietals?|variet(?:y|ies)|cultivars?'),
    ('process', r'process(?:es|ing)?(?: method)?'),
    ('roast_level', r'roast(?: level| profile)?'),
    ('tasting_notes', r'tasting notes|flavou?r notes|cup notes|we taste|notes of|notes'),
]
_LABEL_PATTERNS = [
    (field, re.compile(rf'^(?:{pattern})\s*[:\-–—|]\s*(.+)$', re.IGNORECASE))
    for field, pattern in _LABELS
]
# A label on its own line with the value on the next. Distinctive labels may
# omit the colon; generic ones ("Roast", "Notes") need it to count.
_STANDALONE_LABELS = [
    (field, re.compile(
        rf'^(?:{pattern})\s*{":?" if field in ("origin", "region", "varietal", "process") else ":"}$',
        re.IGNORECASE,
    ))
    for field, pattern in _LABELS
]


def parse_labeled_fields(text: str) -> dict:
    found = {}
    lines = [line.strip() for line in (text or '').splitlines() if line.strip()]
    for i, line in enumerate(lines):
        if len(line) > 200:
            continue
        for field, pattern in _LABEL_PATTERNS:
            if field in found:
                continue
            match = pattern.match(line)
            if match and match.group(1).strip():
                # Spec tables often list several values: "Colombia | Ethiopia".
                value = re.sub(r'\s*\|\s*', ', ', match.group(1).strip()).strip(', ')
                found[field] = value.rstrip('.')
                break
        else:
            for field, pattern in _STANDALONE_LABELS:
                if field in found or not pattern.match(line) or i + 1 >= len(lines):
                    continue
                value = lines[i + 1]
                if len(value) <= 80 and not any(p.match(value) for _, p in _STANDALONE_LABELS):
                    found[field] = value.rstrip('.')
                break
    if found.get('region') and found.get('origin') and found['region'].lower() not in found['origin'].lower():
        found['origin'] = f"{found['region']}, {found['origin']}"
    elif found.get('region') and not found.get('origin'):
        found['origin'] = found['region']
    found.pop('region', None)
    return found


_SIZE_RE = re.compile(r'(\d+(?:\.\d+)?)\s*(kg|g|grams?|oz|ounces?|lbs?|pounds?)\b', re.IGNORECASE)


def parse_size_grams(text: str):
    match = _SIZE_RE.search(text or '')
    if not match:
        return None
    amount, unit = float(match.group(1)), match.group(2).lower()
    if unit == 'kg':
        grams = amount * 1000
    elif unit.startswith('g'):
        grams = amount
    elif unit.startswith(('oz', 'ounce')):
        grams = amount * GRAMS_PER_OZ
    else:
        grams = amount * 453.592
    return round(grams)


def _price(value):
    try:
        return round(float(str(value).replace('$', '').replace(',', '')), 2)
    except (TypeError, ValueError):
        return None


def _absolute(url):
    if isinstance(url, str) and url.startswith('//'):
        return 'https:' + url
    return url if isinstance(url, str) and url.startswith(('http://', 'https://')) else None


def _first_image(value):
    if isinstance(value, str):
        return _absolute(value)
    if isinstance(value, list):
        for item in value:
            if image := _first_image(item):
                return image
    if isinstance(value, dict):
        return _absolute(value.get('url') or value.get('contentUrl'))
    return None


def _ld_product(page):
    for item in page.get('ld') or []:
        types = item.get('@type')
        types = types if isinstance(types, list) else [types]
        if 'Product' in types or 'ProductGroup' in types:
            return item
    return None


def _strip_site_suffix(name, *site_names):
    if not name:
        return name
    for sep in (' | ', ' – ', ' — ', ' - '):
        if sep in name:
            head, tail = name.rsplit(sep, 1)
            if any(s and tail.strip().lower() == s.strip().lower() for s in site_names):
                return _strip_site_suffix(head.strip(), *site_names)
    return name.strip()


def _variants_from_shopify(product):
    variants = []
    seen = set()
    for variant in product.get('variants') or []:
        title = variant.get('title') or ''
        weight = parse_size_grams(title) or (variant.get('weight') or variant.get('grams') or None)
        price = variant.get('price')
        # The AJAX .js endpoint gives prices in cents; the .json one in dollars.
        if isinstance(price, int):
            price = price / 100
        price = _price(price)
        key = (weight, price)
        if key in seen:
            continue
        seen.add(key)
        variants.append({
            'title': title if title != 'Default Title' else '',
            'price': price,
            'weight_g': weight,
            'available': variant.get('available', True),
        })
    return variants


def _variants_from_ld(product):
    offers = product.get('offers') or []
    offers = offers if isinstance(offers, list) else [offers]
    variants = []
    for offer in offers:
        if not isinstance(offer, dict):
            continue
        if offer.get('@type') == 'AggregateOffer':
            low = _price(offer.get('lowPrice'))
            if low is not None:
                variants.append({'title': '', 'price': low, 'weight_g': None, 'available': True})
            continue
        title = offer.get('name') or ''
        variants.append({
            'title': title,
            'price': _price(offer.get('price')),
            'weight_g': parse_size_grams(title) or parse_size_grams(offer.get('sku') or ''),
            'available': 'OutOfStock' not in str(offer.get('availability', '')),
        })
    return variants


def extract(page: dict) -> dict:
    """Turns a page dict into suggested beverage and bag fields."""
    url = page.get('url') or ''
    meta = {k.lower(): v for k, v in (page.get('meta') or {}).items()}
    site_name = meta.get('og:site_name')
    host = urlsplit(url).hostname or ''
    ld = _ld_product(page) or {}
    shopify = page.get('shopify') or {}
    beanz = page.get('beanz') or {}
    attrs = beanz.get('productAttributes') or {}

    details = {}
    brand = name = description = image = None
    variants = []
    source = 'html'

    if attrs:
        source = 'beanz'
        brand = attrs.get('vendorName') or (attrs.get('roasterName') or '').title() or None
        name = attrs.get('name')
        description = attrs.get('productDescriptions')
        image = _absolute(attrs.get('PDP_IMG_PATH'))
        details = {
            'origin': attrs.get('WEB_COUNTRY'),
            'varietal': attrs.get('WEB_VARIETAL'),
            'process': attrs.get('WEB_PROCESS_OPTION'),
            'roast_level': attrs.get('WEB_ROASTLEVEL'),
            # WEB_TASTING_NOTES is the short list ("Blueberry, Cocoa Nib, Strawberry");
            # WEB_ROASTERNOTES is the roaster's paragraph, used only when there's no list.
            'tasting_notes': attrs.get('WEB_TASTING_NOTES') or attrs.get('WEB_ROASTERNOTES'),
        }
        for sku in (beanz.get('mainSkuData') or {}).values():
            if isinstance(sku, dict):
                variants.append({
                    'title': '',
                    'price': _price(sku.get('price') or attrs.get('productPrice')),
                    'weight_g': round(sku['WEIGHT_IN_GRAMS']) if sku.get('WEIGHT_IN_GRAMS') else None,
                    'available': True,
                })
        if not variants and attrs.get('productPrice'):
            variants.append({'title': '', 'price': _price(attrs['productPrice']), 'weight_g': None, 'available': True})
    elif shopify:
        source = 'shopify'
        brand = shopify.get('vendor')
        name = shopify.get('title')
        description = html_to_text(shopify.get('description') or shopify.get('body_html') or '')
        image = _first_image(shopify.get('featured_image') or shopify.get('images') or shopify.get('image'))
        variants = _variants_from_shopify(shopify)

    ld_brand = ld.get('brand')
    if isinstance(ld_brand, dict):
        ld_brand = ld_brand.get('name')
    brand = brand or ld_brand or meta.get('product:brand') or site_name
    name = name or ld.get('name') or meta.get('og:title') or page.get('title')
    name = _strip_site_suffix(html.unescape(name or ''), site_name, brand, host)
    description = description or ld.get('description') or meta.get('og:description') or meta.get('description')
    if description:
        description = html_to_text(description) if '<' in description else description.strip()
    image = image or _first_image(ld.get('image')) or _absolute(meta.get('og:image'))
    if not variants and ld:
        variants = _variants_from_ld(ld)
    if not variants and (meta.get('product:price:amount') or meta.get('og:price:amount')):
        variants = [{
            'title': '',
            'price': _price(meta.get('product:price:amount') or meta.get('og:price:amount')),
            'weight_g': None,
            'available': True,
        }]

    # Fill anything still missing from "Origin: …" style labels: the product
    # description first, then the rest of the page.
    for text in (description, page.get('text')):
        missing = [f for f in ('origin', 'varietal', 'process', 'roast_level', 'tasting_notes') if not details.get(f)]
        if not missing or not text:
            continue
        labeled = parse_labeled_fields(text)
        for field in missing:
            if labeled.get(field):
                details[field] = labeled[field]

    details = {k: v.strip() for k, v in details.items() if isinstance(v, str) and v.strip()}
    if description and len(description) > 2000:
        description = description[:2000].rsplit(' ', 1)[0] + '…'

    variants = [v for v in variants if v.get('price') is not None or v.get('weight_g')]
    chosen = next((v for v in variants if v.get('available')), variants[0] if variants else None)
    if source == 'beanz':
        vendor = 'Beanz'
    else:
        vendor = site_name or brand

    return {
        'source': source,
        'beverage': {
            'brand': (brand or '').strip() or None,
            'name': name or None,
            'description': description or None,
            'image_url': image,
            'details': details,
        },
        'variants': variants,
        'bag': {
            'vendor': vendor,
            'url': url or None,
            'price': chosen.get('price') if chosen else None,
            'weight_g': chosen.get('weight_g') if chosen else None,
        },
    }


# --- fetching --------------------------------------------------------------

_CHALLENGE_MARKERS = ('verifying your connection', 'just a moment', 'attention required', 'access denied')


def _shopify_product_json_url(url):
    parts = urlsplit(url)
    match = re.search(r'/products/([^/?#]+)', parts.path)
    if not match:
        return None
    return urlunsplit((parts.scheme, parts.netloc, f'/products/{match.group(1)}.js', '', ''))


class Blocked(Exception):
    pass


def fetch_page(url: str) -> dict:
    """Fetches a product page into a page dict. Raises Blocked when the site
    answers with a bot check instead of the page."""
    response = safe_get(url, max_bytes=MAX_PAGE_BYTES, accept='text/html,application/xhtml+xml')
    body = response.text if response.content else ''
    if response.status_code in (403, 429, 503) or any(m in body[:5000].lower() for m in _CHALLENGE_MARKERS):
        raise Blocked()
    if response.status_code >= 400:
        raise FetchError(f"The page returned HTTP {response.status_code}.")
    page = page_from_html(response.url, body)

    # Shopify stores expose clean product JSON next to the page.
    is_shopify = 'shopify' in body[:200_000].lower() or 'cdn.shopify.com' in body
    if is_shopify and (json_url := _shopify_product_json_url(response.url)):
        try:
            product = safe_get(json_url, max_bytes=MAX_PAGE_BYTES, accept='application/json')
            if product.status_code == 200:
                page['shopify'] = product.json()
        except (FetchError, ValueError):
            pass
    return page


def _norm(value):
    return re.sub(r'[^a-z0-9]', '', (value or '').lower())


_ABV = re.compile(r'(?:\babv\b|\balc(?:ohol)?\b)[^\d%\n]{0,20}(\d{1,2}(?:\.\d+)?)\s*%'
                  r'|(\d{1,2}(?:\.\d+)?)\s*%\s*(?:abv\b|alc\b|alcohol\b)', re.IGNORECASE)


_PROOF = re.compile(r'(\d{2,3}(?:\.\d+)?)[\s-]*proof\b|\bproof\b\s*:?\s*(\d{2,3}(?:\.\d+)?)', re.IGNORECASE)


def _find_abv(texts):
    """The ABV a page states, or half its (US) proof if it only gives that."""
    for pattern, divisor in ((_ABV, 1), (_PROOF, 2)):
        for text in texts:
            if match := pattern.search(text or ''):
                abv = float(match.group(1) or match.group(2)) / divisor
                if abv <= 100:
                    return abv
    return None


def for_other_type(result, page):
    """Extraction looks for coffee details (origin, bag weight…). For cider and
    whiskey keep only what's general, plus the ABV if the page states it."""
    abv = _find_abv((result['beverage']['name'], result['beverage']['description'], page.get('text')))
    result['beverage']['details'] = {} if abv is None else {'abv': abv}
    result['bag'].pop('weight_g', None)
    result['variants'] = [
        {**v, 'weight_g': None} for v in result['variants'] if v.get('price') is not None
    ]
    return result


def find_match(url, brand, name, beverage_type='coffee'):
    """An existing beverage this page is probably for (a reorder)."""
    if url:
        # Bags are per user, but what they hold is shared, so anyone's
        # earlier bag from this URL identifies it.
        bag = Bag.query.join(Bag.beverage).filter(Bag.url == url, Beverage.type == beverage_type).order_by(Bag.id.desc()).first()
        if bag:
            return bag.beverage
    if brand and name:
        for beverage in BEVERAGE_TYPES[beverage_type].query.all():
            if _norm(beverage.brand) == _norm(brand) and _norm(beverage.name) == _norm(name):
                return beverage
    return None


def _sanitize_client_page(raw, url):
    """Pages collected by the bookmarklet come from the client; keep only the
    expected shapes and bound their size."""
    if not isinstance(raw, dict):
        return {'url': url}
    page = {'url': url}
    if isinstance(raw.get('title'), str):
        page['title'] = raw['title'][:500]
    if isinstance(raw.get('meta'), dict):
        page['meta'] = {
            str(k)[:100]: str(v)[:5000] for k, v in list(raw['meta'].items())[:200] if isinstance(v, (str, int, float))
        }
    for key in ('ld', 'beanz', 'shopify'):
        value = raw.get(key)
        if value is not None and len(json.dumps(value)) <= MAX_JSON_CHARS:
            page[key] = value
    if isinstance(page.get('ld'), list):
        page['ld'] = [item for item in _flatten_ld(page['ld'])]
    else:
        page.pop('ld', None)
    for key in ('beanz', 'shopify'):
        if key in page and not isinstance(page[key], dict):
            page.pop(key)
    if isinstance(raw.get('text'), str):
        page['text'] = _clean_text(raw['text'])
    return page


@scrape_bp.route('/scrape', methods=['POST'])
@login_required
def scrape():
    data = request.get_json(silent=True) or {}
    url = (data.get('url') or '').strip()
    if url and not re.match(r'^https?://', url, re.IGNORECASE):
        url = 'https://' + url
    if not url and not data.get('page'):
        return jsonify({"message": "A product URL is required."}), 400

    beverage_type = data.get('type') or 'coffee'
    if beverage_type not in BEVERAGE_TYPES:
        return jsonify({"message": f"Invalid type: {beverage_type!r}"}), 400

    blocked = False
    message = None
    if data.get('page') is not None:
        page = _sanitize_client_page(data['page'], url)
    else:
        try:
            page = fetch_page(url)
        except Blocked:
            blocked = True
            message = ("This site blocked the automatic lookup. Use the Cask & Cup "
                       "bookmarklet or Shortcut from the product page, or fill in the details below.")
            page = {'url': url}
        except FetchError as e:
            return jsonify({"message": str(e)}), 400

    result = extract(page)
    if beverage_type != 'coffee':
        for_other_type(result, page)
    result['blocked'] = blocked
    result['message'] = message
    match = find_match(url, result['beverage']['brand'], result['beverage']['name'], beverage_type)
    result['match'] = (
        {"beverage_id": match.id, "brand": match.brand, "name": match.name} if match else None
    )
    return jsonify(result)
