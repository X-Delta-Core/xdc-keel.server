"""Política web declarada pelo site (keel.json): validação, configuração do Nginx gerada e o que acontece quando muda de versão."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from test_panel import config, shared_session
except ImportError:
    from tests.test_panel import config, shared_session
from server import deploy, staging, tunnel, webpolicy

GOOD = {'csp': {'default-src': ["'self'"], 'script-src': ["'self'", 'https://www.googletagmanager.com'], 'connect-src': ["'self'", 'https://*.google.com'],
                'img-src': ["'self'", 'data:', 'blob:'], 'frame-ancestors': ["'self'"]},
        'nonce': True, 'hsts': True, 'app': {'file': 'app.html', 'paths': ['/entrar', '/painel', '/c']}, 'notFound': '404.html'}
WEB = {'id': 'web', 'kind': 'static', 'path': '/', 'dir': 'web', 'build': True, 'output': 'dist'}
API = {'id': 'xdc-api', 'runtime': 'node', 'port': 5080, 'deployed_at': 1}


class PolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shared_session()

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.maps = self.base / 'maps.conf'
        self.maps.write_text(deploy.UPGRADE_MAP_TEXT, encoding='utf-8')
        for target, name, value in ((deploy, 'UPGRADE_MAP', self.maps), (deploy, 'site_path', lambda s: self.base),
                                    (tunnel, 'covers', lambda d: d == 'mimo.exemplo.pt'), (deploy.store, 'site', lambda i: API if i == 'xdc-api' else None)):
            patcher = patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.site = config(id='xdc-mimo', runtime='app', components=[WEB], domain='mimo.exemplo.pt', routes=[{'path': '/api', 'site': 'xdc-api'}])

    def release(self, policy, name='current', pages=('index.html', 'app.html', '404.html')):
        dist = self.base / name / 'web' / 'dist'
        dist.mkdir(parents=True, exist_ok=True)
        for page in pages:
            (dist / page).write_text('<p>', encoding='utf-8')
        if policy is not None:
            (self.base / name / 'web' / 'keel.json').write_text(policy if isinstance(policy, str) else json.dumps(policy), encoding='utf-8')
        return self.base / name

    def test_without_the_file_nothing_changes(self):
        before = deploy.nginx_text(self.site)
        self.release(None)
        self.assertEqual(deploy.nginx_text(self.site), before)
        self.assertNotIn('xdc_csp', before)
        self.assertIn('try_files $uri $uri/ /index.html;', before)

    def test_headers_private_areas_and_real_404(self):
        self.release(GOOD)
        text = deploy.nginx_text(self.site)
        self.assertIn("script-src 'self' https://www.googletagmanager.com 'nonce-$request_id'; connect-src", text)
        self.assertNotIn("default-src 'self' 'nonce", text)
        for line in ('add_header Content-Security-Policy $xdc_csp always;', 'add_header X-Content-Type-Options $xdc_nosniff always;',
                     'set $xdc_hsts "max-age=31536000";', 'error_page 404 /404.html;', 'absolute_redirect off;',
                     'location ~ ^/(?:entrar|painel|c)(?:/|$) {', 'set $xdc_robots "noindex, nofollow";', 'try_files /app.html =404;'):
            self.assertIn(line, text)
        self.assertNotIn('/index.html;', text)
        self.assertNotIn('X-Frame-Options', text)                      # frame-ancestors já o diz
        self.assertEqual(text.count('{'), text.count('}'))
        # os ficheiros escondidos continuam a ser recusados antes da regra das páginas .html (a primeira expressão que serve ganha)
        self.assertLess(text.index('location ~ /\\.(?!well-known/)'), text.index('location ~ \\.html$'))

    def test_no_location_declares_headers_so_preview_and_api_keep_theirs(self):
        self.release(GOOD)
        text = deploy.nginx_text(self.site)
        for block in re.findall(r'location (?:/|~ \\\.html\$|~ \^/\(\?:[^{]+) \{\n.*?\n    \}', text, re.S):
            self.assertNotIn('add_header', block)
        api = re.search(r'location \^~ /api/ \{.*?\n    \}', text, re.S)[0]
        self.assertNotIn('$xdc_csp', api)                              # por preencher: a API responde só com os cabeçalhos dela
        for name in ('csp', 'nosniff', 'referrer', 'hsts', 'robots'):
            self.assertIn(f'set $xdc_{name} "";', text)
        self.assertLess(text.index('set $xdc_csp "";'), text.index('location ^~ /api/'))

    def test_html_with_a_nonce_is_never_answered_with_304(self):
        self.release(GOOD)
        self.assertEqual(deploy.nginx_text(self.site).count('if_modified_since off;'), 2)
        (self.base / 'current' / 'web' / 'keel.json').write_text(json.dumps({**GOOD, 'nonce': False}))
        text = deploy.nginx_text(self.site)
        self.assertNotIn('if_modified_since', text)
        self.assertNotIn('nonce-', text)

    def test_hsts_only_behind_the_tunnel_and_frame_option_without_a_csp(self):
        self.release({'hsts': True})
        text = deploy.nginx_text({**self.site, 'domain': 'outro.pt'})
        self.assertNotIn('Strict-Transport-Security', text)
        self.assertIn('set $xdc_frame "SAMEORIGIN";', text)
        self.assertIn('try_files $uri $uri/ /index.html;', text)       # sem notFound fica o que já respondia

    def test_static_project_does_not_send_the_same_header_twice(self):
        root = self.base / 'current'
        root.mkdir()
        (root / 'keel.json').write_text(json.dumps({'csp': {'default-src': ["'self'"]}}))
        text = deploy.nginx_text(config(runtime='static'))
        self.assertEqual(text.count('add_header X-Content-Type-Options'), 1)
        self.assertIn('try_files $uri $uri/ =404;', text)

    def test_nothing_from_the_repository_can_break_out_of_the_nginx_file(self):
        bad = [
            {'csp': {'script-src': ["'self'\"; return 200"]}}, {'csp': {'script-src': ['https://a.pt;}']}}, {'csp': {'script-src': ['https://a.pt\n']}},
            {'csp': {'script-src': ['$host']}}, {'csp': {'script-src; x': ["'self'"]}}, {'csp': {'script-src': "'self'"}}, {'csp': {'script-src': []}},
            {'csp': {'script-src': ['http://a.pt']}}, {'csp': {'script-src': ['*']}}, {'nonce': True}, {'nonce': 'sim'}, {'extra': 1}, [],
            {'notFound': '../404.html'}, {'notFound': '404.html;'}, {'app': {'file': 'app.html', 'paths': ['/a|b']}},
            {'app': {'file': 'app.html', 'paths': ['/a/']}}, {'app': {'file': 'app.html', 'paths': ['/']}}, {'app': {'file': 'app.html', 'paths': ['/a\n']}},
            {'app': {'file': 'app.html'}}, {'app': {'file': 'x/app.html', 'paths': ['/a']}},
        ]
        for raw in bad:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                webpolicy.clean(raw)

    def test_a_wrong_file_stops_the_deploy_but_never_the_site_on_air(self):
        for policy, pages in (('{', ('index.html',)), (GOOD, ('index.html', '404.html')), ({'extra': 1}, ('index.html',))):
            name = f'r{len(pages)}{len(str(policy))}'
            release = self.release(policy, name, pages)
            with self.assertRaises(ValueError):
                webpolicy.load(self.site, release)
        self.release('{')
        self.assertIn('try_files $uri $uri/ /index.html;', deploy.nginx_text(self.site))

    def test_going_back_rewrites_nginx_only_when_the_policy_differs(self):
        old, new, same = self.release(None, 'a'), self.release(GOOD, 'b'), self.release(GOOD, 'c')
        self.assertTrue(webpolicy.differs(self.site, old, new))
        self.assertFalse(webpolicy.differs(self.site, new, same))
        calls = []
        with patch.object(deploy, 'publish_nginx', lambda s: calls.append(s['id'])):
            deploy.restore_policy(self.site, new, same, calls.append)
            self.assertEqual(calls, [])
            deploy.restore_policy(self.site, new, old, calls.append)
        self.assertEqual(calls, ['xdc-mimo'])

    def test_preview_of_a_release_uses_the_policy_of_that_release(self):
        self.release(None)
        release = self.release(GOOD, 'releases/2')
        rec = {'id': 'p-abcd1234', 'kind': 'release', 'host': 'p-abcd1234.exemplo.pt', 'release': str(release), 'protection': 'basic', 'expires': None}
        text = staging.vhost_text(self.site, rec)
        self.assertIn('set $xdc_csp "default-src', text)
        self.assertIn('X-Robots-Tag "noindex, nofollow, noarchive" always;', text)
        self.assertNotIn('xdc_csp', deploy.nginx_text(self.site))


if __name__ == '__main__':
    unittest.main()
