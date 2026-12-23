"""Pré-visualizações: nomes temporários, virtual host, limpeza do que expira e promover/descartar uma publicação em staging."""
import base64
import hashlib
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

try:
    from test_panel import config, shared_session  # unittest discover -s tests
except ImportError:  # python -m unittest tests.test_staging
    from tests.test_panel import config, shared_session
from server import deploy, nginx, stack, staging, store, system, tunnel, vault, zones


def make(slug='p-abcd1234', site='loja', kind='link', **changes):
    rec = {'id': slug, 'site': site, 'kind': kind, 'zone': 'exemplo.pt', 'mode': 'zone', 'host': f'{slug}.exemplo.pt', 'protection': 'token',
           'token': vault.seal('T' * 32), 'created': time.time(), 'expires': time.time() + 3600, 'status': 'active', 'error': '', 'url': f'https://{slug}.exemplo.pt', 'units': []}
    rec.update(changes)
    return rec


class Clean(unittest.TestCase):
    def setUp(self):
        store.init()
        self.addCleanup(lambda: [staging.forget(r['id']) for r in staging.records()])


class NameTests(Clean):
    def test_slug_and_hostnames(self):
        slug = staging.new_slug()
        self.assertRegex(slug, r'^p-[a-z0-9]{8}$')
        self.assertNotEqual(staging.new_slug({slug}), slug)
        self.assertEqual(staging.hostname('p-abcd1234', 'exemplo.pt'), 'p-abcd1234.exemplo.pt')
        self.assertEqual(staging.hostname('p-abcd1234', None), 'p-abcd1234.preview.invalid')

    def test_zone_choice_prefers_the_project_domain(self):
        with patch.object(staging, 'tunnel_zones', lambda: ['a.pt', 'exemplo.pt']):
            self.assertEqual(staging.pick_zone({'domain': 'loja.exemplo.pt'}), 'exemplo.pt')
            self.assertEqual(staging.pick_zone({'domain': ''}), 'a.pt')
            self.assertEqual(staging.pick_zone({'domain': ''}, 'exemplo.pt'), 'exemplo.pt')
            with self.assertRaises(ValueError):
                staging.pick_zone({}, 'outro.pt')
        with patch.object(staging, 'tunnel_zones', lambda: []):
            self.assertIsNone(staging.pick_zone({'domain': 'loja.exemplo.pt'}))     # sem túnel: link trycloudflare

    def test_ports_avoid_projects_and_other_previews(self):
        staging.save(make(kind='release', port=6100))
        with patch.object(system, 'LINUX', False), patch('server.apis.used_ports', lambda: {6101}):
            self.assertEqual(staging.allocate(2), [6102, 6103])

    def test_public_view_has_the_secret_link_but_never_the_password(self):
        out = staging.public(make())
        self.assertEqual(out['link'], 'https://p-abcd1234.exemplo.pt/__xdc_preview/' + 'T' * 32)
        self.assertNotIn('token', out)
        basic = staging.public(make(protection='basic', token=''))
        self.assertEqual(basic['link'], basic['url'])
        self.assertEqual(basic['user'], 'preview')


