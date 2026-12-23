# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:edc1bb349bcc9d7e - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Isolated, key-protected APIs.

Isolation model, per API:
  * its own system user (xdca-…), its own directory (0750, root:<user>) and its own process
    (systemd unit with ProtectSystem=strict, PrivateTmp, NoNewPrivileges, MemoryMax…) or its
    own PHP-FPM pool with open_basedir — one API can never read another's files;
  * the process listens on 127.0.0.1 only; the outside world reaches it exclusively through
    Nginx, which answers 404 for everything except the API prefix, optionally behind a random
    hidden path segment;
  * every request passes auth_request → /api/gateway/auth (loopback only): key hash, scopes per
    HTTP method, per-key and per-API IP allow lists, CORS origin, rate limit, quota and expiry;
    Nginx also rate-limits per client IP before the gateway is consulted;
  * the key is stripped before the request reaches the application, which receives X-XDC-Client.
"""
import hashlib
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field

from . import deploy, gitops, nginx, store, system

router = APIRouter(prefix='/api')
API_ROOT = Path(os.environ.get('XDC_APIS', '/srv/xdc/apis'))
PANEL_PORT = int(os.environ.get('XDC_PORT', '8095'))
RUNTIMES = {'node', 'python', 'php', 'proxy'}
SOURCES = {'git', 'path', 'proxy'}
SCOPE = re.compile(r'[a-z][a-z0-9_-]{0,30}:(read|write|admin|\*)')
METHOD_SCOPE = {'GET': 'read', 'HEAD': 'read', 'OPTIONS': 'read', 'POST': 'write', 'PUT': 'write', 'PATCH': 'write', 'DELETE': 'admin'}
ORDER = {'read': 0, 'write': 1, 'admin': 2, '*': 3}
_buckets, _keys_cache, _usage = {}, {}, {}
_lock = threading.Lock()


def _core():
    from . import app
    return app


# ---------------------------------------------------------------- storage
def _migrate(a):
    if 'runtime' not in a:  # first-generation API attached to a site
        site = store.site(a.get('site')) or {}
        a.update(runtime='proxy', source='proxy', port=site.get('port', 3000), domain=site.get('domain', ''), hidden_prefix='',
                 allow_ips=[], status=site.get('status', 'pending'), description='')
    a.setdefault('allow_ips', [])
    a.setdefault('cors', [])
    a.setdefault('memory_mb', 512)
    a.setdefault('version', '')
    a.setdefault('hidden_prefix', '')
    return a


def all_apis():
    return [_migrate(json.loads(r['config'])) for r in store.query('SELECT config FROM apis ORDER BY id')]


def get(api_id):
    api = next((a for a in all_apis() if a['id'] == api_id), None)
    if not api:
        raise HTTPException(404, 'API não encontrada.')
    return api


def save(a):
    store.execute('INSERT OR REPLACE INTO apis VALUES (?,?)', (a['id'], json.dumps(a)))


def user_for(a):
    return 'xdca-' + a['id'][:18] + '-' + hashlib.sha256(('api:' + a['id']).encode()).hexdigest()[:6]


def unit_for(a):
    return f"xdc-api-{a['id']}"


def prefix(a):
    parts = [a.get('hidden_prefix') or '', (a.get('base_path') or '/').strip('/'), a.get('version') or '']
    path = '/'.join(p for p in parts if p)
    return '/' + path + '/' if path else '/'


def public_url(a):
    scheme = 'https' if system.LINUX and nginx.cert_paths(a['domain']) else 'http'
    return f"{scheme}://{a['domain']}{prefix(a)}"


# ---------------------------------------------------------------- folder explorer
def browse_roots():
    configured = [p for p in os.environ.get('XDC_BROWSE_ROOTS', '').split(os.pathsep) if p]
    if configured:
        roots = [Path(p) for p in configured]
    elif system.LINUX:
        roots = [API_ROOT, deploy.ROOT, Path('/srv'), Path('/var/www'), Path('/opt'), Path('/home')]
    else:
        sandbox = store.DATA / 'sandbox'
        if not sandbox.exists():
            for d in ['apis/encomendas/src', 'apis/faturacao', 'www/exemplo.pt/public_html', 'projetos']:
                (sandbox / d).mkdir(parents=True, exist_ok=True)
            (sandbox / 'apis' / 'encomendas' / 'package.json').write_text('{"name":"encomendas","scripts":{"start":"node src/index.js"}}')
            (sandbox / 'apis' / 'faturacao' / 'requirements.txt').write_text('fastapi\nuvicorn\n')
        roots = [sandbox]
    seen, out = set(), []
    for r in roots:
        try:
            rp = r.resolve()
        except OSError:
            continue
        if rp.is_dir() and rp not in seen:
            seen.add(rp)
            out.append(rp)
    return out


def inside_roots(path):
    if not path or '\x00' in path:
        raise ValueError('Caminho inválido.')
    p = Path(path)
    if not p.is_absolute():
        raise ValueError('Usa um caminho absoluto.')
    rp = p.resolve()
    if not any(rp == r or rp.is_relative_to(r) for r in browse_roots()):
        raise ValueError('Caminho fora das pastas permitidas.')
    if system.LINUX and rp.is_relative_to(PANEL):
        raise ValueError('A pasta do painel não se pode usar aqui.')
    return rp


PANEL = Path(__file__).resolve().parents[1]


def usable_folder(path):
    """Uma pasta para publicar ou gerir ficheiros. Nem a do painel nem as que estão acima dela (/opt): escrever lá era mandar no
    servidor inteiro. Para navegar até uma pasta usa-se `inside_roots`."""
    rp = inside_roots(path)
    if system.LINUX and PANEL.is_relative_to(rp):
        raise ValueError(f'«{rp}» contém o próprio painel. Escolhe uma pasta só para este projeto.')
    return rp


SENSITIVE = re.compile(r'^(\.env.*|.*\.pem|.*\.key|id_rsa.*|\.ssh|\.git|\.aws|\.docker)$')


def detect_dir(p):
    try:
        names = [x.name for x in p.iterdir()][:500]
    except OSError:
        return None
    found = gitops.detect_files(names)
    if not found:
        return None
    if found['runtime'] == 'node':
        found['start_command'] = 'npm start'
    elif found['runtime'] == 'python':
        found['start_command'] = '.venv/bin/uvicorn main:app --host 127.0.0.1 --port $PORT'
    return found


@router.get('/fs/roots')
def fs_roots():
    return [{'path': str(r), 'label': r.name or str(r)} for r in browse_roots()]


@router.get('/fs/browse')
def fs_browse(path: str = ''):
    roots = browse_roots()
    if not roots:
        return {'path': '', 'parent': None, 'entries': [], 'detected': None}
    target = inside_roots(path) if path else roots[0]
    if not target.is_dir():
        raise HTTPException(400, 'Não é uma pasta.')
    entries = []
    try:
        items = sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
    except PermissionError:
        raise HTTPException(403, 'Sem permissão para ler esta pasta.')
    for item in items[:400]:
        try:
            st = item.lstat()
            entries.append({'name': item.name, 'dir': item.is_dir() and not item.is_symlink(), 'symlink': item.is_symlink(),
                            'size': None if item.is_dir() else st.st_size, 'modified': st.st_mtime, 'sensitive': bool(SENSITIVE.match(item.name))})
        except OSError:
            pass
    parent = target.parent if any(target.parent == r or target.parent.is_relative_to(r) for r in roots) and target not in roots else None
    return {'path': str(target), 'parent': str(parent) if parent else None, 'entries': entries, 'detected': detect_dir(target),
            'roots': [str(r) for r in roots]}


class MkDir(BaseModel):
    path: str
    name: str = Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$')


@router.post('/fs/mkdir')
def fs_mkdir(data: MkDir):
    parent = inside_roots(data.path)
    target = parent / data.name
    if target.exists():
        raise HTTPException(409, 'Já existe uma pasta com este nome.')
    target.mkdir(mode=0o755)
    store.audit('fs.mkdir', str(target))
    return {'path': str(target)}


# ---------------------------------------------------------------- ports
def used_ports(exclude=None):
    ports = {s.get('port') for s in store.sites() if s.get('runtime') == 'node'}
    ports |= {a.get('port') for a in all_apis() if a['id'] != exclude}
    try:
        import psutil
        ports |= {c.laddr.port for c in psutil.net_connections(kind='tcp') if c.laddr and c.status == psutil.CONN_LISTEN}
    except Exception:
        pass
    return {p for p in ports if p}


def next_port(exclude=None):
    used = used_ports(exclude)
    return next(p for p in range(4100, 6000) if p not in used and p != PANEL_PORT)


# ---------------------------------------------------------------- configuration
class ApiConfig(BaseModel):
    id: str
    name: str = Field(min_length=2, max_length=80)
    description: str = Field('', max_length=300)
    runtime: str = 'node'
    source: str = 'git'
    repository: str = ''
    branch: str = 'main'
    credential: str | None = None
    build: str = 'none'
    path: str = ''
    start_command: str = Field('', max_length=300)
    port: int | None = None
    domain: str
    base_path: str = '/'
    version: str = ''
    hidden: bool = True
    default_rate: int = Field(120, ge=1, le=100_000)
    max_body_kb: int = Field(1024, ge=1, le=102_400)
    cors: list[str] = []
    allow_ips: list[str] = []
    database: str | None = None
    auto_deploy: bool = False
    memory_mb: int = Field(512, ge=64, le=65_536)


def _networks(values, label):
    out = []
    for v in values:
        v = v.strip()
        if not v:
            continue
        try:
            out.append(str(ipaddress.ip_network(v, strict=False)))
        except ValueError:
            raise ValueError(f'{label} inválido: {v}')
    return out


def validate(data, existing=None):
    a = {**(existing or {}), **data}
    if not deploy.SLUG.fullmatch(a['id']):
        raise ValueError('Identificador: 2–31 caracteres, minúsculas, números e hífen; começa por letra.')
    if a['source'] not in SOURCES or a['runtime'] not in RUNTIMES:
        raise ValueError('Origem ou runtime não suportados.')
    if a['source'] == 'proxy':
        a['runtime'] = 'proxy'
    if a['runtime'] == 'proxy' and a['source'] != 'proxy':
        raise ValueError('O runtime "proxy" só se usa com um serviço já em execução.')
    a['domain'] = a['domain'].strip().lower()
    if not deploy.DOMAIN.fullmatch(a['domain']):
        raise ValueError('Domínio inválido.')
    if not re.fullmatch(r'/[A-Za-z0-9/_-]{0,60}', a['base_path']) or '//' in a['base_path']:
        raise ValueError('Caminho base inválido (ex.: /encomendas).')
    if a['version'] and not re.fullmatch(r'v\d{1,2}', a['version']):
        raise ValueError('Versão inválida (ex.: v1).')
    if a['source'] == 'git':
        gitops.parse(a['repository'])
        if not gitops.BRANCH_RE.fullmatch(a['branch']) or '..' in a['branch']:
            raise ValueError('Branch inválida.')
        gitops.token_for(a.get('credential'))
        if a['build'] not in {'none', 'npm'}:
            raise ValueError('Build inválida.')
    if a['source'] == 'path':
        a['path'] = str(usable_folder(a['path']))
        if not Path(a['path']).is_dir():
            raise ValueError('A pasta escolhida não existe.')
    # o nome entra num comentário do ficheiro do Nginx: uma quebra de linha passava a ser configuração
    if any(ord(c) < 32 or ord(c) == 127 for field in ('name', 'description') for c in str(a.get(field) or '') if field == 'name' or c not in '\n\r\t'):
        raise ValueError('O nome não pode ter quebras de linha nem caracteres de controlo.')
    if any(c in a['start_command'] for c in '\n\r\x00'):
        raise ValueError('Comando de arranque inválido.')
    for origin in a['cors']:
        if not re.fullmatch(r'https://[a-z0-9.-]+(:\d+)?', origin):
            raise ValueError(f'Origem CORS inválida: {origin}')
    a['allow_ips'] = _networks(a['allow_ips'], 'IP/rede')
    if a['source'] == 'proxy':
        if not a.get('port') or not 1 <= int(a['port']) <= 65535:
            raise ValueError('Indica a porta local do serviço existente.')
    elif not a.get('port') or a['port'] in used_ports(a['id']) and not existing:
        a['port'] = next_port(a['id'])
    if a.pop('hidden', True):
        a['hidden_prefix'] = a.get('hidden_prefix') or secrets.token_hex(10)
    else:
        a['hidden_prefix'] = ''
    for other in all_apis():
        if other['id'] != a['id'] and other['domain'] == a['domain'] and prefix(other) == prefix(a):
            raise ValueError('Outra API já usa este domínio e caminho.')
    return a


@router.get('/apis')
def apis_list():
    out = []
    for a in all_apis():
        keys = store.query('SELECT used, revoked, expires FROM api_keys WHERE api_id=?', (a['id'],))
        today = store.query('SELECT count, denied FROM api_usage WHERE api_id=? AND day=?', (a['id'], time.strftime('%Y-%m-%d')))
        out.append({**a, 'url': public_url(a), 'prefix': prefix(a), 'keys': len(keys),
                    'active_keys': sum(1 for k in keys if not k['revoked'] and (not k['expires'] or k['expires'] > time.time())),
                    'requests': sum(k['used'] or 0 for k in keys), 'today': today[0]['count'] if today else 0, 'denied_today': today[0]['denied'] if today else 0,
                    'git': store.setting(gitops.status_key('api', a['id'])) if a.get('source') == 'git' else None})
    return out


@router.post('/apis')
def api_create(data: ApiConfig):
    if any(a['id'] == data.id for a in all_apis()):
        raise HTTPException(409, 'Já existe uma API com este identificador.')
    a = validate(data.model_dump())
    a.update(status='pending', created=time.time())
    save(a)
    store.audit('api.created', f"{a['id']} · {a['domain']}{prefix(a)}")
    return {**a, 'url': public_url(a), 'prefix': prefix(a)}


@router.get('/apis/{api_id}')
def api_detail(api_id: str):
    a = get(api_id)
    keys = store.query('SELECT id, client, prefix, scopes, rate, quota, ips, expires, created, revoked, last_used, used FROM api_keys WHERE api_id=? ORDER BY created DESC', (api_id,))
    for k in keys:
        k['scopes'], k['ips'] = json.loads(k['scopes'] or '[]'), json.loads(k['ips'] or '[]')
    usage = store.query('SELECT day, count, denied FROM api_usage WHERE api_id=? AND day>=? ORDER BY day', (api_id, time.strftime('%Y-%m-%d', time.localtime(time.time() - 29 * 86400))))
    return {'api': a, 'keys': keys, 'url': public_url(a), 'prefix': prefix(a), 'nginx': domain_conf(a['domain'], preview=a),
            'unit': unit_for(a) if a['runtime'] in {'node', 'python'} else None, 'user': user_for(a), 'root': str(API_ROOT / a['id']),
            'usage': usage, 'git': store.setting(gitops.status_key('api', api_id)),
            'jobs': store.query('SELECT id, kind, status, created, finished, LENGTH(log) AS size FROM jobs WHERE kind LIKE ? ORDER BY created DESC LIMIT 15', (f'api.{api_id}.%',))}


class ApiPatch(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=80)
    description: str | None = Field(None, max_length=300)
    repository: str | None = None
    branch: str | None = None
    credential: str | None = None
    build: str | None = None
    start_command: str | None = Field(None, max_length=300)
    default_rate: int | None = Field(None, ge=1, le=100_000)
    max_body_kb: int | None = Field(None, ge=1, le=102_400)
    cors: list[str] | None = None
    allow_ips: list[str] | None = None
    auto_deploy: bool | None = None
    memory_mb: int | None = Field(None, ge=64, le=65_536)
    database: str | None = None


@router.patch('/apis/{api_id}')
def api_update(api_id: str, data: ApiPatch):
    current = get(api_id)
    changes = {k: v for k, v in data.model_dump().items() if v is not None}
    a = validate({**changes, 'hidden': bool(current.get('hidden_prefix'))}, current)
    save(a)
    store.audit('api.updated', f"{api_id}: {', '.join(changes)}")
    return a


@router.post('/apis/{api_id}/rotate-path')
def api_rotate(api_id: str):
    a = get(api_id)
    a['hidden_prefix'] = secrets.token_hex(10)
    save(a)
    store.audit('api.path.rotated', api_id)
    if a.get('status') == 'deployed' and system.LINUX:
        return _core().enqueue(f'api.{api_id}.nginx', lambda log: publish_domain(a['domain'], log))
    return {'ok': True, 'url': public_url(a)}


@router.post('/apis/{api_id}/deploy')
def api_deploy(api_id: str):
    get(api_id)
    return _core().enqueue(f'api.{api_id}.deploy', lambda log: deploy_api(api_id, log))


@router.post('/apis/{api_id}/rollback')
def api_rollback(api_id: str):
    return _core().enqueue(f'api.{api_id}.rollback', lambda log: rollback_api(api_id, log))


@router.get('/apis/{api_id}/git')
def api_git(api_id: str, force: bool = False):
    a = get(api_id)
    if a.get('source') != 'git':
        return None
    return gitops.project_status('api', a, force)


@router.get('/apis/{api_id}/logs')
def api_logs(api_id: str, kind: str = 'app', lines: int = 200):
    a = get(api_id)
    from .features import _tail
    lines = max(20, min(lines, 1000))
    if kind in {'access', 'error'}:
        return {'log': '\n'.join(_tail(f"/var/log/nginx/xdc-api-{a['domain']}.{kind}.log", 2_000_000)[-lines:])}
    if a['runtime'] in {'node', 'python'} and system.capabilities()['systemd']:
        return {'log': system.run(['journalctl', '-u', unit_for(a), '-n', str(lines), '--no-pager', '-o', 'short-iso'], check=False)}
    return {'log': ''}


class DeleteApi(BaseModel):
    confirm: str


@router.delete('/apis/{api_id}')
def api_delete(api_id: str, data: DeleteApi):
    a = get(api_id)
    if data.confirm != api_id:
        raise HTTPException(400, 'Escreve o identificador da API para confirmar.')

    def perform(log):
        store.execute('DELETE FROM apis WHERE id=?', (api_id,))
        store.execute('DELETE FROM api_keys WHERE api_id=?', (api_id,))
        if system.LINUX and system.capabilities()['privileged']:
            if a['runtime'] in {'node', 'python'}:
                system.run(['systemctl', 'disable', '--now', unit_for(a)], check=False)
                Path(f'/etc/systemd/system/{unit_for(a)}.service').unlink(missing_ok=True)
                system.run(['systemctl', 'daemon-reload'], check=False)
            if a['runtime'] == 'php':
                _remove_pool(a)
            publish_domain(a['domain'], log)
        log('API removida. Os ficheiros em ' + str(API_ROOT / api_id) + ' foram mantidos.')
    store.audit('api.deleted', api_id)
    return _core().enqueue(f'api.{api_id}.delete', perform)


# ---------------------------------------------------------------- keys
class KeyRequest(BaseModel):
    client: str = Field(min_length=2, max_length=80)
    scopes: list[str] = Field(min_length=1, max_length=20)
    rate: int = Field(120, ge=1, le=100_000)
    quota: int = Field(0, ge=0, le=1_000_000_000)
    ips: list[str] = []
    days: int = Field(90, ge=0, le=3650)


@router.post('/apis/{api_id}/keys')
def api_key_create(api_id: str, data: KeyRequest):
    get(api_id)
    for s in data.scopes:
        if not SCOPE.fullmatch(s):
            raise HTTPException(400, f'Âmbito inválido: {s} (usa recurso:read|write|admin)')
    try:
        ips = _networks(data.ips, 'IP')
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    secret = 'xdc_live_' + secrets.token_urlsafe(30)
    key_id = secrets.token_hex(6)
    store.execute('INSERT INTO api_keys(id,api_id,client,prefix,hash,scopes,rate,quota,ips,expires,created,used) VALUES (?,?,?,?,?,?,?,?,?,?,?,0)',
                  (key_id, api_id, data.client, secret[:13] + '…', hashlib.sha256(secret.encode()).hexdigest(), json.dumps(data.scopes), data.rate, data.quota,
                   json.dumps(ips), time.time() + data.days * 86400 if data.days else None, time.time()))
    store.audit('api.key.create', f'{api_id} · {data.client} · {",".join(data.scopes)}')
    return {'id': key_id, 'secret': secret, 'prefix': secret[:13] + '…'}


@router.delete('/apis/{api_id}/keys/{key_id}')
def api_key_revoke(api_id: str, key_id: str):
    if not store.query('SELECT id FROM api_keys WHERE id=? AND api_id=?', (key_id, api_id)):
        raise HTTPException(404, 'Chave não encontrada.')
    store.execute('UPDATE api_keys SET revoked=? WHERE id=?', (time.time(), key_id))
    with _lock:
        _keys_cache.clear()
    store.audit('api.key.revoke', f'{api_id} · {key_id}')
    return {'ok': True}


# ---------------------------------------------------------------- gateway (Nginx auth_request)
def _in(ip, network):
    try:
        return ipaddress.ip_address(ip) in ipaddress.ip_network(network, strict=False)
    except ValueError:
        return False


def _count(api_id, key_id, ok):
    day = time.strftime('%Y-%m-%d')
    with _lock:
        entry = _usage.setdefault((api_id, day), {'count': 0, 'denied': 0, 'keys': {}})
        if ok:
            entry['count'] += 1
            entry['keys'][key_id] = entry['keys'].get(key_id, 0) + 1
        else:
            entry['denied'] += 1


def flush_usage():
    """Persist gateway counters in one transaction (called every few seconds, not per request)."""
    with _lock:
        pending = dict(_usage)
        _usage.clear()
    if not pending:
        return
    now = time.time()
    with store.connect() as db:
        for (api_id, day), e in pending.items():
            db.execute('INSERT INTO api_usage(api_id,day,count,denied) VALUES (?,?,?,?) ON CONFLICT(api_id,day) DO UPDATE SET count=count+excluded.count, denied=denied+excluded.denied',
                       (api_id, day, e['count'], e['denied']))
            for key_id, n in e['keys'].items():
                db.execute('UPDATE api_keys SET used=used+?, last_used=? WHERE id=?', (n, now, key_id))


def _deny(api_id, status, message):
    _count(api_id, None, False)
    raise HTTPException(status, message)


@router.get('/gateway/auth')
def gateway_auth(request: Request):
    """Called by Nginx auth_request for every API call. Only reachable from loopback."""
    if not request.client or request.client.host not in {'127.0.0.1', '::1', 'testclient'}:
        raise HTTPException(403, 'Apenas o gateway local.')
    api_id = request.headers.get('x-xdc-api', '')
    token = request.headers.get('authorization', '').removeprefix('Bearer ').strip() or request.headers.get('x-api-key', '').strip()
    digest = hashlib.sha256(token.encode()).hexdigest() if token else ''
    now = time.monotonic()
    with _lock:
        hit = _keys_cache.get((digest, api_id))
    if hit and now - hit[0] < 15:
        key, api = hit[1], hit[2]
    else:
        rows = store.query('SELECT * FROM api_keys WHERE hash=? AND api_id=?', (digest, api_id)) if token else []
        key = rows[0] if rows else None
        api = next((a for a in all_apis() if a['id'] == api_id), None)
        with _lock:
            if len(_keys_cache) > 5000:
                _keys_cache.clear()
            _keys_cache[(digest, api_id)] = (now, key, api)
    if not api:
        raise HTTPException(404, 'API desconhecida.')
    if not key or key['revoked'] or (key['expires'] and key['expires'] < time.time()):
        _deny(api_id, 401, 'Chave inválida.')
    caller = request.headers.get('x-real-ip', '')
    if api.get('allow_ips') and not any(_in(caller, n) for n in api['allow_ips']):
        _deny(api_id, 403, 'IP não autorizado para esta API.')
    ips = json.loads(key['ips'] or '[]')
    if ips and not any(_in(caller, n) for n in ips):
        _deny(api_id, 403, 'IP não autorizado para esta chave.')
    origin = request.headers.get('origin')
    if origin and api.get('cors') and origin not in api['cors']:
        _deny(api_id, 403, 'Origem não autorizada.')
    need = METHOD_SCOPE.get(request.headers.get('x-original-method', 'GET').upper(), 'admin')
    if not any(ORDER[s.split(':')[1]] >= ORDER[need] for s in json.loads(key['scopes'] or '[]')):
        _deny(api_id, 403, 'Âmbito insuficiente.')
    pending = sum(e['keys'].get(key['id'], 0) for e in _usage.values())
    if key['quota'] and (key['used'] or 0) + pending >= key['quota']:
        _deny(api_id, 429, 'Quota esgotada.')
    with _lock:
        tokens, last = _buckets.get(key['id'], (key['rate'], now))
        tokens = min(key['rate'], tokens + (now - last) * key['rate'] / 60)
        if tokens < 1:
            _buckets[key['id']] = (tokens, now)
            allowed = False
        else:
            _buckets[key['id']] = (tokens - 1, now)
            allowed = True
    if not allowed:
        _deny(api_id, 429, 'Limite de pedidos excedido.')
    _count(api_id, key['id'], True)
    client = re.sub(r'[^A-Za-z0-9 ._-]', '', key['client'])[:80]
    return Response(status_code=200, headers={'X-XDC-Client': client, 'X-XDC-Key': key['id']})


# ---------------------------------------------------------------- deployment
def _systemd_quote(cmd):
    return '"' + cmd.replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%').replace('$', '$$') + '"'


def node_path(a, workdir):
    """O Node pedido pelo projeto (engines/.nvmrc) e não o do sistema: sem isto o build usava o Node 24 e o serviço corria o 20."""
    if a.get('runtime') != 'node':
        return ''
    try:
        from . import stack
        path = stack.node_launch(Path(workdir))[1]
    except Exception:
        path = None
    return f'Environment=PATH={path}\n' if path else ''


def unit_text(a, workdir, user):
    base = API_ROOT / a['id']
    cmd = a.get('start_command') or ('npm start' if a['runtime'] == 'node' else
                                     '.venv/bin/uvicorn main:app --host 127.0.0.1 --port $PORT' if (Path(workdir) / '.venv').exists() else
                                     'python3 -m uvicorn main:app --host 127.0.0.1 --port $PORT')
    writable = ' '.join(sorted({str(base), str(workdir)}))
    return f'''# Managed by XDC Control. API: {a['id']}
[Unit]
Description=XDC API {a['id']}
After=network.target
[Service]
Type=simple
User={user}
Group={user}
WorkingDirectory={workdir}
Environment=NODE_ENV=production
Environment=PORT={a['port']}
Environment=HOST=127.0.0.1
{node_path(a, workdir)}EnvironmentFile=-{base}/shared/.env
ExecStart=/bin/sh -c {_systemd_quote('exec ' + cmd)}
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
PrivateDevices=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictSUIDSGID=true
LockPersonality=true
RestrictRealtime=true
RestrictNamespaces=true
ReadWritePaths={writable}
MemoryAccounting=true
MemoryMax={a.get('memory_mb', 512)}M
TasksMax=256
[Install]
WantedBy=multi-user.target
'''


def _php_version():
    import glob
    pools = sorted(glob.glob('/etc/php/*/fpm/pool.d'))
    if not pools:
        raise RuntimeError('PHP-FPM não está instalado. Instala-o no catálogo de serviços.')
    return pools[-1].split('/')[3]


def _write_pool(a, workdir, user):
    v = _php_version()
    path = Path(f"/etc/php/{v}/fpm/pool.d/xdc-api-{a['id']}.conf")
    path.write_text(f'''; Managed by XDC Control. API: {a['id']}
[xdc-api-{a['id']}]
user = {user}
group = {user}
listen = /run/php/xdc-api-{a['id']}.sock
listen.owner = www-data
listen.group = www-data
listen.mode = 0660
pm = ondemand
pm.max_children = 6
pm.process_idle_timeout = 30s
php_admin_value[open_basedir] = {API_ROOT / a['id']}:{workdir}:/tmp
php_admin_value[memory_limit] = {min(a.get('memory_mb', 512), 1024)}M
php_admin_flag[expose_php] = off
php_admin_value[disable_functions] = exec,passthru,shell_exec,system,proc_open,popen
''')
    system.run([f'php-fpm{v}', '-t'])
    system.run(['systemctl', 'reload', f'php{v}-fpm'])


def _remove_pool(a):
    try:
        v = _php_version()
    except RuntimeError:
        return
    Path(f"/etc/php/{v}/fpm/pool.d/xdc-api-{a['id']}.conf").unlink(missing_ok=True)
    system.run(['systemctl', 'reload', f'php{v}-fpm'], check=False)


def _wait_port(port, seconds=25):
    for _ in range(seconds):
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=1):
                return True
        except OSError:
            time.sleep(1)
    return False


def _workdir(a):
    if a['source'] == 'git':
        return API_ROOT / a['id'] / 'current'
    return Path(a['path'])


def deploy_api(api_id, log):
    system.require_linux()
    a = get(api_id)
    if not shutil.which('nginx'):
        raise RuntimeError('Instala o Nginx antes de publicar APIs.')
    user = user_for(a)
    base = API_ROOT / a['id']
    previous = None
    if a['source'] != 'proxy':
        deploy.ensure_user(user)
        API_ROOT.mkdir(parents=True, exist_ok=True)
        API_ROOT.chmod(0o711)
        base.mkdir(exist_ok=True)
        (base / 'shared').mkdir(exist_ok=True)
    if a['source'] == 'git':
        release, info = deploy.prepare_release(a, base, user, log, private=True)
        previous = (base / 'current').resolve() if (base / 'current').exists() else None
        deploy.switch(base / 'current', release)
        a.update(commit=info['sha'], commit_info=info, previous=str(previous) if previous else None, previous_commit=a.get('commit'))
    elif a['source'] == 'path':
        log(f"A usar a pasta existente {a['path']} (lida pelo utilizador isolado {user}).")
        if Path(a['path']).is_relative_to(API_ROOT):
            system.run(['chown', '-R', f'{user}:{user}', a['path']])
    workdir = _workdir(a)
    try:
        if a['runtime'] in {'node', 'python'}:
            Path(f'/etc/systemd/system/{unit_for(a)}.service').write_text(unit_text(a, workdir, user))
            system.run(['systemctl', 'daemon-reload'])
            system.run(['systemctl', 'enable', unit_for(a)])
            system.run(['systemctl', 'restart', unit_for(a)])
            log(f"A aguardar que a API escute em 127.0.0.1:{a['port']}…")
            if not _wait_port(a['port']):
                raise RuntimeError(f"A API não abriu a porta {a['port']}. Confirma que escuta em process.env.PORT / $PORT.")
        elif a['runtime'] == 'php':
            a['php_entry'] = str(workdir / 'public' / 'index.php') if (workdir / 'public' / 'index.php').exists() else str(workdir / 'index.php')
            _write_pool(a, workdir, user)
        elif not _wait_port(a['port'], 3):
            log(f"Aviso: nada escuta em 127.0.0.1:{a['port']} neste momento.")
        a.update(status='deployed', deployed_at=time.time())
        a.pop('rejected_sha', None)
        save(a)
        publish_domain(a['domain'], log)
    except Exception:
        if previous:
            deploy.switch(base / 'current', previous)
            system.run(['systemctl', 'restart', unit_for(a)], check=False)
        a['status'] = 'failed'
        save(a)
        raise
    if a['source'] == 'git':
        deploy.prune_releases(base, protect=[a.get('previous')])
        store.execute('DELETE FROM settings WHERE key=?', (gitops.status_key('api', api_id),))
    log(f'API publicada em {public_url(a)}')


def rollback_api(api_id, log):
    system.require_linux()
    a = get(api_id)
    base = API_ROOT / a['id']
    if a.get('source') != 'git' or not a.get('previous') or not Path(a['previous']).is_dir():
        raise RuntimeError('Não existe uma release anterior.')
    current = (base / 'current').resolve()

    def start():
        if a['runtime'] in {'node', 'python'}:
            system.run(['systemctl', 'restart', unit_for(a)])
            if not _wait_port(a['port']):
                raise RuntimeError(f"a API não abriu a porta {a['port']}")
    deploy.switch(base / 'current', Path(a['previous']))
    try:
        start()
    except Exception as exc:
        deploy.switch(base / 'current', current)
        try:
            start()
        except Exception as again:
            raise RuntimeError(f'Não consegui voltar atrás ({exc}) e a versão que estava no ar também não respondeu ({again}).') from exc
        raise RuntimeError(f'Não voltei atrás: a versão anterior não respondeu ({exc}). A que estava no ar continua a funcionar.') from exc
    a.update(previous=str(current), commit=a.get('previous_commit'), previous_commit=a.get('commit'), deployed_at=time.time(), rejected_sha=a.get('commit'))
    save(a)
    log('✓ Versão anterior reposta' + (' e a responder.' if a['runtime'] in {'node', 'python'} else '.'))


def _uid(a):
    return re.sub(r'[^a-z0-9]', '_', a['id'])


def domain_conf(domain, preview=None):
    """One Nginx file per API domain: everything is 404 except each API's prefix behind the gateway."""
    apis_here = [a for a in all_apis() if a['domain'] == domain and (a.get('status') == 'deployed' or (preview and a['id'] == preview['id']))]
    http, body = [], ['    location / { return 404; }', '    location ~ /\\. { deny all; }']
    for a in apis_here:
        u = _uid(a)
        burst = max(5, min(a['default_rate'] // 2, 100))
        http.append(f"limit_req_zone $binary_remote_addr zone=xdcapi_{u}:2m rate={a['default_rate']}r/m;")
        http.append(f'map $http_origin $xdcapi_{u}_cors {{\n    default "";\n' + ''.join(f'    "{o}" $http_origin;\n' for o in a['cors']) + '}')
        cors = (f'add_header Access-Control-Allow-Origin $xdcapi_{u}_cors always; add_header Vary Origin always;')
        if a['runtime'] == 'php':
            upstream = (f"        include fastcgi_params;\n        fastcgi_param SCRIPT_FILENAME {a.get('php_entry') or _workdir(a) / 'index.php'};\n"
                        f"        fastcgi_param SCRIPT_NAME /index.php;\n        fastcgi_param HTTP_AUTHORIZATION \"\";\n        fastcgi_param HTTP_X_API_KEY \"\";\n"
                        f"        fastcgi_param HTTP_X_XDC_CLIENT $xdc_client;\n        fastcgi_pass unix:/run/php/xdc-api-{a['id']}.sock;")
        else:
            upstream = ("        proxy_http_version 1.1;\n        proxy_set_header Host $host;\n        proxy_set_header X-Real-IP $remote_addr;\n"
                        "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n        proxy_set_header X-Forwarded-Proto $scheme;\n"
                        "        proxy_set_header X-Request-Id $request_id;\n        proxy_set_header X-XDC-Client $xdc_client;\n"
                        "        proxy_set_header Authorization \"\";\n        proxy_set_header X-API-Key \"\";\n        proxy_hide_header X-Powered-By;\n"
                        f"        proxy_pass http://127.0.0.1:{a['port']}/;")
        label = re.sub(r'[\x00-\x1f\x7f]+', ' ', str(a['name']))        # nomes gravados antes de serem validados
        body.append(f'''    # API {a['id']} · {label}
    location ^~ {prefix(a)} {{
        limit_req zone=xdcapi_{u} burst={burst} nodelay;
        limit_req_status 429;
        client_max_body_size {a['max_body_kb']}k;
        if ($request_method = OPTIONS) {{
            {cors}
            add_header Access-Control-Allow-Methods "GET, POST, PUT, PATCH, DELETE, OPTIONS" always;
            add_header Access-Control-Allow-Headers "Authorization, X-API-Key, Content-Type" always;
            add_header Access-Control-Max-Age 600 always;
            return 204;
        }}
        auth_request /_xdc_auth/{a['id']};
        auth_request_set $xdc_client $upstream_http_x_xdc_client;
        {cors}
{upstream}
    }}
    location = /_xdc_auth/{a['id']} {{
        internal;
        proxy_pass http://127.0.0.1:{PANEL_PORT}/api/gateway/auth;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
        proxy_set_header X-XDC-API {a['id']};
        proxy_set_header X-Original-Method $request_method;
        proxy_set_header X-Original-URI $request_uri;
        proxy_set_header X-Real-IP $remote_addr;
    }}''')
    return nginx.server([domain], '\n'.join(body), f'api-{domain}', extra_http='\n'.join(http) + ('\n' if http else ''))


def publish_domain(domain, log=lambda m: None):
    name = f'xdc-api--{domain}'
    if not any(a['domain'] == domain and a.get('status') == 'deployed' for a in all_apis()):
        nginx.remove(name)
        log(f'Configuração Nginx de {domain} removida (sem APIs ativas).')
        return
    nginx.write(name, domain_conf(domain))
    log(f'Nginx atualizado para {domain}.')
