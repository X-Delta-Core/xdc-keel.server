# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:4a3110fd1b2e86e0 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Vários administradores, permissões por função e autenticação em dois passos (TOTP, RFC 6238).

Funções:
  admin     tudo, incluindo utilizadores, definições, firewall, segredos e atualizações do painel;
  operator  operações do dia a dia (deploys, serviços, bases de dados, containers, domínios), sem as áreas de administração;
  viewer    só leitura.
Os segredos TOTP são cifrados em repouso (vault.py); os códigos de recuperação guardam-se só como hash."""
import base64
import hashlib
import hmac
import secrets
import struct
import threading
import time
import urllib.parse

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import store, vault

router = APIRouter(prefix='/api')
ROLES = ('admin', 'operator', 'viewer')
# Caminhos que só um administrador pode alterar (pedidos de escrita).
ADMIN_ONLY = ('/api/ops', '/api/power', '/api/terminal', '/api/files/server', '/api/users', '/api/settings', '/api/branding', '/api/screen', '/api/panel', '/api/git/credentials', '/api/git/oauth', '/api/cloudflare', '/api/tunnel', '/api/projectdb', '/api/dbhub', '/api/runtimes',
              '/api/firewall', '/api/fail2ban', '/api/alerts', '/api/backup/', '/api/proxy/', '/api/tuning', '/api/netquality', '/api/netfo', '/api/config', '/api/sessions',
              '/api/localdns', '/api/heartbeat', '/api/ready', '/api/visits/counters', '/api/turn', '/api/privatenet', '/api/mail')
# Áreas que nem sequer se podem ler sem ser administrador (consola e ficheiros do servidor).
ADMIN_READ = ('/api/terminal', '/api/power', '/api/netfo', '/api/files/server', '/api/ops', '/api/panel/snapshots', '/api/audit/export', '/api/dbhub/export',
              '/api/vigil/devices', '/api/vigil/pair/offer', '/api/vigil/pair/pending', '/api/vigil/tunnel', '/api/vigil/hardware', '/api/vigil/app', '/api/privatenet', '/api/mail')
# Leituras com segredos (ficheiros .env, linhas das bases de dados, configuração de serviços, dumps): vedadas a «só leitura».
VIEWER_HIDDEN = ('/api/files', '/api/db/', '/api/config', '/api/backups/')
# Escritas permitidas a qualquer função autenticada (a sua própria sessão e 2FA).
SELF_SERVICE = ('/api/auth/logout', '/api/auth/password', '/api/auth/2fa', '/api/auth/session')


def migrate(db):
    cols = {r[1] for r in db.execute('PRAGMA table_info(users)')}
    for name, kind in [('role', "TEXT DEFAULT 'admin'"), ('totp_secret', 'TEXT'), ('totp_enabled', 'INTEGER DEFAULT 0'),
                       ('recovery', 'TEXT'), ('created', 'REAL'), ('last_login', 'REAL'), ('totp_last', 'INTEGER DEFAULT 0')]:
        if name not in cols:
            db.execute(f'ALTER TABLE users ADD COLUMN {name} {kind}')
    scols = {r[1] for r in db.execute('PRAGMA table_info(sessions)')}
    if 'user_id' not in scols:
        db.execute('ALTER TABLE sessions ADD COLUMN user_id INTEGER')


# ---------------------------------------------------------------- TOTP
def totp_code(secret_b32, at=None, step=30, digits=6):
    key = base64.b32decode(secret_b32 + '=' * (-len(secret_b32) % 8), casefold=True)
    counter = int((at if at is not None else time.time()) // step)
    digest = hmac.new(key, struct.pack('>Q', counter), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return str((struct.unpack('>I', digest[offset:offset + 4])[0] & 0x7FFFFFFF) % 10 ** digits).zfill(digits)


def totp_step(secret_b32, code, window=1):
    """O passo de 30 s em que o código é válido, ou None."""
    code = ''.join(ch for ch in str(code) if ch.isdigit())
    if len(code) != 6:
        return None
    now = time.time()
    for drift in range(-window, window + 1):
        if hmac.compare_digest(totp_code(secret_b32, now + drift * 30), code):
            return int((now + drift * 30) // 30)
    return None


def totp_verify(secret_b32, code, window=1):
    return totp_step(secret_b32, code, window) is not None


def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode().rstrip('=')


def otpauth_uri(username, secret, issuer=None):
    if issuer is None:
        from . import panel
        issuer = panel.brand_name()
    label = urllib.parse.quote(f'{issuer}:{username}')
    return f'otpauth://totp/{label}?secret={secret}&issuer={urllib.parse.quote(issuer)}&algorithm=SHA1&digits=6&period=30'


def _hash_code(code):
    return hashlib.sha256(code.strip().lower().encode()).hexdigest()


def new_recovery_codes(n=8):
    codes = [f'{secrets.token_hex(2)}-{secrets.token_hex(2)}-{secrets.token_hex(2)}' for _ in range(n)]
    return codes, [_hash_code(c) for c in codes]


def verify_second_factor(user, code):
    """Aceita o código TOTP ou um código de recuperação (que é consumido)."""
    if not user.get('totp_enabled'):
        return True
    code = (code or '').strip()
    if not code:
        return False
    secret = vault.unseal(user['totp_secret'])
    step = totp_step(secret, code)
    if step is not None:
        # cada código serve uma só vez: quem o vir no ecrã ou o intercetar não o pode voltar a usar nos 90 s em que ainda é válido
        if step <= int(user.get('totp_last') or 0):
            return False
        store.execute('UPDATE users SET totp_last=? WHERE id=?', (step, user['id']))
        user['totp_last'] = step
        return True
    hashes = [h for h in (user.get('recovery') or '').split(',') if h]
    digest = _hash_code(code)
    if digest in hashes:
        hashes.remove(digest)
        store.execute('UPDATE users SET recovery=? WHERE id=?', (','.join(hashes), user['id']))
        store.audit('2fa.recovery.used', user['username'], actor=user['username'])
        return True
    return False


# ---------------------------------------------------------------- confirmações com palavra-passe
CONFIRM_LIMIT, CONFIRM_WINDOW = 8, 900
_confirm_failures = {}
_confirm_lock = threading.Lock()


def confirm_identity(user, password, otp=None):
    """Confirma a palavra-passe (e o 2FA, se `otp` não for None e a conta o tiver) antes de uma ação sensível: consola, energia,
    acesso direto, chave das cópias, desligar o 2FA. Falhas seguidas bloqueiam a conta 15 minutos: sem isto, uma sessão roubada
    servia para adivinhar a palavra-passe sem limite."""
    now = time.time()
    with _confirm_lock:
        recent = [t for t in _confirm_failures.get(user['id'], []) if now - t < CONFIRM_WINDOW]
        _confirm_failures[user['id']] = recent
        if len(recent) >= CONFIRM_LIMIT:
            raise HTTPException(429, 'Demasiadas tentativas falhadas. Aguarda 15 minutos.')
    ok = bool(password) and hmac.compare_digest(store.password_hash(password, user['salt']), user['password'])
    message = 'Palavra-passe incorreta.'
    if ok and otp is not None and user.get('totp_enabled') and not verify_second_factor(user, otp):
        ok, message = False, 'Código de verificação incorreto.'
    if not ok:
        with _confirm_lock:
            _confirm_failures.setdefault(user['id'], []).append(now)
        store.audit('confirm.failed', message, actor=user.get('username') or 'admin')
        raise HTTPException(403, message)
    with _confirm_lock:
        _confirm_failures.pop(user['id'], None)


# ---------------------------------------------------------------- permissions and current user
def user_for_token_hash(token_hash):
    rows = store.query('SELECT user_id FROM sessions WHERE token=? AND expires>?', (token_hash, time.time()))
    if not rows:
        return None
    uid = rows[0]['user_id']
    users = store.query('SELECT * FROM users WHERE id=?', (uid,)) if uid else store.query('SELECT * FROM users ORDER BY id LIMIT 1')
    if users and (users[0].get('role') or 'admin') == 'admin':
        binding = (store.setting('vigil:sessions') or {}).get(token_hash)
        if isinstance(binding, dict) and binding.get('role') == 'operator':
            return {**users[0], 'role': 'operator'}
    return users[0] if users else None


def current_user(request: Request):
    token = hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest()
    user = user_for_token_hash(token)
    if not user:
        raise HTTPException(401, 'Inicia sessão para continuar.')
    return user


def forbidden_for(role, method, path):
    """Devolve uma mensagem se `role` não pode fazer este pedido; None se for permitido."""
    if role != 'admin' and path.startswith(ADMIN_READ):
        return 'Esta área exige uma conta de administrador.'
    if method in {'GET', 'HEAD', 'OPTIONS'}:
        if path.startswith('/api/users') and role != 'admin':
            return 'Só administradores veem a lista de utilizadores.'
        if role == 'viewer' and path.startswith(VIEWER_HIDDEN):
            return 'A tua conta é só de leitura e não vê ficheiros, dados nem configurações com segredos.'
        return None
    if any(path.startswith(p) for p in SELF_SERVICE):
        return None
    if role == 'viewer':
        return 'A tua conta é só de leitura.'
    if role != 'admin' and any(path.startswith(p) for p in ADMIN_ONLY):
        return 'Esta ação exige uma conta de administrador.'
    return None


# ---------------------------------------------------------------- 2FA obrigatório (0.9)
# Política em Definições → Segurança: 'off' (por omissão, como antes), 'admins' ou 'all'. Quem a política abrange e ainda não tem
# 2FA entra, mas só consegue configurar o 2FA (e sair): o resto da API responde 403 até o segundo passo estar ativo.
TWOFA_POLICIES = ('off', 'admins', 'all')
TWOFA_REQUIRED_HELP = 'Este servidor exige verificação em dois passos. Ativa-a na tua conta para continuar.'
BEFORE_2FA = ('/api/auth/me', '/api/auth/2fa/', '/api/auth/logout', '/api/auth/status', '/api/security/2fa-policy', '/api/branding', '/api/version')


def twofa_policy():
    value = store.setting('security:require_2fa', 'off')
    return value if value in TWOFA_POLICIES else 'off'


def must_set_up_2fa(user):
    if not user or user.get('totp_enabled'):
        return False
    policy = twofa_policy()
    return policy == 'all' or (policy == 'admins' and (user.get('role') or 'admin') == 'admin')


def allowed_before_2fa(path):
    return any(path == p.rstrip('/') or path.startswith(p) for p in BEFORE_2FA)


class PolicyIn(BaseModel):
    policy: str = Field(pattern='^(off|admins|all)$')


@router.get('/security/2fa-policy')
def twofa_policy_get():
    rows = store.query('SELECT username, role, totp_enabled FROM users ORDER BY id')
    return {'policy': twofa_policy(), 'without': [r['username'] for r in rows if not r.get('totp_enabled')],
            'admins_without': [r['username'] for r in rows if not r.get('totp_enabled') and (r.get('role') or 'admin') == 'admin']}


@router.post('/security/2fa-policy')
def twofa_policy_set(data: PolicyIn, request: Request):
    user = current_user(request)
    if (user.get('role') or 'admin') != 'admin':
        raise HTTPException(403, 'Só um administrador muda esta política.')
    if data.policy != 'off' and not user.get('totp_enabled'):
        # quem liga a regra tem de cumpri-la primeiro: assim nunca se fica fora do painel por engano
        raise HTTPException(409, 'Ativa primeiro o 2FA na tua conta; depois podes exigi-lo aos outros.')
    store.set_setting('security:require_2fa', data.policy)
    store.audit('security.2fa_policy', data.policy)
    return twofa_policy_get()


# ---------------------------------------------------------------- users API
def _public(u):
    return {'id': u['id'], 'username': u['username'], 'role': u.get('role') or 'admin', 'totp_enabled': bool(u.get('totp_enabled')),
            'created': u.get('created'), 'last_login': u.get('last_login'), 'must_set_up_2fa': must_set_up_2fa(u)}


def _admins():
    return store.query("SELECT id FROM users WHERE COALESCE(role,'admin')='admin'")


@router.get('/auth/me')
def me(request: Request):
    return _public(current_user(request))


@router.get('/users')
def users_list():
    return [_public(u) for u in store.query('SELECT * FROM users ORDER BY id')]


class Confirmation(BaseModel):
    """Quem está a pedir confirma que é mesmo quem diz: com a sessão roubada não chega."""
    confirm_password: str = Field('', max_length=256)
    confirm_code: str = Field('', max_length=20)


def confirm_actor(request, data):
    """Palavra-passe (e 2FA, se o tiver) de quem pede: trocar palavras-passe, desligar o 2FA de alguém ou criar administradores
    dava a uma sessão roubada a conta para sempre."""
    actor = current_user(request)
    if not (data and data.confirm_password):
        raise HTTPException(403, 'Confirma com a tua palavra-passe.')
    confirm_identity(actor, data.confirm_password, data.confirm_code)
    return actor


class UserIn(Confirmation):
    username: str = Field(min_length=3, max_length=64, pattern=r'^[A-Za-z0-9._@-]+$')
    password: str = Field(min_length=12, max_length=256)
    role: str = 'operator'


@router.post('/users')
def user_create(data: UserIn, request: Request):
    if data.role not in ROLES:
        raise HTTPException(400, 'Função inválida.')
    if data.role == 'admin':
        confirm_actor(request, data)
    if store.query('SELECT id FROM users WHERE username=?', (data.username,)):
        raise HTTPException(409, 'Já existe um utilizador com esse nome.')
    salt = secrets.token_hex(16)
    store.execute('INSERT INTO users(username,salt,password,role,created) VALUES (?,?,?,?,?)',
                  (data.username, salt, store.password_hash(data.password, salt), data.role, time.time()))
    store.audit('user.created', f'{data.username} · {data.role}')
    return _public(store.query('SELECT * FROM users WHERE username=?', (data.username,))[0])


class UserPatch(Confirmation):
    role: str | None = None
    password: str | None = Field(None, min_length=12, max_length=256)


@router.patch('/users/{uid}')
def user_patch(uid: int, data: UserPatch, request: Request):
    target = (store.query('SELECT * FROM users WHERE id=?', (uid,)) or [None])[0]
    if not target:
        raise HTTPException(404, 'Utilizador não encontrado.')
    if data.role is not None:
        if data.role not in ROLES:
            raise HTTPException(400, 'Função inválida.')
        if (target.get('role') or 'admin') == 'admin' and data.role != 'admin' and len(_admins()) <= 1:
            raise HTTPException(409, 'Tem de existir pelo menos um administrador.')
    actor = current_user(request)
    if data.password or (data.role == 'admin' and (target.get('role') or 'admin') != 'admin'):
        confirm_actor(request, data)
    if data.role is not None:
        store.execute('UPDATE users SET role=? WHERE id=?', (data.role, uid))
    if data.password:
        salt = secrets.token_hex(16)
        store.execute('UPDATE users SET salt=?, password=? WHERE id=?', (salt, store.password_hash(data.password, salt), uid))
        # todas as sessões da conta saem, menos esta (a de quem acabou de confirmar que é o dono)
        here = hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest()
        store.execute('DELETE FROM sessions WHERE (user_id=? OR user_id IS NULL) AND token<>?', (uid, here))
    store.audit('user.updated', f"{target['username']} · {data.role or ''}{' · palavra-passe' if data.password else ''}", actor=actor['username'])
    return _public(store.query('SELECT * FROM users WHERE id=?', (uid,))[0])


@router.delete('/users/{uid}')
def user_delete(uid: int, request: Request):
    me_ = current_user(request)
    target = (store.query('SELECT * FROM users WHERE id=?', (uid,)) or [None])[0]
    if not target:
        raise HTTPException(404, 'Utilizador não encontrado.')
    if target['id'] == me_['id']:
        raise HTTPException(409, 'Não podes apagar a tua própria conta.')
    if (target.get('role') or 'admin') == 'admin' and len(_admins()) <= 1:
        raise HTTPException(409, 'Tem de existir pelo menos um administrador.')
    store.execute('DELETE FROM sessions WHERE user_id=?', (uid,))
    store.execute('DELETE FROM users WHERE id=?', (uid,))
    store.audit('user.deleted', target['username'])
    return {'ok': True}


@router.post('/users/{uid}/2fa/reset')
def user_2fa_reset(uid: int, request: Request, data: Confirmation | None = None):
    target = (store.query('SELECT * FROM users WHERE id=?', (uid,)) or [None])[0]
    if not target:
        raise HTTPException(404, 'Utilizador não encontrado.')
    actor = confirm_actor(request, data)
    store.execute('UPDATE users SET totp_secret=NULL, totp_enabled=0, recovery=NULL WHERE id=?', (uid,))
    store.audit('2fa.reset', target['username'], actor=actor['username'])
    return {'ok': True}


# ---------------------------------------------------------------- 2FA self-service
@router.post('/auth/2fa/setup')
def twofa_setup(request: Request):
    user = current_user(request)
    if user.get('totp_enabled'):
        raise HTTPException(409, 'O 2FA já está ativo. Desativa-o primeiro para gerar um novo segredo.')
    secret = new_secret()
    store.execute('UPDATE users SET totp_secret=?, totp_enabled=0 WHERE id=?', (vault.seal(secret), user['id']))
    from . import qr
    uri = otpauth_uri(user['username'], secret)
    return {'secret': secret, 'uri': uri, 'qr': qr.data_uri(uri)}   # o QR é gerado aqui: o segredo nunca sai para serviços externos


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=20)


@router.post('/auth/2fa/enable')
def twofa_enable(data: CodeIn, request: Request):
    user = current_user(request)
    if user.get('totp_enabled') or not user.get('totp_secret'):
        raise HTTPException(409, 'Gera primeiro um segredo 2FA.')
    if not totp_verify(vault.unseal(user['totp_secret']), data.code):
        raise HTTPException(400, 'Código incorreto. Confirma a hora do dispositivo e tenta de novo.')
    codes, hashes = new_recovery_codes()
    store.execute('UPDATE users SET totp_enabled=1, recovery=? WHERE id=?', (','.join(hashes), user['id']))
    store.audit('2fa.enabled', user['username'])
    return {'ok': True, 'recovery_codes': codes}


class DisableIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    code: str = Field(min_length=6, max_length=20)


@router.post('/auth/2fa/disable')
def twofa_disable(data: DisableIn, request: Request):
    user = current_user(request)
    confirm_identity(user, data.password, data.code)
    store.execute('UPDATE users SET totp_secret=NULL, totp_enabled=0, recovery=NULL WHERE id=?', (user['id'],))
    store.audit('2fa.disabled', user['username'], actor=user['username'])
    return {'ok': True}