class VhostTests(Clean):
    def setUp(self):
        super().setUp()
        patcher = patch.object(tunnel, 'covers', lambda d: str(d or '').endswith('.exemplo.pt'))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_link_to_a_static_project(self):
        site = config(id='loja', domain='', access='preview')
        text = staging.vhost_text(site, make())
        self.assertIn('server_name p-abcd1234.exemplo.pt;', text)
        self.assertIn('root /srv/xdc/sites/loja/current/.;', text)
        self.assertIn('X-Robots-Tag "noindex, nofollow, noarchive" always;', text)
        self.assertIn('location = /robots.txt', text)
        self.assertIn('real_ip_header CF-Connecting-IP;', text)                       # pelo túnel
        self.assertIn('/var/log/nginx/xdc-loja--preview.access.log', text)
        self.assertNotIn('/var/log/nginx/xdc-loja.access.log', text)                  # as Análises de produção não contam visitas da pré-visualização
        self.assertNotIn('xdc-offline', text)

    def test_token_gate_sets_a_cookie_and_locks_everything_else(self):
        text = staging.vhost_text(config(id='loja'), make())
        token = 'T' * 32
        self.assertIn(f'if ($cookie_xdc_preview = "{token}") {{ set $xdc_preview_ok 1; }}', text)
        self.assertIn('if ($xdc_preview_ok = 0) { return 403; }', text)
        self.assertIn(f'location = /__xdc_preview/{token} {{', text)
        self.assertIn('absolute_redirect off;', text)                                 # o 302 não pode descer para http://
        self.assertIn('HttpOnly; Secure; SameSite=Lax', text)
        self.assertIn('error_page 403 @xdc_preview_locked;', text)
        page = text.split("return 403 '", 1)[1].split("';", 1)[0]
        self.assertNotIn("'", page)
        self.assertNotIn('$', page)
        # o bloco entra dentro do server, logo a seguir à abertura
        self.assertLess(text.index('server {'), text.index('set $xdc_preview_ok 0;'))

    def test_invalid_token_is_refused(self):
        with self.assertRaises(ValueError):
            staging.gate(make(token=vault.seal('a";return 200;')))

    def test_release_of_a_node_project_uses_its_folder_port_and_basic_auth(self):
        site = config(id='loja', runtime='node', port=3100, domain='loja.exemplo.pt',
                      routes=[{'path': '/api', 'site': 'api'}])
        rec = make(kind='release', protection='basic', token='', port=6105, release='/srv/xdc/sites/loja/releases/1700000000')
        with patch.object(store, 'site', lambda i: {'id': 'api', 'runtime': 'node', 'port': 4100, 'deployed_at': 1} if i == 'api' else None):
            text = staging.vhost_text(site, rec)
            production = deploy.nginx_text(site)
        self.assertIn('server 127.0.0.1:6105', text)
        self.assertNotIn('127.0.0.1:3100', text)
        self.assertIn('/srv/xdc/sites/loja/releases/1700000000', text)
        self.assertNotIn('/srv/xdc/sites/loja/current', text)
        self.assertIn('auth_basic_user_file /etc/nginx/xdc-preview/p-abcd1234.htpasswd;', text)
        # a rota /api usa o mesmo projeto que a produção, mas os upstreams não podem ter o mesmo nome (nginx -t recusava)
        self.assertIn('upstream xdc_loja_4100', production)
        self.assertIn('upstream xdc_loja_pabcd1234_4100', text)
        self.assertNotIn('upstream xdc_loja_4100 ', text)

    def test_release_of_a_full_app_remaps_component_ports(self):
        site = config(id='loja', runtime='app', components=[
            {'id': 'web', 'kind': 'static', 'dir': 'web', 'output': 'dist', 'path': '/', 'build': True, 'strip': False},
            {'id': 'api', 'kind': 'node', 'dir': 'api', 'path': '/api', 'port': 4200, 'build': False, 'strip': False, 'health': '/'}])
        rec = make(kind='release', ports={'api': 6110}, release='/srv/xdc/sites/loja/releases/1700000001')
        text = staging.vhost_text(site, rec)
        self.assertIn('server 127.0.0.1:6110', text)
        self.assertNotIn('4200', text)
        self.assertIn('root /srv/xdc/sites/loja/releases/1700000001/web/dist;', text)

    def test_htpasswd_is_salted_sha1_that_nginx_understands(self):
        line = staging.htpasswd_line('preview', 'segredo', salt=b'12345678')
        user, value = line.strip().split(':', 1)
        raw = base64.b64decode(value.removeprefix('{SSHA}'))
        self.assertEqual(user, 'preview')
        self.assertEqual(raw[:20], hashlib.sha1(b'segredo12345678').digest())
        self.assertEqual(raw[20:], b'12345678')


class UnitTests(unittest.TestCase):
    def test_process_unit_runs_the_release_on_the_preview_port_with_the_overlay(self):
        site = config(id='loja', runtime='python', start_command='.venv/bin/gunicorn app:app --bind 127.0.0.1:$PORT')
        release = Path('/srv/xdc/sites/loja/releases/1700000000')
        from server.apis import _systemd_quote
        text = staging.process_unit_text(site, release, 6120, _systemd_quote)
        self.assertIn(f'WorkingDirectory={release}', text)
        self.assertIn('Environment=PORT=6120', text)
        self.assertIn('EnvironmentFile=-', text)
        self.assertIn('shared/.env.preview', text)
        self.assertIn('Environment=XDC_PREVIEW=1', text)
        self.assertIn('$$PORT', text)
        self.assertLess(text.index('shared/.env\n'), text.index('shared/.env.preview'))    # o overlay ganha


