# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:f454a6e0f14b3536 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Acesso de desenvolvimento: o administrador vê o site verdadeiro enquanto o domínio mostra «Em desenvolvimento».

Como funciona
  * Ao pôr um site em «Em desenvolvimento» (Sites e aplicações → Estado do site), o administrador liga o acesso de
    desenvolvimento e escolhe uma senha só para esse site. A senha nunca é guardada: fica o hash scrypt (sal aleatório).
  * Na página «Em preparação» só há um cadeado pequeno no canto inferior esquerdo. Um clique nele abre o formulário
    «Acesso restrito» (no painel pode pedir-se mais cliques seguidos, até 10, para ficar mais escondido). A senha vai por POST (JSON, só HTTPS, Origin igual ao domínio) para `/__xdc_dev/login`,
    que o Nginx passa ao painel por loopback com uma chave secreta que só o Nginx e o painel conhecem
    (`/etc/nginx/xdc-offline/_devkey.inc`, 0600). Sem essa chave o painel responde 404: nem pelo proxy do próprio painel se
    chega a estas rotas.
  * Senha certa: o painel cria uma sessão (token aleatório de 256 bits; só o SHA-256 fica guardado) e devolve o cookie
    `__Host-xdcdev` (Secure, HttpOnly, SameSite=Lax, só este domínio, sem Domain). O acesso é DESTE navegador: quem não tem
    o cookie continua a ver a página «Em preparação», mesmo que outra pessoa já tenha entrado.
    Com a senha certa o navegador vai logo para o site (`/__xdc_dev/enter` → 303 para a página onde estava).
  * Cada pedido com o cookie passa por `auth_request` → o painel confirma a sessão (site, versão da senha, prazo escolhido
    no painel — 15 min a 12 h, 1 h por omissão —, 2 h sem uso, o mesmo navegador). Sem cookie o Nginx responde logo 503,
    sem perguntar nada ao painel.
  * Quando o prazo acaba, a página aberta volta sozinha à página «Em preparação»: o painel diz ao Nginx quantos segundos
    faltam e o Nginx manda o cabeçalho `Refresh` com esse tempo; ao recarregar, o cookie já expirou.
  * Mudar a senha, desligar o acesso, sair de «Em desenvolvimento» ou «Terminar sessões» invalida todas as sessões na hora.
  * Tentativas erradas: 5 por IP e 30 por site em 15 minutos; depois fica bloqueado até a janela passar. Cada erro demora
    um pouco mais a responder e fica no registo de auditoria.
  * Sair: abrir `/__xdc_dev/logout` no site apaga a sessão e o cookie.
