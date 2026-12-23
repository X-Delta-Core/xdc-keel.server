"""Webhooks: mensagens de cada serviço, fila com novas tentativas, vários destinos e os acontecimentos que lhes chegam."""
import hashlib
import hmac
import json
import time
import unittest
from unittest import mock

try:                                  # primeiro: aponta XDC_DATA para uma pasta temporária antes de carregar o servidor
    from test_panel import shared_session
except ImportError:
    from tests.test_panel import shared_session
from server import alerts, app as core, features, gitops, notify, ops, store, vault

URL = 'https://discord.com/api/webhooks/123/segredo-do-canal'


def example(**over):
    values = {'level': 'danger', 'project': 'loja', 'summary': 'Resumo', 'fields': [('Commit', '4f2a91c · Corrige', 'https://github.com/a/b/commit/4f2a91c')],
              'links': [('Abrir', 'https://loja.pt')], 'error': 'npm ERR!', 'action': 'Vê o registo.', **over}
    return notify.event('deploy.failed', values.pop('title', 'loja: a publicação falhou'), **values)


def answer(status=200, data=None, headers=None):
    r = mock.Mock(status_code=status, is_success=200 <= status < 300, headers=headers or {})
    r.json.return_value = data if data is not None else {}
    return r


class Clean(unittest.TestCase):
    """Cada teste começa sem webhooks e com os avisos ligados; no fim fica tudo como estava."""
    def setUp(self):
        s = shared_session()                                    # cria a base e entra
        self.client, self.headers = s['client'], {'x-csrf-token': s['csrf']}
        notify.ensure()
        for key in ('alerts:config', 'alerts:hooks', 'alerts:webhook_url', 'alerts:webhook_secret', 'alerts:maintenance', 'alerts:sent', 'alerts:tested'):
            self.addCleanup(store.set_setting, key, store.setting(key))
            store.set_setting(key, None)
        store.set_setting('alerts:config', {'enabled': True})
        store.execute('DELETE FROM notify_outbox')
        self.addCleanup(store.execute, 'DELETE FROM notify_outbox')
        self.addCleanup(store.execute, "DELETE FROM settings WHERE key LIKE 'alerts:hook:%'")
        # a entrega automática não interfere: cada teste chama `pump`
        wake = mock.patch.object(notify._wake, 'set')
        wake.start()
        self.addCleanup(wake.stop)

    def hook(self, ident='aaaa', kind='discord', events=notify.EVENT_IDS, enabled=True, url=URL):
        notify.save_hooks(notify.hooks() + [{'id': ident, 'name': ident, 'kind': kind, 'host': 'discord.com', 'enabled': enabled, 'events': list(events), 'sender': ''}])
        store.set_setting(f'alerts:hook:{ident}:url', url)

    def rows(self):
        return store.query('SELECT * FROM notify_outbox ORDER BY id')


