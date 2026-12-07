"""Password-gated, disposable hosting for the synthetic LearnTrace demo."""
import base64
import hmac
import os
import re
import tempfile
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit

from .server import App, make_handler


def hosted_server(password, host='127.0.0.1', port=0, origin=''):
    if not re.fullmatch(r'[!-~]{24,256}', password):
        raise ValueError('Set LT_DEMO_PASSWORD to a random value of at least 24 printable ASCII characters (no spaces).')
    origin = origin.rstrip('/')
    if origin:
        parts = urlsplit(origin)
        if parts.scheme not in {'https', 'http'} or not parts.netloc or parts.path or parts.query or parts.fragment or parts.username:
            raise ValueError('LT_DEMO_ORIGIN must be an origin such as https://example.com.')
    auth = b'Basic ' + base64.b64encode(f'demo:{password}'.encode('ascii'))
    data = tempfile.TemporaryDirectory(prefix='learntrace-demo-')
    try:
        app = App(data.name)
        app.reset('A')
        base = make_handler(app)

        class HostedHandler(base):
            timeout = 15

            def _dispatch(self, method):
                if method == 'GET' and self.path == '/healthz':
                    return self._send(200, {'status': 'ok'})
                supplied = self.headers.get('Authorization', '').encode('utf-8')
                if not hmac.compare_digest(supplied, auth):
                    return self._send(401, {'error': 'Demo login required.'},
                                      extra={'WWW-Authenticate': 'Basic realm="LearnTrace Demo"'})
                if method == 'POST':
                    request_origin = self.headers.get('Origin')
                    if self.headers.get('Sec-Fetch-Site') == 'cross-site' or (request_origin and request_origin != origin):
                        return self._send(403, {'error': 'Cross-origin writes are not allowed.'})
                    if self.headers.get_content_type() != 'application/json':
                        return self._send(415, {'error': 'Use application/json.'})
                    length = self.headers.get('Content-Length', '0')
                    if self.headers.get('Transfer-Encoding') or not re.fullmatch(r'[0-9]{1,7}', length):
                        return self._send(400, {'error': 'Invalid request length.'})
                    if int(length) > 65536:
                        return self._send(413, {'error': 'Request is too large.'})
                return super()._dispatch(method)

        class HostedServer(ThreadingHTTPServer):
            # Wait for active requests before removing the temporary database.
            daemon_threads = False

            def server_close(self):
                super().server_close()
                app.conn.close()
                data.cleanup()

        return HostedServer((host, port), HostedHandler)
    except Exception:
        data.cleanup()
        raise


def main():
    host = os.environ.get('LT_HOST', '127.0.0.1')
    port = int(os.environ.get('PORT', '8000'))
    railway_domain = os.environ.get('RAILWAY_PUBLIC_DOMAIN')
    origin = os.environ.get('LT_DEMO_ORIGIN') or (
        f'https://{railway_domain}' if railway_domain else f'http://127.0.0.1:{port}'
    )
    try:
        server = hosted_server(os.environ.get('LT_DEMO_PASSWORD', ''), host, port, origin)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    with server:
        print(f'LearnTrace synthetic demo listening on {host}:{port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
