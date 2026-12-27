"""0.9.4 · pacote «seguro e honesto»: um site não chega a root, voltar atrás confirma que responde, e o painel não diz o que não sabe."""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

try:                                  # primeiro: aponta XDC_DATA para uma pasta temporária antes de carregar o servidor
    from test_panel import shared_session
except ImportError:
    from tests.test_panel import shared_session
from server import (accounts, alerts, apis, app as core, backups, containers, deploy, features, files, fwaccess, gitops, htaccess, ops, safefs, stack,
                    siteanalytics, statusstrip, store, system, tunnel, visitstats, zones)

PASSWORD = 'a-test-password-1234'
SITE = {'id': 'seguro', 'name': 'Seguro', 'domain': 'seguro.test', 'repository': 'https://github.com/example/seguro', 'branch': 'main', 'runtime': 'node',
        'port': 5091, 'public_dir': '.', 'build': 'none', 'source': 'git', 'access': 'domain'}
SAFARI = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15'


def link(target, path):
    """Uma ligação simbólica; no Windows sem permissão para as criar, o teste salta."""
    try:
        path.symlink_to(target, target_is_directory=Path(target).is_dir())
    except OSError:
        raise unittest.SkipTest('sem permissão para criar ligações simbólicas')


class SiteCannotReachRootTests(unittest.TestCase):
    def test_owner_changes_never_follow_links(self):
        with mock.patch.object(system, 'run') as run:
            safefs.chown('site-x', Path('/srv/a'), Path('/srv/b'))
        args = run.call_args[0][0]
        self.assertEqual(args[:4], ['chown', '-h', 'site-x:site-x', '--'])
        self.assertEqual(len(args), 6)

    def test_writing_replaces_a_link_instead_of_its_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            victim, place = Path(tmp) / 'passwd', Path(tmp) / 'index.html'
            victim.write_text('intacto', encoding='utf-8')
            link(victim, place)
            safefs.write_new(place, 'novo')
            self.assertEqual(victim.read_text(encoding='utf-8'), 'intacto')
            self.assertFalse(place.is_symlink())
            self.assertEqual(place.read_text(encoding='utf-8'), 'novo')

    def test_folder_permissions_refuse_a_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'etc').mkdir()
            link(Path(tmp) / 'etc', Path(tmp) / 'home')
            with self.assertRaises(RuntimeError):
                safefs.chmod_dir(Path(tmp) / 'home', 0o700)

    def test_writing_over_a_real_folder_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(RuntimeError):
            safefs.write_new(tmp, 'x')

    def test_dotnet_name_cannot_add_lines_to_the_service(self):
        output = mock.Mock()
        output.glob.return_value = [Path('App\nUser=root.runtimeconfig.json')]
        with self.assertRaises(RuntimeError) as err:
            stack.entry_assembly(output)
        self.assertIn('recusado', str(err.exception))

    def test_compose_with_unknown_or_dangerous_options_is_refused(self):
        bad = {'devices': {'devices': ['/dev/sda']}, 'opção nova': {'post_start': [{'command': 'x'}]}, 'capacidade': {'cap_add': ['CAP_SYS_ADMIN']},
               'seguranca': {'security_opt': ['apparmor=unconfined']}, 'rede': {'network_mode': 'host'}, 'outro': {'pid': 'container:x'},
               'runtime': {'runtime': 'nvidia'}, 'build': {'build': {'context': '.', 'privileged': True}}}
        for name, extra in bad.items():
            with self.subTest(name):
                errors, _ = containers.lint({'services': {'web': {'image': 'nginx', **extra}}})
                self.assertTrue(errors)
        for section in ({'volumes': {'v': {'driver_opts': {'type': 'none', 'device': '/', 'o': 'bind'}}}}, {'networks': {'n': {'driver': 'macvlan'}}}):
            with self.subTest(section):
                self.assertTrue(containers.lint({'services': {}, **section})[0])

    def test_an_ordinary_compose_still_passes(self):
        config = {'services': {'web': {'image': 'nginx', 'command': None, 'environment': {'A': '1'}, 'cap_drop': ['ALL'], 'cap_add': ['NET_BIND_SERVICE'],
                                       'security_opt': ['no-new-privileges:true'], 'networks': {'default': None}, 'restart': 'always', 'x-nota': 'livre'}},
                  'networks': {'default': {'name': 'web_default'}}, 'volumes': {'dados': {'name': 'web_dados'}}}
        self.assertEqual(containers.lint(config)[0], [])

    def test_build_and_secrets_cannot_leave_the_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'release'
            base.mkdir()
            self.assertTrue(containers.lint({'services': {'web': {'build': {'context': str(Path(tmp))}}}}, base)[0])
            self.assertTrue(containers.lint({'services': {}, 'secrets': {'s': {'file': str(Path(tmp) / 'fora')}}}, base)[0])
            self.assertEqual(containers.lint({'services': {'web': {'build': {'context': str(base), 'dockerfile': 'Dockerfile'}}}}, base)[0], [])

    def test_compose_runs_without_the_panel_secrets(self):
        with mock.patch.dict(os.environ, {'XDC_SECRET_KEY': 'segredo-do-painel'}), mock.patch.object(system, 'run') as run:
            containers.compose(Path('/srv/stacks/x'), 'config')
        self.assertNotIn('segredo-do-painel', json.dumps(run.call_args[0][0]))
        self.assertEqual(run.call_args[0][0][:2], ['env', '-i'])

    def test_htaccess_folder_names_are_always_names(self):
        self.assertIn('location = "/a b; return 200" ', str(htaccess.nginx([('dir', '/a b; return 200', 403)])))
        with self.assertRaises(RuntimeError):
            htaccess.nginx([('dir', '/a\n}', 403)])

    def test_the_panel_folder_and_the_ones_above_it_cannot_be_published(self):
        with mock.patch.object(system, 'LINUX', True), mock.patch.object(apis, 'browse_roots', return_value=[apis.PANEL.parent]):
            for path in (apis.PANEL, apis.PANEL / 'web', apis.PANEL.parent):
                with self.subTest(path), self.assertRaises(ValueError):
                    apis.usable_folder(str(path))


class LimitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def setUp(self):
        store.save_site(dict(SITE))
        self.addCleanup(store.execute, 'DELETE FROM sites WHERE id=?', (SITE['id'],))

    def test_every_service_has_a_ceiling_that_leaves_room_for_the_server(self):
        self.assertEqual(deploy.default_limits((8192, 4)), {'memory_mb': 4096, 'cpu': 300})
        self.assertEqual(deploy.default_limits((1024, 1)), {'memory_mb': 512, 'cpu': 90})
        with mock.patch.object(deploy, 'machine_size', return_value=(8192, 4)):
            self.assertEqual(deploy.limit_lines({'limits': {'memory_mb': 700}}), 'MemoryMax=700M\nCPUQuota=300%\n')

    def test_choose_and_go_back_to_automatic(self):
        with mock.patch.object(deploy, 'machine_size', return_value=(8192, 4)):
            r = self.client.post('/api/sites/seguro/limits', json={'memory_mb': 1024, 'cpu': 50}, headers=self.headers)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()['limits'], {'memory_mb': 1024, 'cpu': 50})
            self.assertIsNone(r.json()['job'])                                  # ainda não publicado: fica só guardado
            self.assertEqual(self.client.get('/api/sites/seguro/limits').json()['chosen'], {'memory_mb': 1024, 'cpu': 50})
            r = self.client.post('/api/sites/seguro/limits', json={}, headers=self.headers)
            self.assertEqual(r.json()['limits'], {'memory_mb': 4096, 'cpu': 300})

    def test_more_than_the_machine_has_is_refused(self):
        with mock.patch.object(deploy, 'machine_size', return_value=(8192, 4)):
            for body in ({'memory_mb': 9000}, {'cpu': 500}, {'memory_mb': 10}):
                with self.subTest(body):
                    self.assertGreaterEqual(self.client.post('/api/sites/seguro/limits', json=body, headers=self.headers).status_code, 400)

    def test_static_sites_have_nothing_to_limit(self):
        store.save_site({**SITE, 'runtime': 'static'})
        self.assertFalse(self.client.get('/api/sites/seguro/limits').json()['applies'])
        self.assertEqual(self.client.post('/api/sites/seguro/limits', json={'cpu': 50}, headers=self.headers).status_code, 400)

    def test_a_limit_the_site_cannot_live_with_is_undone(self):
        store.save_site({**SITE, 'deployed_at': 1.0, 'limits': {'cpu': 100}})
        found = {}
        with mock.patch.object(deploy, 'machine_size', return_value=(8192, 4)), mock.patch.object(system, 'LINUX', True), \
                mock.patch.object(core, 'enqueue', side_effect=lambda kind, run, **k: found.update(run=run) or {'job_id': 'x'}):
            core.site_limits('seguro', core.LimitsIn(memory_mb=64))
        with mock.patch.object(deploy, 'restart', side_effect=[RuntimeError('sem memória'), None]) as restart, self.assertRaises(RuntimeError):
            found['run'](lambda m: None)
        self.assertEqual(restart.call_count, 2)
        self.assertEqual(store.site('seguro')['limits'], {'cpu': 100})


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(store.execute, 'DELETE FROM sites WHERE id=?', (SITE['id'],))
        self.base = Path(tmp.name) / SITE['id']
        for name in ('1', '2', '3', '4', '5', '6'):
            (self.base / 'releases' / name).mkdir(parents=True)

    def names(self):
        return sorted(p.name for p in (self.base / 'releases').iterdir())

    def test_cleaning_keeps_the_last_good_version(self):
        deploy.prune_releases(self.base, protect=[str(self.base / 'releases' / '1'), None])
        self.assertEqual(self.names(), ['1', '4', '5', '6'])

    def test_a_failed_build_leaves_nothing_behind(self):
        def fail(cfg, base, release, *a):
            release.mkdir()
            raise RuntimeError('build partido')
        before = self.names()
        with mock.patch.object(deploy, '_prepare_release', side_effect=fail), self.assertRaises(RuntimeError):
            deploy.prepare_release({}, self.base, 'u', lambda m: None)
        self.assertEqual(self.names(), before)

    def roll(self, activate):
        """Corre o «Voltar atrás» de 2 para 1, com o arranque de cada versão trocado por `activate`."""
        one, two = (self.base / 'releases' / n for n in '12')
        store.save_site({**SITE, 'deployed_at': 1.0, 'auto_deploy': True, 'commit': 'b' * 40, 'previous_commit': 'a' * 40, 'previous': str(one),
                         'start_command': 'node novo.js', 'active_config': {'start_command': 'node novo.js'}, 'previous_config': {'start_command': 'node antigo.js'}})
        log = []
        real = Path.resolve
        current = self.base / 'current'
        from server import cfmanage
        with mock.patch.object(deploy, 'ROOT', self.base.parent), mock.patch.object(system, 'require_linux'), mock.patch.object(deploy, 'activate', side_effect=activate), \
                mock.patch.object(deploy, 'verify_published', return_value=200), mock.patch.object(cfmanage, 'purge_after_deploy'), \
                mock.patch.object(Path, 'resolve', lambda p, *a, **k: two if p == current else real(p, *a, **k)):
            try:
                deploy.rollback(SITE['id'], log.append)
                error = None
            except RuntimeError as exc:
                error = str(exc)
        return store.site(SITE['id']), log, error

    def test_going_back_restores_the_start_command_and_remembers_the_rejected_commit(self):
        used = []
        site, log, error = self.roll(lambda s, release, *a, **k: used.append((release.name, s['start_command'])))
        self.assertIsNone(error)
        self.assertEqual(used, [('1', 'node antigo.js')])
        self.assertEqual((site['commit'], site['rejected_sha'], site['start_command']), ('a' * 40, 'b' * 40, 'node antigo.js'))
        self.assertTrue(any('a responder' in m for m in log))

    def test_going_back_to_something_that_does_not_answer_keeps_the_current_version(self):
        used = []

        def activate(s, release, *a, **k):
            used.append(release.name)
            if release.name == '1':
                raise RuntimeError('não abriu a porta')
        site, _, error = self.roll(activate)
        self.assertIn('Não voltei atrás', error)
        self.assertEqual(used, ['1', '2'])                     # tentou a antiga e repôs a que estava no ar
        self.assertEqual(site['commit'], 'b' * 40)
        self.assertNotIn('rejected_sha', site)

    def watch(self, sha, enqueue=None, **extra):
        store.save_site({**SITE, 'deployed_at': 1.0, 'auto_deploy': True, **extra})
        queue = enqueue or mock.Mock(return_value={'job_id': 'x'})
        from server import deployhistory
        with mock.patch.object(gitops, 'panel_config', return_value={}), mock.patch.object(store, 'sites', return_value=[store.site(SITE['id'])]), \
                mock.patch.object(gitops, 'project_status', return_value={'behind': 1, 'remote': {'sha': sha}}), \
                mock.patch.object(deployhistory, 'queue', side_effect=lambda q, *a, **k: q(*a, **k)):
            gitops.watch_once(queue)
        return queue

    def test_automatic_deploys_do_not_undo_going_back(self):
        self.assertFalse(self.watch('b' * 40, rejected_sha='b' * 40).called)
        self.assertTrue(self.watch('c' * 40, rejected_sha='b' * 40).called)       # um commit novo já se publica

    def test_a_commit_the_queue_refused_is_tried_again(self):
        self.watch('c' * 40, enqueue=mock.Mock(side_effect=RuntimeError('fila cheia')))
        self.assertNotEqual(store.site(SITE['id']).get('auto_deployed_sha'), 'c' * 40)
        self.assertTrue(self.watch('c' * 40).called)

    def test_a_push_during_a_deploy_gets_its_own_turn(self):
        kind = 'site.seguro.deploy'
        self.addCleanup(store.execute, 'DELETE FROM jobs WHERE kind=?', (kind,))
        store.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)', ('corre-094', kind, 'running', time.time(), None, ''))
        self.assertEqual(core.running_job(kind), 'corre-094')
        self.assertIsNone(core.running_job(kind, ('queued',)))
        store.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)', ('espera-094', kind, 'queued', time.time(), None, ''))
        self.assertEqual(core.enqueue(kind, lambda log: None, unique='queued'), {'job_id': 'espera-094', 'existing': True})


class AccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def test_a_stolen_session_cannot_take_accounts(self):
        body = {'username': 'intruso-094', 'password': 'outra-palavra-1234', 'role': 'admin'}
        self.addCleanup(store.execute, "DELETE FROM users WHERE username='intruso-094'")
        self.assertEqual(self.client.post('/api/users', json=body, headers=self.headers).status_code, 403)
        wrong = self.client.post('/api/users', json={**body, 'confirm_password': 'errada-errada-1'}, headers=self.headers)
        self.assertIn(wrong.status_code, (401, 403))
        self.assertEqual(self.client.post('/api/users', json={**body, 'role': 'viewer'}, headers=self.headers).status_code, 200)
        uid = store.query("SELECT id FROM users WHERE username='intruso-094'")[0]['id']
        self.assertEqual(self.client.patch(f'/api/users/{uid}', json={'role': 'admin'}, headers=self.headers).status_code, 403)
        self.assertEqual(self.client.patch(f'/api/users/{uid}', json={'password': 'mais-uma-palavra-12'}, headers=self.headers).status_code, 403)
        self.assertEqual(self.client.patch(f'/api/users/{uid}', json={'password': 'mais-uma-palavra-12', 'confirm_password': PASSWORD}, headers=self.headers).status_code, 200)

    def test_failed_sign_ins_are_recorded_and_never_show_what_was_typed(self):
        self.addCleanup(store.execute, "DELETE FROM audit WHERE action='session.login.failed'")
        self.addCleanup(core.attempts.clear)
        store.execute("DELETE FROM audit WHERE action='session.login.failed'")          # as de outros testes
        r = self.client.post('/api/auth/login', json={'username': 'palavra-no-sitio-errado', 'password': 'nao-e-esta-1234'})
        self.assertEqual(r.status_code, 401)
        rows = store.query("SELECT * FROM audit WHERE action='session.login.failed'")
        self.assertEqual(len(rows), 1)
        self.assertNotIn('palavra-no-sitio-errado', json.dumps(rows[0]))
        self.assertIn('desconhecido', json.dumps(rows[0], ensure_ascii=False))

    def test_several_failures_warn(self):
        self.addCleanup(store.execute, "DELETE FROM audit WHERE action='session.login.failed'")
        warned = lambda: 'Várias entradas falhadas no painel' in [n['title'] for n in features.notifications()]
        self.assertFalse(warned())
        for _ in range(features.LOGIN_ALERT):
            store.audit('session.login.failed', '203.0.113.9 · teste')
        self.assertTrue(warned())

    def test_env_files_are_for_administrators(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            with mock.patch.object(accounts, 'current_user', return_value={'role': 'operator'}):
                for target, names in ((base / '.env', ()), (base / 'notas.txt', ('.env',))):
                    with self.subTest(target), self.assertRaises(files.HTTPException) as err:
                        files.guard_secrets(None, base, target, *names)
                    self.assertEqual(err.exception.status_code, 403)
                self.assertFalse(files.guard_secrets(None, base, base / 'index.html'))
            with mock.patch.object(accounts, 'current_user', return_value={'role': 'admin'}):
                self.assertTrue(files.guard_secrets(None, base, base / '.env'))


class HonestNumberTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = shared_session()['client']

    def test_only_people_opening_pages_count_as_visits(self):
        page = siteanalytics.is_page
        self.assertTrue(page('GET', 200, '/precos', SAFARI))
        for method, code, path, ua in (('GET', 200, '/api/ifoo/public/version', SAFARI), ('GET', 200, '/precos', 'IFoo-HortFruit-Site/1.0'),
                                       ('POST', 200, '/precos', SAFARI), ('GET', 404, '/precos', SAFARI), ('GET', 200, '/app.js', SAFARI), ('GET', 200, '/', SAFARI + ' bot')):
            with self.subTest(path=path, ua=ua, code=code):
                self.assertFalse(page(method, code, path, ua))
        self.assertTrue(page('GET', 200, '/apicultura', SAFARI))

    def test_a_site_switched_off_on_purpose_has_no_server_errors(self):
        self.assertFalse(siteanalytics.is_error(503, SAFARI, offline=True))
        self.assertTrue(siteanalytics.is_error(503, SAFARI))
        self.assertTrue(siteanalytics.is_error(500, SAFARI, offline=True))
        self.assertFalse(siteanalytics.is_error(502, 'XDC-Control-Uptime/1'))
        line = f'198.51.100.7 - - [12/Dec/2026:10:00:00 +0000] "GET / HTTP/1.1" 503 10 "-" "{SAFARI}"'
        self.assertEqual(visitstats.Batch('sal', ['a']).offline, {'a'})
        self.assertIsNotNone(siteanalytics.LINE.match(line))

    def test_a_partial_backup_is_a_failure(self):
        rows = [{'engine': 'PostgreSQL', 'name': 'boa'}, {'engine': 'PostgreSQL', 'name': 'ma'}]

        def dump(engine, name, *a, **k):
            if name == 'ma':
                raise RuntimeError('sem acesso')
            return Path('boa.sql')
        cfg = {**backups.config(), 'databases': [], 'remote': {'kind': 'none'}}
        with mock.patch.object(backups, 'config', return_value=cfg), mock.patch.object(system, 'databases', return_value=rows), \
                mock.patch.object(backups, 'dump', side_effect=dump), mock.patch.object(backups, 'apply_retention'), self.assertRaises(RuntimeError) as err:
            backups.run_scheduled(lambda m: None)
        self.assertIn('1 de 2', str(err.exception))
        self.assertIn('ma', str(err.exception))

    def test_operation_lists_come_without_logs(self):
        self.addCleanup(store.execute, "DELETE FROM jobs WHERE id='registo-094'")
        store.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)', ('registo-094', 'teste.094', 'success', time.time(), time.time(), 'linha comprida'))
        for rows in (self.client.get('/api/jobs').json(), self.client.get('/api/overview').json()['jobs']):
            row = next(r for r in rows if r['id'] == 'registo-094')
            self.assertNotIn('log', row)
            self.assertEqual(row['size'], 14)
        self.assertEqual(self.client.get('/api/jobs/registo-094').json()['log'], 'linha comprida')
        self.assertEqual(self.client.get('/api/jobs/nao-existe').status_code, 404)

    def test_ports_tell_listening_from_open(self):
        rows = [{'port': 22, 'proto': 'TCP', 'exposure': 'public'}, {'port': 8095, 'proto': 'TCP', 'exposure': 'public'}, {'port': 80, 'proto': 'TCP', 'exposure': 'public'},
                {'port': 5432, 'proto': 'TCP', 'exposure': 'local'}, {'port': 9000, 'proto': 'TCP', 'exposure': 'docker'}]
        fw = {'active': True, 'defaults': {'incoming': 'deny'}, 'rules': [{'to': '22/tcp', 'from': 'Anywhere', 'action': 'LIMIT'}, {'to': '80/tcp', 'from': '192.168.1.0/24', 'action': 'ALLOW'}]}
        with mock.patch.object(features, 'ports', side_effect=lambda: [dict(r) for r in rows]), mock.patch.object(fwaccess, 'local_networks', return_value=['192.168.1.0/24']):
            with mock.patch.object(features, 'firewall_view', return_value=fw):
                found = {r['port']: (r['open'], r['access']) for r in features.ports_view()}
            with mock.patch.object(features, 'firewall_view', side_effect=RuntimeError):
                self.assertEqual({r['open'] for r in features.ports_view()}, {None})          # sem ler a firewall não se afirma nada
        self.assertEqual(found, {22: (True, 'all'), 8095: (False, 'none'), 80: (True, 'lan'), 5432: (False, 'none'), 9000: (True, 'all')})

    def test_a_project_behind_the_tunnel_has_https_and_is_a_subdomain(self):
        rows = [{'name': 'loja.exemplo.pt', 'site': None}, {'name': 'exemplo.pt', 'site': None}, {'name': 'outro.pt', 'site': None}]
        with mock.patch.object(features, 'domains_all', return_value=rows), mock.patch.object(features, 'certificates', return_value=[]), \
                mock.patch.object(zones, 'zones_all', return_value=[{'name': 'exemplo.pt', 'mode': 'cloudflare', 'tunnel': {'apex': False}}]):
            answer = features.domains()
            found = {d['name']: (d['tunnel'], d['parent']) for d in (answer['domains'] if isinstance(answer, dict) else answer) if d['name'] in {r['name'] for r in rows}}
            self.assertTrue(tunnel.covers('loja.exemplo.pt'))
            zone = zones.zones_list()['zones'][0]
        self.assertEqual(found, {'loja.exemplo.pt': (True, 'exemplo.pt'), 'exemplo.pt': (False, None), 'outro.pt': (False, None)})
        self.assertEqual(zone['in_use'], 1)

    def test_up_to_date_includes_the_operating_system(self):
        quiet = [mock.patch.object(system, 'LINUX', True), mock.patch.object(store, 'setting', return_value={})]
        for updates, tone, value in (([], 'ok', 'Em dia'), ([{'package': 'openssl', 'security': True}], 'warn', '1 disponível'), ([{'package': 'nano', 'security': False}], 'mute', '1 disponível')):
            with self.subTest(value=value, tone=tone), quiet[0], quiet[1], mock.patch.object(system, 'host_extra', return_value={'reboot_required': False}), \
                    mock.patch.object(features, 'updates', return_value={'updates': updates}):
                if Path('/var/run/reboot-required').exists():
                    self.skipTest('este servidor pede um reinício')
                card = statusstrip.updates_card()
                self.assertEqual((card['tone'], card['value']), (tone, value))
        with quiet[1], mock.patch.object(system, 'LINUX', False):
            self.assertNotEqual(statusstrip.updates_card()['value'], 'Em dia')       # não sabe: não diz que está


class SilentAlertTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def setUp(self):
        for key in ('alerts:config', 'alerts:webhook_url', 'alerts:hooks'):
            self.addCleanup(store.set_setting, key, store.setting(key))
        store.set_setting('alerts:hooks', None)
        store.set_setting('alerts:config', {'enabled': False})
        store.set_setting('alerts:webhook_url', None)

    def test_a_ready_channel_with_alerts_off_is_said_and_switched_on_in_one_step(self):
        self.assertEqual(statusstrip.alerts_card()['value'], 'Sem canal')
        self.assertEqual(self.client.post('/api/alerts/enable', headers=self.headers).status_code, 409)
        store.set_setting('alerts:webhook_url', 'https://discord.com/api/webhooks/1/x')
        store.set_setting('alerts:config', {'enabled': False, 'webhook': {'enabled': True, 'kind': 'discord', 'host': 'discord.com'}})
        self.assertEqual(statusstrip.alerts_card()['value'], 'Desligados')
        self.assertEqual(self.client.get('/api/alerts').json()['idle'], ['webhook'])
        r = self.client.post('/api/alerts/enable', headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()['idle'], [])
        self.assertNotIn('webhooks/1/x', r.text)
        self.assertTrue(alerts.config()['enabled'])
        self.assertEqual(alerts.config()['webhook']['kind'], 'discord')


