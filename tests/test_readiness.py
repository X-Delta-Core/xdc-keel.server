"""Testes do assistente «Servidor pronto», do vigia externo, do restauro de teste automático e do DNS local."""
import hashlib
import hmac
import json
import os
import shutil
import socket
import struct
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

try:
    from test_panel import shared_session
except ImportError:
    from tests.test_panel import shared_session
from server import accounts, alerts, heartbeat, localdns, readiness, restoretest, store, vault


def client():
    s = shared_session()
    return s['client'], {'x-csrf-token': s['csrf']}


# ================================================================ DNS local
class FakeDns:
    """Servidor DNS mínimo numa porta qualquer: responde com o rcode e as flags pedidas."""
    def __init__(self, rcode=0, answers=1, ad=True):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('127.0.0.1', 0))
        self.port = self.sock.getsockname()[1]
        self.rcode, self.answers, self.ad = rcode, answers, ad
        self.seen = []
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        data, peer = self.sock.recvfrom(4096)
        self.seen.append(data)
        ident = struct.unpack('>H', data[:2])[0]
        flags = 0x8180 | (0x0020 if self.ad else 0) | self.rcode
        self.sock.sendto(struct.pack('>HHHHHH', ident, flags, 1, self.answers, 0, 0) + data[12:], peer)
        self.sock.close()