class FormatTests(unittest.TestCase):
    def test_discord_uses_the_new_components(self):
        url, headers, data = notify.request_for('discord', URL + '?thread_id=9', example(), name='Keel')
        body = json.loads(data)
        self.assertEqual(set(url.split('?')[1].split('&')), {'thread_id=9', 'wait=true', 'with_components=true'})
        self.assertEqual((body['flags'], body['username'], body['allowed_mentions']), (32768, 'Keel', {'parse': []}))          # nunca faz @everyone
        self.assertFalse({'content', 'embeds'} & set(body))                                        # com o formato novo, o Discord recusa-os
        box = body['components'][0]
        self.assertEqual((box['type'], box['accent_color']), (17, notify.COLORS['danger']))
        button = next(c for c in box['components'] if c['type'] == 1)['components'][0]
        self.assertEqual((button['style'], button['url']), (5, 'https://loja.pt'))
        self.assertNotIn('custom_id', button)

    def test_discord_limits_hold_for_a_huge_message(self):
        huge = notify.event('server', 'T' * 900, 'x' * 9000, 'danger', items=[('i' * 500, 'd' * 900, 'danger')] * 40, fields=[('n' * 90, 'v' * 900)] * 30, error='e' * 9000, action='a' * 900)
        body = notify.discord_v2(huge)
        parts = body['components'][0]['components']
        self.assertLessEqual(sum(len(c['content']) for c in parts if c['type'] == 10), 4000)
        self.assertLessEqual(len(parts) + 1, 40)
        embed = notify.discord_embed(huge)['embeds'][0]
        self.assertLessEqual(len(embed['title']) + len(embed['description']) + sum(len(f['name']) + len(f['value']) for f in embed['fields']), 6000)

    def test_text_from_outside_is_shown_and_never_formatted(self):
        self.assertEqual(notify.md('[clica](https://mau.pt) @everyone **x**'), r'\[clica\]\(https://mau.pt\) \@everyone \*\*x\*\*')
        self.assertEqual(notify.md('https://a-b.pt/x_y'), 'https://a-b.pt/x_y')
        self.assertNotIn('```\nfim', notify.code_block('a```\nfim')[4:-4])

    def test_secrets_in_an_error_never_leave_the_server(self):
        dirty = 'DB_PASSWORD=abc123456 https://ana:senha@git.pt/x ghp_ABCDEFGHIJKLMNOP Bearer abcdefghijkl ' + URL
        text = notify.clean(dirty)
        for secret in ('abc123456', 'senha', 'ABCDEFGHIJ', 'abcdefghijkl', 'segredo-do-canal'):
            self.assertNotIn(secret, text)

    def test_generic_is_signed_with_the_shared_secret(self):
        url, headers, data = notify.request_for('generic', 'https://x.test/h', example(), 'segredo', 'Painel')
        body = json.loads(data)
        self.assertEqual((url, body['event'], body['level'], body['source'], body['project']), ('https://x.test/h', 'deploy.failed', 'danger', 'Painel', 'loja'))
        self.assertIn('npm ERR!', body['body'])
        self.assertEqual(headers['X-XDC-Signature'], 'sha256=' + hmac.new(b'segredo', data, hashlib.sha256).hexdigest())
        self.assertNotIn('X-XDC-Signature', notify.request_for('generic', 'https://x.test/h', example())[1])

    def test_other_services(self):
        slack = json.loads(notify.request_for('slack', 'https://s.test', example(title='a <b> & c'))[2])
        self.assertEqual(slack['text'], 'a &lt;b&gt; &amp; c')
        self.assertEqual(slack['attachments'][0]['blocks'][0]['type'], 'header')
        card = json.loads(notify.request_for('teams', 'https://t.test', example())[2])['attachments'][0]
        self.assertEqual((card['contentType'], card['content']['type']), ('application/vnd.microsoft.card.adaptive', 'AdaptiveCard'))
        url, headers, data = notify.request_for('ntfy', 'https://ntfy.sh/o-meu-tópico', example(), 'tk')
        body = json.loads(data)
        self.assertEqual((url, body['topic'], body['priority'], headers['Authorization']), ('https://ntfy.sh/', 'o-meu-tópico', 5, 'Bearer tk'))
        for value in headers.values():
            value.encode('ascii')                       # um título com acentos num cabeçalho rebentava o pedido
        url, headers, _ = notify.request_for('gotify', 'https://g.test/', example(), 'app')
        self.assertEqual((url, headers['X-Gotify-Key']), ('https://g.test/message', 'app'))

    def test_url_checks(self):
        for bad in ('ftp://x.test', 'https://user:pass@x.test/h', 'nada', ''):
            with self.assertRaises(ValueError):
                notify.check_url(bad)
        for bad in ('https://discord.com/channels/1/2', 'https://discord.gg/abc', 'https://mau.pt/api/webhooks/1/x', 'http://discord.com/api/webhooks/1/x'):
            with self.assertRaises(ValueError):
                notify.check_url(bad, 'discord')
        self.assertEqual(notify.check_url(f' {URL} ', 'discord'), URL)

    def test_url_and_secret_are_encrypted_at_rest(self):
        for key in ('alerts:webhook_url', 'alerts:hook:abc:url', 'alerts:hook:abc:secret'):
            self.assertTrue(vault.is_secret(key))


