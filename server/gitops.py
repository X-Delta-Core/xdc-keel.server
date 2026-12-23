# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:0674098c563fe10f - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""GitHub integration: stored credentials, repository verification, remote commits,
update detection for sites/APIs and the panel's own update channel.

Tokens never leave the server: they are stored in the settings table (DATA is 0700),
are never returned by the API and reach git only through GIT_CONFIG_* environment
variables, so they never appear in argv, remotes or logs."""
import base64
import io
import json
import os
import re
import secrets
import shutil
import tarfile
import threading
import time
from pathlib import Path

import httpx

from . import stack, store, system

GITHUB = 'https://api.github.com'
REPO_RE = re.compile(r'https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?')
BRANCH_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,100}')
PANEL_ROOT = Path(__file__).resolve().parents[1]
PANEL_REPOSITORY = 'https://github.com/X-Delta-Core/xdc-keel.server.git'
PANEL_DEFAULT = {'repository': PANEL_REPOSITORY, 'branch': 'main', 'credential': None,
                 'auto_check': True, 'auto_install': False, 'channel': 'branch', 'interval': 5, 'require_verified': False}
# Endereços antigos do repositório oficial. O GitHub reencaminha-os, mas o painel passa a usar o nome novo para não depender disso.
PANEL_RENAMED = {('x-delta-core', 'xdc-dash.server')}
# Só o código do painel é substituído numa atualização; dados, sites, domínios, bases de dados e definições vivem fora (XDC_DATA, /srv/xdc).
_TAR_FILTER = {'filter': 'data'} if hasattr(tarfile, 'data_filter') else {}  # Python 3.14 passa a exigir o filtro; versões antigas não o conhecem
PANEL_FILES = ['server', 'web', 'scripts', 'requirements.txt', 'README.md', 'LICENSE', 'NOTICE', 'CLA.md', 'CONTRIBUTING.md', 'CHANGELOG.md']
OBSOLETE_FILES = ['README.en.md', 'CONTRIBUTING.en.md', 'CHANGELOG.en.md']   # o inglês passou a ser o documento principal
_lock = threading.Lock()
ANONYMOUS_WINDOW = 300


class GitError(RuntimeError):
    pass


def parse(url):
    m = REPO_RE.fullmatch((url or '').strip())
    if not m:
        raise ValueError('Usa o URL HTTPS de um repositório GitHub (https://github.com/dono/repositório), sem credenciais.')
    return m[1], m[2]


# ---------------------------------------------------------------- credentials
def credentials():
    return store.setting('git:credentials', [])


def token_for(credential):
    if not credential:
        return None
    if not any(c['id'] == credential for c in credentials()):
        raise ValueError('Credencial GitHub não encontrada. Volta a ligar a conta em Definições → GitHub.')
    return store.setting('git:token:' + credential)


def _headers(token=None):
    h = {'Accept': 'application/vnd.github+json', 'User-Agent': 'xdc-control', 'X-GitHub-Api-Version': '2022-11-28'}
    if token:
        h['Authorization'] = 'Bearer ' + token
    return h


def gh(path, token=None, params=None, timeout=12, headers=None):
    try:
        r = httpx.get(GITHUB + path, headers={**_headers(token), **(headers or {})}, params=params, timeout=timeout, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise GitError('Sem ligação ao GitHub: ' + exc.__class__.__name__) from exc
    if r.status_code == 401:
        raise GitError('O token GitHub é inválido, foi revogado ou expirou.')
    if r.status_code == 403 and r.headers.get('x-ratelimit-remaining') == '0':
        reset = int(r.headers.get('x-ratelimit-reset', time.time() + 3600))
        raise GitError(f'Limite da API GitHub atingido. Liga uma conta GitHub para aumentar o limite (renova às {time.strftime("%H:%M", time.localtime(reset))}).')
    return r


def add_credential(label, token, purpose=None):
    token = (token or '').strip()
    if not re.fullmatch(r'(gh[pousr]_[A-Za-z0-9]{20,255}|github_pat_[A-Za-z0-9_]{40,255})', token):
        raise ValueError('Token GitHub inválido: usa um fine-grained token (github_pat_…) ou um token clássico (ghp_…).')
    r = gh('/user', token)
    if r.status_code != 200:
        raise ValueError('O GitHub recusou o token.')
    user = r.json()
    cid = secrets.token_hex(6)
    with _lock:
        rows = credentials()
        rows.append({'id': cid, 'label': (label or user.get('login') or 'GitHub')[:60], 'login': user.get('login'), 'avatar': user.get('avatar_url'),
                     'scopes': r.headers.get('x-oauth-scopes', ''), 'kind': 'fine-grained' if token.startswith('github_pat_') else 'classic',
                     'expires': r.headers.get('github-authentication-token-expiration'), 'created': time.time(), 'purpose': purpose})
        store.set_setting('git:token:' + cid, token)
        store.set_setting('git:credentials', rows)
    store.audit('git.credential.added', f"{user.get('login')} · {cid}")
    return next(c for c in credentials() if c['id'] == cid)


def credential_usage(cid):
    from . import adopt, apis
    used = [('site', s['id']) for s in store.sites() if s.get('credential') == cid]
    used += [('aplicação Docker', a['id']) for a in adopt.all_linked().values() if a.get('credential') == cid]
    used += [('api', a['id']) for a in apis.all_apis() if a.get('credential') == cid]
    if panel_config().get('credential') == cid:
        used.append(('panel', 'xdc-panel'))
    return used


def delete_credential(cid):
    used = credential_usage(cid)
    if used:
        raise ValueError('Credencial em uso por: ' + ', '.join(f'{k} {i}' for k, i in used))
    with _lock:
        store.set_setting('git:credentials', [c for c in credentials() if c['id'] != cid])
        store.execute('DELETE FROM settings WHERE key=?', ('git:token:' + cid,))
    store.audit('git.credential.removed', cid)


def git_env(token):
    """Authenticate git over HTTPS without putting the token in argv, the remote URL or .git/config."""
    if not token:
        return {}
    basic = base64.b64encode(f'x-access-token:{token}'.encode()).decode()
    return {'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.https://github.com/.extraheader', 'GIT_CONFIG_VALUE_0': 'AUTHORIZATION: basic ' + basic}


# ---------------------------------------------------------------- repositories
def _commit(c):
    commit = c.get('commit', {})
    return {'sha': c.get('sha'), 'message': (commit.get('message') or '').split('\n')[0][:200],
            'author': (commit.get('author') or {}).get('name') or (c.get('author') or {}).get('login'),
            'date': (commit.get('author') or {}).get('date'), 'url': c.get('html_url'),
            'verified': bool((commit.get('verification') or {}).get('verified'))}


def head(repository, branch, token=None, etag=None):
    """Último commit da branch. Com `etag`, o GitHub responde 304 (que não conta para o limite da API) se nada mudou."""
    owner, repo = parse(repository)
    try:
        r = gh(f'/repos/{owner}/{repo}/commits/{branch}', token, headers={'If-None-Match': etag} if etag else None)
    except GitError as exc:
        if 'Limite da API' not in str(exc):
            raise
        # Limite da API esgotado (60/h sem conta, partilhado por todo o IP): o git não conta para esse limite.
        found = ls_remote_head(owner, repo, branch, token)
        if not found:
            raise
        return found
    if r.status_code == 304:
        return {'not_modified': True}
    if r.status_code == 404 or r.status_code == 422:
        raise GitError(f'Branch "{branch}" não encontrada ou repositório sem acesso.')
    if r.status_code != 200:
        raise GitError(f'GitHub respondeu {r.status_code}.')
    return {**_commit(r.json()), 'etag': r.headers.get('etag')}


def ls_remote_head(owner, repo, branch, token=None):
    """Último commit pela via do git (`git ls-remote`), sem a API do GitHub. Só dá o SHA; o resto fica vazio."""
    try:
        out = system.run(['git', 'ls-remote', f'https://github.com/{owner}/{repo}.git', f'refs/heads/{branch}'],
                         timeout=30, env={**git_env(token), 'GIT_TERMINAL_PROMPT': '0'})
    except Exception:
        return None
    sha = (out.split() or [''])[0]
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        return None
    return {'sha': sha, 'message': '', 'author': None, 'date': None, 'url': f'https://github.com/{owner}/{repo}/commit/{sha}',
            'verified': False, 'etag': None, 'via': 'git'}


def compare(repository, base, head_sha, token=None):
    owner, repo = parse(repository)
    try:
        r = gh(f'/repos/{owner}/{repo}/compare/{base}...{head_sha}', token)
    except GitError:
        return None   # sem API (limite ou rede): há versão nova na mesma, só sem a lista de alterações
    if r.status_code != 200:
        return None
    data = r.json()
    return {'ahead_by': data.get('ahead_by', 0), 'behind_by': data.get('behind_by', 0), 'status': data.get('status'),
            'files': len(data.get('files') or []), 'commits': [_commit(c) for c in (data.get('commits') or [])][-25:][::-1]}


def verify(repository, branch=None, credential=None):
    """Check that the repository is reachable with the given credential and describe it."""
    owner, repo = parse(repository)
    token = token_for(credential)
    r = gh(f'/repos/{owner}/{repo}', token)
    if r.status_code == 404:
        return {'ok': False, 'reason': 'needs_auth' if not token else 'not_found',
                'message': ('Repositório não encontrado ou privado. Liga uma conta GitHub com acesso a este repositório.' if not token
                            else 'A conta ligada não tem acesso a este repositório (ou o nome está errado).')}
    if r.status_code != 200:
        return {'ok': False, 'reason': 'error', 'message': f'GitHub respondeu {r.status_code}.'}
    info = r.json()
    branches = [b['name'] for b in gh(f'/repos/{owner}/{repo}/branches', token, {'per_page': 100}).json() or [] if isinstance(b, dict)]
    requested = branch
    branch = branch if branch and (branch in branches or not branches) else info.get('default_branch')
    commit = None
    if branch in branches or not branches:
        try:
            commit = head(repository, branch, token)
        except GitError:
            commit = None
    files = []
    try:
        tree = gh(f'/repos/{owner}/{repo}/contents/', token, {'ref': branch})
        files = [f['name'] for f in tree.json()] if tree.status_code == 200 and isinstance(tree.json(), list) else []
    except GitError:
        pass
    return {'ok': True, 'full_name': info.get('full_name'), 'private': info.get('private'), 'description': info.get('description'),
            'default_branch': info.get('default_branch'), 'branches': branches, 'branch': branch, 'branch_ok': branch in branches,
            'branch_fallback': bool(requested) and requested != branch, 'requested_branch': requested,
            'language': info.get('language'), 'pushed_at': info.get('pushed_at'), 'commit': commit, 'auth': bool(token),
            'archived': info.get('archived'), 'detected': detect_files(files),
            'candidates': _safe_candidates(files, owner, repo, branch, token)}


SITE_FOLDERS = ('public_html', 'htdocs', 'www', 'public', 'site', 'web')


def analyze_from(names, read, paths=None):
    """Analisa a raiz de um repositório e devolve os tipos de projeto possíveis, do mais provável para o menos provável.
    `names` são os nomes na raiz; `read(path)` devolve o texto de um ficheiro (ou None). Cada candidato traz tudo o que o
    assistente precisa: runtime, build, pasta pública, comando de arranque, confiança, motivo e avisos."""
    n = set(names)
    paths = list(paths or names)
    out = []

    def add(**c):
        out.append({'notes': [], 'build': 'none', 'public_dir': '.', 'start_command': '', 'compose_file': 'docker-compose.yml', 'framework': c.get('label'), **c})

    def load_json(path):
        try:
            data = json.loads(read(path) or '{}')
            return data if isinstance(data, dict) else {}
        except ValueError:
            return {}

    if 'package.json' in n:
        pkg = load_json('package.json')
        deps = {**(pkg.get('dependencies') or {}), **(pkg.get('devDependencies') or {})}
        scripts = pkg.get('scripts') or {}
        has = lambda *k: any(x in deps for x in k)
        build = 'npm' if 'build' in scripts else 'none'
        config = next((c for c in ('next.config.js', 'next.config.mjs', 'next.config.ts') if c in n), None)
        # «start» que corre o próprio Node (SSR, SEO, cabeçalhos…): servir só os ficheiros compilados perderia tudo isso
        if has('vite', 'react-scripts', '@angular/core') and re.match(r'\s*node\s', str(scripts.get('start') or '')):
            add(id='node-own', label='Frontend com servidor Node próprio', runtime='node', build=build, confidence=95, reason='O script «start» arranca um servidor Node',
                notes=['O build corre antes de arrancar e o servidor escuta em process.env.PORT (127.0.0.1).'])
        if has('next') and config and re.search(r'output\s*:\s*[\'"]export[\'"]', read(config) or ''):
            add(id='next-export', label='Next.js (exportação estática)', runtime='static', build='npm', public_dir='out', confidence=95, reason='«output: export» na configuração do Next')
        elif has('next'):
            add(id='nextjs', label='Next.js', runtime='node', build='npm', confidence=95, reason='«next» em package.json', notes=['Corre com npm start e escuta na porta PORT.'])
        elif has('nuxt', 'nuxt3'):
            add(id='nuxt', label='Nuxt', runtime='node', build='npm', confidence=92, reason='«nuxt» em package.json', notes=['Usa o preset node-server; corre com npm start.'])
        elif has('@sveltejs/kit'):
            add(id='sveltekit', label='SvelteKit', runtime='node', build='npm', confidence=88, reason='«@sveltejs/kit» em package.json', notes=['Requer @sveltejs/adapter-node.'])
        elif has('astro'):
            add(id='astro', label='Astro', runtime='static', build='npm', public_dir='dist', confidence=90, reason='«astro» em package.json')
        elif has('gatsby'):
            add(id='gatsby', label='Gatsby', runtime='static', build='npm', public_dir='public', confidence=90, reason='«gatsby» em package.json')
        elif has('@angular/core'):
            add(id='angular', label='Angular', runtime='static', build='npm', public_dir='dist', confidence=88, reason='«@angular/core» em package.json',
                notes=['Angular 17 ou superior publica em dist/<nome>/browser: ajusta a pasta pública se for o caso.'])
        elif has('react-scripts'):
            add(id='cra', label='React (Create React App)', runtime='static', build='npm', public_dir='build', confidence=92, reason='«react-scripts» em package.json')
        elif has('vite'):
            label = 'React (Vite)' if has('react') else 'Vue (Vite)' if has('vue') else 'Svelte (Vite)' if has('svelte') else 'Vite'
            add(id='vite', label=label, runtime='static', build='npm', public_dir=stack.vite_output(n, read) or 'dist', confidence=92, reason='«vite» em package.json',
                notes=['As rotas internas da aplicação funcionam: o servidor devolve o index.html.'] if stack.is_spa(deps) else [])
        elif has('express', 'fastify', 'koa', '@nestjs/core', 'hono', '@hapi/hapi', 'restify'):
            add(id='node-server', label='Node.js (servidor)', runtime='node', build=build, confidence=88, reason='Framework de servidor em package.json',
                notes=['O servidor deve escutar em process.env.PORT (127.0.0.1).'] + ([] if 'start' in scripts else ['Sem script «start»: o painel procura server.js, index.js, app.js ou o ficheiro «main».']))
        elif 'start' in scripts:
            add(id='node', label='Node.js', runtime='node', build=build, confidence=70, reason='Script «start» em package.json')
        else:
            add(id='static-build', label='Site estático (com build)', runtime='static', build=build, public_dir='dist', confidence=55, reason='package.json sem framework conhecido')
    if 'composer.json' in n:
        require = load_json('composer.json').get('require') or {}
        if 'laravel/framework' in require:
            add(id='laravel', label='Laravel', runtime='php', public_dir='public', confidence=96, reason='«laravel/framework» em composer.json', notes=['Define APP_KEY e as variáveis em Ambiente.', 'Corre composer install automaticamente.'])
        elif any(k.startswith('symfony/') for k in require) and 'symfony/framework-bundle' in require:
            add(id='symfony', label='Symfony', runtime='php', public_dir='public', confidence=92, reason='«symfony/framework-bundle» em composer.json')
        else:
            add(id='php-composer', label='PHP (Composer)', runtime='php', confidence=78, reason='composer.json')
    elif 'wp-content' in n or 'wp-config-sample.php' in n or 'wp-config.php' in n:
        add(id='wordpress', label='WordPress', runtime='php', confidence=92, reason='Pastas e ficheiros do WordPress', notes=['Precisa de uma base de dados MariaDB e do wp-config.php em Ambiente.'])
    elif 'index.php' in n:
        add(id='php', label='PHP', runtime='php', confidence=85, reason='index.php na raiz')
    py = ((read('requirements.txt') or '') + '\n' + (read('pyproject.toml') or '') + '\n' + (read('Pipfile') or '')).lower() if {'requirements.txt', 'pyproject.toml', 'Pipfile'} & n else ''
    if py or 'manage.py' in n:
        need = lambda pkg: [] if pkg in py else [f'«{pkg}» não está no requirements.txt: o painel instala-o na publicação.']
        if 'django' in py or 'manage.py' in n:
            command, found = stack.python_command('django', paths, read)
            add(id='django', label='Django', runtime='python', start_command=command, confidence=90, reason='manage.py / django nas dependências',
                notes=([] if found else ['Troca «config» pelo nome do teu projeto Django (a pasta com wsgi.py).']) + ['Define ALLOWED_HOSTS e DJANGO_SETTINGS_MODULE em Ambiente.'] + need('gunicorn'))
        elif 'fastapi' in py:
            add(id='fastapi', label='FastAPI', runtime='python', start_command=stack.python_command('fastapi', paths, read)[0], confidence=90, reason='«fastapi» nas dependências', notes=need('uvicorn'))
        elif 'flask' in py:
            add(id='flask', label='Flask', runtime='python', start_command=stack.python_command('flask', paths, read)[0], confidence=90, reason='«flask» nas dependências', notes=need('gunicorn'))
        else:
            add(id='python', label='Python', runtime='python', start_command='.venv/bin/gunicorn app:app --bind 127.0.0.1:$PORT', confidence=60, reason='Dependências Python', notes=['Confirma o comando de arranque.'])
    compose = next((c for c in ('docker-compose.yml', 'docker-compose.yaml', 'compose.yml', 'compose.yaml') if c in n), None)
    if compose:
        add(id='docker', label='Docker Compose', runtime='docker', compose_file=compose, confidence=90 if not out else 72, reason=f'{compose} na raiz',
            notes=['Publica a porta como 127.0.0.1:${PORT}:porta-do-container.', 'Privilégios elevados e o socket do Docker são recusados.'])
    elif 'Dockerfile' in n:
        inner = stack.docker_expose(read('Dockerfile'))
        add(id='dockerfile', label='Dockerfile', runtime='docker', compose_file=stack.GENERATED_COMPOSE, confidence=86 if not out else 60, reason='Dockerfile na raiz',
            notes=['O painel cria o Compose sozinho e publica o container só em 127.0.0.1.',
                   f'Porta do container: {inner} (EXPOSE).' if inner else 'O Dockerfile não tem EXPOSE: a aplicação tem de escutar na porta da variável PORT.'])
    if not {'package.json', 'composer.json', 'index.php', 'index.html'} & n:
        # site numa subpasta, ao lado de outras coisas (API, app móvel…): é o caso de quem vem da Hostinger com public_html/
        names_all = set(paths)
        for folder in SITE_FOLDERS:
            score = 98 if folder == 'public_html' else 80
            if f'{folder}/index.php' in names_all:
                notes = ['O .htaccess não é lido pelo Nginx: o painel traduz as regras de bloqueio (pastas internas, /admin…) para o Nginx.']
                if f'{folder}/composer.json' in names_all:
                    notes.append('Corre composer install na publicação.')
                add(id=f'php-{folder}', label=f'PHP (pasta {folder})', runtime='php', public_dir=folder, confidence=score,
                    reason=f'{folder}/index.php: o site está nesta pasta', notes=notes)
                break
            if f'{folder}/index.html' in names_all:
                add(id=f'static-{folder}', label=f'Site estático (pasta {folder})', runtime='static', public_dir=folder, confidence=score - 4,
                    reason=f'{folder}/index.html: o site está nesta pasta')
                break
    if 'index.html' in n:
        add(id='static', label='Site estático (HTML)', runtime='static', confidence=82 if not out else 40, reason='index.html na raiz')
    elif not out:
        folder = next((d for d in ('dist', 'build', 'public', 'docs', 'www', 'site') if d in n), None)
        if folder:
            add(id='static-folder', label=f'Site estático (pasta {folder})', runtime='static', public_dir=folder, confidence=45, reason=f'Pasta «{folder}» na raiz')
    if not out:
        other = next((name for file, name in (('go.mod', 'Go'), ('Cargo.toml', 'Rust'), ('pom.xml', 'Java'), ('build.gradle', 'Java'), ('build.gradle.kts', 'Java'), ('Gemfile', 'Ruby'), ('mix.exs', 'Elixir'), ('deno.json', 'Deno')) if file in n), None)
        add(id='static-unknown', label='Site estático', runtime='static', confidence=25, reason='Nada reconhecido; assumido como ficheiros estáticos',
            notes=[f'Isto parece um projeto {other}: acrescenta um Dockerfile ao repositório e o painel publica-o como container.'] if other else ['Confirma a pasta pública depois da primeira publicação.'])
    seen, ordered = set(), []
    for c in sorted(out, key=lambda c: -c['confidence']):
        if c['id'] not in seen:
            seen.add(c['id'])
            ordered.append(c)
    return ordered


def fetch_text(owner, repo, path, ref, token=None, limit=300_000):
    r = gh(f'/repos/{owner}/{repo}/contents/{path}', token, {'ref': ref})
    if r.status_code != 200:
        return None
    data = r.json()
    if not isinstance(data, dict) or data.get('encoding') != 'base64' or data.get('size', 0) > limit:
        return None
    try:
        return base64.b64decode(data.get('content', '')).decode('utf8', errors='replace')
    except ValueError:
        return None


def _safe_candidates(files, owner, repo, branch, token):
    cache = {}

    def read(path):
        if path not in cache:
            cache[path] = fetch_text(owner, repo, path, branch, token)
        return cache[path]
    try:
        tree = gh(f'/repos/{owner}/{repo}/git/trees/{branch}', token, {'recursive': '1'})
        paths = [t['path'] for t in tree.json().get('tree', []) if t.get('type') == 'blob'] if tree.status_code == 200 else []
    except (GitError, ValueError, KeyError, AttributeError):
        paths = []
    try:
        out = analyze_from(files, read, paths or None)
    except (GitError, ValueError, OSError):
        out = []
    try:
        full = stack.analyze(paths, read)
    except (GitError, ValueError, OSError, KeyError, AttributeError):
        full = None
    return merge_candidates(out, full)


def merge_candidates(out, full):
    """A aplicação completa (.NET, frontend + API) entra pela sua confiança, não sempre à frente: um site em public_html/
    ao lado de uma API é o site. Com ela, o «Site estático» por exclusão deixa de fazer sentido."""
    if not full:
        return out
    return sorted([full, *[c for c in out if c['id'] != 'static-unknown']], key=lambda c: -c['confidence'])


def detect_files(names):
    """Suggest runtime/build from the repository root listing."""
    n = set(names)
    if 'package.json' in n:
        framework = 'Next.js' if {'next.config.js', 'next.config.mjs', 'next.config.ts'} & n else 'Vite' if {'vite.config.js', 'vite.config.ts'} & n else 'Node.js'
        return {'runtime': 'static' if framework == 'Vite' else 'node', 'build': 'npm', 'framework': framework,
                'public_dir': 'dist' if framework == 'Vite' else '.'}
    if 'composer.json' in n or 'index.php' in n or 'artisan' in n:
        return {'runtime': 'php', 'build': 'none', 'framework': 'Laravel' if 'artisan' in n else 'PHP', 'public_dir': 'public' if 'artisan' in n else '.'}
    if {'requirements.txt', 'pyproject.toml'} & n:
        return {'runtime': 'python', 'build': 'none', 'framework': 'Python'}
    if 'index.html' in n:
        return {'runtime': 'static', 'build': 'none', 'framework': 'HTML', 'public_dir': '.'}
    if {'Dockerfile', 'docker-compose.yml', 'compose.yaml'} & n:
        return {'runtime': 'docker', 'framework': 'Docker'}
    return None


# ---------------------------------------------------------------- project update status
def status_key(kind, pid):
    return f'git:status:{kind}:{pid}'


def project_status(kind, cfg, force=False):
    key = status_key(kind, cfg['id'])
    cached = store.setting(key)
    token_ok = bool(cfg.get('credential'))
    # Com conta ligada (5000 pedidos/h) verifica a cada 90 s; sem conta (60/h) a cada 5 min. O ETag poupa quota.
    if cached and not force and time.time() - cached.get('checked', 0) < (90 if token_ok else 300) and cached.get('current') == cfg.get('commit'):
        return cached
    out = {'checked': time.time(), 'current': cfg.get('commit'), 'remote': None, 'behind': False, 'error': None, 'compare': None}
    try:
        token = token_for(cfg.get('credential'))
        remote = head(cfg['repository'], cfg.get('branch', 'main'), token, etag=(cached or {}).get('etag') if cached and cached.get('current') == cfg.get('commit') and not force else None)
        if remote.get('not_modified') and cached:
            out = {**cached, 'checked': time.time(), 'error': None}
            store.set_setting(key, out)
            return out
        out['etag'] = remote.pop('etag', None)
        out['remote'] = remote
        out['behind'] = bool(cfg.get('commit')) and out['remote']['sha'] != cfg.get('commit')
        if out['behind']:
            out['compare'] = compare(cfg['repository'], cfg['commit'], out['remote']['sha'], token)
    except (GitError, ValueError) as exc:
        out['error'] = str(exc)
    store.set_setting(key, out)
    return out


# ---------------------------------------------------------------- panel self-update
def official_repository(url):
    """O endereço oficial atual quando `url` é um nome antigo do repositório do painel; senão o próprio `url`."""
    try:
        owner, repo = parse(url)
    except ValueError:
        return url
    return PANEL_REPOSITORY if (owner.lower(), repo.lower()) in PANEL_RENAMED else url


def panel_config():
    saved = store.setting('panel:update', {}) or {}
    if saved.get('repository') and official_repository(saved['repository']) != saved['repository']:
        saved = {**saved, 'repository': PANEL_REPOSITORY}  # migração única: a instalação guardou o nome antigo do repositório
        store.set_setting('panel:update', saved)
    return {**PANEL_DEFAULT, **saved}


def panel_current():
    marker = PANEL_ROOT / '.xdc-commit'
    if marker.is_file():
        value = marker.read_text().strip()
        if re.fullmatch(r'[0-9a-f]{40}', value):
            return value
    if (PANEL_ROOT / '.git').exists() and shutil.which('git'):
        value = system.run(['git', '-C', str(PANEL_ROOT), 'rev-parse', 'HEAD'], check=False).strip()
        if re.fullmatch(r'[0-9a-f]{40}', value):
            return value
    return None


def panel_target(cfg, token, etag=None):
    if cfg.get('channel') != 'stable':
        return head(cfg['repository'], cfg['branch'], token, etag=etag)
    owner, repo = parse(cfg['repository'])
    response = gh(f'/repos/{owner}/{repo}/releases/latest', token)
    if response.status_code != 200:
        raise GitError(f'Não foi possível obter a versão estável (HTTP {response.status_code}).')
    release = response.json()
    tag = release.get('tag_name', '')
    if release.get('draft') or release.get('prerelease') or not re.fullmatch(r'v\d+\.\d+\.\d+', tag):
        raise GitError('A versão publicada não tem uma tag estável válida.')
    return {**head(cfg['repository'], tag, token), 'tag': tag}


def panel_status(force=False):
    cfg = panel_config()
    cached = store.setting('panel:status')
    current = panel_current()
    # Com uma conta ligada pergunta de 30 em 30 s: com o ETag o GitHub responde 304, que só não conta para o limite da API em pedidos
    # autenticados. Sem conta há 60 pedidos por hora para o IP inteiro (e os 304 contam), por isso pergunta de 5 em 5 minutos.
    quick = bool(cfg.get('credential')) and bool((cached or {}).get('etag'))
    window = (30 if quick else ANONYMOUS_WINDOW) if cfg.get('auto_check', True) else max(1, cfg['interval']) * 60
    fresh = cached and time.time() - cached.get('checked', 0) < window and cached.get('current') == current
    if fresh and not force:
        out = cached
    else:
        out = {'checked': time.time(), 'current': current, 'latest': None, 'available': False, 'compare': None, 'error': None}
        try:
            token = token_for(cfg.get('credential'))
            latest = panel_target(cfg, token, etag=(cached or {}).get('etag') if cached and cached.get('current') == current and not force else None)
            if latest.get('not_modified') and cached:
                cached['checked'] = time.time()
                cached['error'] = None
                store.set_setting('panel:status', cached)
                out = cached
                latest = out['latest']
            else:
                out['etag'] = latest.pop('etag', None)
            out['latest'] = latest
            out['available'] = out['latest']['sha'] != current
            if current and out['available']:
                out['compare'] = compare(cfg['repository'], current, out['latest']['sha'], token)
                if out['compare'] and out['compare']['ahead_by'] == 0:
                    out['available'] = False
        except (GitError, ValueError) as exc:
            out['error'] = str(exc)
        store.set_setting('panel:status', out)
    caps = system.capabilities()
    dismissed = store.setting('panel:dismissed')
    hidden = any(c['id'] == cfg.get('credential') and c.get('purpose') == 'panel' for c in credentials())
    shown = {k: cfg[k] for k in ['repository', 'branch', 'channel', 'credential', 'auto_check', 'auto_install', 'interval', 'require_verified']}
    if hidden:
        shown['credential'] = None
    return {**out, 'config': {**shown, 'credential_hidden': hidden},
            'dismissed': bool(out.get('latest')) and dismissed == out['latest']['sha'],
            'can_apply': bool(caps['privileged'] and caps['systemd']), 'root': str(PANEL_ROOT), 'backups': panel_backups()}


# Cópias do código do painel feitas antes de cada atualização: um só número para a atualização, a Manutenção, o instalador e a
# interface (antes eram 5 na atualização e 3 na Manutenção e no instalador).
PANEL_BACKUPS_KEEP = 3


def panel_backups():
    root = store.DATA / 'panel-backups'
    if not root.exists():
        return []
    return [{'name': p.name, 'size': p.stat().st_size, 'created': p.stat().st_mtime} for p in sorted(root.glob('*.tar.gz'), key=lambda p: p.stat().st_mtime, reverse=True)][:10]


def _safe_extract(data, target):
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as tar:
        members = []
        for m in tar.getmembers():
            p = Path(m.name)
            if p.is_absolute() or '..' in p.parts or m.issym() or m.islnk() or m.isdev():
                continue
            members.append(m)
        tar.extractall(target, members=members, **_TAR_FILTER)
    tops = [p for p in Path(target).iterdir() if p.is_dir()]
    if len(tops) != 1:
        raise GitError('Arquivo da atualização com estrutura inesperada.')
    return tops[0]


def _backup(label):
    root = store.DATA / 'panel-backups'
    root.mkdir(mode=0o700, exist_ok=True)
    path = root / f"{time.strftime('%Y%m%d-%H%M%S')}-{label[:12] or 'local'}.tar.gz"
    with tarfile.open(path, 'w:gz') as tar:
        for name in PANEL_FILES + ['.xdc-commit']:
            if (PANEL_ROOT / name).exists():
                tar.add(PANEL_ROOT / name, arcname=name)
    path.chmod(0o600)
    for old in sorted(root.glob('*.tar.gz'), key=lambda p: p.stat().st_mtime)[:-PANEL_BACKUPS_KEEP]:
        old.unlink(missing_ok=True)
    return path


def _install_tree(source, log):
    for name in OBSOLETE_FILES:
        (PANEL_ROOT / name).unlink(missing_ok=True)
    for name in PANEL_FILES:
        src = source / name
        if not src.exists():
            continue
        dst = PANEL_ROOT / name
        if src.is_dir():
            staging = PANEL_ROOT / f'.{name}.next'
            shutil.rmtree(staging, ignore_errors=True)
            shutil.copytree(src, staging)
            old = PANEL_ROOT / f'.{name}.old'
            shutil.rmtree(old, ignore_errors=True)
            if dst.exists():
                dst.rename(old)
            staging.rename(dst)
            shutil.rmtree(old, ignore_errors=True)
        else:
            shutil.copy2(src, dst)
        log(f'  ✓ {name}')


def _python():
    for candidate in [PANEL_ROOT / '.venv' / 'bin' / 'python', PANEL_ROOT / '.venv' / 'Scripts' / 'python.exe']:
        if candidate.exists():
            return str(candidate)
    return shutil.which('python3') or 'python3'


def _restart(log):
    if shutil.which('systemd-run'):
        # 1 s chega para o registo da operação ser gravado. O serviço de dados do ecrã do monitor também reinicia (para correr o código
        # novo) e a página do monitor, como a do painel, recarrega-se sozinha quando vê a versão nova.
        system.run(['systemd-run', '--on-active=1', '--unit', f'xdc-panel-restart-{int(time.time())}', '/bin/sh', '-c',
                    'systemctl try-restart xdc-screen-data; systemctl restart xdc-panel'], check=False)
        log('Reinício agendado para daqui a 1 s: o painel e o ecrã do monitor voltam a ligar sozinhos.')


def _announce(title, level, target=None, url=''):
    """Avisa os webhooks. O painel reinicia a seguir: o aviso fica na fila em disco e sai antes ou logo depois do arranque."""
    try:
        from . import notify
        version = re.search(r"^VERSION = '([^']+)'", (PANEL_ROOT / 'server' / 'app.py').read_text(encoding='utf-8'), re.M)
        fields = [('Versão', version[1] if version else '')]
        if target:
            fields += [('Commit', f"{target['sha'][:7]} · {(target.get('message') or '').splitlines()[0] if target.get('message') else ''}".rstrip(' ·'), url), ('Autor', target.get('author') or '')]
        notify.emit(notify.event('update.installed', title, 'O painel reinicia e volta sozinho em poucos segundos.', level, fields=fields, links=[('Ver alterações', url)] if url else []))
    except Exception:
        pass


def panel_apply(log, sha=None):
    system.require_linux()
    cfg = panel_config()
    token = token_for(cfg.get('credential'))
    target = panel_target(cfg, token)
    if sha and target['sha'] != sha:
        raise GitError('A proposta já não corresponde ao commit mais recente do canal; revê a atualização.')
    if cfg.get('require_verified') and not target.get('verified'):
        raise GitError('Atualização recusada: o commit não tem assinatura verificada pelo GitHub e a definição «Exigir commits assinados» está ativa.')
    owner, repo = parse(cfg['repository'])
    space = 128 * 1024 * 1024
    for location in (store.DATA, PANEL_ROOT):
        if shutil.disk_usage(location).free < space:
            raise GitError(f'Espaço insuficiente para preparar a atualização em {location}. São necessários pelo menos 128 MiB livres.')
    log(f"A descarregar {owner}/{repo}@{target['sha'][:12]}…")
    try:
        r = httpx.get(f"{GITHUB}/repos/{owner}/{repo}/tarball/{target['sha']}", headers=_headers(token), timeout=120, follow_redirects=True)
    except httpx.HTTPError as exc:
        raise GitError('Falha ao descarregar a atualização: ' + str(exc)) from exc
    if r.status_code != 200 or len(r.content) > 80 * 1024 * 1024:
        raise GitError(f'Falha ao descarregar a atualização (HTTP {r.status_code}).')
    staging = store.DATA / 'panel-staging'
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(mode=0o700)
    try:
        source = _safe_extract(r.content, staging)
        if not (source / 'server' / 'app.py').is_file() or not (source / 'web' / 'index.html').is_file():
            raise GitError('A versão descarregada não parece ser o XDC Control (faltam server/app.py ou web/index.html).')
        from . import provenance
        unsigned = provenance.problems(source)
        if unsigned:  # uma versão sem as assinaturas do autor nem chega a tocar nos ficheiros em uso
            raise GitError('Atualização recusada: a versão descarregada não tem as assinaturas do autor em ' + ', '.join(unsigned[:3]) + '. Mantém-se a versão atual.')
        old_req = (PANEL_ROOT / 'requirements.txt').read_text() if (PANEL_ROOT / 'requirements.txt').exists() else ''
        try:
            from . import snapshots
            log('Cópia dos dados do painel: ' + snapshots.create('antes-de-atualizar', log=lambda m: None))
        except Exception as exc:
            raise GitError(f'Atualização cancelada: não foi possível criar a cópia dos dados ({exc}).') from exc
        backup = _backup(panel_current() or 'local')
        log(f'Cópia de segurança: {backup.name}')
        try:
            _install_tree(source, log)
            if (PANEL_ROOT / 'requirements.txt').read_text() != old_req:
                log('Dependências alteradas: pip install -r requirements.txt…')
                log(system.run([_python(), '-m', 'pip', 'install', '-q', '-r', str(PANEL_ROOT / 'requirements.txt')], timeout=900))
            system.run([_python(), '-c', 'import server.app'], cwd=str(PANEL_ROOT), timeout=60)
            (PANEL_ROOT / '.xdc-commit').write_text(target['sha'])
        except Exception as exc:
            log('A nova versão falhou a verificação; a repor a cópia de segurança…')
            _restore(backup, log)
            raise GitError('Atualização revertida: ' + str(exc)[-800:]) from exc
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    store.set_setting('panel:status', None)
    store.audit('panel.updated', target['sha'][:12])
    _announce('Painel atualizado', 'success', target, f"https://github.com/{owner}/{repo}/commit/{target['sha']}")
    log(f"Atualizado para {target['sha'][:12]}.")
    _restart(log)


def _restore(path, log):
    staging = store.DATA / 'panel-restore'
    shutil.rmtree(staging, ignore_errors=True)
    (staging / 'x').mkdir(parents=True)
    with tarfile.open(path, 'r:gz') as tar:
        tar.extractall(staging / 'x', members=[m for m in tar.getmembers() if not Path(m.name).is_absolute() and '..' not in Path(m.name).parts and not m.issym()], **_TAR_FILTER)
    _install_tree(staging / 'x', log)
    if (staging / 'x' / '.xdc-commit').exists():
        shutil.copy2(staging / 'x' / '.xdc-commit', PANEL_ROOT / '.xdc-commit')
    shutil.rmtree(staging, ignore_errors=True)


def panel_rollback(name, log):
    system.require_linux()
    if name not in {b['name'] for b in panel_backups()}:
        raise ValueError('Cópia de segurança não encontrada.')
    _restore(store.DATA / 'panel-backups' / name, log)
    store.set_setting('panel:status', None)
    store.audit('panel.rollback', name)
    _announce('Painel: versão anterior reposta', 'warning')
    log('Versão anterior reposta.')
    _restart(log)


# ---------------------------------------------------------------- background watcher
def watch_once(enqueue):
    """Called every minute from the app: refresh due checks and trigger auto deploys."""
    cfg = panel_config()
    if cfg.get('auto_check') or cfg.get('auto_install'):
        try:
            status = panel_status()
            latest = status.get('latest') or {}
            sha = latest.get('sha')
            comparison = status.get('compare') or {}
            if (system.LINUX and cfg.get('auto_install') and status.get('available') and not status.get('error')
                    and comparison.get('status') == 'ahead' and sha
                    and (not cfg.get('require_verified') or latest.get('verified'))
                    and sha not in (store.setting('panel:auto-attempt'), store.setting('panel:dismissed'))):
                def apply_automatic(log, target=sha, source=cfg):
                    if panel_config() != source or store.setting('panel:dismissed') == target:
                        return
                    store.set_setting('panel:auto-attempt', target)
                    store.audit('panel.update.automatic', target[:12])
                    return panel_apply(log, target)

                enqueue('panel.update', apply_automatic, unique=True)
        except Exception:
            pass
    if store.query("SELECT id FROM jobs WHERE kind='panel.update' AND status IN ('queued','running') LIMIT 1"):
        return      # o painel vai reiniciar no fim da atualização: os projetos publicam-se a seguir, já com a versão nova
    from . import adopt, apis, deploy
    projects = [('site', s) for s in store.sites()] + [('api', a) for a in apis.all_apis() if a.get('source') == 'git']
    projects += [('adopted', r) for r in adopt.all_linked().values()]
    for kind, p in projects:
        if not p.get('repository') or not p.get('deployed_at'):
            continue
        st = project_status(kind, p)
        sha = (st.get('remote') or {}).get('sha')
        # `rejected_sha`: o commit de onde se voltou atrás; fica de fora até haver outro, senão a automação desfazia o «Voltar atrás»
        if not (st.get('behind') and p.get('auto_deploy') and sha) or sha in (p.get('auto_deployed_sha'), p.get('rejected_sha')):
            continue
        what = f"{kind}.{p['id']}.deploy"
        if store.query("SELECT id FROM jobs WHERE kind=? AND status IN ('queued','running') LIMIT 1", (what,)):
            continue        # já há uma publicação em curso, talvez de um commit anterior: volta-se a ver na próxima passagem
        write = {'site': store.save_site, 'adopted': adopt.save, 'api': apis.save}[kind]
        tried, p['auto_deployed_sha'] = p.get('auto_deployed_sha'), sha
        write(p)
        try:
            if kind == 'site':
                from . import deployhistory
                deployhistory.queue(enqueue, what, p['id'], 'auto', lambda log, i=p['id']: deploy.deploy(i, log), 'automático', unique=True)
            elif kind == 'adopted':
                enqueue(what, lambda log, i=p['id']: adopt.deploy(i, log), unique=True)
            else:
                enqueue(what, lambda log, i=p['id']: apis.deploy_api(i, log), unique=True)
        except Exception:       # a fila recusou (cheia): este commit continua por publicar
            p['auto_deployed_sha'] = tried
            write(p)
