"""Acesso de desenvolvimento: senha por site, sessões por navegador e o Nginx a perguntar ao painel em cada pedido."""
import re
import unittest
from unittest import mock

try:                                  # primeiro: aponta XDC_DATA para uma pasta temporária antes de carregar o servidor
    import test_panel
except ImportError:
    import tests.test_panel as test_panel
from fastapi.testclient import TestClient
from server import app as module, devaccess, offline, store

SITE = {'id': 'loja-dev', 'name': 'Loja', 'domain': 'loja.test', 'runtime': 'static', 'deployed_at': 1, 'access': 'domain',
        'offline': True, 'offline_mode': 'soon', 'dev_access': True}
PASSWORD = 'uma-senha-de-teste-42'
UA = 'Mozilla/5.0 Teste'


def gateway(**extra):
    return {'x-xdc-dev-key': devaccess.key(), 'x-xdc-dev-site': SITE['id'], 'x-xdc-dev-host': 'loja.test', 'x-xdc-dev-proto': 'https',
            'x-xdc-dev-ip': '203.0.113.7', 'origin': 'https://loja.test', 'user-agent': UA, **extra}


class DevAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        test_panel.shared_session()
        cls.client = TestClient(module.app)

    def setUp(self):
        store.save_site(dict(SITE))
        devaccess.set_password(SITE['id'], PASSWORD)
        devaccess._fails.clear()
        self.sleep = mock.patch.object(devaccess.time, 'sleep')
        self.sleep.start()

    def tearDown(self):
        self.sleep.stop()
        devaccess.disable(SITE['id'])
        store.execute('DELETE FROM sites WHERE id=?', (SITE['id'],))

    def login(self, password=PASSWORD, **headers):
        return self.client.post('/api/devaccess/login', json={'password': password}, headers=gateway(**headers))

    def check(self, cookie, **headers):
        return self.client.get('/api/devaccess/check', headers=gateway(**{'x-xdc-dev-cookie': cookie, **headers}))

    def token(self, response):
        match = re.search(r'__Host-xdcdev=([A-Za-z0-9_-]{43})', response.headers.get('set-cookie', ''))
        self.assertIsNotNone(match, response.headers.get('set-cookie'))
        return match[1]

    def test_right_password_gives_a_secure_cookie_for_this_browser_only(self):
        r = self.login()
        self.assertEqual(r.status_code, 200, r.text)
        cookie = r.headers['set-cookie']
        for flag in ('Secure', 'HttpOnly', 'Path=/', 'SameSite=lax'):
            self.assertIn(flag.lower(), cookie.lower())
        self.assertNotIn('domain=', cookie.lower())
        token = self.token(r)
        self.assertNotIn(token, str(store.query('SELECT token FROM dev_sessions')))            # só o hash fica guardado
        self.assertEqual(self.check(f'a=1; __Host-xdcdev={token}').status_code, 204)
        self.assertEqual(self.check(f'__Host-xdcdev={token}', **{'user-agent': 'Outro navegador'}).status_code, 401)
        self.assertEqual(self.check('').status_code, 401)                                     # sem cookie: não entra
        self.assertEqual(self.check('__Host-xdcdev=' + 'x' * 43).status_code, 401)            # cookie inventado

    def test_wrong_password_and_brute_force_are_refused(self):
        self.assertEqual(self.login('errada-errada').status_code, 401)
        for _ in range(4):
            self.login('errada-errada')
        r = self.login()                                                                     # até a certa fica bloqueada
        self.assertEqual(r.status_code, 429)
        self.assertIn('Retry-After', r.headers)
        self.assertEqual(self.login(**{'x-xdc-dev-ip': '198.51.100.9'}).status_code, 200)     # outro IP continua a poder

    def test_only_nginx_with_the_key_reaches_the_routes(self):
        self.assertEqual(self.login(**{'x-xdc-dev-key': 'f' * 64}).status_code, 404)
        self.assertEqual(self.client.post('/api/devaccess/login', json={'password': PASSWORD}).status_code, 404)
        self.assertEqual(self.check('', **{'x-xdc-dev-key': ''}).status_code, 404)

    def test_https_and_same_origin_are_required(self):
        self.assertEqual(self.login(**{'x-xdc-dev-proto': 'http'}).status_code, 403)
        self.assertEqual(self.login(**{'x-xdc-dev-proto': 'http', 'x-xdc-dev-fwd-proto': 'https'}).status_code, 200)   # Cloudflare Tunnel
        self.assertEqual(self.login(**{'origin': 'https://atacante.test'}).status_code, 403)
        self.assertEqual(self.login(**{'origin': ''}).status_code, 403)

    def test_new_password_or_leaving_dev_mode_ends_every_session(self):
        token = self.token(self.login())
        devaccess.set_password(SITE['id'], 'outra-senha-de-teste')
        self.assertEqual(self.check(f'__Host-xdcdev={token}').status_code, 401)
        token = self.token(self.login('outra-senha-de-teste'))
        store.save_site({**SITE, 'offline_mode': 'offline'})                                  # deixou de estar «Em desenvolvimento»
        devaccess._forget()
        self.assertEqual(self.check(f'__Host-xdcdev={token}').status_code, 401)
        self.assertEqual(self.login('outra-senha-de-teste').status_code, 404)

    def test_session_of_one_site_does_not_open_another(self):
        token = self.token(self.login())
        store.save_site({**SITE, 'id': 'outro-dev', 'domain': 'outro.test'})
        devaccess.set_password('outro-dev', PASSWORD)
        try:
            self.assertEqual(self.check(f'__Host-xdcdev={token}', **{'x-xdc-dev-site': 'outro-dev'}).status_code, 401)
        finally:
            devaccess.disable('outro-dev')
            store.execute('DELETE FROM sites WHERE id=?', ('outro-dev',))

    def test_logout_and_revoke(self):
        token = self.token(self.login())
        r = self.client.get('/api/devaccess/logout', headers=gateway(**{'x-xdc-dev-cookie': f'__Host-xdcdev={token}'}), follow_redirects=False)
        self.assertEqual(r.status_code, 303)
        self.assertIn('__Host-xdcdev=', r.headers['set-cookie'])
        self.assertEqual(self.check(f'__Host-xdcdev={token}').status_code, 401)
        token = self.token(self.login())
        self.assertEqual(devaccess.end_sessions(SITE['id']), 1)
        self.assertEqual(self.check(f'__Host-xdcdev={token}').status_code, 401)

    def test_panel_status_needs_a_panel_login(self):
        with TestClient(module.app) as anonymous:
            self.assertEqual(anonymous.get(f"/api/sites/{SITE['id']}/devaccess").status_code, 401)
        s = test_panel.shared_session()
        status = s['client'].get(f"/api/sites/{SITE['id']}/devaccess").json()
        self.assertTrue(status['configured'] and status['active'])
        self.assertNotIn('hash', str(status))

    def test_after_the_password_the_browser_goes_straight_to_the_site(self):
        r = self.login()
        self.assertEqual(r.json()['enter'], '/__xdc_dev/enter')
        go = lambda to: self.client.get('/api/devaccess/enter', params={'to': to}, headers=gateway(), follow_redirects=False)
        r = go('/produtos?id=3')
        self.assertEqual(r.status_code, 303)
        self.assertEqual(r.headers['location'], '/produtos?id=3')
        for evil in ('//atacante.test', '/\\atacante.test', 'https://atacante.test', '/x\ny', ''):
            self.assertEqual(go(evil).headers['location'], '/', evil)                          # nunca para outro site
        self.assertEqual(self.client.get('/api/devaccess/enter', params={'to': '/'}).status_code, 404)    # só pelo Nginx

    def test_access_ends_after_the_chosen_time(self):
        self.assertEqual(devaccess.minutes(SITE['id']), 60)                                   # 1 h por omissão
        r = self.login()
        self.assertIn('max-age=3600', r.headers['set-cookie'].lower())                         # o cookie morre no fim do prazo
        token = self.token(r)
        left = int(self.check(f'__Host-xdcdev={token}').headers['x-xdc-dev-left'])          # o Nginx manda Refresh com isto
        self.assertTrue(3590 <= left <= 3602, left)
        self.assertTrue(devaccess.set_minutes(SITE['id'], 15))                                # encurtar também encurta as sessões abertas
        left = int(self.check(f'__Host-xdcdev={token}').headers['x-xdc-dev-left'])
        self.assertTrue(890 <= left <= 902, left)
        self.assertIn('max-age=900', self.login().headers['set-cookie'].lower())
        store.execute('UPDATE dev_sessions SET expires=? WHERE site_id=?', (1, SITE['id']))   # prazo passou
        devaccess._forget()
        self.assertEqual(self.check(f'__Host-xdcdev={token}').status_code, 401)
        devaccess.set_password(SITE['id'], PASSWORD, 240)
        self.assertEqual(devaccess.minutes(SITE['id']), 240)
        devaccess.set_password(SITE['id'], PASSWORD)                                          # trocar a senha mantém o tempo
        self.assertEqual(devaccess.minutes(SITE['id']), 240)
        self.assertFalse(devaccess.set_minutes(SITE['id'], 240))

    def test_password_rules(self):
        for bad in ('curta', ' ' * 12, 'x' * 201):
            with self.assertRaises(ValueError):
                devaccess.validate_password(bad)