class DeliveryTests(Clean):
    def test_falls_back_when_discord_refuses_the_new_format(self):
        self.hook()
        with mock.patch.object(notify.httpx, 'post', side_effect=[answer(400, {'code': 50006}), answer(400, {'code': 50006}), answer(204)]) as sent:
            notify.deliver(notify.hooks()[0], example())
        last = json.loads(sent.call_args.kwargs['content'])
        self.assertIn('embeds', last)
        self.assertNotIn('with_components', sent.call_args.args[0])
        self.assertTrue(sent.call_args.kwargs['headers']['User-Agent'].startswith('DiscordBot ('))

    def test_waits_when_asked_and_then_delivers_in_order(self):
        self.hook()
        self.assertEqual(notify.emit(example(title='um')), 1)
        self.assertEqual(notify.emit(example(title='dois')), 1)
        with mock.patch.object(notify.httpx, 'post', return_value=answer(429, {'retry_after': 7.5})) as sent:
            self.assertEqual(notify.pump(), 0)
            self.assertEqual(sent.call_count, 1)                              # o segundo nem tentou
        self.assertTrue(all(r['status'] == 'queued' and r['next'] > time.time() + 5 for r in self.rows()))
        with mock.patch.object(notify.httpx, 'post', return_value=answer(200)):
            self.assertEqual(notify.pump(time.time() + 10), 2)
        self.assertEqual([(r['title'], r['status'], r['payload']) for r in self.rows()], [('um', 'sent', None), ('dois', 'sent', None)])

    def test_a_deleted_webhook_is_said_and_not_repeated(self):
        self.hook()
        notify.emit(example())
        with mock.patch.object(notify.httpx, 'post', return_value=answer(404, {'code': 10015})):
            notify.pump()
        row = self.rows()[0]
        self.assertEqual(row['status'], 'failed')
        self.assertIn('já não existe', row['error'])
        self.assertFalse(notify.public_hooks()[0]['last']['ok'])
        self.assertNotIn('segredo-do-canal', json.dumps(self.client.get('/api/alerts').json()))

    def test_a_passing_failure_gives_up_after_some_attempts(self):
        self.hook()
        notify.emit(example())
        with mock.patch.object(notify.httpx, 'post', return_value=answer(503)):
            for _ in range(notify.MAX_ATTEMPTS):
                notify.pump(time.time() + 10 ** 6)
        self.assertEqual((self.rows()[0]['status'], self.rows()[0]['attempts']), ('failed', notify.MAX_ATTEMPTS))

    def test_only_who_asked_receives_and_silence_is_respected(self):
        self.hook('todos')
        self.hook('sites', events=['uptime.down'])
        self.hook('parado', enabled=False)
        self.assertEqual(notify.emit(example()), 1)
        self.assertEqual(notify.emit(notify.event('uptime.down', 'x', level='danger')), 2)
        store.set_setting('alerts:maintenance', {'until': time.time() + 60})
        self.assertEqual(notify.emit(example()), 0)
        store.set_setting('alerts:maintenance', None)
        store.set_setting('alerts:config', {'enabled': False})
        self.assertEqual(notify.emit(example()), 0)


