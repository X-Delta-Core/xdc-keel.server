"""Testes das funcionalidades adicionais: cofre de segredos, 2FA e vários administradores, firewalld, containers e Compose,
utilizadores de bases de dados, gestor de ficheiros, backups agendados, alertas, sites Python/Docker e certificado wildcard."""
import base64
import hashlib
import json
import os
import struct
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

try:
    from test_panel import config as site_config, shared_session  # unittest discover -s tests
except ImportError:  # python -m unittest tests.test_extras
    from tests.test_panel import config as site_config, shared_session
from server import accounts, alerts, backups, containers, dbusers, deploy, files, firewalld, nginx, store, system, vault


class VaultTests(unittest.TestCase):
    def test_roundtrip_and_prefix(self):
        sealed = vault.seal('segredo-muito-longo-123')
        self.assertTrue(sealed.startswith('enc:v1:'))
        self.assertNotIn('segredo', sealed)
        self.assertEqual(vault.unseal(sealed), 'segredo-muito-longo-123')
        self.assertEqual(vault.unseal('texto antigo em claro'), 'texto antigo em claro')

    def test_secrets_are_encrypted_in_the_database_but_transparent_to_callers(self):
        store.set_setting('cf:token:exemplo.pt', 'token-cloudflare-0123456789')
        raw = store.query("SELECT value FROM settings WHERE key='cf:token:exemplo.pt'")[0]['value']
        self.assertNotIn('token-cloudflare', raw)
        self.assertEqual(store.setting('cf:token:exemplo.pt'), 'token-cloudflare-0123456789')
        store.set_setting('preferencia', 'visivel')  # não é segredo: fica em claro
        self.assertIn('visivel', store.query("SELECT value FROM settings WHERE key='preferencia'")[0]['value'])

    def test_legacy_plaintext_is_migrated(self):
        store.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", ('git:token:abc123abc123', json.dumps('github_pat_legado_0123456789')))
        self.assertGreaterEqual(store.seal_existing_secrets(), 1)
        raw = store.query("SELECT value FROM settings WHERE key='git:token:abc123abc123'")[0]['value']
        self.assertNotIn('legado', raw)
        self.assertEqual(store.setting('git:token:abc123abc123'), 'github_pat_legado_0123456789')


class TotpTests(unittest.TestCase):
    def test_rfc6238_vector(self):
        # Segredo "12345678901234567890" em base32; vetor de teste da RFC 6238 (SHA-1, t=59).
        import base64
        secret = base64.b32encode(b'12345678901234567890').decode()
        self.assertEqual(accounts.totp_code(secret, at=59), '287082')

    def test_verify_window_and_garbage(self):
        secret = accounts.new_secret()
        self.assertTrue(accounts.totp_verify(secret, accounts.totp_code(secret)))
        self.assertTrue(accounts.totp_verify(secret, accounts.totp_code(secret, at=time.time() - 30)))
        self.assertFalse(accounts.totp_verify(secret, accounts.totp_code(secret, at=time.time() - 300)))
        self.assertFalse(accounts.totp_verify(secret, 'abc'))

    def test_totp_codes_work_once_and_confirmations_lock_after_failures(self):
        from fastapi import HTTPException
        secret = accounts.new_secret()
        salt = 'ab' * 16
        store.execute('DELETE FROM users WHERE username=?', ('confirma',))
        store.execute('INSERT INTO users(username,salt,password,role,totp_secret,totp_enabled) VALUES (?,?,?,?,?,1)',
                      ('confirma', salt, store.password_hash('palavra-certa-123', salt), 'admin', vault.seal(secret)))
        user = lambda: store.query('SELECT * FROM users WHERE username=?', ('confirma',))[0]
        code = accounts.totp_code(secret)
        self.assertTrue(accounts.verify_second_factor(user(), code))
        self.assertFalse(accounts.verify_second_factor(user(), code))          # o mesmo código não serve duas vezes
        for _ in range(accounts.CONFIRM_LIMIT):
            with self.assertRaises(HTTPException) as caught:
                accounts.confirm_identity(user(), 'errada-errada-1')
            self.assertEqual(caught.exception.status_code, 403)
        with self.assertRaises(HTTPException) as caught:                       # bloqueada, mesmo com a palavra-passe certa
            accounts.confirm_identity(user(), 'palavra-certa-123')
        self.assertEqual(caught.exception.status_code, 429)
        accounts._confirm_failures.clear()
        accounts.confirm_identity(user(), 'palavra-certa-123')

    def test_forged_forwarding_headers_never_pass_as_the_ssh_tunnel(self):
        from server import app as core

        class Req:
            def __init__(self, headers):
                self.client, self.headers = type('C', (), {'host': '127.0.0.1'})(), headers
        self.assertIsNone(core.forwarded_peer(Req({})))                                 # túnel SSH: sem cabeçalhos
        self.assertEqual(core.forwarded_peer(Req({'cf-connecting-ip': '127.0.0.1'})), '0.0.0.0')
        self.assertEqual(core.forwarded_peer(Req({'x-forwarded-for': '::1'})), '0.0.0.0')
        self.assertEqual(core.forwarded_peer(Req({'x-real-ip': '203.0.113.9'})), '203.0.113.9')

    def test_ssh_port_follows_drop_ins_and_lockout_checks_need_an_allow_rule(self):
        from server import features
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'sshd_config.d').mkdir()
            (root / 'sshd_config').write_text('Include ' + (root / 'sshd_config.d').as_posix() + '/*.conf\nPort 22\n')
            (root / 'sshd_config.d' / '10-porta.conf').write_text('Port 2222\n')
            self.assertEqual(features.ssh_port(root), 2222)                   # o drop-in vem primeiro e ganha
            (root / 'sshd_config.d' / '10-porta.conf').write_text('# nada\n')
            self.assertEqual(features.ssh_port(root), 22)
        deny = {'to': '22/tcp', 'action': 'DENY', 'from': 'Anywhere', 'comment': ''}
        mine = {'to': '22/tcp', 'action': 'ALLOW', 'from': '198.51.100.7', 'comment': ''}
        everyone = {'to': '22/tcp', 'action': 'LIMIT', 'from': 'Anywhere', 'comment': ''}
        self.assertFalse(features._ssh_allowed([deny, mine], 22))
        self.assertTrue(features._ssh_allowed([deny, everyone], 22))

    def test_mariadb_dumps_keep_routines_and_events(self):
        for command in (backups.dump_command('MariaDB / MySQL', 'loja'), backups.dump_command('MariaDB / MySQL', 'loja', 'maria', 'root')):
            self.assertIn('--routines', command)
            self.assertIn('--events', command)

    def test_console_closes_when_its_session_ends(self):
        from server import terminal
        store.execute('INSERT INTO sessions(token,csrf,expires,created,ip,agent) VALUES (?,?,?,?,?,?)', ('vivo', 'c', time.time() + 60, time.time(), '', ''))
        mk = lambda owner: type('T', (), {'owner': owner})()
        alive, gone = mk('vivo'), mk('terminado')
        self.assertEqual(terminal.orphans([alive, gone]), [gone])

    def test_permission_matrix(self):
        f = accounts.forbidden_for
        self.assertIsNone(f('viewer', 'GET', '/api/sites'))
        self.assertIsNotNone(f('viewer', 'POST', '/api/sites'))
        self.assertIsNone(f('viewer', 'POST', '/api/auth/logout'))
        self.assertIsNone(f('operator', 'POST', '/api/sites/x/deploy'))
        self.assertIsNotNone(f('operator', 'POST', '/api/firewall/rules'))
        self.assertIsNotNone(f('operator', 'POST', '/api/users'))
        self.assertIsNotNone(f('operator', 'GET', '/api/users'))
        self.assertIsNone(f('admin', 'POST', '/api/firewall/rules'))
        # segredos: «só leitura» não lê ficheiros, dados nem configurações; «operador» não edita configurações nem termina sessões
        for path in ('/api/files/site/loja/download', '/api/db/pg/loja/rows', '/api/config/nginx', '/api/backups/loja.sql'):
            self.assertIsNotNone(f('viewer', 'GET', path), path)
            self.assertIsNone(f('operator', 'GET', path), path)
        self.assertIsNone(f('viewer', 'GET', '/api/backup/center'))
        self.assertIsNotNone(f('operator', 'POST', '/api/config/nginx'))
        self.assertIsNotNone(f('operator', 'DELETE', '/api/sessions/abc'))

    def test_container_mounts_cannot_reach_the_panel_or_docker(self):
        from server import containers
        for source in ('/', '/run', '/var/run/docker.sock', '/run/docker.sock', '/var', '/var/lib', '/var/lib/xdc-panel', '/opt', '/opt/xdc-panel/server', '/var/lib/docker/volumes', '/etc/passwd'):
            self.assertTrue(containers._bad_mount(source), source)
        for source in ('dados', '/srv/xdc/stacks/app/data', '/mnt/disco', '/home/joao/app'):
            self.assertFalse(containers._bad_mount(source), source)

    def test_postgres_restore_replaces_existing_objects_atomically(self):
        for command in (backups.dump_command('PostgreSQL', 'loja'), backups.dump_command('PostgreSQL', 'loja', 'pg1', 'app')):
            self.assertIn('--clean', command)
            self.assertIn('--if-exists', command)
        for command in (backups.restore_command('PostgreSQL', 'loja'), backups.restore_command('PostgreSQL', 'loja', 'pg1', 'app')):
            self.assertIn('-1', command)

    def test_tuning_skips_values_pinned_by_ufw(self):
        from server import hardware
        read = lambda key: '0' if key.endswith('log_martians') else '1'
        item = lambda facts: next(p for p in hardware.build_plan(read=read, facts=facts) if p['id'] == 'log-martians')
        self.assertEqual(item({})['status'], 'todo')
        self.assertEqual(item({'ufw_sysctl': {'net.ipv4.conf.all.log_martians': '0'}})['status'], 'na')
        self.assertEqual(item({'ufw_sysctl': {'net.ipv4.conf.all.log_martians': '1'}})['status'], 'todo')


class AccountsApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def setUp(self):
        from server import app as module
        module.attempts.clear()

    def login(self, username, password, otp=''):
        c = TestClient(__import__('server.app', fromlist=['app']).app)
        r = c.post('/api/auth/login', json={'username': username, 'password': password, 'otp': otp})
        return c, r

    def test_roles_and_last_admin_protection(self):
        r = self.client.post('/api/users', json={'username': 'leitor', 'password': 'palavra-passe-leitor-1', 'role': 'viewer'}, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        uid = r.json()['id']
        c, login = self.login('leitor', 'palavra-passe-leitor-1')
        self.assertEqual(login.status_code, 200)
        h = {'x-csrf-token': login.json()['csrf']}
        self.assertEqual(c.get('/api/sites').status_code, 200)
        self.assertEqual(c.get('/api/users').status_code, 403)
        self.assertEqual(c.post('/api/sites', json=site_config(id='x1'), headers=h).status_code, 403)
        self.assertEqual(c.get('/api/auth/me').json()['role'], 'viewer')
        self.assertEqual(self.client.patch(f'/api/users/{uid}', json={'role': 'operator'}, headers=self.headers).json()['role'], 'operator')
        admin_id = next(u['id'] for u in self.client.get('/api/users').json() if u['username'] == 'tester')
        self.assertEqual(self.client.delete(f'/api/users/{admin_id}', headers=self.headers).status_code, 409)  # a própria conta
        self.assertEqual(self.client.patch(f'/api/users/{admin_id}', json={'role': 'viewer'}, headers=self.headers).status_code, 409)  # último admin
        self.assertEqual(self.client.delete(f'/api/users/{uid}', headers=self.headers).status_code, 200)

    def test_two_factor_login_flow(self):
        self.client.post('/api/users', json={'username': 'doisfatores', 'password': 'palavra-passe-2fa-1234', 'role': 'operator'}, headers=self.headers)
        c, login = self.login('doisfatores', 'palavra-passe-2fa-1234')
        h = {'x-csrf-token': login.json()['csrf']}
        setup = c.post('/api/auth/2fa/setup', headers=h).json()
        self.assertIn('otpauth://totp/', setup['uri'])
        self.assertEqual(c.post('/api/auth/2fa/enable', json={'code': '000000'}, headers=h).status_code, 400)
        enabled = c.post('/api/auth/2fa/enable', json={'code': accounts.totp_code(setup['secret'])}, headers=h).json()
        self.assertEqual(len(enabled['recovery_codes']), 8)
        stored = store.query("SELECT totp_secret FROM users WHERE username='doisfatores'")[0]['totp_secret']
        self.assertTrue(stored.startswith('enc:v1:'))  # segredo cifrado em repouso
        _, no_code = self.login('doisfatores', 'palavra-passe-2fa-1234')
        self.assertEqual(no_code.status_code, 401)
        self.assertTrue(no_code.json()['otp_required'])
        _, wrong = self.login('doisfatores', 'palavra-passe-2fa-1234', '123456')
        self.assertEqual(wrong.status_code, 401)
        _, ok = self.login('doisfatores', 'palavra-passe-2fa-1234', accounts.totp_code(setup['secret']))
        self.assertEqual(ok.status_code, 200)
        code = enabled['recovery_codes'][0]
        self.assertEqual(self.login('doisfatores', 'palavra-passe-2fa-1234', code)[1].status_code, 200)
        self.assertEqual(self.login('doisfatores', 'palavra-passe-2fa-1234', code)[1].status_code, 401)  # consumido
        uid = next(u['id'] for u in self.client.get('/api/users').json() if u['username'] == 'doisfatores')
        self.assertEqual(self.client.post(f'/api/users/{uid}/2fa/reset', headers=self.headers).status_code, 403)   # só com a sessão não chega
        self.assertEqual(self.client.post(f'/api/users/{uid}/2fa/reset', json={'confirm_password': 'a-test-password-1234'}, headers=self.headers).status_code, 200)
        self.assertEqual(self.login('doisfatores', 'palavra-passe-2fa-1234')[1].status_code, 200)
        self.client.delete(f'/api/users/{uid}', headers=self.headers)

    def test_branding_name_and_subtitle_are_editable_and_the_footer_rights_stay(self):
        r = self.client.post('/api/branding', json={'name': 'Meu Painel', 'subtitle': 'OUTRO'}, headers=self.headers).json()
        self.assertEqual((r['name'], r['subtitle']), ('Meu Painel', 'OUTRO'))
        r = self.client.post('/api/branding', json={'name': 'Meu Painel', 'subtitle': ''}, headers=self.headers).json()
        self.assertEqual(r['subtitle'], '')                               # sem subtítulo
        r = self.client.post('/api/branding', json={'name': 'Outro Nome'}, headers=self.headers).json()
        self.assertEqual((r['name'], r['subtitle']), ('Outro Nome', ''))  # sem subtítulo no pedido: não se mexe
        html = (Path(__file__).resolve().parent.parent / 'web' / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('xdeltacore.com', html)                          # o painel não liga a sites do autor
        self.assertNotIn('X DELTA CORE', html)                            # nem traz o nome do autor de fábrica
        self.client.post('/api/branding/preset', json={'preset': ''}, headers=self.headers)

    def test_techlab_brand_preset_applies_name_icon_wordmark_and_can_be_undone(self):
        r = self.client.post('/api/branding/preset', json={'preset': 'techlab'}, headers=self.headers).json()
        self.assertEqual((r['name'], r['subtitle'], r['preset']), ('TechLab', '', 'techlab'))
        self.assertEqual(r['icon'], '/assets/brand/tl-icon.png')
        self.assertEqual(r['wordmark'], {'dark': '/assets/brand/techlab-dark.png', 'light': '/assets/brand/techlab-light.png'})
        root = Path(__file__).resolve().parent.parent / 'web' / 'brand'
        for name in ('tl-icon.png', 'tl-icon-64.png', 'techlab-dark.png', 'techlab-light.png'):
            self.assertTrue((root / name).read_bytes().startswith(b'\x89PNG'), name)                # as imagens existem e são PNG
        self.assertEqual(self.client.get('/assets/brand/techlab-dark.png').status_code, 200)
        from server import accounts, screen
        brand = screen.current_brand()                                                              # o ecrã do monitor serve as mesmas imagens
        bare = lambda url: url.split('?', 1)[0]
        self.assertEqual((brand['name'], brand['subtitle'], bare(brand['icon']), bare(brand['wordmark']['dark'])), ('TechLab', '', '/brand/tl-icon.png', '/brand/techlab-dark.png'))
        self.assertRegex(brand['wordmark']['dark'], r'\?v=\d+$')          # muda com o ficheiro: o monitor nunca fica com o desenho antigo em cache
        for route in ('/brand/tl-icon.png', '/brand/techlab-dark.png', '/brand/techlab-light.png', '/brand/tl-icon-64.png'):
            self.assertIn(route, screen.KIOSK_ROUTES)
        self.assertIn('issuer=TechLab', accounts.otpauth_uri('ana', 'ABC'))                          # o autenticador e os alertas usam o nome da marca
        self.assertEqual(self.client.post('/api/branding/preset', json={'preset': 'nao-existe'}, headers=self.headers).status_code, 400)
        r = self.client.post('/api/branding/preset', json={'preset': ''}, headers=self.headers).json()
        self.assertEqual((r['name'], r['subtitle'], r['preset'], r['wordmark']), ('XDC Control', '', '', None))

    def test_x_delta_core_brand_preset_has_its_assets_and_gold_palette_and_xdc_stays_default(self):
        from server import accounts, alerts, screen
        default = self.client.get('/api/branding').json()
        self.assertEqual((default['name'], default['preset'], default['accent']), ('XDC Control', '', None))    # a XDC Control é a padrão
        r = self.client.post('/api/branding/preset', json={'preset': 'xdeltacore'}, headers=self.headers).json()
        self.assertEqual((r['name'], r['subtitle'], r['preset']), ('X Delta Core', '', 'xdeltacore'))
        # o X sem fundo é o ícone e o favicon (nada de quadrado); o iOS fica com o ícone com fundo
        self.assertEqual((r['icon'], r['favicon'], r['touch']), ('/assets/brand/xdc-mark.svg', '/assets/brand/xdc-mark.svg', '/assets/brand/xdc-icon.png'))
        self.assertEqual(r['wordmark'], {'dark': '/assets/brand/xdeltacore-dark.svg', 'light': '/assets/brand/xdeltacore-light.svg'})
        self.assertEqual(r['accent'], {'dark': '#c9a45c', 'light': '#8a6a2c'})
        root = Path(__file__).resolve().parent.parent / 'web' / 'brand'
        data = (root / 'xdc-icon.png').read_bytes()
        self.assertTrue(data.startswith(b'\x89PNG'))
        self.assertEqual(struct.unpack('>II', data[16:24]), (256, 256))
        for name in ('xdc-mark.svg', 'xdeltacore-dark.svg', 'xdeltacore-light.svg'):
            text = (root / name).read_text(encoding='utf-8')
            self.assertTrue(text.startswith('<svg xmlns="http://www.w3.org/2000/svg" viewBox='), name)
            for banned in ('<script', '<text', '<rect', 'href=', 'font-family'):                       # só formas: sem fundo, sem tipo de letra, sem ligações
                self.assertNotIn(banned, text, name)
            got = self.client.get('/assets/brand/' + name)
            self.assertEqual((got.status_code, got.headers['content-type'].split(';')[0]), (200, 'image/svg+xml'), name)
        favicon = (root.parent / 'favicon.svg').read_text(encoding='utf-8')
        self.assertNotIn('<rect', favicon)                                                            # o favicon padrão também deixou de ser um quadrado
        brand = screen.current_brand()
        self.assertEqual((brand['icon'].split('?')[0], brand['wordmark']['light'].split('?')[0], brand['accent']['dark']), ('/brand/xdc-mark.svg', '/brand/xdeltacore-light.svg', '#c9a45c'))
        for route in ('/brand/xdc-mark.svg', '/brand/xdc-icon.png', '/brand/xdeltacore-dark.svg', '/brand/xdeltacore-light.svg'):
            self.assertIn(route, screen.KIOSK_ROUTES)
        self.assertEqual(screen.KIOSK_ROUTES['/brand/xdc-mark.svg'][1], 'image/svg+xml')
        self.assertIn('issuer=X%20Delta%20Core', accounts.otpauth_uri('ana', 'ABC'))
        self.assertEqual(alerts._brand(), 'X Delta Core')                                             # assunto dos alertas
        r = self.client.post('/api/branding/preset', json={'preset': ''}, headers=self.headers).json()
        self.assertEqual((r['name'], r['preset'], r['accent']), ('XDC Control', '', None))


class FirewalldTests(unittest.TestCase):
    ZONE = '''public (active)
  target: default
  icmp-block-inversion: no
  interfaces: eth0
  sources:
  services: dhcpv6-client ssh
  ports: 80/tcp 8000-8010/tcp
  protocols:
  masquerade: no
  rich rules:
\trule family="ipv4" source address="203.0.113.5" port port="5432" protocol="tcp" accept
\trule port port="23" protocol="tcp" drop
'''

    def test_parse_zone(self):
        z = firewalld.parse_zone(self.ZONE)
        self.assertEqual(z['services'], ['dhcpv6-client', 'ssh'])
        self.assertEqual(z['ports'], ['80/tcp', '8000-8010/tcp'])
        self.assertEqual(len(z['rich']), 2)
        self.assertFalse(z['masquerade'])

    def test_rich_summary(self):
        s = firewalld.rich_summary('rule family="ipv4" source address="203.0.113.5" port port="5432" protocol="tcp" accept')
        self.assertEqual((s['action'], s['to'], s['from']), ('ALLOW', '5432/tcp', '203.0.113.5'))
        self.assertEqual(firewalld.rich_summary('rule port port="23" protocol="tcp" drop')['action'], 'DENY')

    def test_build_rich(self):
        self.assertEqual(firewalld.build_rich('deny', '23/tcp'), 'rule port port="23" protocol="tcp" drop')
        self.assertIn('limit value="6/m"', firewalld.build_rich('limit', '22/tcp'))
        self.assertIn('family="ipv4" source address="10.0.0.0/24"', firewalld.build_rich('allow', '5432/tcp', '10.0.0.0/24'))
        self.assertIn('6000-6010', firewalld.build_rich('allow', '6000:6010/udp', '2001:db8::/32'))
        with self.assertRaises(ValueError):
            firewalld.build_rich('allow', 'abc/tcp')

    def test_status_and_commands(self):
        calls = []

        def fake(*args, check=True, timeout=30):
            calls.append(args)
            if args == ('--state',):
                return 'running'
            if args == ('--get-default-zone',):
                return 'public'
            if args[1:] == ('--list-all',):
                return self.ZONE
            return ''
        with patch.object(firewalld, '_cmd', fake):
            st = firewalld.status()
            self.assertTrue(st['active'])
            self.assertEqual(st['defaults']['incoming'], 'reject')
            keys = [r['key'] for r in st['rules']]
            self.assertIn('service:ssh', keys)
            self.assertIn('port:80/tcp', keys)
            self.assertEqual(len(keys), 6)
            firewalld.add_rule('allow', '8443/tcp')
            self.assertIn(('--permanent', '--zone=public', '--add-port=8443/tcp'), calls)
            firewalld.remove_rule('port:80/tcp')
            self.assertIn(('--permanent', '--zone=public', '--remove-port=80/tcp'), calls)
            with self.assertRaises(ValueError):
                firewalld.remove_rule('rich:not-a-rule')
            firewalld.set_default('deny')
            self.assertIn(('--permanent', '--zone=public', '--set-target=DROP'), calls)


class ContainerTests(unittest.TestCase):
    def test_run_arguments_defaults_to_localhost_and_validates(self):
        args = containers.run_arguments(containers.ContainerIn(image='nginx:1.27', name='web', ports=['8080:80'], env={'A': 'b'}, volumes=['dados:/data'], memory='256m'))
        self.assertIn('127.0.0.1:8080:80', args)
        self.assertIn('no-new-privileges:true', args)
        self.assertEqual(args[:3], ['docker', 'run', '-d'])
        for bad in [dict(image='nginx; rm -rf /', name='web'), dict(image='nginx', name='Web Caps'), dict(image='nginx', name='web', ports=['abc']),
                    dict(image='nginx', name='web', volumes=['/var/run/docker.sock:/s']), dict(image='nginx', name='web', volumes=['/:/host']),
                    dict(image='nginx', name='web', env={'1BAD': 'x'}), dict(image='nginx', name='web', memory='lots')]:
            with self.assertRaises(ValueError, msg=str(bad)):
                containers.run_arguments(containers.ContainerIn(**bad))

    def test_compose_lint(self):
        cfg = {'services': {'app': {'privileged': True}, 'db': {'network_mode': 'host'}, 'x': {'cap_add': ['SYS_ADMIN']},
                            'y': {'volumes': [{'type': 'bind', 'source': '/var/run/docker.sock', 'target': '/s'}]},
                            'ok': {'ports': [{'published': '8080', 'host_ip': '127.0.0.1'}]}, 'pub': {'ports': [{'published': '9000'}]}}}
        errors, warnings = containers.lint(cfg)
        self.assertEqual(len(errors), 4)
        self.assertEqual(len(warnings), 1)
        self.assertIn('9000', warnings[0])
        self.assertEqual(containers.lint({'services': {'a': {'volumes': ['dados:/data']}}}), ([], []))


class DbUserTests(unittest.TestCase):
    def test_grants(self):
        pg = dbusers.grant_statements('postgresql', 'loja', 'app', 'readonly')
        self.assertTrue(any('GRANT SELECT ON ALL TABLES' in s for s in pg))
        self.assertFalse(any('INSERT' in s for s in pg))
        self.assertTrue(any('INSERT' in s for s in dbusers.grant_statements('postgresql', 'loja', 'app', 'readwrite')))
        my = dbusers.grant_statements('mariadb', 'loja', 'app', 'owner')
        self.assertIn("GRANT ALL PRIVILEGES ON `loja`.* TO 'app'@'localhost';", my)
        for engine, user in [('postgresql', 'x"; DROP ROLE y; --'), ('mariadb', "a'b"), ('oracle', 'ok')]:
            with self.assertRaises(ValueError):
                dbusers.grant_statements(engine, 'loja', user, 'owner')

    def test_password_rules(self):
        self.assertEqual(dbusers.check_password('Forte-Palavra_123'), 'Forte-Palavra_123')
        for bad in ['curta', "com'aspas-12345", 'com espaco 123456', 'x' * 200, 'barra\\invertida12']:
            with self.assertRaises(ValueError):
                dbusers.check_password(bad)


class FileManagerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp.name) / 'sub.exemplo.pt' / 'public_html'
        cls.root.mkdir(parents=True)

    def patched(self):
        return patch.object(files, 'root_for', lambda kind, ident: (self.root, 'sub.exemplo.pt', None))

    def test_resolve_blocks_escapes(self):
        from fastapi import HTTPException
        for bad in ['..', '../x', 'a/../../x', '/etc/passwd', 'a\\b']:
            with self.assertRaises(HTTPException, msg=bad):
                files.resolve(self.root, bad, must_exist=False)

    def test_upload_list_rename_delete(self):
        with self.patched():
            r = self.client.put('/api/files/domain/sub.exemplo.pt/upload?name=index.html', content=b'<h1>ola</h1>', headers=self.headers)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual((self.root / 'index.html').read_bytes(), b'<h1>ola</h1>')
            self.assertEqual(self.client.post('/api/files/domain/sub.exemplo.pt/mkdir', json={'path': '', 'name': 'img'}, headers=self.headers).status_code, 200)
            self.assertEqual(self.client.put('/api/files/domain/sub.exemplo.pt/upload?path=img&name=a.png', content=b'PNG', headers=self.headers).status_code, 200)
            names = [e['name'] for e in self.client.get('/api/files/domain/sub.exemplo.pt').json()['entries']]
            self.assertEqual(names, ['img', 'index.html'])
            self.assertEqual(self.client.put('/api/files/domain/sub.exemplo.pt/upload?name=../fuga.txt', content=b'x', headers=self.headers).status_code, 400)
            self.assertEqual(self.client.put('/api/files/domain/sub.exemplo.pt/upload?path=../..&name=x.txt', content=b'x', headers=self.headers).status_code, 400)
            self.assertEqual(self.client.post('/api/files/domain/sub.exemplo.pt/rename', json={'path': 'index.html', 'name': 'home.html'}, headers=self.headers).status_code, 200)
            self.assertTrue((self.root / 'home.html').exists())
            self.assertEqual(self.client.delete('/api/files/domain/sub.exemplo.pt?path=img', headers=self.headers).status_code, 200)
            self.assertFalse((self.root / 'img').exists())
            self.assertEqual(self.client.delete('/api/files/domain/sub.exemplo.pt?path=', headers=self.headers).status_code, 400)
            self.assertEqual(self.client.get('/api/files/domain/sub.exemplo.pt/download?path=home.html').content, b'<h1>ola</h1>')
            self.assertEqual([p.name for p in self.root.iterdir() if p.name.endswith('.part')], [])

    def test_upload_size_limit(self):
        with self.patched(), patch.object(files, 'MAX_UPLOAD', 10):
            r = self.client.put('/api/files/domain/sub.exemplo.pt/upload?name=grande.bin', content=b'x' * 50, headers=self.headers)
            self.assertEqual(r.status_code, 413)
            self.assertFalse((self.root / 'grande.bin').exists())

    def test_only_folder_domains_have_a_file_manager(self):
        self.assertEqual(self.client.get('/api/files/domain/nao-existe.pt').status_code, 404)


class BackupTests(unittest.TestCase):
    def test_remote_commands_are_argument_lists(self):
        p = Path('/x/loja-20260101.sql')
        cmd = backups.remote_command({'kind': 'rclone', 'target': 'b2:backups/xdc'}, p)
        self.assertEqual(cmd[:2], ['rclone', 'copyto'])
        self.assertTrue(cmd[-1].endswith('/loja-20260101.sql'))
        cmd = backups.remote_command({'kind': 'sftp', 'target': 'backup@10.0.0.2:/dados', 'port': 2222, 'key': '/root/.ssh/id_ed25519'}, p)
        self.assertIn('StrictHostKeyChecking=yes', cmd)
        self.assertIn('2222', cmd)
        for bad in [{'kind': 'rclone', 'target': 'b2:x; rm -rf /'}, {'kind': 'sftp', 'target': 'a@b:/c', 'key': 'relative'}, {'kind': 'sftp', 'target': '$(x)@b:/c', 'key': '/k'}, {'kind': 'none'}]:
            with self.assertRaises(ValueError, msg=str(bad)):
                backups.remote_command(bad, p)

    def test_due_logic(self):
        cfg = {**backups.DEFAULT, 'enabled': True, 'every_hours': 6}
        now = time.time()
        self.assertTrue(backups.due(cfg, None, now))
        self.assertFalse(backups.due(cfg, {'time': now - 3600}, now))
        self.assertTrue(backups.due(cfg, {'time': now - 7 * 3600}, now))
        self.assertFalse(backups.due({**cfg, 'enabled': False}, None, now))

    def test_retention_keeps_newest_per_database(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(backups, 'root', lambda: Path(tmp)):
            for i in range(5):
                f = Path(tmp) / f'loja-2026010{i}-120000-aaaaa{i}.sql'
                f.write_text('x')
                import os
                os.utime(f, (1_000_000 + i, 1_000_000 + i))
            (Path(tmp) / 'loja-pre-restore-20260101-120000-bbbbbb.sql').write_text('x')
            backups.apply_retention(2, log=lambda m: None)
            left = sorted(p.name for p in Path(tmp).glob('*.sql'))
            self.assertEqual(len(left), 3)  # 2 mais recentes + o pre-restore intocado
            self.assertIn('loja-pre-restore-20260101-120000-bbbbbb.sql', left)

    def test_commands_per_engine(self):
        self.assertEqual(backups.dump_command('PostgreSQL', 'loja')[:5], ['runuser', '-u', 'postgres', '--', 'pg_dump'])
        self.assertIn('exec', backups.restore_command('PostgreSQL', 'loja', 'pg1', 'app'))
        self.assertIn('ON_ERROR_STOP=1', backups.restore_command('PostgreSQL', 'loja'))


class AlertTests(unittest.TestCase):
    def test_cooldown_and_levels(self):
        cfg = {**alerts.DEFAULT, 'levels': ['warning', 'danger'], 'cooldown_hours': 6}
        items = [{'id': 'a', 'level': 'warning'}, {'id': 'b', 'level': 'update'}, {'id': 'c', 'level': 'danger'}]
        now = 1_000_000
        due = alerts.pending_alerts(items, cfg, {'c': now - 3600}, now)
        self.assertEqual([i['id'] for i in due], ['a'])
        due = alerts.pending_alerts(items, cfg, {'c': now - 7 * 3600}, now)
        self.assertEqual([i['id'] for i in due], ['a', 'c'])

    def test_api_never_returns_secrets(self):
        s = shared_session()
        c, h = s['client'], {'x-csrf-token': s['csrf']}
        body = {'enabled': True, 'levels': ['danger'], 'cooldown_hours': 3,
                'email': {'enabled': True, 'host': 'smtp.exemplo.pt', 'port': 587, 'security': 'starttls', 'username': 'u', 'sender': 'a@exemplo.pt', 'to': 'b@exemplo.pt', 'password': 'smtp-pass-123456'},
                'telegram': {'enabled': True, 'chat_id': '123', 'token': '123456:ABC-telegram-token'}}
        r = c.post('/api/alerts', json=body, headers=h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertNotIn('smtp-pass', r.text)
        self.assertNotIn('telegram-token', r.text)
        self.assertTrue(r.json()['smtp_password_set'])
        raw = store.query("SELECT value FROM settings WHERE key='alerts:smtp_password'")[0]['value']
        self.assertNotIn('smtp-pass', raw)
        with patch.object(alerts, 'send_email') as mail, patch.object(alerts, 'send_telegram') as tg:
            self.assertEqual(c.post('/api/alerts/test', json={'channel': 'email'}, headers=h).status_code, 200)
            self.assertEqual(c.post('/api/alerts/test', json={'channel': 'telegram'}, headers=h).status_code, 200)
            mail.assert_called_once()
            tg.assert_called_once()
        c.post('/api/alerts', json={**body, 'enabled': False}, headers=h)


class SiteRuntimeTests(unittest.TestCase):
    def test_python_and_docker_sites(self):
        ok = deploy.validate(site_config(runtime='python', start_command='.venv/bin/gunicorn app:app --bind 127.0.0.1:$PORT'))
        self.assertEqual(ok['runtime'], 'python')
        for bad in ['', '.venv/bin/gunicorn app:app; rm -rf /', 'python -c "import os"', '$(whoami)']:
            with self.assertRaises(ValueError, msg=bad):
                deploy.validate(site_config(runtime='python', start_command=bad))
        self.assertEqual(deploy.validate(site_config(runtime='docker', compose_file='docker-compose.yml'))['runtime'], 'docker')
        with self.assertRaises(ValueError):
            deploy.validate(site_config(runtime='docker', compose_file='../evil.yml'))

    def test_nginx_proxies_python_and_docker(self):
        for runtime in ('python', 'docker', 'node'):
            text = deploy.nginx_text(site_config(runtime=runtime, port=4100))
            self.assertIn('proxy_pass http://xdc_test_site_4100;', text)        # upstream com keepalive
            self.assertIn('server 127.0.0.1:4100 max_fails=0;', text)

    def test_python_unit_runs_validated_command(self):
        with patch.object(deploy.shutil, 'which', return_value=None):
            site = site_config(runtime='python', start_command='.venv/bin/uvicorn main:app --port $PORT')
            self.assertIn('exec .venv/bin/uvicorn', deploy._exec_start(site).replace('$$', '$'))


class WildcardTests(unittest.TestCase):
    def test_wildcard_certificate_covers_subdomains(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = Path(tmp)
            (live / 'wildcard.exemplo.pt').mkdir()
            for name in ('fullchain.pem', 'privkey.pem'):
                (live / 'wildcard.exemplo.pt' / name).write_text('x')
            with patch.object(nginx, 'LIVE', live):
                self.assertIsNotNone(nginx.cert_paths('loja.exemplo.pt'))
                self.assertIsNotNone(nginx.cert_paths('a.b.exemplo.pt'))
                self.assertIsNone(nginx.cert_paths('outro.com'))
                self.assertIn('wildcard.exemplo.pt', str(nginx.cert_paths('loja.exemplo.pt')[0]))
                self.assertIn('listen 443 ssl', nginx.server(['loja.exemplo.pt'], '    location / { return 200; }', 'sub-loja'))

    def test_exact_certificate_wins(self):
        with tempfile.TemporaryDirectory() as tmp:
            live = Path(tmp)
            for d in ('loja.exemplo.pt', 'wildcard.exemplo.pt'):
                (live / d).mkdir()
                for name in ('fullchain.pem', 'privkey.pem'):
                    (live / d / name).write_text('x')
            with patch.object(nginx, 'LIVE', live):
                self.assertIn('loja.exemplo.pt', str(nginx.cert_paths('loja.exemplo.pt')[0]))

    def test_certificate_endpoint_requires_cloudflare_mode(self):
        s = shared_session()
        c, h = s['client'], {'x-csrf-token': s['csrf']}
        store.execute('INSERT OR REPLACE INTO zones VALUES (?,?)', ('wild.pt', json.dumps({'name': 'wild.pt', 'mode': 'wildcard'})))
        self.assertEqual(c.post('/api/zones/wild.pt/certificate', headers=h).status_code, 400)
        store.execute('DELETE FROM zones WHERE name=?', ('wild.pt',))



class HardwareTests(unittest.TestCase):
    def test_temperature_levels_use_sensor_limits(self):
        from server import hardware as hw
        self.assertEqual(hw.level(40), 'ok')
        self.assertEqual(hw.level(65), 'warm')
        self.assertEqual(hw.level(78), 'hot')
        self.assertEqual(hw.level(92), 'critical')
        self.assertEqual(hw.level(61, high=60, critical=70), 'hot')
        self.assertEqual(hw.level(71, high=60, critical=70), 'critical')

    def test_parsers(self):
        from server import hardware as hw
        gpus = hw.parse_nvidia('NVIDIA GeForce RTX 3060, 54, 31, 28.40, 3, 812, 12288\n')
        self.assertEqual(gpus[0]['temperature'], 54.0)
        self.assertEqual(gpus[0]['memory_total'], 12288.0)
        self.assertEqual(hw.parse_nvidia('garbage'), [])
        self.assertEqual(hw.parse_smart_temperature('{"temperature":{"current":41}}'), 41.0)
        self.assertEqual(hw.parse_smart_temperature('{"ata_smart_attributes":{"table":[{"id":194,"raw":{"value":36}}]}}'), 36.0)
        self.assertIsNone(hw.parse_smart_temperature('nope'))
        disks = hw.parse_lsblk(json.dumps({'blockdevices': [
            {'name': 'nvme0n1', 'type': 'disk', 'size': '512110190592', 'model': 'Samsung SSD 970 ', 'rota': False, 'rm': False, 'tran': 'nvme',
             'children': [{'name': 'nvme0n1p1', 'type': 'part', 'mountpoints': ['/boot', None]}, {'name': 'nvme0n1p2', 'type': 'part', 'mountpoints': ['/']}]},
            {'name': 'sda', 'type': 'disk', 'size': '2000398934016', 'model': 'WDC', 'rota': True, 'rm': False, 'tran': 'sata'},
            {'name': 'loop0', 'type': 'loop'}]}))
        self.assertEqual([d['kind'] for d in disks], ['NVMe', 'HDD'])
        self.assertEqual(disks[0]['mounts'], ['/boot', '/'])
        slots = hw.parse_dmidecode_memory('Memory Device\n\tSize: 16 GB\n\tLocator: DIMM_A1\n\tType: DDR4\n\tConfigured Memory Speed: 3200 MT/s\n\nMemory Device\n\tSize: No Module Installed\n\tLocator: DIMM_B1\n')
        self.assertEqual(slots[0]['size'], 16 * 1024 ** 3)
        self.assertIsNone(slots[1]['size'])

    def test_tuning_plan_and_sysctl_file(self):
        from server import hardware as hw
        values = {'vm.swappiness': '60', 'net.core.somaxconn': '4096', 'fs.file-max': '1000', 'net.ipv4.tcp_syncookies': '1',
                  'net.ipv4.tcp_congestion_control': 'cubic', 'net.ipv4.tcp_available_congestion_control': 'reno cubic bbr'}
        plan = {p['id']: p for p in hw.build_plan(read=lambda k: values.get(k, ''), facts={'ram': 4 << 30, 'swap': 0, 'ntp': False, 'systemd': True, 'apt': True, 'linux': True})}
        self.assertEqual(plan['swappiness']['status'], 'todo')
        self.assertEqual(plan['somaxconn']['status'], 'ok')
        self.assertEqual(plan['file-max']['status'], 'todo')
        self.assertEqual(plan['syncookies']['status'], 'ok')
        self.assertEqual(plan['inotify']['status'], 'na')
        self.assertEqual(plan['bbr']['status'], 'todo')
        self.assertEqual(plan['swapfile']['status'], 'todo')
        self.assertEqual(plan['ntp']['status'], 'todo')
        self.assertEqual(plan['ssh-root']['op'], 'manual')
        text = hw.render_sysctl({'vm.swappiness': '10', 'net.ipv4.tcp_congestion_control': 'bbr'})
        self.assertIn('vm.swappiness = 10', text)
        self.assertIn('net.core.default_qdisc = fq', text)

    def test_endpoints_are_safe_on_any_platform(self):
        s = shared_session()
        c, h = s['client'], {'x-csrf-token': s['csrf']}
        t = c.get('/api/temperatures').json()
        self.assertIn('sensors', t)
        self.assertIn('thresholds', t)
        hw = c.get('/api/hardware').json()
        self.assertIn('cpu', hw)
        self.assertIn('disks', hw)
        self.assertIn('plan', c.get('/api/tuning').json())
        with patch('server.hardware.system.LINUX', False):
            self.assertEqual(c.post('/api/tuning/apply', json={'ids': ['swappiness']}, headers=h).status_code, 409)



class GithubLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def test_flow_requires_client_id_and_never_exposes_device_code(self):
        from server import githublink as gl
        self.client.post('/api/git/oauth/config', json={'client_id': ''}, headers=self.headers)
        self.assertEqual(self.client.get('/api/git/oauth').json()['client_id'], gl.DEFAULT_CLIENT_ID)
        with patch.object(gl, 'DEFAULT_CLIENT_ID', ''):
            self.assertEqual(self.client.post('/api/git/oauth/start', json={'scope': 'repo'}, headers=self.headers).status_code, 409)
        self.assertEqual(self.client.post('/api/git/oauth/config', json={'client_id': 'bad id!'}, headers=self.headers).status_code, 400)
        self.assertTrue(self.client.post('/api/git/oauth/config', json={'client_id': 'Ov23liExampleClient'}, headers=self.headers).json()['configured'])
        calls = []

        def fake(url, data):
            calls.append((url, data))
            if url == gl.DEVICE_URL:
                return {'device_code': 'SECRET-DEVICE-CODE', 'user_code': 'ABCD-1234', 'verification_uri': 'https://github.com/login/device', 'expires_in': 900, 'interval': 0}
            return {'error': 'authorization_pending'}
        with patch.object(gl, '_post', fake):
            started = self.client.post('/api/git/oauth/start', json={'scope': 'repo'}, headers=self.headers)
            self.assertEqual(started.status_code, 200, started.text)
            self.assertNotIn('SECRET-DEVICE-CODE', started.text)
            self.assertEqual(started.json()['user_code'], 'ABCD-1234')
            self.assertIn('repo', calls[0][1]['scope'])
            flow = started.json()['flow']
            self.assertEqual(self.client.post('/api/git/oauth/poll', json={'flow': flow}, headers=self.headers).json()['status'], 'pending')
            self.assertEqual(self.client.post('/api/git/oauth/poll', json={'flow': 'nope'}, headers=self.headers).json()['status'], 'expired')

    def test_poll_success_stores_encrypted_credential_and_denied(self):
        from server import githublink as gl, gitops
        responses = iter([{'device_code': 'D', 'user_code': 'WXYZ-9999', 'expires_in': 900, 'interval': 0},
                          {'access_token': 'gho_' + 'a' * 36, 'token_type': 'bearer'}])
        with patch.object(gl, '_post', lambda url, data: next(responses)), \
             patch.object(gitops, 'gh', lambda path, token=None, params=None, timeout=12: type('R', (), {'status_code': 200, 'headers': {'x-oauth-scopes': 'repo'}, 'json': lambda self: {'login': 'octo', 'avatar_url': 'x'}})()):
            flow = self.client.post('/api/git/oauth/start', json={'scope': 'repo'}, headers=self.headers).json()['flow']
            done = self.client.post('/api/git/oauth/poll', json={'flow': flow, 'label': 'Minha conta'}, headers=self.headers).json()
        self.assertEqual(done['status'], 'ok')
        self.assertEqual(done['credential']['login'], 'octo')
        self.assertNotIn('gho_', json.dumps(done))
        raw = store.query("SELECT value FROM settings WHERE key=?", ('git:token:' + done['credential']['id'],))[0]['value']
        self.assertNotIn('gho_', raw)
        with patch.object(gl, '_post', lambda url, data: {'device_code': 'D', 'user_code': 'Q', 'expires_in': 900, 'interval': 0} if url == gl.DEVICE_URL else {'error': 'access_denied'}):
            flow = self.client.post('/api/git/oauth/start', json={'scope': 'public'}, headers=self.headers).json()['flow']
            self.assertEqual(self.client.post('/api/git/oauth/poll', json={'flow': flow}, headers=self.headers).json()['status'], 'denied')
        cid = done['credential']['id']
        fake_pages = [[{'name': f'r{i}', 'full_name': f'octo/r{i}', 'owner': {'login': 'octo'}, 'private': i % 2 == 0, 'html_url': f'https://github.com/octo/r{i}', 'default_branch': 'main', 'language': 'Python'} for i in range(100)],
                      [{'name': 'ultimo', 'full_name': 'org/ultimo', 'owner': {'login': 'org'}, 'private': True, 'html_url': 'https://github.com/org/ultimo', 'default_branch': 'dev'}]]
        pages = iter(fake_pages)
        gl._repo_cache.clear()
        def fake_gh(path, token=None, params=None, timeout=12, headers=None):
            body = [{'login': 'org'}] if path == '/user/orgs' else next(pages)
            return type('R', (), {'status_code': 200, 'headers': {}, 'json': lambda self: body})()
        with patch.object(gitops, 'gh', fake_gh):
            r = self.client.get(f'/api/git/repos?credential={cid}').json()
        self.assertEqual(r['total'], 101)
        self.assertEqual(r['account']['private'], 51)
        self.assertEqual(r['account']['owners'], {'octo': 100, 'org': 1})
        self.assertEqual(r['account']['orgs'], ['org'])
        self.assertTrue(r['account']['private_access'])
        self.assertEqual(self.client.get(f'/api/git/repos?credential={cid}&q=ultimo').json()['repos'][0]['full_name'], 'org/ultimo')
        self.assertEqual(self.client.get('/api/git/repos?credential=inexistente').status_code, 400)
        gitops.delete_credential(cid)

    def test_operator_cannot_configure_oauth(self):
        from server import accounts
        self.assertIsNotNone(accounts.forbidden_for('operator', 'POST', '/api/git/oauth/start'))
        self.assertIsNone(accounts.forbidden_for('operator', 'GET', '/api/git/repos'))


class LiveUpdateTests(unittest.TestCase):
    def test_revision_changes_when_github_status_or_jobs_change(self):
        from server import app as module
        before = module.revision()
        store.set_setting('git:status:site:demo', {'checked': time.time(), 'current': 'a' * 40, 'remote': {'sha': 'b' * 40}, 'behind': True})
        after = module.revision()
        self.assertNotEqual(before, after)
        self.assertEqual(module.revision(), after)  # estável sem alterações
        store.set_setting('git:status:site:demo', {'checked': time.time() + 500, 'current': 'a' * 40, 'remote': {'sha': 'b' * 40}, 'behind': True})
        self.assertEqual(module.revision(), after)  # só o relógio mudou: a revisão não
        store.set_setting('git:status:site:demo', {'checked': time.time(), 'current': 'b' * 40, 'remote': {'sha': 'b' * 40}, 'behind': False})
        self.assertNotEqual(module.revision(), after)
        store.execute("DELETE FROM settings WHERE key='git:status:site:demo'")

    def test_live_payload_carries_revision(self):
        s = shared_session()
        self.assertEqual(len(s['client'].get('/api/live').json()['rev']), 12)

    def test_unchanged_remote_uses_etag_and_keeps_status(self):
        from server import gitops
        cfg = {'id': 'demo', 'repository': 'https://github.com/o/r', 'branch': 'main', 'commit': 'a' * 40}
        store.set_setting(gitops.status_key('site', 'demo'), {'checked': 0, 'current': 'a' * 40, 'remote': {'sha': 'a' * 40}, 'behind': False, 'etag': 'W/"abc"'})
        seen = {}

        def fake(path, token=None, params=None, timeout=12, headers=None):
            seen['headers'] = headers
            return type('R', (), {'status_code': 304, 'headers': {}, 'json': lambda self: {}})()
        with patch.object(gitops, 'gh', fake):
            out = gitops.project_status('site', cfg)
        self.assertEqual(seen['headers'], {'If-None-Match': 'W/"abc"'})
        self.assertFalse(out['behind'])
        self.assertEqual(out['remote']['sha'], 'a' * 40)
        store.execute("DELETE FROM settings WHERE key=?", (gitops.status_key('site', 'demo'),))


class ProjectAnalysisTests(unittest.TestCase):
    def analyze(self, files, **contents):
        from server import gitops
        return gitops.analyze_from(files, lambda p: contents.get(p))

    def test_frameworks_are_recognised_with_the_right_defaults(self):
        pk = lambda deps, scripts=None: json.dumps({'dependencies': deps, 'scripts': scripts or {'build': 'x', 'start': 'y'}})
        c = self.analyze(['package.json', 'src'], **{'package.json': pk({'next': '14', 'react': '18'})})[0]
        self.assertEqual((c['id'], c['runtime'], c['build']), ('nextjs', 'node', 'npm'))
        c = self.analyze(['package.json'], **{'package.json': pk({'react': '18', 'vite': '5'})})[0]
        self.assertEqual((c['label'], c['runtime'], c['public_dir']), ('React (Vite)', 'static', 'dist'))
        c = self.analyze(['package.json'], **{'package.json': pk({'react-scripts': '5'})})[0]
        self.assertEqual(c['public_dir'], 'build')
        c = self.analyze(['package.json'], **{'package.json': pk({'express': '4'})})[0]
        self.assertEqual((c['id'], c['runtime']), ('node-server', 'node'))
        c = self.analyze(['composer.json', 'artisan'], **{'composer.json': json.dumps({'require': {'laravel/framework': '^11'}})})[0]
        self.assertEqual((c['id'], c['runtime'], c['public_dir']), ('laravel', 'php', 'public'))
        self.assertEqual(self.analyze(['wp-content', 'wp-config-sample.php'])[0]['id'], 'wordpress')
        self.assertEqual(self.analyze(['index.php'])[0]['runtime'], 'php')
        c = self.analyze(['requirements.txt', 'main.py'], **{'requirements.txt': 'fastapi\nuvicorn'})[0]
        self.assertEqual((c['id'], c['runtime']), ('fastapi', 'python'))
        self.assertIn('uvicorn', c['start_command'])
        self.assertEqual(c['notes'], [])
        c = self.analyze(['requirements.txt'], **{'requirements.txt': 'flask'})[0]
        self.assertTrue(any('gunicorn' in n for n in c['notes']))
        self.assertEqual(self.analyze(['manage.py', 'requirements.txt'], **{'requirements.txt': 'django'})[0]['id'], 'django')
        c = self.analyze(['docker-compose.yml'])[0]
        self.assertEqual((c['runtime'], c['compose_file']), ('docker', 'docker-compose.yml'))
        self.assertEqual(self.analyze(['index.html', 'style.css'])[0]['runtime'], 'static')
        self.assertEqual(self.analyze(['README.md'])[0]['id'], 'static-unknown')

    def test_mixed_repository_ranks_and_offers_alternatives(self):
        cands = self.analyze(['package.json', 'docker-compose.yml', 'index.html'], **{'package.json': json.dumps({'dependencies': {'vite': '5'}, 'scripts': {'build': 'x'}})})
        self.assertEqual([c['id'] for c in cands][:2], ['vite', 'docker'])
        self.assertEqual(len({c['id'] for c in cands}), len(cands))
        self.assertTrue(all({'runtime', 'build', 'public_dir', 'confidence', 'reason', 'notes'} <= set(c) for c in cands))

    def test_bad_package_json_does_not_crash(self):
        self.assertTrue(self.analyze(['package.json'], **{'package.json': '{not json'}))


class SiteAccessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def test_manual_site_by_ip_port(self):
        cfg = deploy.validate(site_config(source='manual', access='ip', ip_port=8123, domain='', repository=''))
        self.assertEqual((cfg['source'], cfg['access'], cfg['ip_port'], cfg['domain']), ('manual', 'ip', 8123, ''))
        text = deploy.nginx_text(cfg)
        self.assertIn('listen 8123;', text)
        self.assertIn('server_name _;', text)
        self.assertNotIn('listen 80;', text)
        self.assertIn('listen 80;', deploy.nginx_text(deploy.validate(site_config())))
        for bad in [dict(source='manual', access='ip', ip_port=80, domain='', repository=''), dict(source='manual', access='ip', ip_port=None, domain=''),
                    dict(source='manual', runtime='node', access='domain'), dict(access='ip', ip_port=70000), dict(source='nope'), dict(access='nope')]:
            with self.assertRaises(ValueError, msg=str(bad)):
                deploy.validate(site_config(**bad))

    def test_create_and_change_access_with_conflict_detection(self):
        body = lambda **k: {'id': 'acesso-um', 'name': 'Acesso', 'source': 'manual', 'runtime': 'static', 'access': 'ip', 'ip_port': 8201, **k}
        r = self.client.post('/api/sites', json=body(), headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.client.post('/api/sites', json=body(id='acesso-dois'), headers=self.headers).status_code, 409)  # porta repetida
        self.assertEqual(self.client.post('/api/sites', json=body(id='acesso-tres', ip_port=8095), headers=self.headers).status_code, 409)  # porta do painel
        two = self.client.post('/api/sites', json=body(id='acesso-dois', ip_port=8202), headers=self.headers)
        self.assertEqual(two.status_code, 200, two.text)
        bad = self.client.post('/api/sites/acesso-um/access', json={'access': 'ip', 'ip_port': 8202}, headers=self.headers)
        self.assertEqual(bad.status_code, 409)
        ok = self.client.post('/api/sites/acesso-um/access', json={'access': 'domain', 'domain': 'novo.exemplo.pt'}, headers=self.headers)
        self.assertEqual(ok.status_code, 200, ok.text)
        saved = store.site('acesso-um')
        self.assertEqual((saved['access'], saved['domain'], saved['ip_port']), ('domain', 'novo.exemplo.pt', None))
        self.assertEqual(self.client.post('/api/sites/acesso-um/access', json={'access': 'domain', 'domain': 'x'}, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post('/api/sites/inexistente/access', json={'access': 'ip', 'ip_port': 8300}, headers=self.headers).status_code, 404)
        for sid in ('acesso-um', 'acesso-dois'):
            store.execute('DELETE FROM sites WHERE id=?', (sid,))

    def test_manual_site_file_manager_points_at_www(self):
        from server import files
        store.save_site(deploy.validate(site_config(id='manual-fm', source='manual', access='ip', ip_port=8333, domain='', repository='')))
        base, _, _ = files.root_for('site', 'manual-fm')
        self.assertEqual(base.name, 'www')
        store.execute('DELETE FROM sites WHERE id=?', ('manual-fm',))


class GithubWebFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def test_web_flow_needs_own_app_and_validates_state(self):
        from server import githublink as gl, gitops
        self.client.post('/api/git/oauth/config', json={'client_id': '', 'client_secret': ''}, headers=self.headers)
        self.assertFalse(self.client.get('/api/git/oauth').json()['web_ready'])
        self.assertEqual(self.client.post('/api/git/oauth/web/start', json={'scope': 'repo'}, headers=self.headers).status_code, 409)
        self.assertEqual(self.client.post('/api/git/oauth/config', json={'client_id': 'Ov23liMinhaApp12345', 'client_secret': 'curto'}, headers=self.headers).status_code, 400)
        cfg = self.client.post('/api/git/oauth/config', json={'client_id': 'Ov23liMinhaApp12345', 'client_secret': 'a' * 40}, headers=self.headers).json()
        self.assertTrue(cfg['web_ready'])
        self.assertNotIn('a' * 40, json.dumps(cfg))
        self.assertNotIn('a' * 40, store.query("SELECT value FROM settings WHERE key='github:oauth_client_secret'")[0]['value'])  # cifrado
        start = self.client.post('/api/git/oauth/web/start', json={'scope': 'repo'}, headers=self.headers).json()
        self.assertTrue(start['url'].startswith('https://github.com/login/oauth/authorize?client_id=Ov23liMinhaApp12345'))
        self.assertIn('/api/git/oauth/callback', start['callback_url'])
        state = start['url'].split('state=')[1].split('&')[0]
        anonymous = TestClient(__import__('server.app', fromlist=['app']).app)
        bad = anonymous.get('/api/git/oauth/callback?code=x&state=errado')
        self.assertEqual(bad.status_code, 200)
        self.assertIn('expirado', bad.text)
        responses = [{'access_token': 'gho_' + 'b' * 36}]
        with patch.object(gl, '_post', lambda url, data: responses[0]), \
             patch.object(gitops, 'gh', lambda path, token=None, params=None, timeout=12, headers=None: type('R', (), {'status_code': 200, 'headers': {}, 'json': lambda self: {'login': 'webuser', 'avatar_url': ''}})()):
            ok = anonymous.get(f'/api/git/oauth/callback?code=abc&state={state}')
            self.assertIn('data-result', ok.text)
            self.assertIn('webuser', ok.text)
            self.assertNotIn('gho_', ok.text)
            replay = anonymous.get(f'/api/git/oauth/callback?code=abc&state={state}')
            self.assertIn('expirado', replay.text)  # o state é de uso único
        cred = next(c for c in gitops.credentials() if c['login'] == 'webuser')
        gitops.delete_credential(cred['id'])
        denied = self.client.post('/api/git/oauth/web/start', json={'scope': 'public', 'popup': False}, headers=self.headers).json()
        state2 = denied['url'].split('state=')[1].split('&')[0]
        redirect = anonymous.get(f'/api/git/oauth/callback?error=access_denied&state={state2}', follow_redirects=False)
        self.assertEqual(redirect.status_code, 302)
        self.assertIn('github_error', redirect.headers['location'])
        self.client.post('/api/git/oauth/config', json={'client_id': '', 'client_secret': ''}, headers=self.headers)


class PanelUpdateSafetyTests(unittest.TestCase):
    def test_unsigned_commit_is_refused_when_signatures_are_required(self):
        from server import gitops
        store.set_setting('panel:update', {**gitops.PANEL_DEFAULT, 'require_verified': True})
        sha = 'c' * 40
        try:
            with patch.object(gitops, 'head', lambda *a, **k: {'sha': sha, 'message': 'x', 'verified': False}), patch.object(system, 'require_linux', lambda: None):
                with self.assertRaises(gitops.GitError) as ctx:
                    gitops.panel_apply(lambda m: None, sha)
            self.assertIn('assinatura', str(ctx.exception))
            with patch.object(gitops, 'head', lambda *a, **k: {'sha': 'd' * 40, 'message': 'x', 'verified': True}), patch.object(system, 'require_linux', lambda: None):
                with self.assertRaises(gitops.GitError) as ctx:
                    gitops.panel_apply(lambda m: None, sha)
            self.assertIn('mais recente', str(ctx.exception))  # a proposta já não é a mais recente
        finally:
            store.set_setting('panel:update', {})

    def test_update_only_touches_code_never_data(self):
        from server import gitops
        self.assertEqual(set(gitops.PANEL_FILES), {'server', 'web', 'scripts', 'requirements.txt', 'README.md', 'LICENSE', 'NOTICE', 'CLA.md', 'CONTRIBUTING.md', 'CHANGELOG.md'})
        self.assertNotIn(str(store.DATA), [str(gitops.PANEL_ROOT / n) for n in gitops.PANEL_FILES])

    def test_safe_extract_rejects_traversal_and_links(self):
        import io, tarfile
        from server import gitops
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode='w:gz') as tar:
            for name, data in [('repo-abc/server/app.py', b'x'), ('repo-abc/../escape.txt', b'bad'), ('/abs.txt', b'bad')]:
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            link = tarfile.TarInfo('repo-abc/link')
            link.type = tarfile.SYMTYPE
            link.linkname = '/etc/passwd'
            tar.addfile(link)
        with tempfile.TemporaryDirectory() as tmp:
            root = gitops._safe_extract(buf.getvalue(), tmp)
            self.assertTrue((root / 'server' / 'app.py').exists())
            self.assertFalse((Path(tmp).parent / 'escape.txt').exists())
            self.assertFalse((root / 'link').exists())


class BootstrapTests(unittest.TestCase):
    def test_installer_token_becomes_the_panel_update_credential(self):
        from server import bootstrap, gitops
        fake = type('R', (), {'status_code': 200, 'headers': {'x-oauth-scopes': ''}, 'json': lambda self: {'login': 'dono', 'avatar_url': ''}})()
        try:
            with patch.object(gitops, 'gh', lambda *a, **k: fake):
                cred = bootstrap.run('github_pat_' + 'a' * 60, 'https://github.com/X-Delta-Core/xdc-keel.server.git', 'main')
            cfg = gitops.panel_config()
            self.assertEqual(cfg['credential'], cred['id'])
            self.assertEqual(gitops.token_for(cred['id']), 'github_pat_' + 'a' * 60)
            raw = store.query("SELECT value FROM settings WHERE key=?", ('git:token:' + cred['id'],))[0]['value']
            self.assertNotIn('github_pat_', raw)
            with self.assertRaises(ValueError):
                bootstrap.run('github_pat_' + 'a' * 60, 'http://evil.example/x.git', 'main')
        finally:
            store.set_setting('panel:update', {})


class LinuxRegressionTests(unittest.TestCase):
    """Erros encontrados ao correr o painel num Ubuntu real."""

    def test_services_detail_survives_units_without_main_pid(self):
        from server import features
        rows = [{'name': 'ssh', 'manageable': True, 'active': 'active'}, {'name': 'inexistente', 'manageable': True, 'active': 'inactive'}]
        info = {'ssh.service': {'Id': 'ssh.service', 'MainPID': '812', 'MemoryCurrent': '4096'}, 'inexistente.service': {'Id': 'inexistente.service'}}
        with patch.object(features.system, 'services', lambda: rows), patch.object(features, '_show', lambda units, props: info):
            out = features.services_detail()
        self.assertEqual([r['pid'] for r in out], [812, None])

    def test_every_loopback_address_is_local_not_public(self):
        from server import features
        import socket
        from collections import namedtuple
        Addr = namedtuple('Addr', 'ip port')
        Conn = namedtuple('Conn', 'status type laddr raddr pid')
        conns = [Conn('LISTEN', socket.SOCK_STREAM, Addr('127.0.0.53', 53), (), None), Conn('LISTEN', socket.SOCK_STREAM, Addr('127.0.0.1', 5432), (), None),
                 Conn('LISTEN', socket.SOCK_STREAM, Addr('::1', 631), (), None), Conn('LISTEN', socket.SOCK_STREAM, Addr('0.0.0.0', 8095), (), None)]
        with patch.object(features.psutil, 'net_connections', lambda kind='inet': conns):
            by_port = {p['port']: p['exposure'] for p in features.ports()}
        self.assertEqual(by_port, {53: 'local', 5432: 'local', 631: 'local', 8095: 'public'})


class RepoAccessTests(unittest.TestCase):
    def test_limited_accounts_are_flagged_and_panel_credential_is_marked(self):
        from server import githublink as gl, gitops
        rows = [{'name': 'a', 'full_name': 'u/a', 'owner': 'u', 'private': False}]
        store.set_setting('git:credentials', [{'id': 'aaaaaaaaaaaa', 'label': 'Conta', 'login': 'u', 'kind': 'classic', 'scopes': 'read:org', 'purpose': None},
                                              {'id': 'bbbbbbbbbbbb', 'label': 'Atualizações do painel', 'login': 'u', 'kind': 'fine-grained', 'scopes': '', 'purpose': 'panel'}])
        try:
            with patch.object(gitops, 'token_for', lambda c: 'tok'), patch.object(gitops, 'gh', lambda *a, **k: type('R', (), {'status_code': 200, 'headers': {}, 'json': lambda self: []})()):
                self.assertFalse(gl.account_info('aaaaaaaaaaaa', rows)['private_access'])      # sem o âmbito «repo» não vê privados
                self.assertFalse(gl.account_info('bbbbbbbbbbbb', rows)['private_access'])      # fine-grained sem privados
                rows.append({'name': 'p', 'full_name': 'u/p', 'owner': 'u', 'private': True})
                self.assertTrue(gl.account_info('bbbbbbbbbbbb', rows)['private_access'])
                self.assertEqual(gl.account_info('bbbbbbbbbbbb', rows)['purpose'], 'panel')
        finally:
            store.set_setting('git:credentials', [])

    def test_bootstrap_marks_the_update_credential(self):
        from server import bootstrap, gitops
        fake = type('R', (), {'status_code': 200, 'headers': {'x-oauth-scopes': ''}, 'json': lambda self: {'login': 'dono', 'avatar_url': ''}})()
        try:
            with patch.object(gitops, 'gh', lambda *a, **k: fake):
                cred = bootstrap.run('github_pat_' + 'b' * 60, 'https://github.com/X-Delta-Core/xdc-keel.server.git', 'main')
            self.assertEqual(cred['purpose'], 'panel')
        finally:
            store.set_setting('panel:update', {})
            store.set_setting('git:credentials', [])


class PanelLockoutTests(unittest.TestCase):
    """Uma recomendação de firewall nunca pode fechar a porta pela qual o administrador está ligado."""

    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def recs_for(self, client_ip):
        from server import features
        request = type('Req', (), {'client': type('C', (), {'host': client_ip})()})()
        public = [{'port': 8095, 'proto': 'TCP', 'process': 'python', 'address': '0.0.0.0', 'exposure': 'public'}]
        fw = {'engine': 'ufw', 'active': False, 'rules': [], 'defaults': {}, 'ssh_port': 22}
        with patch.object(features, 'firewall', lambda: fw), patch.object(features, 'ports', lambda: public), patch.object(features.shutil, 'which', lambda n: None):
            return {r['id']: r for r in features.firewall_recommendations(request)['recommendations']}

    def test_lan_or_public_admin_gets_allow_from_own_ip_never_a_blanket_deny(self):
        for ip in ('192.168.1.50', '203.0.113.9', '10.0.0.4'):
            rec = self.recs_for(ip)['panel']
            self.assertEqual((rec['rule']['action'], rec['rule']['source']), ('allow', ip), ip)
            self.assertTrue(rec.get('then_deny'))

    def test_tunnel_admin_may_close_the_port(self):
        rec = self.recs_for('127.0.0.1')['panel']
        self.assertEqual((rec['rule']['action'], rec['rule']['source']), ('deny', 'any'))
        self.assertFalse(rec.get('then_deny'))

    def test_manual_rule_that_would_lock_out_is_refused(self):
        from server import features
        with patch.object(features, 'fw_engine', lambda: 'ufw'), patch.object(features.system, 'require_linux', lambda: None):
            r = self.client.post('/api/firewall/rules', json={'action': 'deny', 'port': '8095/tcp', 'source': 'any'}, headers=self.headers)
        self.assertIn(r.status_code, (200, 400))
        # o TestClient liga-se como «testclient», não como loopback: a regra tem de ser recusada
        self.assertEqual(r.status_code, 400)
        self.assertIn('painel', r.json()['detail'])


class TunnelOnlyTests(unittest.TestCase):
    def test_remote_peers_are_refused_unless_explicitly_allowed(self):
        from server import app as module
        for host in ('127.0.0.1', '::1', '::ffff:127.0.0.1'):
            self.assertTrue(module.is_loopback(host), host)
        for host in ('192.168.1.50', '203.0.113.9', 'testclient', ''):
            self.assertFalse(module.is_loopback(host), host)
        with patch.dict(os.environ, {'XDC_ALLOW_REMOTE': '0'}):
            module._access_cache['at'] = 0
            with TestClient(module.app) as remote:
                r = remote.get('/api/health')
                self.assertEqual(r.status_code, 403)
                self.assertTrue(r.json()['tunnel_required'])
                self.assertIn('ssh -L 8095:127.0.0.1:8095', r.json()['detail'])
                page = remote.get('/')
                self.assertEqual(page.status_code, 403)
                self.assertIn('túnel SSH', page.text)
        with TestClient(module.app) as allowed:  # XDC_ALLOW_REMOTE=1 nos testes
            self.assertEqual(allowed.get('/api/health').status_code, 200)


    def test_admin_can_switch_tunnel_requirement_with_password(self):
        from server import app as module
        s = shared_session()
        client, headers = s['client'], {'x-csrf-token': s['csrf']}
        try:
            self.assertTrue(client.get('/api/panel/access').json()['tunnel_only'] in {True, False})
            bad = client.post('/api/panel/access', json={'tunnel_only': False, 'password': 'errada-errada-1'}, headers=headers)
            self.assertEqual(bad.status_code, 403)
            ok = client.post('/api/panel/access', json={'tunnel_only': False, 'password': 'a-test-password-1234'}, headers=headers)
            self.assertEqual(ok.status_code, 200)
            self.assertEqual(store.setting('panel:access', {}), {'tunnel_only': False})
            back = client.post('/api/panel/access', json={'tunnel_only': True}, headers=headers)
            self.assertEqual(back.status_code, 200)
            self.assertEqual(store.setting('panel:access', {}), {'tunnel_only': True})
            status = client.get('/api/auth/status').json()
            self.assertIn('via_tunnel', status)
            self.assertIn('tunnel_only', status)
        finally:
            store.set_setting('panel:access', {})
            module._access_cache['at'] = 0


class HiddenPanelCredentialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def test_update_credential_is_invisible_everywhere(self):
        from server import gitops
        store.set_setting('git:credentials', [{'id': 'aaaaaaaaaaaa', 'label': 'Atualizações do painel', 'login': 'dono', 'kind': 'fine-grained', 'scopes': '', 'purpose': 'panel'},
                                              {'id': 'bbbbbbbbbbbb', 'label': 'Minha conta', 'login': 'dono', 'kind': 'classic', 'scopes': 'repo', 'purpose': None}])
        store.set_setting('git:token:aaaaaaaaaaaa', 'github_pat_' + 'z' * 60)
        store.set_setting('panel:update', {**gitops.PANEL_DEFAULT, 'credential': 'aaaaaaaaaaaa'})
        try:
            listed = self.client.get('/api/git/credentials').json()
            self.assertEqual([c['id'] for c in listed], ['bbbbbbbbbbbb'])
            self.assertNotIn('zzzz', json.dumps(listed))
            self.assertEqual(self.client.get('/api/git/repos?credential=aaaaaaaaaaaa').status_code, 400)
            cfg = self.client.get('/api/panel').json()['update']['config']
            self.assertIsNone(cfg['credential'])
            self.assertTrue(cfg['credential_hidden'])
            raw = store.query("SELECT value FROM settings WHERE key='git:token:aaaaaaaaaaaa'")[0]['value']
            self.assertNotIn('zzzz', raw)  # cifrado em repouso
            # guardar o formulário das atualizações não apaga a credencial interna
            self.client.post('/api/panel/config', json={'repository': gitops.PANEL_DEFAULT['repository'], 'branch': 'main', 'credential': None, 'auto_check': True, 'interval': 5, 'require_verified': False}, headers=self.headers)
            self.assertEqual(gitops.panel_config()['credential'], 'aaaaaaaaaaaa')
        finally:
            store.set_setting('git:credentials', [])
            store.set_setting('panel:update', {})


class ExplainTests(unittest.TestCase):
    def test_real_causes_are_named(self):
        from server import explain
        cases = {
            'useradd: cannot create directory /home/xdc-xdc-secret-8d8ba2': 'utilizador isolado',
            'fatal: could not read Username for https://github.com: terminal prompts disabled': 'recusou o acesso',
            'npm ERR! code ERESOLVE\nnpm ERR! ERESOLVE unable to resolve dependency tree': 'Conflito de dependências',
            'FATAL ERROR: Reached heap limit Allocation failed - JavaScript heap out of memory': 'sem memória',
            'write error: No space left on device': 'disco está cheio',
            'nginx: [emerg] unknown directive "listn" in /etc/nginx/conf.d/x.conf:3': 'Nginx recusou',
            'bash: npm: command not found': 'Node.js não está instalado',
            'Health check HTTP falhou. A release anterior será restaurada': 'não respondeu',
            'Could not resolve host: github.com': 'Sem ligação',
            'E: Could not get lock /var/lib/dpkg/lock-frontend': 'ocupado',
        }
        for text, expected in cases.items():
            info = explain.explain(text)
            self.assertIsNotNone(info, text)
            self.assertIn(expected, info['title'] + info['cause'], text)
            self.assertTrue(info['action'])
        self.assertIsNone(explain.explain('algo totalmente desconhecido'))
        self.assertIn('Detalhe técnico', explain.block(explain.explain('No space left on device'), 'df: cheio'))

    def test_failed_jobs_get_a_reason_block_in_the_log(self):
        from server import app as module
        job = module.enqueue('teste.falha', lambda log: (_ for _ in ()).throw(RuntimeError('useradd: cannot create directory /home/xdc-x')))
        for _ in range(40):
            row = store.query('SELECT status, log FROM jobs WHERE id=?', (job['job_id'],))[0]
            if row['status'] != 'queued' and row['status'] != 'running':
                break
            time.sleep(0.1)
        self.assertEqual(row['status'], 'failed')
        self.assertIn('✗ Não foi possível criar o utilizador isolado', row['log'])
        self.assertIn('O que fazer:', row['log'])
        self.assertIn('useradd: cannot create directory', row['log'])  # o erro técnico continua no log


class RuntimeTests(unittest.TestCase):
    def test_node_version_follows_engines(self):
        from server import runtimes
        pick = runtimes.pick_node_major
        self.assertEqual([pick(s) for s in (None, '>=18', '^20', '20.x', '18 || 20', '<=20', '~18.1', '24', '*')], [22, 22, 20, 20, 20, 20, 18, 24, 22])

    def test_projects_list_what_will_be_installed(self):
        from server import runtimes
        with patch.object(runtimes.shutil, 'which', lambda n: None), patch.object(runtimes, 'php_sockets', lambda: []):
            self.assertEqual(runtimes.project_needs({'runtime': 'node'}), ['Nginx', 'Node.js'])
            self.assertEqual(runtimes.project_needs({'runtime': 'static', 'build': 'npm'}), ['Nginx', 'Node.js'])
            self.assertEqual(runtimes.project_needs({'runtime': 'php'}), ['Nginx', 'PHP-FPM'])
            self.assertEqual(runtimes.project_needs({'runtime': 'docker'}), ['Nginx', 'Docker'])

    def test_site_users_never_live_in_home(self):
        from server import deploy
        calls = []
        with patch.object(deploy.system, 'run', lambda args, **k: calls.append(args) or ('' if args[0] != 'id' else (_ for _ in ()).throw(RuntimeError('no such user')))), \
             patch.object(Path, 'mkdir', lambda *a, **k: None), patch.object(deploy.safefs, 'chmod_dir', lambda *a: None):
            deploy.ensure_user('xdc-teste-abc123')
        useradd = next(c for c in calls if c[0] == 'useradd')
        self.assertIn('--no-create-home', useradd)
        self.assertNotIn('--create-home', useradd)
        self.assertTrue(useradd[useradd.index('--home-dir') + 1].replace('\\', '/').startswith(str(deploy.HOMES).replace('\\', '/')))
        self.assertFalse(any('/home/' in str(a) for a in useradd))


class TuningAndFirewallDepthTests(unittest.TestCase):
    def test_custom_values_are_validated_and_profiles_exist(self):
        from fastapi import HTTPException
        from server import hardware as hw
        plan = hw.build_plan(read=lambda k: '60' if 'swappiness' in k else '', facts={'ram': 4 << 30, 'swap': 0, 'linux': True})
        ids = {p['id'] for p in plan}
        for profile in hw.PROFILES.values():
            self.assertTrue(set(profile[3]) <= ids | {'bbr'}, profile[0])
        self.assertEqual(hw.clean_values({'swappiness': '15'}, plan), {'swappiness': '15'})
        for bad in ({'swappiness': '500'}, {'swappiness': 'abc'}, {'syncookies': '1'}, {'nope': '1'}):
            with self.assertRaises(HTTPException):
                hw.clean_values(bad, plan)
        self.assertEqual(next(p for p in plan if p['id'] == 'swappiness')['range']['max'], 100)
        self.assertTrue(hw._cmp('50', '100', '<='))
        self.assertFalse(hw._cmp('100', '50', '<='))

    def test_custom_value_reaches_the_sysctl_file(self):
        from server import hardware as hw
        with tempfile.TemporaryDirectory() as tmp, patch.object(hw, 'SYSCTL_FILE', Path(tmp) / '99.conf'), patch.object(hw.system, 'run', lambda *a, **k: ''):
            plan = hw.build_plan(read=lambda k: '60', facts={'ram': 4 << 30, 'swap': 1, 'linux': True})
            hw.apply_ids(['swappiness'], plan, lambda m: None, {'swappiness': '15'})
            self.assertEqual(hw.read_managed().get('vm.swappiness'), '15')

    def test_firewall_posture_and_categories(self):
        from server import features
        fake = {'engine': 'ufw', 'active': True, 'rules': [{'n': 1, 'to': '3306/tcp', 'action': 'ALLOW', 'from': 'Anywhere', 'comment': ''}, {'n': 2, 'to': '22/tcp', 'action': 'LIMIT', 'from': 'Anywhere', 'comment': ''}],
                'defaults': {'incoming': 'deny', 'outgoing': 'allow'}, 'jails': [], 'logging': 'off'}

        class Req:
            client = type('c', (), {'host': '127.0.0.1'})()
        features.invalidate()        # a leitura da firewall fica 6 s em cache: começar sem valores de outros testes
        with patch.object(features, 'firewall', lambda: fake), patch.object(features, 'ports', lambda: []), patch.object(features.shutil, 'which', lambda n: None):
            out = features.firewall_recommendations(Req())
        features.invalidate()
        ids = {r['id']: r for r in out['recommendations']}
        self.assertIn('unsafe-3306', ids)
        self.assertEqual(ids['unsafe-3306']['level'], 'critical')
        self.assertEqual(ids['unsafe-3306']['op'], 'remove')
        self.assertIn('logging', ids)
        self.assertEqual(ids['logging']['category'], 'Deteção')
        self.assertIn(out['grade'], 'ABCD')
        self.assertTrue(any(p['key'] == 'firewall' and p['state'] == 'ok' for p in out['posture']))
        self.assertTrue(any(p['key'] == 'ports' and p['state'] == 'bad' for p in out['posture']))


class ConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def test_info_and_windows_refusal(self):
        info = self.client.get('/api/terminal/info').json()
        self.assertIn('supported', info)
        if not info['supported']:
            r = self.client.post('/api/terminal/sessions', json={'password': 'a-test-password-1234'}, headers=self.headers)
            self.assertEqual(r.status_code, 409)

    def test_wrong_password_cannot_open_a_console_or_reboot(self):
        from server import terminal
        with patch.object(terminal, 'supported', lambda: True):
            r = self.client.post('/api/terminal/sessions', json={'password': 'errada-errada-1'}, headers=self.headers)
            self.assertEqual(r.status_code, 403)
        with patch.object(system, 'require_linux', lambda: None):
            r = self.client.post('/api/power', json={'action': 'reboot', 'password': 'errada-errada-1'}, headers=self.headers)
            self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.post('/api/power', json={'action': 'format', 'password': 'x'}, headers=self.headers).status_code, 400)

    def test_viewer_roles_cannot_touch_the_console_or_server_files(self):
        for role in ('viewer', 'operator'):
            for method, path in (('GET', '/api/terminal/info'), ('POST', '/api/terminal/sessions'), ('POST', '/api/power'), ('GET', '/api/files/server/root'), ('DELETE', '/api/files/server/root')):
                self.assertTrue(accounts.forbidden_for(role, method, path), (role, method, path))
        self.assertIsNone(accounts.forbidden_for('admin', 'GET', '/api/terminal/info'))

    def test_server_file_browser_lists_and_protects_system_folders(self):
        r = self.client.get('/api/files/server/root?path=')
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()['used'])
        for path in ('etc', 'usr', 'var'):
            self.assertEqual(self.client.delete('/api/files/server/root', params={'path': path}, headers=self.headers).status_code, 400 if (Path('/') / path).exists() else 404)
        with tempfile.TemporaryDirectory() as tmp:
            rel = str(Path(tmp)).replace('\\', '/').split(':', 1)[-1].lstrip('/')
            made = self.client.post('/api/files/server/root/mkdir', json={'path': rel, 'name': 'nova-pasta'}, headers=self.headers)
            self.assertEqual(made.status_code, 200, made.text)
            self.assertTrue((Path(tmp) / 'nova-pasta').is_dir())

    @unittest.skipUnless(system.LINUX and hasattr(os, 'fork'), 'PTY só em Linux')
    def test_real_terminal_roundtrip(self):
        import base64
        from server import terminal
        opened = self.client.post('/api/terminal/sessions', json={'password': 'a-test-password-1234', 'user': os.environ.get('USER') or 'root', 'cols': 90, 'rows': 24}, headers=self.headers)
        self.assertEqual(opened.status_code, 200, opened.text)
        sid = opened.json()['id']
        try:
            self.assertEqual(self.client.post(f'/api/terminal/sessions/{sid}/input', json={'data': 'echo XDC_$((20+22))\n'}, headers=self.headers).status_code, 200)
            self.assertEqual(self.client.post(f'/api/terminal/sessions/{sid}/resize', json={'cols': 120, 'rows': 40}, headers=self.headers).status_code, 200)
            t = terminal.SESSIONS[sid]
            output = b''
            for _ in range(60):
                with t.cond:
                    output = b''.join(d for _, d in t.chunks)
                if b'XDC_42' in output:
                    break
                time.sleep(0.1)
            self.assertIn(b'XDC_42', output)
        finally:
            self.assertEqual(self.client.delete(f'/api/terminal/sessions/{sid}', headers=self.headers).status_code, 200)
        self.assertNotIn(sid, terminal.SESSIONS)


class OpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def test_cron_validation_and_rendering(self):
        from server import ops
        good = ['*/15 * * * *', '0 3 * * 1-5', '@daily', '30 4 1,15 * *']
        bad = ['x y z', '* * * *', '$(rm -rf /) * * * *', '0 3 * * *; reboot']
        self.assertTrue(all(ops.SCHEDULE.match(s) for s in good))
        self.assertFalse(any(ops.SCHEDULE.match(s) for s in bad))
        text = ops._cron_render([{'id': 'abcd1234', 'name': 'Backup', 'schedule': '0 3 * * *', 'user': 'root', 'command': "date +%F", 'enabled': True}, {'id': 'ffff0000', 'name': 'Off', 'schedule': '@daily', 'user': 'root', 'command': 'true', 'enabled': False}])
        self.assertIn('0 3 * * * root date +\\%F >> ', text)
        self.assertNotIn('ffff0000', text)
        r = self.client.post('/api/ops/cron', json={'name': 'x', 'schedule': '0 3 * * *; reboot', 'user': 'root', 'command': 'true'}, headers=self.headers)
        self.assertEqual(r.status_code, 400)
        r = self.client.post('/api/ops/cron', json={'name': 'x', 'schedule': '0 3 * * *', 'user': 'root', 'command': 'a\nb'}, headers=self.headers)
        self.assertEqual(r.status_code, 400)

    def test_ssh_key_parsing_and_fingerprint(self):
        from server import ops
        blob = base64.b64encode(b'x' * 51).decode()
        line = f'ssh-ed25519 {blob} portatil'
        m = ops.KEY.match(line)
        self.assertTrue(m)
        self.assertTrue(ops._fingerprint(m[2]).startswith('SHA256:'))
        for bad in ('ssh-ed25519', 'rm -rf /', f'ssh-ed25519 {blob}\nssh-rsa AAAA', 'ssh-dss AAAA x'):
            self.assertIsNone(ops.KEY.match(bad), bad)

    def test_uptime_goes_down_after_two_failures_and_recovers_with_alerts(self):
        from server import alerts, ops
        sent = []
        store.set_setting('ops:uptime', [{'id': 'aaaa1111', 'name': 'Site', 'kind': 'http', 'target': 'https://exemplo.pt', 'interval': 1, 'enabled': True}])
        store.set_setting('ops:uptime_state', {})
        results = iter([(True, 20, 'HTTP 200'), (False, 8000, 'timeout'), (False, 8000, 'timeout'), (True, 30, 'HTTP 200')])
        try:
            with patch.object(ops, 'check_monitor', lambda m: next(results)), patch.object(alerts, 'config', lambda: {'enabled': True}), patch.object(alerts, 'dispatch', lambda s, b, c=None, level='', event=None: sent.append(s)):
                now = 1_000_000.0
                for i in range(4):
                    ops.tick(now + i * 120)
            state = ops._state()['aaaa1111']
            self.assertTrue(state['up'])
            self.assertEqual(len(sent), 2)
            self.assertIn('em baixo', sent[0])
            self.assertIn('voltou', sent[1])
            listing = self.client.get('/api/ops/uptime').json()
            self.assertEqual(listing['monitors'][0]['uptime'], 50.0)
            bad = self.client.post('/api/ops/uptime', json={'name': 'x', 'kind': 'http', 'target': 'ftp://x', 'interval': 2}, headers=self.headers)
            self.assertEqual(bad.status_code, 400)
        finally:
            store.set_setting('ops:uptime', [])
            store.set_setting('ops:uptime_state', {})

    def test_maintenance_listing_and_guard(self):
        r = self.client.get('/api/ops/maintenance')
        self.assertEqual(r.status_code, 200)
        self.assertIn('disks', r.json())
        if not system.LINUX:
            self.assertEqual(self.client.post('/api/ops/maintenance/clean', json={'ids': ['apt']}, headers=self.headers).status_code, 409)
        self.assertTrue(accounts.forbidden_for('operator', 'GET', '/api/ops/access'))

    def test_audit_export_is_complete_admin_only_and_safe_for_spreadsheets(self):
        from server import accounts, store
        self.assertTrue(accounts.forbidden_for('operator', 'GET', '/api/audit/export'))
        self.assertIsNone(accounts.forbidden_for('admin', 'GET', '/api/audit/export'))
        for i in range(250):
            store.audit('test.export', f'linha {i}')
        store.audit('test.export', '=HYPERLINK("http://x")')
        client = self.client
        r = client.get('/api/audit/export')
        self.assertEqual(r.status_code, 200)
        self.assertIn('attachment', r.headers['content-disposition'])
        lines = r.text.lstrip('﻿').splitlines()
        self.assertEqual(lines[0], 'time_utc,actor,action,detail')
        self.assertGreater(len(lines), 250)  # mais do que as 200 linhas do ecrã
        self.assertNotIn('=HYPERLINK', ''.join(l for l in lines if l.startswith('=')))
        self.assertIn("'=HYPERLINK", r.text)
        self.assertEqual(client.get('/api/audit/export?format=json').status_code, 200)

    def test_maintenance_listing_survives_slow_commands(self):
        """Num servidor com discos enormes o `du` pode exceder o tempo: a página continua a abrir (regressão vista no CI em Linux)."""
        from server import ops

        def slow(*a, **k):
            raise RuntimeError('timed out')
        ops._top_cache.update(at=0, rows=[])
        with patch.object(system, 'LINUX', True), patch.object(system, 'run', slow), patch.object(ops, '_rotated_logs', lambda: []), patch.object(ops, '_linux_root', lambda: False):
            r = self.client.get('/api/ops/maintenance')
        ops._top_cache.update(at=0, rows=[])
        self.assertEqual(r.status_code, 200, r.text)


class SiteUserHomeTests(unittest.TestCase):
    def test_old_users_with_home_in_slash_home_are_migrated_and_repaired(self):
        from server import deploy
        calls = []

        def fake(args, **k):
            calls.append(list(args))
            return 'caminho/root-owned' if args[0] == 'find' else ''
        import types
        fake_pwd = types.SimpleNamespace(getpwnam=lambda n: types.SimpleNamespace(pw_dir='/home/xdc-velho'))
        with patch.dict('sys.modules', {'pwd': fake_pwd}), patch.object(deploy.system, 'run', fake), patch.object(Path, 'mkdir', lambda *a, **k: None), patch.object(deploy.safefs, 'chmod_dir', lambda *a: None):
            deploy.ensure_user('xdc-velho')
        flat = [' '.join(c) for c in calls]
        self.assertTrue(any(c.startswith('usermod --home') and 'homes' in c.replace('\\', '/') for c in flat), flat)
        self.assertTrue(any(c.startswith('chown -R xdc-velho:xdc-velho') for c in flat), flat)

    def test_commands_run_with_a_writable_home_and_quiet_npm(self):
        from server import deploy
        seen = {}
        with patch.object(deploy.system, 'run', lambda args, **k: seen.update(env=k.get('env'), args=args) or ''):
            deploy.as_user('xdc-site-abc123', ['npm', 'ci'])
        # o ambiente vai limpo (env -i): só o que se passa explicitamente, nada do painel
        self.assertEqual(seen['args'][:2], ['env', '-i'])
        self.assertIsNone(seen['env'])
        upto = seen['args'].index('runuser')
        env = dict(a.split('=', 1) for a in seen['args'][2:upto])
        self.assertNotIn('XDC_SECRET_KEY', env)
        home = env['HOME'].replace('\\', '/')
        self.assertIn('/homes/xdc-site-abc123', home)
        self.assertTrue(env['npm_config_cache'].replace('\\', '/').startswith(home))
        self.assertTrue(env['XDG_CONFIG_HOME'].replace('\\', '/').startswith(home))
        self.assertEqual(env['npm_config_update_notifier'], 'false')

    def test_real_npm_error_wins_over_a_harmless_peer_dependency_warning(self):
        from server import explain
        log = 'npm warn ERESOLVE overriding peer dependency\nnpm error code EACCES\nnpm error Your cache folder contains root-owned files'
        self.assertIn('pasta pessoal', explain.explain(log)['title'])
        self.assertIn('Conflito', explain.explain('npm error code ERESOLVE\nnpm error unable to resolve dependency tree')['title'])


class SnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def test_encrypted_snapshot_roundtrip_and_validation(self):
        import io
        import tarfile
        from fastapi import HTTPException
        from server import snapshots
        store.set_setting('snap:marker', 'antes')
        name = snapshots.create('teste', passphrase='uma-palavra-passe', log=lambda m: None)
        self.assertTrue(name.endswith('.enc'))
        self.assertEqual(oct((snapshots.folder() / name).stat().st_mode & 0o777), oct(0o600) if os.name != 'nt' else oct((snapshots.folder() / name).stat().st_mode & 0o777))
        raw = (snapshots.folder() / name).read_bytes()
        self.assertNotIn(b'SQLite format 3', raw)
        with self.assertRaises(HTTPException):
            snapshots.restore(name, '', log=lambda m: None)
        with self.assertRaises(HTTPException):
            snapshots.restore(name, 'errada-errada', log=lambda m: None)
        store.set_setting('snap:marker', 'depois')
        snapshots.restore(name, 'uma-palavra-passe', log=lambda m: None)
        self.assertEqual(store.setting('snap:marker'), 'antes')
        self.assertTrue(any('antes-de-restaurar' in s['name'] for s in snapshots.listing()))
        for s in snapshots.listing():
            (snapshots.folder() / s['name']).unlink()

    def test_plain_snapshot_api_and_traversal_guard(self):
        import io
        import tarfile
        from fastapi import HTTPException
        from server import snapshots
        self.assertEqual(self.client.get('/api/panel/snapshots').status_code, 200)
        self.assertEqual(self.client.post('/api/panel/snapshots', json={'passphrase': 'curta'}, headers=self.headers).status_code, 400)
        for bad in ('../x', 'a/b', 'x;rm'):
            self.assertEqual(self.client.get(f'/api/panel/snapshots/{bad}/download').status_code, 404)
        # um tar malicioso não escreve fora das pastas permitidas
        evil = snapshots.folder() / '20200101-000000-mau.tar.gz'
        with tarfile.open(evil, 'w:gz') as tar:
            info = tarfile.TarInfo('../../fora.txt'); info.size = 1; tar.addfile(info, io.BytesIO(b'x'))
        with self.assertRaises(HTTPException):
            snapshots.restore(evil.name, '', log=lambda m: None)
        self.assertFalse((snapshots.folder().parent.parent / 'fora.txt').exists())
        evil.unlink()
        self.assertTrue(accounts.forbidden_for('operator', 'GET', '/api/panel/snapshots'))


class InstallerScriptTests(unittest.TestCase):
    """O instalador corre num servidor real; aqui garantimos as regras que já falharam ou que o utilizador exige."""
    script = (Path(__file__).resolve().parent.parent / 'scripts' / 'install.sh').read_text(encoding='utf-8')

    def test_env_file_has_no_inline_comments(self):
        # o systemd lê «XDC_BIND=0.0.0.0   # texto» como valor inteiro e o painel não arranca
        block = self.script.split("cat > $ENV_FILE <<ENV\n", 1)[1].split('\nENV\n', 1)[0]
        for line in block.splitlines():
            if line and not line.startswith('#'):
                self.assertNotIn(' #', line, line)

    def test_no_crlf_line_endings(self):
        self.assertNotIn('\r', self.script)

    def test_final_message_guides_the_user(self):
        for text in ('TUDO PRONTO', 'DASHBOARD ATIVO', 'ssh -L $PORT:127.0.0.1:$PORT', 'http://127.0.0.1:$PORT', 'chave de instalação'):
            self.assertIn(text, self.script)

    def test_purge_removes_everything_the_panel_created(self):
        for text in ('/etc/cron.d/xdc-panel', '/etc/sudoers.d/xdc-console', '/etc/sysctl.d/99-xdc-tuning.conf', '/etc/ssh/sshd_config.d/99-xdc.conf',
                     'xdc-site-*.service', 'Managed by XDC', 'userdel -r', '/srv/xdc', '"$DATA"'):
            self.assertIn(text, self.script)

    def test_uninstall_runs_from_a_copy(self):
        self.assertIn('XDC_UNINSTALL_COPY', self.script)

    def test_script_has_no_bom_and_ships_all_docs(self):
        raw = (Path(__file__).resolve().parent.parent / 'scripts' / 'install.sh').read_bytes()
        self.assertTrue(raw.startswith(b'#!'))  # um BOM antes do #! estraga o script
        for doc in ('LICENSE', 'NOTICE', 'CLA.md', 'CONTRIBUTING.md', 'CHANGELOG.md'):
            self.assertIn(doc, self.script)

    def test_script_works_when_piped_from_curl(self):
        """Em `curl | bash` não existe BASH_SOURCE: com `set -u` qualquer uso sem valor por defeito rebenta (visto na VM)."""
        import re
        lines = self.script.splitlines()
        for n, line in enumerate(lines):
            if re.search(r'\$\{BASH_SOURCE\[0\]\}', line):  # só vale logo a seguir a confirmar que o ficheiro existe
                self.assertIn('-f ${BASH_SOURCE[0]:-}', ' '.join(lines[max(0, n - 2):n + 1]))


class ProvenanceTests(unittest.TestCase):
    """A assinatura do autor em cada ficheiro e a travagem do arranque quando é removida (LICENSE, secção 2e)."""
    root = Path(__file__).resolve().parent.parent

    def test_every_source_file_is_signed(self):
        from server import provenance
        self.assertEqual(provenance.problems(self.root), [])

    def test_signature_depends_on_the_file_path(self):
        from server import provenance
        self.assertNotEqual(provenance.signature('server/app.py'), provenance.signature('server/store.py'))
        self.assertEqual(len(provenance.signature('server/app.py')), 16)

    def test_missing_or_forged_signature_stops_startup(self):
        from server import provenance
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / 'server').mkdir()
            good = base / 'server' / 'ok.py'
            good.write_text('# ' + provenance.header_text('server/ok.py') + '\nprint(1)\n', encoding='utf-8')
            self.assertEqual(provenance.problems(base), [])
            (base / 'server' / 'bare.py').write_text('print(2)\n', encoding='utf-8')                     # copiado sem assinatura
            (base / 'server' / 'forged.py').write_text('# XDC-SIG:0123456789abcdef\nprint(3)\n', encoding='utf-8')  # assinatura de outro ficheiro
            self.assertEqual(sorted(provenance.problems(base)), ['server/bare.py', 'server/forged.py'])
            with self.assertRaises(SystemExit) as stop:
                provenance.enforce(base)
            self.assertEqual(stop.exception.code, 78)

    def test_sign_script_is_idempotent_and_keeps_the_shebang(self):
        from server import provenance
        sign = __import__('importlib').import_module('importlib.util')
        spec = sign.spec_from_file_location('xdc_sign', self.root / 'scripts' / 'sign.py'); module = sign.module_from_spec(spec); spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'x.sh'
            target.write_text('#!/usr/bin/env bash\necho hi\n', encoding='utf-8')
            original_root = module.ROOT; module.ROOT = Path(tmp)
            try:
                self.assertTrue(module.sign(target)); first = target.read_text(encoding='utf-8')
                self.assertFalse(module.sign(target)); self.assertEqual(first, target.read_text(encoding='utf-8'))
            finally:
                module.ROOT = original_root
            lines = first.splitlines()
            self.assertEqual(lines[0], '#!/usr/bin/env bash')
            self.assertIn('XDC-SIG:' + provenance.signature('x.sh'), lines[1])

    def test_license_and_review_rules_exist(self):
        license_text = (self.root / 'LICENSE').read_text(encoding='utf-8')
        for clause in ('XDC SOURCE-AVAILABLE LICENSE', 'may not', 'modify', 'XDC-SIG', 'Contribution'):
            self.assertIn(clause, license_text)
        self.assertIn('@Leonwardo', (self.root / '.github' / 'CODEOWNERS').read_text(encoding='utf-8'))
        self.assertTrue((self.root / 'NOTICE').is_file())

    def test_cla_and_ci_workflows(self):
        cla = (self.root / '.github' / 'workflows' / 'cla.yml').read_text(encoding='utf-8')
        self.assertIn('pull_request_target', cla)
        self.assertIn('CLA.md', cla)
        self.assertNotIn('actions/checkout', cla)  # nunca se faz checkout do código de um PR externo neste fluxo
        self.assertIn('perpetual', (self.root / 'CLA.md').read_text(encoding='utf-8'))
        ci = (self.root / '.github' / 'workflows' / 'tests.yml').read_text(encoding='utf-8')
        self.assertIn('unittest discover', ci)
        self.assertIn('sign.py --check', ci)

    def test_update_ships_license_files_and_refuses_unsigned_release(self):
        from server import gitops
        for name in ('LICENSE', 'NOTICE', 'CLA.md', 'CONTRIBUTING.md', 'CHANGELOG.md'):
            self.assertIn(name, gitops.PANEL_FILES)
        source = (self.root / 'server' / 'gitops.py').read_text(encoding='utf-8')
        self.assertIn('provenance.problems(source)', source)
        self.assertLess(source.index('provenance.problems(source)'), source.index('        _install_tree(source, log)'))


class VersionTests(unittest.TestCase):
    root = Path(__file__).resolve().parent.parent

    def test_version_is_pre_1_0_and_consistent_everywhere(self):
        import re
        from server import app as core
        self.assertRegex(core.VERSION, r'^0\.\d+\.\d+$')  # fase 0.x até o instalador estar validado em várias distribuições
        html = (self.root / 'web' / 'index.html').read_text(encoding='utf-8')
        self.assertIn(f'v{core.VERSION}', html)
        self.assertEqual(set(re.findall(r'\?v=([\d.]+)', html)), {core.VERSION})  # evita cache velha dos ficheiros do painel
        changelog = (self.root / 'CHANGELOG.md').read_text(encoding='utf-8')
        self.assertRegex(changelog.split('## ', 2)[1], rf'^{re.escape(core.VERSION)} ·')  # a entrada mais recente é a versão atual
        self.assertIn('## 0.1.0', changelog)
        self.assertNotRegex(changelog, r'(?m)^## [1-9]\.')

    def test_installer_restores_previous_version_when_verification_fails(self):
        script = (self.root / 'scripts' / 'install.sh').read_text(encoding='utf-8')
        self.assertIn('BACKUP_FILE', script)
        self.assertIn('tar -xzf "$BACKUP_FILE"', script)
        self.assertIn('PANEL_VERSION', script)  # a mensagem final mostra a versão


class GlassThemeTests(unittest.TestCase):
    root = Path(__file__).resolve().parent.parent

    def test_glass_layer_is_loaded_after_the_base_styles_and_respects_user_preferences(self):
        html = (self.root / 'web' / 'index.html').read_text(encoding='utf-8')
        self.assertLess(html.index('xdc.css'), html.index('glass.css'))
        css = (self.root / 'web' / 'glass.css').read_text(encoding='utf-8')
        for needle in ('backdrop-filter', 'prefers-reduced-transparency', 'prefers-reduced-motion', ':root.t-claro'):
            self.assertIn(needle, css)
        self.assertNotIn('style="', html)  # CSP: sem estilos inline


class AuthScreenTests(unittest.TestCase):
    """O ecrã de login/instalação: logótipo ao centro, cartão único, sem painel lateral."""
    html = (Path(__file__).resolve().parent.parent / 'web' / 'index.html').read_text(encoding='utf-8')

    def test_single_centered_card_with_logo(self):
        self.assertIn('class="auth-logo"', self.html)
        self.assertNotIn('X DELTA CORE', self.html)                       # sem nome nem ligações do autor de fábrica
        self.assertNotIn('xdeltacore.com', self.html)
        self.assertNotIn('auth-mark', self.html)
        self.assertNotIn('auth-story', self.html)
        self.assertNotIn('auth-side', self.html)
        for element in ('auth-form', 'auth-title', 'auth-description', 'auth-submit', 'auth-error', 'auth-badge', 'auth-foot', 'auth-steps', 'setup-label', 'otp-label', 'password-meter'):
            self.assertIn(f'id="{element}"', self.html)


class LanguageAndDocsTests(unittest.TestCase):
    root = Path(__file__).resolve().parent.parent

    def setUp(self):
        global re, gitops
        import re
        from server import gitops

    def test_languages_are_complete_and_light(self):
        js = (self.root / 'web' / 'i18n.js').read_text(encoding='utf-8')
        html = (self.root / 'web' / 'index.html').read_text(encoding='utf-8')
        self.assertIn('/assets/i18n.js', html)
        self.assertLess(html.index('i18n.js'), html.index('app.js'))
        rows = re.findall(r"^  \[('(?:[^'\\]|\\.)*'(?:, '(?:[^'\\]|\\.)*'){4})\],?$", js, re.M)
        self.assertGreater(len(rows), 90)
        for row in rows:                      # cada linha tem pt, en, es, fr e de
            self.assertEqual(len(re.findall(r"'(?:[^'\\]|\\.)*'", row)), 5, row[:60])
        self.assertLess(len(js), 44000)       # o motor continua pequeno e sem bibliotecas (subiu de 40000 com a página «Ecrã do servidor»)
        for name, minimum in (('lang-en.js', 3000), ('lang-br.js', 300)):
            self.assertLess(html.index(name), html.index('/assets/i18n.js'))
            self.assertGreater((self.root / 'web' / name).read_text(encoding='utf-8').count('\n["'), minimum)
        self.assertIn("return I18N_LANGS[def] ? def : 'en';", js)      # inglês por omissão
        self.assertIn('data-lang-select', (self.root / 'web' / 'pages-system.js').read_text(encoding='utf-8') + js)

    def test_tour_stays_above_dialogs_and_visits_subpages(self):
        css = (self.root / 'web' / 'glass.css').read_text(encoding='utf-8')
        self.assertIn('dialog.ui-dialog.tour-on', css)
        tour = (self.root / 'web' / 'tour.js').read_text(encoding='utf-8')
        for route in ('server/cpu', 'network/f2b', 'containers/volumes', 'settings/auditoria', 'services/catalogo'):
            self.assertIn(f"go: '{route}'", tour)
        self.assertIn("classList.add('tour-on')", tour)

    def test_docs_have_a_language_switch_and_are_shipped(self):
        import re
        for name in ('README.md', 'CONTRIBUTING.md', 'CHANGELOG.md'):
            self.assertIn(f'docs/pt-PT/{name}', (self.root / name).read_text(encoding='utf-8'))   # inglês na raiz
            self.assertIn(f'../../{name}', (self.root / 'docs' / 'pt-PT' / name).read_text(encoding='utf-8'))
            self.assertIn(name, gitops.PANEL_FILES)
        self.assertEqual(list(self.root.glob('*.en.md')), [])
        # nenhum documento aponta para um ficheiro que não exista
        for doc in [*self.root.glob('*.md'), *(self.root / 'docs').rglob('*.md')]:
            text = doc.read_text(encoding='utf-8')
            for target in re.findall(r'\]\(([^)#\s]+)[^)]*\)|(?:href|src)="([^"#]+)', text):
                path = target[0] or target[1]
                if not re.match(r'[a-z]+:', path):
                    self.assertTrue((doc.parent / path).exists(), f'{doc.relative_to(self.root)} -> {path}')

    def test_restart_card_is_a_proper_component(self):
        ops = (self.root / 'web' / 'pages-ops.js').read_text(encoding='utf-8')
        self.assertIn('restart-card', ops)
        self.assertNotIn('panel pad row"><div class="grow">', ops)
        self.assertIn('.restart-card', (self.root / 'web' / 'glass.css').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
