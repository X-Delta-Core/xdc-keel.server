# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:5924f4042487dbee - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Pré-visualização antes de pôr no ar: endereços temporários e publicações em staging.

Dois tipos de pré-visualização, ambos com um nome aleatório (`p-<8 caracteres>`), um virtual host próprio, `X-Robots-Tag: noindex`,
proteção opcional e prazo:
  * «link» — abre a versão publicada de um projeto que ainda não tem endereço público (por publicar num domínio, só interno,
    só por IP ou criado com o acesso «Pré-visualização»);
  * «release» — «Publicar como pré-visualização»: a release nova é construída como num deploy normal mas o `current` não muda.
    Processos Node/Python/aplicação correm num serviço temporário (`xdc-preview-<id>`) numa porta interna livre (6100–6999),
    com o mesmo ambiente e, por cima, `shared/.env.preview`; estáticos e PHP são servidos a partir da pasta da release.
    Depois: «Promover para produção» (troca o `current` para essa release, reinicia, retira a pré-visualização) ou «Descartar».

Endereço: com um domínio ligado ao Cloudflare Tunnel o nome é `p-xxxxxxxx.<domínio>`. O túnel já encaminha `*.<domínio>`
(registo CNAME e regra de ingress criados ao ativar o túnel) para o Nginx deste servidor, por isso basta o virtual host: nada a
criar nem a apagar na Cloudflare. Sem domínio com túnel usa-se um link `trycloudflare.com` (cloudflared, sem conta), que entrega
os pedidos ao Nginx com o nome interno `p-xxxxxxxx.preview.invalid`.

Proteção: «token» (o link traz um segredo; a primeira visita grava um cookie e a partir daí o site abre normalmente), «basic»
(utilizador e palavra-passe gerada, mostrada uma única vez; no servidor só fica o hash) ou nenhuma.

