"""Histórico de publicações por projeto e favicon de cada site."""
import time
import unittest
from unittest import mock

import httpx

try:
    from test_panel import config, shared_session  # define a pasta de dados temporária antes de importar o painel
except ImportError:
    from tests.test_panel import config, shared_session
from server import app as core, deployhistory, favicons, store


def fake_enqueue(kind, fn, unique=False):
    fake_enqueue.calls.append((kind, fn, unique))
    return {'job_id': f'job{len(fake_enqueue.calls)}'}


class HistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client, cls.headers = s['client'], {'x-csrf-token': s['csrf']}

    def setUp(self):
        fake_enqueue.calls = []
        store.save_site(config(id='historia', name='Historia', domain='historia.pt', deployed_at=1, commit='a' * 40,
                               commit_info={'sha': 'a' * 40, 'message': 'Primeira', 'author': 'Ana', 'date': 1}))
        deployhistory.forget('historia')
        self.addCleanup(lambda: store.execute('DELETE FROM sites WHERE id=?', ('historia',)))
        self.addCleanup(lambda: deployhistory.forget('historia'))

    def _publish(self, sha, message):
        site = store.site('historia')
        site.update(commit=sha, commit_info={'sha': sha, 'message': message, 'author': 'Rui', 'date': '2026-12-05T10:00:00Z'})
        store.save_site(site)

    def test_successful_deploy_records_commit_before_and_after(self):
        result = deployhistory.queue(fake_enqueue, 'site.historia.deploy', 'historia', 'deploy', lambda log: self._publish('b' * 40, 'Nova página'), 'xdeltacore', unique=True)
        self.assertEqual(result, {'job_id': 'job1'})
        kind, run, unique = fake_enqueue.calls[0]
        self.assertEqual((kind, unique), ('site.historia.deploy', True))
        self.assertEqual(deployhistory.history('historia')['items'][0]['status'], 'queued')
        run(print)
        item = deployhistory.history('historia')['items'][0]
        self.assertEqual((item['status'], item['commit_before'], item['commit_after']), ('success', 'a' * 40, 'b' * 40))
        self.assertEqual((item['message'], item['author'], item['actor'], item['job_id']), ('Nova página', 'Rui', 'xdeltacore', 'job1'))
        self.assertEqual(item['label'], 'Publicação')
        self.assertIsNotNone(item['duration'])

    def test_failure_is_recorded_and_raised(self):
        def boom(log):
            raise RuntimeError('npm ci falhou')
        deployhistory.queue(fake_enqueue, 'site.historia.deploy', 'historia', 'auto', boom)
        with self.assertRaises(RuntimeError):
            fake_enqueue.calls[0][1](print)
        item = deployhistory.history('historia')['items'][0]
        self.assertEqual((item['status'], item['error'], item['kind']), ('failed', 'npm ci falhou', 'auto'))
        self.assertEqual(deployhistory.history('historia')['stats']['failed'], 1)

    def test_same_operation_already_running_is_not_counted_twice(self):
        deployhistory.queue(lambda k, f, unique=False: {'job_id': 'x', 'existing': True}, 'site.historia.deploy', 'historia', 'deploy', print, unique=True)
        self.assertEqual(deployhistory.history('historia')['items'], [])

    def test_rejected_queue_leaves_no_entry(self):
        def full(kind, fn, unique=False):
            raise RuntimeError('fila cheia')
        with self.assertRaises(RuntimeError):
            deployhistory.queue(full, 'site.historia.deploy', 'historia', 'deploy', print)
        self.assertEqual(deployhistory.history('historia')['items'], [])

    def test_interrupted_entries_are_closed_on_startup(self):
        entry = deployhistory.begin('historia', 'deploy')
        store.execute('UPDATE site_deploys SET created=? WHERE id=?', (time.time() - 60, entry))
        deployhistory.recover()
        self.assertEqual(deployhistory.history('historia')['items'][0]['status'], 'interrupted')

    def _job(self, status, kind='site.historia.deploy'):
        store.execute('INSERT OR REPLACE INTO jobs VALUES (?,?,?,?,?,?)', ('repetir', kind, status, time.time(), None, ''))
        self.addCleanup(lambda: store.execute("DELETE FROM jobs WHERE id='repetir'"))

    def _mark(self, **values):
        store.save_site({**store.site('historia'), **values})

    def test_deploy_cut_by_a_restart_is_tried_again_once(self):
        sha = 'c' * 40
        self._mark(auto_deploy=True, auto_deployed_sha=sha)
        self._job('running')
        self.assertEqual(deployhistory.retry_interrupted(), ['historia'])
        self.assertIsNone(store.site('historia')['auto_deployed_sha'])
        self._mark(auto_deployed_sha=sha)           # a verificação do GitHub voltou a publicar e o painel caiu outra vez
        self.assertEqual(deployhistory.retry_interrupted(), [])
        self.assertEqual(store.site('historia')['auto_deployed_sha'], sha)
        self._mark(auto_deployed_sha='d' * 40)      # um commit novo tem direito à sua repetição
        self.assertEqual(deployhistory.retry_interrupted(), ['historia'])

    def test_deploy_still_waiting_does_not_use_up_the_retry(self):
        self._mark(auto_deploy=True, auto_deployed_sha='c' * 40)
        self._job('queued')
        self.assertEqual(deployhistory.retry_interrupted(), ['historia'])
        self.assertNotIn('auto_retried_sha', store.site('historia'))

    def test_only_unfinished_automatic_deploys_are_retried(self):
        self._mark(auto_deploy=True, auto_deployed_sha='c' * 40)
        for status, kind in (('failed', 'site.historia.deploy'), ('success', 'site.historia.deploy'), ('running', 'site.historia.rollback'),
                             ('running', 'site.apagado.deploy')):
            self._job(status, kind)
            self.assertEqual(deployhistory.retry_interrupted(), [], (status, kind))
        self._mark(auto_deploy=False)
        self._job('running')
        self.assertEqual(deployhistory.retry_interrupted(), [])

    def test_apis_and_linked_projects_are_retried_too(self):
        from server import adopt, apis
        for what, module, reader, rows in (('api', apis, 'all_apis', lambda r: [r]), ('adopted', adopt, 'all_linked', lambda r: {r['id']: r})):
            record = {'id': 'demo', 'auto_deploy': True, 'auto_deployed_sha': 'c' * 40}
            self._job('running', f'{what}.demo.deploy')
            with mock.patch.object(module, reader, return_value=rows(record)), mock.patch.object(module, 'save') as save:
                self.assertEqual(deployhistory.retry_interrupted(), ['demo'])
            self.assertIsNone(save.call_args.args[0]['auto_deployed_sha'])

    def test_error_during_shutdown_is_an_interruption_not_a_failure(self):
        def killed(log):
            deployhistory.shutting_down.set()       # o reinício chega a meio e mata o comando
            raise RuntimeError('git terminou com o código -15')
        self.addCleanup(deployhistory.shutting_down.clear)
        with mock.patch.object(core.pool, 'submit', lambda fn: fn()):
            job = deployhistory.queue(core.enqueue, 'site.historia.deploy', 'historia', 'auto', killed)['job_id']
            waiting = core.enqueue('site.historia.restart', lambda log: self.fail('não devia começar com o painel a parar'))['job_id']
        self.addCleanup(lambda: store.execute('DELETE FROM jobs WHERE id IN (?,?)', (job, waiting)))
        states = {r['id']: r['status'] for r in store.query('SELECT id, status FROM jobs WHERE id IN (?,?)', (job, waiting))}
        self.assertEqual(states, {job: 'running', waiting: 'queued'})
        self.assertEqual(deployhistory.history('historia')['items'][0]['status'], 'running')

    def test_projects_wait_for_the_panel_update(self):
        from server import gitops
        self._mark(auto_deploy=True, repository='https://github.com/x/y.git')
        status = {'behind': True, 'remote': {'sha': 'e' * 40}}
        self._job('running', 'panel.update')
        with mock.patch.object(gitops, 'panel_config', return_value={}), mock.patch.object(gitops, 'project_status', return_value=status), \
                mock.patch.object(store, 'sites', return_value=[store.site('historia')]):
            gitops.watch_once(fake_enqueue)
            self.assertEqual(fake_enqueue.calls, [])
            self._job('success', 'panel.update')
            gitops.watch_once(fake_enqueue)
        self.assertEqual([c[0] for c in fake_enqueue.calls], ['site.historia.deploy'])

    def test_api_pages_and_deploy_endpoint_records_actor(self):
        for i in range(3):
            deployhistory.event('historia', 'offline' if i % 2 else 'online')
        page = self.client.get('/api/sites/historia/deploys?limit=2').json()
        self.assertEqual(len(page['items']), 2)
        self.assertTrue(page['more'])
        rest = self.client.get(f"/api/sites/historia/deploys?limit=2&before={page['items'][-1]['id']}").json()
        self.assertEqual(len(rest['items']), 1)
        self.assertEqual(self.client.get('/api/sites/nao-existe/deploys').status_code, 404)
        with mock.patch.object(core, 'enqueue', fake_enqueue):
            r = self.client.post('/api/sites/historia/deploy', headers=self.headers)
        self.assertEqual(r.status_code, 200, r.text)
        newest = deployhistory.history('historia')['items'][0]
        self.assertEqual((newest['kind'], newest['status']), ('deploy', 'queued'))
        self.assertTrue(newest['actor'])

    def test_backfill_reads_commit_from_old_job_logs(self):
        with store.connect() as db:
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)', ('oldjob1', 'site.historia.deploy', 'success', 100.0, 130.0,
                                                                 'a clonar\nRelease publicada: cafebabe1234 · Corrige o menu\n'))
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?)', ('oldjob2', 'site.historia.offline', 'success', 200.0, 201.0, '✓ Site ligado: ok\n'))
            deployhistory.backfill(db)
        self.addCleanup(lambda: store.execute("DELETE FROM jobs WHERE id IN ('oldjob1','oldjob2')"))
        items = {i['job_id']: i for i in deployhistory.history('historia')['items']}
        self.assertEqual((items['oldjob1']['commit_after'], items['oldjob1']['message']), ('cafebabe1234', 'Corrige o menu'))
        self.assertEqual(items['oldjob2']['kind'], 'online')


