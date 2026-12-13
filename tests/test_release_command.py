"""Comando de publicação: as migrações correm na versão nova ANTES de ela entrar no ar; se falharem, a anterior continua."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:                                  # primeiro: aponta XDC_DATA para uma pasta temporária antes de carregar o servidor
    import test_panel
except ImportError:
    import tests.test_panel as test_panel
from server import deploy, store

SITE = {'id': 'api-net', 'name': 'API', 'domain': 'api.test', 'repository': 'https://github.com/example/api', 'branch': 'main',
        'runtime': 'app', 'port': 5080, 'public_dir': '.', 'build': 'none', 'source': 'git', 'access': 'domain',
        'components': [{'id': 'api', 'kind': 'dotnet', 'path': '/', 'dir': 'dotnet', 'port': 5080, 'health': '/health'}],
        'release_command': 'dotnet .xdc/api/Xdc.Api.dll migrate default', 'release_timeout': 300}


class ReleaseCommandTests(unittest.TestCase):
    def test_runs_isolated_in_the_new_release_without_secrets_in_argv(self):
        release = Path('/srv/xdc/sites/api-net/releases/123')
        args = deploy.release_command_args(SITE, release, 300)
        self.assertEqual(args[:5], ['systemd-run', '--quiet', '--collect', '--wait', '--pipe'])
        props = [args[i + 1] for i, a in enumerate(args) if a == '-p']
        self.assertIn(f'WorkingDirectory={release.as_posix()}', props)                                 # a versão NOVA, não a current
        self.assertIn(f'User={deploy.user_for(SITE)}', props)
        self.assertIn('EnvironmentFile=-/srv/xdc/sites/api-net/shared/.env', props)           # segredos pelo ficheiro, nunca em argv
        for p in ('NoNewPrivileges=true', 'ProtectSystem=strict', 'PrivateTmp=true', 'RuntimeMaxSec=300'):
            self.assertIn(p, props)
        self.assertEqual(args[-3:], ['/bin/sh', '-c', 'exec dotnet .xdc/api/Xdc.Api.dll migrate default'])

    def test_failure_stops_the_deploy_before_the_new_version_goes_live(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, release = Path(tmp), Path(tmp) / 'api-net' / 'releases' / '2'
            release.mkdir(parents=True)
            calls = []
            with mock.patch.object(deploy, 'ROOT', root), mock.patch.object(deploy.system, 'require_linux'), \
                    mock.patch.object(deploy.system, 'capabilities', return_value={'systemd': True}), \
                    mock.patch.object(deploy.runtimes, 'ensure_nginx'), mock.patch.object(deploy, 'provision_user'), \
                    mock.patch.object(deploy, 'prepare_release', return_value=(release, {'sha': 'abc'})), \
                    mock.patch.object(deploy, 'switch', side_effect=lambda *a: calls.append('switch')), \
                    mock.patch.object(deploy, 'start_app', side_effect=lambda *a: calls.append('start')), \
                    mock.patch.object(deploy.system, 'run', side_effect=RuntimeError('relation "site_settings" does not exist')), \
                    mock.patch.object(store, 'site', return_value=dict(SITE)):
                with self.assertRaises(RuntimeError) as err:
                    deploy.deploy('api-net', lambda m: None)
            self.assertIn('NÃO entrou no ar', str(err.exception))
            self.assertIn('site_settings', str(err.exception))
            self.assertEqual(calls, [])                                    # nem trocou de versão nem reiniciou nada

    def test_success_runs_before_the_switch(self):
        order, log = [], []
        with mock.patch.object(deploy.system, 'run', side_effect=lambda *a, **k: order.append('migrate') or 'Applied 1 migration'):
            deploy.run_release_command(SITE, Path('/x/releases/3'), log.append)
        self.assertEqual(order, ['migrate'])
        self.assertTrue(any('Applied 1 migration' in m for m in log))
        self.assertTrue(any('concluído' in m for m in log))
        with mock.patch.object(deploy.system, 'run') as run:                # sem comando: não corre nada
            deploy.run_release_command({**SITE, 'release_command': ''}, Path('/x'), log.append)
            run.assert_not_called()


class ReleaseCommandApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = test_panel.shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def setUp(self):
        store.save_site({k: v for k, v in SITE.items() if not k.startswith('release_')})

    def tearDown(self):
        store.execute('DELETE FROM sites WHERE id=?', (SITE['id'],))

    def test_save_validate_and_clear(self):
        url = f"/api/sites/{SITE['id']}/release-command"
        r = self.client.post(url, json={'command': 'dotnet .xdc/api/Xdc.Api.dll migrate default', 'timeout': 600}, headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(store.site(SITE['id'])['release_command'], 'dotnet .xdc/api/Xdc.Api.dll migrate default')
        self.assertEqual(store.site(SITE['id'])['release_timeout'], 600)
        self.assertEqual(self.client.post(url, json={'command': 'migrate; rm -rf /'}, headers=self.headers).status_code, 400)
        self.assertEqual(self.client.post(url, json={'command': 'x', 'timeout': 5}, headers=self.headers).status_code, 422)
        self.assertEqual(self.client.post(url, json={'command': ''}, headers=self.headers).status_code, 200)       # vazio desliga
        self.assertEqual(store.site(SITE['id'])['release_command'], '')


if __name__ == '__main__':
    unittest.main()
