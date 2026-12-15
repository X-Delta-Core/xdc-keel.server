# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:7364fb7572baf3e1 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Acesso privado de um site: fora dos caminhos públicos, só responde a quem chega pelo túnel privado.

`site['private'] = {'enabled': True, 'public': ['/api'], 'home': True}`

Exemplo: a API em api.exemplo.com. Os sites e as apps continuam a usar `/api/…`, mas as páginas de operação (`/status`,
a raiz, os ficheiros da interface) só abrem a partir de:
  - 127.0.0.1 e ::1 (o próprio servidor);
  - Tailscale (100.64.0.0/10 e fd7a:115c:a1e0::/48), para quem abre o servidor pela rede privada;
  - com `home`, o IP público deste servidor: quem liga o Tailscale com este servidor como «exit node» (ou está na mesma
    rede de casa) sai para a Internet com esse IP, e é ele que a Cloudflare entrega no CF-Connecting-IP.
O endereço e os cookies ficam os mesmos (HTTPS pela Cloudflare): o login e o código 2FA da aplicação continuam a ser
pedidos depois desta verificação. Todos os outros recebem «Acesso negado» (403) do Nginx, antes de o pedido chegar à aplicação.
O IP de casa muda de vez em quando: `refresh()` corre de 5 em 5 minutos e reescreve o Nginx quando ele muda."""
import ipaddress

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import deploy, store, system

router = APIRouter(prefix='/api')
TAILNET = ('100.64.0.0/10', 'fd7a:115c:a1e0::/48')
LOCAL = ('127.0.0.1', '::1')
SUPPORTED = deploy.PROXIED
HOME_KEY = 'private:home_ip'
# A página «Acesso negado» é a mesma das páginas offline (globo, logótipo em pontos, cor e créditos da marca do painel), escrita
# em /var/lib/xdc-offline/_denied pelo offline.write_denied() e atualizada em tempo real como as outras.
DENIED_PAGE = '__xdc_denied.html'
DENIED_JSON = '__xdc_denied_brand.json'     # nome próprio: um site privado que também esteja desligado já tem /__xdc_brand.json
DENIED_DIR = '/var/lib/xdc-offline/_denied'


def _core():
    from . import app
    return app


def config(site):
    raw = site.get('private') or {}
    return {'enabled': bool(raw.get('enabled')), 'public': list(raw.get('public') or []), 'home': raw.get('home', True) is not False}


def clean(data, site):
    """Valida o pedido; os caminhos públicos seguem as regras dos «Caminhos» (/api, /api/v1…)."""
    if data.get('enabled') and site.get('runtime') not in SUPPORTED:
        raise ValueError('O acesso privado está disponível para projetos Node, Python e Docker.')
    if data.get('enabled') and site.get('access') not in ('domain', None):
        raise ValueError('O acesso privado aplica-se a projetos com domínio.')
    public, seen = [], set()
    for raw in data.get('public') or []:
        path = str(raw or '').strip().rstrip('/')
        if not deploy.ROUTE_PATH.fullmatch(path):
            raise ValueError(f'Caminho público inválido: «{path}». Usa por exemplo /api.')
        if path not in seen:
            seen.add(path)
            public.append(path)
    if len(public) > 10:
        raise ValueError('No máximo 10 caminhos públicos.')
    return {'enabled': bool(data.get('enabled')), 'public': public, 'home': data.get('home', True) is not False}


def home_ip():
    ip = store.setting(HOME_KEY)
    return ip if isinstance(ip, str) and ip else None


def sources(cfg, home=None):
    """Origens aceites, pela ordem em que ficam no Nginx."""
    out = [*LOCAL, *TAILNET]
    home = home if home is not None else (home_ip() if cfg.get('home') else None)
    if cfg.get('home') and home:
        try:
            address = ipaddress.ip_address(home)
            out.append(str(address))
        except ValueError:
            pass
    return out


def is_public(cfg, path):
    return any(path == p or path.startswith(p + '/') for p in cfg['public'])


def rules(cfg, home=None):
    """Bloco do servidor: as locations herdam o allow/deny; os caminhos públicos voltam a abrir com `allow all`."""
    allow = ''.join(f'    allow {s};\n' for s in sources(cfg, home))
    headers = ('        add_header Cache-Control "no-store" always;\n        add_header X-Robots-Tag "noindex" always;\n'
               '        add_header X-Content-Type-Options nosniff always;\n')
    return (f'    # Acesso privado (XDC Control): fora de {", ".join(cfg["public"]) or "nenhum caminho"} só o servidor, o Tailscale'
            + (' e a rede deste servidor' if cfg['home'] else '') + '\n'
            + allow + '    deny all;\n'
            + f'    error_page 403 /{DENIED_PAGE};\n'
            + f'    location = /{DENIED_PAGE} {{\n        internal;\n        allow all;\n        root {DENIED_DIR};\n        default_type text/html;\n{headers}    }}\n'
            + f'    location = /{DENIED_JSON} {{\n        allow all;\n        root {DENIED_DIR};\n        default_type application/json;\n{headers}    }}\n')


def public_locations(cfg, main_location, route_paths=()):
    """Cópia da location principal para cada caminho público, com `allow all` (os caminhos já servidos por outro projeto
    nos «Caminhos» abrem-se lá)."""
    body = main_location.split('{', 1)[1].rsplit('}', 1)[0]
    out = []
    for path in cfg['public']:
        if path in route_paths:
            continue
        inner = '\n        allow all;' + body
        out.append(f'location = {path} {{{inner}}}\n    location ^~ {path}/ {{{inner}}}')
    return '\n    '.join(out)


def open_route(location, path, cfg):
    """Uma location dos «Caminhos» dentro de um caminho público fica aberta."""
    if not cfg['enabled'] or not is_public(cfg, path):
        return location
    return location.replace(' {\n', ' {\n        allow all;\n').replace('{ return 503; }', '{ allow all; return 503; }')


# ---------------------------------------------------------------- IP de casa
def refresh(log=None):
    """IP público do servidor mudou: reescreve o Nginx dos sites com acesso privado que aceitam a rede de casa."""
    from . import features
    current = features.external_ip()
    if not current or current == home_ip():
        return False
    store.set_setting(HOME_KEY, current)
    for site in store.sites():
        cfg = config(site)
        if cfg['enabled'] and cfg['home'] and site.get('deployed_at') and not site.get('offline'):
            try:
                deploy.rewrite_nginx(site)
                if log:
                    log(f"Acesso privado de «{site['id']}»: IP de casa atualizado para {current}.")
            except Exception as exc:
                if log:
                    log(f"Aviso: não consegui atualizar o acesso privado de «{site['id']}» ({exc}).")
    return True


# ---------------------------------------------------------------- API
class PrivateIn(BaseModel):
    enabled: bool = False
    public: list[str] = Field(default_factory=list, max_length=10)
    home: bool = True


def _site(site_id):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    return site


@router.get('/sites/{site_id}/private')
def private_view(site_id: str):
    site = _site(site_id)
    cfg = config(site)
    from . import features
    home = home_ip() or (features.external_ip() if system.LINUX else None)
    return {**cfg, 'supported': site.get('runtime') in SUPPORTED and site.get('access') in ('domain', None), 'home_ip': home,
            'sources': sources({**cfg, 'home': cfg['home']}, home), 'routes': [r['path'] for r in site.get('routes') or []]}


@router.post('/sites/{site_id}/private')
def private_save(site_id: str, data: PrivateIn):
    with _core().operation_lock:
        site = _site(site_id)
        try:
            cfg = clean(data.model_dump(), site)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        if cfg['enabled'] and cfg['home'] and not home_ip():
            from . import features
            found = features.external_ip()
            if found:
                store.set_setting(HOME_KEY, found)
        site['private'] = cfg
        store.save_site(site)
    store.audit('site.private', f"{site_id} · {'ligado' if cfg['enabled'] else 'desligado'} · públicos: {', '.join(cfg['public']) or 'nenhum'}"
                + (' · rede de casa' if cfg['enabled'] and cfg['home'] else ''))
    if not site.get('deployed_at') or not system.LINUX:          # por publicar (ou painel de desenvolvimento): entra no próximo deploy
        return {'ok': True, 'private': cfg, 'applied': False}

    def apply(log):
        if cfg['enabled']:
            from . import offline
            offline.write_denied()              # a página «Acesso negado» tem de existir antes de o Nginx a referir
        deploy.rewrite_nginx(store.site(site_id) or site)
        if cfg['enabled']:
            log('Acesso privado ligado. Públicos: ' + (', '.join(cfg['public']) or 'nenhum caminho') + '. Origens aceites: '
                + ', '.join(sources(cfg)) + '.')
        else:
            log('Acesso privado desligado: o domínio volta a responder a todos.')
    return {'ok': True, 'private': cfg, 'applied': True, **_core().enqueue(f'site.{site_id}.private', apply, unique=True)}
