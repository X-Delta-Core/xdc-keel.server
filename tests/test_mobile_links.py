"""Cabo, Wi-Fi, pen 4G/5G e telemóvel: tipos de pen, APN e PIN em segredo, trocas de ponta a ponta com um servidor simulado."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from server import modem, netfailover as nf, store

MODEM = {'modem': {'3gpp': {'imei': '356938035643809', 'operator-name': 'MEO', 'registration-state': 'home'},
                   'generic': {'access-technologies': ['lte', '5gnr'], 'manufacturer': 'Quectel', 'model': 'RM520N', 'own-numbers': ['+351900000000'], 'ports': ['cdc-wdm0 (qmi)', 'wwan0 (net)'],
                               'primary-port': 'cdc-wdm0', 'signal-quality': {'recent': 'yes', 'value': '72'}, 'state': 'connected', 'state-failed-reason': '--', 'unlock-required': 'sim-pin2',
                               'unlock-retries': ['sim-pin (3)', 'sim-puk (10)'],
                               'supported-modes': ['allowed: 4g; preferred: none', 'allowed: 4g, 5g; preferred: 4g', 'allowed: 4g, 5g; preferred: 5g', 'allowed: 3g, 4g, 5g; preferred: 5g']}}}


def setUpModule():
    store.init()


def clear():
    for key in (nf.KEY, nf.PIN_KEY, nf.DATA_KEY, nf.HISTORY_KEY, modem.KEY):
        store.set_setting(key, None)
    thread = nf._runtime['thread']
    nf._runtime.clear()
    nf._runtime.update({'active': None, 'fails': {}, 'oks': {}, 'down_since': {}, 'last_probe': {}, 'health': {}, 'thread': thread})
    nf._live.update({'trail': {}, 'ms': {}, 'drill': None, 'offline_since': None, 'applied': 0, 'mode_for': None, 'chosen': False})


def link(name, kind, ip='192.168.1.10/24', managed=True, metric=100, role='auto', state='connected', **extra):
    return {'name': name, 'device': extra.pop('device', name), 'kind': kind, 'found': kind, 'label': nf.KIND_LABEL[kind], 'role': role, 'managed': managed, 'state': state, 'connection': '', 'ip': ip,
            'carrier': None, 'gateway': '192.168.1.1' if ip else '', 'metric': metric, 'has_default': bool(ip), 'signal': None, 'ssid': None, 'rx': 0, 'tx': 0, **extra}


class KindTests(unittest.TestCase):
    def test_usb_vendor_tells_pens_phones_and_adapters_apart(self):
        self.assertEqual(nf.kind_of('enx0c5b8f279a64', 'ethernet', 'cdc_ether', '12d1'), 'modem')      # Huawei HiLink
        self.assertEqual(nf.kind_of('enx1', 'ethernet', 'rndis_host', '04e8'), 'phone')                # telemóvel Android por USB
        self.assertEqual(nf.kind_of('enx2', 'ethernet', 'ipheth', '05ac'), 'phone')                    # iPhone
        self.assertEqual(nf.kind_of('enx3', 'ethernet', 'cdc_ncm', '0bda'), 'ethernet')                # placa de rede USB, não é uma pen
        self.assertEqual(nf.kind_of('A4:C3:F0:11:22:33', 'bt'), 'phone')

    def test_modem_shows_under_the_interface_that_has_the_address(self):
        devices = 'enp4s0:ethernet:unmanaged:\nwlp3s0:wifi:connected:casa\ncdc-wdm0:gsm:connected:Keel dados moveis\n'
        show = 'GENERAL.DEVICE:cdc-wdm0\nGENERAL.IP-IFACE:wwan0\n\nGENERAL.DEVICE:enp4s0\nGENERAL.IP-IFACE:enp4s0\n'
        addrs = '3: wlp3s0    inet 192.168.1.75/24 scope global\n9: wwan0    inet 10.12.0.4/30 scope global\n'

        def fake(args, timeout=15):
            return show if 'show' in args and 'device' in args else devices if 'device' in args and 'wifi' not in args else addrs if 'addr' in args else ''
        with patch.object(nf, 'supported', return_value=True), patch.object(nf.shutil, 'which', return_value='/usr/bin/x'), patch.object(nf, '_out', side_effect=fake):
            items = nf.interfaces({**nf.DEFAULTS})
        self.assertEqual([(i['name'], i['device'], i['kind']) for i in items], [('enp4s0', 'enp4s0', 'ethernet'), ('wlp3s0', 'wlp3s0', 'wifi'), ('wwan0', 'cdc-wdm0', 'modem')])
        self.assertFalse(items[0]['managed'])
        self.assertEqual(items[2]['ip'], '10.12.0.4/30')

    def test_person_can_rename_and_reclassify_a_link(self):
        cfg = {**nf.DEFAULTS, 'ifaces': nf._ifaces({'eth0': {'label': '  Fibra   da loja ', 'role': 'backup', 'kind': 'modem'}, 'x; rm': {'role': 'off'}, 'eth1': {'role': 'nada'}})}
        self.assertEqual(cfg['ifaces'], {'eth0': {'label': 'Fibra da loja', 'role': 'backup', 'kind': 'modem'}})


class RouteTests(unittest.TestCase):
    def run_metrics(self, action):
        calls = []
        with patch.object(nf, '_run', side_effect=lambda args, *a, **k: calls.append(' '.join(args)) or (0, '')):
            action()
        return calls

    def test_cable_outside_networkmanager_gets_its_own_marked_route(self):
        items = [link('enp4s0', 'ethernet', managed=False, metric=1002, state='unmanaged'), link('wwan0', 'modem', device='cdc-wdm0', metric=700)]
        calls = self.run_metrics(lambda: nf.apply_metrics(['enp4s0', 'wwan0'], 'enp4s0', items))
        self.assertIn('ip route replace default via 192.168.1.1 dev enp4s0 proto 197 metric 50', calls)
        self.assertIn('nmcli device modify cdc-wdm0 ipv4.route-metric 200 ipv6.route-metric 200', calls)      # o modem muda-se pela porta de controlo
        self.assertTrue(calls[0].endswith('dev enp4s0') and calls[1].startswith('ip route replace'))         # a principal primeiro

    def test_unplugged_cable_leaves_no_route_behind_and_turning_off_restores(self):
        gone = link('enp4s0', 'ethernet', ip='', managed=False, state='unmanaged')
        calls = self.run_metrics(lambda: nf.apply_metrics(['wlp3s0'], 'wlp3s0', [gone, link('wlp3s0', 'wifi')]))
        self.assertIn('ip route flush proto 197 dev enp4s0', calls)
        self.assertFalse([c for c in calls if 'replace' in c])
        calls = self.run_metrics(lambda: nf.restore_metrics([gone, link('wlp3s0', 'wifi')]))
        self.assertIn('nmcli device modify wlp3s0 ipv4.route-metric -1 ipv6.route-metric -1', calls)

    def test_lowest_metric_wins_and_drift_is_noticed(self):
        routes = nf.parse_routes('default via 192.168.1.1 dev eth0 metric 1002\ndefault via 192.168.1.1 dev eth0 proto 197 metric 50\n')
        self.assertEqual(routes['eth0']['metric'], 50)
        self.assertTrue(nf.drifted([link('eth0', 'ethernet', metric=1002), link('wl0', 'wifi', metric=200)], ['eth0', 'wl0'], 'eth0'))
        self.assertFalse(nf.drifted([link('eth0', 'ethernet', metric=50), link('wl0', 'wifi', metric=200)], ['eth0', 'wl0'], 'eth0'))


class ProbeTests(unittest.TestCase):
    def test_captive_portal_is_not_internet(self):
        answers = lambda code: lambda args, *a, **k: (1, '') if args[0] == 'ping' else (0, f'{code} 0.120')
        with patch.object(nf, '_run', side_effect=answers('302')):
            self.assertEqual(nf.probe('wlp3s0'), (False, None))
        with patch.object(nf, '_run', side_effect=answers('204')):
            self.assertEqual(nf.probe('wlp3s0'), (True, 120.0))

    def test_healthy_link_costs_one_ping(self):
        calls = []
        with patch.object(nf, '_run', side_effect=lambda args, *a, **k: calls.append(args) or (0, '64 bytes: icmp_seq=1 ttl=60 time=7.87 ms')):
            self.assertEqual(nf.probe('eth0'), (True, 7.9))
        self.assertEqual(len(calls), 1)

    def test_very_slow_link_counts_as_failure_only_when_asked(self):
        with patch.object(nf, 'probe', return_value=(True, 900.0)):
            self.assertTrue(nf._probe_many(['a'], {**nf.DEFAULTS})['a'])
            self.assertFalse(nf._probe_many(['a'], {**nf.DEFAULTS, 'max_ms': 500})['a'])


class FailoverStoryTests(unittest.TestCase):
    """O monitor inteiro, com as placas e a internet simuladas."""
    def setUp(self):
        clear()
        store.set_setting(nf.KEY, {'enabled': True, 'interval': 5, 'fails': 3, 'recover': 6})
        self.items = [link('eth0', 'ethernet'), link('wwan0', 'modem', ip='10.0.0.2/30')]
        self.dead, self.probed, self.alerts, self.now = set(), [], [], 1_800_000_000
        for target, name, value in ((nf, 'supported', lambda: True), (nf, 'interfaces', lambda cfg=None: nf.order_interfaces([dict(i) for i in self.items], cfg or nf.config())),
                                    (nf, 'probe', self.probe), (nf, '_run', lambda *a, **k: (0, '')), (nf, '_alert', lambda *a, **k: self.alerts.append(a))):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(clear)

    def probe(self, name, targets=None):
        self.probed.append(name)
        return (False, None) if name in self.dead else (True, 10.0)

    def run_for(self, ticks):
        events = []
        for _ in range(ticks):
            self.now += 5
            event = nf.tick(self.now)
            if event:
                events.append(event)
        return events

    def test_cable_dies_modem_takes_over_and_cable_returns(self):
        self.run_for(12)
        self.assertEqual(nf._runtime['active'], 'eth0')
        self.assertEqual(self.probed.count('wwan0'), 1)                     # reserva: um teste por minuto, não doze
        self.dead = {'eth0'}
        events = self.run_for(3)
        self.assertEqual([(e['from'], e['to']) for e in events], [('eth0', 'wwan0')])
        self.assertLessEqual(events[0]['outage'], 15)
        self.dead = set()
        self.assertEqual(self.run_for(5), [])                               # ainda não: tem de provar que está estável
        back = self.run_for(1)[0]
        self.assertEqual((back['to'], len(nf.history())), ('eth0', 2))
        self.assertEqual([a[3] for a in self.alerts], ['warning', 'success'])

    def test_unplugged_cable_switches_on_the_next_cycle(self):
        self.run_for(3)
        self.items = [i for i in self.items if i['name'] != 'eth0']
        self.assertEqual(self.run_for(1)[0]['to'], 'wwan0')

    def test_total_outage_is_recorded_when_internet_returns(self):
        self.run_for(3)
        self.dead = {'eth0', 'wwan0'}
        self.assertEqual(self.run_for(10), [])
        self.dead = set()
        event = self.run_for(1)[0]
        self.assertEqual((event['from'], event['to']), ('eth0', 'eth0'))
        self.assertGreaterEqual(event['outage'], 45)

    def test_manual_choice_holds_falls_back_and_expires(self):
        self.run_for(2)
        store.set_setting(nf.PIN_KEY, {'name': 'wwan0', 'until': self.now + 100})
        nf._runtime['active'] = 'wwan0'
        self.run_for(10)
        self.assertEqual(nf._runtime['active'], 'wwan0')
        self.dead = {'wwan0'}
        self.assertEqual(self.run_for(3)[0]['to'], 'eth0')                  # a escolha não deixa o servidor sem internet
        self.dead = set()
        self.run_for(20)
        self.assertEqual(nf._runtime['active'], 'eth0')

    def test_drill_switches_and_comes_back_without_touching_the_link(self):
        self.run_for(2)
        nf._live['drill'] = {'name': 'eth0', 'until': self.now + 60}
        events = self.run_for(25)
        self.assertEqual([(e['from'], e['to']) for e in events], [('eth0', 'wwan0'), ('wwan0', 'eth0')])
        self.assertIn('teste de falha', events[0]['reason'])

    def test_disabled_monitor_never_changes_routes(self):
        store.set_setting(nf.KEY, {'enabled': False})
        with patch.object(nf, 'apply_metrics') as apply:
            self.dead = {'eth0'}
            self.run_for(20)
        apply.assert_not_called()
        self.assertEqual(self.probed.count('wwan0'), 1)

    def test_data_limit_can_stop_mobile_use(self):
        store.set_setting(nf.KEY, {'enabled': True, 'limit_mb': 10, 'limit_action': 'stop'})
        self.run_for(1)
        self.items[1]['rx'] = 9 * 1048576
        self.run_for(1)
        self.items[1]['rx'] = 11 * 1048576
        self.run_for(1)
        self.assertEqual([a[0] for a in self.alerts], ['80% dos dados móveis usados', 'Limite de dados móveis atingido'])
        self.dead = {'eth0'}
        self.assertEqual(self.run_for(5), [])

    def test_tunnel_access_is_recognised_as_the_internet_link(self):
        items = [link('eth0', 'ethernet', metric=50), link('wwan0', 'modem', ip='10.0.0.2/30', metric=200)]
        self.assertEqual(nf.admin_interface('127.0.0.1', items), 'eth0')     # túnel SSH
        self.assertEqual(nf.admin_interface('100.64.0.9', items), 'eth0')    # Tailscale


class BillingTests(unittest.TestCase):
    def test_period_follows_the_operator_day(self):
        day = lambda text: time.mktime(time.strptime(text, '%Y-%m-%d'))
        self.assertEqual(nf.month_key(day('2026-12-23')), '2026-12')
        self.assertEqual(nf.month_key(day('2026-12-23'), 15), '2026-12-15')
        self.assertEqual(nf.month_key(day('2027-01-03'), 15), '2026-12-15')
        self.assertEqual(nf.month_key(day('2026-03-03'), 15), '2026-02-15')


class ModemTests(unittest.TestCase):
    def setUp(self):
        clear()
        self.addCleanup(clear)
        self.folder = Path(tempfile.mkdtemp())
        self.file = self.folder / 'keel-modem.nmconnection'

    def test_reads_modem_without_exposing_personal_numbers(self):
        m = modem.parse_modem(MODEM, 0)
        self.assertEqual((m['operator'], m['tech'], m['signal'], m['net'], m['lock'], m['pin_retries']), ('MEO', '5G', 72, 'wwan0', '', 3))
        self.assertEqual(m['modes'], ['auto', '4g5g', '4g'])                 # «só 5G» não é aceite por este modem
        self.assertNotIn('356938035643809', json.dumps(modem.public(m)))
        self.assertNotIn('+351900000000', json.dumps(modem.public(m)))
        self.assertIsNone(modem.parse_modem({}))

    def test_mode_uses_only_what_the_modem_accepts(self):
        supported = modem.parse_modem(MODEM, 0)['supported']
        self.assertEqual(modem.mode_args('4g5g', supported), ['--set-allowed-modes=4g|5g', '--set-preferred-mode=5g'])
        self.assertEqual(modem.mode_args('4g', supported), ['--set-allowed-modes=4g'])
        self.assertEqual(modem.mode_args('5g', supported), [])
        self.assertEqual(modem.mode_args('auto', supported)[0], '--set-allowed-modes=3g|4g|5g')

    def save(self, cfg, password='', pin='', items=()):
        calls = []
        with patch.object(modem, 'PROFILE_FILE', self.file), patch.object(modem.shutil, 'which', return_value='x'), patch.object(modem, 'modems', return_value=list(items)), \
                patch.object(modem, '_run', side_effect=lambda args, *a: calls.append(' '.join(args)) or (0, '')):
            modem.save({**{'apn': 'internet.vodafone.pt', 'username': 'vodafone', 'roaming': False, 'mode': 'auto'}, **cfg}, password, pin)
        return calls

    def test_pin_and_password_never_reach_arguments_or_the_panel(self):
        calls = self.save({}, 'segredo\\x', '4321')
        text = self.file.read_text(encoding='utf-8')
        self.assertIn('pin=4321', text)
        self.assertIn('password=segredo\\\\x', text)
        self.assertIn('home-only=true', text)
        self.assertFalse([c for c in calls if '4321' in c or 'segredo' in c])
        self.assertNotIn('4321', json.dumps(modem.settings()))
        self.assertNotIn('segredo', json.dumps(modem.settings()))
        self.assertTrue(modem.settings()['has_pin'])

    def test_changing_one_field_keeps_saved_secrets_and_identity(self):
        self.save({}, 'segredo', '4321')
        before = modem.profile_secrets(self.file.read_text(encoding='utf-8'))
        self.save({'roaming': True})
        after = modem.profile_secrets(self.file.read_text(encoding='utf-8'))
        self.assertEqual(before, after)
        self.assertNotIn('home-only', self.file.read_text(encoding='utf-8'))
        self.save({'apn': 'internet', 'username': ''})                       # outra operadora: a palavra-passe antiga não a segue
        self.assertNotIn('password', modem.profile_secrets(self.file.read_text(encoding='utf-8')))

    def test_profile_rejects_injected_lines_and_bad_pin(self):
        for cfg, password, pin in (({'apn': 'net\n[ipv4]'}, '', ''), ({}, 'a\nb=1', ''), ({}, '', '12a4'), ({'apn': 'a b'}, '', '')):
            with self.assertRaises(modem.ModemError):
                self.save(cfg, password, pin)
        self.assertFalse(self.file.exists())

    def test_last_pin_attempt_is_never_spent(self):
        locked = {**modem.parse_modem(MODEM, 0), 'lock': 'sim-pin', 'pin_retries': 1}
        with self.assertRaisesRegex(modem.ModemError, 'uma tentativa'):
            self.save({}, '', '1111', [locked])
        with self.assertRaisesRegex(modem.ModemError, 'PUK'):
            self.save({}, '', '1111', [{**locked, 'lock': 'sim-puk'}])

    def test_checks_stop_at_the_first_problem(self):
        cfg, m = modem.settings(), modem.parse_modem(MODEM, 0)
        last = lambda *a: modem.checks(*a)[-1]
        self.assertEqual((last([], [], cfg, [], {}, True)['id'], len(modem.checks([], [], cfg, [], {}, True))), ('usb', 1))
        pen = {'vendor': '12d1', 'maker': 'Huawei', 'product': 'E3372', 'storage': True}
        self.assertIn('modo de disco', last([], [pen], cfg, [], {}, True)['detail'])
        self.assertEqual(last([{**m, 'lock': 'sim-pin'}], [], cfg, [], {}, True)['id'], 'sim')
        self.assertIn('roaming', last([{**m, 'roaming': True}], [], cfg, [], {}, True)['detail'])
        up = [link('wwan0', 'modem', ip='10.0.0.2/30')]
        self.assertTrue(all(c['ok'] for c in modem.checks([m], [], cfg, up, {'wwan0': True}, True)))
        self.assertEqual([c['id'] for c in modem.checks([], [pen], cfg, up, {'wwan0': True}, True)], ['usb', 'ip', 'internet'])      # pen do tipo router

    def test_usb_pen_in_disk_mode_is_recognised(self):
        def device(name, **files):
            (self.folder / name).mkdir()
            for key, value in files.items():
                (self.folder / name / key).write_text(value + '\n', encoding='utf-8')
        try:
            device('1-2', idVendor='12d1', product='HUAWEI Mobile', manufacturer='HUAWEI')
            device('1-2:1.0', bInterfaceClass='08')
        except OSError:                       # o Windows não aceita «:» em nomes de pastas
            self.skipTest('sistema de ficheiros sem «:»')
        device('1-3', idVendor='6557')
        self.assertEqual([(p['maker'], p['storage']) for p in modem.usb_pens(self.folder)], [('HUAWEI', True)])


class ApiTests(unittest.TestCase):
    def setUp(self):
        clear()
        self.addCleanup(clear)
        self.items = [link('eth0', 'ethernet', metric=50), link('wwan0', 'modem', ip='10.0.0.2/30', metric=200)]
        request = type('R', (), {'client': type('C', (), {'host': '127.0.0.1'})(), 'cookies': {}})()
        self.request = request
        for target, name, value in ((nf, 'supported', lambda: True), (nf, 'interfaces', lambda cfg=None: nf.order_interfaces([dict(i) for i in self.items], cfg or nf.config())),
                                    (nf, '_admin', lambda r: {'username': 'tester', 'id': 1}), (nf.accounts, 'confirm_identity', lambda *a: None), (nf, '_run', lambda *a, **k: (0, '')),
                                    (nf, 'probe', lambda name, targets=None: (True, 5.0))):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(nf.confirm_pending)

    def test_partial_save_keeps_everything_else(self):
        nf.set_config(nf.ConfigIn(limit_mb=500, limit_day=10), self.request)
        nf.set_config(nf.ConfigIn(notify=False), self.request)
        cfg = nf.config()
        self.assertEqual((cfg['limit_mb'], cfg['limit_day'], cfg['notify'], cfg['enabled']), (500, 10, False, False))
        self.assertIsNone(nf.pending_info())

    def test_changing_the_access_link_warns_first_and_can_be_undone(self):
        change = {'enabled': True, 'order': ['modem', 'ethernet', 'wifi', 'phone']}
        self.assertTrue(nf.set_config(nf.ConfigIn(**change), self.request)['needs_ack'])
        self.assertFalse(nf.config()['enabled'])                             # sem o «sim», nada muda
        nf.set_config(nf.ConfigIn(**change, ack=True), self.request)
        self.assertTrue(nf.config()['enabled'])
        nf._rollback(nf._pending['token'])
        self.assertFalse(nf.config()['enabled'])

    def test_use_needs_the_monitor_and_a_working_link(self):
        with self.assertRaises(HTTPException) as e:
            nf.use_link(nf.UseIn(name='wwan0'), self.request)
        self.assertEqual(e.exception.status_code, 409)
        store.set_setting(nf.KEY, {'enabled': True})
        with patch.object(nf, 'probe', lambda *a: (False, None)), self.assertRaises(HTTPException):
            nf.use_link(nf.UseIn(name='wwan0', ack=True), self.request)
        self.assertIsNone(nf.pinned())
        nf.use_link(nf.UseIn(name='wwan0', minutes=30, ack=True), self.request)
        self.assertEqual(nf.pinned()['name'], 'wwan0')
        self.assertEqual(nf._runtime['active'], 'wwan0')

    def test_drill_refuses_when_there_is_nowhere_to_go(self):
        store.set_setting(nf.KEY, {'enabled': True})
        nf._runtime['active'] = 'eth0'
        self.items = self.items[:1]
        with self.assertRaises(HTTPException) as e:
            nf.drill(nf.Auth(ack=True), self.request)
        self.assertIn('Não há outra ligação', e.exception.detail)
        self.assertIsNone(nf._live['drill'])

    def test_test_addresses_must_be_ips(self):
        with self.assertRaises(HTTPException):
            nf.set_config(nf.ConfigIn(targets=['1.1.1.1', '$(id)']), self.request)

    def test_state_never_includes_secrets(self):
        store.set_setting(modem.KEY, {'apn': 'internet', 'has_pin': True})
        with patch.object(modem, 'modems', return_value=[modem.parse_modem(MODEM, 0)]), patch.object(nf, 'saved_wifi', return_value=[]):
            state = nf.get_state(self.request)
        self.assertEqual(state['active'], 'eth0')
        self.assertTrue(state['modem']['checks'])
        self.assertNotIn('supported', state['modem']['modems'][0])


if __name__ == '__main__':
    unittest.main()
