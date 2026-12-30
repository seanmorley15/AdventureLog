"""
``requests.get`` and ``requests.post`` over a connection that stays open for the next request.

Opening a secure connection to a far server takes longer than its answer. Looking up one place asks
the same few servers several times, so only the first request pays for it.
"""

import time
from http.cookiejar import DefaultCookiePolicy
from typing import Dict, Tuple
from urllib.parse import urlsplit

import requests
from urllib3.exceptions import ProtocolError

# A server unused for longer may have dropped its connections without a word, and a request would hang.
IDLE_SECONDS = 30

_sessions: Dict[str, Tuple[requests.Session, float]] = {}


def _session(url: str) -> requests.Session:
    """The session of this server, shared by all threads: nothing in it changes between requests."""
    host = urlsplit(url).netloc
    now = time.monotonic()
    for other, (_, used) in list(_sessions.items()):
        if now - used > IDLE_SECONDS:
            _sessions.pop(other, None)
    session, _ = _sessions.get(host, (None, 0))
    if session is None:
        session = requests.Session()
        # No server may recognize one person's request by the last one's.
        session.cookies.set_policy(DefaultCookiePolicy(allowed_domains=[]))
    _sessions[host] = (session, now)
    return session


def _request(method: str, url: str, **kwargs) -> requests.Response:
    try:
        return _session(url).request(method, url, **kwargs)
    except requests.ConnectionError as error:
        # The server closed the kept connection just as it was used again: ask once more on a new one.
        if not (error.args and isinstance(error.args[0], ProtocolError)):
            raise
        return requests.request(method, url, **kwargs)


def get(url: str, **kwargs) -> requests.Response:
    return _request('GET', url, **kwargs)


def post(url: str, **kwargs) -> requests.Response:
    return _request('POST', url, **kwargs)
