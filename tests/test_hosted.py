import base64
import threading
import unittest
from http.client import HTTPConnection

from learntrace.hosted import hosted_server


class HostedDemoTest(unittest.TestCase):
    # Test-only value. Deployed services need a generated random secret.
    password = 'unit-test-only-not-a-real-secret'
    origin = 'https://learntrace.invalid'

    def setUp(self):
        self.server = hosted_server(self.password, origin=self.origin)
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.start()
        self.auth = 'Basic ' + base64.b64encode(f'demo:{self.password}'.encode()).decode()

    def tearDown(self):
        self.server.shutdown()
        self.thread.join()
        self.server.server_close()

    def request(self, method, path, body=None, **headers):
        conn = HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            conn.request(method, path, body, headers)
            resp = conn.getresponse()
            return resp.status, resp.read().decode(), resp.getheader('WWW-Authenticate')
        finally:
            conn.close()

    def post(self, path, body, **headers):
        return self.request('POST', path, body, **{
            'Authorization': self.auth, 'Content-Type': 'application/json', 'X-Demo-Account': 'T01',
            'Origin': self.origin, **headers,
        })

    def test_login_gate_and_health(self):
        self.assertEqual(self.request('GET', '/healthz')[:2], (200, '{"status": "ok"}'))
        for method, path in [('GET', '/'), ('GET', '/app.js'), ('GET', '/api/demo/accounts'),
                             ('GET', '/api/research/export.csv'), ('POST', '/api/dev/reset')]:
            status, _, challenge = self.request(method, path)
            self.assertEqual(status, 401, path)
            self.assertIn('Basic', challenge)
        self.assertEqual(self.request('GET', '/', Authorization='Basic invalid')[0], 401)
        self.assertEqual(self.request('GET', '/', Authorization=self.auth)[0], 200)
        self.assertEqual(self.request('GET', '/api/demo/accounts', Authorization=self.auth)[0], 200)

    def test_hosted_mock_scenarios(self):
        confirmed = '{"map_ok":true,"closed_ok":true}'
        self.assertEqual(self.post('/api/teacher/quiz_confirm', confirmed)[:2], (200, '{"cards": 1}'))
        self.assertEqual(self.post('/api/dev/reset', '{"scenario":"B"}')[0], 200)
        self.assertEqual(self.post('/api/teacher/quiz_confirm', confirmed)[:2], (200, '{"cards": 0}'))

    def test_writes_validate_origin_and_size(self):
        self.assertEqual(self.post('/api/dev/reset', '{}', Origin='https://other.invalid')[0], 403)
        self.assertEqual(self.post('/api/dev/reset', '{}', **{'Sec-Fetch-Site': 'cross-site'})[0], 403)
        self.assertEqual(self.post('/api/dev/reset', '{}', **{'Content-Type': 'text/plain'})[0], 415)
        self.assertEqual(self.post('/api/dev/reset', '{}', **{'Content-Length': '65537'})[0], 413)


class HostedConfigTest(unittest.TestCase):
    def test_missing_or_short_password_fails_closed(self):
        for value in ('', 'short'):
            with self.assertRaises(ValueError):
                hosted_server(value)
