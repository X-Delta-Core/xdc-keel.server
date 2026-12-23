# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:3c0ace387fbacc23 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Main domains and one-click subdomains (Hostinger-style).

A main domain (e.g. exemplo.pt) is connected once:
  * Cloudflare mode — the panel holds a zone-scoped API token and creates/removes the DNS
    records itself (optionally a single wildcard *.domain record);
  * Wildcard mode — the owner creates `*.domain A <server IP>` once at any registrar; the panel
    verifies it with public resolvers and never needs DNS access again.
After that, creating `loja.exemplo.pt` is one step: DNS (if needed) → folder or target →
Nginx vhost → HTTPS certificate, all inside one queued, audited job."""
import hashlib
import json
import re
import secrets
import shutil
import time
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import deploy, nginx, store, system

router = APIRouter(prefix='/api')
WWW_ROOT = Path(__import__('os').environ.get('XDC_WWW', '/srv/xdc/www'))
CF = 'https://api.cloudflare.com/client/v4'
LABEL = re.compile(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.){0,3}[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
TARGETS = {'folder', 'site', 'proxy', 'redirect'}


def _core():
    from . import app
    return app


def _features():
    from . import features
    return features


def zones_all():
    return [json.loads(r['config']) for r in store.query('SELECT config FROM zones ORDER BY name')]


def get_zone(name):
    z = next((z for z in zones_all() if z['name'] == name), None)
    if not z:
        raise HTTPException(404, 'Domínio principal não encontrado.')
    return z


def save_zone(z):
    store.execute('INSERT OR REPLACE INTO zones VALUES (?,?)', (z['name'], json.dumps(z)))


def subdomains(zone=None):
    rows = [json.loads(r['config']) for r in store.query('SELECT config FROM domains ORDER BY name')]
    return [d for d in rows if d.get('kind') == 'subdomain' and (zone is None or d.get('zone') == zone)]


def cf(method, path, token, **kwargs):
    try:
        r = httpx.request(method, CF + path, headers={'Authorization': 'Bearer ' + token}, timeout=20, **kwargs)
        payload = r.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ValueError('Sem ligação à Cloudflare: ' + exc.__class__.__name__) from exc
    if not r.is_success or not payload.get('success'):
        errors = '; '.join(e.get('message', '') for e in payload.get('errors', [])) or f'HTTP {r.status_code}'
        raise ValueError('A Cloudflare recusou o pedido: ' + errors)
    return payload['result']


def _wildcard_ok(name):
    probe = f'xdc-{secrets.token_hex(4)}.{name}'
    answers = _features()._doh(_features().RESOLVERS[0][2], probe, 'A') or []
    ips = set(_features().server_ips())
    return {'probe': probe, 'answers': answers, 'ok': bool(answers) and bool(ips) and set(answers) <= ips}


class ZoneIn(BaseModel):
    name: str
    mode: str = 'cloudflare'
    token: str = ''
    proxied: bool = False


@router.get('/zones')
def zones_list():
    subs = subdomains()
    names = [d['name'] for d in _features().domains_all()]
    return {'zones': [{**z, 'subdomains': sum(1 for s in subs if s.get('zone') == z['name']),
                       'in_use': sum(1 for n in names if n.endswith('.' + z['name']) and n != 'www.' + z['name'])} for z in zones_all()],
            'server_ips': _features().server_ips(), 'www_root': str(WWW_ROOT), 'reach': _features().reachability()}


@router.post('/zones')
def zone_create(data: ZoneIn):
    name = data.name.strip().lower().removeprefix('www.')
    if not deploy.DOMAIN.fullmatch(name):
        raise HTTPException(400, 'Domínio inválido (ex.: exemplo.pt).')
    if any(z['name'] == name for z in zones_all()):
        raise HTTPException(409, 'Este domínio já está ligado.')
    z = {'name': name, 'mode': data.mode, 'created': time.time(), 'proxied': data.proxied, 'wildcard': False}
    if data.mode == 'cloudflare':
        if len(data.token.strip()) < 20:
            raise HTTPException(400, 'Indica um API Token da Cloudflare com permissão Zone:DNS:Edit para esta zona.')
        found = cf('GET', '/zones', data.token.strip(), params={'name': name})
        if not found:
            raise HTTPException(400, 'O token não vê esta zona. Confirma que o domínio está na Cloudflare e que o token inclui esta zona.')
        info = found[0]
        records = cf('GET', f"/zones/{info['id']}/dns_records", data.token.strip(), params={'name': '*.' + name, 'type': 'A'})
        z.update(zone_id=info['id'], status=info.get('status'), nameservers=info.get('name_servers', []), wildcard=bool(records))
        store.set_setting('cf:token:' + name, data.token.strip())
    elif data.mode == 'wildcard':
        check = _wildcard_ok(name)
        z.update(wildcard=check['ok'], probe=check, status='active' if check['ok'] else 'pending')
    else:
        raise HTTPException(400, 'Modo inválido.')
    save_zone(z)
    store.audit('zone.connected', f'{name} · {data.mode}')
    return z


@router.get('/zones/{name}')
def zone_detail(name: str):
    z = get_zone(name)
    records, error = [], None
    if z['mode'] == 'cloudflare':
        try:
            records = cf('GET', f"/zones/{z['zone_id']}/dns_records", store.setting('cf:token:' + name, ''), params={'per_page': 200})
            records = [{k: r.get(k) for k in ['id', 'type', 'name', 'content', 'proxied', 'ttl']} for r in records]
        except ValueError as exc:
            error = str(exc)
    return {'zone': z, 'subdomains': subdomains(name), 'records': records, 'error': error, 'server_ips': _features().server_ips(), 'reach': _features().reachability()}


@router.post('/zones/{name}/check')
def zone_check(name: str):
    z = get_zone(name)
    if z['mode'] == 'wildcard':
        check = _wildcard_ok(name)
        z.update(wildcard=check['ok'], probe=check, status='active' if check['ok'] else 'pending')
    else:
        info = cf('GET', f"/zones/{z['zone_id']}", store.setting('cf:token:' + name, ''))
        recs = cf('GET', f"/zones/{z['zone_id']}/dns_records", store.setting('cf:token:' + name, ''), params={'name': '*.' + name, 'type': 'A'})
        z.update(status=info.get('status'), nameservers=info.get('name_servers', []), wildcard=bool(recs))
    z['checked'] = time.time()
    save_zone(z)
    return z


@router.post('/zones/{name}/wildcard')
def zone_wildcard(name: str):
    z = get_zone(name)
    if z['mode'] != 'cloudflare':
        raise HTTPException(400, 'No modo wildcard o registo *.domínio é criado no teu fornecedor de DNS.')
    if z.get('tunnel'):
        raise HTTPException(409, 'Este domínio já usa o Cloudflare Tunnel: o wildcard aponta para o túnel.')
    ips = [ip for ip in _features().server_ips() if ':' not in ip]
    if not ips:
        raise HTTPException(409, 'Este servidor não tem um IPv4 público. Ativa o Cloudflare Tunnel (ou define XDC_PUBLIC_IPS no panel.env).')
    cf('POST', f"/zones/{z['zone_id']}/dns_records", store.setting('cf:token:' + name, ''),
       json={'type': 'A', 'name': '*.' + name, 'content': ips[0], 'ttl': 1, 'proxied': False, 'comment': 'XDC Control wildcard'})
    z['wildcard'] = True
    save_zone(z)
    store.audit('zone.wildcard', name)
    return z


class RecordIn(BaseModel):
    name: str
    proxied: bool = False


@router.post('/zones/{name}/records')
def zone_record(name: str, data: RecordIn):
    """Point a host of this zone at the server (used when a site or API is created on a subdomain)."""
    z = get_zone(name)
    fqdn = data.name.strip().lower()
    if not fqdn.endswith('.' + name) or not deploy.DOMAIN.fullmatch(fqdn):
        raise HTTPException(400, 'O nome tem de pertencer a este domínio.')
    if z['mode'] != 'cloudflare':
        return {'ok': True, 'skipped': True, 'message': 'Coberto pelo registo wildcard.' if z.get('wildcard') else f'Cria o registo A {fqdn} no teu fornecedor de DNS.'}
    from . import tunnel
    if tunnel.covers(fqdn):
        return {'ok': True, 'skipped': True, 'message': 'Coberto pelo Cloudflare Tunnel.'}
    if z.get('wildcard') and not data.proxied:
        return {'ok': True, 'skipped': True, 'message': 'Coberto pelo registo wildcard.'}
    created = []
    for ip in _features().server_ips():
        rec = cf('POST', f"/zones/{z['zone_id']}/dns_records", store.setting('cf:token:' + name, ''),
                 json={'type': 'AAAA' if ':' in ip else 'A', 'name': fqdn, 'content': ip, 'ttl': 1, 'proxied': data.proxied, 'comment': 'XDC Control'})
        created.append(rec['id'])
    store.audit('dns.created', fqdn)
    return {'ok': True, 'records': created}


@router.delete('/zones/{name}')
def zone_delete(name: str):
    if get_zone(name).get('tunnel'):
        raise HTTPException(409, 'Desativa primeiro o Cloudflare Tunnel deste domínio.')
    if subdomains(name):
        raise HTTPException(409, 'Remove primeiro os subdomínios deste domínio.')
    store.execute('DELETE FROM zones WHERE name=?', (name,))
    store.execute('DELETE FROM settings WHERE key=?', ('cf:token:' + name,))
    store.audit('zone.removed', name)
    return {'ok': True}


class SubIn(BaseModel):
    sub: str = Field(min_length=1, max_length=120)
    target: str = 'folder'
    path: str = ''
    site: str = ''
    port: int | None = None
    redirect: str = ''
    https: bool = True
    php: bool = False
    proxied: bool = False
    primary: bool = False        # projeto ligado: passa a ser o endereço principal do projeto (em vez de IP:porta)


def linked_hosts(site_id):
    """Subdomínios criados para este projeto (os que respondem de forma estável por HTTPS)."""
    return [d['name'] for d in subdomains() if d.get('site') == site_id and d.get('status') == 'active' and d.get('https', True)]


def _php_socket():
    import glob
    socks = sorted(glob.glob('/run/php/php*-fpm.sock'))
    return socks[-1] if socks else None


def _body(d):
    check = f'    location = /.well-known/xdc-check {{ default_type text/plain; return 200 "{hashlib.sha256(d["name"].encode()).hexdigest()[:16]}"; }}\n'
    if d['target'] == 'redirect':
        return check + f"    location / {{ return 301 {d['redirect'].rstrip('/')}$request_uri; }}"
    if d['target'] == 'site' and (store.site(d['site']) or {}).get('runtime') == 'app':
        site = store.site(d['site'])
        return check + '    ' + deploy.stack.locations(site, deploy.site_path(site))
    if d['target'] == 'proxy' or (d['target'] == 'site' and (store.site(d['site']) or {}).get('runtime') in deploy.PROXIED):
        port = d['port'] if d['target'] == 'proxy' else store.site(d['site'])['port']
        return check + f'''    location / {{
        proxy_pass http://127.0.0.1:{port};
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }}'''
    if d['target'] == 'site':
        site = store.site(d['site'])
        root = f"{deploy.site_path(site).as_posix()}/current/{site['public_dir']}"
        php = site['runtime'] == 'php'
        sock = site.get('php_socket')
    else:
        root, php, sock = d['path'], d.get('php'), _php_socket()
        site = {}
    out = check + f'    root {root};\n    index index.html index.htm{" index.php" if php else ""};\n    client_max_body_size 64m;\n    location ~ /\\.(?!well-known) {{ deny all; }}\n'
    if php and sock:
        out += f'    location / {{ try_files $uri $uri/ /index.php?$query_string; }}\n    location ~ \\.php$ {{\n        try_files $uri =404;\n        include fastcgi_params;\n        fastcgi_param SCRIPT_FILENAME $realpath_root$fastcgi_script_name;\n        fastcgi_pass unix:{sock};\n    }}'
    else:
        out += f'    location / {{ {deploy.html_expires()}try_files $uri $uri/ {deploy.static_fallback(site)}; }}'
    return out


PLACEHOLDER = '''<!doctype html><html lang="pt"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{name}</title>
<style>body{{margin:0;min-height:100vh;display:grid;place-items:center;font-family:system-ui,sans-serif;background:#0b0c0f;color:#f2f4f0}}main{{text-align:center;padding:24px}}h1{{font-size:28px;margin:0 0 8px}}p{{color:#8a8f99}}</style></head>
<body><main><h1>{name}</h1><p>Subdomínio ativo. Envia os teus ficheiros para esta pasta para substituir esta página.</p></main></body></html>'''


@router.post('/zones/{name}/subdomains')
def sub_create(name: str, data: SubIn):
    z = get_zone(name)
    sub = data.sub.strip().lower().removesuffix('.' + name)
    if not LABEL.fullmatch(sub) or sub == 'www':
        raise HTTPException(400, 'Subdomínio inválido (ex.: loja, api, blog).')
    fqdn = f'{sub}.{name}'
    if z.get('tunnel') and '.' in sub:
        raise HTTPException(400, 'Com o túnel usa um só nível (ex.: loja): o certificado da Cloudflare não cobre dois.')
    taken = {d['name'] for d in _features().domains_all()} | {s['domain'] for s in store.sites() if s.get('domain')}
    if fqdn in taken:
        raise HTTPException(409, 'Este subdomínio já existe.')
    if data.target not in TARGETS:
        raise HTTPException(400, 'Destino inválido.')
    d = {'name': fqdn, 'zone': name, 'kind': 'subdomain', 'target': data.target, 'https': data.https, 'php': data.php,
         'proxied': data.proxied and z['mode'] == 'cloudflare', 'external': False, 'www': False, 'status': 'pending', 'created': time.time()}
    if data.target == 'folder':
        from .apis import usable_folder
        if data.path:
            try:
                d['path'] = str(usable_folder(data.path))
            except ValueError as exc:
                raise HTTPException(400, str(exc))
        else:
            d['path'] = str(WWW_ROOT / fqdn / 'public_html')
    elif data.target == 'site':
        if not store.site(data.site):
            raise HTTPException(400, 'Projeto inválido.')
        if store.site(data.site).get('access') == 'internal':
            raise HTTPException(409, 'Este projeto é só interno (sem endereço público). Para o publicar num subdomínio, muda primeiro o acesso dele.')
        d['site'] = data.site
    elif data.target == 'proxy':
        if not data.port or not 1 <= data.port <= 65535:
            raise HTTPException(400, 'Indica a porta local da aplicação.')
        d['port'] = data.port
    else:
        if not re.fullmatch(r'https?://[A-Za-z0-9.-]+(:\d+)?(/[^\s"\'<>]*)?', data.redirect):
            raise HTTPException(400, 'URL de redirecionamento inválido.')
        d['redirect'] = data.redirect
    store.execute('INSERT INTO domains VALUES (?,?)', (fqdn, json.dumps(d)))
    store.audit('subdomain.created', f"{fqdn} → {d['target']}")

    def publish(log):
        system.require_linux()
        if not shutil.which('nginx'):
            raise RuntimeError('Instala o Nginx no catálogo de serviços.')
        from . import tunnel
        edge = tunnel.covers(fqdn)
        if edge:
            d.update(https=True, proxied=True, tunnel=True)
        ips = _features().server_ips()
        if edge:
            log(f'DNS e HTTPS: tratados pelo Cloudflare Tunnel de {name} → sem alterações necessárias.')
        elif z['mode'] == 'cloudflare' and (not z.get('wildcard') or d['proxied']):
            if not ips:
                raise RuntimeError('Este servidor não tem um endereço público. Ativa o Cloudflare Tunnel em Domínios e SSL → o teu domínio.')
            if _features().reachability()['behind_nat']:
                log('Aviso: o servidor está atrás de um router. Sem encaminhamento das portas 80/443 (ou sem Cloudflare Tunnel) o endereço não abre de fora.')
            token = store.setting('cf:token:' + name, '')
            d['records'] = []
            for ip in ips:
                rtype = 'AAAA' if ':' in ip else 'A'
                rec = cf('POST', f"/zones/{z['zone_id']}/dns_records", token, json={'type': rtype, 'name': fqdn, 'content': ip, 'ttl': 1, 'proxied': d['proxied'], 'comment': 'XDC Control'})
                d['records'].append(rec['id'])
                log(f'DNS Cloudflare: {rtype} {fqdn} → {ip}' + (' (proxy)' if d['proxied'] else ''))
        elif z.get('wildcard'):
            log(f'DNS: coberto pelo registo *.{name} → sem alterações necessárias.')
        else:
            log(f'Aviso: cria no fornecedor de DNS o registo A {fqdn} → {", ".join(ips) or "IP do servidor"} (ou ativa o wildcard).')
        if d['target'] == 'folder':
            folder = Path(d['path'])
            if not folder.exists():
                folder.mkdir(parents=True, mode=0o755)
                (folder / 'index.html').write_text(PLACEHOLDER.format(name=fqdn))
                log(f'Pasta criada: {folder}')
        nginx.write(f'xdc-sub--{fqdn}', nginx.server([fqdn], _body(d), f'sub-{fqdn}'))
        log('Virtual host Nginx ativo.')
        if edge:
            log('✓ Online com HTTPS pela Cloudflare.')
        elif d['https'] and nginx.cert_paths(fqdn):
            nginx.write(f'xdc-sub--{fqdn}', nginx.server([fqdn], _body(d), f'sub-{fqdn}'))
            log('HTTPS ativo com o certificado wildcard do domínio (sem emitir um certificado novo).')
        elif d['https']:
            features = _features()
            for attempt in range(24):
                if features.domain_propagation(fqdn)['http_ok']:
                    break
                log('A aguardar que o DNS chegue a este servidor…' if attempt % 4 == 0 else '…')
                time.sleep(15)
            else:
                d['status'] = 'active'
                store.execute('INSERT OR REPLACE INTO domains VALUES (?,?)', (fqdn, json.dumps(d)))
                raise RuntimeError('O subdomínio está ativo em HTTP, mas o DNS ainda não chega a este servidor. Emite o certificado mais tarde em Domínios e SSL.')
            nginx.issue([fqdn], '', log)
            nginx.write(f'xdc-sub--{fqdn}', nginx.server([fqdn], _body(d), f'sub-{fqdn}'))
            log('HTTPS ativo com redirecionamento automático.')
        d['status'] = 'active'
        store.execute('INSERT OR REPLACE INTO domains VALUES (?,?)', (fqdn, json.dumps(d)))
        if data.primary and d['target'] == 'site' and edge:
            apply_primary(d['site'], fqdn, log)

    def perform(log):
        try:
            publish(log)
        except Exception:
            if d['status'] == 'pending':   # sem isto ficava «A configurar» para sempre
                d['status'] = 'failed'
                store.execute('INSERT OR REPLACE INTO domains VALUES (?,?)', (fqdn, json.dumps(d)))
            raise
    return _core().enqueue(f'domain.{fqdn}.create', perform)


def apply_primary(site_id, fqdn, log=lambda *_: None):
    """O subdomínio ligado ao projeto passa a ser o endereço do projeto: acaba o acesso por IP:porta, o vhost do
    subdomínio dá lugar ao do projeto e estatísticas, cache e domínio seguem o subdomínio."""
    from . import fwaccess, tunnel
    d = next((x for x in subdomains() if x['name'] == fqdn and x.get('site') == site_id), None)
    site = store.site(site_id)
    if not d or not site:
        raise ValueError('Este subdomínio não está ligado a este projeto.')
    if not tunnel.covers(fqdn):
        raise ValueError('Só os subdomínios entregues ao Cloudflare Tunnel podem passar a endereço principal (o HTTPS já vem da Cloudflare).')
    if site.get('access') == 'domain' and site.get('domain') == fqdn:
        return site
    cfg = {**site, 'access': 'domain', 'domain': fqdn, 'ip_port': None}
    deploy.validate(cfg)
    store.save_site(cfg)
    store.execute('DELETE FROM domains WHERE name=?', (fqdn,))
    if cfg.get('deployed_at'):
        deploy.rewrite_nginx(cfg)
        nginx.remove(f'xdc-sub--{fqdn}')
        current = store.site(site_id) or cfg
        current['fw_opened'] = fwaccess.close_site_ports(current, log, keep=fwaccess.required_ports(current))
        store.save_site(current)
    else:
        nginx.remove(f'xdc-sub--{fqdn}') if system.LINUX and system.capabilities()['privileged'] else None
    store.audit('site.access', f'{site_id} · domain · {fqdn} (subdomínio principal)')
    log(f'{fqdn} é agora o endereço principal do projeto; o acesso por IP e porta foi desligado.')
    return cfg


class PrimaryIn(BaseModel):
    domain: str


@router.post('/sites/{site_id}/primary-domain')
def site_primary(site_id: str, data: PrimaryIn):
    host = data.domain.strip().lower()
    if not store.site(site_id):
        raise HTTPException(404, 'Site não encontrado.')
    if host not in linked_hosts(site_id):
        raise HTTPException(400, 'Esse subdomínio não está ligado a este projeto.')

    def perform(log):
        apply_primary(site_id, host, log)
    return _core().enqueue(f'site.{site_id}.primary', perform)


@router.post('/zones/{name}/certificate')
def zone_wildcard_certificate(name: str):
    """Emite um certificado wildcard por DNS-01 (Cloudflare). Os subdomínios novos e existentes passam a usá-lo."""
    z = get_zone(name)
    if z['mode'] != 'cloudflare':
        raise HTTPException(400, 'O certificado wildcard por DNS-01 exige o domínio ligado no modo Cloudflare.')
    if z.get('tunnel'):
        raise HTTPException(409, 'Com o Cloudflare Tunnel o certificado é da Cloudflare: não é preciso emitir nenhum no servidor.')
    token = store.setting('cf:token:' + name, '')
    if not token:
        raise HTTPException(409, 'Token Cloudflare em falta. Volta a ligar o domínio.')

    def perform(log):
        nginx.issue_wildcard(name, token, '', log)
        z['wildcard_cert'] = {'issued': time.time(), 'name': 'wildcard.' + name}
        save_zone(z)
        for d in subdomains(name):
            if d.get('https', True):
                d['https'] = True
                nginx.write(f"xdc-sub--{d['name']}", nginx.server([d['name']], _body(d), f"sub-{d['name']}"))
                store.execute('INSERT OR REPLACE INTO domains VALUES (?,?)', (d['name'], json.dumps(d)))
                log(f"{d['name']} passou a usar o certificado wildcard.")
    store.audit('zone.wildcard_cert', name)
    return _core().enqueue(f'zone.{name}.wildcard-cert', perform)


@router.post('/domains/{fqdn}/https')
def sub_https(fqdn: str):
    d = next((x for x in subdomains() if x['name'] == fqdn), None)
    if not d:
        raise HTTPException(404, 'Subdomínio não encontrado.')

    def perform(log):
        from . import tunnel
        if tunnel.covers(fqdn):
            log('O HTTPS deste subdomínio já é feito pela Cloudflare (túnel).')
        else:
            nginx.issue([fqdn], '', log)
        d['https'] = True
        nginx.write(f'xdc-sub--{fqdn}', nginx.server([fqdn], _body(d), f'sub-{fqdn}'))
        store.execute('INSERT OR REPLACE INTO domains VALUES (?,?)', (fqdn, json.dumps(d)))
    return _core().enqueue(f'domain.{fqdn}.tls', perform)


@router.delete('/domains/{fqdn}')
def domain_delete(fqdn: str):
    rows = store.query('SELECT config FROM domains WHERE name=?', (fqdn,))
    if not rows:
        raise HTTPException(404, 'Domínio não encontrado.')
    d = json.loads(rows[0]['config'])

    def perform(log):
        if system.LINUX and system.capabilities()['privileged']:
            nginx.remove(f'xdc-sub--{fqdn}' if d.get('kind') == 'subdomain' else f"xdc-{d.get('site')}--{fqdn}")
            log('Virtual host removido.')
        if d.get('records') and d.get('zone'):
            z = next((z for z in zones_all() if z['name'] == d['zone']), None)
            if z:
                for rid in d['records']:
                    try:
                        cf('DELETE', f"/zones/{z['zone_id']}/dns_records/{rid}", store.setting('cf:token:' + z['name'], ''))
                        log(f'Registo DNS {rid} removido.')
                    except ValueError as exc:
                        log(str(exc))
        store.execute('DELETE FROM domains WHERE name=?', (fqdn,))
        if d.get('path'):
            log(f"Os ficheiros em {d['path']} foram mantidos.")
    store.audit('domain.removed', fqdn)
    return _core().enqueue(f'domain.{fqdn}.delete', perform)