class NginxAndPageTests(unittest.TestCase):
    def test_snippet_gates_on_the_cookie_and_asks_the_panel(self):
        with mock.patch.object(offline, '_dev_active', return_value=True):
            text = offline.snippet(SITE)
        self.assertIn('auth_request /__xdc_dev/check;', text)
        self.assertIn('error_page 401 =503 /__xdc_offline.html;', text)
        self.assertIn('location = /__xdc_dev/login', text)
        self.assertIn('location = /__xdc_dev/enter', text)
        self.assertIn('(login|logout|check|enter)', text)
        self.assertIn('auth_request_set $xdc_dev_left $upstream_http_x_xdc_dev_left;', text)
        self.assertIn('add_header Refresh $xdc_dev_left always;', text)                       # a página volta a «Em preparação» no fim
        self.assertIn('limit_except POST', text)
        self.assertIn('proxy_pass_request_headers off;', text)                                # nada do visitante chega ao painel
        self.assertIn('include /etc/nginx/xdc-offline/_devkey.inc;', text)
        self.assertIn('internal;', text.split('location = /__xdc_dev/check')[1])
        self.assertLess(text.index('return 503;'), text.index('auth_request /__xdc_dev/check;'))   # sem cookie: 503 sem chamar o painel
        self.assertNotIn(devaccess.key(), text)                                               # a chave fica num ficheiro só de root

    def test_without_dev_access_nothing_changes(self):
        text = offline.snippet({**SITE, 'dev_access': False})
        self.assertNotIn('__xdc_dev', text)
        self.assertNotIn('auth_request', text)

    def test_page_only_has_the_hidden_form_when_dev_access_is_on(self):
        brand = {'name': 'Loja', 'logo': None, 'secondary': False, 'wordmark': None, 'joined': False, 'icon': None, 'favicon': None,
                 'accent': '#6c47ff', 'accent2': '#b14fe0'}
        with mock.patch.object(offline, '_dev_active', return_value=True):
            self.assertIn('var DEV = true === true,', offline.page(SITE, b=brand, mode='soon'))
            self.assertIn('var DEV = false === true,', offline.page(SITE, b=brand, mode='soon', preview=True))
            self.assertIn('var DEV = false === true,', offline.page(SITE, b=brand, mode='offline'))
            self.assertTrue(offline.payload(brand, SITE)['dev'])
        self.assertNotIn(PASSWORD, offline.page(SITE, b=brand, mode='soon'))
        html = offline.page(SITE, b=brand, mode='soon')
        self.assertIn('id="lock"', html)                                                      # o cadeado do canto inferior esquerdo
        self.assertIn("'/__xdc_dev/enter?to='", html)                                          # senha certa: segue logo para o site
        self.assertNotIn("code.classList.toggle('tap'", html)                                  # já não é o texto de cima
        self.assertIn('(1) | 0', html)                                                          # por omissão: um clique abre
        self.assertEqual(offline.dev_clicks(SITE), 1)
        self.assertEqual(offline.dev_clicks({**SITE, 'dev_clicks': 5}), 5)
        self.assertEqual(offline.dev_clicks({**SITE, 'dev_clicks': 99}), 1)                    # valor estranho: volta a 1
        with mock.patch.object(offline, '_dev_active', return_value=True):
            self.assertIn('(3) | 0', offline.page({**SITE, 'dev_clicks': 3}, b=brand, mode='soon'))
            self.assertEqual(offline.payload(brand, {**SITE, 'dev_clicks': 3})['clicks'], 3)   # páginas abertas mudam sozinhas

    def test_panel_saves_the_number_of_clicks(self):
        s = test_panel.shared_session()
        store.save_site(dict(SITE))
        devaccess.set_password(SITE['id'], PASSWORD)
        try:
            with mock.patch.object(offline, 'prepare'):
                r = s['client'].post(f"/api/sites/{SITE['id']}/offline", json={'offline': True, 'mode': 'soon', 'dev': True, 'dev_clicks': 4},
                                     headers={'x-csrf-token': s['csrf']})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(store.site(SITE['id'])['dev_clicks'], 4)
            self.assertEqual(s['client'].get(f"/api/sites/{SITE['id']}/devaccess").json()['clicks'], 4)
            r = s['client'].post(f"/api/sites/{SITE['id']}/offline", json={'offline': True, 'mode': 'soon', 'dev': True, 'dev_clicks': 11},
                                 headers={'x-csrf-token': s['csrf']})
            self.assertEqual(r.status_code, 422)                                               # 1 a 10
        finally:
            devaccess.disable(SITE['id'])
            store.execute('DELETE FROM sites WHERE id=?', (SITE['id'],))


if __name__ == '__main__':
    unittest.main()
