from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from unittest.mock import patch

import requests
from django.test import SimpleTestCase

from core import http


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def do_GET(self):
        self.server.seen.append((self.client_address, self.headers.get('Cookie')))
        if len(self.server.seen) in self.server.drops:
            self.close_connection = True
            return
        self.send_response(200)
        self.send_header('Set-Cookie', 'who=someone; Path=/')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def log_message(self, *args):
        pass


class KeptConnectionTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(patch.dict(http._sessions, clear=True))
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        self.server.seen = []
        self.server.drops = ()
        self.addCleanup(self.server.server_close)
        Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}/'

    def connections(self):
        return {address for address, _ in self.server.seen}

    def test_the_next_request_uses_the_same_connection(self):
        http.get(self.url)
        http.get(self.url)
        self.assertEqual((len(self.server.seen), len(self.connections())), (2, 1))

    def test_one_that_was_idle_is_not_used_again(self):
        http.get(self.url)
        with patch.object(http, 'IDLE_SECONDS', -1):
            http.get(self.url)
        self.assertEqual(len(self.connections()), 2)

    def test_no_cookie_is_sent_back(self):
        http.get(self.url)
        http.get(self.url)
        self.assertEqual([cookie for _, cookie in self.server.seen], [None, None])

    def test_a_connection_closed_as_it_is_used_again_is_replaced_once(self):
        self.server.drops = (2, 4, 5)
        http.get(self.url)
        self.assertEqual(http.get(self.url).status_code, 200)
        with self.assertRaises(requests.ConnectionError):
            http.get(self.url)
        self.assertEqual(len(self.server.seen), 5)
