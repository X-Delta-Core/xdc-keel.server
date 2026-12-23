"""Painel atrás de um proxy local, limite de tentativas, /jobs sem repetir os registos, teste dos endereços e conselhos de boas práticas."""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from test_panel import shared_session
except ImportError:
    from tests.test_panel import shared_session
from server import app as core, features, store


def setUpModule():
    shared_session()      # base de dados temporária com o administrador de testes


class Req:
    def __init__(self, host, headers=None, scheme='http'):
        self.client = type('C', (), {'host': host})()
        self.headers = {k.lower(): v for k, v in (headers or {}).items()}
        self.url = type('U', (), {'scheme': scheme})()


class BehindLocalProxy(unittest.TestCase):
    def test_forwarded_address_only_counts_from_this_machine(self):
        self.assertIsNone(core.forwarded_peer(Req('127.0.0.1')))                                              # túnel SSH: sem cabeçalhos
        self.assertEqual(core.forwarded_peer(Req('127.0.0.1', {'X-Real-IP': '203.0.113.9'})), '203.0.113.9')    # Nginx local
        self.assertEqual(core.forwarded_peer(Req('::1', {'X-Forwarded-For': '10.0.0.1, 198.51.100.7'})), '198.51.100.7')
        self.assertEqual(core.forwarded_peer(Req('127.0.0.1', {'CF-Connecting-IP': '2001:db8::1', 'X-Real-IP': '127.0.0.1'})), '2001:db8::1')
        self.assertEqual(core.forwarded_peer(Req('127.0.0.1', {'X-Real-IP': 'lixo'})), '0.0.0.0')                # é um proxy, não o túnel
        self.assertIsNone(core.forwarded_peer(Req('203.0.113.9', {'X-Real-IP': '127.0.0.1'})))                   # de fora, o cabeçalho não vale nada
        self.assertEqual(core.client_address(Req('203.0.113.9', {'X-Real-IP': '127.0.0.1'})), '203.0.113.9')

    def test_tunnel_only_also_blocks_what_a_local_proxy_brings(self):
        client = shared_session()['client']
        env = {k: v for k, v in os.environ.items() if k not in ('XDC_ALLOW_REMOTE', 'XDC_ORIGIN')}
        with patch.dict(os.environ, env, clear=True), patch.object(core, 'is_loopback', lambda host: host in ('127.0.0.1', '::1', 'testclient')), \
                patch.dict(core._access_cache, {'at': 0.0, 'value': True}):
            self.assertEqual(client.get('/api/health').status_code, 200)                                          # túnel SSH
            blocked = client.get('/api/health', headers={'X-Real-IP': '203.0.113.9'})
            self.assertEqual((blocked.status_code, blocked.json().get('tunnel_required')), (403, True))            # proxy local sem XDC_ORIGIN
            # atrás do Cloudflare Tunnel o Nginx vê todos os visitantes como 127.0.0.1: um proxy a dizer «127.0.0.1» não é o túnel SSH
            self.assertEqual(client.get('/api/health', headers={'X-Real-IP': '127.0.0.1'}).status_code, 403)
            self.assertNotEqual(client.get('/api/gateway/auth', headers={'X-Real-IP': '203.0.113.9'}).status_code, 403)   # o gateway das APIs é chamado pelo Nginx
            with patch.dict(os.environ, {'XDC_ORIGIN': 'https://painel.exemplo.pt'}):
                self.assertEqual(client.get('/api/health', headers={'X-Real-IP': '203.0.113.9'}).status_code, 200)  # proxy montado de propósito
        core._access_cache['at'] = 0.0

    def test_login_limit_is_per_real_address_and_is_not_reset_for_everyone(self):
        with patch.dict(core.attempts, {}, clear=True):
            for _ in range(10):
                core.throttle(Req('127.0.0.1', {'X-Real-IP': '203.0.113.9'}))
            with self.assertRaises(Exception):
                core.throttle(Req('127.0.0.1', {'X-Real-IP': '203.0.113.9'}))
            core.throttle(Req('127.0.0.1', {'X-Real-IP': '198.51.100.7'}))        # outro visitante pelo mesmo proxy não fica bloqueado
            core.throttle(Req('127.0.0.1'))                                       # nem o túnel SSH
            import time
            core.attempts.update({f'10.0.{i // 250}.{i % 250}': [time.time() - 5000] for i in range(10001)})
            core.throttle(Req('198.51.100.8'))
            self.assertEqual(len(core.attempts['203.0.113.9']), 10)                # quem estava bloqueado continua bloqueado
            self.assertLess(len(core.attempts), 100)                              # os prazos vencidos saem

    def test_cookie_is_secure_when_the_request_came_over_https(self):
        cookie = lambda req: core.session_response(req, None).headers['set-cookie'].lower()
        self.assertNotIn('secure', cookie(Req('127.0.0.1')))                                                    # túnel SSH em http: tem de continuar a funcionar
        self.assertIn('secure', cookie(Req('127.0.0.1', {'X-Forwarded-Proto': 'https'})))
        self.assertIn('secure', cookie(Req('203.0.113.9', scheme='https')))
        self.assertNotIn('secure', cookie(Req('203.0.113.9', {'X-Forwarded-Proto': 'https'})))                  # de fora, o cabeçalho não vale nada


