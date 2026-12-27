"""Gestão de sites ao nível de um alojamento: variáveis de ambiente (lista completa, valores só a pedido de um administrador),
análises por site a partir dos registos do Nginx e pré-visualizações capturadas pelo próprio servidor."""
import http.client
import http.server
import ssl
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from test_panel import config, shared_session  # unittest discover -s tests
except ImportError:  # python -m unittest tests.test_sites_hosting
    from tests.test_panel import config, shared_session
from server import accounts, deploy, envfile, features, previews, siteanalytics, store, system


class Case(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = shared_session()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for patcher in (patch.object(deploy, 'ROOT', self.root), patch.object(system, 'require_linux', lambda: None), patch.object(deploy, 'own_environment', lambda site: None)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.site = config(id='host-site', runtime='node', domain='loja.exemplo.pt', source='git', port=3100)
        store.save_site(self.site)
        self.addCleanup(store.execute, 'DELETE FROM sites WHERE id=?', ('host-site',))

    def call(self, method, url, **kwargs):
        return self.session['client'].request(method, url, headers={'X-CSRF-Token': self.session['csrf']}, **kwargs)


class EnvironmentListTests(Case):
    def write_env(self, text):
        shared = deploy.site_path(self.site) / 'shared'
        shared.mkdir(parents=True, exist_ok=True)
        (shared / '.env').write_text(text, encoding='utf-8')

    def test_every_variable_in_the_file_is_listed(self):
        self.write_env('# feito à mão\nexport API_URL=https://api.exemplo.pt\nSPACED = valor # nota\nNODE_ENV=production\nlinha estranha\nREACT_APP_X=1\nVAZIA=\n')
        listed = self.call('GET', '/api/sites/host-site/environment').json()
        rows = {r['name']: r for r in listed['variables']}
        self.assertEqual(listed['keys'], ['API_URL', 'SPACED', 'REACT_APP_X', 'VAZIA'])
        self.assertTrue(rows['NODE_ENV']['managed'] and rows['NODE_ENV']['in_file'])
        self.assertTrue(rows['REACT_APP_X']['public'] and rows['VAZIA']['empty'])
        # o que o painel define no serviço aparece como só leitura, com o valor (que não é segredo)
        self.assertEqual((rows['PORT']['value'], rows['PORT']['in_file']), ('3100', False))
        self.assertTrue(listed['can_reveal'])
        self.assertNotIn('api.exemplo.pt', str(listed))

    def test_a_managed_name_written_by_hand_no_longer_blocks_saving(self):
        self.write_env('NODE_ENV=development\nA=1\n')
        saved = self.call('POST', '/api/sites/host-site/environment', json={'mode': 'merge', 'values': {'B': '2'}})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(deploy.environment(self.site), {'NODE_ENV': 'development', 'A': '1', 'B': '2'})
        self.call('POST', '/api/sites/host-site/environment', json={'mode': 'merge', 'remove': ['NODE_ENV']})
        self.assertEqual(deploy.environment(self.site), {'A': '1', 'B': '2'})
        refused = self.call('POST', '/api/sites/host-site/environment', json={'mode': 'merge', 'values': {'PORT': '1'}})
        self.assertEqual(refused.status_code, 400)

    def test_values_are_revealed_only_on_request_audited_and_only_to_admins(self):
        self.write_env('API_KEY=segredo-123\nOUTRA=x\n')
        one = self.call('POST', '/api/sites/host-site/environment/reveal', json={'names': ['API_KEY', 'NAO_EXISTE']})
        self.assertEqual((one.status_code, one.json()), (200, {'values': {'API_KEY': 'segredo-123'}}))
        self.assertEqual(one.headers['cache-control'], 'no-store')
        every = self.call('POST', '/api/sites/host-site/environment/reveal', json={'all': True}).json()
        self.assertEqual(every['values'], {'API_KEY': 'segredo-123', 'OUTRA': 'x'})
        audit = store.query("SELECT detail FROM audit WHERE action='site.environment.revealed' ORDER BY id DESC LIMIT 2")
        self.assertEqual([a['detail'] for a in audit], ['host-site · todas', 'host-site · API_KEY'])
        self.assertFalse(any('segredo' in a['detail'] for a in audit))
        operator = {'id': 99, 'username': 'op', 'role': 'operator'}
        with patch.object(accounts, 'current_user', lambda request: operator):
            self.assertEqual(self.call('POST', '/api/sites/host-site/environment/reveal', json={'all': True}).status_code, 403)
            self.assertFalse(self.call('GET', '/api/sites/host-site/environment').json()['can_reveal'])
        self.assertIsNotNone(accounts.forbidden_for('viewer', 'POST', '/api/sites/host-site/environment/reveal'))

    def test_restart_later_is_its_own_operation(self):
        from server import app as module
        queued = []
        with patch.object(module, 'enqueue', lambda kind, callback, unique=False: queued.append((kind, unique)) or {'job_id': 'j1'}):
            r = self.call('POST', '/api/sites/host-site/restart')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json(), queued), ({'job_id': 'j1'}, [('site.host-site.restart', True)]))
        self.assertEqual(self.call('POST', '/api/sites/nao-existe/restart').status_code, 404)

    def test_lenient_reading_keeps_the_strict_parser_for_pasted_text(self):
        self.assertEqual(envfile._lenient('export A=1\nB = 2 # x\nlixo\n'), {'A': '1', 'B': '2'})
        with self.assertRaises(ValueError):
            envfile.parse('lixo')


