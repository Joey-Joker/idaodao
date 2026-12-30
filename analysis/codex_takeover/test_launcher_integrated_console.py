"""Regression tests for the all-in-one zero-CMD desktop console (launcher_server.py)."""
import http.server
import json
import re
import secrets
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import launcher_server as ls


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class TestIntegratedConsole(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.token = secrets.token_hex(16)
        cls.embedded_gm = ls.EmbeddedGM()
        cls.embedded_gm.start_async()
        cls.portal_proxy = ls.PortalProxy()
        cls.httpd = http.server.ThreadingHTTPServer(
            ('127.0.0.1', 0),
            ls.build_handler(cls.token, cls.embedded_gm, cls.portal_proxy, lambda: None),
        )
        cls.httpd.daemon_threads = True
        cls.port = cls.httpd.server_address[1]
        cls.base = f'http://127.0.0.1:{cls.port}'
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True)
        cls.thread.start()
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())

    @classmethod
    def tearDownClass(cls):
        cls.embedded_gm.stop()
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _get(self, path, headers=None):
        req = urllib.request.Request(self.base + path, headers=headers or {})
        with self.opener.open(req, timeout=10) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()

    def _post(self, path, payload, headers=None):
        h = {'Content-Type': 'application/json', **(headers or {})}
        data = json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(self.base + path, data=data, method='POST', headers=h)
        with self.opener.open(req, timeout=10) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()

    def test_01_root_ping_and_no_external_cmd_spawns(self):
        st, _, raw = self._get('/api/ping')
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw.decode('utf-8')), {'ok': True, 'integrated_v2': True})

        st, _, html_bytes = self._get('/')
        self.assertEqual(st, 200)
        html = html_bytes.decode('utf-8')
        self.assertIn(self.token, html)
        self.assertIn('id="frame-gm"', html)
        self.assertIn('id="frame-portal"', html)
        self.assertIn('view-saves', html)
        self.assertIn('view-logs', html)
        # Ensure launcher_server no longer shells out to cmd.exe start *.cmd
        src = (ROOT / 'launcher_server.py').read_text(encoding='utf-8')
        self.assertNotIn('_spawn_detached_cmd', src)
        self.assertNotIn('启动本地离线.cmd', src)
        self.assertNotIn('启动GM工具.cmd', src)
        self.assertNotIn('打开离线话本导航.cmd', src)

    def test_02_status_saves_and_logs_require_token_and_return_data(self):
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get('/api/status')
        self.assertEqual(ctx.exception.code, 403)

        auth = {'X-Launcher-Token': self.token}
        st, _, raw = self._get('/api/status', auth)
        self.assertEqual(st, 200)
        status = json.loads(raw.decode('utf-8'))
        self.assertIn('game_running', status)
        self.assertIn('gm_ready', status)
        self.assertIn('portal_ready', status)
        self.assertIn('roles', status)

        st, _, raw = self._get('/api/saves', auth)
        self.assertEqual(st, 200)
        saves = json.loads(raw.decode('utf-8'))
        self.assertIn('roles', saves)
        self.assertIn('backups', saves)

        for kind in ('session', 'error', 'events', 'gm_history'):
            st, _, raw = self._get(f'/api/logs?kind={kind}', auth)
            self.assertEqual(st, 200)
            doc = json.loads(raw.decode('utf-8'))
            self.assertEqual(doc['kind'], kind)
            self.assertIsInstance(doc['lines'], list)

    def test_03_embedded_gm_html_js_state_and_catalog(self):
        # Wait for in-process GMApp cold initialization (~30-35s for 39k policies)
        app = self.embedded_gm.get(wait_seconds=60.0)
        self.assertTrue(self.embedded_gm.ready)

        st, hdrs, raw = self._get('/gm/')
        self.assertEqual(st, 200)
        self.assertEqual(hdrs.get('X-Frame-Options'), 'SAMEORIGIN')
        html = raw.decode('utf-8')
        self.assertIn(app.token, html)
        self.assertIn('src="/gm/gm_ui.js"', html)
        self.assertIn('console-embed-theme', html)

        st, _, js_raw = self._get('/gm/gm_ui.js')
        self.assertEqual(st, 200)
        self.assertIn("'/gm'+path", js_raw.decode('utf-8'))

        # Without X-GM-Token -> 403
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._get('/gm/api/state')
        self.assertEqual(ctx.exception.code, 403)

        gm_hdr = {'X-GM-Token': app.token}
        st, _, state_raw = self._get('/gm/api/state', gm_hdr)
        self.assertEqual(st, 200)
        gm_state = json.loads(state_raw.decode('utf-8'))
        self.assertGreater(gm_state['catalog_count'], 1000)

        st, _, cat_raw = self._get('/gm/api/catalog?q=1410008&page=0', gm_hdr)
        self.assertEqual(st, 200)
        cat = json.loads(cat_raw.decode('utf-8'))
        self.assertIn('items', cat)

    def test_04_portal_standby_and_live_reverse_proxy(self):
        # When game is not running, /portal/ returns graceful auto-polling standby HTML
        with patch('open_dungeon_portal.read_owned_portal', side_effect=ValueError('游戏未启动')):
            st, hdrs, raw = self._get('/portal/')
            self.assertEqual(st, 200)
            self.assertEqual(hdrs.get('X-Frame-Options'), 'SAMEORIGIN')
            self.assertIn('离线话本导航待命', raw.decode('utf-8'))

            st, _, probe_raw = self._get('/portal/probe')
            self.assertEqual(st, 200)
            self.assertFalse(json.loads(probe_raw.decode('utf-8'))['ready'])

        # Spin up a mock upstream dungeon portal to test end-to-end HTML rewrite + CSRF/Cookie POST forwarding
        mock_csrf = 'a' * 64
        mock_cookie = 'b' * 32
        mock_token = 'c' * 64
        seen_posts = []

        class MockPortalHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                body = (
                    '<!doctype html><html><head><style nonce="s1">body{color:#fff}</style></head>'
                    f'<body><h1>离线话本导航</h1><script nonce="s2">const csrf="{mock_csrf}";'
                    "async function api(path,body){return fetch(path,{method:'POST'});}</script></body></html>"
                ).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'text/html; charset=utf-8')
                self.send_header('Set-Cookie', f'portal_session={mock_cookie}; HttpOnly; SameSite=Strict; Path=/')
                self.send_header('Content-Security-Policy', "default-src 'none'; frame-ancestors 'none'")
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                n = int(self.headers.get('Content-Length', '0') or '0')
                raw_in = self.rfile.read(n)
                seen_posts.append((self.path, self.headers.get('Cookie', ''), self.headers.get('X-CSRF-Token', ''), raw_in))
                out = json.dumps({'active': True, 'maps': [], 'echo_path': self.path}).encode('utf-8')
                self.send_response(200)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        mock_srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), MockPortalHandler)
        mock_port = mock_srv.server_address[1]
        mock_t = threading.Thread(target=mock_srv.serve_forever, kwargs={'poll_interval': 0.05}, daemon=True)
        mock_t.start()
        self.addCleanup(mock_srv.server_close)
        self.addCleanup(mock_srv.shutdown)

        mock_url = f'http://127.0.0.1:{mock_port}/?token={mock_token}'
        with patch('open_dungeon_portal.read_owned_portal', return_value=(mock_url, {'actor': '12345'})):
            st, hdrs, raw = self._get('/portal/')
            self.assertEqual(st, 200)
            html = raw.decode('utf-8')
            self.assertIn("'/portal'+path", html)
            self.assertIn("frame-ancestors 'self'", hdrs.get('Content-Security-Policy', ''))

        # Forwarded /portal/api/state carries upstream HttpOnly cookie + CSRF token
        st, _, raw = self._post('/portal/api/state', {}, {'X-CSRF-Token': mock_csrf})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(raw.decode('utf-8'))['echo_path'], '/api/state')
        self.assertEqual(len(seen_posts), 1)
        self.assertIn(f'portal_session={mock_cookie}', seen_posts[0][1])
        self.assertEqual(seen_posts[0][2], mock_csrf)

        # Wrong CSRF rejected
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            self._post('/portal/api/state', {}, {'X-CSRF-Token': '0' * 64})
        self.assertEqual(ctx.exception.code, 403)


if __name__ == '__main__':
    unittest.main()