class JobsAndReach(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = shared_session()['client']

    def test_jobs_answer_304_when_nothing_changed(self):
        first = self.client.get('/api/jobs')
        self.assertEqual(first.status_code, 200)
        self.assertIsInstance(first.json(), list)
        etag = first.headers['etag']
        again = self.client.get('/api/jobs', headers={'If-None-Match': etag})
        self.assertEqual((again.status_code, again.content), (304, b''))
        store.execute("INSERT INTO jobs(id,kind,status,created,log) VALUES ('etag-test','teste.etag','queued',?, '')", (9e9,))
        try:
            changed = self.client.get('/api/jobs', headers={'If-None-Match': etag})
            self.assertEqual(changed.status_code, 200)
            self.assertEqual(changed.json()[0]['id'], 'etag-test')
        finally:
            store.execute("DELETE FROM jobs WHERE id='etag-test'")

    def test_page_may_test_the_project_addresses_and_nothing_else(self):
        from server import tunnel
        rows = {'list': [{'url': 'https://loja.exemplo.pt'}, {'url': 'http://192.168.1.20:8100/x'}, {'url': "https://mau.pt; script-src *"}, {'url': ''}]}
        with patch.object(store, 'sites', lambda: [{'id': 'a'}]), patch.object(tunnel, 'site_addresses', lambda site: rows), patch.dict(core._reach, {'at': 0.0}):
            self.assertEqual(core.reach_origins(), 'http://192.168.1.20:8100 https://loja.exemplo.pt')
            csp = self.client.get('/').headers['content-security-policy']
            self.assertIn("connect-src 'self' http://192.168.1.20:8100 https://loja.exemplo.pt;", csp)
            self.assertIn("connect-src 'self';", self.client.get('/api/health').headers['content-security-policy'])
        core._reach['at'] = 0.0
        js = (Path(__file__).resolve().parent.parent / 'web' / 'pages-apps.js').read_text(encoding='utf-8')
        self.assertIn('securitypolicyviolation', js)      # bloqueado pela política ≠ «não abre»


class Visits(unittest.TestCase):
    def test_site_analytics_count_the_visits_made_through_its_subdomains(self):
        import tempfile
        import time
        from server import screen, zones
        logs = Path(tempfile.mkdtemp())
        stamp = lambda ago, fmt: time.strftime(fmt, time.localtime(time.time() - ago))
        line = lambda ago, ip, path: f'{ip} - - [{stamp(ago, "%d/%b/%Y:%H:%M:%S %z")}] "GET {path} HTTP/1.1" 200 512 "-" "Mozilla/5.0 Firefox/130"\n'
        (logs / 'xdc-loja.access.log').write_text(line(600, '1.2.3.4', '/'), encoding='utf-8')
        (logs / 'xdc-sub-loja.exemplo.pt.access.log').write_text(line(401, '5.6.7.8', '/produtos') + line(400, '5.6.7.8', '/carrinho'), encoding='utf-8')
        (logs / 'xdc-sub-outro.exemplo.pt.access.log').write_text(line(300, '9.9.9.9', '/'), encoding='utf-8')
        subs = [{'name': 'loja.exemplo.pt', 'site': 'loja'}, {'name': 'outro.exemplo.pt', 'site': 'outro-site'}]
        with patch.object(features, 'NGINX_LOGS', logs), patch.object(zones, 'subdomains', lambda: subs):
            self.assertEqual([p.name for p in features.access_logs('loja')], ['xdc-loja.access.log', 'xdc-sub-loja.exemplo.pt.access.log'])
            got = features.analytics('loja', 24)
        self.assertEqual((got['requests'], got['views'], got['visitors']), (3, 3, 2))     # antes só contava o pedido feito pelo endereço do próprio site
        with patch.object(screen, '_log_hosts', lambda: {'loja': 'loja.exemplo.pt'}):
            total = screen.builtin_traffic(logs=logs)
        self.assertEqual({s['host']: s['pages'] for s in total['top_sites']}, {'loja.exemplo.pt': 3, 'outro.exemplo.pt': 1})   # o subdomínio soma ao site, com o nome certo

    def test_overview_visits_endpoint_and_page(self):
        body = shared_session()['client'].get('/api/visits').json()
        self.assertEqual(set(body) >= {'available', 'totals', 'series', 'top_sites'}, True)
        root = Path(__file__).resolve().parent.parent / 'web'
        js = (root / 'pages.js').read_text(encoding='utf-8')
        self.assertIn("api('/visits')", js)
        self.assertIn('Internet.visits(ctx.state.visits)', js)        # gráfico de visitas na Visão geral
        self.assertIn("kpi('Rede' + Internet.ping(ctx.state.netq)", js)   # o ping no cartão Rede
        self.assertIn('.tabs { flex-wrap: wrap; overflow-x: visible;', (root / 'apple.css').read_text(encoding='utf-8'))   # separadores nunca ficam escondidos


class Advice(unittest.TestCase):
    def test_good_practice_advice_is_info_and_never_an_alert(self):
        from server import alerts, ops
        with patch.object(store, 'sites', lambda: [{'id': 'a', 'name': 'a'}]), patch.object(ops, 'monitors', lambda: []):
            rows = features.advice()
        self.assertEqual({r['level'] for r in rows}, {'info'})
        self.assertEqual({r['kind'] for r in rows}, {'advice'})
        titles = [r['title'] for r in rows]
        self.assertIn('Administrador sem verificação em dois passos', titles)        # o utilizador de testes não tem 2FA
        self.assertIn('Alertas desligados', titles)
        self.assertIn('Sites sem monitor de disponibilidade', titles)
        cfg = {**alerts.DEFAULT, 'enabled': True, 'email': {**alerts.DEFAULT['email'], 'enabled': True}}
        with patch.object(alerts, 'config', lambda: cfg), patch.object(ops, 'monitors', lambda: [{'enabled': True}]), \
                patch.object(store, 'query', lambda sql, args=(): [{'username': 'a', 'totp_enabled': 1}] if 'FROM users' in sql else []):
            self.assertEqual(features.advice(), [])
        self.assertEqual(alerts.pending_alerts(rows, {**alerts.DEFAULT, 'levels': ['warning', 'danger']}, {}), [])     # não vão por email


if __name__ == '__main__':
    unittest.main()