Uma tarefa periódica (`tick`, de minuto a minuto) retira o que expirou e o que ficou órfão (projeto eliminado): serviços,
virtual host, link trycloudflare e a release que não chegou a produção. As pré-visualizações nunca correm migrações nem tocam
na base de dados por iniciativa própria: usam o mesmo `shared/.env` (a mesma base de dados) salvo o que `shared/.env.preview` mudar."""
import base64
import copy
import hashlib
import http.client
import json
import os
import re
import secrets
import shutil
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import deploy, envfile, nginx, safefs, stack, store, system

router = APIRouter(prefix='/api')
PREFIX = 'staging:'
SLUG = re.compile(r'p-[a-z0-9]{8}')
ALPHABET = 'abcdefghijklmnopqrstuvwxyz0123456789'
LOCAL_SUFFIX = 'preview.invalid'          # nome interno (o cloudflared envia-o no Host) quando não há domínio com túnel
EXPIRY = {'24h': 86400, '7d': 7 * 86400, 'never': None}
PROTECTIONS = ('token', 'basic', 'none')
PORTS = range(6100, 7000)
AUTH_DIR = Path('/etc/nginx/xdc-preview')
UNIT_DIR = Path('/etc/systemd/system')
GATE = '/__xdc_preview/'
COOKIE = 'xdc_preview'
OVERLAY = '.env.preview'                  # variáveis só da pré-visualização (sobrepõem-se a shared/.env)
STAGED_ENV = '.env.staging'               # shared/.env + shared/.env.preview juntos, para quem lê o .env da pasta (PHP, dotenv)
USER = 'preview'
LOCKED_PAGE = ('<!doctype html><html lang="pt"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
               '<meta name="robots" content="noindex"><title>Pré-visualização privada</title><style>body{font:16px/1.5 system-ui,sans-serif;'
               'background:#0f1117;color:#e8e8ef;display:grid;place-items:center;min-height:100vh;margin:0;padding:24px}main{max-width:32rem}'
               'h1{font-size:1.3rem}p{color:#a9a9b8}</style></head><body><main><h1>Pré-visualização privada</h1><p>Este endereço só abre com o link '
               'completo que recebeste. Se já o usaste, o prazo pode ter terminado ou a pré-visualização foi retirada.</p></main></body></html>')


def _core():
    from . import app
    return app


# ---------------------------------------------------------------- registos
def records():
    out = []
    for row in store.query("SELECT key, value FROM settings WHERE key LIKE 'staging:p-%'"):
        try:
            value = json.loads(row['value'])
        except ValueError:
            continue
        if isinstance(value, dict) and SLUG.fullmatch(str(value.get('id', ''))):
            out.append(value)
    return sorted(out, key=lambda r: r.get('created') or 0)


def record(slug):
    if not SLUG.fullmatch(slug or ''):
        return None
    value = store.setting(PREFIX + slug)
    return value if isinstance(value, dict) else None


def save(rec):
    store.set_setting(PREFIX + rec['id'], rec)


def forget(slug):
    store.execute('DELETE FROM settings WHERE key=?', (PREFIX + slug,))


def token_of(rec):
    from . import vault
    return vault.unseal(rec.get('token') or '') or ''


def new_slug(taken=()):
    while True:
        slug = 'p-' + ''.join(secrets.choice(ALPHABET) for _ in range(8))
        if slug not in taken:
            return slug


def public(rec):
    """O que a API devolve: o link completo (com o segredo do token, para copiar) mas nunca a palavra-passe."""
    url = rec.get('url') or ''
    token = token_of(rec) if rec.get('protection') == 'token' else ''
    out = {k: rec.get(k) for k in ('id', 'site', 'kind', 'host', 'mode', 'zone', 'protection', 'created', 'expires', 'status', 'error', 'commit', 'health')}
    out.update(url=url, link=(url + GATE + token) if url and token else url, user=USER if rec.get('protection') == 'basic' else None,
               release=Path(rec['release']).name if rec.get('release') else None, overlay=bool(rec.get('overlay')))
    return out


# ---------------------------------------------------------------- nomes e portas
def tunnel_zones():
    from . import zones
    return [z['name'] for z in zones.zones_all() if z.get('tunnel')]


def pick_zone(site, wanted=''):
    """Domínio com túnel onde nasce o nome: o pedido, o do próprio projeto, ou o primeiro. None = link trycloudflare."""
    names = tunnel_zones()
    if wanted:
        if wanted not in names:
            raise ValueError('Esse domínio não tem o Cloudflare Tunnel ativo.')
        return wanted
    domain = (site.get('domain') or '').lower()
    for name in names:
        if domain == name or domain.endswith('.' + name):
            return name
    return names[0] if names else None


def hostname(slug, zone):
    return f'{slug}.{zone}' if zone else f'{slug}.{LOCAL_SUFFIX}'


def taken_ports():
    used = set()
    try:
        from . import apis
        used |= set(apis.used_ports())
    except Exception:
        pass
    for other in store.sites():
        used |= set(deploy.ports(other))
        used.add(other.get('ip_port'))
    for rec in records():
        used.add(rec.get('port'))
        used |= set((rec.get('ports') or {}).values())
    return {p for p in used if p}


def allocate(count, used=None):
    used = set(taken_ports() if used is None else used)
    out = []
    for port in PORTS:
        if port not in used and (not system.LINUX or not system.port_owner(port)):
            out.append(port)
            used.add(port)
            if len(out) == count:
                return out
    raise RuntimeError('Não há portas internas livres para a pré-visualização (6100–6999).')


def vhost_name(rec):
    return f"xdc-{rec['site']}--preview-{rec['id']}"


def unit_base(site_id):
    return f'xdc-preview-{site_id}'


def quick_unit(rec):
    return f"xdc-preview-tunnel-{rec['id']}"


# ---------------------------------------------------------------- Nginx
def view_of(site, rec):
    """O projeto como o Nginx da pré-visualização o vê: o nome temporário e, numa release, as portas do serviço temporário."""
    view = copy.deepcopy(site)
    view.update(access='domain', domain=rec['host'], ip_port=None, offline=False)
    view.update(rec.get('learned') or {})
    if rec['kind'] == 'release':
        if rec.get('release'):
            view['release_root'] = rec['release']      # a política (keel.json) é a da release, não a da versão no ar
        if site.get('runtime') == 'app':
            for component in view.get('components') or []:
                if component['id'] in (rec.get('ports') or {}):
                    component['port'] = rec['ports'][component['id']]
        elif rec.get('port'):
            view['port'] = rec['port']
    return view


def htpasswd_line(user, password, salt=None):
    """Formato {SSHA} que o Nginx aceita: SHA-1 com sal. A palavra-passe é aleatória e longa, por isso chega."""
    salt = salt or secrets.token_bytes(8)
    digest = hashlib.sha1(password.encode() + salt).digest()
    return f'{user}:{{SSHA}}{base64.b64encode(digest + salt).decode()}\n'


def gate(rec, now=None):
    """Bloco inserido no início do `server`: fora dos motores de busca e, se pedido, só com o link ou com palavra-passe."""
    lines = ['    # pré-visualização (XDC): fora dos motores de busca',
             '    add_header X-Robots-Tag "noindex, nofollow, noarchive" always;',
             '    location = /robots.txt { default_type text/plain; add_header X-Robots-Tag "noindex" always; return 200 "User-agent: *\\nDisallow: /\\n"; }']
    if rec.get('protection') == 'token':
        token = token_of(rec)
        if not re.fullmatch(r'[A-Za-z0-9_-]{20,64}', token):
            raise ValueError('Segredo da pré-visualização inválido.')
        left = (rec['expires'] - (now or time.time())) if rec.get('expires') else 30 * 86400
        age = max(60, int(left))
        lines += ['    # só com o link: a primeira visita grava um cookie e volta à página inicial',
                  '    set $xdc_preview_ok 0;',
                  f'    if ($cookie_{COOKIE} = "{token}") {{ set $xdc_preview_ok 1; }}',
                  f'    if ($uri = {GATE}{token}) {{ set $xdc_preview_ok 1; }}',
                  '    if ($xdc_preview_ok = 0) { return 403; }',
                  '    error_page 403 @xdc_preview_locked;',
                  f'    location = {GATE}{token} {{',
                  '        absolute_redirect off;',
                  f'        add_header Set-Cookie "{COOKIE}={token}; Path=/; Max-Age={age}; HttpOnly; Secure; SameSite=Lax" always;',
                  '        add_header Cache-Control "no-store" always;',
                  '        add_header X-Robots-Tag "noindex, nofollow" always;',
                  '        return 302 /;',
                  '    }',
                  '    location @xdc_preview_locked {',
                  '        default_type "text/html; charset=utf-8";',
                  '        add_header Cache-Control "no-store" always;',
                  '        add_header X-Robots-Tag "noindex, nofollow" always;',
                  f"        return 403 '{LOCKED_PAGE}';",
                  '    }']
    elif rec.get('protection') == 'basic':
        lines += ['    auth_basic "Pre-visualizacao";',
                  f"    auth_basic_user_file {(AUTH_DIR / (rec['id'] + '.htpasswd')).as_posix()};"]
    return '\n'.join(lines) + '\n'


def vhost_text(site, rec, now=None):
    """O virtual host do projeto (deploy.nginx_text) com o nome temporário, a pasta da release, upstreams e registos próprios."""
    text = deploy.nginx_text(view_of(site, rec))
    sid, slug = site['id'], rec['id']
    if rec['kind'] == 'release' and rec.get('release'):
        text = text.replace(f'{deploy.site_path(site).as_posix()}/current', Path(rec['release']).as_posix())
    tag = re.sub(r'[^A-Za-z0-9_]', '_', sid)
    # upstreams com outro nome: o virtual host de produção pode declarar os mesmos (rotas /api para outros projetos)
    text = re.sub(rf'(upstream |proxy_pass http://)xdc_{tag}_(\d+)', lambda m: f"{m[1]}xdc_{tag}_{slug.replace('-', '')}_{m[2]}", text)
    for kind in ('access', 'error'):
        text = text.replace(f'/var/log/nginx/xdc-{sid}.{kind}.log', f'/var/log/nginx/xdc-{sid}--preview.{kind}.log')
    expires = time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(rec['expires'])) if rec.get('expires') else 'sem prazo'
    _, _, rest = text.partition('\n')
    text = f"# Managed by XDC Control: pré-visualização {slug} de «{sid}» ({rec['kind']}, {expires}). Retirada sozinha quando expirar.\n{rest}"
    return re.sub(r'^server \{\n', lambda m: m[0] + gate(rec, now), text, count=1, flags=re.M)


def write_auth(rec, password):
    if rec.get('protection') != 'basic':
        return
    AUTH_DIR.mkdir(parents=True, exist_ok=True)
    AUTH_DIR.chmod(0o755)
    path = AUTH_DIR / f"{rec['id']}.htpasswd"
    path.write_text(htpasswd_line(USER, password))
    try:
        shutil.chown(path, 'root', 'www-data')
        path.chmod(0o640)
    except (LookupError, OSError):
        path.chmod(0o644)          # só tem o hash de uma palavra-passe aleatória


def probe(rec, password=None):
    """Pede a página inicial ao Nginx desta máquina com o nome temporário (e o cookie ou a palavra-passe). Devolve o código HTTP."""
    headers = {'Host': rec['host'], 'User-Agent': 'xdc-preview-check'}
    if rec.get('protection') == 'token':
        headers['Cookie'] = f'{COOKIE}={token_of(rec)}'
    if rec.get('protection') == 'basic' and password:
        headers['Authorization'] = 'Basic ' + base64.b64encode(f'{USER}:{password}'.encode()).decode()
    connection = http.client.HTTPConnection('127.0.0.1', 80, timeout=10)
    try:
        connection.request('GET', '/', headers=headers)
        return connection.getresponse().status
    finally:
        connection.close()


def start_quick(rec, log):
    """Sem domínio com túnel: um link trycloudflare.com que entrega os pedidos ao Nginx com o nome interno."""
    from . import tunnel
    command = tunnel.install_binary(log)
    unit = quick_unit(rec)
    (UNIT_DIR / f'{unit}.service').write_text(tunnel._unit(f"XDC pré-visualização {rec['id']} de {rec['site']}",
                                                           f"{command} tunnel --no-autoupdate --url http://127.0.0.1:80 --http-host-header {rec['host']}"))
    system.run(['systemctl', 'daemon-reload'])
    system.run(['systemctl', 'enable', unit], check=False)
    since = int(time.time()) - 1
    system.run(['systemctl', 'restart', unit])
    log('A pedir um endereço trycloudflare.com à Cloudflare (não há domínio com Cloudflare Tunnel)…')
    for _ in range(30):
        time.sleep(2)
        found = tunnel.QUICK_URL.findall(system.run(['journalctl', '-u', unit, '--since', f'@{since}', '--no-pager', '-o', 'cat'], check=False))
        if found:
            return found[-1]
    output = system.run(['journalctl', '-u', unit, '-n', '20', '--no-pager', '-o', 'cat'], check=False)
    tunnel.stop_service(unit)
    raise RuntimeError('A Cloudflare não devolveu um endereço:\n' + output)


def expose(site, rec, log, password=None):
    """Virtual host (validado com nginx -t) e, sem domínio com túnel, o link trycloudflare. Devolve o código HTTP da verificação."""
    from . import tunnel
    if rec['mode'] == 'zone' and not tunnel.covers(rec['host']):
        raise RuntimeError(f"O domínio {rec['zone']} já não tem o Cloudflare Tunnel ativo: cria a pré-visualização outra vez.")
    write_auth(rec, password)
    deploy.ensure_nginx_base()
    nginx.write(vhost_name(rec), vhost_text(site, rec))
    log(f"Nginx: virtual host da pré-visualização para {rec['host']} (noindex" + {'token': ', só com o link', 'basic': ', com palavra-passe'}.get(rec.get('protection'), '') + ').')
    if rec['mode'] == 'quick':
        rec['url'] = start_quick(rec, log)
    else:
        rec['url'] = 'https://' + rec['host']
        log(f"O túnel de {rec['zone']} já encaminha *.{rec['zone']} para este servidor: sem registos novos na Cloudflare.")
    try:
        status = probe(rec, password)
        rec['health'] = f'HTTP {status}'
        log(('✓ ' if status < 400 else 'Aviso: ') + f'a pré-visualização responde HTTP {status} neste servidor.')
    except (OSError, http.client.HTTPException) as exc:
        rec['health'] = 'sem resposta'
        log(f'Aviso: não consegui confirmar a resposta ({exc}).')
    return rec['health']


# ---------------------------------------------------------------- processos da release
def process_unit_text(site, release, port, quote):
    base, user = deploy.site_path(site), deploy.user_for(site)
    home = deploy.user_home(user) or str(base)
    if site['runtime'] == 'python':
        command, path = '/bin/sh -c ' + quote('exec ' + site['start_command']), None
    else:
        command, path = stack.node_launch(release)
    extra = f'Environment=PATH={path}\n' if path else ''
    return f'''[Unit]
Description=XDC pré-visualização {site['id']}
After=network.target
[Service]
Type=simple
User={user}
Group={user}
WorkingDirectory={release}
Environment=NODE_ENV=production
Environment=PORT={port}
Environment=HOST=127.0.0.1
Environment=HOME={home}
Environment=XDC_PREVIEW=1
{extra}EnvironmentFile=-{base}/shared/.env
EnvironmentFile=-{base}/shared/{OVERLAY}
ExecStart={command}
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths={base} {home}
CPUAccounting=true
MemoryAccounting=true
{deploy.limit_lines(site)}LimitNOFILE=65536
TasksMax=512
[Install]
WantedBy=multi-user.target
'''


def component_unit_text(site, component, release, port, quote):
    """O serviço do componente (stack.unit_text) a correr na release da pré-visualização, noutra porta, com o .env.preview por cima.
    O stack lê ficheiros da pasta (package.json, a DLL do .NET): uma pasta temporária com `current` → release faz-lhe as vezes."""
    base, user = deploy.site_path(site), deploy.user_for(site)
    home = deploy.user_home(user) or str(base)
    fake = base / f'.staging-{port}'
    shutil.rmtree(fake, ignore_errors=True)
    fake.mkdir(parents=True)
    try:
        (fake / 'current').symlink_to(release, target_is_directory=True)
        text = stack.unit_text(site, {**component, 'port': port}, fake, user, home, quote)
    finally:
        shutil.rmtree(fake, ignore_errors=True)
    text = text.replace(str(fake / 'current'), str(release)).replace(str(fake), str(base))
    text = text.replace(f'EnvironmentFile=-{base}/shared/.env\n', f'EnvironmentFile=-{base}/shared/.env\nEnvironmentFile=-{base}/shared/{OVERLAY}\nEnvironment="XDC_PREVIEW=1"\n')
    return text.replace('Description=XDC site', 'Description=XDC pré-visualização', 1).replace('Restart=always', 'Restart=on-failure')


def start_processes(site, rec, release, log):
    from .apis import _systemd_quote
    plan = []
    if site['runtime'] in deploy.SERVICED:
        plan.append((unit_base(site['id']), process_unit_text(site, release, rec['port'], _systemd_quote), rec['port'], '/'))
    elif site['runtime'] == 'app':
        for component in stack.processes(site):
            port = rec['ports'][component['id']]
            plan.append((f"{unit_base(site['id'])}-{component['id']}", component_unit_text(site, component, release, port, _systemd_quote), port, component.get('health') or '/'))
    rec['units'] = [unit for unit, *_ in plan]
    save(rec)
    for unit, text, _, _ in plan:
        (UNIT_DIR / f'{unit}.service').write_text(text)
    if plan:
        system.run(['systemctl', 'daemon-reload'])
    for unit, _, port, health in plan:
        log(f'A arrancar {unit} na porta {port} (serviço temporário)…')
        system.run(['systemctl', 'enable', unit], check=False)
        system.run(['systemctl', 'restart', unit])
        stack.wait_healthy(port, health, unit=unit)
        log(f'✓ {unit} pronto.')


# ---------------------------------------------------------------- variáveis
def overlay_path(site):
    return deploy.site_path(site) / 'shared' / OVERLAY


def overlay_keys(site):
    try:
        return list(envfile.read(overlay_path(site)))
    except (OSError, ValueError, RuntimeError):
        return []


def write_staged_env(site):
    """shared/.env com shared/.env.preview por cima, num ficheiro só (0600, do utilizador do projeto). None se não houver overlay."""
    shared = deploy.site_path(site) / 'shared'
    overlay = envfile.read(shared / OVERLAY)
    if not overlay:
        return None
    values = {**envfile.read(shared / '.env'), **overlay}
    keep = {k: v for k, v in values.items() if envfile.managed(k)}
    envfile.write(shared / STAGED_ENV, {k: v for k, v in values.items() if not envfile.managed(k)}, keep=keep)
    safefs.chown(deploy.user_for(site), shared / STAGED_ENV, check=False)
    return shared / STAGED_ENV


def relink_env(site, release, staged):
    """As ligações `.env` que o deploy pôs na release (para shared/.env) passam a apontar para o ficheiro da pré-visualização
    (`staged`) ou voltam a shared/.env. Um .env verdadeiro que venha do repositório nunca é tocado."""
    shared = deploy.site_path(site) / 'shared'
    known = {str(shared / '.env'), str(shared / STAGED_ENV)}
    target = shared / (STAGED_ENV if staged else '.env')
    folders = [release] + [release / c['dir'] for c in site.get('components') or [] if c.get('dir') and c['dir'] != '.']
    changed = 0
    for folder in folders:
        link = folder / '.env'
        if link.is_symlink() and os.readlink(link) in known:
            link.unlink()
            link.symlink_to(target)
            changed += 1
    return changed


# ---------------------------------------------------------------- operações
def release_path(site, rec):
    """A pasta da release da pré-visualização, só se estiver mesmo dentro de <site>/releases."""
    if not rec.get('release'):
        return None
    releases = (deploy.site_path(site) / 'releases').resolve()
    release = Path(rec['release'])
    try:
        resolved = release.resolve()
    except OSError:
        return None
    return release if resolved.parent == releases else None


def current_release(base):
    current = base / 'current'
    return current.resolve() if current.exists() else None


def teardown(rec, log=print, keep_release=False):
    """Retira tudo o que a pré-visualização pôs no servidor. Cada passo é independente: um erro não impede os outros."""
    if not system.LINUX:
        return
    reload_units = False
    for unit in [*(rec.get('units') or []), *([quick_unit(rec)] if rec.get('mode') == 'quick' else [])]:
        path = UNIT_DIR / f'{unit}.service'
        if path.exists():
            system.run(['systemctl', 'disable', '--now', unit], check=False)
            path.unlink(missing_ok=True)
            reload_units = True
            log(f'Serviço temporário {unit} retirado.')
    if reload_units:
        system.run(['systemctl', 'daemon-reload'], check=False)
    try:
        if (nginx.CONF / f'{vhost_name(rec)}.conf').exists():
            nginx.remove(vhost_name(rec))
            log(f"Virtual host de {rec['host']} retirado.")
    except Exception as exc:
        (nginx.CONF / f'{vhost_name(rec)}.conf').unlink(missing_ok=True)
        log(f'Aviso: o Nginx não recarregou depois de retirar a pré-visualização ({exc}).')
    (AUTH_DIR / f"{rec['id']}.htpasswd").unlink(missing_ok=True)
    if rec.get('kind') == 'release' and not keep_release:
        site = store.site(rec['site']) or {'id': rec['site']}
        try:
            release = release_path(site, rec)
            current = (deploy.site_path(site) / 'current').resolve()
        except (OSError, RuntimeError, ValueError):
            release = current = None
        if release and release.is_dir() and release.resolve() != current:
            shutil.rmtree(release, ignore_errors=True)
            log(f'Release {release.name} apagada (não chegou a produção).')
        try:
            (deploy.site_path(site) / 'shared' / STAGED_ENV).unlink(missing_ok=True)
        except (OSError, RuntimeError, ValueError):
            pass


def _fail(rec, exc, log):
    try:
        teardown(rec, log)
    except Exception as again:
        log(f'Aviso: limpeza incompleta ({again}).')
    rec.update(status='failed', error=str(exc)[:500], units=[])
    save(rec)


def create_link(site_id, rec, password, log):
    """«Link temporário» para a versão publicada do projeto."""
    system.require_linux()
    site = store.site(site_id)
    if not site:
        raise RuntimeError('Site não encontrado.')
    if not site.get('deployed_at') or not (deploy.site_path(site) / 'current').exists():
        _fail(rec, 'O projeto ainda não está publicado.', log)
        raise RuntimeError('Publica o projeto antes de criar o link de pré-visualização (a publicação falhou ou ainda não correu).')
    for old in records():
        if old['site'] == site_id and old['kind'] == 'link' and old['id'] != rec['id']:
            teardown(old, log)
            forget(old['id'])
            log(f"O link anterior ({old.get('host')}) foi retirado.")
    try:
        expose(site, rec, log, password)
    except Exception as exc:
        _fail(rec, exc, log)
        raise
    rec.update(status='active', error='')
    save(rec)
    store.audit('staging.link.ready', f"{site_id} · {rec['host']}")
    log(f"✓ Link de pré-visualização: {public(rec)['link']}")


def stage_release(site_id, rec, password, log):
    """«Publicar como pré-visualização»: build igual ao deploy, sem mudar o `current`, servido no nome temporário."""
    system.require_linux()
    site = deploy.validate(store.site(site_id) or {})
    if not system.capabilities()['systemd']:
        raise RuntimeError('Esta operação requer instalação como serviço privilegiado numa máquina Linux com systemd.')
    for old in records():
        if old['site'] == site_id and old['kind'] == 'release' and old['id'] != rec['id'] and old.get('status') != 'promoting':
            log(f"A descartar a pré-visualização anterior ({old.get('host')})…")
            teardown(old, log)
            forget(old['id'])
    try:
        from . import runtimes
        runtimes.ensure_nginx(log, site)
        if site.get('runtime') == 'php':
            runtimes.ensure_php(log)
        base = deploy.site_path(site)
        deploy.provision_user(site)
        deploy.ROOT.mkdir(parents=True, exist_ok=True)
        view = {**copy.deepcopy(site), '_staging': True}
        release, info = deploy.prepare_release(view, base, deploy.user_for(site), log)
        rec.update(release=str(release), commit={'sha': info['sha'], 'message': info.get('message', ''), 'author': info.get('author', ''), 'date': info.get('date')})
        save(rec)
        if site['runtime'] == 'static':
            deploy.adapt_static(view, release, log)
        deploy.adapt_php(view, log)
        rec['learned'] = {k: view[k] for k in ('public_dir', 'php_socket', 'spa_detected') if k in view}
        public_dir = release / view['public_dir']
        if not public_dir.is_dir() or not public_dir.resolve().is_relative_to(release.resolve()):
            raise RuntimeError(f"O diretório público «{view['public_dir']}» não existe ou sai da release. Confirma a pasta gerada pelo build.")
        if write_staged_env(site):
            rec['overlay'] = True
            log(f'Variáveis da pré-visualização: {OVERLAY} por cima de .env (' + ', '.join(overlay_keys(site)) + ').')
            relink_env(site, release, staged=True)
        else:
            log('Aviso: a pré-visualização usa o mesmo shared/.env da produção (a mesma base de dados). Nenhuma migração corre sozinha.')
        if site['runtime'] in deploy.SERVICED:
            rec['port'] = allocate(1)[0]
        elif site['runtime'] == 'app':
            processes = stack.processes(site)
            rec['ports'] = dict(zip([c['id'] for c in processes], allocate(len(processes)))) if processes else {}
        save(rec)
        start_processes(site, rec, release, log)
        expose(site, rec, log, password)
    except Exception as exc:
        _fail(rec, exc, log)
        raise
    rec.update(status='active', error='')
    save(rec)
    store.audit('staging.release.ready', f"{site_id} · {rec['host']} · {rec['commit']['sha'][:12]}")
    log(f"✓ Pré-visualização pronta: {public(rec)['link']}")
    log('Quando estiver tudo bem, usa «Promover para produção» na página do projeto (ou «Descartar»).')


def promote(slug, log):
    """A release da pré-visualização passa a produção: `current` muda para ela, os serviços reiniciam e a pré-visualização sai."""
    system.require_linux()
    rec = record(slug)
    if not rec or rec.get('kind') != 'release' or rec.get('status') not in ('active', 'promoting'):
        raise RuntimeError('Esta pré-visualização já não existe ou não está pronta.')
    site = deploy.validate(store.site(rec['site']) or {})
    site_id, base = site['id'], deploy.site_path(site)
    release = release_path(site, rec)
    if not release or not release.is_dir():
        raise RuntimeError('A release da pré-visualização já não existe no disco.')
    rec['status'] = 'promoting'
    save(rec)
    relink_env(site, release, staged=False)
    site.update(rec.get('learned') or {})
    current = base / 'current'
    previous = current_release(base)
    try:
        deploy.switch(current, release)
        if site['runtime'] in deploy.SERVICED:
            deploy.node_service(site)
            stack.wait_healthy(site['port'], unit=f'xdc-site-{site_id}')
        if site['runtime'] == 'app':
            deploy.start_app(site, log)
        deploy.publish_nginx(site)
        deploy.refresh_routes_to(site_id, log)
    except Exception:
        if previous:
            deploy.switch(current, previous)
            for unit in deploy.units(site):
                system.run(['systemctl', 'restart', unit], check=False)
        else:
            current.unlink(missing_ok=True)
        if rec.get('overlay'):
            relink_env(site, release, staged=True)
        rec['status'] = 'active'
        save(rec)
        raise
    log('Produção a correr a release da pré-visualização: a retirar o serviço temporário…')
    teardown(rec, log, keep_release=True)
    (base / 'shared' / STAGED_ENV).unlink(missing_ok=True)
    forget(slug)
    learned = rec.get('learned') or {}
    fresh = store.site(site_id) or site
    before = fresh.get('active_config') or deploy.run_config(fresh)
    fresh.update(learned)
    commit = rec.get('commit') or {}
    fresh.update(commit=commit.get('sha'), commit_info=commit, previous_commit=fresh.get('commit'), previous_commit_info=fresh.get('commit_info'),
                 deployed_at=time.time(), previous=str(previous) if previous else None, status='deployed',
                 active_config=deploy.run_config(site), previous_config=before if previous else None)
    fresh.pop('rejected_sha', None)
    store.save_site(fresh)
    store.execute('DELETE FROM settings WHERE key=?', (f'git:status:site:{site_id}',))
    deploy.prune_releases(base, protect=deploy.protected_releases(fresh))
    from . import offline
    if fresh.get('offline') and offline.keeps_running(fresh):
        log('Site em desenvolvimento: a versão nova já está a correr e só quem tem a senha de desenvolvimento a vê.')
    elif fresh.get('offline'):
        offline.stop_processes(fresh, log)
        log('O site continua desligado: a versão nova entra quando o voltares a ligar.')
    else:
        deploy.verify_published(fresh, log)
    try:
        from . import cfmanage, previews
        cfmanage.purge_after_deploy(fresh, log)
        previews.schedule(site_id, delay=3)
    except Exception as exc:
        log(f'Aviso: {exc}')
    store.audit('staging.promoted', f"{site_id} · {(commit.get('sha') or '')[:12]}")
    log(f"✓ Promovida para produção: {(commit.get('sha') or '')[:12]} · {commit.get('message', '')}")


def remove(slug, log, reason='revoked'):
    rec = record(slug)
    if not rec:
        log('Esta pré-visualização já tinha sido retirada.')
        return
    teardown(rec, log)
    forget(slug)
    action = {'revoked': 'staging.revoked' if rec['kind'] == 'link' else 'staging.discarded', 'expired': 'staging.expired', 'orphan': 'staging.orphan'}[reason]
    store.audit(action, f"{rec['site']} · {rec.get('host')}")
    log({'expired': '✓ Pré-visualização expirada e retirada.', 'orphan': '✓ Pré-visualização de um projeto que já não existe retirada.'}.get(reason, '✓ Pré-visualização retirada.'))


# ---------------------------------------------------------------- limpeza periódica
def refresh_quick(rec):
    """O link trycloudflare muda quando o cloudflared reinicia (por exemplo depois de reiniciar o servidor)."""
    from . import tunnel
    if not tunnel._active(quick_unit(rec)):
        return False
    found = tunnel.QUICK_URL.findall(system.run(['journalctl', '-u', quick_unit(rec), '-n', '200', '--no-pager', '-o', 'cat'], check=False))
    if found and found[-1] != rec.get('url'):
        rec['url'] = found[-1]
        save(rec)
        return True
    return False


def tick(now=None):
    """Retira o que expirou ou ficou sem projeto. Devolve os identificadores mandados retirar."""
    now = now or time.time()
    core = _core()
    due = []
    for rec in records():
        if not store.site(rec['site']):
            due.append((rec, 'orphan'))
        elif rec.get('expires') and now >= rec['expires'] and rec.get('status') != 'promoting':
            due.append((rec, 'expired'))
        elif rec.get('status') == 'starting' and now - (rec.get('created') or now) > 3 * 3600 and not core.running_job(f"site.{rec['site']}.staging"):
            rec.update(status='failed', error='A preparação foi interrompida (o painel reiniciou?).')
            save(rec)
        elif rec.get('status') == 'active' and rec.get('mode') == 'quick' and system.LINUX:
            try:
                refresh_quick(rec)
            except Exception:
                pass
    for rec, why in due:
        try:
            core.enqueue(f"staging.{rec['id']}.{why}", lambda log, slug=rec['id'], reason=why: remove(slug, log, reason), unique=True)
        except Exception:
            pass
    return [rec['id'] for rec, _ in due]


async def loop():
    import asyncio
    import logging
    await asyncio.sleep(40)
    while True:
        try:
            await asyncio.to_thread(tick)
        except Exception:
            logging.exception('Falha na limpeza das pré-visualizações')
        await asyncio.sleep(60)


# ---------------------------------------------------------------- API
class CreateIn(BaseModel):
    protection: str = 'token'
    expires: str = '7d'
    zone: str = Field('', max_length=253)


class EnvIn(BaseModel):
    dotenv: str = Field('', max_length=200000)


def _site(site_id):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    return site


def release_problem(site):
    if site.get('source') == 'manual':
        return 'Sem repositório não há build: usa o link temporário (mostra os ficheiros enviados).'
    if site.get('runtime') == 'docker':
        return 'Projetos Docker Compose ainda não têm pré-visualização de publicação (os containers e volumes são partilhados).'
    return ''


def new_record(site, kind, data):
    if data.protection not in PROTECTIONS:
        raise HTTPException(400, 'Proteção inválida.')
    if data.expires not in EXPIRY:
        raise HTTPException(400, 'Prazo inválido: 24h, 7d ou never.')
    try:
        zone = pick_zone(site, data.zone.strip().lower())
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    from . import vault
    slug = new_slug({r['id'] for r in records()})
    token = secrets.token_urlsafe(24) if data.protection == 'token' else ''
    password = secrets.token_urlsafe(15) if data.protection == 'basic' else None
    now = time.time()
    rec = {'id': slug, 'site': site['id'], 'kind': kind, 'zone': zone, 'mode': 'zone' if zone else 'quick', 'host': hostname(slug, zone),
           'protection': data.protection, 'token': vault.seal(token) if token else '', 'created': now,
           'expires': now + EXPIRY[data.expires] if EXPIRY[data.expires] else None, 'status': 'starting', 'error': '', 'url': '', 'units': []}
    save(rec)
    return rec, password


def _guard_linux():
    if not system.LINUX:
        raise HTTPException(400, 'As pré-visualizações só funcionam no servidor Linux.')


@router.get('/staging')
def staging_list():
    """Todas as pré-visualizações abertas, para a lista de sites e a Visão geral (nada fica esquecido)."""
    names = {s['id']: s.get('name') or s['id'] for s in store.sites()}
    return {'items': [{**public(r), 'site_name': names.get(r['site'], r['site'])} for r in records()], 'zones': tunnel_zones()}


@router.get('/sites/{site_id}/staging')
def site_staging(site_id: str):
    site = _site(site_id)
    try:
        zone = pick_zone(site)
    except ValueError:
        zone = None
    return {'items': [public(r) for r in records() if r['site'] == site_id], 'zones': tunnel_zones(), 'zone': zone,
            'env': overlay_keys(site) if system.LINUX else [], 'release_problem': release_problem(site), 'linux': system.LINUX}


@router.post('/sites/{site_id}/staging/link')
def link_create(site_id: str, data: CreateIn):
    site = _site(site_id)
    _guard_linux()
    core = _core()
    if not site.get('deployed_at') and not core.running_job(f'site.{site_id}.deploy'):
        raise HTTPException(409, 'Publica o projeto antes de criar o link de pré-visualização.')
    if core.running_job(f'site.{site_id}.staging'):
        raise HTTPException(409, 'Já há uma pré-visualização deste projeto a ser preparada.')
    rec, password = new_record(site, 'link', data)
    store.audit('staging.link.created', f"{site_id} · {rec['host']} · {data.protection} · {data.expires}")
    job = _enqueue(core, rec, lambda log: create_link(site_id, rec, password, log))
    return {**job, 'item': public(rec), 'password': password}


def _enqueue(core, rec, work):
    try:
        return core.enqueue(f"site.{rec['site']}.staging", work, unique=True)
    except Exception:
        forget(rec['id'])           # a fila estava cheia: o registo «a preparar» não pode ficar esquecido
        raise


@router.post('/sites/{site_id}/staging/release')
def release_create(site_id: str, data: CreateIn):
    site = _site(site_id)
    _guard_linux()
    problem = release_problem(site)
    if problem:
        raise HTTPException(400, problem)
    core = _core()
    if core.running_job(f'site.{site_id}.staging') or core.running_job(f'site.{site_id}.promote'):
        raise HTTPException(409, 'Já há uma pré-visualização deste projeto em curso.')
    rec, password = new_record(site, 'release', data)
    store.audit('staging.release.created', f"{site_id} · {rec['host']} · {data.protection} · {data.expires}")
    job = _enqueue(core, rec, lambda log: stage_release(site_id, rec, password, log))
    return {**job, 'item': public(rec), 'password': password}


@router.post('/staging/{slug}/promote')
def promote_request(slug: str, request: Request):
    rec = record(slug)
    if not rec:
        raise HTTPException(404, 'Pré-visualização não encontrada.')
    if rec.get('kind') != 'release' or rec.get('status') != 'active':
        raise HTTPException(409, 'Só uma publicação em pré-visualização pronta pode ser promovida.')
    _guard_linux()
    core = _core()
    if core.running_job(f"site.{rec['site']}.deploy"):
        raise HTTPException(409, 'Há uma publicação em curso para este site. Espera que termine.')
    store.audit('staging.promote', f"{rec['site']} · {rec.get('host')}")
    from . import deployhistory
    return deployhistory.queue(core.enqueue, f"site.{rec['site']}.promote", rec['site'], 'promote', lambda log: promote(slug, log), core._actor(request), unique=True)


@router.delete('/staging/{slug}')
def remove_request(slug: str):
    rec = record(slug)
    if not rec:
        raise HTTPException(404, 'Pré-visualização não encontrada.')
    core = _core()
    if rec.get('status') == 'promoting' or core.running_job(f"site.{rec['site']}.promote"):
        raise HTTPException(409, 'Esta pré-visualização está a ser promovida para produção.')
    if rec.get('status') == 'starting' and core.running_job(f"site.{rec['site']}.staging"):
        raise HTTPException(409, 'A pré-visualização ainda está a ser preparada: espera que a operação termine.')
    store.audit('staging.revoke' if rec['kind'] == 'link' else 'staging.discard', f"{rec['site']} · {rec.get('host')}")
    if not system.LINUX:
        forget(slug)
        return {'ok': True}
    return core.enqueue(f"site.{rec['site']}.staging.remove", lambda log: remove(slug, log), unique=True)


@router.put('/sites/{site_id}/staging/env')
def env_save(site_id: str, data: EnvIn):
    """Variáveis só da pré-visualização (shared/.env.preview): por exemplo outra DATABASE_URL. O texto substitui o ficheiro."""
    site = _site(site_id)
    _guard_linux()
    try:
        values = envfile.parse(data.dotenv)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    skipped = [k for k in values if envfile.managed(k)]
    values = {k: v for k, v in values.items() if not envfile.managed(k)}
    path = overlay_path(site)
    if path.parent.is_symlink() or deploy.site_path(site).is_symlink():
        raise HTTPException(400, 'A pasta partilhada do projeto não é segura (ligação simbólica).')
    try:
        if not values:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            envfile.write(path, values)
            safefs.chown(deploy.user_for(site), path, check=False)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    store.audit('staging.env', f"{site_id} · {', '.join(values) or 'vazio'}")
    return {'keys': list(values), 'skipped': skipped}