class SshKeyTests(unittest.TestCase):
    HIDDEN = '100 90 0:25 /systemd/inaccessible/dir /home ro,nosuid - tmpfs tmpfs ro'

    def test_the_isolation_of_the_service_is_noticed(self):
        self.assertTrue(ops.homes_hidden(self.HIDDEN))
        self.assertFalse(ops.homes_hidden('100 90 8:1 / /home rw,relatime - ext4 /dev/sda1 rw'))
        with mock.patch.object(ops, 'homes_hidden', return_value=True):
            self.assertEqual(ops.outside(['id'])[0], 'systemd-run')
        with mock.patch.object(ops, 'homes_hidden', return_value=False):
            self.assertEqual(ops.outside(['id']), ['id'])

    def test_unreadable_is_not_the_same_as_no_keys(self):
        self.assertIsNone(ops._parse_keys(None))
        self.assertEqual(ops._parse_keys(''), [])

    def test_a_reading_that_stops_halfway_is_unknown(self):
        pwd = mock.Mock()
        pwd.getpwnam.return_value.pw_dir = '/home/ana'
        done = lambda out: mock.patch.object(ops.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, out, b''))
        with mock.patch.dict('sys.modules', {'pwd': pwd}), mock.patch.object(ops, 'homes_hidden', return_value=False), mock.patch.object(ops.secrets, 'token_hex', return_value='m'):
            with done(b'xdc-m ana\nssh-ed25519 AAAA'):
                self.assertEqual(ops._key_files(['ana']), {'ana': None})
            with done(b'xdc-m ana\nssh-ed25519 AAAA ana@pc\n\nxdc-m\n'):
                self.assertEqual(ops._key_files(['ana']), {'ana': 'ssh-ed25519 AAAA ana@pc'})


if __name__ == '__main__':
    unittest.main()