class TickTests(Clean):
    def test_expired_and_orphan_previews_are_removed_but_not_others(self):
        store.save_site(config(id='loja'))
        self.addCleanup(store.execute, 'DELETE FROM sites WHERE id=?', ('loja',))
        now = time.time()
        staging.save(make('p-00000001', expires=now - 5))
        staging.save(make('p-00000002', expires=now + 999))
        staging.save(make('p-00000003', expires=None))
        staging.save(make('p-00000004', site='apagado'))
        staging.save(make('p-00000005', kind='release', status='promoting', expires=now - 5))
        core = MagicMock()
        core.running_job.return_value = None
        with patch.object(staging, '_core', lambda: core), patch.object(system, 'LINUX', False):
            due = staging.tick(now)
        self.assertEqual(sorted(due), ['p-00000001', 'p-00000004'])
        kinds = sorted(call.args[0] for call in core.enqueue.call_args_list)
        self.assertEqual(kinds, ['staging.p-00000001.expired', 'staging.p-00000004.orphan'])
        # a tarefa enfileirada retira o registo
        work = core.enqueue.call_args_list[0].args[1]
        with patch.object(staging, 'teardown') as teardown:
            work(lambda m: None)
        teardown.assert_called_once()
        self.assertEqual(len([r for r in staging.records() if r['id'] in ('p-00000001', 'p-00000004')]), 1)

    def test_an_interrupted_preparation_is_marked_failed(self):
        store.save_site(config(id='loja'))
        self.addCleanup(store.execute, 'DELETE FROM sites WHERE id=?', ('loja',))
        staging.save(make('p-00000009', status='starting', created=time.time() - 5 * 3600, expires=None))
        core = MagicMock()
        core.running_job.return_value = None
        with patch.object(staging, '_core', lambda: core):
            staging.tick()
        self.assertEqual(staging.record('p-00000009')['status'], 'failed')


