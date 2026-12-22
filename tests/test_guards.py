"""Salvaguardas: impedem que voltem problemas já corrigidos (pico de temperatura falso nos Mac Intel, ecrã do monitor que não pára,
DNS de recurso repetido) e que o painel volte a trazer dados do autor embutidos no código."""
import collections
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from server import applesmc, hardware, localdns, mailqueue, store

ROOT = Path(__file__).resolve().parent.parent
Entry = collections.namedtuple('Entry', 'label current high critical')


class TemperaturePeakTests(unittest.TestCase):
    def fake(self):
        return {'applesmc': [Entry('TC0G', 99.0, None, None), Entry('TCPG', 103.0, None, None), Entry('TC0J', 120.0, None, None), Entry('TH0F', 110.0, None, None),
                             Entry('TC0c', 57.0, None, None), Entry('TC0P', 55.0, None, None), Entry('TA0P', 28.0, None, None)],
                'coretemp': [Entry('Package id 0', 58.0, 100.0, 100.0), Entry('Core 0', 53.0, 100.0, 100.0)]}

    def test_bogus_applesmc_keys_never_become_the_peak(self):
        with patch.object(hardware.psutil, 'sensors_temperatures', return_value=self.fake(), create=True):
            rows = hardware._psutil_sensors()
        labels = {r['label'] for r in rows}
        self.assertFalse(labels & applesmc.BOGUS, labels)
        self.assertNotIn('TC0c', labels)              # duplicada em minúsculas de TC0C
        self.assertEqual(max(r['current'] for r in rows), 58.0)

    def test_applesmc_has_a_readable_group(self):
        with patch.object(hardware.psutil, 'sensors_temperatures', return_value=self.fake(), create=True):
            groups = {r['group'] for r in hardware._psutil_sensors() if r['source'] == 'applesmc'}
        self.assertEqual(groups, {'Placa (SMC Apple)'})

    def test_other_chips_are_not_filtered(self):
        data = {'acpitz': [Entry('TC0G', 61.0, None, None)]}      # o mesmo nome noutro chip é uma leitura real
        with patch.object(hardware.psutil, 'sensors_temperatures', return_value=data, create=True):
            self.assertEqual([r['current'] for r in hardware._psutil_sensors()], [61.0])

    def test_screen_and_panel_share_one_whitelist(self):
        from server import screen
        self.assertIs(screen.APPLESMC_NAMES, applesmc.NAMES)
        self.assertFalse(set(applesmc.NAMES) & applesmc.BOGUS)


class LocalDnsFallbackTests(unittest.TestCase):
    def test_no_duplicates_and_public_last_resort(self):
        self.assertEqual(localdns.fallbacks(['192.168.1.1', '192.168.1.1']), ['192.168.1.1', localdns.FALLBACK])
        self.assertEqual(localdns.fallbacks(['192.168.1.1', '192.168.1.1', '9.9.9.9']), ['192.168.1.1', '9.9.9.9'])
        self.assertEqual(localdns.fallbacks(['127.0.0.1']), [localdns.FALLBACK])


