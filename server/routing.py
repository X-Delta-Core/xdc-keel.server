# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:541f7c659798487b - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Encaminhar um domínio para uma aplicação, seja qual for o proxy do servidor, e ver para onde aponta o DNS.

Dois motores: o Nginx do sistema (o painel escreve o virtual host) ou o Nginx Proxy Manager que já exista
(o painel fala com a API dele, com a conta que o administrador ligar; a configuração continua visível lá)."""
import ipaddress
import json
import re
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import psutil
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import deploy, discovery, nginx, store, system

router = APIRouter(prefix='/api')
_tokens = {'value': None, 'until': 0.0, 'key': None}
_dns_cache = {}
_lock = threading.Lock()
CLOUDFLARE = [ipaddress.ip_network(n) for n in ('103.21.244.0/22', '103.22.200.0/22', '103.31.4.0/22', '104.16.0.0/13', '104.24.0.0/14', '108.162.192.0/18',
                                                  '131.0.72.0/22', '141.101.64.0/18', '162.158.0.0/15', '172.64.0.0/13', '173.245.48.0/20', '188.114.96.0/20',
                                                  '190.93.240.0/20', '197.234.240.0/22', '198.41.128.0/17', '2400:cb00::/32', '2606:4700::/32', '2803:f800::/32',
                                                  '2405:b500::/32', '2405:8100::/32', '2a06:98c0::/29', '2c0f:f248::/32')]


def _core():
    from . import app
    return app


def _features():
    from . import features
    return features


def lan_ip():
    """Endereço IPv4 do servidor na rede local (nunca o de uma interface do Docker)."""
    for a in system.host().get('addresses', []):
        if re.match(r'(lo|docker|br-|veth|virbr|tailscale|wg)', a.get('interface', '')):
            continue
        try:
            ip = ipaddress.ip_address(a['address'].split('%')[0])
        except ValueError:
            continue
        if ip.version == 4 and not ip.is_loopback and not ip.is_link_local:
            return str(ip)
    return None


# ---------------------------------------------------------------- DNS
def classify(answers, public, local):
    if answers is None:
        return 'unknown'
    if not answers:
        return 'missing'
    if any(a in public for a in answers):
        return 'here'
    if any(a in local for a in answers):
        return 'lan'
    try:
        if all(any(ipaddress.ip_address(a) in net for net in CLOUDFLARE) for a in answers):
            return 'cloudflare'
    except ValueError:
        return 'unknown'
    return 'elsewhere'


def resolve(name):
    features = _features()
    url = features.RESOLVERS[0][2]
    v4, v6 = features._doh(url, name, 'A'), features._doh(url, name, 'AAAA')
    return None if v4 is None and v6 is None else (v4 or []) + (v6 or [])


def dns_status(domains):
    public = set(_features().server_ips())
    local = {a['address'].split('%')[0] for a in system.host().get('addresses', [])}
    now = time.time()

    def one(name):
        cached = _dns_cache.get(name)
        if cached and now - cached[0] < 300:
            answers = cached[1]
        else:
            answers = resolve(name)
            if answers is not None:
                _dns_cache[name] = (now, answers)
        return name, {'status': classify(answers, public, local), 'answers': answers or []}

    if len(_dns_cache) > 600:
        _dns_cache.clear()
    with ThreadPoolExecutor(8) as pool:
        return {'results': dict(pool.map(one, domains)), 'server_ips': sorted(public)}


class DnsIn(BaseModel):
    domains: list[str] = Field(max_length=80)


@router.post('/dns/check')
def dns_check(data: DnsIn):
    return dns_status(list(dict.fromkeys(d.lower() for d in data.domains if deploy.DOMAIN.fullmatch(d.lower()))))


# ---------------------------------------------------------------- Nginx Proxy Manager
def connection():
    saved = store.setting('npm:connection') or {}
    return {**saved, 'password': store.setting('npm:password', '')} if saved else None


def detected_npm():
    return next((p for p in discovery.snapshot()['proxies'] if p['label'] == 'Nginx Proxy Manager'), None)


def default_url(proxy):
    admin = (proxy or {}).get('admin')
    if not admin:
        return 'http://127.0.0.1:81'
    host = '127.0.0.1' if admin['ip'] in ('0.0.0.0', '::', '127.0.0.1') else admin['ip']
    return f"http://{host}:{admin['port']}"


def transport(method, url, **kwargs):
    """Os testes substituem-no."""
    return httpx.request(method, url, timeout=kwargs.pop('timeout', 30), **kwargs)


def call(method, path, conn=None, body=None, timeout=30):
    conn = conn or connection()
    if not conn:
        raise HTTPException(409, 'Liga primeiro o Nginx Proxy Manager.')
    key = (conn['url'], conn['email'], conn['password'])
    try:
        with _lock:
            if _tokens['key'] != key or time.time() > _tokens['until']:
                r = transport('POST', conn['url'] + '/api/tokens', json={'identity': conn['email'], 'secret': conn['password']})
                if r.status_code != 200 or 'token' not in r.json():
                    raise HTTPException(401 if False else 400, 'O Nginx Proxy Manager recusou a conta: confirma o email e a palavra-passe (contas com 2FA não são suportadas).')
                _tokens.update(key=key, value=r.json()['token'], until=time.time() + 600)
        r = transport(method, conn['url'] + path, headers={'Authorization': 'Bearer ' + _tokens['value']}, json=body, timeout=timeout)
        data = r.json() if r.content else {}
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(502, f'Sem resposta do Nginx Proxy Manager em {conn["url"]}: {exc.__class__.__name__}')
    if r.status_code >= 400:
        message = (data.get('error') or {}).get('message') if isinstance(data, dict) else None
        raise HTTPException(502, 'O Nginx Proxy Manager recusou o pedido: ' + (message or f'HTTP {r.status_code}'))
    return data


class NpmIn(BaseModel):
    url: str = Field(max_length=200)
    email: str = Field(min_length=3, max_length=200)
    password: str = Field(min_length=1, max_length=200)


@router.get('/proxy/npm')
def npm_state():
    proxy, conn = detected_npm(), connection()
    return {'detected': bool(proxy), 'running': bool(proxy and proxy['running']), 'connected': bool(conn), 'url': conn['url'] if conn else default_url(proxy),
            'email': conn['email'] if conn else ''}


@router.post('/proxy/npm')
def npm_connect(data: NpmIn):
    url = data.url.strip().rstrip('/')
    if not re.fullmatch(r'https?://[A-Za-z0-9.\-]+(:\d{1,5})?|https?://\[[0-9a-fA-F:]+\](:\d{1,5})?', url):
        raise HTTPException(400, 'Endereço inválido (ex.: http://127.0.0.1:81).')
    conn = {'url': url, 'email': data.email.strip(), 'password': data.password}
    call('GET', '/api/nginx/proxy-hosts', conn)
    store.set_setting('npm:connection', {'url': url, 'email': conn['email']})
    store.set_setting('npm:password', data.password)
    store.audit('proxy.npm.connect', url)
    return npm_state()


@router.post('/proxy/npm/disconnect')
def npm_disconnect():
    store.set_setting('npm:connection', None)
    store.set_setting('npm:password', None)
    _tokens.update(key=None, value=None, until=0)
    store.audit('proxy.npm.disconnect', '')
    return npm_state()


@router.get('/proxy/npm/hosts')
def npm_hosts():
    rows = []
    for kind, path in (('proxy', '/api/nginx/proxy-hosts'), ('redirect', '/api/nginx/redirection-hosts')):
        for h in call('GET', path):
            target = f"{h.get('forward_scheme', 'http')}://{h.get('forward_host')}:{h.get('forward_port')}" if kind == 'proxy' else h.get('forward_domain_name')
            rows.append({'id': h['id'], 'kind': kind, 'domains': h.get('domain_names', []), 'target': target, 'enabled': bool(h.get('enabled', True)),
                         'https': bool(h.get('certificate_id')), 'forced': bool(h.get('ssl_forced'))})
    return sorted(rows, key=lambda r: r['domains'][:1])


HOSTS = {'proxy': 'proxy-hosts', 'redirect': 'redirection-hosts'}


class HostOp(BaseModel):
    kind: str = Field('proxy', pattern=r'^(proxy|redirect)$')
    action: str = Field(pattern=r'^(enable|disable|delete)$')


@router.post('/proxy/npm/hosts/{host_id}')
def npm_host(host_id: int, data: HostOp):
    base = f'/api/nginx/{HOSTS[data.kind]}/{host_id}'
    call('DELETE', base) if data.action == 'delete' else call('POST', f'{base}/{data.action}')
    discovery.invalidate()
    store.audit('proxy.npm.' + data.action, f'{data.kind} {host_id}')
    return npm_hosts()


# ---------------------------------------------------------------- para onde se pode encaminhar
def targets():
    """Aplicações a funcionar a que um domínio pode apontar: containers (com as portas) e projetos do painel."""
    apps = []
    for app in discovery.snapshot()['apps']:
        if app['role'] == 'proxy' or app['role'] == 'database':
            continue
        for c in app['containers']:
            ports = sorted(set(c['internal']) | {p['container_port'] for p in c['published']})
            if c['state'] == 'running' and c['role'] != 'database' and ports:
                apps.append({'container': c['name'], 'app': app['name'], 'tech': c['tech'], 'ports': ports,
                             'published': {str(p['container_port']): p['port'] for p in c['published']}, 'folder': app.get('working_dir')})
    return apps


def engines():
    npm = npm_state()
    proxy = detected_npm()
    nginx_here = bool(shutil.which('nginx'))
    blocked = None if nginx_here else ('As portas 80/443 são do Nginx Proxy Manager.' if proxy else 'Instala o Nginx no catálogo de serviços.')
    return [{'id': 'npm', 'name': 'Nginx Proxy Manager', 'available': npm['connected'], 'detected': npm['detected'], 'reason': None if npm['connected'] else 'Liga a conta primeiro.'},
            {'id': 'nginx', 'name': 'Nginx do sistema', 'available': nginx_here, 'detected': nginx_here, 'reason': blocked}]


@router.get('/routes/options')
def route_options():
    system_sites = [{'id': s['id'], 'name': s['name']} for s in store.sites()]
    return {'engines': engines(), 'apps': targets(), 'sites': system_sites, 'npm': npm_state(), 'email': store.setting('acme_email', ''),
            'server_ips': _features().server_ips(), 'lan_ip': lan_ip()}


class RouteIn(BaseModel):
    domain: str = Field(max_length=253)
    engine: str = Field(pattern=r'^(npm|nginx)$')
    target: str = Field(pattern=r'^(container|port|folder|redirect)$')
    container: str = Field('', max_length=128)
    port: int | None = Field(None, ge=1, le=65535)
    path: str = Field('', max_length=300)
    url: str = Field('', max_length=500)
    https: bool = True
    websocket: bool = True
    email: str = Field('', max_length=200)


def listens_only_locally(port):
    try:
        found = [c.laddr.ip for c in psutil.net_connections('tcp') if c.status == psutil.CONN_LISTEN and c.laddr.port == port]
    except (psutil.Error, OSError):
        return False
    return bool(found) and all(ip.startswith('127.') or ip == '::1' for ip in found)


def reach_from_proxy(containers, proxy_name, data):
    """(host, porta) pelos quais o Nginx Proxy Manager, dentro do Docker, consegue chegar à aplicação."""
    proxy = next((c for c in containers if c['name'] == proxy_name), None)
    on_host = bool(proxy) and 'host' in proxy.get('networks', [])
    address = lan_ip()
    if data.target == 'port':
        if on_host:
            return '127.0.0.1', data.port
        if listens_only_locally(data.port):
            raise HTTPException(409, f'A porta {data.port} só aceita ligações de 127.0.0.1 e o proxy está num container. Põe a aplicação a escutar em 0.0.0.0 ou usa o container dela como destino.')
        if not address:
            raise HTTPException(409, 'Não encontrei o endereço do servidor na rede local.')
        return address, data.port
    app = next((c for c in containers if c['name'] == data.container), None)
    if not app or not data.port:
        raise HTTPException(404, 'Container ou porta não encontrados.')
    shared = set(app.get('networks', [])) & set((proxy or {}).get('networks', [])) - {'bridge', 'host', 'none'}
    if shared:
        return app['name'], data.port
    for p in app['published']:
        if p['container_port'] == data.port:
            if on_host:
                return '127.0.0.1', p['port']
            if p['ip'] not in ('127.0.0.1', '::1') and address:
                return (address if p['ip'] in ('0.0.0.0', '::') else p['ip']), p['port']
    network = next((n for n in (proxy or {}).get('networks', []) if n not in ('bridge', 'host', 'none')), 'REDE_DO_PROXY')
    raise HTTPException(409, f'O proxy não consegue chegar a «{data.container}»: não partilham rede e a porta não está aberta na rede. Liga-os com: docker network connect {network} {data.container}')


def local_port(containers, data):
    if data.target == 'port':
        return data.port
    app = next((c for c in containers if c['name'] == data.container), None)
    found = next((p['port'] for p in (app or {}).get('published', []) if p['container_port'] == data.port), None)
    if not found:
        raise HTTPException(409, 'Este container não publica essa porta no servidor. Publica a porta no Compose (por exemplo 127.0.0.1:8080:80) ou usa o Nginx Proxy Manager na mesma rede.')
    return found


def validate(data):
    domain = data.domain.strip().lower().rstrip('.')
    domain = re.sub(r'^https?://', '', domain).split('/')[0]
    if not deploy.DOMAIN.fullmatch(domain):
        raise HTTPException(400, 'Domínio inválido (ex.: loja.exemplo.com).')
    if data.target in ('port', 'container') and not data.port:
        raise HTTPException(400, 'Indica a porta da aplicação.')
    if data.target == 'redirect' and not re.fullmatch(r'https?://[A-Za-z0-9.-]+(:\d+)?(/[^\s"\'<>;{}]*)?', data.url):
        raise HTTPException(400, 'URL de redirecionamento inválido.')
    email = data.email.strip() or store.setting('acme_email', '')
    if data.https and not re.fullmatch(r'[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', email or ''):
        raise HTTPException(400, 'Indica um email válido para o certificado.')
    return domain, email


def npm_certificate(domain, email):
    for meta in ({'letsencrypt_email': email, 'letsencrypt_agree': True, 'dns_challenge': False}, {'dns_challenge': False}):
        try:
            return call('POST', '/api/nginx/certificates', body={'provider': 'letsencrypt', 'domain_names': [domain], 'meta': meta}, timeout=200)['id']
        except HTTPException as exc:
            if 'additional propert' not in str(exc.detail).lower():
                raise


def through_npm(data, domain, email, containers):
    if data.target == 'folder':
        raise HTTPException(409, 'O Nginx Proxy Manager só encaminha para aplicações ou redireciona. Para uma pasta, instala primeiro um servidor de ficheiros (por exemplo um site no painel).')
    if any(domain in h['domains'] for h in npm_hosts()):
        raise HTTPException(409, 'Esse domínio já existe no Nginx Proxy Manager.')
    base = {'domain_names': [domain], 'certificate_id': 0, 'ssl_forced': False, 'http2_support': False, 'block_exploits': True, 'advanced_config': '', 'meta': {}}
    if data.target == 'redirect':
        kind, body = 'redirect', {**base, 'forward_scheme': 'auto', 'forward_domain_name': re.sub(r'^https?://', '', data.url).rstrip('/'), 'forward_http_code': 301, 'preserve_path': True}
    else:
        npm = detected_npm() or {}
        host, port = reach_from_proxy(containers, npm.get('name'), data)
        kind, body = 'proxy', {**base, 'forward_scheme': 'http', 'forward_host': host, 'forward_port': port, 'allow_websocket_upgrade': data.websocket,
                               'caching_enabled': False, 'access_list_id': 0, 'locations': []}

    def perform(log):
        created = call('POST', f'/api/nginx/{HOSTS[kind]}', body=body)
        log(f"✓ {domain} → {body.get('forward_domain_name') or str(body['forward_host']) + ':' + str(body['forward_port'])} criado no Nginx Proxy Manager.")
        discovery.invalidate()
        if data.https:
            log('A pedir o certificado Let’s Encrypt (o DNS do domínio tem de apontar para este servidor)…')
            try:
                certificate = npm_certificate(domain, email)
                call('PUT', f"/api/nginx/{HOSTS[kind]}/{created['id']}", body={**body, 'certificate_id': certificate, 'ssl_forced': True, 'http2_support': True})
                log('✓ HTTPS ativo com redirecionamento automático.')
            except HTTPException as exc:
                raise RuntimeError(f'O domínio ficou ativo em HTTP, mas o certificado falhou: {exc.detail}')
            finally:
                discovery.invalidate()
    return perform


def through_nginx(data, domain, containers):
    if not shutil.which('nginx'):
        raise HTTPException(409, 'O Nginx do sistema não está instalado.')
    features = _features()
    if any(d['name'] == domain for d in features.domains_all()) or any(d['domain'] == domain and d['proxy']['kind'] != 'labels' for d in discovery.external_domains()):
        raise HTTPException(409, 'Esse domínio já está configurado neste servidor.')
    config = {'name': domain, 'zone': '', 'kind': 'subdomain', 'target': 'proxy', 'https': data.https, 'php': False, 'proxied': False, 'external': False,
              'www': False, 'status': 'pending', 'created': time.time()}
    if data.target == 'redirect':
        config.update(target='redirect', redirect=data.url)
    elif data.target == 'folder':
        from .apis import usable_folder
        try:
            config.update(target='folder', path=str(usable_folder(data.path)))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    else:
        config['port'] = local_port(containers, data)
    store.execute('INSERT INTO domains VALUES (?,?)', (domain, json.dumps(config)))

    def perform(log):
        from . import zones
        system.require_linux()
        write = lambda: nginx.write(f'xdc-sub--{domain}', nginx.server([domain], zones._body(config), f'sub-{domain}'))
        save = lambda status: store.execute('INSERT OR REPLACE INTO domains VALUES (?,?)', (domain, json.dumps({**config, 'status': status})))
        try:
            write()
        except Exception:
            save('failed')
            raise
        log('✓ Virtual host Nginx ativo.')
        from . import tunnel
        if data.https and not tunnel.covers(domain):
            try:
                if not nginx.cert_paths(domain):
                    nginx.issue([domain], data.email.strip(), log)
                write()
                log('✓ HTTPS ativo com redirecionamento automático.')
            except Exception as exc:
                save('active')
                raise RuntimeError(f'O domínio ficou ativo em HTTP, mas o certificado falhou (confirma o DNS): {exc}')
        save('active')
        discovery.invalidate()
    return perform


@router.post('/routes')
def route_create(data: RouteIn):
    system.require_linux()
    domain, email = validate(data)
    containers = discovery.inspect_containers() if shutil.which('docker') else []
    perform = through_npm(data, domain, email, containers) if data.engine == 'npm' else through_nginx(data, domain, containers)
    store.audit('domain.route', f"{domain} · {data.engine} · {data.target} {data.container or data.port or data.path or data.url}")
    return _core().enqueue(f'domain.{domain}.route', perform, unique=True)