class HookApiTests(Clean):
    def post(self, path, data=None):
        return self.client.post('/api/alerts/' + path, json=data or {}, headers=self.headers)

    def test_create_test_and_delete(self):
        store.set_setting('alerts:config', {'enabled': False})
        with mock.patch.object(notify.httpx, 'get', return_value=answer(200, {'name': 'Avisos'})):
            r = self.post('hooks', {'kind': 'discord', 'url': URL, 'events': ['deploy.success', 'deploy.failed']})
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertTrue(data['switched_on'] and data['enabled'])                      # ligar um webhook liga os avisos: era isto que calava o Discord
        self.assertEqual((data['hooks'][0]['name'], data['hooks'][0]['events']), ('Avisos', ['deploy.success', 'deploy.failed']))
        self.assertNotIn('segredo-do-canal', r.text)
        self.assertNotIn('segredo-do-canal', store.query("SELECT value FROM settings WHERE key=?", (f"alerts:hook:{data['id']}:url",))[0]['value'])
        with mock.patch.object(notify.httpx, 'post', return_value=answer(200)) as sent:
            self.assertEqual(self.post(f"hooks/{data['id']}/test", {'event': 'server'}).status_code, 200)
            self.assertIn('teste', sent.call_args.kwargs['content'].decode())
        self.assertEqual(self.client.get('/api/alerts').json()['deliveries'][0]['status'], 'sent')
        self.assertEqual(self.client.delete('/api/alerts/hooks/' + data['id'], headers=self.headers).json()['hooks'], [])
        self.assertIsNone(store.setting(f"alerts:hook:{data['id']}:url"))

    def test_refuses_what_would_never_work(self):
        self.assertEqual(self.post('hooks', {'kind': 'discord', 'url': 'https://discord.gg/abc'}).status_code, 400)
        self.assertEqual(self.post('hooks', {'kind': 'slack', 'url': 'https://s.test/x', 'events': []}).status_code, 400)
        with mock.patch.object(notify.httpx, 'get', return_value=answer(404, {'code': 10015})):
            r = self.post('hooks', {'kind': 'discord', 'url': URL})
        self.assertEqual(r.status_code, 400)
        self.assertIn('já não existe', r.text)
        self.assertEqual(notify.hooks(), [])

    def test_every_sample_builds_for_every_service(self):
        for event in ('deploy.success', 'deploy.failed', 'uptime.down', 'update.available', 'server'):
            for kind in notify.KINDS:
                self.assertTrue(notify.request_for(kind, URL, notify.sample(event))[2])
        self.assertIsNone(notify.sample('nada'))

    def test_the_old_single_webhook_keeps_working(self):
        store.set_setting('alerts:webhook_url', URL)
        store.set_setting('alerts:config', {'enabled': True, 'webhook': {'enabled': True, 'kind': 'discord', 'host': 'discord.com'}})
        self.assertEqual(notify.emit(example()), 1)
        r = self.client.post('/api/alerts', json={'enabled': True}, headers=self.headers)       # guardar o email não perde o webhook
        self.assertEqual([(h['id'], h['kind'], h['enabled']) for h in r.json()['hooks']], [('principal', 'discord', True)])
        self.assertEqual(notify.secret_of('principal', 'url'), URL)
        self.assertIsNone(store.setting('alerts:webhook_url'))