"""
import hashlib
import hmac
import ipaddress
import math
import os
import re
import secrets
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field

from . import store, system

router = APIRouter(prefix='/api')
PANEL_PORT = int(os.environ.get('XDC_PORT', '8095'))
PREFIX = '/__xdc_dev'
COOKIE = '__Host-xdcdev'
TOKEN_RE = re.compile(r'(?:^|;)\s*__Host-xdcdev=([A-Za-z0-9_-]{43})\s*(?:;|$)')
NGINX_COOKIE = r'(^|;)\s*__Host-xdcdev='            # o mesmo teste no Nginx (só «existe o cookie?»; quem valida é o painel)
SITE_ID = re.compile(r'^[a-z0-9][a-z0-9-]{0,62}$')
MINUTES = (15, 30, 60, 120, 240, 480, 720)          # quanto tempo dura o acesso depois da senha (escolhido no painel)
DEFAULT_MINUTES = 60
TTL = max(MINUTES) * 60                              # prazo máximo de uma sessão
IDLE = 2 * 3600                                      # sem uso durante este tempo, a sessão termina
MIN_LEN, MAX_LEN = 10, 200
WINDOW, IP_FAILS, SITE_FAILS = 15 * 60, 5, 30
KEY_INC = Path('/etc/nginx/xdc-offline/_devkey.inc')
SAFE_PATH = re.compile(r'/(?![/\\])[^\x00-\x20\\]{0,2000}')   # destino depois de entrar: só um caminho deste domínio
PUBLIC_PATHS = frozenset({'/api/devaccess/login', '/api/devaccess/check', '/api/devaccess/logout', '/api/devaccess/enter'})

_lock = threading.Lock()
_ready = set()
_key = {'value': None}
_access_cache = {}        # site_id -> (quando, linha ou None)
_session_cache = {}       # hash do token -> (quando, linha ou None)
_fails = {}               # ('ip', site, ip) / ('site', site) -> [instantes]
CACHE_TTL = 10


# ---------------------------------------------------------------- base de dados
def _db():
    where = str(store.DATA)
    if where in _ready:
        return
    with store.connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS dev_access(site_id TEXT PRIMARY KEY, salt TEXT NOT NULL, hash TEXT NOT NULL, ver TEXT NOT NULL, updated REAL);
        CREATE TABLE IF NOT EXISTS dev_sessions(token TEXT PRIMARY KEY, site_id TEXT NOT NULL, ver TEXT NOT NULL, created REAL, expires REAL,
            seen REAL, agent TEXT, ip TEXT);
        CREATE INDEX IF NOT EXISTS dev_sessions_site ON dev_sessions(site_id);
        ''')
        if 'ttl' not in {row[1] for row in db.execute('PRAGMA table_info(dev_access)')}:
            db.execute('ALTER TABLE dev_access ADD COLUMN ttl INTEGER')
    _ready.add(where)


def _minutes(value):
    try:
        value = int(value)
    except (TypeError, ValueError):
        return DEFAULT_MINUTES
    return value if value in MINUTES else DEFAULT_MINUTES


def ttl_of(access):
    """Segundos que uma sessão dura neste site."""
    ttl = (access or {}).get('ttl')
    return ttl if ttl in {m * 60 for m in MINUTES} else DEFAULT_MINUTES * 60


def minutes(site_id):
    access = _access(site_id, fresh=True)
    return ttl_of(access) // 60 if access else DEFAULT_MINUTES


def set_minutes(site_id, value):
    """Muda a duração do acesso. As sessões abertas ficam com o prazo novo se for mais curto. Devolve True se mudou."""
    access = _access(site_id, fresh=True)
    value = _minutes(value)
    if not access or ttl_of(access) == value * 60:
        return False
    store.execute('UPDATE dev_access SET ttl=? WHERE site_id=?', (value * 60, site_id))
    store.execute('UPDATE dev_sessions SET expires=MIN(expires, created+?) WHERE site_id=?', (value * 60, site_id))
    _forget(site_id)
    return True


def _forget(site_id=None):
    with _lock:
        if site_id is None:
            _access_cache.clear()
            _session_cache.clear()
            return
        _access_cache.pop(site_id, None)
        for token, (_, row) in list(_session_cache.items()):
            if not row or row.get('site_id') == site_id:
                _session_cache.pop(token, None)


def _access(site_id, fresh=False):
    now = time.monotonic()
    with _lock:
        hit = _access_cache.get(site_id)
    if hit and not fresh and now - hit[0] < CACHE_TTL:
        return hit[1]
    _db()
    rows = store.query('SELECT * FROM dev_access WHERE site_id=?', (site_id,))
    row = rows[0] if rows else None
    with _lock:
        if len(_access_cache) > 2000:
            _access_cache.clear()
        _access_cache[site_id] = (now, row)
    return row


def validate_password(password):
    if not isinstance(password, str) or len(password) < MIN_LEN:
        raise ValueError(f'A senha de desenvolvimento precisa de pelo menos {MIN_LEN} caracteres.')
    if len(password) > MAX_LEN:
        raise ValueError(f'A senha de desenvolvimento pode ter no máximo {MAX_LEN} caracteres.')
    if not password.strip():
        raise ValueError('A senha de desenvolvimento não pode ser só espaços.')


def set_password(site_id, password, minutes_=None):
    """Guarda o hash da senha nova. Uma versão nova invalida todas as sessões abertas com a senha anterior.
    `minutes_`: duração do acesso (None mantém a que o site já tinha, ou 1 h)."""
    validate_password(password)
    _db()
    ttl = _minutes(minutes_) * 60 if minutes_ is not None else ttl_of(_access(site_id, fresh=True))
    salt = secrets.token_hex(16)
    store.execute('INSERT OR REPLACE INTO dev_access(site_id,salt,hash,ver,updated,ttl) VALUES (?,?,?,?,?,?)',
                  (site_id, salt, store.password_hash(password, salt), secrets.token_hex(12), time.time(), ttl))
    store.execute('DELETE FROM dev_sessions WHERE site_id=?', (site_id,))
    _forget(site_id)


def configured(site_id):
    return bool(_access(site_id, fresh=True))


def disable(site_id):
    """Apaga a senha e todas as sessões (site que sai de «Em desenvolvimento», acesso desligado ou site removido)."""
    _db()
    store.execute('DELETE FROM dev_access WHERE site_id=?', (site_id,))
    store.execute('DELETE FROM dev_sessions WHERE site_id=?', (site_id,))
    _forget(site_id)


def end_sessions(site_id):
    _db()
    count = len(store.query('SELECT token FROM dev_sessions WHERE site_id=?', (site_id,)))
    store.execute('DELETE FROM dev_sessions WHERE site_id=?', (site_id,))
    _forget(site_id)
    return count


def wanted(site):
    """O site pediu acesso de desenvolvimento (está «Em desenvolvimento» com o acesso ligado)."""
    return bool(site and site.get('offline') and site.get('offline_mode') == 'soon' and site.get('dev_access'))


def active(site):
    """O acesso de desenvolvimento está a funcionar neste site: pedido no painel e com senha definida."""
    return wanted(site) and bool(_access(site['id']))


# ---------------------------------------------------------------- chave partilhada com o Nginx
def key():
    if _key['value']:
        return _key['value']
    path = store.DATA / 'devaccess.key'
    with _lock:
        if not path.is_file():
            value = secrets.token_hex(32)
            temporary = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
            temporary.write_text(value, encoding='utf-8')
            if os.name != 'nt':
                temporary.chmod(0o600)
            os.replace(temporary, path)
        value = path.read_text(encoding='utf-8').strip()
        if not re.fullmatch(r'[0-9a-f]{64}', value):
            raise RuntimeError('Chave do acesso de desenvolvimento inválida (data/devaccess.key).')
        _key['value'] = value
    return value


def write_nginx_key():
    """O ficheiro que o Nginx inclui nas rotas do acesso de desenvolvimento (só root o lê). Devolve True se mudou."""
    if not system.LINUX:
        return False
    text = f'# Managed by XDC Control: chave do acesso de desenvolvimento (não partilhar).\nproxy_set_header X-XDC-Dev-Key "{key()}";\n'
    KEY_INC.parent.mkdir(parents=True, exist_ok=True)
    if KEY_INC.is_file() and KEY_INC.read_text() == text:
        return False
    temporary = KEY_INC.with_name(f'.{KEY_INC.name}.{os.getpid()}.tmp')
    temporary.write_text(text, encoding='utf-8')
    temporary.chmod(0o600)
    os.replace(temporary, KEY_INC)
    return True


def nginx_block(site):
    """As rotas do acesso de desenvolvimento dentro do ficheiro incluído do site (`offline.snippet`)."""
    upstream = f'http://127.0.0.1:{PANEL_PORT}/api/devaccess'
    # só passam estes cabeçalhos: nada do que o visitante mande (X-Forwarded-For, CF-Connecting-IP, cookies do painel…) chega ao painel
    common = f'''    proxy_http_version 1.1;
    proxy_pass_request_headers off;
    proxy_set_header Origin $http_origin;
    proxy_set_header Content-Type $content_type;
    proxy_set_header User-Agent $http_user_agent;
    proxy_set_header X-XDC-Dev-Site {site['id']};
    proxy_set_header X-XDC-Dev-Host $host;
    proxy_set_header X-XDC-Dev-IP $remote_addr;
    proxy_set_header X-XDC-Dev-CF $http_cf_connecting_ip;
    proxy_set_header X-XDC-Dev-Proto $scheme;
    proxy_set_header X-XDC-Dev-Fwd-Proto $http_x_forwarded_proto;
    proxy_set_header X-XDC-Dev-Cookie $http_cookie;
    include {KEY_INC.as_posix()};
    proxy_connect_timeout 5s;
    proxy_read_timeout 15s;'''
    headers = '''    add_header Cache-Control "no-store" always;
    add_header X-Robots-Tag "noindex" always;
    add_header X-Content-Type-Options nosniff always;
    add_header Referrer-Policy no-referrer always;'''
    return f'''# acesso de desenvolvimento (só quem tem a senha deste site; ver server/devaccess.py)
location = {PREFIX}/login {{
    auth_request off;
    limit_except POST {{ deny all; }}
    client_max_body_size 2k;
{common}
    proxy_pass {upstream}/login;
{headers}
}}
location = {PREFIX}/logout {{
    auth_request off;
    proxy_pass_request_body off;
    proxy_set_header Content-Length "";
{common}
    proxy_pass {upstream}/logout;
{headers}
}}
location = {PREFIX}/enter {{
    auth_request off;
    limit_except GET {{ deny all; }}
    proxy_pass_request_body off;
    proxy_set_header Content-Length "";
{common}
    proxy_pass {upstream}/enter;
{headers}
}}
location = {PREFIX}/check {{
    internal;
    auth_request off;
    if ($http_cookie !~ "{NGINX_COOKIE}") {{ return 204; }}
    proxy_pass_request_body off;
    proxy_set_header Content-Length "";
{common}
    proxy_pass {upstream}/check;
}}
'''


# ---------------------------------------------------------------- pedidos que vêm do Nginx
def _gateway(request):
    """Só o Nginx desta máquina, com a chave secreta. Tudo o resto recebe 404 (como se a rota não existisse)."""
    peer = request.client.host if request.client else ''
    try:
        local = ipaddress.ip_address(peer.split('%')[0]).is_loopback
    except ValueError:
        local = peer == 'testclient'
    if not local or not hmac.compare_digest(request.headers.get('x-xdc-dev-key', '').encode(), key().encode()):
        raise HTTPException(404, 'Not Found')
    site_id = request.headers.get('x-xdc-dev-site', '')
    return store.site(site_id) if SITE_ID.fullmatch(site_id) else None


def _client_ip(request):
    try:
        ip = ipaddress.ip_address(request.headers.get('x-xdc-dev-ip', ''))
    except ValueError:
        return 'desconhecido'
    if ip.is_loopback:                                   # Cloudflare Tunnel: o cloudflared liga-se ao Nginx desta máquina
        try:
            return str(ipaddress.ip_address(request.headers.get('x-xdc-dev-cf', '').strip()))
        except ValueError:
            pass
    return str(ip)


def _agent(request):
    return hashlib.sha256(request.headers.get('user-agent', '').encode()).hexdigest()[:32]


def _token(request):
    match = TOKEN_RE.search(request.headers.get('x-xdc-dev-cookie', ''))
    return match[1] if match else None


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def _recent(entry, now):
    return [t for t in entry if now - t < WINDOW]


def _blocked(ip, site_id):
    """Segundos até poder tentar outra vez (0 = pode)."""
    now = time.time()
    with _lock:
        waits = []
        for name, limit in ((('ip', site_id, ip), IP_FAILS), (('site', site_id), SITE_FAILS)):
            hits = _recent(_fails.get(name, []), now)
            _fails[name] = hits
            if len(hits) >= limit:
                waits.append(WINDOW - (now - hits[-limit]))
        return max(waits, default=0)


def _failed(ip, site_id):
    now = time.time()
    with _lock:
        if len(_fails) > 10000:
            _fails.clear()
        for name in (('ip', site_id, ip), ('site', site_id)):
            _fails[name] = _recent(_fails.get(name, []), now) + [now]


def _session(digest, site, agent):
    now = time.monotonic()
    with _lock:
        hit = _session_cache.get(digest)
    if hit and now - hit[0] < CACHE_TTL:
        row = hit[1]
    else:
        rows = store.query('SELECT * FROM dev_sessions WHERE token=?', (digest,))
        row = rows[0] if rows else None
        with _lock:
            if len(_session_cache) > 5000:
                _session_cache.clear()
            _session_cache[digest] = (now, row)
    access = _access(site['id'])
    wall = time.time()
    if not row or not access or row['site_id'] != site['id'] or not hmac.compare_digest(row['ver'], access['ver']) \
            or row['expires'] < wall or wall - (row['seen'] or 0) > IDLE or not hmac.compare_digest(row['agent'] or '', agent):
        return None
    if wall - (row['seen'] or 0) > 60:
        store.execute('UPDATE dev_sessions SET seen=? WHERE token=?', (wall, digest))
        row = {**row, 'seen': wall}
        with _lock:
            _session_cache[digest] = (now, row)
    return row


def _deny_check():
    return Response(status_code=401, headers={'Cache-Control': 'no-store'})


@router.get('/devaccess/check')
def check(request: Request):
    """Chamado pelo Nginx (auth_request) em cada pedido de quem traz o cookie: 204 deixa passar, 401 mostra a página."""
    site = _gateway(request)
    token = _token(request)
    if not token or not active(site):
        return _deny_check()
    _db()
    row = _session(_digest(token), site, _agent(request))
    if not row:
        return _deny_check()
    # quantos segundos faltam: o Nginx manda-os no cabeçalho `Refresh` e a página aberta volta sozinha a «Em preparação»
    left = max(1, math.ceil(row['expires'] - time.time()) + 1)
    return Response(status_code=204, headers={'Cache-Control': 'no-store', 'X-XDC-Dev-Left': str(left)})


class LoginIn(BaseModel):
    password: str = Field(..., min_length=1, max_length=MAX_LEN)


@router.post('/devaccess/login')
def login(data: LoginIn, request: Request):
    site = _gateway(request)
    if not active(site):
        raise HTTPException(404, 'Not Found')
    host = request.headers.get('x-xdc-dev-host', '').strip().lower()
    secure = request.headers.get('x-xdc-dev-proto', '') == 'https' or request.headers.get('x-xdc-dev-fwd-proto', '').strip().lower() == 'https'
    if not secure:
        raise HTTPException(403, 'O acesso de desenvolvimento só funciona por HTTPS.')
    if not host or request.headers.get('origin', '').strip().lower() != f'https://{host}':
        raise HTTPException(403, 'Origem não autorizada.')
    ip = _client_ip(request)
    wait = _blocked(ip, site['id'])
    if wait:
        raise HTTPException(429, f'Demasiadas tentativas. Tenta outra vez daqui a {max(1, math.ceil(wait / 60))} min.',
                            headers={'Retry-After': str(int(wait) + 1)})
    access = _access(site['id'], fresh=True)
    good = bool(access) and hmac.compare_digest(store.password_hash(data.password, access['salt']), access['hash'])
    if not good:
        _failed(ip, site['id'])
        time.sleep(0.35 + secrets.randbelow(500) / 1000)          # trava tentativas em série e esconde o tempo de resposta
        store.audit('site.devaccess.fail', f"{site['id']} · {ip}", actor='acesso-dev')
        raise HTTPException(401, 'Senha incorreta.')
    _db()
    token, now, ttl = secrets.token_urlsafe(32), time.time(), ttl_of(access)
    store.execute('DELETE FROM dev_sessions WHERE expires<? OR seen<?', (now, now - IDLE))
    store.execute('INSERT INTO dev_sessions(token,site_id,ver,created,expires,seen,agent,ip) VALUES (?,?,?,?,?,?,?,?)',
                  (_digest(token), site['id'], access['ver'], now, now + ttl, now, _agent(request), ip))
    _forget(site['id'])
    store.audit('site.devaccess.login', f"{site['id']} · {ip}", actor='acesso-dev')
    response = JSONResponse({'ok': True, 'minutes': ttl // 60, 'enter': f'{PREFIX}/enter'}, headers={'Cache-Control': 'no-store'})
    # o cookie morre no fim do prazo: depois disso o navegador volta a ver a página «Em preparação»
    response.set_cookie(COOKIE, token, max_age=ttl, path='/', secure=True, httponly=True, samesite='lax')
    return response


def safe_target(to):
    """Para onde ir depois de entrar: só um caminho deste domínio (nunca outro site: `//x`, `/\\x`, `https://x`)."""
    return to if isinstance(to, str) and SAFE_PATH.fullmatch(to) else '/'


@router.get('/devaccess/enter')
def enter(request: Request, to: str = '/'):
    """Depois da senha certa a página «Em preparação» vem aqui; o 303 leva o navegador para a página onde estava, já com o cookie.
    Uma navegação nova (não um reload da mesma página) garante que o navegador pede o site outra vez ao Nginx."""
    _gateway(request)
    return RedirectResponse(safe_target(to), status_code=303, headers={'Cache-Control': 'no-store'})


@router.api_route('/devaccess/logout', methods=['GET', 'POST'])
def logout(request: Request):
    site = _gateway(request)
    token = _token(request)
    if token and site:
        _db()
        store.execute('DELETE FROM dev_sessions WHERE token=? AND site_id=?', (_digest(token), site['id']))
        _forget(site['id'])
        store.audit('site.devaccess.logout', site['id'], actor='acesso-dev')
    response = RedirectResponse('/', status_code=303, headers={'Cache-Control': 'no-store'})
    response.delete_cookie(COOKIE, path='/', secure=True, httponly=True, samesite='lax')
    return response


# ---------------------------------------------------------------- painel
@router.get('/sites/{site_id}/devaccess')
def status(site_id: str):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    _db()
    access = _access(site_id, fresh=True)
    now = time.time()
    rows = store.query('SELECT created, seen, expires, ip, ver FROM dev_sessions WHERE site_id=? AND expires>? AND seen>? ORDER BY seen DESC',
                       (site_id, now, now - IDLE)) if access else []
    sessions = [{'created': r['created'], 'seen': r['seen'], 'expires': min(r['expires'], r['seen'] + IDLE), 'ip': r['ip']}
                for r in rows if r['ver'] == access['ver']]
    return {'configured': bool(access), 'enabled': wanted(site), 'active': active(site), 'updated': (access or {}).get('updated'),
            'sessions': sessions, 'trigger': 'Clicar no cadeado do canto inferior esquerdo da página.',
            'clicks': site['dev_clicks'] if isinstance(site.get('dev_clicks'), int) and 1 <= site['dev_clicks'] <= 10 else 1,
            'logout': PREFIX + '/logout', 'minutes': ttl_of(access) // 60 if access else DEFAULT_MINUTES, 'options': list(MINUTES),
            'idle_hours': IDLE // 3600}


@router.delete('/sites/{site_id}/devaccess/sessions')
def revoke(site_id: str):
    if not store.site(site_id):
        raise HTTPException(404, 'Site não encontrado.')
    ended = end_sessions(site_id)
    store.audit('site.devaccess.revoke', f'{site_id} · {ended}')
    return {'ok': True, 'ended': ended}