def _line(ts, ip='203.0.113.7', path='/', code=200, size=1000, ua='Mozilla/5.0 Firefox/120', host=None, country=None):
    stamp = time.strftime('%d/%b/%Y:%H:%M:%S +0000', time.gmtime(ts))
    extra = f' "{host}" "{country}"' if host is not None else ''
    return f'{ip} - - [{stamp}] "GET {path} HTTP/1.1" {code} {size} "-" "{ua}"{extra}\n'


class TrafficTests(Case):
    def setUp(self):
        super().setUp()
        logs = self.root / 'nginx'
        logs.mkdir()
        patcher = patch.object(features, 'NGINX_LOGS', logs)
        patcher.start()
        self.addCleanup(patcher.stop)
        features._cache.clear()
        self.now = time.time()
        n = self.now
        (logs / 'xdc-host-site.access.log').write_text(''.join([
            _line(n - 2 * 3600 - 60),                                                         # fora dos dois períodos de 1 h
            _line(n - 5400, ip='198.51.100.1'),                                               # período anterior (formato antigo)
            _line(n - 600, host='loja.exemplo.pt', country='PT'),
            _line(n - 500, ip='198.51.100.9', path='/produtos?x=1', host='loja.exemplo.pt', country='PT'),
            _line(n - 400, ip='192.0.2.5', path='/app.js', size=5000, host='www.loja.exemplo.pt', country='US'),
            _line(n - 300, ip='192.0.2.5', code=502, size=0, host='loja.exemplo.pt', country='XX'),
            _line(n - 200, ua='Googlebot/2.1', host='loja.exemplo.pt', country='US'),
        ]))

    def test_period_totals_compare_with_the_previous_period(self):
        t = siteanalytics.collect(self.site, '1h', now=self.now)
        self.assertEqual(t['totals'], {'visitors': 2, 'requests': 5, 'bytes': 8000, 'errors': 1})
        self.assertEqual(t['previous'], {'visitors': 1, 'requests': 1, 'bytes': 1000, 'errors': 0})
        self.assertEqual(t['change']['requests'], 400.0)
        self.assertIsNone(t['change']['errors'])          # 0 → 1: sem percentagem inventada
        self.assertEqual(sum(s['requests'] for s in t['series']), 5)
        self.assertEqual(len(t['series']), 12)
        top = t['top']
        self.assertEqual(top['countries'][:2], [{'code': 'PT', 'requests': 2}, {'code': 'US', 'requests': 2}])
        self.assertEqual(dict(top['paths'])['/'], 3)
        self.assertEqual(dict(top['paths'])['/produtos'], 1)
        self.assertEqual(dict(top['domains']), {'loja.exemplo.pt': 4, 'www.loja.exemplo.pt': 1})
        self.assertEqual(t['countries_source'], 'nginx')

    def test_non_admins_see_networks_not_addresses(self):
        t = siteanalytics.collect(self.site, '1h', now=self.now, full_ips=False)
        self.assertIn('192.0.2.0/24', dict(t['top']['ips']))
        self.assertNotIn('192.0.2.5', dict(t['top']['ips']))

    def test_route_and_periods(self):
        r = self.call('GET', '/api/sites/host-site/traffic?period=6h')
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()['period'], len(r.json()['series'])), ('6h', 24))
        self.assertEqual(self.call('GET', '/api/sites/host-site/traffic?period=30d').status_code, 400)
        self.assertEqual(self.call('GET', '/api/sites/nada/traffic').status_code, 404)

    def test_old_logs_without_country_ask_cloudflare_or_say_nothing(self):
        logs = features.NGINX_LOGS / 'xdc-host-site.access.log'
        logs.write_text(_line(self.now - 100))
        features._cache.clear()
        with patch.object(siteanalytics, 'cloudflare_countries', lambda site, a, b: None):
            t = self.call('GET', '/api/sites/host-site/traffic?period=1h').json()
        self.assertEqual((t['top']['countries'], t['countries_missing'], t['countries_source']), ([], True, None))
        features._cache.clear()
        with patch.object(siteanalytics, 'cloudflare_countries', lambda site, a, b: [{'code': 'PT', 'requests': 9}]):
            t = self.call('GET', '/api/sites/host-site/traffic?period=1h').json()
        self.assertEqual((t['top']['countries'], t['countries_source']), ([{'code': 'PT', 'requests': 9}], 'cloudflare'))

    def test_vhosts_log_host_and_country_once_the_format_exists(self):
        fmt = self.root / 'xdc-00-logformat.conf'
        with patch.object(deploy, 'LOG_FORMAT', fmt):
            self.assertIn('xdc-host-site.access.log;', deploy.nginx_text({**self.site, 'access': 'domain'}))
            fmt.write_text(deploy.LOG_FORMAT_TEXT)
            self.assertIn('xdc-host-site.access.log xdc_combined;', deploy.nginx_text({**self.site, 'access': 'domain'}))
        self.assertIn('"$host" "$http_cf_ipcountry"', deploy.LOG_FORMAT_TEXT)