class LifecycleTests(Clean):
    """Promover e descartar com as chamadas ao sistema simuladas (pastas reais num diretório temporário)."""

    def setUp(self):
        super().setUp()
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        self.base = self.root / 'loja'
        self.old = self.base / 'releases' / '1600000000'
        self.new = self.base / 'releases' / '1700000000'
        for d in (self.old, self.new, self.base / 'shared'):
            d.mkdir(parents=True)
        (self.new / 'index.html').write_text('nova')
        self.site = config(id='loja', domain='', access='preview', deployed_at=1, status='deployed', commit='a' * 40)
        store.save_site(self.site)
        self.addCleanup(store.execute, 'DELETE FROM sites WHERE id=?', ('loja',))
        self.current = {'target': self.old}
        self.calls = []
        for patcher in (patch.object(deploy, 'ROOT', self.root), patch.object(system, 'require_linux', lambda: None),
                        patch.object(system, 'run', lambda *a, **k: self.calls.append(a[0]) or ''),
                        patch.object(deploy, 'switch', self.switch), patch.object(deploy, 'refresh_routes_to', lambda *a: None),
                        patch.object(deploy, 'verify_published', lambda *a: None), patch.object(deploy, 'prune_releases', lambda *a, **k: None),
                        patch('server.cfmanage.purge_after_deploy', lambda *a: None), patch('server.previews.schedule', lambda *a, **k: None)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def switch(self, link, release):
        self.current['target'] = Path(release)

    def staged(self, **changes):
        rec = make(**{'kind': 'release', 'release': str(self.new), 'commit': {'sha': 'b' * 40, 'message': 'nova versão'}, 'units': ['xdc-preview-loja'],
                      'learned': {'public_dir': '.'}, **changes})
        staging.save(rec)
        return rec

    def test_promote_switches_current_and_retires_the_preview(self):
        rec = self.staged()
        with patch.object(deploy, 'publish_nginx', lambda s: None), patch.object(staging, 'teardown') as teardown, \
                patch.object(staging, 'current_release', lambda base: self.current['target']):
            staging.promote(rec['id'], lambda m: None)
        self.assertEqual(self.current['target'], self.new)
        teardown.assert_called_once()
        self.assertTrue(teardown.call_args.kwargs.get('keep_release'))
        self.assertIsNone(staging.record(rec['id']))
        site = store.site('loja')
        self.assertEqual(site['commit'], 'b' * 40)
        self.assertEqual(site['previous_commit'], 'a' * 40)
        self.assertEqual(Path(site['previous']), self.old)
        self.assertTrue(store.query("SELECT id FROM audit WHERE action='staging.promoted'"))

    def test_failed_promotion_puts_production_back_and_keeps_the_preview(self):
        rec = self.staged()

        def broken(site):
            raise RuntimeError('nginx -t falhou')
        with patch.object(deploy, 'publish_nginx', broken), patch.object(staging, 'teardown') as teardown, \
                patch.object(staging, 'current_release', lambda base: self.current['target']):
            with self.assertRaises(RuntimeError):
                staging.promote(rec['id'], lambda m: None)
        self.assertEqual(self.current['target'], self.old)
        teardown.assert_not_called()
        self.assertEqual(staging.record(rec['id'])['status'], 'active')
        self.assertEqual(store.site('loja')['commit'], 'a' * 40)

    def test_only_a_ready_release_can_be_promoted(self):
        rec = self.staged(status='starting')
        with self.assertRaises(RuntimeError):
            staging.promote(rec['id'], lambda m: None)
        link = make('p-11111111')
        staging.save(link)
        with self.assertRaises(RuntimeError):
            staging.promote(link['id'], lambda m: None)

    def test_discard_removes_service_vhost_and_the_unreleased_folder(self):
        rec = self.staged()
        units, conf = self.root / 'units', self.root / 'conf.d'
        units.mkdir()
        conf.mkdir()
        (units / 'xdc-preview-loja.service').write_text('[Unit]')
        (conf / f'{staging.vhost_name(rec)}.conf').write_text('server {}')
        removed = []
        with patch.object(system, 'LINUX', True), patch.object(staging, 'UNIT_DIR', units), patch.object(nginx, 'CONF', conf), \
                patch.object(nginx, 'remove', lambda name: removed.append(name)), patch.object(staging, 'AUTH_DIR', self.root / 'auth'), \
                patch.object(deploy, 'site_path', lambda s: self.base):
            staging.remove(rec['id'], lambda m: None)
        self.assertFalse((units / 'xdc-preview-loja.service').exists())
        self.assertEqual(removed, [staging.vhost_name(rec)])
        self.assertFalse(self.new.exists())
        self.assertTrue(self.old.exists())
        self.assertIsNone(staging.record(rec['id']))
        self.assertIn(['systemctl', 'disable', '--now', 'xdc-preview-loja'], self.calls)
        self.assertTrue(store.query("SELECT id FROM audit WHERE action='staging.discarded'"))

    def test_release_folder_outside_the_project_is_never_deleted(self):
        rec = self.staged(release=str(self.root))
        self.assertIsNone(staging.release_path(self.site, rec))


class AccessTests(unittest.TestCase):
    def test_preview_access_has_no_domain_and_no_vhost(self):
        cfg = deploy.validate(config(id='nova', access='preview', domain='x.pt', runtime='php'))
        self.assertEqual((cfg['domain'], cfg['ip_port']), ('', None))
        with patch.object(deploy, 'drop_vhost') as drop:
            deploy.publish_nginx(cfg)
        drop.assert_called_once()

    def test_release_preview_is_refused_for_docker_and_uploaded_files(self):
        self.assertTrue(staging.release_problem({'runtime': 'docker', 'source': 'git'}))
        self.assertTrue(staging.release_problem({'runtime': 'static', 'source': 'manual'}))
        self.assertEqual(staging.release_problem({'runtime': 'node', 'source': 'git'}), '')


class ApiTests(Clean):
    @classmethod
    def setUpClass(cls):
        cls.session = shared_session()

    def call(self, method, path, **kwargs):
        return self.session['client'].request(method, path, headers={'X-CSRF-Token': self.session['csrf']}, **kwargs)

    def setUp(self):
        super().setUp()
        store.save_site(config(id='loja', deployed_at=1, status='deployed'))
        self.addCleanup(store.execute, 'DELETE FROM sites WHERE id=?', ('loja',))

    def test_create_list_and_revoke(self):
        # fora de um servidor Linux o link é recusado; num CI Linux isto criava um segundo link e a lista abaixo falhava
        with patch.object(system, 'LINUX', False):
            self.assertEqual(self.call('POST', '/api/sites/loja/staging/link', json={}).status_code, 400)
        jobs = []
        with patch.object(system, 'LINUX', True), patch.object(staging, 'tunnel_zones', lambda: ['exemplo.pt']), \
                patch('server.app.enqueue', lambda kind, work, unique=False: jobs.append(kind) or {'job_id': 'j1'}):
            r = self.call('POST', '/api/sites/loja/staging/link', json={'protection': 'basic', 'expires': '24h'})
            self.assertEqual(r.status_code, 200, r.text)
            body = r.json()
            self.assertGreaterEqual(len(body['password']), 16)
            self.assertRegex(body['item']['host'], r'^p-[a-z0-9]{8}\.exemplo\.pt$')
            self.assertEqual(jobs, ['site.loja.staging'])
            bad = self.call('POST', '/api/sites/loja/staging/link', json={'expires': '1y'})
            self.assertEqual(bad.status_code, 400)
        listed = self.call('GET', '/api/staging').json()['items']
        self.assertEqual([i['id'] for i in listed], [body['item']['id']])
        self.assertNotIn('password', listed[0])
        self.assertEqual(self.call('GET', '/api/sites/loja/staging').json()['items'][0]['status'], 'starting')
        with patch.object(system, 'LINUX', False):
            self.assertEqual(self.call('DELETE', f"/api/staging/{body['item']['id']}").status_code, 200)
        self.assertEqual(self.call('GET', '/api/staging').json()['items'], [])
        self.assertTrue(store.query("SELECT id FROM audit WHERE action='staging.link.created'"))

    def test_promote_needs_a_ready_release(self):
        staging.save(make('p-22222222', kind='link'))
        self.assertEqual(self.call('POST', '/api/staging/p-22222222/promote').status_code, 409)
        self.assertEqual(self.call('POST', '/api/staging/p-zzzzzzzz/promote').status_code, 404)


if __name__ == '__main__':
    unittest.main()
