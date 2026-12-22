"""Sites desligados e página «Em breve»: virtual host, página com a marca e monitorização."""
import unittest
from unittest import mock

from server import deploy, offline, ops

BRAND = {'name': 'Loja <Teste>', 'logo': None, 'secondary': False, 'wordmark': None, 'joined': False, 'icon': 'data:image/svg+xml;base64,AAAA',
         'favicon': None, 'accent': '#c9a45c', 'accent2': '#ddc293'}
VHOST = 'server {\n    listen 80;\n    server_name a.test;\n}\nserver {\n    listen 443 ssl; # managed by Certbot\n}\n'


class ApplyTests(unittest.TestCase):
    def test_offline_includes_every_server_block_once(self):
        site = {'id': 'loja', 'offline': True}
        once = offline.apply(VHOST, site)
        self.assertEqual(once.count('include /etc/nginx/xdc-offline/loja.conf;'), 2)
        self.assertEqual(offline.apply(once, site), once)          # idempotente

    def test_online_removes_the_include(self):
        text = offline.apply(VHOST, {'id': 'loja', 'offline': True})
        self.assertEqual(offline.apply(text, {'id': 'loja', 'offline': False}), VHOST)

    def test_snippet_returns_503_but_keeps_well_known(self):
        text = offline.snippet({'id': 'loja'})
        self.assertIn('return 503;', text)
        self.assertIn('\\.well-known/', text)
        self.assertIn('X-XDC-Offline 1', text)
        self.assertIn('root /var/lib/xdc-offline/loja;', text)

    def test_switched_off_site_gets_no_page_at_all(self):
        text = offline.snippet({'id': 'loja', 'offline_mode': 'off'})
        self.assertIn('return 444;', text)                                  # o domínio não responde nada
        self.assertNotIn('error_page', text)
        self.assertNotIn('__xdc_offline.html', text)
        self.assertIn('\\.well-known/', text)                               # os certificados continuam a renovar-se

    def test_in_development_site_shows_the_soon_page(self):
        text = offline.snippet({'id': 'loja', 'offline_mode': 'soon'})
        self.assertIn('return 503;', text)
        self.assertIn('X-XDC-Soon 1', text)
        self.assertIn('X-XDC-Offline 1', text)                              # a monitorização sabe que é de propósito
        self.assertNotIn('X-XDC-Soon', offline.snippet({'id': 'loja'}))
        self.assertEqual(offline.mode_of({'offline_mode': 'qualquer'}), 'offline')

    def test_monitor_of_a_switched_off_site_is_not_down(self):
        sites = [{'id': 'loja', 'domain': 'loja.test', 'offline': True, 'offline_mode': 'off'}]
        with mock.patch.object(offline.store, 'sites', return_value=sites):
            self.assertTrue(offline.switched_off('https://www.loja.test/x'))
            ok, _, detail = ops.check_monitor({'kind': 'http', 'target': 'https://loja.test'})
        self.assertTrue(ok)
        self.assertIn('Desligado', detail)
        with mock.patch.object(offline.store, 'sites', return_value=[{**sites[0], 'offline_mode': 'offline'}]):
            self.assertFalse(offline.switched_off('https://loja.test'))

    def test_nginx_text_of_an_offline_site_has_the_include(self):
        site = {'id': 'loja', 'runtime': 'static', 'public_dir': '.', 'build': 'none', 'domain': 'loja.test', 'access': 'domain', 'offline': True}
        with mock.patch('server.tunnel.covers', return_value=False):
            text = deploy.nginx_text(site)
        self.assertIn('include /etc/nginx/xdc-offline/loja.conf;', text)

    def test_routes_to_an_offline_project_answer_503(self):
        target = {'id': 'api', 'deployed_at': 1, 'offline': True, 'runtime': 'node', 'port': 4100}
        self.assertIsNone(deploy.route_port(target))


