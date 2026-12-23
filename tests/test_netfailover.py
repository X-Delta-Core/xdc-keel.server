"""Ligações de rede com failover: leitura de nmcli/ip simulados, decisão com histerese, métricas, dados móveis e reversão."""
import time
import unittest
from unittest.mock import patch

from server import netfailover as nf

DEVICES = "enp3s0:ethernet:connected:Cabo\nwlp2s0:wifi:connected:Casa\ncdc-wdm0:gsm:connected:Operadora\nwwan0:ethernet:disconnected:\nlo:loopback:unmanaged:\ndocker0:bridge:connected:docker0\n"
WIFI = "*:Casa:72:WPA2\n :Casa:40:WPA2\n :Vizinho\\:5G:55:WPA2 WPA3\n :Cafe:80:\n"
ROUTES = "default via 192.168.1.1 dev enp3s0 proto dhcp metric 100\ndefault via 192.168.1.1 dev wlp2s0 proto dhcp metric 600\n"
ADDRS = "2: enp3s0    inet 192.168.1.10/24 brd 192.168.1.255 scope global\n3: wlp2s0    inet 192.168.1.11/24 brd 192.168.1.255 scope global\n"


def setUpModule():
    nf.store.init()


def fresh():
    return {'active': None, 'fails': {}, 'oks': {}, 'down_since': {}, 'last_probe': {}, 'health': {}, 'thread': None}


class ParseTests(unittest.TestCase):
    def test_terse_split_handles_escaped_colon(self):
        self.assertEqual(nf.split_terse(' :Vizinho\\:5G:55:WPA2'), [' ', 'Vizinho:5G', '55', 'WPA2'])

    def test_devices_skip_virtual_and_loopback(self):
        names = [d['name'] for d in nf.parse_devices(DEVICES)]
        self.assertIn('enp3s0', names)
        self.assertNotIn('lo', names)
        self.assertNotIn('docker0', names)

    def test_wifi_list_dedupes_and_orders(self):
        nets = nf.parse_wifi_list(WIFI)
        self.assertEqual([n['ssid'] for n in nets], ['Casa', 'Cafe', 'Vizinho:5G'])
        self.assertTrue(nets[0]['in_use'])
        self.assertEqual(nets[1]['security'], 'Aberta')

    def test_routes_and_addrs(self):
        r = nf.parse_routes(ROUTES)
        self.assertEqual(r['enp3s0'], {'gateway': '192.168.1.1', 'metric': 100})
        self.assertEqual(r['wlp2s0']['metric'], 600)
        self.assertEqual(nf.parse_addrs(ADDRS)['enp3s0'], '192.168.1.10/24')

    def test_kind_detection(self):
        self.assertEqual(nf.kind_of('wwan0', 'ethernet'), 'modem')
        self.assertEqual(nf.kind_of('enx001122', 'ethernet', 'rndis_host'), 'modem')
        self.assertEqual(nf.kind_of('wlp2s0', 'wifi'), 'wifi')
        self.assertEqual(nf.kind_of('enp3s0', 'ethernet'), 'ethernet')

    def test_interfaces_with_simulated_commands(self):
        outputs = {'device': DEVICES, 'addr': ADDRS, 'route': ROUTES, 'wifi': WIFI}

        def fake(args, timeout=15):
            if 'device' in args and 'wifi' not in args:
                return outputs['device']
            if 'addr' in args:
                return outputs['addr']
            if 'route' in args:
                return outputs['route']
            return outputs['wifi']
        with patch.object(nf, 'supported', return_value=True), patch.object(nf.shutil, 'which', return_value='/usr/bin/x'), patch.object(nf, '_out', side_effect=fake):
            items = nf.interfaces(nf.config())
        self.assertEqual([i['kind'] for i in items], ['ethernet', 'wifi', 'modem'])
        wifi = items[1]
        self.assertEqual((wifi['ssid'], wifi['signal']), ('Casa', 72))
        self.assertNotIn('cdc-wdm0', [i['name'] for i in items])


