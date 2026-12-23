# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:5dff05100303bc4b - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Aplicações completas: vários componentes no mesmo repositório (por exemplo React ou Node no frontend e ASP.NET no
backend), cada um construído, verificado e arrancado à sua maneira, atrás do mesmo endereço.

Um componente é `{id, kind, dir, path}` mais o que o seu tipo precisa:
- `static`: ficheiros servidos pelo Nginx (`build` corre `npm run build`; `output` é a pasta publicada);
- `node`: processo `npm start` na porta `port`;
- `dotnet`: `dotnet publish` do `project` (.csproj) e processo na porta `port`;
- `python`: ambiente virtual e `start_command`."""
import json
import re
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

from . import runtimes, system

KINDS = ('static', 'node', 'dotnet', 'python')
ID = re.compile(r'[a-z][a-z0-9]{0,11}')
PATH = re.compile(r'/|(?:/[A-Za-z0-9_-]{1,40}){1,3}')
RELATIVE = re.compile(r'[A-Za-z0-9_./ -]{1,160}')
HEALTH = re.compile(r'/[A-Za-z0-9_./-]{0,120}')


def _relative(value, label):
    value = (value or '.').strip().replace('\\', '/').rstrip('/') or '.'
    if not RELATIVE.fullmatch(value) or value.startswith(('/', '-')) or '..' in value.split('/'):
        raise ValueError(f'{label} inválida: usa um caminho relativo dentro do repositório.')
    return value


def validate(components, start_pattern):
    """Valida e normaliza a lista de componentes."""
    if not isinstance(components, list) or not 1 <= len(components) <= 4:
        raise ValueError('Uma aplicação completa tem entre 1 e 4 componentes.')
    out, ids, paths, ports = [], set(), set(), set()
    for raw in components:
        if not isinstance(raw, dict):
            raise ValueError('Componente inválido.')
        kind, cid = raw.get('kind'), str(raw.get('id') or '')
        if kind not in KINDS:
            raise ValueError('Tipo de componente não suportado (static, node, dotnet ou python).')
        if not ID.fullmatch(cid) or cid in ids:
            raise ValueError('Cada componente precisa de um nome curto e único (letras minúsculas e números).')
        path = str(raw.get('path') or '/').rstrip('/') or '/'
        if not PATH.fullmatch(path) or path in paths:
            raise ValueError('Cada componente precisa de um caminho único no endereço, por exemplo / ou /api.')
        item = {'id': cid, 'kind': kind, 'path': path, 'dir': _relative(raw.get('dir'), 'Pasta do componente')}
        if kind == 'static':
            if path != '/':
                raise ValueError('Os ficheiros estáticos são sempre servidos no endereço principal (/).')
            item['build'] = bool(raw.get('build', True))
            item['output'] = _relative(raw.get('output'), 'Pasta publicada')
        else:
            try:
                port = int(raw.get('port') or 0)
            except (TypeError, ValueError):
                port = 0
            if not 1024 <= port <= 65535 or port in ports:
                raise ValueError('Cada processo precisa de uma porta interna própria entre 1024 e 65535.')
            ports.add(port)
            health = str(raw.get('health') or '/')
            if not HEALTH.fullmatch(health):
                raise ValueError('Caminho de verificação inválido.')
            item.update(port=port, health=health, strip=bool(raw.get('strip', False)))
        if kind == 'node':
            item['build'] = bool(raw.get('build', True))
        if kind == 'dotnet':
            project = str(raw.get('project') or '').strip()
            if project:
                project = _relative(project, 'Projeto .NET')
                if not project.endswith('.csproj'):
                    raise ValueError('O projeto .NET é um ficheiro .csproj.')
            item['project'] = project
        if kind == 'python':
            command = str(raw.get('start_command') or '')
            if not start_pattern.fullmatch(command):
                raise ValueError('Indica o comando de arranque do componente Python (sem ; | & ou aspas).')
            item['start_command'] = command
        ids.add(cid)
        paths.add(path)
        out.append(item)
    if '/' not in paths:
        raise ValueError('Um dos componentes tem de responder no endereço principal (/).')
    return out


def ports(site):
    return [c['port'] for c in site.get('components') or [] if c.get('port')]


def processes(site):
    return [c for c in site.get('components') or [] if c['kind'] != 'static']


def unit_name(site, component):
    return f"xdc-site-{site['id']}-{component['id']}"


def folder(release: Path, relative: str):
    target = release / relative
    if not target.is_dir() or not target.resolve().is_relative_to(release.resolve()):
        raise RuntimeError(f'A pasta «{relative}» não existe no repositório.')
    return target


# ---------------------------------------------------------------- dependências Node
def package_json(directory: Path):
    try:
        data = json.loads((directory / 'package.json').read_text(encoding='utf-8-sig'))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def install_command(directory: Path, production=False):
    """Comando de instalação conforme o ficheiro de bloqueio presente (npm ci falha sem package-lock.json)."""
    if (directory / 'pnpm-lock.yaml').exists():
        return ['corepack', 'pnpm', 'install', '--frozen-lockfile', *(['--prod'] if production else [])]
    if (directory / 'yarn.lock').exists():
        return ['corepack', 'yarn', 'install', '--frozen-lockfile', *(['--production'] if production else [])]
    verb = 'ci' if (directory / 'package-lock.json').exists() or (directory / 'npm-shrinkwrap.json').exists() else 'install'
    return ['npm', verb, *(['--omit=dev'] if production else [])]


def node_spec(directory: Path, package=None):
    """Versão de Node pedida pelo projeto: «engines.node» do package.json ou o ficheiro .nvmrc."""
    package = package if package is not None else package_json(directory) or {}
    spec = (package.get('engines') or {}).get('node')
    if spec:
        return str(spec)
    try:
        found = re.fullmatch(r'v?(\d{1,2})(?:\.[\dx]+)*', (directory / '.nvmrc').read_text(encoding='utf-8-sig').strip())
    except (OSError, UnicodeError):
        return None
    return found[1] if found else None


ENTRY = re.compile(r'[A-Za-z0-9_.][A-Za-z0-9_./-]{0,120}\.[cm]?js')


def node_entry(directory: Path):
    """Ficheiro que arranca um servidor Node sem script «start» (Nuxt, SvelteKit, NestJS, server.js…), ou None."""
    package = package_json(directory) or {}
    deps = {**(package.get('dependencies') or {}), **(package.get('devDependencies') or {})}
    candidates = []
    if {'nuxt', 'nuxt3'} & set(deps):
        candidates.append('.output/server/index.mjs')
    if '@sveltejs/adapter-node' in deps:
        candidates.append('build/index.js')
    if '@nestjs/core' in deps:
        candidates += ['dist/main.js', 'dist/src/main.js']
    candidates += [str(package.get('main') or ''), 'server.js', 'server.mjs', 'dist/server.js', 'dist/index.js', 'app.js', 'index.js']
    for candidate in candidates:
        name = candidate.removeprefix('./')
        if ENTRY.fullmatch(name) and '..' not in name.split('/'):
            path = directory / name
            if path.is_file() and path.resolve().is_relative_to(directory.resolve()):
                return name
    return None


def node_launch(directory: Path):
    """(comando de arranque, PATH ou None) de um processo Node já publicado em `directory`."""
    package = package_json(directory) if directory.is_dir() else None
    folder = runtimes.node_bin_for(node_spec(directory, package)) if package is not None else None
    tool = lambda name: f'{folder}/{name}' if folder else shutil.which(name) or f'/usr/bin/{name}'
    path = f'{folder}:/usr/local/bin:/usr/bin:/bin' if folder else None
    if package is not None and 'start' not in (package.get('scripts') or {}):
        entry = node_entry(directory)
        if entry:
            return f"{tool('node')} {entry}", path
    return f"{tool('npm')} start", path


def install_python(directory: Path, user, log, run, start_command=''):
    """Ambiente virtual, dependências (requirements.txt ou pyproject.toml) e o servidor que o comando de arranque usa."""
    runtimes.ensure_python_venv(log)
    log('A criar o ambiente Python…')
    log(run(user, ['python3', '-m', 'venv', '.venv'], cwd=directory, timeout=300))
    if (directory / 'requirements.txt').exists():
        log('pip install -r requirements.txt…')
        log(run(user, ['.venv/bin/pip', 'install', '-q', '-r', 'requirements.txt'], cwd=directory, timeout=1800))
    elif (directory / 'pyproject.toml').exists():
        log('pip install . (pyproject.toml)…')
        log(run(user, ['.venv/bin/pip', 'install', '-q', '.'], cwd=directory, timeout=1800))
    for tool in ('gunicorn', 'uvicorn'):
        if f'.venv/bin/{tool}' in (start_command or '') and not (directory / '.venv' / 'bin' / tool).exists():
            log(f'O comando de arranque usa {tool}, que não está nas dependências: a instalar…')
            log(run(user, ['.venv/bin/pip', 'install', '-q', tool], cwd=directory, timeout=600))


def build_node(directory, user, log, run, build, needs_start):
    """`run(user, args, cwd, timeout, env)` é o executor como utilizador isolado."""
    package = package_json(directory)
    if package is None:
        raise RuntimeError(f'Falta um package.json válido em «{directory.name}».')
    scripts = package.get('scripts') or {}
    will_build = build and 'build' in scripts
    no_start = 'O package.json não tem o script «start» nem há um ficheiro de arranque (server.js, index.js, app.js…): o serviço não sabe como arrancar. Acrescenta o script e volta a publicar.'
    if needs_start and 'start' not in scripts and not will_build and not node_entry(directory):
        raise RuntimeError(no_start)
    folder = runtimes.ensure_node(log, node_spec(directory, package))
    prefix = ['env', f'PATH={folder}:/usr/local/bin:/usr/bin:/bin'] if folder else []
    command = install_command(directory, production=not will_build)
    log(' '.join(command) + '…')
    log(run(user, [*prefix, *command], cwd=directory, timeout=1800, env={'COREPACK_ENABLE_DOWNLOAD_PROMPT': '0'}))
    if will_build:
        log('npm run build…')
        log(run(user, [*prefix, 'npm', 'run', 'build'], cwd=directory, timeout=1800))
    if needs_start and 'start' not in scripts:
        entry = node_entry(directory)
        if not entry:
            raise RuntimeError(no_start)
        log(f'Sem script «start»: o serviço arranca com «node {entry}».')


# ---------------------------------------------------------------- construção
def find_project(directory: Path, chosen=''):
    if chosen:
        path = directory / chosen
        if not path.is_file():
            raise RuntimeError(f'Não encontrei o projeto .NET «{chosen}».')
        return path
    found = [p for p in sorted(directory.rglob('*.csproj')) if 'test' not in p.stem.lower()]
    web = [p for p in found if 'Microsoft.NET.Sdk.Web' in p.read_text(errors='replace')]
    if len(web) != 1 and len(found) != 1:
        raise RuntimeError('Há vários projetos .csproj (ou nenhum): indica qual publicar no componente .NET.')
    return (web or found)[0]


def build(site, release: Path, user, log, run):
    for component in site['components']:
        directory = folder(release, component['dir'])
        log(f"── Componente «{component['id']}» ({component['kind']}) em {component['dir']}")
        shared = release.parent.parent / 'shared' / '.env'
        if shared.exists() and not (directory / '.env').exists():
            (directory / '.env').symlink_to(shared)
        kind = component['kind']
        if kind == 'node':
            build_node(directory, user, log, run, component['build'], needs_start=True)
        elif kind == 'static':
            if component['build']:
                build_node(directory, user, log, run, True, needs_start=False)
            output = folder(directory, component['output'])
            if not (output / 'index.html').exists():
                raise RuntimeError(f"A pasta publicada «{component['output']}» não tem index.html: confirma a pasta de saída do build.")
        elif kind == 'dotnet':
            project = find_project(directory, component.get('project'))
            text = project.read_text(errors='replace')
            runtimes.ensure_dotnet(log, text)
            target = release / '.xdc' / component['id']
            prefix = []
            if SPA_HOST.search(text):
                # o .csproj corre «npm ci && npm run build»: o Node certo para o frontend tem de estar no PATH do dotnet
                spa = next((p for p in (project.parent, *project.parents) if (p / 'package.json').is_file() and release in (p, *p.parents)), release)
                found = runtimes.ensure_node(log, node_spec(spa))
                prefix = ['env', f'PATH={found + ":" if found else ""}/usr/local/bin:/usr/bin:/bin']
            log(f'dotnet publish {project.name} (Release)…')
            log(run(user, [*prefix, 'dotnet', 'publish', str(project), '-c', 'Release', '-o', str(target), '--nologo'], cwd=directory, timeout=1800,
                    env={'DOTNET_CLI_TELEMETRY_OPTOUT': '1', 'DOTNET_NOLOGO': '1'}))
            entry_assembly(target, project.stem)
        else:
            install_python(directory, user, log, run, component.get('start_command'))


ASSEMBLY = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,150}')


def entry_assembly(output: Path, preferred=''):
    """Nome da DLL que arranca a aplicação publicada: a que tem runtimeconfig.json."""
    names = sorted(p.name.removesuffix('.runtimeconfig.json') for p in output.glob('*.runtimeconfig.json'))
    # o nome vem de um ficheiro que o build escreveu e entra na linha ExecStart do serviço: uma quebra de linha acrescentava «User=root»
    strange = [n for n in names if not ASSEMBLY.fullmatch(n)]
    if strange:
        raise RuntimeError(f'Nome de aplicação .NET recusado: {strange[0][:80]!r}. Usa só letras, números, ponto, hífen e sublinhado.')
    if not names:
        raise RuntimeError('O dotnet publish não produziu uma aplicação executável (falta *.runtimeconfig.json). O projeto é uma biblioteca?')
    return (preferred if preferred in names else names[0]) + '.dll'


# ---------------------------------------------------------------- arranque
def unit_text(site, component, base: Path, user, home, quote):
    current = base / 'current'
    directory = current / component['dir']
    environment = [f"PORT={component['port']}", 'HOST=127.0.0.1', f'HOME={home}']
    if component['kind'] == 'dotnet':
        directory = current / '.xdc' / component['id']
        project = Path(component.get('project') or '').stem
        executable = f"{shutil.which('dotnet') or '/usr/bin/dotnet'} {directory}/{entry_assembly(directory, project)}"
        environment += [f"ASPNETCORE_URLS=http://127.0.0.1:{component['port']}", 'ASPNETCORE_ENVIRONMENT=Production', 'DOTNET_ROLL_FORWARD=Minor', 'DOTNET_CLI_TELEMETRY_OPTOUT=1',
                        # o Kestrel só escuta em 127.0.0.1, atrás do Nginx: sem isto Request.Scheme era http e o IP do visitante 127.0.0.1
                        'ASPNETCORE_FORWARDEDHEADERS_ENABLED=true']
    elif component['kind'] == 'node':
        environment.append('NODE_ENV=production')
        executable, path = node_launch(directory)
        if path:
            environment.append(f'PATH={path}')
    else:
        executable = '/bin/sh -c ' + quote('exec ' + component['start_command'])
    lines = '\n'.join(f'Environment="{x}"' for x in environment)
    from . import deploy
    return f'''[Unit]
Description=XDC site {site['id']} · {component['id']}
After=network.target
[Service]
Type=simple
User={user}
Group={user}
WorkingDirectory={directory}
EnvironmentFile=-{base}/shared/.env
{lines}
ExecStart={executable}
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths={base} {home}
CPUAccounting=true
MemoryAccounting=true
{deploy.limit_lines(site)}LimitNOFILE=65536
TasksMax=1024
[Install]
WantedBy=multi-user.target
'''


def wait_healthy(port, path='/', seconds=90, unit=None, log=None):
    """Está pronto quando responde por HTTP sem erro de servidor. Um 404 ou 401 numa API conta como arrancada."""
    deadline = time.monotonic() + seconds
    last = 'sem resposta'
    while time.monotonic() < deadline:
        time.sleep(1)
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}{path}', timeout=3) as response:
                last = f'HTTP {response.status}'
                return
        except urllib.error.HTTPError as exc:
            last = f'HTTP {exc.code}'
            if exc.code < 500:
                return
            # 503 com Retry-After é uma página de manutenção deliberada (o site depende de outro serviço que ainda não está
            # de pé): o processo escuta e responde, por isso a publicação não deve ser revertida por culpa de terceiros.
            if exc.code == 503 and exc.headers is not None and exc.headers.get('Retry-After'):
                return
        except Exception as exc:
            last = str(exc)
        if unit and system.run(['systemctl', 'is-failed', unit], check=False).strip() == 'failed':
            break
    journal = system.run(['journalctl', '-u', unit, '-n', '40', '--no-pager'], check=False) if unit else ''
    raise RuntimeError(f'A aplicação não ficou pronta em 127.0.0.1:{port}{path} ({last}). Confirma que escuta na porta indicada.'
                       + (f'\n\nÚltimas linhas do serviço {unit}:\n{journal}' if journal else ''))


# ---------------------------------------------------------------- Nginx
def _proxy(port, suffix=''):
    return f'''        proxy_pass http://127.0.0.1:{port}{suffix};
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $xdc_connection_upgrade;
        proxy_read_timeout 300s;
'''


def static_root(site, base: Path):
    """Pasta publicada pelo componente estático de uma aplicação completa (None se não houver).
    É o `root` do server: o Nginx só aceita um por bloco, por isso não se repete dentro das locations."""
    for c in site.get('components') or []:
        if c['kind'] == 'static':
            parts = [p for p in (c['dir'], c['output']) if p != '.']
            return '/'.join([f'{base.as_posix()}/current', *parts])
    return None


def locations(site, base: Path):
    """Blocos `location` de uma aplicação completa (o `root` vem de static_root)."""
    from . import deploy
    out = []
    for c in sorted(site['components'], key=lambda c: -len(c['path'])):
        if c['kind'] == 'static':
            out.append(f'location / {{ {deploy.html_expires()}try_files $uri $uri/ /index.html; }}')
        elif c['path'] == '/':
            out.append(f"location / {{\n{_proxy(c['port'])}    }}")
        else:
            suffix = '/' if c['strip'] else ''
            out.append(f"location = {c['path']} {{\n{_proxy(c['port'], suffix)}    }}\n    location ^~ {c['path']}/ {{\n{_proxy(c['port'], suffix)}    }}")
    return '\n    '.join(out)


# ---------------------------------------------------------------- análise do repositório
SPA_ROUTERS = {'react-router', 'react-router-dom', 'vue-router', '@angular/router', '@tanstack/react-router', '@tanstack/vue-router', 'wouter', 'svelte-spa-router', '@reach/router', '@solidjs/router'}
SERVER_DEPS = {'express', 'fastify', 'koa', '@nestjs/core', 'hono', '@hapi/hapi', 'restify'}
COMPOSE_FILES = ('docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml')
GENERATED_COMPOSE = '.xdc-compose.yml'


def is_spa(deps):
    """Aplicação de página única com rotas no navegador: os endereços internos têm de devolver o index.html."""
    return bool(SPA_ROUTERS & set(deps or {}))


def vite_output(names, read):
    """Pasta de saída definida em vite.config (`build.outDir`), se houver."""
    for name in ('vite.config.js', 'vite.config.ts', 'vite.config.mjs', 'vite.config.mts'):
        if name in names:
            found = re.search(r'outDir\s*:\s*[\'"](?:\./)?([A-Za-z0-9_-][A-Za-z0-9_./-]{0,80})[\'"]', read(name) or '')
            if found and '..' not in found[1].split('/'):
                return found[1].rstrip('/')
    return None


def python_entry(paths, read, constructor):
    """(módulo, variável) onde a aplicação é criada, por exemplo ('app.main', 'app') para `app = FastAPI()`."""
    preferred = ('main.py', 'app.py', 'server.py', 'api.py', 'wsgi.py', 'asgi.py', '__init__.py')
    found = [p for p in paths if p.rsplit('/', 1)[-1] in preferred and p.count('/') <= 2 and not re.search(r'(^|/)(tests?|\.venv|venv|node_modules)/', p)]
    for path in sorted(found, key=lambda p: (p.count('/'), preferred.index(p.rsplit('/', 1)[-1])))[:12]:
        match = re.search(rf'(?m)^([A-Za-z_]\w*)\s*(?::\s*[\w.]+\s*)?=\s*{constructor}\(', read(path) or '')
        module = path[:-3].removesuffix('/__init__').split('/')
        if match and all(part.isidentifier() for part in module):
            return '.'.join(module), match[1]
    return None


def django_module(paths):
    for path in sorted((p for p in paths if p.rsplit('/', 1)[-1] == 'wsgi.py' and 1 <= p.count('/') <= 2), key=lambda p: p.count('/')):
        parts = path[:-3].split('/')
        if all(part.isidentifier() for part in parts):
            return '.'.join(parts)
    return None


def python_command(framework, paths, read):
    """Comando de arranque deduzido do código; devolve (comando, encontrado_no_código)."""
    if framework == 'django':
        module = django_module(paths)
        return f".venv/bin/gunicorn {module or 'config.wsgi'}:application --bind 127.0.0.1:$PORT", bool(module)
    entry = python_entry(paths, read, 'FastAPI' if framework == 'fastapi' else 'Flask')
    module, variable = entry or ('main' if framework == 'fastapi' else 'app', 'app')
    if framework == 'fastapi':
        return f'.venv/bin/uvicorn {module}:{variable} --host 127.0.0.1 --port $PORT', bool(entry)
    return f'.venv/bin/gunicorn {module}:{variable} --bind 127.0.0.1:$PORT', bool(entry)


def docker_expose(text):
    """Porta em que o container escuta, lida do último EXPOSE do Dockerfile."""
    found = re.findall(r'(?im)^\s*EXPOSE\s+(\d{2,5})', text or '')
    return int(found[-1]) if found and 0 < int(found[-1]) <= 65535 else None


def compose_for_dockerfile(inner, env_file=None):
    """Compose mínimo para um repositório que só traz Dockerfile: publica o container apenas em 127.0.0.1."""
    environment = f'    env_file:\n      - "{env_file}"\n' if env_file else ''
    return (f'# Gerado pelo XDC Server a partir do Dockerfile\nservices:\n  app:\n    build: .\n    restart: unless-stopped\n'
            f'    ports:\n      - "127.0.0.1:${{PORT}}:{inner}"\n    environment:\n      PORT: "{inner}"\n{environment}')


SPA_HOST = re.compile(r'<SpaRoot>|npm(?:\.cmd)?\s+(?:ci|install|run\s+build)')


def analyze(paths, read):
    """Procura uma aplicação .NET, um par frontend + backend ou um projeto que viva numa subpasta.
    `paths`: todos os ficheiros; `read(path)`: texto. Devolve um candidato «app» ou None."""
    paths = [p for p in paths if not re.search(r'(^|/)(node_modules|bin|obj|dist|build|\.git|\.next|vendor|\.venv|venv)/', p) and p.count('/') <= 4]
    names = set(paths)
    folder_of = lambda p: p.rsplit('/', 1)[0] if '/' in p else '.'
    join = lambda directory, name: name if directory == '.' else f'{directory}/{name}'
    projects = [p for p in paths if p.endswith('.csproj') and 'test' not in p.rsplit('/', 1)[-1].lower()][:8]
    web_projects = [p for p in projects if 'Microsoft.NET.Sdk.Web' in (read(p) or '')]
    frontends, servers = [], []
    for path in [p for p in paths if p.rsplit('/', 1)[-1] == 'package.json' and p.count('/') <= 2][:8]:
        try:
            package = json.loads(read(path) or '{}')
            deps = {**(package.get('dependencies') or {}), **(package.get('devDependencies') or {})}
            scripts = package.get('scripts') or {}
        except (ValueError, AttributeError, TypeError):
            continue
        info = {'dir': folder_of(path), 'deps': deps, 'scripts': scripts, 'kind': 'node'}
        if {'next', 'nuxt'} & set(deps):
            frontends.append(info)
        elif SERVER_DEPS & set(deps):
            servers.append(info)
        elif {'vite', 'react-scripts', '@angular/core', 'astro'} & set(deps):
            frontends.append({**info, 'kind': 'static', 'output': 'build' if 'react-scripts' in deps else 'dist'})
    for path in [p for p in paths if p.rsplit('/', 1)[-1] in ('requirements.txt', 'pyproject.toml') and 1 <= p.count('/') <= 2][:6]:
        text, directory = (read(path) or '').lower(), folder_of(path)
        framework = next((f for f in ('django', 'fastapi', 'flask') if f in text), None)
        if framework and not any(s['dir'] == directory for s in servers):
            inside = [p[len(directory) + 1:] for p in paths if p.startswith(directory + '/')]
            command, found = python_command(framework, inside, lambda p, d=directory: read(join(d, p)))
            servers.append({'dir': directory, 'kind': 'python', 'framework': framework, 'command': command, 'found': found})
    root_project = any(p in names for p in ('package.json', 'composer.json', 'requirements.txt', 'pyproject.toml', 'Pipfile', 'manage.py', 'index.html', 'index.php', 'Dockerfile', *COMPOSE_FILES))
    nested = [x for x in [*frontends, *servers] if x['dir'] != '.']
    alone = not web_projects and not root_project and len(nested) == 1 and len(frontends) + len(servers) == 1
    if not web_projects and not (frontends and servers) and not alone:
        return None
    components, checks, notes = [], [], []
    check = lambda ok, text: checks.append({'ok': bool(ok), 'text': text})
    has_front = bool(frontends)

    def server_component(server, path):
        prefix = '' if server['dir'] == '.' else server['dir'] + '/'
        if server['kind'] == 'python':
            check(server['found'], f"{prefix}código: aplicação {server['framework']} encontrada")
            return {'id': 'api', 'kind': 'python', 'dir': server['dir'], 'path': path, 'port': 8010, 'start_command': server['command'], 'health': '/'}
        check('start' in server['scripts'], f'{prefix}package.json tem o script «start»')
        return {'id': 'api', 'kind': 'node', 'dir': server['dir'], 'path': path, 'port': 3001, 'build': 'build' in server['scripts'], 'health': '/'}

    # Projeto ASP.NET que compila e serve o próprio frontend (SpaRoot / «npm run build» no .csproj): é o servidor do site,
    # não uma API. Fica em «/» como componente «web»; o /api, se existir, vem de outro projeto pelos Caminhos.
    site_host = next((p for p in web_projects if SPA_HOST.search(read(p) or '')), None) if has_front else None
    if site_host:
        directory = folder_of(site_host)
        prefix = '' if directory == '.' else directory + '/'
        components.append({'id': 'web', 'kind': 'dotnet', 'dir': directory, 'project': site_host.rsplit('/', 1)[-1], 'path': '/', 'port': 5000, 'health': '/'})
        check(True, f'Projeto ASP.NET que serve o frontend: {site_host}')
        check(prefix + 'Program.cs' in names, f'{prefix}Program.cs (arranque)')
        check(any(lock in names for lock in ('package-lock.json', 'pnpm-lock.yaml', 'yarn.lock')) or len(frontends) > 0, 'frontend com ficheiro de bloqueio de dependências')
        notes.append('O ASP.NET compila o frontend no «dotnet publish» e serve o site em /. Não é uma API: se o site usa /api, liga-o à API noutro projeto em Caminhos.')
        label = 'Site servido por ASP.NET (frontend incluído)'
        return {'id': 'app', 'label': label, 'framework': 'Aplicação completa', 'runtime': 'app', 'build': 'none', 'public_dir': '.', 'start_command': '',
                'compose_file': 'docker-compose.yml', 'confidence': 97, 'reason': 'Projeto ASP.NET que publica o frontend', 'notes': notes, 'checks': checks,
                'components': components}
    if has_front:
        front = frontends[0]
        prefix = '' if front['dir'] == '.' else front['dir'] + '/'
        item = {'id': 'web', 'kind': front['kind'], 'dir': front['dir'], 'path': '/', 'build': 'build' in front['scripts']}
        if front['kind'] == 'static':
            inside = {p[len(prefix):] for p in paths if p.startswith(prefix)}
            item['output'] = vite_output(inside, lambda p, pre=prefix: read(pre + p)) or front['output']
        else:
            item['port'] = 3000
            check('start' in front['scripts'], f"{prefix}package.json tem o script «start»")
        components.append(item)
        check('build' in front['scripts'], f"{prefix}package.json tem o script «build»")
        check(any(prefix + lock in names for lock in ('package-lock.json', 'pnpm-lock.yaml', 'yarn.lock')), f'{prefix or "raiz: "}ficheiro de bloqueio de dependências')
    if web_projects:
        project = web_projects[0]
        directory = folder_of(project)
        prefix = '' if directory == '.' else directory + '/'
        components.append({'id': 'api', 'kind': 'dotnet', 'dir': directory, 'project': project.rsplit('/', 1)[-1], 'path': '/api' if has_front else '/', 'port': 5080, 'health': '/'})
        target = re.search(r'<TargetFrameworks?>\s*net(\d+\.\d+)', read(project) or '')
        check(True, f'Projeto ASP.NET: {project}' + (f' (.NET {target[1]})' if target else ''))
        check(prefix + 'Program.cs' in names, f'{prefix}Program.cs (arranque)')
        check(prefix + 'appsettings.json' in names, f'{prefix}appsettings.json')
        if len(web_projects) > 1:
            notes.append(f'Há {len(web_projects)} projetos web; escolhi {project}. Muda o componente se for outro.')
        notes.append('Define as ligações à base de dados em Ambiente, por exemplo ConnectionStrings__Default.')
    elif servers:
        components.append(server_component(servers[0], '/api' if has_front else '/'))
    if has_front and len(components) > 1:
        notes.append('O frontend responde em / e o backend em /api, no mesmo endereço.')
    if alone:
        notes.append(f'O projeto está na pasta «{nested[0]["dir"]}»: é publicado a partir dela.')
    examples = [p for p in paths if p.rsplit('/', 1)[-1] in ('.env.example', '.env.sample')]
    variables = []
    for path in examples[:3]:
        variables += re.findall(r'(?m)^\s*([A-Za-z_]\w*)\s*=', read(path) or '')
    if variables:
        notes.append('Variáveis esperadas: ' + ', '.join(dict.fromkeys(variables[:30])) + '.')
    stack_names = {'dotnet': 'ASP.NET', 'node': 'Node.js', 'static': 'Frontend', 'python': 'Python'}
    label = ('Projeto numa subpasta: ' if alone else 'Aplicação completa: ') + ' + '.join(stack_names[c['kind']] for c in components)
    return {'id': 'app', 'label': label, 'framework': 'Aplicação completa',
            'runtime': 'app', 'build': 'none', 'public_dir': '.', 'start_command': '', 'compose_file': 'docker-compose.yml', 'confidence': 97,
            'reason': 'Ficheiros de arranque encontrados no repositório', 'notes': notes, 'checks': checks, 'components': components}