class PageTests(unittest.TestCase):
    def test_offline_page_escapes_brand_and_message(self):
        html = offline.page({'id': 'x', 'offline_message': '<b>já volto</b>'}, b=BRAND)
        self.assertIn('data-mode="offline"', html)
        self.assertIn('&lt;b&gt;já volto&lt;/b&gt;', html)
        self.assertIn('Loja &lt;Teste&gt;', html)
        self.assertNotIn('__', html.replace('__xdc', ''))           # nenhum marcador por substituir

    def test_soon_page_uses_the_mark_and_the_site_message(self):
        html = offline.page({'id': 'x', 'offline_message': 'Lançamento em janeiro'}, b=BRAND, mode='soon')
        self.assertIn('data-mode="soon"', html)
        self.assertIn('Em preparação · ', html)
        self.assertIn('Lançamento em janeiro', html)                     # 0.9.1: o «Em desenvolvimento» também leva mensagem
        self.assertNotIn('Lançamento', offline.page(b=BRAND, mode='soon'))   # domínios sem projeto: sem mensagem
        self.assertIn("LOGO = 'data:image/svg+xml;base64,AAAA'", html)

    def test_each_state_says_its_own_thing(self):
        self.assertEqual(set(offline.DONE), set(offline.MODES))
        self.assertIn('em desenvolvimento', offline.DONE['soon'])
        self.assertIn('«Em preparação»', offline.SAID['soon'][1])
        self.assertNotIn('desligado', offline.DONE['soon'].lower())
        self.assertNotIn('desligado', offline.DONE['offline'].lower())
        self.assertIn('desligado', offline.DONE['off'].lower())

    def test_denied_page_uses_the_same_design(self):
        html = offline.page(b=BRAND, mode='denied')
        self.assertIn('data-mode="denied"', html)
        self.assertIn('Acesso negado · Loja &lt;Teste&gt;', html)
        self.assertIn('__xdc_denied_brand.json', html)
        self.assertNotIn('__', html.replace('__xdc', ''))

    def test_secondary_logo_wins_over_the_mark(self):
        html = offline.page(b={**BRAND, 'logo': 'data:image/png;base64,BBBB', 'secondary': True})
        self.assertIn("LOGO = 'data:image/png;base64,BBBB'", html)


class LiveBrandTests(unittest.TestCase):
    def test_page_knows_its_brand_version_and_nginx_serves_the_json(self):
        html = offline.page({'id': 'x'}, b=BRAND)
        self.assertIn(f"BRAND_V = '{offline.payload(BRAND)['v']}'", html)
        text = offline.snippet({'id': 'loja'})
        self.assertIn('location = /__xdc_brand.json', text)
        self.assertIn('if ($uri = /__xdc_brand.json) { set $xdc_offline 0; }', text)
        self.assertIn('__xdc_brand.json', deploy.DEFAULT_VHOST_TEXT)
        self.assertIn('X-XDC-Soon 1', deploy.DEFAULT_VHOST_TEXT)
        # cada resposta da página «Em preparação» leva o cabeçalho, também a de `/` (sem ele a página recarregava de 30 em 30 s)
        main = deploy.DEFAULT_VHOST_TEXT.split('location / {', 1)[1].split('}', 1)[0]
        self.assertIn('X-XDC-Soon 1', main)
        self.assertNotEqual(deploy.SOON_0818_DEFAULT_VHOST_TEXT, deploy.DEFAULT_VHOST_TEXT)

    def test_json_of_a_site_carries_its_state_so_an_open_page_switches_text(self):
        site = {'id': 'loja', 'offline': True, 'offline_mode': 'soon', 'offline_message': 'Em breve'}
        d = offline.payload(BRAND, site)
        self.assertEqual((d['mode'], d['message']), ('soon', 'Em breve'))
        self.assertEqual(d['v'], offline.payload(BRAND)['v'])            # mudar o estado não refaz o logótipo
        self.assertNotIn('mode', offline.payload(BRAND))
        html = offline.page(site, b=BRAND, mode='soon')
        self.assertIn('d.mode !== MODE', html)                         # a página aberta troca de texto sem recarregar
        self.assertIn("r.headers.get('x-xdc-soon') || r.headers.get('x-xdc-offline')", html)

    def test_changing_state_of_an_offline_site_reloads_nginx(self):
        """0.9.1: com o virtual host igual e só o ficheiro incluído diferente, o Nginx tem de ser recarregado (antes ficava no
        estado anterior: «Offline» em vez de «Em desenvolvimento»)."""
        import tempfile
        from pathlib import Path
        site = {'id': 'loja', 'runtime': 'static', 'public_dir': '.', 'build': 'none', 'domain': 'loja.test', 'access': 'domain',
                'offline': True, 'offline_mode': 'soon'}
        with tempfile.TemporaryDirectory() as tmp:
            conf = Path(tmp) / 'conf.d'
            conf.mkdir()
            calls = []
            real_path = deploy.Path

            def fake_path(p, *a):
                return conf if str(p) == '/etc/nginx/conf.d' else real_path(p, *a)
            with mock.patch.object(deploy, 'ensure_nginx_base'), mock.patch.object(offline, 'prepare', return_value=True), \
                    mock.patch('server.tunnel.covers', return_value=False), mock.patch.object(deploy, 'Path', side_effect=fake_path), \
                    mock.patch.object(deploy.system, 'run', side_effect=lambda cmd, **k: calls.append(cmd)):
                (conf / 'xdc-loja.conf').write_text(offline.apply(deploy.nginx_text(site), site))
                deploy.publish_nginx(site)
        self.assertIn(['systemctl', 'reload', 'nginx'], calls)

    def test_page_never_reloads_itself(self):
        html = offline.page({'id': 'x'}, b=BRAND)
        self.assertNotIn('location.reload', html)                      # só abre o site (location.replace) quando ele voltou
        self.assertIn('hits >= 2', html)

    def test_version_changes_with_colour_or_logo(self):
        a = offline.payload(BRAND)['v']
        self.assertNotEqual(a, offline.payload({**BRAND, 'accent': '#0ea5e9'})['v'])
        self.assertNotEqual(a, offline.payload({**BRAND, 'icon': 'data:image/png;base64,CCCC'})['v'])
        self.assertEqual(a, offline.payload(dict(BRAND))['v'])

    def test_writes_are_atomic(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'page.html'
            target.write_text('antiga')
            offline._write(target, 'nova')
            self.assertEqual(target.read_text(encoding='utf-8'), 'nova')
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ['page.html'])       # sem temporários esquecidos


class PageColorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from test_panel import shared_session
        except ImportError:
            from tests.test_panel import shared_session
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def tearDown(self):
        self.client.post('/api/branding/preset', json={'preset': ''}, headers=self.headers)
        self.client.post('/api/branding/page-color', json={'color': ''}, headers=self.headers)

    def test_chosen_colour_wins_over_the_brand_and_survives_a_preset(self):
        r = self.client.post('/api/branding/page-color', json={'color': '#0EA5E9'}, headers=self.headers)
        self.assertEqual(r.json()['page_color'], '#0ea5e9')
        self.assertEqual(offline.brand()['accent'], '#0ea5e9')
        self.client.post('/api/branding/preset', json={'preset': 'xdeltacore'}, headers=self.headers)
        self.assertEqual(offline.brand()['accent'], '#0ea5e9')                 # escolher outra marca não apaga a cor
        self.assertEqual(self.client.post('/api/branding/page-color', json={'color': 'red'}, headers=self.headers).status_code, 400)
        self.client.post('/api/branding/page-color', json={'color': ''}, headers=self.headers)
        self.assertEqual(offline.brand()['accent'], '#c9a45c')                 # de volta à cor da marca

    def test_preview_of_the_public_page(self):
        r = self.client.get('/api/branding/page-preview?mode=soon', headers=self.headers)
        self.assertEqual(r.status_code, 200)
        self.assertIn('data-mode="soon"', r.text)
        self.assertIn('https://xdeltacore.com', r.text)                        # assinatura «Engineering by X Delta Core» no rodapé
        self.assertNotIn('__XDC_SIGNATURE_JS__', r.text)
        self.assertIn("default-src 'none'", r.headers['content-security-policy'])


class MonitorTests(unittest.TestCase):
    def test_a_site_switched_off_in_the_panel_is_not_down(self):
        response = mock.Mock(status_code=503, headers={'x-xdc-offline': '1'})
        with mock.patch.object(ops, 'probe_client', return_value=mock.Mock(get=mock.Mock(return_value=response))):
            with mock.patch.object(offline.store, 'sites', return_value=[]):              # não depende da base criada por outros testes
                ok, _, detail = ops.check_monitor({'kind': 'http', 'target': 'https://loja.test'})
            sites = [{'id': 'loja', 'domain': 'loja.test', 'offline': True, 'offline_mode': 'soon'}]
            with mock.patch.object(offline.store, 'sites', return_value=sites):
                _, _, soon = ops.check_monitor({'kind': 'http', 'target': 'https://loja.test'})
        self.assertTrue(ok)
        self.assertEqual(detail, 'Offline no painel')
        self.assertEqual(soon, 'Em desenvolvimento no painel')          # cada estado com a sua frase

    def test_a_real_503_is_still_down(self):
        response = mock.Mock(status_code=503, headers={})
        with mock.patch.object(ops, 'probe_client', return_value=mock.Mock(get=mock.Mock(return_value=response))):
            ok, _, _ = ops.check_monitor({'kind': 'http', 'target': 'https://loja.test'})
        self.assertFalse(ok)


if __name__ == '__main__':
    unittest.main()