class SourceTests(Clean):
    def test_deploys_are_announced_with_commit_and_error(self):
        self.hook()
        site = {'id': 'loja', 'name': 'loja', 'domain': 'loja.pt', 'repository': 'https://github.com/ana/loja', 'branch': 'main', 'commit': 'a' * 40, 'commit_info': {'message': 'Corrige *tudo*\nmais', 'author': 'Ana'}}
        with mock.patch.object(store, 'site', return_value=site):
            notify.job_finished('site.loja.deploy', True, 48)
            notify.job_finished('site.loja.deploy', False, 5, 'erro técnico', {'cause': 'Falta o comando.', 'action': 'Cria-o.'})
            notify.job_finished('site.loja.rollback', True, 3)
        good, bad, back = [json.loads(r['payload']) for r in self.rows()]
        self.assertEqual((good['event'], good['title']), ('deploy.success', 'loja publicado'))
        self.assertEqual(good['fields'][0], ['Commit', 'aaaaaaa · Corrige *tudo*', 'https://github.com/ana/loja/commit/' + 'a' * 40])
        self.assertEqual(good['links'], [['Abrir', 'https://loja.pt']])
        self.assertEqual((bad['event'], bad['error'], bad['action']), ('deploy.failed', 'erro técnico', 'Cria-o.'))
        self.assertEqual(back['event'], 'deploy.rollback')

    def test_a_real_operation_that_fails_reaches_the_queue(self):
        self.hook()

        def broken(log):
            raise RuntimeError('rebentou')
        job = core.enqueue('service.nginx.restart', broken)['job_id']
        for _ in range(100):
            if self.rows():
                break
            time.sleep(.05)
        self.assertEqual(store.query('SELECT status FROM jobs WHERE id=?', (job,))[0]['status'], 'failed')
        self.assertEqual((self.rows()[0]['event'], json.loads(self.rows()[0]['payload'])['error']), ('job.failed', 'rebentou'))
        self.assertEqual(notify.job_finished('service.nginx.restart', True, 1), 0)              # o que corre bem não faz barulho

    def test_the_panel_update_is_announced_before_the_restart(self):
        self.hook()
        gitops._announce('Painel atualizado', 'success', {'sha': 'b' * 40, 'message': 'Keel 0.9.4', 'author': 'Ana'}, 'https://github.com/a/b/commit/' + 'b' * 40)
        e = json.loads(self.rows()[0]['payload'])
        self.assertEqual((e['event'], e['fields'][0][1]), ('update.installed', core.VERSION))

    def test_uptime_says_how_long_it_was_down(self):
        self.hook()
        m = {'name': 'Loja', 'target': 'https://loja.pt'}
        ops._notify('x', 'y', m, False, 'HTTP 502')
        ops._notify('x', 'y', m, True, '', 185)
        down, up = [json.loads(r['payload']) for r in self.rows()]
        self.assertEqual((down['event'], up['event']), ('uptime.down', 'uptime.up'))
        self.assertIn(['Esteve em baixo', '3 min 05 s', ''], up['fields'])

    def test_notices_are_grouped_and_updates_said_once(self):
        self.hook()
        notices = [{'id': '1', 'level': 'warning', 'title': 'Disco', 'detail': 'd', 'kind': 'metrics'}, {'id': '2', 'level': 'danger', 'title': 'nginx falhou', 'detail': 'd', 'kind': 'service'},
                   {'id': '3', 'level': 'update', 'title': 'Atualização do painel disponível', 'detail': 'd', 'kind': 'panel-update', 'sha': 'aaa'},
                   {'id': '4', 'level': 'update', 'title': 'loja: nova versão', 'detail': 'd', 'kind': 'project-update', 'auto': True},      # vai publicar-se sozinha
                   {'id': '5', 'level': 'danger', 'title': 'Operação falhada: x', 'detail': 'd', 'kind': 'job'},                             # já avisada na hora
                   {'id': '6', 'level': 'info', 'title': 'conselho', 'detail': 'd', 'kind': 'advice'}]
        with mock.patch.object(features, 'notifications', return_value=notices):
            self.assertEqual(alerts.evaluate_once(), 3)
            self.assertEqual([(r['event'], r['level']) for r in self.rows()], [('server', 'danger'), ('update.available', 'update')])
            self.assertEqual(alerts.evaluate_once(), 0)
            notices[2]['sha'] = 'bbb'                                          # outra versão: volta a dizer
            self.assertEqual(alerts.evaluate_once(), 1)
            sent = store.setting('alerts:sent')
            store.set_setting('alerts:sent', {k: v - 7 * 3600 for k, v in sent.items()})
            self.assertEqual(alerts.evaluate_once(), 2)                        # os problemas repetem-se ao fim do intervalo; a atualização não

    def test_any_channel_counts_the_webhook(self):
        self.assertFalse(alerts.any_channel(alerts.config()))
        self.hook()
        self.assertTrue(alerts.any_channel(alerts.config()))


if __name__ == '__main__':
    unittest.main()
