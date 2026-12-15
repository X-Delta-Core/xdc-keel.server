# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:d7a8201eece0bca1 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Panel settings: general preferences, branding (name, subtitle, logo), password change,
GitHub credentials and repository verification, project Git status and the panel's own
update channel (check → propose → accept/decline → apply with backup → rollback)."""
import base64
import os
import hashlib
import hmac
import re
import secrets
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from . import gitops, screen, store, system

router = APIRouter(prefix='/api')
BRAND = {'name': 'XDC Control', 'subtitle': '', 'preset': ''}
DEFAULT_PRESET = 'keel'
# Até à 0.9.3 o subtítulo de fábrica era o nome do autor. Já não há subtítulo de fábrica; quem o tinha guardado passa a ficar sem ele.
LEGACY_SUBTITLE = 'X DELTA CORE'
# Marcas prontas: ícone e logótipo completo (um para fundos escuros, outro para o tema claro) que acompanham o painel. O nome, o subtítulo
# (que pode ficar vazio) e o logótipo próprio escolhem-se em Definições → Aparência e marca.
# `accent`: a cor da marca (temas escuros e tema claro), aplicada ao painel enquanto a marca está ativa.
PRESETS = {'keel': {'name': 'Keel', 'subtitle': '', 'icon': 'keel-mark.svg', 'favicon': 'keel-mark.svg',
                    'wordmark': {}},
           'techlab': {'name': 'TechLab', 'subtitle': '', 'icon': 'tl-icon.png', 'favicon': 'tl-icon-64.png', 'wordmark': {'dark': 'techlab-dark.png', 'light': 'techlab-light.png'}},
           # Marca antiga, já não oferecida na galeria: continua aqui só para as instalações que a guardaram não perderem o ícone nem as cores.
           # O X sem fundo (ícone e favicon) seguido do nome por extenso; `touch` é o ícone com fundo que o iOS exige
           'xdeltacore': {'name': 'X Delta Core', 'subtitle': '', 'icon': 'xdc-mark.svg', 'favicon': 'xdc-mark.svg', 'touch': 'xdc-icon.png',
                          'wordmark': {'dark': 'xdeltacore-dark.svg', 'light': 'xdeltacore-light.svg'}, 'accent': {'dark': '#c9a45c', 'light': '#8a6a2c'},
                          # 0.9.1: logótipo XDC (o X, o D e o C ligados) a dourado: barra lateral aberta, monitor e entrada
                          'lockup': {'dark': 'xdc-logo-dark.png', 'light': 'xdc-logo-light.png'},
                          'joined': True}}      # o logótipo por extenso continua o símbolo («DELTA CORE» depois do X): mostram-se juntos
LOGO_TYPES = {'image/png': 'png', 'image/svg+xml': 'svg', 'image/webp': 'webp', 'image/jpeg': 'jpg'}


def _core():
    from . import app
    return app


# ---------------------------------------------------------------- general
class General(BaseModel):
    acme_email: str = Field('', max_length=200)
    session_hours: int = Field(8, ge=1, le=72)


@router.get('/settings/general')
def general_get():
    return {'acme_email': store.setting('acme_email', ''), 'session_hours': store.setting('session_hours', 8)}


@router.post('/settings/general')
def general_set(data: General):
    if data.acme_email and not re.fullmatch(r'[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', data.acme_email):
        raise HTTPException(400, 'Email inválido.')
    store.set_setting('acme_email', data.acme_email)
    store.set_setting('session_hours', data.session_hours)
    store.audit('settings.general', f'email certificados, sessão {data.session_hours} h')
    return general_get()


# ---------------------------------------------------------------- branding (public read)
LOGO_SLOTS = ('logo', 'logo2')     # logo2: logótipo secundário (página de site desligado e outras páginas públicas)
PAGE_COLOR = re.compile(r'#[0-9a-fA-F]{6}')   # cor das páginas públicas («Site offline» e «Em breve»); sem ela, a da marca


def _logo_path(slot='logo'):
    for ext in LOGO_TYPES.values():
        p = store.DATA / 'branding' / f'{slot}.{ext}'
        if p.exists():
            return p
    return None


def _brand_changed():
    """As páginas de sites desligados levam a marca embutida: refazem-se quando ela muda."""
    try:
        from . import offline
        offline.refresh_pages()
    except Exception:
        pass


def brand_name():
    """O nome da marca em uso: nos assuntos dos alertas e no autenticador de dois passos."""
    try:
        return branding()['name']
    except Exception:
        return BRAND['name']


@router.get('/branding')
def branding():
    saved = store.setting('branding', {}) or {}
    logo, second = _logo_path(), _logo_path('logo2')
    if not logo and not second and not saved.keys() & {'name', 'subtitle', 'preset'}:
        saved = {**saved, 'name': PRESETS[DEFAULT_PRESET]['name'],
                 'subtitle': PRESETS[DEFAULT_PRESET]['subtitle'], 'preset': DEFAULT_PRESET}
    b = {**BRAND, **saved}
    preset = b['preset'] if b.get('preset') in PRESETS else ''
    subtitle = '' if str(b['subtitle']).strip().upper() == LEGACY_SUBTITLE else b['subtitle']
    out = {'name': b['name'], 'subtitle': subtitle, 'preset': preset, 'logo': f'/api/branding/logo?v={int(logo.stat().st_mtime)}' if logo else None,
           'logo_secondary': f'/api/branding/logo2?v={int(second.stat().st_mtime)}' if second else None, 'icon': None, 'favicon': None, 'touch': None, 'wordmark': None, 'lockup': None, 'accent': None,
           'page_color': b.get('page_color') if PAGE_COLOR.fullmatch(b.get('page_color') or '') else None}
    if preset:
        p = PRESETS[preset]
        out.update(icon=f"/assets/brand/{p['icon']}", favicon=f"/assets/brand/{p['favicon']}", touch=f"/assets/brand/{p.get('touch') or p['icon']}", wordmark={k: f'/assets/brand/{v}' for k, v in p['wordmark'].items()} or None, accent=p.get('accent'),
                   lockup={k: f'/assets/brand/{v}' for k, v in p['lockup'].items()} if p.get('lockup') else None)
    return out


def _logo_response(slot):
    logo = _logo_path(slot)
    if not logo:
        raise HTTPException(404, 'Sem logótipo.')
    media = next(k for k, v in LOGO_TYPES.items() if v == logo.suffix[1:])
    return FileResponse(logo, media_type=media, headers={'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'", 'Cache-Control': 'public, max-age=300'})


@router.get('/branding/logo')
def branding_logo():
    return _logo_response('logo')


@router.get('/branding/logo2')
def branding_logo_secondary():
    return _logo_response('logo2')


class BrandIn(BaseModel):
    name: str = Field(min_length=1, max_length=28)
    subtitle: str | None = Field(None, max_length=32)      # None = não mexer; '' = sem subtítulo


@router.post('/branding')
def branding_set(data: BrandIn):
    saved = dict(store.setting('branding', {}) or {})
    saved['name'] = data.name.strip()
    if data.subtitle is not None:
        saved['subtitle'] = data.subtitle.strip()
    store.set_setting('branding', saved)
    store.audit('branding.updated', f"{saved['name']} · {saved.get('subtitle', BRAND['subtitle'])}")
    _brand_changed()
    return branding()


class PresetIn(BaseModel):
    preset: str = ''        # '' volta à marca original


@router.post('/branding/preset')
def branding_preset(data: PresetIn):
    if data.preset and data.preset not in PRESETS:
        raise HTTPException(400, 'Marca desconhecida.')
    for ext in LOGO_TYPES.values():
        (store.DATA / 'branding' / f'logo.{ext}').unlink(missing_ok=True)
    # a cor escolhida para as páginas públicas é independente da marca: fica
    keep = {k: v for k, v in (store.setting('branding', {}) or {}).items() if k == 'page_color'}
    if data.preset:
        p = PRESETS[data.preset]
        store.set_setting('branding', {'name': p['name'], 'subtitle': p['subtitle'], 'preset': data.preset, **keep})
    else:
        store.set_setting('branding', {**BRAND, **keep})
    store.audit('branding.preset', data.preset or 'original')
    _brand_changed()
    return branding()


class PageColorIn(BaseModel):
    color: str = Field('', max_length=7)       # '' volta à cor da marca


@router.post('/branding/page-color')
def branding_page_color(data: PageColorIn):
    """Cor das páginas públicas «Site offline» e «Em breve» (título, globo, efeitos). As páginas já publicadas refazem-se."""
    color = data.color.strip().lower()
    if color and not PAGE_COLOR.fullmatch(color):
        raise HTTPException(400, 'Usa uma cor no formato #rrggbb.')
    saved = dict(store.setting('branding', {}) or {})
    if color:
        saved['page_color'] = color
    else:
        saved.pop('page_color', None)
    store.set_setting('branding', saved)
    store.audit('branding.page_color', color or 'cor da marca')
    _brand_changed()
    return branding()


@router.get('/branding/page-preview')
def branding_page_preview(mode: str = 'offline'):
    """A página pública como fica agora (para as Definições → Aparência)."""
    from fastapi.responses import HTMLResponse
    from . import offline
    body = offline.page({'id': 'preview', 'offline_message': ''}, preview=True, mode='soon' if mode == 'soon' else 'offline')
    return HTMLResponse(body, headers={'Content-Security-Policy': offline.PREVIEW_CSP, 'Cache-Control': 'no-store'})


class LogoIn(BaseModel):
    data: str = Field(max_length=400_000)


@router.post('/branding/logo')
def branding_logo_set(data: LogoIn):
    return _logo_save('logo', data)


@router.post('/branding/logo2')
def branding_logo_secondary_set(data: LogoIn):
    return _logo_save('logo2', data)


def _logo_save(slot, data):
    m = re.fullmatch(r'data:(image/(?:png|svg\+xml|webp|jpeg));base64,([A-Za-z0-9+/=]+)', data.data)
    if not m:
        raise HTTPException(400, 'Usa uma imagem PNG, SVG, WebP ou JPEG.')
    raw = base64.b64decode(m[2])
    if len(raw) > 256 * 1024:
        raise HTTPException(413, 'O logótipo deve ter no máximo 256 KB.')
    if m[1] == 'image/svg+xml':
        text = raw.decode('utf8', errors='replace').lower()
        if re.search(r'<script|\bon\w+\s*=|javascript:|<foreignobject|<iframe|<embed|xlink:href\s*=\s*["\']?(?!#)|href\s*=\s*["\']?(?:https?:|//)', text):
            raise HTTPException(400, 'SVG recusado: contém scripts, eventos ou referências externas.')
    elif not (raw[:8] == b'\x89PNG\r\n\x1a\n' or raw[:3] == b'\xff\xd8\xff' or (raw[:4] == b'RIFF' and raw[8:12] == b'WEBP')):
        raise HTTPException(400, 'O conteúdo não corresponde ao tipo de imagem.')
    before = branding()
    folder = store.DATA / 'branding'
    folder.mkdir(mode=0o700, exist_ok=True)
    for ext in LOGO_TYPES.values():
        (folder / f'{slot}.{ext}').unlink(missing_ok=True)
    (folder / f'{slot}.{LOGO_TYPES[m[1]]}').write_bytes(raw)
    if before['preset'] == DEFAULT_PRESET:
        saved = store.setting('branding', {}) or {}
        if not saved.keys() & {'name', 'subtitle', 'preset'}:
            store.set_setting('branding', {**saved, 'name': before['name'],
                                           'subtitle': before['subtitle'], 'preset': DEFAULT_PRESET})
    store.audit('branding.logo' if slot == 'logo' else 'branding.logo.secondary', m[1])
    _brand_changed()
    return branding()


def _logo_remove(slot):
    for ext in LOGO_TYPES.values():
        (store.DATA / 'branding' / f'{slot}.{ext}').unlink(missing_ok=True)
    store.audit('branding.logo.removed' if slot == 'logo' else 'branding.logo.secondary.removed')
    _brand_changed()
    return branding()


@router.delete('/branding/logo')
def branding_logo_delete():
    return _logo_remove('logo')


@router.delete('/branding/logo2')
def branding_logo_secondary_delete():
    return _logo_remove('logo2')


# ---------------------------------------------------------------- ecrã do monitor do servidor
class ScreenIn(BaseModel):
    theme: str = 'azul'
    lang: str = ''
    views: list[str] = Field(default_factory=lambda: list(screen.KIOSK_DEFAULT_VIEWS))
    rotate: int = Field(10, ge=5, le=120)
    page: int = Field(5, ge=3, le=30)
    margin: int = Field(0, ge=0, le=8)
    shift: bool = True
    mask_ips: bool = True
    dim_enabled: bool = True
    dim_from: str = Field('22:00', pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    dim_to: str = Field('07:00', pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    dim_level: int = Field(55, ge=20, le=100)


def _screen_online():
    import socket
    try:
        with socket.create_connection(('127.0.0.1', screen.KIOSK_PORT), timeout=1):
            return True
    except OSError:
        return False


@router.get('/screen')
def screen_get():
    """Opções do ecrã do monitor e se o serviço dele está a responder."""
    device = screen.screen_status()
    return {'config': screen.screen_config(), 'defaults': screen.DEFAULT_CONFIG, 'themes': list(screen.KIOSK_THEMES), 'views': list(screen.KIOSK_VIEWS),
            'online': _screen_online(), 'port': screen.KIOSK_PORT, 'theme_locked': bool(os.environ.get('XDC_SCREEN_THEME')), 'traffic_configured': True, 'traffic_source': 'file' if os.environ.get('XDC_SCREEN_TRAFFIC') else 'nginx','device': device, 'needs_repair': screen.needs_repair(device)}


@router.post('/screen/repair')
def screen_repair():
    """Instala o script e os pacotes do ecrã gráfico e reinicia-o (o painel corre como root; evita ter de usar sudo no servidor)."""
    system.require_linux()
    store.audit('screen.repair', '')
    return _core().enqueue('screen.repair', lambda log: screen.repair(log), unique=True)


@router.post('/screen')
def screen_set(data: ScreenIn):
    if data.views and any(v not in screen.KIOSK_VIEWS for v in data.views):
        raise HTTPException(400, 'Vista desconhecida.')
    if data.lang not in screen.KIOSK_LANGS:
        raise HTTPException(400, 'Idioma desconhecido.')
    if data.theme not in screen.KIOSK_THEMES:
        raise HTTPException(400, 'Tema desconhecido.')
    config = screen.clean_config({**data.model_dump(), 'views_version': screen.VIEWS_VERSION})   # escolha feita agora: respeitar tal e qual
    store.set_setting('screen', config)
    store.audit('screen.updated', ','.join(config['views']))
    return screen_get()


@router.get('/screen/status.json')
def screen_status():
    """Os mesmos dados que o monitor recebe, para a pré-visualização no painel (a página do monitor só escuta em 127.0.0.1)."""
    import httpx
    try:
        reply = httpx.get(f'http://127.0.0.1:{screen.KIOSK_PORT}/status.json', timeout=4, headers={'X-XDC-Preview': '1'})
        reply.raise_for_status()
    except Exception:
        raise HTTPException(503, 'O serviço do ecrã não responde. Ativa-o no servidor com: sudo xdc-screen enable')
    return Response(reply.content, media_type='application/json', headers={'Cache-Control': 'no-store'})


# ---------------------------------------------------------------- password
class PasswordIn(BaseModel):
    current: str = Field(min_length=1, max_length=256)
    new: str = Field(min_length=12, max_length=256)


@router.post('/auth/password')
def password_change(data: PasswordIn, request: Request):
    _core().throttle(request)
    token = hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest()
    from . import accounts
    users = [accounts.current_user(request)]
    if not users or not hmac.compare_digest(store.password_hash(data.current, users[0]['salt']), users[0]['password']):
        raise HTTPException(403, 'A palavra-passe atual está incorreta.')
    if data.new == data.current:
        raise HTTPException(400, 'A nova palavra-passe tem de ser diferente.')
    salt = secrets.token_hex(16)
    store.execute('UPDATE users SET salt=?, password=? WHERE id=?', (salt, store.password_hash(data.new, salt), users[0]['id']))
    store.execute('DELETE FROM sessions WHERE token<>? AND user_id IS ?', (token, users[0]['id']))
    store.audit('admin.password.changed', users[0]['username'])
    return {'ok': True}


# ---------------------------------------------------------------- GitHub
@router.get('/git/credentials')
def git_credentials():
    # A credencial das atualizações do painel (purpose = 'panel') nunca é listada nem escolhível: é interna.
    return [{**c, 'used_by': gitops.credential_usage(c['id'])} for c in gitops.credentials() if c.get('purpose') != 'panel']


class CredentialIn(BaseModel):
    label: str = Field('', max_length=60)
    token: str = Field(min_length=20, max_length=300)


@router.post('/git/credentials')
def git_credential_add(data: CredentialIn):
    try:
        return gitops.add_credential(data.label, data.token)
    except gitops.GitError as exc:
        raise HTTPException(400, str(exc))


@router.delete('/git/credentials/{cid}')
def git_credential_delete(cid: str):
    gitops.delete_credential(cid)
    return {'ok': True}


class VerifyIn(BaseModel):
    repository: str
    branch: str | None = None
    credential: str | None = None


@router.post('/git/verify')
def git_verify(data: VerifyIn):
    try:
        return gitops.verify(data.repository, data.branch or None, data.credential or None)
    except gitops.GitError as exc:
        return {'ok': False, 'reason': 'error', 'message': str(exc)}


@router.get('/sites/{site_id}/git')
def site_git(site_id: str, force: bool = False):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    return gitops.project_status('site', site, force)


# ---------------------------------------------------------------- panel updates
@router.get('/panel')
def panel_info(force: bool = False):
    st = gitops.panel_status(force)
    return {'version': _core().VERSION, 'channel': 'stable' if st['config'].get('channel') == 'stable' else st['config']['branch'],
            'data': str(store.DATA), 'update': st, 'capabilities': system.capabilities()}


class PanelConfigIn(BaseModel):
    repository: str
    branch: str = 'main'
    credential: str | None = None
    auto_check: bool = True
    auto_install: bool = False
    channel: str = Field('branch', pattern=r'^(branch|stable)$')
    interval: int = Field(5, ge=1, le=1440)
    require_verified: bool | None = None


class AccessData(BaseModel):
    tunnel_only: bool
    password: str = Field('', max_length=256)


def _bind_info():
    host = os.environ.get('XDC_BIND', '127.0.0.1')
    return host, host in {'127.0.0.1', '::1', 'localhost'}


@router.get('/panel/access')
def panel_access(request: Request):
    from . import app as core
    peer = request.client.host if request.client else ''
    host, loopback_bind = _bind_info()
    return {'tunnel_only': core.tunnel_only(), 'forced_open': os.environ.get('XDC_ALLOW_REMOTE') == '1', 'via_tunnel': core.is_loopback(peer), 'your_ip': peer,
            'bind': host, 'bind_loopback': loopback_bind, 'port': int(os.environ.get('XDC_PORT', '8095')), 'https': request.url.scheme == 'https',
            'origin': os.environ.get('XDC_ORIGIN') or '', 'secure_cookie': os.environ.get('XDC_SECURE_COOKIE') == '1'}


@router.post('/panel/access')
def panel_access_set(data: AccessData, request: Request):
    """Liga/desliga a exigência de túnel SSH. Desligar pede a palavra-passe do administrador e fica na auditoria."""
    from . import accounts, app as core
    token = hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest()
    user = accounts.user_for_token_hash(token)
    if not user:
        raise HTTPException(401, 'Inicia sessão para continuar.')
    if not data.tunnel_only:
        if not data.password:
            raise HTTPException(403, 'Palavra-passe incorreta. É necessária para permitir o acesso direto pela rede.')
        accounts.confirm_identity(user, data.password)
    store.set_setting('panel:access', {'tunnel_only': data.tunnel_only})
    core._access_cache['at'] = 0
    store.audit('panel.access', 'túnel SSH obrigatório' if data.tunnel_only else 'acesso direto permitido', actor=user['username'])
    return panel_access(request)


@router.post('/panel/config')
def panel_config_set(data: PanelConfigIn):
    gitops.parse(data.repository)
    if not gitops.BRANCH_RE.fullmatch(data.branch):
        raise HTTPException(400, 'Branch inválida.')
    config = data.model_dump()
    saved = gitops.panel_config()
    if data.require_verified is None:
        config['require_verified'] = saved['require_verified']
    previous = saved.get('credential')
    if not data.credential and previous and any(c['id'] == previous and c.get('purpose') == 'panel' for c in gitops.credentials()):
        config['credential'] = previous  # a credencial interna não se perde ao guardar o formulário
    gitops.token_for(config['credential'])
    store.set_setting('panel:update', config)
    if data.auto_install:
        store.set_setting('panel:auto-attempt', None)
    store.set_setting('panel:status', None)
    store.audit('panel.update.config', f'{data.repository}@{data.branch}')
    return gitops.panel_status(force=True)


class ShaIn(BaseModel):
    sha: str = Field(pattern=r'^[0-9a-f]{40}$')


@router.post('/panel/dismiss')
def panel_dismiss(data: ShaIn):
    store.set_setting('panel:dismissed', data.sha)
    store.audit('panel.update.declined', data.sha[:12])
    return {'ok': True}


@router.post('/panel/update')
def panel_update(data: ShaIn):
    system.require_linux()
    st = gitops.panel_status()
    if not st.get('latest') or st['latest']['sha'] != data.sha:
        raise HTTPException(409, 'Existe uma versão mais recente; revê a proposta de atualização.')
    return _core().enqueue('panel.update', lambda log: gitops.panel_apply(log, data.sha), unique=True)


class BackupIn(BaseModel):
    name: str = Field(pattern=r'^[0-9]{8}-[0-9]{6}-[A-Za-z0-9]{1,12}\.tar\.gz$')


@router.post('/panel/rollback')
def panel_rollback(data: BackupIn):
    system.require_linux()
    return _core().enqueue('panel.rollback', lambda log: gitops.panel_rollback(data.name, log))