class PreviewTests(Case):
    def test_only_the_projects_own_addresses_are_captured(self):
        self.assertIsNone(previews.target(self.site))                                         # por publicar
        live = {**self.site, 'deployed_at': 1.0, 'access': 'domain'}
        self.assertEqual(previews.target(live), ('http://loja.exemplo.pt/', 'loja.exemplo.pt'))
        # «Só interno»: capturado pela porta interna do próprio projeto, sem nome público a resolver
        self.assertEqual(previews.target({**live, 'access': 'internal', 'runtime': 'node', 'port': 4110}), ('http://127.0.0.1:4110/', None))
        self.assertEqual(previews.target({**live, 'access': 'ip', 'ip_port': 8110}), ('http://127.0.0.1:8110/', None))
        args = previews.command('/usr/bin/chromium', 'http://loja.exemplo.pt/', 'loja.exemplo.pt', '/tmp/w')
        self.assertEqual(args[-1], 'http://loja.exemplo.pt/')
        self.assertIn('--host-resolver-rules=MAP loja.exemplo.pt 127.0.0.1, MAP www.loja.exemplo.pt 127.0.0.1', args)
        self.assertIn('--window-size=1280,800', args)
        self.assertNotIn('--no-sandbox', args)
        # o crashpad sem base de dados gravável abortava o Chromium com o código 133
        self.assertIn('--disable-crash-reporter', args)
        self.assertTrue(any(a.startswith('--crash-dumps-dir=/tmp/w/') for a in args))
        stderr = '[1204/1.2:ERROR:gpu.cc(9)] GPU process failed\nchrome_crashpad_handler: --database is required'
        self.assertEqual(previews.chromium_reason(stderr), 'GPU process failed')
        with self.assertRaises(ValueError):
            previews.path_for('../etc')

    def test_a_domain_behind_the_tunnel_is_captured_over_https(self):
        """O Nginx do túnel só tem HTTP: aberta assim, uma página com `upgrade-insecure-requests` ficava sem estilos."""
        class Site(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = f"{self.headers['Host']} {self.path}".encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        nginx = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Site)
        threading.Thread(target=nginx.serve_forever, daemon=True).start()
        self.addCleanup(nginx.server_close)
        self.addCleanup(nginx.shutdown)
        with previews.https_front('loja.exemplo.pt', nginx.server_port) as front:
            context = ssl.create_default_context()
            context.check_hostname, context.verify_mode = False, ssl.CERT_NONE
            for path in ('/', '/estilos.css'):
                link = http.client.HTTPSConnection('127.0.0.1', front[0], context=context, timeout=5)
                link.request('GET', path, headers={'Host': 'loja.exemplo.pt'})
                self.assertEqual(link.getresponse().read().decode(), f'loja.exemplo.pt {path}')
                link.close()
        with self.assertRaises(OSError):                                                       # fecha com a captura
            http.client.HTTPSConnection('127.0.0.1', front[0], context=context, timeout=2).connect()

        seen = []

        def run(args, work):
            seen.append(args)
            Path(work, 'shot.png').write_bytes(b'\x89PNG\r\n\x1a\n' + b'x' * 20000)
            return 0, ''
        live = {**self.site, 'deployed_at': 1.0, 'access': 'domain'}
        for covered in (True, False):
            with patch.object(previews, 'PREVIEWS', self.root / 'p'), patch.object(previews, 'browser', lambda: '/usr/bin/chromium'), \
                    patch.object(previews.os, 'geteuid', lambda: 1000, create=True), patch.object(previews, '_run_as_nobody', run), \
                    patch('server.tunnel.covers', lambda host: covered):
                previews.capture(live)
        self.assertEqual([a[-1] for a in seen], ['https://loja.exemplo.pt/', 'http://loja.exemplo.pt/'])
        self.assertTrue(any(a.startswith('--ignore-certificate-errors-spki-list=') for a in seen[0]))
        self.assertRegex(' '.join(seen[0]), r'MAP loja\.exemplo\.pt 127\.0\.0\.1:\d+,')
        self.assertFalse(any('certificate' in a for a in seen[1]))

    def test_image_route_and_refresh(self):
        folder = self.root / 'previews'
        with patch.object(previews, 'PREVIEWS', folder):
            self.assertEqual(self.call('GET', '/api/sites/host-site/preview').status_code, 404)
            folder.mkdir()
            (folder / 'host-site.png').write_bytes(b'\x89PNG\r\n\x1a\nfake')
            r = self.call('GET', '/api/sites/host-site/preview')
            self.assertEqual((r.status_code, r.headers['content-type']), (200, 'image/png'))
            self.assertEqual(r.headers['cache-control'], 'private, max-age=300')
            # com a versão da captura no endereço fica em cache longa: a lista de projetos mostra as imagens de imediato
            self.assertIn('immutable', self.call('GET', '/api/sites/host-site/preview?v=1796436000').headers['cache-control'])
            self.assertNotIn('immutable', self.call('GET', '/api/sites/host-site/preview?v=abc').headers['cache-control'])
            listed = self.call('GET', '/api/previews').json()['previews']['host-site']
            self.assertFalse(listed['capturable'])
            self.assertIsNotNone(listed['at'])
            # por publicar: nada para capturar, e nunca um endereço vindo do pedido
            self.assertEqual(self.call('POST', '/api/sites/host-site/preview', json={'url': 'http://169.254.169.254/'}).status_code, 400)

    def test_scheduled_capture_runs_once_in_the_background(self):
        store.save_site({**self.site, 'deployed_at': 1.0, 'access': 'domain'})
        calls = []
        with patch.object(previews, 'capture', lambda site, accept_blank=True: calls.append(site['id']) or time.sleep(.2)):
            self.assertTrue(previews.schedule('host-site'))
            self.assertFalse(previews.schedule('host-site'))                              # já está a correr
            for _ in range(50):
                if not previews.status('host-site')['busy']:
                    break
                time.sleep(.05)
        self.assertEqual(calls, ['host-site'])
        self.assertEqual(previews.status('host-site')['error'], '')

    def test_blank_capture_is_retried_and_never_replaces_a_good_image(self):
        store.save_site({**self.site, 'deployed_at': 1.0, 'access': 'domain'})
        attempts = []

        def fake(site, accept_blank=True):
            attempts.append(accept_blank)
            if not accept_blank:
                raise previews.BlankCapture('em branco')
        with patch.object(previews, 'capture', fake), patch.object(previews, 'RETRIES', (0, 0)):
            previews.schedule('host-site')
            for _ in range(50):
                if not previews.status('host-site')['busy']:
                    break
                time.sleep(.05)
        self.assertEqual(attempts, [False, False, True])                                 # só a última aceita uma página em branco
        # e na captura em si: em branco com uma imagem anterior, fica a anterior
        with tempfile.TemporaryDirectory() as tmp, patch.object(previews, 'PREVIEWS', Path(tmp)), \
                patch.object(previews.system, 'require_linux', lambda: None), patch.object(previews, 'browser', lambda: '/usr/bin/chromium'), \
                patch.object(previews.os, 'geteuid', lambda: 1000, create=True):
            good = Path(tmp) / 'host-site.png'
            good.write_bytes(b'\x89PNG\r\n\x1a\n' + b'x' * 20000)

            def run(args, work):
                Path(work, 'shot.png').write_bytes(b'\x89PNG\r\n\x1a\nblank')
                return 0, ''
            with patch.object(previews, '_run_as_nobody', run):
                with self.assertRaises(previews.BlankCapture):
                    previews.capture({**self.site, 'deployed_at': 1.0, 'access': 'domain'}, accept_blank=False)
                previews.capture({**self.site, 'deployed_at': 1.0, 'access': 'domain'}, accept_blank=True)
            self.assertEqual(len(good.read_bytes()), 20008)


if __name__ == '__main__':
    unittest.main()