PAGE = b'<!doctype html><html><head><link rel="apple-touch-icon" href="/apple.png"><link rel="icon" href="https://evil.example/x.svg">' \
       b'<link rel="icon" type="image/png" sizes="32x32" href="/fav-32.png"><link rel="icon" type="image/svg+xml" href="/icon.svg"></head></html>'
PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 40
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1 1"><rect width="1" height="1"/></svg>'


class FaviconTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = shared_session()
        cls.client = s['client']

    def setUp(self):
        store.save_site(config(id='icone', name='Icone', domain='icone.pt', deployed_at=5))
        favicons.forget('icone')
        self.addCleanup(lambda: store.execute('DELETE FROM sites WHERE id=?', ('icone',)))
        self.addCleanup(lambda: favicons.forget('icone'))

    def test_candidates_prefer_svg_and_never_leave_the_site(self):
        urls = favicons.candidates(PAGE.decode(), 'https://icone.pt/')
        self.assertEqual(urls[0], 'https://icone.pt/icon.svg')
        self.assertEqual(urls[1], 'https://icone.pt/fav-32.png')
        self.assertNotIn('https://evil.example/x.svg', urls)
        self.assertEqual(urls[-1], 'https://icone.pt/favicon.ico')
        self.assertLess(urls.index('https://icone.pt/fav-32.png'), urls.index('https://icone.pt/apple.png'))

    def test_sniff_checks_real_bytes(self):
        self.assertEqual(favicons.sniff(PNG), 'image/png')
        self.assertEqual(favicons.sniff(SVG), 'image/svg+xml')
        self.assertEqual(favicons.sniff(b'\x00\x00\x01\x00rest'), 'image/x-icon')
        self.assertIsNone(favicons.sniff(b'<html>not found</html>'))

    def _client(self, handler):
        return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)

    def test_fetch_skips_broken_icons_and_falls_back(self):
        def handler(request):
            if request.url.path == '/':
                return httpx.Response(200, headers={'content-type': 'text/html'}, content=PAGE)
            if request.url.path == '/icon.svg':
                return httpx.Response(200, content=b'<html>404 page</html>')     # um SPA devolve o index: não é imagem
            if request.url.path == '/fav-32.png':
                return httpx.Response(200, headers={'content-type': 'image/png'}, content=PNG)
            return httpx.Response(404)
        self.assertEqual(favicons.fetch(store.site('icone'), self._client(handler)), (PNG, 'image/png'))

    def test_api_serves_cached_icon_with_sandbox_and_refreshes_after_deploy(self):
        calls = []
        with mock.patch.object(favicons, 'fetch', side_effect=lambda site, client=None: calls.append(1) or (SVG, 'image/svg+xml')):
            r = self.client.get('/api/sites/icone/favicon')
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers['content-type'], 'image/svg+xml')
            self.assertIn('sandbox', r.headers['content-security-policy'])
            self.client.get('/api/sites/icone/favicon')
            self.assertEqual(len(calls), 1)                                      # da cache
            site = store.site('icone')
            site['deployed_at'] = 99
            store.save_site(site)
            self.client.get('/api/sites/icone/favicon')
            self.assertEqual(len(calls), 2)                                      # publicação nova: lido de novo

    def test_no_icon_answers_204(self):
        with mock.patch.object(favicons, 'fetch', return_value=None):
            self.assertEqual(self.client.get('/api/sites/icone/favicon').status_code, 204)
        self.assertEqual(self.client.get('/api/sites/nao-existe/favicon').status_code, 404)