class LocalDnsTests(unittest.TestCase):
    def test_query_asks_for_validation_and_reads_the_answer(self):
        fake = FakeDns(rcode=0, answers=2, ad=True)
        out = localdns.query('127.0.0.1', 'cloudflare.com', port=fake.port, timeout=2)
        self.assertEqual((out['rcode'], out['answers'], out['ad']), ('NOERROR', 2, True))
        flags = struct.unpack('>H', fake.seen[0][2:4])[0]
        self.assertTrue(flags & 0x0100 and flags & 0x0020)            # recursão + AD
        self.assertIn(b'\x0acloudflare\x03com\x00', fake.seen[0])
        self.assertIn(struct.pack('>HHI', 41, 1232, 0x8000), fake.seen[0])   # EDNS com DO

    def test_query_reports_servfail_and_silence(self):
        fake = FakeDns(rcode=2, answers=0, ad=False)
        self.assertEqual(localdns.query('127.0.0.1', 'dnssec-failed.org', port=fake.port, timeout=2)['rcode'], 'SERVFAIL')
        quiet = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        quiet.bind(('127.0.0.1', 0))
        out = localdns.query('127.0.0.1', 'x.example', port=quiet.getsockname()[1], timeout=0.3)
        quiet.close()
        self.assertIsNone(out['rcode'])
        self.assertEqual(out['error'], 'sem resposta')

    def test_response_of_another_question_is_refused(self):
        ident, packet = localdns.build_query('a.example', ident=7)
        with self.assertRaises(ValueError):
            localdns.parse_response(struct.pack('>HHHHHH', 8, 0x8180, 1, 0, 0, 0), ident)

    def test_unbound_config_listens_only_locally_with_dnssec_and_tailnet(self):
        text = localdns.render_unbound(ipv6=True, anchor=True)
        self.assertIn('interface: 127.0.0.1', text)
        self.assertIn('interface: ::1', text)
        self.assertNotIn('0.0.0.0', text)
        self.assertIn('access-control: 127.0.0.0/8 allow', text)
        self.assertIn('auto-trust-anchor-file', text)
        self.assertIn('harden-dnssec-stripped: yes', text)
        self.assertIn('forward-zone:\n    name: "ts.net."\n    forward-addr: 100.100.100.100', text)
        self.assertIn('domain-insecure: "ts.net"', text)
        # sem IPv6 no loopback e com a âncora do pacote Debian: nada repetido, nada que impeça o arranque
        other = localdns.render_unbound(ipv6=False, anchor=False)
        self.assertNotIn('::1', other.replace('::1/128', ''))
        self.assertNotIn('trust-anchor', other)

    def test_mode_follows_who_writes_resolv_conf(self):
        self.assertEqual(localdns.mode_for({'resolved': True, 'resolv': {'nameservers': ['127.0.0.53'], 'link': None}}), 'resolved')
        self.assertEqual(localdns.mode_for({'resolved': True, 'resolv': {'nameservers': [], 'link': '/run/systemd/resolve/stub-resolv.conf'}}), 'resolved')
        self.assertEqual(localdns.mode_for({'resolved': False, 'networkmanager': True, 'resolv': {'nameservers': ['100.100.100.100'], 'link': None}}), 'networkmanager')
        self.assertEqual(localdns.mode_for({'resolv': {'nameservers': ['100.100.100.100'], 'link': None}}), 'file')

    def test_fallback_never_points_back_to_tailscale_or_itself(self):
        self.assertEqual(localdns.fallbacks(['100.100.100.100', '127.0.0.1']), ['1.1.1.1'])
        self.assertEqual(localdns.fallbacks(['100.100.100.100', '192.168.1.1']), ['192.168.1.1', '1.1.1.1'])
        self.assertEqual(localdns.fallbacks(['192.168.1.1', '192.168.1.1']), ['192.168.1.1', '1.1.1.1'])      # repetidos: gateway = DNS do operador
        self.assertEqual(localdns.fallbacks(['192.168.1.1', '9.9.9.9', '192.168.1.1']), ['192.168.1.1', '9.9.9.9'])
        resolv = localdns.render_resolv(['192.168.1.1'])
        self.assertEqual(localdns.nameservers(resolv), ['127.0.0.1', '192.168.1.1'])

    def test_port_53_conflicts_and_plan(self):
        f = {'linux': True, 'installed': False, 'ipv6': True, 'resolved': False, 'networkmanager': False,
             'resolv': {'nameservers': ['100.100.100.100'], 'link': None}, 'tailscale': {'present': True, 'accept_dns': True},
             'port53': [{'ip': '127.0.0.1', 'process': 'dnsmasq'}, {'ip': '127.0.0.53', 'process': 'systemd-resolved'}, {'ip': '127.0.0.1', 'process': 'unbound'}]}
        self.assertEqual([c['process'] for c in localdns.conflicts(f)], ['dnsmasq'])
        steps = ' '.join(localdns.plan(f))
        self.assertIn('Instalar o unbound', steps)
        self.assertIn('--accept-dns=false', steps)
        self.assertIn('*.ts.net', steps)
        self.assertIn('volta atrás sozinho', steps)
        self.assertNotIn('--accept-dns=false', ' '.join(localdns.plan({**f, 'tailscale': {'present': True, 'accept_dns': False}})))

    def test_failed_check_undoes_everything_before_touching_the_resolver(self):
        folder = Path(tempfile.mkdtemp())
        conf = folder / 'xdc-local.conf'
        resolv = folder / 'resolv.conf'
        resolv.write_text('nameserver 100.100.100.100\n')
        facts = {'linux': True, 'privileged': True, 'apt': True, 'installed': True, 'active': False, 'managed': False, 'ipv6': False,
                 'resolv': {'text': resolv.read_text(), 'link': None, 'nameservers': ['100.100.100.100']}, 'resolved': False, 'networkmanager': False,
                 'tailscale': {'present': True, 'running': True, 'self': 'mini.tail1.ts.net', 'accept_dns': True}, 'port53': []}
        calls = []
        try:
            with patch.object(localdns, 'CONF', conf), patch.object(localdns, 'RESOLV', resolv), patch.object(localdns, 'facts', return_value=facts), \
                    patch.object(localdns.system, 'require_linux'), patch.object(localdns.system, 'run', side_effect=lambda a, **k: calls.append(a) or ''), \
                    patch.object(localdns, '_systemctl', side_effect=lambda *a: calls.append(('systemctl', *a)) or ''), \
                    patch.object(localdns, '_wait_unbound', return_value=True), patch.object(localdns, 'other_anchor', return_value=True), \
                    patch.object(localdns, 'check_unbound', return_value=(False, [{'label': 'DNSSEC', 'ok': False}])):
                with self.assertRaises(RuntimeError):
                    localdns.apply(lambda *_: None)
            self.assertFalse(conf.exists())                                        # configuração apagada
            self.assertEqual(resolv.read_text(), 'nameserver 100.100.100.100\n')    # resolv.conf intacto
            self.assertFalse(any(c[:2] == ['tailscale', 'set'] for c in calls if isinstance(c, list)))
            self.assertIn(('systemctl', 'disable', '--now', 'unbound'), calls)
            self.assertIsNone(store.setting('localdns:state'))
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_system_failure_after_switch_restores_resolver_and_tailscale(self):
        folder = Path(tempfile.mkdtemp())
        conf, resolv = folder / 'xdc-local.conf', folder / 'resolv.conf'
        resolv.write_text('nameserver 100.100.100.100\n')
        facts = {'linux': True, 'privileged': True, 'apt': True, 'installed': True, 'active': True, 'managed': False, 'ipv6': True,
                 'resolv': {'text': resolv.read_text(), 'link': None, 'nameservers': ['100.100.100.100']}, 'resolved': False, 'networkmanager': False,
                 'tailscale': {'present': True, 'running': True, 'self': 'mini.tail1.ts.net', 'accept_dns': True}, 'port53': []}
        calls = []
        try:
            with patch.object(localdns, 'CONF', conf), patch.object(localdns, 'RESOLV', resolv), patch.object(localdns, 'facts', return_value=facts), \
                    patch.object(localdns.system, 'require_linux'), patch.object(localdns.system, 'run', side_effect=lambda a, **k: calls.append(a) or ''), \
                    patch.object(localdns, '_systemctl', return_value=''), patch.object(localdns, '_wait_unbound', return_value=True), \
                    patch.object(localdns, 'other_anchor', return_value=True), patch.object(localdns, 'check_unbound', return_value=(True, [])), \
                    patch.object(localdns, 'check_system', return_value=(False, [{'label': 'internet', 'ok': False, 'required': True}])), \
                    patch.object(localdns.shutil, 'which', return_value='/usr/bin/tailscale'), patch.object(localdns.time, 'sleep'):
                with self.assertRaises(RuntimeError):
                    localdns.apply(lambda *_: None)
            self.assertIn(['tailscale', 'set', '--accept-dns=false'], calls)
            self.assertIn(['tailscale', 'set', '--accept-dns=true'], calls)         # o Tailscale volta a gerir o DNS
            self.assertEqual(resolv.read_text(), 'nameserver 100.100.100.100\n')    # e o ficheiro volta ao que era
            self.assertFalse(conf.exists())
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_routes_need_confirmation(self):
        c, h = client()
        self.assertEqual(c.get('/api/localdns').status_code, 200)
        r = c.post('/api/localdns/apply', json={'confirm': False}, headers=h)
        self.assertIn(r.status_code, (400, 409))     # 409 fora de Linux; 400 sem confirmação


