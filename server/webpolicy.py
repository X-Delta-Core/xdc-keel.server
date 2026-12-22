# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:cbea733f24ab3a16 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Política web de um site servido pelo Nginx: cabeçalhos de segurança, áreas privadas e 404 a sério, declarados pelo próprio site.

Um `keel.json` ao lado do `package.json` do site (nunca na pasta publicada) diz o que o Nginx deve fazer:

    {
      "csp": {"default-src": ["'self'"], "script-src": ["'self'", "https://www.googletagmanager.com"]},
      "nonce": true,
      "hsts": true,
      "app": {"file": "app.html", "paths": ["/entrar", "/painel"]},
      "notFound": "404.html"
    }

- `csp`: Content-Security-Policy. Com `nonce`, `script-src` leva um código novo em cada pedido: a Cloudflare lê-o do cabeçalho e
  põe-no no script que injeta, que de outra forma seria bloqueado.
- `hsts`: só quando o HTTPS é feito pela Cloudflare (nos outros casos é o certificado que o traz).
- `app`: esses caminhos recebem uma página vazia da aplicação, com `X-Robots-Tag: noindex, nofollow`.
- `notFound`: o que não existe responde 404 com esta página, em vez da página inicial com 200.

Sem o ficheiro nada muda. O ficheiro vem do repositório e acaba na configuração do Nginx, que corre como root: por isso cada valor
passa por uma lista fechada e o que não for reconhecido trava a publicação, antes de a versão nova entrar no ar.