class KioskShutdownTests(unittest.TestCase):
    """O `xdc-screen` tem de parar logo com SIGTERM (antes esperava o TimeoutStopSec inteiro e acabava em SIGKILL)."""

    def body(self):
        text = (ROOT / 'scripts' / 'xdc-screen').read_text(encoding='utf-8')
        start = text.index('kiosk_run() {')
        return text[start:text.index('\n}\n', start)]

    def text(self):
        return (ROOT / 'scripts' / 'xdc-screen').read_text(encoding='utf-8')

    def test_trap_is_one_plain_command(self):
        """O trap é só «trap kiosk_stop TERM INT». Com aspas dentro de aspas (como já aconteceu) o bash lia um pipeline, o serviço
        morria ao arrancar e o monitor ficava sem ecrã."""
        import shlex
        trap = next(l for l in self.body().splitlines() if l.strip().startswith('trap '))
        self.assertEqual(shlex.split(trap), ['trap', 'kiosk_stop', 'TERM', 'INT'])

    def test_stop_function_closes_browser_and_exits(self):
        text = self.text()
        start = text.index('kiosk_stop() {')
        body = text[start:text.index('\n}\n', start)]
        for needle in ('restart_browser', 'pkill', 'kill "$CAGE_PID"', 'wait "$CAGE_PID"', 'exit 0'):
            self.assertIn(needle, body)
        for line in body.splitlines():
            if 'pkill' in line or 'kill ' in line:
                self.assertEqual(line.count("'") % 2, 0, line)

    def test_watchdog_never_overwrites_the_cage_pid(self):
        body = self.body()
        self.assertNotRegex(body, r'for pid in')
        self.assertIn('CAGE_PID=$!', body)

    def test_bash_accepts_the_script(self):
        import shutil, subprocess
        bash = shutil.which('bash')
        if not bash:
            self.skipTest('sem bash neste sistema')
        done = subprocess.run([bash, '-n', str(ROOT / 'scripts' / 'xdc-screen')], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_no_foreground_sleep_after_the_cage_starts(self):
        lines = self.body().splitlines()
        after = lines[next(i for i, l in enumerate(lines) if l.strip().startswith('cage ')):]
        sleeps = [l for l in after if re.search(r'\bsleep \d+', l.split('#')[0])]
        self.assertTrue(sleeps)
        for line in sleeps:
            self.assertRegex(line.split('#')[0], r'\bsleep \d+ & wait \$!', f'sleep em primeiro plano (o trap só corre quando acaba): {line.strip()}')

    def test_script_has_unix_line_endings(self):
        self.assertNotIn(b'\r', (ROOT / 'scripts' / 'xdc-screen').read_bytes())


class VendorNeutralTests(unittest.TestCase):
    """O código não traz domínios, remetentes ou contas do autor de fábrica."""

    # Fica de fora, de propósito: o cabeçalho de autoria (licença), o canal de atualização, a OAuth App pública, a marca opcional e o legado.
    ALLOWED = {'server/gitops.py', 'server/provenance.py', 'server/githublink.py', 'server/vigil.py', 'server/panel.py', 'server/mailqueue.py',
               'server/accounts.py'}

    def test_no_author_domain_or_mailbox_outside_the_allowlist(self):
        pattern = re.compile(r'[\w.-]*xdeltacore\.com', re.I)
        found = []
        for folder in ('server', 'web', 'scripts'):
            for path in sorted((ROOT / folder).rglob('*')):
                rel = path.relative_to(ROOT).as_posix()
                if not path.is_file() or path.suffix not in {'.py', '.js', '.css', '.sh', '.html', '.service', '.example', '.ps1', ''} or rel in self.ALLOWED:
                    continue
                if rel.startswith('web/brand/') or rel in {'web/index.html', 'web/pages-system.js', 'web/staging.js'} or '/assets/' in rel:
                    continue    # rodapé e marca opcional (decisão do autor), não dados do utilizador
                for n, line in enumerate(path.read_text(encoding='utf-8', errors='replace').splitlines(), 1):
                    if pattern.search(line) and 'XDC-SIG' not in line:
                        found.append(f'{rel}:{n}: {line.strip()[:100]}')
        self.assertEqual(found, [])

    def test_no_factory_subtitle_and_legacy_one_is_dropped(self):
        from server import panel
        self.assertEqual((panel.BRAND['subtitle'], panel.PRESETS['keel']['subtitle']), ('', ''))
        for saved in ({'name': 'Keel', 'subtitle': 'X DELTA CORE', 'preset': 'keel'}, {'name': 'XDC Control', 'subtitle': 'x delta core'}):
            with patch.object(store, 'setting', side_effect=lambda k, d=None, s=saved: s if k == 'branding' else d):
                self.assertEqual(panel.branding()['subtitle'], '')
        with patch.object(store, 'setting', side_effect=lambda k, d=None: {'name': 'Meu', 'subtitle': 'OUTRO'} if k == 'branding' else d):
            self.assertEqual(panel.branding()['subtitle'], 'OUTRO')            # o subtítulo escolhido pelo utilizador fica

    def test_saved_legacy_brand_preset_still_resolves(self):
        """Quem tinha a marca antiga aplicada não perde o ícone, o logótipo nem as cores."""
        from server import panel
        root = ROOT / 'web' / 'brand'
        with patch.object(store, 'setting', side_effect=lambda k, d=None: {'name': 'X Delta Core', 'subtitle': '', 'preset': 'xdeltacore'} if k == 'branding' else d):
            b = panel.branding()
        self.assertEqual(b['preset'], 'xdeltacore')
        for url in (b['icon'], b['favicon'], b['touch'], *b['wordmark'].values(), *b['lockup'].values()):
            self.assertTrue((root / url.rsplit('/', 1)[-1]).is_file(), url)

    def test_signature_on_public_pages_and_panel(self):
        """«Engineering by X Delta Core» (decisão do autor): nas três páginas públicas, no login e no rodapé do painel."""
        from server import offline
        brand = {'name': 'Loja', 'logo': None, 'icon': None, 'favicon': None, 'accent': '#c9a45c', 'accent2': '#ddc293'}
        for mode in ('offline', 'soon', 'denied'):
            page = offline.page({'id': 'x', 'offline_message': ''}, preview=True, b=brand, mode=mode)
            self.assertEqual(page.count('<xdc-signature class="xdc-sign">'), 1, mode)
            self.assertIn("customElements.define('xdc-signature'", page)       # embutido: a página é um ficheiro único
            self.assertNotIn('__XDC_SIGNATURE_JS__', page)
        panel = (ROOT / 'web' / 'index.html').read_text(encoding='utf-8')
        self.assertEqual(panel.count('<xdc-signature class="xdc-sign">'), 2)
        self.assertIn('/assets/brand/xdc-signature.js', panel)

    def test_fresh_install_has_no_default_sender(self):
        self.assertEqual((mailqueue.DEFAULTS['default_from'], mailqueue.DEFAULTS['identities']), ('', []))

    def test_existing_mail_config_keeps_working_sender(self):
        """Quem já tinha o correio configurado (sem remetente guardado) continua a enviar com o remetente herdado."""
        with patch.object(store, 'setting', side_effect=lambda k, d=None: {'enabled': True, 'transport': 'relay'} if k == 'mail:config' else d):
            cfg = mailqueue.config()
        self.assertEqual(cfg['default_from'], mailqueue.LEGACY_SENDER['default_from'])
        self.assertEqual(cfg['identities'], mailqueue.LEGACY_SENDER['identities'])

    def test_explicit_sender_wins_over_legacy(self):
        saved = {'enabled': True, 'default_from': 'eu@meu.pt', 'identities': [{'address': 'eu@meu.pt', 'name': 'Eu'}]}
        with patch.object(store, 'setting', side_effect=lambda k, d=None: saved if k == 'mail:config' else d):
            self.assertEqual(mailqueue.config()['default_from'], 'eu@meu.pt')

    def test_empty_install_stays_empty(self):
        with patch.object(store, 'setting', side_effect=lambda k, d=None: {} if k == 'mail:config' else d):
            self.assertEqual(mailqueue.config()['default_from'], '')


if __name__ == '__main__':
    unittest.main()