# ================================================================ vigia externo
class HeartbeatTests(unittest.TestCase):
    def setUp(self):
        store.init()
        for key in ('heartbeat:config', 'heartbeat:key', 'heartbeat:url'):
            store.set_setting(key, None)
        heartbeat._runtime.update(last_ok=None, last_error=None, last_try=None, failures=0)

    tearDown = setUp

    def test_secrets_are_sealed(self):
        self.assertTrue(vault.is_secret('heartbeat:key') and vault.is_secret('heartbeat:url'))
        store.set_setting('heartbeat:key', 'abc123')
        raw = store.query("SELECT value FROM settings WHERE key='heartbeat:key'")[0]['value']
        self.assertNotIn('abc123', raw)

    def test_signature_matches_the_worker(self):
        body = '{"t":1}'
        self.assertEqual(heartbeat.signature('k', '/beat', body), hmac.new(b'k', b'/beat\n' + body.encode(), hashlib.sha256).hexdigest())
        self.assertIn("url.pathname + '\\n' + body", heartbeat.WORKER)     # o Worker assina exatamente o mesmo texto

    def test_worker_code_is_valid_javascript(self):
        if not shutil.which('node'):
            self.skipTest('node não instalado')
        folder = Path(tempfile.mkdtemp())
        try:
            (folder / 'worker.mjs').write_text(heartbeat.WORKER, encoding='utf-8')
            result = subprocess.run(['node', '--check', str(folder / 'worker.mjs')], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_telegram_token_goes_as_a_secret(self):
        meta = heartbeat.worker_metadata('ns', 'key', 7, '123', 'BOT:TOKEN', 'XDC · mini')
        kinds = {b['name']: b['type'] for b in meta['bindings']}
        self.assertEqual((kinds['TG_TOKEN'], kinds['HMAC_KEY'], kinds['HB']), ('secret_text', 'secret_text', 'kv_namespace'))
        self.assertNotIn('BOT:TOKEN', heartbeat.WORKER)
        self.assertEqual(next(b['text'] for b in meta['bindings'] if b['name'] == 'MINUTES'), '7')

    def test_beat_is_signed_and_tracked(self):
        store.set_setting('heartbeat:config', {'mode': 'worker', 'worker_url': 'https://w.example.workers.dev', 'minutes': 5})
        store.set_setting('heartbeat:key', 'secret-key')
        sent = {}

        def fake_post(url, content, timeout, headers):
            sent.update(url=url, body=content, sig=headers['x-xdc-signature'])
            return MagicMock(is_success=True, status_code=200)
        with patch.object(heartbeat.httpx, 'post', side_effect=fake_post):
            self.assertTrue(heartbeat.beat_once())
        self.assertEqual(sent['url'], 'https://w.example.workers.dev/beat')
        self.assertEqual(sent['sig'], heartbeat.signature('secret-key', '/beat', sent['body']))
        self.assertLess(abs(json.loads(sent['body'])['t'] - time.time()), 5)
        self.assertEqual(heartbeat.public()['level'], 'ok')
        with patch.object(heartbeat.httpx, 'post', side_effect=heartbeat.httpx.ConnectError('x')):
            self.assertFalse(heartbeat.beat_once())
        self.assertEqual(heartbeat._runtime['failures'], 1)

    def test_level(self):
        now = 10000
        self.assertEqual(heartbeat.level({}, {}, now), 'off')
        self.assertEqual(heartbeat.level({'mode': 'url'}, {'last_ok': now - 60}, now), 'ok')
        self.assertEqual(heartbeat.level({'mode': 'url'}, {'last_ok': now - 600, 'last_try': now}, now), 'warn')
        self.assertEqual(heartbeat.level({'mode': 'url'}, {}, now), 'pending')

    def test_missing_permissions_say_how_to_add_them(self):
        from server import cfmanage, zones
        with patch.object(heartbeat, '_zone_token', return_value=({'name': 'x.pt', 'zone_id': 'z'}, 't')), patch.object(cfmanage, 'account_id', return_value='acc'), \
                patch.object(zones, 'cf', side_effect=ValueError('A Cloudflare recusou o pedido: Authentication error')):
            out = heartbeat.permissions('x.pt')
        self.assertFalse(out['ok'])
        self.assertEqual([r['permission'] for r in out['rows'] if not r['ok']], list(heartbeat.NEEDED))
        self.assertIn('Workers KV Storage · Editar', out['help'])

    def test_deploy_creates_kv_worker_secret_and_cron(self):
        calls = []

        def fake_cf(method, path, token, **kw):
            calls.append((method, path, kw))
            if path.endswith('/storage/kv/namespaces') and method == 'GET':
                return []
            if path.endswith('/storage/kv/namespaces'):
                return {'id': 'ns1'}
            if path.endswith('/workers/subdomain') and method == 'GET':
                return {'subdomain': 'conta'}
            return {}
        store.set_setting('alerts:telegram_token', 'BOT:TOKEN')
        store.set_setting('alerts:config', {**alerts.config(), 'telegram': {'enabled': True, 'chat_id': '42'}})
        with patch.object(heartbeat, '_zone_token', return_value=({'name': 'x.pt'}, 't')), patch.object(heartbeat, 'permissions', return_value={'ok': True, 'rows': [], 'account': 'acc'}), \
                patch.object(heartbeat, '_cf', side_effect=fake_cf), patch.object(heartbeat, 'beat_once', return_value=True), patch.object(heartbeat.store, 'audit'):
            heartbeat.deploy_worker('x.pt', 6, lambda *_: None)
        upload = next(kw for m, p, kw in calls if m == 'PUT' and p.startswith('/accounts/acc/workers/scripts/') and p.count('/') == 5)
        meta = json.loads(upload['files']['metadata'][1])
        self.assertIn({'type': 'secret_text', 'name': 'TG_TOKEN', 'text': 'BOT:TOKEN'}, meta['bindings'])
        self.assertIn(('PUT', f'/accounts/acc/workers/scripts/{heartbeat.script_name()}/schedules', {'json': [{'cron': '* * * * *'}]}), calls)
        cfg = heartbeat.config()
        self.assertEqual((cfg['mode'], cfg['minutes'], cfg['namespace']), ('worker', 6, 'ns1'))
        self.assertTrue(cfg['worker_url'].endswith('.conta.workers.dev'))
        self.assertEqual(len(store.setting('heartbeat:key')), 64)
        store.set_setting('alerts:telegram_token', None)

    def test_url_mode_validates_and_pings(self):
        c, h = client()
        self.assertEqual(c.post('/api/heartbeat/url', json={'url': 'http://hc-ping.com/abc'}, headers=h).status_code, 400)
        with patch.object(heartbeat.httpx, 'post', return_value=MagicMock(is_success=True, status_code=200)):
            r = c.post('/api/heartbeat/url', json={'url': 'https://hc-ping.com/0f1e2d3c-aaaa-bbbb-cccc-000000000000'}, headers=h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()['mode'], r.json()['service'], r.json()['level']), ('url', 'hc-ping.com', 'ok'))
        self.assertNotIn('0f1e2d3c', json.dumps(r.json()))            # o endereço secreto não volta ao navegador

    def test_viewers_and_operators_cannot_change_the_watcher(self):
        for prefix in ('/api/heartbeat', '/api/localdns', '/api/ready'):
            self.assertTrue(accounts.forbidden_for('operator', 'POST', prefix + '/x'))