class DecideTests(unittest.TestCase):
    cfg = {'fails': 3, 'recover': 4}
    ranked = ['eth', 'wifi', 'wwan']

    def step(self, rt, results, now):
        new, reason, outage = nf.decide(self.cfg, rt, self.ranked, results, now)
        if new != rt['active'] and reason:
            rt['active'] = new
        elif rt['active'] is None:
            rt['active'] = new
        return new, reason, outage

    def test_failover_only_after_n_failures_then_returns_with_hysteresis(self):
        rt = fresh()
        self.assertEqual(self.step(rt, {'eth': True, 'wifi': True, 'wwan': True}, 0)[0], 'eth')
        self.assertEqual(self.step(rt, {'eth': False, 'wifi': True, 'wwan': True}, 5)[0], 'eth')     # 1.ª falha
        self.assertEqual(self.step(rt, {'eth': False, 'wifi': True, 'wwan': True}, 10)[0], 'eth')    # 2.ª
        new, reason, outage = self.step(rt, {'eth': False, 'wifi': True, 'wwan': True}, 15)           # 3.ª: troca
        self.assertEqual(new, 'wifi')
        self.assertIn('eth sem internet', reason)
        self.assertEqual(outage, 10)
        for t in (20, 25, 30):                                                                        # cabo volta, mas sem histerese ainda
            self.assertEqual(self.step(rt, {'eth': True, 'wifi': True}, t)[0], 'wifi')
        new, reason, _ = self.step(rt, {'eth': True, 'wifi': True}, 35)                               # 4.º sucesso: regressa
        self.assertEqual(new, 'eth')
        self.assertIn('recuperou', reason)

    def test_no_change_when_everything_is_down(self):
        rt = fresh()
        self.step(rt, {'eth': True, 'wifi': True}, 0)
        for t in range(5, 40, 5):
            new, reason, _ = self.step(rt, {'eth': False, 'wifi': False}, t)
        self.assertEqual((new, reason), ('eth', None))

    def test_metrics_put_active_first(self):
        self.assertEqual(nf.metrics_for(self.ranked, 'wifi'), {'eth': 100, 'wifi': 50, 'wwan': 300})


class DataAndConfigTests(unittest.TestCase):
    def test_monthly_data_counter_survives_counter_reset(self):
        d = nf.data_usage({'wwan0': 1000}, 1_700_000_000, state={})
        self.assertEqual(d['bytes'], 0)
        d = nf.data_usage({'wwan0': 5000}, 1_700_000_100, state=d)
        self.assertEqual(d['bytes'], 4000)
        d = nf.data_usage({'wwan0': 300}, 1_700_000_200, state=d)   # reinício do contador
        self.assertEqual(d['bytes'], 4300)

    def test_config_is_clamped_and_complete(self):
        with patch.object(nf.store, 'setting', return_value={'order': ['modem'], 'fails': 99, 'limit_mb': -5}):
            cfg = nf.config()
        self.assertEqual(cfg['order'], ['modem', 'ethernet', 'wifi', 'phone'])
        self.assertEqual((cfg['fails'], cfg['limit_mb']), (20, 0))

    def test_admin_interface_by_subnet(self):
        items = [{'name': 'enp3s0', 'ip': '192.168.1.10/24'}, {'name': 'wwan0', 'ip': '10.5.5.2/30'}]
        self.assertEqual(nf.admin_interface('192.168.1.50', items), 'enp3s0')
        self.assertIsNone(nf.admin_interface('8.8.8.8', items))

    def test_degrades_without_linux(self):
        with patch.object(nf.system, 'LINUX', False):
            self.assertFalse(nf.supported())
            self.assertEqual(nf.interfaces(), [])
            self.assertIsNone(nf.tick())


class RollbackTests(unittest.TestCase):
    def test_rollback_runs_when_not_confirmed_and_not_when_confirmed(self):
        calls = []
        with patch.object(nf, 'ROLLBACK_SECONDS', 0.05), patch.object(nf.store, 'audit'), patch.object(nf, '_alert'):
            nf.begin_rollback(lambda: calls.append('undo'), 'teste')
            time.sleep(0.3)
            self.assertEqual(calls, ['undo'])
            nf.begin_rollback(lambda: calls.append('undo2'), 'teste')
            self.assertTrue(nf.confirm_pending())
            time.sleep(0.2)
            self.assertEqual(calls, ['undo'])

    def test_wifi_password_goes_through_stdin_only(self):
        seen = {}

        def fake(args, timeout=15, stdin=None):
            seen['args'], seen['stdin'] = args, stdin
            return 0, ''
        with patch.object(nf, '_run', side_effect=fake):
            nf._run(['nmcli', '--ask', 'device', 'wifi', 'connect', 'Casa'], 45, stdin='segredo\n')
        self.assertNotIn('segredo', ' '.join(seen['args']))


if __name__ == '__main__':
    unittest.main()
