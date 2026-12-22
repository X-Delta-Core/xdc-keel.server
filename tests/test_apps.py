"""Testes da criação de aplicações: deteção do stack, publicação (SPA, Dockerfile, Node sem «start») e portas na firewall."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    from test_panel import config, shared_session  # unittest discover -s tests
except ImportError:  # python -m unittest tests.test_apps
    from tests.test_panel import config, shared_session
from server import deploy, features, fwaccess, gitops, runtimes, stack, store, system


def package(deps, scripts=None, **extra):
    return json.dumps({'dependencies': deps, 'scripts': scripts or {'build': 'x'}, **extra})


class DetectionTests(unittest.TestCase):
    def detect(self, files):
        root = [p for p in files if '/' not in p] + sorted({p.split('/')[0] for p in files if '/' in p})
        return gitops.analyze_from(root, files.get, list(files))

    def test_react_with_router_is_static_and_keeps_internal_addresses(self):
        found = self.detect({'package.json': package({'react': '18', 'react-router-dom': '7', 'vite': '8'}), 'vite.config.js': "export default {build:{outDir:'saida'}}"})[0]
        self.assertEqual((found['runtime'], found['public_dir']), ('static', 'saida'))
        self.assertTrue(found['notes'])

    def test_next_export_is_a_static_site(self):
        found = self.detect({'package.json': package({'next': '15'}), 'next.config.mjs': "export default { output: 'export' }"})[0]
        self.assertEqual((found['runtime'], found['public_dir']), ('static', 'out'))

    def test_python_start_command_comes_from_the_code(self):
        found = self.detect({'requirements.txt': 'fastapi', 'app/main.py': 'from fastapi import FastAPI\napi = FastAPI()\n'})[0]
        self.assertIn('app.main:api', found['start_command'])
        found = self.detect({'requirements.txt': 'django', 'manage.py': '', 'loja/wsgi.py': ''})[0]
        self.assertIn('loja.wsgi:application', found['start_command'])

    def test_dockerfile_alone_is_publishable(self):
        found = self.detect({'Dockerfile': 'FROM nginx\nEXPOSE 80\n'})[0]
        self.assertEqual((found['runtime'], found['compose_file']), ('docker', stack.GENERATED_COMPOSE))
        self.assertGreater(found['confidence'], 80)

    def test_unsupported_language_says_what_to_do(self):
        self.assertIn('Go', self.detect({'go.mod': 'module x'})[0]['notes'][0])

    def test_project_inside_a_folder(self):
        files = {'README.md': '', 'web/package.json': package({'vite': '8'}), 'web/package-lock.json': '{}'}
        found = stack.analyze(list(files), files.get)
        self.assertEqual([(c['kind'], c['dir'], c['path']) for c in found['components']], [('static', 'web', '/')])
        stack.validate(found['components'], deploy.START_COMMAND)
        self.assertIsNone(stack.analyze(['README.md', 'docs/guia.md'], lambda p: ''))

    def test_frontend_with_python_backend(self):
        files = {'frontend/package.json': package({'vite': '8'}), 'backend/requirements.txt': 'fastapi', 'backend/main.py': 'app = FastAPI()\n'}
        found = stack.analyze(list(files), files.get)
        self.assertEqual([(c['kind'], c['path']) for c in found['components']], [('static', '/'), ('python', '/api')])
        self.assertIn('main:app', found['components'][1]['start_command'])
        stack.validate(found['components'], deploy.START_COMMAND)

    def test_aspnet_that_serves_the_react_site_is_the_site_not_an_api(self):
        csproj = ('<Project Sdk="Microsoft.NET.Sdk.Web"><PropertyGroup><SpaRoot>../..</SpaRoot></PropertyGroup>'
                  '<Exec Command="npm ci &amp;&amp; npm run build" /></Project>')
        files = {'package.json': package({'vite': '8'}), 'package-lock.json': '{}', 'server/src/Xdc.Web/Xdc.Web.csproj': csproj,
                 'server/src/Xdc.Web/Program.cs': ''}
        found = stack.analyze(list(files), files.get)
        self.assertEqual([(c['id'], c['kind'], c['path']) for c in found['components']], [('web', 'dotnet', '/')])
        self.assertNotIn('/api', ' '.join(c['path'] for c in found['components']))
        stack.validate(found['components'], deploy.START_COMMAND)
        # um ASP.NET que não publica o frontend continua a ser a API em /api
        files['server/src/Xdc.Web/Xdc.Web.csproj'] = '<Project Sdk="Microsoft.NET.Sdk.Web"></Project>'
        found = stack.analyze(list(files), files.get)
        self.assertEqual([(c['id'], c['path']) for c in found['components']], [('web', '/'), ('api', '/api')])

    def test_icu_package_picks_the_newest_debian_version(self):
        listing = 'libicu72 - International Components for Unicode\nlibicu76 - International Components for Unicode\n'
        with patch.object(system, 'run', lambda *a, **k: listing):
            self.assertEqual(runtimes.icu_package('apt-get'), 'libicu76')
        self.assertEqual(runtimes.icu_package('dnf'), 'libicu')


class PublishTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shared_session()   # o virtual host consulta os domínios com túnel

    def folder(self, files):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        for name, text in files.items():
            path = Path(temporary.name) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        return Path(temporary.name)

    def test_single_page_app_falls_back_to_index_and_finds_the_build_folder(self):
        release = self.folder({'package.json': package({'@angular/router': '19'}), 'dist/loja/browser/index.html': '<p>'})
        site = config(runtime='static', build='npm', public_dir='dist')
        deploy.adapt_static(site, release, lambda m: None)
        self.assertEqual(site['public_dir'], 'dist/loja/browser')
        self.assertIn('try_files $uri $uri/ /index.html;', deploy.nginx_text(site))
        self.assertIn('=404', deploy.nginx_text(config(runtime='static')))

    def test_a_build_folder_committed_to_git_is_never_published(self):
        release = self.folder({'package.json': package({'vite': '8'}), 'build/index.html': '<p>antigo'})
        (release / deploy.CHECKOUT_STAMP).write_text('x')          # o checkout acabou depois do build/ do repositório
        import os, time
        old = time.time() - 60
        os.utime(release / 'build' / 'index.html', (old, old))
        self.assertIsNone(deploy.find_build_output(release, 'dist'))
        (release / 'dist').mkdir()
        (release / 'dist' / 'index.html').write_text('<p>novo')
        self.assertEqual(deploy.find_build_output(release, 'dist'), 'dist')

    def test_api_stays_internal_and_the_site_serves_it_under_a_path(self):
        api = deploy.validate(config(id='xdc-api', runtime='node', port=4100, access='internal', domain='api.exemplo.pt'))
        self.assertEqual((api['domain'], api['ip_port']), ('', None))               # sem nome nem porta pública
        with self.assertRaises(ValueError):
            deploy.validate(config(runtime='static', access='internal'))            # estático não tem processo
        site = deploy.validate(config(id='xdc-main', runtime='node', port=4000, domain='exemplo.pt', routes=[{'path': '/api/', 'site': 'xdc-api'}]))
        self.assertEqual(site['routes'], [{'path': '/api', 'site': 'xdc-api'}])
        for bad in ([{'path': '/../x', 'site': 'xdc-api'}], [{'path': '/api', 'site': 'xdc-main'}], [{'path': '/api', 'site': 'X'}]):
            with self.assertRaises(ValueError):
                deploy.validate(config(id='xdc-main', runtime='node', port=4000, domain='exemplo.pt', routes=bad))
        with patch.object(deploy.store, 'site', lambda sid: {**api, 'deployed_at': 1} if sid == 'xdc-api' else None):
            text = deploy.nginx_text(site)
        self.assertIn('location ^~ /api/ {', text)
        self.assertIn('proxy_pass http://xdc_xdc_main_4100;', text)           # upstream com keepalive
        self.assertIn('server 127.0.0.1:4100 max_fails=0;', text)
        self.assertIn('proxy_set_header X-Forwarded-For $remote_addr;', text)    # um só salto: o IP não se falsifica
        self.assertLess(text.index('location ^~ /api/'), text.index('location / {'))
        with patch.object(deploy.store, 'site', lambda sid: None):
            self.assertIn('return 503;', deploy.nginx_text(site))                   # API apagada ou por publicar: 503, nunca o site
        called = []
        with patch.object(deploy, 'drop_vhost', lambda s: called.append(s['id'])), patch.object(deploy, 'ensure_nginx_base', lambda: called.append('base')):
            deploy.publish_nginx(api)
        self.assertEqual(called, ['xdc-api'])                                       # um projeto interno não ganha vhost

    def test_site_vhosts_hide_dotfiles_but_not_well_known_and_only_upgrade_when_asked(self):
        text = deploy.nginx_text(config(runtime='node', port=4000))
        self.assertIn('location ~ /\.(?!well-known/) { deny all; }', text)
        self.assertIn('Connection $xdc_connection_upgrade', text)
        self.assertNotIn('Connection "upgrade"', text)
        self.assertIn('server_tokens off;', text)
        static = deploy.nginx_text(config(runtime='static', build='npm'))
        self.assertIn('add_header X-Content-Type-Options nosniff always;', static)
        self.assertIn('location ^~ /assets/', static)
        self.assertIn('return 444;', deploy.DEFAULT_VHOST_TEXT)

    def test_html_pages_are_revalidated_after_a_deploy_only_where_nginx_serves_the_files(self):
        rule = 'location / { expires $xdc_html_expires; try_files $uri $uri/ '
        web = {'id': 'web', 'kind': 'static', 'path': '/', 'dir': 'web', 'build': True, 'output': 'dist'}
        maps = self.folder({'maps.conf': deploy.UPGRADE_MAP_TEXT}) / 'maps.conf'
        with patch.object(deploy, 'UPGRADE_MAP', maps):
            app = deploy.nginx_text(config(runtime='app', components=[web]))
            self.assertIn(rule + '/index.html; }', app)
            self.assertIn('add_header Cache-Control "public, immutable" always;', app)      # os ficheiros com hash continuam um ano
            self.assertIn(rule, deploy.nginx_text(config(runtime='static')))
            for runtime in ('node', 'php'):                                                 # quem responde é a aplicação: não se mexe
                self.assertNotIn('$xdc_html_expires', deploy.nginx_text(config(runtime=runtime, port=4000)))
            maps.write_text('# Managed by XDC Control: versão anterior, sem o mapa\n', encoding='utf-8')
            self.assertNotIn('$xdc_html_expires', deploy.nginx_text(config(runtime='static')))  # nunca uma variável que não existe
        with patch.object(deploy, 'UPGRADE_MAP', maps.parent / 'nao-existe.conf'):
            self.assertNotIn('$xdc_html_expires', deploy.nginx_text(config(runtime='static')))

    def test_compose_is_generated_for_a_dockerfile_and_publishes_only_locally(self):
        release = self.folder({'Dockerfile': 'FROM node\nEXPOSE 3000\nEXPOSE 8080\n'})
        site = config(runtime='docker', port=4100)
        deploy.generate_compose(site, release, release / 'sem.env', lambda m: None)
        self.assertEqual(site['compose_file'], stack.GENERATED_COMPOSE)
        text = (release / stack.GENERATED_COMPOSE).read_text(encoding='utf-8')
        self.assertIn('127.0.0.1:${PORT}:8080', text)
        deploy.validate(site)
        own = self.folder({'Dockerfile': 'FROM node\n', 'compose.yaml': 'services: {}'})
        site = config(runtime='docker', compose_file='compose.yaml')
        deploy.generate_compose(site, own, own / 'sem.env', lambda m: None)
        self.assertEqual(site['compose_file'], 'compose.yaml')

    def test_node_server_without_start_script_uses_its_entry_file(self):
        release = self.folder({'package.json': json.dumps({'main': 'src/api.js'}), 'src/api.js': ''})
        with patch.object(runtimes, 'node_bin_for', lambda spec: None), patch.object(stack.shutil, 'which', lambda n: '/usr/bin/' + n):
            self.assertEqual(stack.node_launch(release), ('/usr/bin/node src/api.js', None))
        self.assertIsNone(stack.node_entry(self.folder({'package.json': json.dumps({'main': '../../etc/x.js'})})))

    def test_node_version_asked_by_the_project(self):
        release = self.folder({'package.json': '{}', '.nvmrc': 'v24\n'})
        self.assertEqual(stack.node_spec(release), '24')
        installed = []
        with patch.object(runtimes, 'node_ready', lambda: True), patch.object(runtimes, 'installed_node_major', lambda: 22), \
                patch.object(runtimes, '_own_node', lambda m: None), \
                patch.object(runtimes, 'install_node', lambda log, major, link=True: installed.append((major, link)) or Path('/opt/node/x')):
            self.assertIsNone(runtimes.ensure_node(lambda m: None, '>=22.12.0'))
            self.assertTrue(runtimes.ensure_node(lambda m: None, '24').endswith('bin'))
        self.assertEqual(installed, [(24, False)])   # nunca troca o Node que os outros projetos usam

    def test_apt_progress_stays_out_of_the_log(self):
        self.assertTrue(system.PROGRESS_NOISE.match('(A ler a base de dados ... 45%'))
        self.assertFalse(system.PROGRESS_NOISE.match('(A ler a base de dados ... 63235 ficheiros instalados.)'))
        self.assertFalse(system.plausible_temperature(-127))


class SiteFirewallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        shared_session()   # prepara a base de dados temporária dos testes

    fw = {'engine': 'ufw', 'active': True, 'defaults': {'incoming': 'deny'}, 'rules': [{'to': '22/tcp', 'action': 'ALLOW', 'from': 'Anywhere'}]}

    def test_ports_a_project_needs_and_whether_they_are_blocked(self):
        site = {'id': 'loja', 'access': 'ip', 'ip_port': 8100}
        self.assertEqual(fwaccess.site_firewall(site, self.fw)['ports'], [{'port': '8100/tcp', 'blocked': True}])
        self.assertEqual(fwaccess.required_ports({'access': 'domain', 'domain': 'a.pt'}), ['80/tcp', '443/tcp'])
        self.assertFalse(fwaccess.port_blocked({**self.fw, 'active': False}, '8100/tcp'))

    def test_opening_sends_the_port_number_confirms_and_remembers_it(self):
        site = config(id='loja', access='ip', ip_port=8100, domain='')
        store.save_site(site)
        self.addCleanup(store.execute, 'DELETE FROM sites WHERE id=?', ('loja',))
        applied = []
        state = lambda: {**self.fw, 'rules': self.fw['rules'] + [{'to': r['port'], 'action': 'ALLOW', 'from': 'Anywhere'} for r in applied]}
        with patch.object(features, 'firewall', state), patch.object(features, 'fw_apply_rule', lambda rule, comment='': applied.append(rule) or ''):
            fwaccess.open_site_ports('loja', lambda m: None)
        self.assertEqual([r['port'] for r in applied], ['8100/tcp'])
        self.assertEqual(store.site('loja')['fw_opened'], ['8100/tcp'])
        with patch.object(features, 'firewall', lambda: self.fw), patch.object(features, 'fw_apply_rule', lambda rule, comment='': ''):
            with self.assertRaisesRegex(RuntimeError, '8100/tcp'):   # se continuar bloqueada, a operação falha em vez de dizer que abriu
                fwaccess.open_site_ports('loja', lambda m: None)

    def test_the_interface_never_sends_a_port_without_its_number(self):
        for path in (Path(__file__).resolve().parent.parent / 'web').glob('*.js'):
            self.assertNotIn('port: `/tcp`', path.read_text(encoding='utf-8'), path.name)


if __name__ == '__main__':
    unittest.main()