# ================================================================ restauro de teste
class RestoreTestTests(unittest.TestCase):
    def setUp(self):
        store.init()
        for key in ('restoretest:config', 'restoretest:last', 'restoretest:history', 'backup:tasks', 'backup:destinations'):
            store.set_setting(key, None)

    tearDown = setUp

    def test_ls_output_and_choice(self):
        out = '\n'.join([json.dumps({'struct_type': 'snapshot', 'id': 'x'}),
                         json.dumps({'struct_type': 'node', 'type': 'dir', 'path': '/srv'}),
                         json.dumps({'struct_type': 'node', 'type': 'file', 'path': '/var/lib/xdc/backup-staging/t/databases/postgres--host--app.sql', 'size': 50}),
                         *[json.dumps({'struct_type': 'node', 'type': 'file', 'path': f'/srv/f{i}', 'size': 100}) for i in range(10)]])
        nodes = restoretest.parse_ls(out)
        self.assertEqual(len(nodes), 11)
        self.assertEqual(restoretest.choose(nodes, 10_000, 's')[0], 'full')
        mode, chosen = restoretest.choose(nodes, 350, 's')
        self.assertEqual(mode, 'sample')
        self.assertTrue(any(restoretest.is_staging(n['path']) for n in chosen))       # as bases de dados vão sempre
        self.assertLessEqual(sum(n['size'] for n in chosen), 350)
        self.assertEqual(chosen, restoretest.choose(nodes, 350, 's')[1])                # amostra estável
        with self.assertRaises(RuntimeError):
            restoretest.choose(nodes, 40, 's')

    def test_glob_escape_and_mtime(self):
        self.assertEqual(restoretest.glob_escape('/a/b[1]*?.txt'), '/a/b\\[1]\\*\\?.txt')
        self.assertAlmostEqual(restoretest._mtime('2026-03-01T10:00:00.123456789+00:00'), 1772359200.123456, places=3)
        self.assertIsNone(restoretest._mtime('lixo'))

    def test_expected_rows_and_tables_from_dumps(self):
        folder = Path(tempfile.mkdtemp())
        try:
            pg = folder / 'postgres--host--app.sql'
            pg.write_text('SET x;\nCOPY public.users (id, name) FROM stdin;\n1\tA\n2\tB\n\\.\nCOPY public."Empty" (id) FROM stdin;\n\\.\n')
            self.assertEqual(restoretest.expected_rows(pg), {'public.users': 2, 'public."Empty"': 0})
            my = folder / 'mariadb--host--shop.sql'
            my.write_text('CREATE TABLE `orders` (\n  id int\n);\nCREATE TABLE `we``ird` (id int);\n')
            self.assertEqual(restoretest.expected_tables(my), ['orders', 'we`ird'])
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_verify_files_checks_size_and_sha_against_original(self):
        folder = Path(tempfile.mkdtemp())
        try:
            target = folder / 'restore'
            if os.name == 'nt':                    # o restic corre em Linux: em Windows só se confere tamanho e presença
                node, live = {'path': '/xdc-test-inexistente/site.txt', 'size': 5, 'mtime': None}, None
            else:
                live = folder / 'live' / 'site.txt'
                live.parent.mkdir()
                live.write_text('hello')
                stamp = live.stat().st_mtime
                iso = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(stamp)) + f'.{int(round((stamp % 1) * 1e6)) % 1000000:06d}000+00:00'
                node = {'path': str(live), 'size': 5, 'mtime': iso}
            restored = target / node['path'].lstrip('/')          # o restic recria o caminho absoluto dentro da pasta
            restored.parent.mkdir(parents=True)
            restored.write_text('hello')
            stats, problems = restoretest.verify_files(target, [node], 's')
            self.assertEqual((stats['files'], stats['bytes'], problems), (1, 5, []))
            if live:
                self.assertEqual((stats['hashes_compared'], stats['hashes_matched']), (1, 1))
                restored.write_text('hellx')
                self.assertIn('SHA-256', ' '.join(restoretest.verify_files(target, [node], 's')[1]))
            restored.write_text('hi')
            self.assertIn('Tamanho diferente', ' '.join(restoretest.verify_files(target, [node], 's')[1]))
            restored.unlink()
            self.assertIn('em falta', ' '.join(restoretest.verify_files(target, [node], 's')[1]))
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_only_temporary_databases_can_be_dropped(self):
        with self.assertRaises(RuntimeError):
            restoretest.drop_db({'engine': 'PostgreSQL', 'container': None}, 'app')

    def test_database_test_counts_rows_and_always_drops(self):
        folder = Path(tempfile.mkdtemp())
        try:
            dump = folder / 'postgres--host--app.sql'
            dump.write_text('COPY public.users (id) FROM stdin;\n1\n2\n\\.\n')
            place = {'engine': 'PostgreSQL', 'container': None, 'user': None}
            dropped = []
            with patch.object(restoretest, 'create_db'), patch.object(restoretest, '_run', return_value=''), \
                    patch.object(restoretest, 'count_rows', return_value={'public.users': 2}), patch.object(restoretest, 'drop_db', side_effect=lambda p, n: dropped.append(n)):
                row = restoretest.test_database(dump, {('postgres', 'host'): place}, lambda *_: None)
            self.assertEqual((row['ok'], row['rows'], row['expected_rows']), (True, 2, 2))
            self.assertTrue(dropped[0].startswith('xdc_restore_test_'))
            with patch.object(restoretest, 'create_db'), patch.object(restoretest, '_run', return_value=''), \
                    patch.object(restoretest, 'count_rows', return_value={'public.users': 1}), patch.object(restoretest, 'drop_db', side_effect=lambda p, n: dropped.append(n)):
                row = restoretest.test_database(dump, {('postgres', 'host'): place}, lambda *_: None)
            self.assertFalse(row['ok'])
            self.assertIn('1 linhas em vez de 2', row['detail'])
            self.assertEqual(len(dropped), 2)
            row = restoretest.test_database(dump, {}, lambda *_: None)
            self.assertIsNone(row['ok'])                                  # motor ausente: só o ficheiro
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_run_saves_report_and_alerts_on_failure(self):
        store.set_setting('backup:tasks', [{'id': 'aaaaaaaa', 'name': 'Tudo', 'enabled': True, 'destinations': ['bbbbbbbb']}])
        with patch.object(restoretest.backupsets, 'tools', return_value={'restic': True, 'rclone': True}), \
                patch.object(restoretest, 'test_task', return_value={'task': 'Tudo', 'ok': False, 'problems': ['falhou'], 'databases': []}), \
                patch.object(restoretest, '_warn') as warn:
            with self.assertRaises(RuntimeError):
                restoretest.run(lambda *_: None)
        warn.assert_called_once()
        self.assertFalse(restoretest.last()['ok'])
        with patch.object(restoretest.backupsets, 'tools', return_value={'restic': True, 'rclone': True}), \
                patch.object(restoretest, 'test_task', return_value={'task': 'Tudo', 'ok': True, 'problems': [], 'databases': [{}], 'files': 3, 'bytes': 9}):
            restoretest.run(lambda *_: None)
        s = restoretest.summary()
        self.assertEqual((s['ok'], s['days'], s['stale']), (True, 0, False))
        self.assertEqual(len(restoretest.history()), 2)

    def test_schedule(self):
        store.set_setting('restoretest:config', {'enabled': True, 'every': 'monthly', 'day': 1, 'at': '05:00', 'armed': 0})
        self.assertTrue(restoretest.due())
        store.set_setting('restoretest:last', {'time': time.time(), 'ok': True})
        self.assertFalse(restoretest.due())
        store.set_setting('restoretest:config', {'enabled': False})
        self.assertFalse(restoretest.due())
        old = time.time() - 60 * 86400
        store.set_setting('restoretest:last', {'time': old, 'ok': True})
        self.assertTrue(restoretest.summary()['stale'])

    def test_routes(self):
        c, h = client()
        r = c.post('/api/backup/restore-test', json={'enabled': True, 'every': 'weekly', 'weekday': 2, 'at': '04:15'}, headers=h)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()['config']['every'], r.json()['summary']['enabled']), ('weekly', True))
        self.assertEqual(c.post('/api/backup/restore-test', json={'every': 'daily'}, headers=h).status_code, 422)