Os cabeçalhos ficam no `server` com variáveis que só as páginas do site preenchem: o Nginx não envia um cabeçalho vazio, por isso as
respostas de uma API no mesmo domínio ficam como ela as fez, e nenhuma `location` anula os cabeçalhos da pré-visualização."""
import json
import re
from pathlib import Path

FILE = 'keel.json'
LIMIT = 16 * 1024
KEYS = {'csp', 'nonce', 'hsts', 'app', 'notFound'}
DIRECTIVES = {'default-src', 'script-src', 'script-src-elem', 'script-src-attr', 'style-src', 'style-src-elem', 'style-src-attr', 'img-src',
              'connect-src', 'font-src', 'media-src', 'object-src', 'frame-src', 'child-src', 'worker-src', 'manifest-src', 'base-uri',
              'form-action', 'frame-ancestors'}
SOURCE = re.compile(r"'(?:self|none|unsafe-inline|unsafe-eval|wasm-unsafe-eval|strict-dynamic)'|data:|blob:"
                    r'|(?:https|wss)://(?:\*\.)?[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63}){1,6}')
PATH = re.compile(r'(?:/[A-Za-z0-9_-]{1,40}){1,4}')
PAGE = re.compile(r'[A-Za-z0-9_-]{1,60}\.html')


def clean(raw):
    """Valida o conteúdo do ficheiro. ValueError com a razão, em linguagem simples."""
    if not isinstance(raw, dict):
        raise ValueError(f'{FILE}: o ficheiro tem de ser um objeto JSON.')
    unknown = sorted(set(raw) - KEYS)
    if unknown:
        raise ValueError(f"{FILE}: não conheço «{unknown[0][:40]}». Opções: {', '.join(sorted(KEYS))}.")
    csp = raw.get('csp') or {}
    if not isinstance(csp, dict):
        raise ValueError(f'{FILE}: «csp» tem de ser um objeto com uma lista por diretiva.')
    for name, sources in csp.items():
        if name not in DIRECTIVES:
            raise ValueError(f'{FILE}: diretiva CSP desconhecida: «{name[:40]}».')
        if not isinstance(sources, list) or not 1 <= len(sources) <= 30:
            raise ValueError(f'{FILE}: «{name}» precisa de uma lista com 1 a 30 origens.')
        for source in sources:
            if not isinstance(source, str) or not SOURCE.fullmatch(source):
                raise ValueError(f'{FILE}: origem inválida em «{name}»: «{str(source)[:80]}».')
    for flag in ('nonce', 'hsts'):
        if not isinstance(raw.get(flag, False), bool):
            raise ValueError(f'{FILE}: «{flag}» é true ou false.')
    if raw.get('nonce') and 'script-src' not in csp:
        raise ValueError(f'{FILE}: «nonce» precisa de «script-src» na CSP.')
    out = {'csp': {k: list(v) for k, v in csp.items()}, 'nonce': raw.get('nonce', False), 'hsts': raw.get('hsts', False), 'app': None, 'notFound': None}
    app = raw.get('app')
    if app is not None:
        paths = app.get('paths') if isinstance(app, dict) else None
        if not isinstance(app, dict) or set(app) != {'file', 'paths'} or not isinstance(app['file'], str) or not PAGE.fullmatch(app['file']):
            raise ValueError(f'{FILE}: «app» precisa de «file» (por exemplo app.html) e «paths».')
        if not isinstance(paths, list) or not 1 <= len(paths) <= 40 or not all(isinstance(p, str) and PATH.fullmatch(p) for p in paths):
            raise ValueError(f'{FILE}: «app.paths» é uma lista de caminhos como /painel, sem barra no fim.')
        out['app'] = {'file': app['file'], 'paths': list(dict.fromkeys(paths))}
    missing = raw.get('notFound')
    if missing is not None:
        if not isinstance(missing, str) or not PAGE.fullmatch(missing):
            raise ValueError(f'{FILE}: «notFound» é o nome de uma página, por exemplo 404.html.')
        out['notFound'] = missing
    return out


def _folders(site, release):
    """(pasta do site no repositório, pasta publicada) ou None quando não é o Nginx a servir as páginas."""
    release = Path(release)
    if site.get('runtime') == 'static':
        return release, release / (site.get('public_dir') or '.')
    if site.get('runtime') == 'app':
        for c in site.get('components') or []:
            if c['kind'] == 'static':
                return release / c['dir'], release / c['dir'] / c['output']
    return None


def load(site, release):
    """A política declarada numa release, ou None se não houver. ValueError se o ficheiro estiver errado ou faltar uma página que indica."""
    folders = _folders(site, release)
    if not folders:
        return None
    source, public = folders
    path = source / FILE
    if not path.is_file():
        return None
    if not path.resolve().is_relative_to(Path(release).resolve()) or path.stat().st_size > LIMIT:
        raise ValueError(f'{FILE}: ficheiro fora do projeto ou com mais de {LIMIT // 1024} KB.')
    try:
        policy = clean(json.loads(path.read_text(encoding='utf-8')))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f'{FILE}: JSON inválido ({exc}).') from None
    for page in filter(None, [policy['app'] and policy['app']['file'], policy['notFound']]):
        if not (public / page).is_file():
            raise ValueError(f'{FILE} indica «{page}», mas o build não criou essa página.')
    return policy


def current(site):
    """A política da versão no ar (numa pré-visualização, a da release dela). Um ficheiro errado nunca chega aqui pelo deploy; se
    aparecer de outra forma, o site continua a ser servido como se não o tivesse."""
    from . import deploy
    try:
        return load(site, site.get('release_root') or deploy.site_path(site) / 'current')
    except (OSError, ValueError):
        return None


def differs(site, one, other):
    """As duas releases pedem configurações diferentes ao Nginx? (ao voltar atrás é preciso reescrevê-la)"""
    found = []
    for release in (one, other):
        try:
            found.append(load(site, release))
        except (OSError, ValueError):
            found.append(None)
    return found[0] != found[1]


def csp_text(policy):
    parts = []
    for name, sources in policy['csp'].items():
        extra = ["'nonce-$request_id'"] if policy['nonce'] and name == 'script-src' else []
        parts.append(' '.join([name, *sources, *extra]))
    return '; '.join(parts)


def nginx(policy, expires='', https=False, fallback='/index.html'):
    """(linhas do server, location principal, linhas depois da regra dos ficheiros escondidos). `fallback`: o que o site já devolvia
    quando o ficheiro não existe, para quem não declara `notFound`."""
    values = {'nosniff': 'nosniff', 'referrer': 'strict-origin-when-cross-origin'}
    names = {'nosniff': 'X-Content-Type-Options', 'referrer': 'Referrer-Policy'}
    if policy['csp']:
        values['csp'], names['csp'] = csp_text(policy), 'Content-Security-Policy'
    if 'frame-ancestors' not in policy['csp']:
        values['frame'], names['frame'] = 'SAMEORIGIN', 'X-Frame-Options'
    if policy['hsts'] and https:
        values['hsts'], names['hsts'] = 'max-age=31536000', 'Strict-Transport-Security'
    robots = {'robots': 'X-Robots-Tag'} if policy['app'] else {}
    head = '\n    # política do site (keel.json): só as páginas do site preenchem os valores; vazio = o cabeçalho não é enviado'
    for key, name in {**names, **robots}.items():
        head += f'\n    set $xdc_{key} "";\n    add_header {name} $xdc_{key} always;'
    head += '\n    absolute_redirect off;'
    if policy['notFound']:
        head += f"\n    error_page 404 /{policy['notFound']};"
    fill = ''.join(f'        set $xdc_{key} "{value}";\n' for key, value in values.items())
    # com nonce, o HTML vai sempre inteiro: um 304 juntava o código novo do cabeçalho ao código antigo da página guardada
    page = f'        {expires.strip()}\n' if expires else ''
    page += '        etag off;\n        if_modified_since off;\n' if policy['nonce'] else ''
    fallback = '=404' if policy['notFound'] else fallback
    main = f'location / {{\n        {expires}try_files $uri $uri/ {fallback};\n{fill}    }}'
    tail = f'\n    location ~ \\.html$ {{\n{page}{fill}        try_files $uri =404;\n    }}'
    if policy['app']:
        paths = '|'.join(p[1:] for p in policy['app']['paths'])
        tail += (f'\n    location ~ ^/(?:{paths})(?:/|$) {{\n{page}{fill}        set $xdc_robots "noindex, nofollow";\n'
                 f"        try_files /{policy['app']['file']} =404;\n    }}")
    return head, main, tail
