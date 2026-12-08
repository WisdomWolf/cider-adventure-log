"""Fetching user-supplied URLs from inside the cluster without letting them
reach internal services (SSRF): only http(s) to public IPs on the default
ports, every redirect hop re-checked, with timeouts and a size cap.

Note: the hostname is resolved for the check and again by requests for the
connection, so a hostile DNS server could still swap the address in between
(DNS rebinding). That's an accepted risk here: the endpoints using this are
behind login and only household users have accounts."""
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import requests

USER_AGENT = 'CaskAndCup/1.0 (personal coffee tracker)'
CONNECT_TIMEOUT = 5
READ_TIMEOUT = 10
MAX_REDIRECTS = 5


class FetchError(Exception):
    """The URL couldn't be fetched; the message is safe to show the user."""


def _check_url(url: str) -> None:
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https'):
        raise FetchError("Only http and https links are supported.")
    if not parts.hostname:
        raise FetchError("That doesn't look like a valid link.")
    if parts.port not in (None, 80, 443):
        raise FetchError("Links with custom ports aren't supported.")
    try:
        infos = socket.getaddrinfo(parts.hostname, None)
    except socket.gaierror:
        raise FetchError(f"Couldn't find the site {parts.hostname}.")
    for info in infos:
        address = ipaddress.ip_address(info[4][0].split('%')[0])
        if not address.is_global:
            raise FetchError("That link points at a private or local address.")


def safe_get(url: str, *, max_bytes: int, accept: str = '*/*') -> requests.Response:
    """GETs a public URL, following redirects itself so each hop is checked.
    Returns the final response with `.content` capped at max_bytes."""
    session = requests.Session()
    headers = {'User-Agent': USER_AGENT, 'Accept': accept}
    for _ in range(MAX_REDIRECTS + 1):
        _check_url(url)
        try:
            response = session.get(
                url,
                headers=headers,
                allow_redirects=False,
                stream=True,
                timeout=(CONNECT_TIMEOUT, READ_TIMEOUT),
            )
        except requests.RequestException as e:
            raise FetchError(f"Couldn't reach the site ({type(e).__name__}).")
        if response.is_redirect and response.headers.get('Location'):
            url = urljoin(url, response.headers['Location'])
            response.close()
            continue
        body = b''
        for chunk in response.iter_content(64 * 1024):
            body += chunk
            if len(body) > max_bytes:
                response.close()
                raise FetchError("The page is too large to read.")
        response._content = body
        response.url = url
        return response
    raise FetchError("Too many redirects.")


MAX_IMAGE_BYTES = 8 * 1024 * 1024


def fetch_image(url: str) -> bytes:
    response = safe_get(url, max_bytes=MAX_IMAGE_BYTES, accept='image/*')
    if response.status_code != 200:
        raise FetchError(f"The image link returned HTTP {response.status_code}.")
    content_type = response.headers.get('Content-Type', '')
    if content_type and not content_type.startswith('image/'):
        raise FetchError("That link isn't an image.")
    if 'svg' in content_type:
        raise FetchError("SVG images aren't supported.")
    return response.content