# ================================================================ assistente
class ReadinessTests(unittest.TestCase):
    def setUp(self):
        store.init()
        store.set_setting('ready:state', None)
        readiness.invalidate()

    tearDown = setUp

    def test_score_counts_only_what_applies(self):
        steps = [{'id': 'firewall', 'status': 'ok', 'skipped': False}, {'id': 'b', 'status': 'todo', 'skipped': False},
                 {'id': 'c', 'status': 'todo', 'skipped': True}, {'id': 'd', 'status': 'na', 'skipped': False}, {'id': 'e', 'status': 'manual', 'skipped': False}]
        self.assertEqual(readiness.score(steps), {'done': 1, 'total': 3, 'skipped': 1, 'na': 1,
                                                  'required': {'done': 1, 'total': 1}, 'recommended': {'done': 0, 'total': 2}})   # o que é mesmo preciso conta à parte
        self.assertEqual(readiness.first_open(steps), 'b')
        self.assertEqual(readiness.first_open(steps, 'e'), 'e')                # retoma onde ficaste
        self.assertEqual(readiness.first_open(steps, 'firewall'), 'b')                # um passo feito não prende

    def test_wizard_lists_every_step_and_survives_failing_checks(self):
        c, _ = client()
        with patch.object(readiness, 'check_dns', side_effect=RuntimeError('rebentou')):
            r = c.get('/api/ready')
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertEqual([s['id'] for s in data['steps']], [s[0] for s in readiness.STEPS])
        dns = next(s for s in data['steps'] if s['id'] == 'dns')
        self.assertEqual(dns['status'], 'unknown')
        self.assertIn('rebentou', dns['detail'])
        self.assertTrue(all(s['risk'] for s in data['steps']))
        summary = c.get('/api/ready/summary').json()
        self.assertEqual((summary['done'], summary['total']), (data['score']['done'], data['score']['total']))

    def test_skip_and_power_confirmation_are_remembered(self):
        c, h = client()
        self.assertEqual(c.post('/api/ready/skip', json={'id': 'network'}, headers=h).status_code, 200)
        self.assertIn('network', readiness.state()['skipped'])
        self.assertEqual(c.post('/api/ready/skip', json={'id': 'nope'}, headers=h).status_code, 404)
        self.assertEqual(c.post('/api/ready/confirm', json={'id': 'ssh'}, headers=h).status_code, 400)
        self.assertEqual(readiness.check_power()['status'], 'manual')
        self.assertEqual(c.post('/api/ready/confirm', json={'id': 'power'}, headers=h).status_code, 200)
        self.assertEqual(readiness.check_power()['status'], 'ok')
        self.assertEqual(c.post('/api/ready/visit', json={'id': 'dns'}, headers=h).status_code, 200)
        self.assertEqual(readiness.state()['current'], 'dns')

    def test_power_help_knows_macs(self):
        with patch.object(readiness.system, 'LINUX', True), patch.object(readiness, 'vendor', return_value=('Apple Inc.', 'Macmini8,1')):
            self.assertIn('pmset -a autorestart 1', readiness.check_power()['help'])
        with patch.object(readiness.system, 'LINUX', True), patch.object(readiness, 'vendor', return_value=('Dell Inc.', 'OptiPlex')):
            self.assertIn('Restore on AC Power Loss', readiness.check_power()['help'])

    def test_alerts_need_a_successful_test(self):
        store.set_setting('alerts:config', {'enabled': True, 'telegram': {'enabled': True, 'chat_id': '1'}})
        store.set_setting('alerts:tested', None)
        self.assertEqual(readiness.check_alerts()['status'], 'todo')
        c, h = client()
        with patch.object(alerts, 'send_telegram'):
            self.assertEqual(c.post('/api/alerts/test', json={'channel': 'telegram'}, headers=h).status_code, 200)
        self.assertEqual(readiness.check_alerts()['status'], 'ok')
        store.set_setting('alerts:config', None)
        store.set_setting('alerts:tested', None)

    def test_backup_key_step(self):
        store.set_setting('backup:key', None)
        store.set_setting('backup:key_saved', None)
        self.assertEqual(readiness.check_backup_key()['action']['href'], '#settings/backups')
        store.set_setting('backup:key', 'a-b-c-d-e')
        self.assertEqual(readiness.check_backup_key()['action'], {'kind': 'action', 'name': 'backup-key', 'label': 'Mostrar a chave'})
        store.set_setting('backup:key_saved', True)
        self.assertEqual(readiness.check_backup_key()['status'], 'ok')
        store.set_setting('backup:key', None)
        store.set_setting('backup:key_saved', None)

    def test_wifi_detection(self):
        folder = Path(tempfile.mkdtemp())
        try:
            (folder / 'wlp2s0' / 'wireless').mkdir(parents=True)
            (folder / 'enp1s0' / 'device').mkdir(parents=True)
            (folder / 'enp1s0' / 'carrier').write_text('1\n')
            real = readiness.Path
            with patch.object(readiness, 'Path', side_effect=lambda p: folder if p == '/sys/class/net' else real(p)):
                self.assertTrue(readiness.wireless('wlp2s0'))
                self.assertFalse(readiness.wireless('enp1s0'))
                self.assertEqual(readiness.wired_with_cable(), ['enp1s0'])
        finally:
            shutil.rmtree(folder, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
