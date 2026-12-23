# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:dfadb714866146aa - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Second-generation panel features: services detail, updates, configuration editing, timers,
ports, firewall (with recommendations), database explorer, site analytics and logs, external domains
and certificates, Docker resources, sessions and the server notification feed.

Every command uses an argument list (never a shell) and every write goes through the
serialized job queue or the operation lock and is written to the audit log."""
import calendar
import collections
import glob
import hashlib
import hmac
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

import httpx
import psutil
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import dbexplorer, deploy, discovery, firewalld, store, system

router = APIRouter(prefix='/api')
NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,62}')
UNIT = re.compile(r'[A-Za-z0-9@._-]{1,120}')
PKG = re.compile(r'[a-z0-9][a-z0-9+.:-]{0,100}')
_cache = {}
_cache_lock = threading.Lock()


def _core():
    from . import app
    return app


_refreshing = set()


def _refresh(key, fn):
    try:
        value = fn()
        with _cache_lock:
            _cache[key] = (time.monotonic(), value)
    except Exception:       # a leitura em segundo plano falhou: o valor antigo continua a servir até expirar de vez
        pass
    finally:
        with _cache_lock:
            _refreshing.discard(key)


def cached(key, ttl, fn):
    """Cache com «servir o antigo e renovar atrás»: passado o prazo devolve já o último valor e renova-o em segundo plano
    (uma só vez por chave), em vez de fazer quem pede esperar pelo comando lento. Só espera quando ainda não há valor ou ele é muito antigo."""
    now = time.monotonic()
    with _cache_lock:
        hit = _cache.get(key)
        if hit:
            age = now - hit[0]
            if age < ttl:
                return hit[1]
            if age < max(ttl * 4, 30):
                if key not in _refreshing:
                    _refreshing.add(key)
                    threading.Thread(target=_refresh, args=(key, fn), daemon=True, name='xdc-cache').start()
                return hit[1]
    value = fn()
    with _cache_lock:
        _cache[key] = (time.monotonic(), value)
    return value


def invalidate():
    """Depois de uma operação (firewall, serviços, pacotes…) o que estava em cache pode já não ser verdade."""
    with _cache_lock:
        _cache.clear()


def linux_tools(*tools):
    return system.LINUX and all(shutil.which(t) for t in tools)


# ---------------------------------------------------------------- services
def _show(units, props):
    if not units:
        return {}
    raw = system.run(['systemctl', 'show', *[f'-p{p}' for p in props], '--', *units], check=False)
    out, cur = {}, {}
    for line in raw.splitlines() + ['']:
        if not line.strip():
            if cur.get('Id'):
                out[cur['Id']] = cur
            cur = {}
            continue
        if '=' in line:
            k, v = line.split('=', 1)
            cur[k] = v
    return out


def services_detail():
    rows = system.services()
    if not rows:
        return rows
    info = _show([r['name'] + '.service' for r in rows if r['manageable'] or r['active'] in {'active', 'failed'}][:80],
                 ['Id', 'MainPID', 'MemoryCurrent', 'ActiveEnterTimestamp', 'UnitFileState', 'NRestarts', 'FragmentPath'])
    for r in rows:
        d = info.get(r['name'] + '.service', {})
        mem = d.get('MemoryCurrent', '')
        main_pid = d.get('MainPID', '0')
        r.update(pid=int(main_pid) if main_pid.isdigit() and main_pid != '0' else None,
                 memory=int(mem) if mem.isdigit() and int(mem) < 2 ** 62 else None,
                 since=d.get('ActiveEnterTimestamp') or None, enabled=d.get('UnitFileState'),
                 restarts=int(d['NRestarts']) if d.get('NRestarts', '').isdigit() else 0, unit_file=d.get('FragmentPath'))
    return rows


@router.get('/services/detail')
def services_with_detail():
    return {'services': cached('services', 5, services_detail), 'catalog': list(system.PACKAGES), 'capabilities': system.capabilities()}


@router.get('/services/{name}/journal')
def service_journal(name: str, lines: int = 80):
    if not UNIT.fullmatch(name):
        raise HTTPException(400, 'Serviço inválido.')
    if not system.capabilities()['systemd']:
        return {'log': ''}
    return {'log': system.run(['journalctl', '-u', name, '-n', str(max(10, min(lines, 500))), '--no-pager', '-o', 'short-iso'], check=False)}


# ---------------------------------------------------------------- configuration files
def _php_pool():
    pools = sorted(glob.glob('/etc/php/*/fpm/pool.d/www.conf'))
    if not pools:
        return None
    version = pools[-1].split('/')[3]
    return pools[-1], [f'php-fpm{version}', '-t'], f'php{version}-fpm'


CONFIGS = {
    'nginx': lambda: ('/etc/nginx/nginx.conf', ['nginx', '-t'], 'nginx'),
    'php-fpm': _php_pool,
    'redis-server': lambda: ('/etc/redis/redis.conf', None, 'redis-server'),
}


def _config(name):
    if name not in CONFIGS:
        raise HTTPException(404, 'Configuração não editável pelo painel.')
    found = CONFIGS[name]()
    if not found or not Path(found[0]).is_file():
        raise HTTPException(404, 'Ficheiro de configuração não encontrado neste servidor.')
    return found


@router.get('/config/{name}')
def config_read(name: str):
    path, check, service = _config(name)
    text = Path(path).read_text(errors='replace')
    if len(text) > 200_000:
        raise HTTPException(413, 'Ficheiro demasiado grande para editar no painel.')
    return {'path': path, 'content': text, 'validated_by': ' '.join(check) if check else None, 'service': service}


class ConfigWrite(BaseModel):
    content: str = Field(max_length=200_000)


@router.post('/config/{name}')
def config_write(name: str, data: ConfigWrite):
    system.require_linux()
    path, check, service = _config(name)
    target = Path(path)
    backups = store.DATA / 'config-backups'
    backups.mkdir(mode=0o700, exist_ok=True)
    backup = backups / f"{name}-{time.strftime('%Y%m%d-%H%M%S')}.conf"
    with _core().operation_lock:
        original = target.read_bytes()
        backup.write_bytes(original)
        backup.chmod(0o600)
        target.write_text(data.content)
        try:
            if check:
                system.run(check)
            system.run(['systemctl', 'reload-or-restart', service])
        except Exception as exc:
            target.write_bytes(original)
            raise HTTPException(400, f'A validação falhou e a configuração anterior foi reposta: {str(exc)[-600:]}')
    store.audit('config.updated', f'{name} · cópia {backup.name}')
    return {'ok': True, 'backup': backup.name}


# ---------------------------------------------------------------- package updates
def list_updates():
    manager = system.package_manager()
    rows = []
    if manager == 'apt-get' and shutil.which('apt'):
        for line in system.run(['apt', 'list', '--upgradable'], check=False, timeout=60).splitlines():
            m = re.match(r'^([^/\s]+)/(\S+)\s+(\S+)\s+\S+\s+\[upgradable from: ([^\]]+)\]', line)
            if m:
                rows.append({'package': m[1], 'new': m[3], 'current': m[4], 'security': '-security' in m[2]})
    elif manager == 'dnf':
        for line in system.run(['dnf', '-q', 'check-update'], check=False, timeout=120).splitlines():
            parts = line.split()
            if len(parts) == 3 and '.' in parts[0]:
                rows.append({'package': parts[0].rsplit('.', 1)[0], 'new': parts[1], 'current': None, 'security': 'security' in parts[2]})
    return rows


@router.get('/updates')
def updates():
    return {'manager': system.package_manager(), 'updates': cached('updates', 600, list_updates) if system.LINUX else []}


class UpgradeRequest(BaseModel):
    packages: list[str] = []
    security_only: bool = False


@router.post('/updates')
def upgrade(data: UpgradeRequest):
    system.require_linux()
    current = cached('updates', 600, list_updates)
    allowed = {u['package'] for u in current if not data.security_only or u['security']}
    packages = [p for p in (data.packages or sorted(allowed)) if PKG.fullmatch(p) and p in allowed]
    if not packages:
        raise HTTPException(400, 'Nenhum pacote para atualizar.')
    manager = system.package_manager()
    command = [manager, 'install', '-y', '--only-upgrade', *packages] if manager == 'apt-get' else [manager, 'upgrade', '-y', *packages]
    _cache.pop('updates', None)

    def perform(log):
        try:
            log(system.run(command, timeout=1800))
        finally:
            _cache.pop('updates', None)  # a lista só é recalculada depois de terminar, senão a página mostrava os pacotes antigos
            _cache.pop('services', None)
    return _core().enqueue('package.upgrade', perform)


# ---------------------------------------------------------------- timers (scheduled tasks)
def systemd_time(text):
    """«Thu 2026-12-03 06:28:50 UTC» → segundos desde 1970; o navegador mostra a data no idioma escolhido."""
    m = re.search(r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)(?:\.\d+)?(?: (\S+))?', text or '')
    if not m:
        return None
    parsed = time.strptime(m[1], '%Y-%m-%d %H:%M:%S')
    return calendar.timegm(parsed) if m[2] == 'UTC' else time.mktime(parsed)


@router.get('/timers')
def timers():
    if not system.capabilities()['systemd']:
        return []
    names = [l.split()[0] for l in system.run(['systemctl', 'list-units', '--type=timer', '--all', '--no-legend', '--plain'], check=False).splitlines() if l.split() and l.split()[0].endswith('.timer')]
    info = _show(names[:60], ['Id', 'Description', 'NextElapseUSecRealtime', 'LastTriggerUSec', 'ActiveState', 'UnitFileState', 'Unit'])
    return [{'name': n, 'description': d.get('Description'), 'next': systemd_time(d.get('NextElapseUSecRealtime')), 'last': systemd_time(d.get('LastTriggerUSec')),
             'active': d.get('ActiveState') == 'active', 'enabled': d.get('UnitFileState'), 'unit': d.get('Unit')} for n, d in info.items()]


@router.post('/timers/{name}/{action}')
def timer_action(name: str, action: str):
    system.require_linux()
    if action not in {'enable', 'disable'} or not name.endswith('.timer') or not UNIT.fullmatch(name) or name not in {t['name'] for t in timers()}:
        raise HTTPException(400, 'Tarefa ou ação inválida.')
    return _core().enqueue(f'timer.{name}.{action}', lambda log: system.run(['systemctl', action, '--now', name]))


# ---------------------------------------------------------------- ports and firewall
def _loopback(ip):
    try:
        return ipaddress.ip_address((ip or '').split('%')[0]).is_loopback
    except ValueError:
        return False


def _public(ip):
    try:
        a = ipaddress.ip_address(ip.split('%')[0])
        return not (a.is_loopback or a.is_private or a.is_link_local or _shared(a))
    except ValueError:
        return False


# 100.64.0.0/10: CGNAT dos operadores e endereços do Tailscale; nunca são alcançáveis pela Internet.
SHARED_SPACE = ipaddress.ip_network('100.64.0.0/10')


def _shared(address):
    return address.version == 4 and address in SHARED_SPACE


def _private_interface(rule_to):
    """«Anywhere on tailscale0»: a regra só vale numa rede privada entre aparelhos (Tailscale, WireGuard, Docker, loopback), não é «tudo aberto à Internet»."""
    found = re.search(r'\bon\s+(\S+)', rule_to or '')
    return bool(found) and found[1].startswith(('tailscale', 'wg', 'lo', 'docker', 'br-', 'veth'))


# Programas que só abrem ligações de saída (cloudflared) ou uma rede privada entre aparelhos (tailscaled): as suas portas não são serviços abertos à internet
OUTBOUND_TUNNELS = {'cloudflared', 'tailscaled'}


@router.get('/ports')
def ports_view():
    """As portas à escuta e, em cada uma, se a firewall a deixa abrir de fora (`open`): escutar em todas as interfaces não é estar aberta."""
    from . import fwaccess
    rows = ports()
    try:
        fw, networks = firewall_view(), fwaccess.local_networks()
    except Exception:
        return [{**r, 'open': None} for r in rows]
    for r in rows:
        if r['exposure'] == 'public':
            r['access'] = fwaccess.level(fw['rules'], r['port'], r['proto'].lower(), fw['active'], fw['defaults'].get('incoming'), networks)
        else:
            r['access'] = 'all' if r['exposure'] == 'docker' else 'none'      # o Docker abre as portas por cima da firewall
        r['open'] = r['access'] != 'none'
    return rows


def ports():
    rows = {}
    try:
        conns = psutil.net_connections(kind='inet')
    except (psutil.AccessDenied, OSError):
        conns = []
    names = {}
    for c in conns:
        listening = c.status == psutil.CONN_LISTEN or (c.type == socket.SOCK_DGRAM and not c.raddr)
        if not listening or not c.laddr:
            continue
        proto = 'TCP' if c.type == socket.SOCK_STREAM else 'UDP'
        key = (c.laddr.port, proto)
        if c.pid and c.pid not in names:
            try:
                names[c.pid] = psutil.Process(c.pid).name()
            except (psutil.Error, OSError):
                names[c.pid] = '—'
        proc = names.get(c.pid, '—')
        ip = c.laddr.ip
        try:
            loopback = ipaddress.ip_address(ip.split('%')[0]).is_loopback  # 127.0.0.0/8 inclui 127.0.0.53 (systemd-resolved)
        except ValueError:
            loopback = False
        exposure = 'local' if loopback else 'docker' if proc == 'docker-proxy' else 'tunnel' if proc in OUTBOUND_TUNNELS else 'public'
        prev = rows.get(key)
        if not prev or prev['exposure'] == 'local':
            rows[key] = {'port': c.laddr.port, 'proto': proto, 'process': proc, 'address': ip, 'exposure': exposure}
    panel_port = int(os.environ.get('XDC_PORT', '8095'))
    if _core().tunnel_only():
        for r in rows.values():
            if r['port'] == panel_port and r['exposure'] == 'public':
                r['exposure'] = 'tunnel'      # escuta na rede, mas o painel só aceita o próprio servidor (túnel SSH)
    return sorted(rows.values(), key=lambda r: (r['exposure'] == 'local', r['port']))[:200]


def firewall():
    result = {'engine': None, 'active': False, 'rules': [], 'jails': [], 'defaults': {}, 'logging': None,
              'installable': system.LINUX and not shutil.which('ufw') and not shutil.which('firewall-cmd'), 'ssh_port': ssh_port()}
    if linux_tools('ufw'):
        raw = system.run(['ufw', 'status', 'numbered'], check=False)
        verbose = system.run(['ufw', 'status', 'verbose'], check=False)
        d = re.search(r'Default:\s*(\w+) \(incoming\),\s*(\w+) \(outgoing\)(?:,\s*(\w+) \(routed\))?', verbose)
        if d:
            result['defaults'] = {'incoming': d[1], 'outgoing': d[2], 'routed': d[3]}
        lg = re.search(r'Logging:\s*(.+)', verbose)
        result['logging'] = lg[1].strip() if lg else None
        result.update(engine='ufw', active='Status: active' in raw)
        for line in raw.splitlines():
            m = re.match(r'^\[\s*(\d+)\]\s+(.+?)\s{2,}(ALLOW|DENY|REJECT|LIMIT)(?: IN| OUT|)\s+(.+?)(?:\s+#\s*(.*))?$', line)
            if m:
                result['rules'].append({'n': int(m[1]), 'to': m[2].strip(), 'action': m[3], 'from': m[4].strip(), 'comment': m[5] or ''})
        if not result['active']:   # desligado, o UFW não numera nada: mostram-se as regras guardadas
            from . import fwaccess
            result['rules'] = fwaccess.ufw_added(system.run(['ufw', 'show', 'added'], check=False))
    elif firewalld.available():
        result.update(firewalld.status())
    if linux_tools('fail2ban-client'):
        status = system.run(['fail2ban-client', 'status'], check=False)
        m = re.search(r'Jail list:\s*(.+)', status)
        for jail in [j.strip() for j in (m[1].split(',') if m else []) if j.strip()][:12]:
            detail = system.run(['fail2ban-client', 'status', jail], check=False)
            banned = re.search(r'Currently banned:\s*(\d+)', detail)
            total = re.search(r'Total banned:\s*(\d+)', detail)
            ips = re.search(r'Banned IP list:\s*(.*)', detail)
            result['jails'].append({'jail': jail, 'banned': int(banned[1]) if banned else 0, 'total': int(total[1]) if total else 0,
                                    'ips': (ips[1].split() if ips else [])[:200]})
    return result


@router.get('/firewall')
def firewall_view():
    """Leitura para o painel: `ufw status` demora ~0,4 s, por isso fica 6 s em cache (as operações limpam-no ao terminar)."""
    return cached('firewall', 6, firewall)


def fw_engine():
    """Motor de firewall gerido: ufw tem prioridade; firewalld quando é o único instalado."""
    if linux_tools('ufw'):
        return 'ufw'
    return 'firewalld' if firewalld.available() else None


def fw_apply_rule(rule, comment=''):
    if fw_engine() == 'firewalld':
        return firewalld.add_rule(rule['action'], rule['port'], rule.get('source', 'any'), comment)
    port, proto = rule['port'].split('/')
    return system.run(['ufw', rule['action'], 'from', rule.get('source', 'any'), 'to', 'any', 'port', port, 'proto', proto]
                      + (['comment', comment] if comment else []))


def fw_ensure_ssh(port):
    """Garante o acesso SSH com limite de tentativas antes de mudar política ou ativar a firewall."""
    if fw_engine() == 'firewalld':
        return firewalld.ensure_ssh(port)
    return system.run(['ufw', 'limit', f'{port}/tcp', 'comment', 'SSH limitado'])


class FirewallRule(BaseModel):
    action: str
    port: str
    source: str = 'any'
    comment: str = ''


@router.post('/firewall/rules')
def firewall_add(data: FirewallRule, request: Request):
    system.require_linux()
    if not fw_engine():
        raise HTTPException(409, 'Nenhuma firewall gerida (UFW ou firewalld) está instalada.')
    if data.action not in {'allow', 'deny', 'limit', 'reject'} or not re.fullmatch(r'\d{1,5}(?::\d{1,5})?/(tcp|udp)', data.port):
        raise HTTPException(400, 'Indica a porta como 8443/tcp e a ação permitir, negar, rejeitar ou limitar.')
    if data.source != 'any':
        try:
            ipaddress.ip_network(data.source, strict=False)
        except ValueError:
            raise HTTPException(400, 'Origem inválida: usa "any" ou um IP/rede.')
    if data.action in {'deny', 'reject'} and data.port.split('/')[0] in {'22', str(ssh_port())}:
        raise HTTPException(400, 'Recusado: esta regra podia cortar o teu acesso SSH.')
    me = request.client.host if request.client else ''
    if data.action in {'deny', 'reject'} and data.source == 'any' and data.port.split('/')[0] == os.environ.get('XDC_PORT', '8095') and not _loopback(me):
        raise HTTPException(400, 'Recusado: esta regra fechava a porta do painel e ficavas sem acesso. Permite o teu IP primeiro ou acede por túnel SSH.')
    comment = re.sub(r'[^\w .,:-]', '', data.comment)[:60]
    rule = {'action': data.action, 'port': data.port, 'source': data.source}
    return _core().enqueue(f'firewall.{data.action}.{data.port}', lambda log: fw_apply_rule(rule, comment))


def _is_ssh_rule(rule):
    return rule['action'] in {'ALLOW', 'LIMIT'} and (rule['to'].split('/')[0] in {'22', str(ssh_port()), 'ssh', 'OpenSSH'} or rule['to'].startswith('22 '))


@router.delete('/firewall/rules/{number}')
def firewall_delete(number: int):
    system.require_linux()
    rule = next((r for r in firewall()['rules'] if r['n'] == number), None)
    if not rule:
        raise HTTPException(404, 'Regra não encontrada.')
    if _is_ssh_rule(rule):
        raise HTTPException(400, 'Recusado: esta é uma regra de acesso SSH.')
    if fw_engine() == 'firewalld':
        return _core().enqueue(f'firewall.delete.{number}', lambda log: firewalld.remove_rule(rule['key']))
    target = rule['spec'] if rule.get('spec') else [str(number)]
    return _core().enqueue(f'firewall.delete.{number}', lambda log: system.run(['ufw', '--force', 'delete', *target]))


# ---------------------------------------------------------------- databases (o explorador de tabelas está em dbexplorer.py)
class DbCreate(BaseModel):
    engine: str
    name: str = Field(pattern=r'^[a-z][a-z0-9_]{1,62}$')
    user: str = Field(pattern=r'^[a-z][a-z0-9_]{1,30}$')


@router.post('/db/create')
def db_create(data: DbCreate):
    """Create a database plus a dedicated login that can only reach it. SQL goes through stdin so the
    generated password never appears in the process list."""
    engine, container = dbexplorer.split_key(data.engine)
    system.require_linux()
    existing = [d for d in system.databases() if not d.get('error') and str(d.get('engine', '')).lower().startswith('postgres' if engine == 'postgresql' else 'maria')
                and (d.get('instance') if d.get('container') else None) == container]
    if container and not existing:
        raise HTTPException(404, 'Container de base de dados não encontrado.')
    if any(d.get('name') == data.name for d in existing):
        raise HTTPException(409, 'Já existe uma base de dados com este nome.')
    password = secrets.token_urlsafe(24)
    admin_user = existing[0].get('user') if container else 'postgres'
    t = dbexplorer.Target(engine, 'postgres' if engine == 'postgresql' else 'mysql', container, admin_user or 'postgres')
    if engine == 'postgresql':
        steps = [f'CREATE ROLE "{data.user}" LOGIN PASSWORD \'{password}\';', f'CREATE DATABASE "{data.name}" OWNER "{data.user}";',
                 f'REVOKE ALL ON DATABASE "{data.name}" FROM PUBLIC;']
    else:
        host = '%' if container else 'localhost'
        steps = [f'CREATE DATABASE `{data.name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;', f"CREATE USER '{data.user}'@'{host}' IDENTIFIED BY '{password}';",
                 f"GRANT ALL PRIVILEGES ON `{data.name}`.* TO '{data.user}'@'{host}';", 'FLUSH PRIVILEGES;']
    with _core().operation_lock:
        for sql in steps:
            try:
                dbexplorer.execute(t.client(), stdin=sql + '\n', timeout=60)
            except RuntimeError as exc:
                raise HTTPException(400, str(exc)[-600:].replace(password, '••••'))
    dbexplorer.forget()
    store.audit('db.created', f'{data.engine}/{data.name} · utilizador {data.user}')
    scheme, port = ('postgresql', 5432) if engine == 'postgresql' else ('mysql', 3306)
    return {'url': f"{scheme}://{data.user}:{password}@{container or '127.0.0.1'}:{port}/{data.name}", 'password': password,
            'note': f'Ligação para outros containers na mesma rede Docker que «{container}».' if container else 'Ligação a partir deste servidor.'}


@router.get('/db/{engine}/{db}/links')
def db_links(engine: str, db: str):
    """Which sites reference this database in their protected .env (values never returned)."""
    links = []
    for site in store.sites():
        env = deploy.ROOT / site['id'] / 'shared' / '.env'
        try:
            text = env.read_text(errors='replace') if env.is_file() and not env.is_symlink() else ''
        except OSError:
            text = ''
        keys = [l.split('=', 1)[0] for l in text.splitlines() if '=' in l and re.search(r'[/:@]' + re.escape(db) + r'(\?|"|$|\b)', l)]
        if keys:
            links.append({'site': site['id'], 'name': site['name'], 'variables': keys})
    from .apis import all_apis
    for api in all_apis():
        if api.get('database') == db:
            links.append({'api': api['id'], 'name': api['name'], 'variables': ['DATABASE_URL']})
    return links


@router.get('/db/{engine}/{db}/users')
def db_users(engine: str, db: str):
    t = dbexplorer.target(engine, db)
    if t.pg:
        sql = "SELECT rolname, rolsuper, rolcanlogin, rolvaliduntil FROM pg_roles WHERE rolname !~ '^pg_' ORDER BY 1"
    else:
        sql = 'SELECT user, host FROM mysql.user ORDER BY 1'
    try:
        _, rows = t.query(sql)
    except RuntimeError as exc:
        raise HTTPException(400, str(exc))
    if t.pg:
        return [{'name': r[0], 'super': r[1] == 't', 'login': r[2] == 't', 'valid_until': r[3] or None} for r in rows]
    return [{'name': r[0], 'host': r[1]} for r in rows]


# ---------------------------------------------------------------- site analytics and logs
LOG_LINE = re.compile(r'^(\S+) \S+ \S+ \[([^\]]+)\] "(\S+) (\S+)[^"]*" (\d{3}) (\d+|-) "([^"]*)" "([^"]*)"')


def _tail(path, max_bytes=40_000_000):
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            return f.read().decode(errors='replace').splitlines()
    except OSError:
        return []


def _site(site_id):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    return site


NGINX_LOGS = Path(os.environ.get('XDC_NGINX_LOGS', '/var/log/nginx'))


def access_logs(site_id):
    """Os registos de acesso de um projeto: o do próprio site e o de cada subdomínio ligado a ele. As visitas feitas por um
    subdomínio (ex.: loja.exemplo.pt pelo Cloudflare Tunnel) ficam em xdc-sub-<nome>.access.log e antes não eram contadas."""
    names = [f'xdc-{site_id}']
    try:
        from . import zones
        names += [f"xdc-sub-{d['name']}" for d in zones.subdomains() if d.get('site') == site_id]
    except Exception:
        pass
    return [NGINX_LOGS / f'{n}.access.log' for n in dict.fromkeys(names)]


def analytics(site_id, hours):
    from .siteanalytics import is_error, is_page
    offline = bool((store.site(site_id) or {}).get('offline'))
    lines = []
    for log in access_logs(site_id):
        lines += _tail(f'{log}.1', 15_000_000) + _tail(str(log))
    since = time.time() - hours * 3600
    buckets = 24
    step = hours * 3600 / buckets
    series = [{'views': 0, 'visitors': set()} for _ in range(buckets)]
    visitors, pages, refs, status, devices, browsers = set(), collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    requests = errors = 0
    for line in lines:
        m = LOG_LINE.match(line)
        if not m:
            continue
        try:
            ts = time.mktime(time.strptime(m[2].split()[0], '%d/%b/%Y:%H:%M:%S'))
        except ValueError:
            continue
        if ts < since:
            continue
        requests += 1
        code = int(m[5])
        status[f'{code // 100}xx'] += 1
        ua = m[8]
        errors += is_error(code, ua, offline)
        if not is_page(m[3], code, m[4], ua):
            continue
        ip = m[1]
        try:
            net = str(ipaddress.ip_network(ip + ('/24' if '.' in ip else '/48'), strict=False))
        except ValueError:
            net = ip
        visitor = hashlib.sha256((net + ua + time.strftime('%Y%m%d', time.localtime(ts))).encode()).hexdigest()[:16]
        visitors.add(visitor)
        b = min(buckets - 1, int((ts - since) / step))
        series[b]['views'] += 1
        series[b]['visitors'].add(visitor)
        pages[m[4].split('?')[0][:120]] += 1
        ref = m[7]
        refs[re.sub(r'^https?://([^/]+).*', r'\1', ref) if ref not in {'-', ''} else 'Direto'] += 1
        devices['Telemóvel' if re.search(r'Mobi|Android|iPhone', ua) else 'Tablet' if re.search(r'iPad|Tablet', ua) else 'Computador'] += 1
        browsers[next((n for n, p in [('Edge', 'Edg/'), ('Chrome', 'Chrome/'), ('Firefox', 'Firefox/'), ('Safari', 'Safari/')] if p in ua), 'Outro')] += 1
    views = sum(s['views'] for s in series)
    return {'available': bool(lines), 'range_hours': hours, 'requests': requests, 'views': views, 'visitors': len(visitors),
            'error_rate': round(errors / requests * 100, 2) if requests else 0,
            'series': [{'t': since + i * step, 'views': s['views'], 'visitors': len(s['visitors'])} for i, s in enumerate(series)],
            'pages': pages.most_common(8), 'referrers': refs.most_common(6), 'status': dict(status), 'devices': devices.most_common(), 'browsers': browsers.most_common(5),
            'source': ', '.join(str(p) for p in access_logs(site_id)), 'privacy': 'Sem cookies; visitantes contados por rede /24 + navegador, por dia.'}


@router.get('/visits')
def visits():
    """Visitas das últimas 24 h a todos os sites deste servidor (registos do Nginx), para a Visão geral. As mesmas contas do ecrã do monitor."""
    from . import screen
    if not system.LINUX:
        return {'available': False, 'totals': {'visitors': 0, 'pages': 0, 'requests': 0}, 'series': [], 'top_sites': []}
    data = cached('visits', 120, screen.builtin_traffic)
    return {k: data.get(k) for k in ('available', 'generated', 'totals', 'series', 'top_sites')}


@router.get('/sites/{site_id}/analytics')
def site_analytics(site_id: str, hours: int = 168):
    _site(site_id)
    hours = max(1, min(hours, 24 * 90))
    return cached(f'analytics:{site_id}:{hours}', 60, lambda: analytics(site_id, hours))


@router.get('/sites/{site_id}/logs')
def site_logs(site_id: str, kind: str = 'access', lines: int = 150):
    site = _site(site_id)
    lines = max(10, min(lines, 1000))
    if kind in {'access', 'error'}:
        return {'log': '\n'.join(_tail(f'/var/log/nginx/xdc-{site_id}.{kind}.log', 2_000_000)[-lines:])}
    if kind == 'app' and deploy.units(site) and system.capabilities()['systemd']:
        selectors = [x for unit in deploy.units(site) for x in ('-u', unit)]
        return {'log': system.run(['journalctl', *selectors, '-n', str(lines), '--no-pager', '-o', 'short-iso'], check=False)}
    return {'log': ''}


# ---------------------------------------------------------------- domains and certificates
RESOLVERS = [('Cloudflare', '1.1.1.1', 'https://cloudflare-dns.com/dns-query'), ('Google', '8.8.8.8', 'https://dns.google/resolve'),
             ('Quad9', '9.9.9.9', 'https://dns.quad9.net:5053/dns-query')]
PROVIDERS = [('squarespace', 'Squarespace Domains', r'googledomains\.com|squarespace'), ('cloudflare', 'Cloudflare', r'cloudflare\.com'),
             ('godaddy', 'GoDaddy', r'domaincontrol\.com'), ('ptisp', 'PTisp', r'ptisp'), ('ovh', 'OVHcloud', r'ovh\.(net|com)'),
             ('namecheap', 'Namecheap', r'registrar-servers\.com'), ('route53', 'Amazon Route 53', r'awsdns'), ('ionos', 'IONOS', r'ui-dns'),
             ('hostinger', 'Hostinger', r'dns-parking|hostinger'), ('dnspt', 'DNS.pt / Amen', r'amen\.pt|dominios\.pt')]
GUIDES = {'squarespace': 'Squarespace: Domínios → o teu domínio → Definições DNS → Registos personalizados. Remove os registos A e CNAME predefinidos do Squarespace.',
          'godaddy': 'GoDaddy: Os meus produtos → DNS → Gerir zonas. Edita o registo A @ e o CNAME www.',
          'cloudflare': 'Cloudflare: liga o token da zona em Domínios → Zonas DNS e o painel cria os registos automaticamente.'}


def _doh(url, name, rtype):
    try:
        r = httpx.get(url, params={'name': name, 'type': rtype}, headers={'accept': 'application/dns-json'}, timeout=6)
        code = {'A': 1, 'NS': 2, 'CNAME': 5, 'AAAA': 28, 'MX': 15}[rtype]
        return [a['data'].rstrip('.') for a in r.json().get('Answer', []) if a.get('type') == code]
    except Exception:
        return None


def server_ips():
    configured = [ip.strip() for ip in os.environ.get('XDC_PUBLIC_IPS', '').split(',') if ip.strip()]
    if configured:
        return configured
    own = sorted({a['address'].split('%')[0] for a in system.host()['addresses'] if _public(a['address'])})
    # atrás de um router (casa, escritório) o servidor só vê o endereço local: pergunta-se o endereço público IPv4
    if not any(':' not in ip for ip in own):
        outside = external_ip()
        if outside and outside not in own:
            own = [outside, *own]
    return own


def reachability():
    """Por onde se chega a este servidor: Internet (IPv4 no próprio servidor), rede local e Tailscale."""
    configured = [ip.strip() for ip in os.environ.get('XDC_PUBLIC_IPS', '').split(',') if ip.strip() and ':' not in ip]
    public, lan, tailscale = (configured[0] if configured else None), None, None
    for entry in system.host().get('addresses', []):
        interface = entry.get('interface', '')
        try:
            a = ipaddress.ip_address(entry['address'].split('%')[0])
        except ValueError:
            continue
        if a.version != 4 or a.is_loopback or a.is_link_local:
            continue
        if _shared(a):
            if interface.startswith('tailscale'):
                tailscale = str(a)
        elif re.match(r'(docker|br-|veth|virbr|wg|tun|tap)', interface):
            continue
        elif a.is_private:
            lan = lan or str(a)
        else:
            public = public or str(a)
    return {'public': public, 'lan': lan, 'tailscale': tailscale, 'behind_nat': not public}


_external = {'at': 0.0, 'ip': None}


def external_ip():
    if not system.LINUX or os.environ.get('XDC_NO_PUBLIC_LOOKUP'):
        return None
    if time.monotonic() - _external['at'] > (1800 if _external['ip'] else 120) or not _external['at']:
        _external['at'] = time.monotonic()
        try:
            text = httpx.get('https://1.1.1.1/cdn-cgi/trace', timeout=5).text
            found = re.search(r'(?m)^ip=([0-9a-fA-F.:]+)$', text)
            _external['ip'] = found[1] if found and _public(found[1]) else None
        except Exception:
            _external['ip'] = None
    return _external['ip']


DOMAIN_RE = deploy.DOMAIN


@router.get('/domains/inspect')
def domain_inspect(domain: str):
    domain = domain.strip().lower().rstrip('.')
    if not DOMAIN_RE.fullmatch(domain):
        raise HTTPException(400, 'Domínio inválido.')
    ns = _doh(RESOLVERS[0][2], domain, 'NS') or []
    provider = next(({'id': p[0], 'name': p[1]} for p in PROVIDERS if any(re.search(p[2], n) for n in ns)), {'id': 'other', 'name': 'Outro fornecedor'} if ns else None)
    ips = server_ips()
    records = [{'type': 'A', 'host': '@', 'value': ip} for ip in ips if ':' not in ip] + [{'type': 'AAAA', 'host': '@', 'value': ip} for ip in ips if ':' in ip]
    records.append({'type': 'CNAME', 'host': 'www', 'value': domain + '.'})
    return {'domain': domain, 'nameservers': ns, 'provider': provider, 'guide': GUIDES.get(provider['id'] if provider else '', 'No painel DNS do fornecedor, cria os registos abaixo e remove registos A/AAAA/CNAME antigos para o mesmo nome. Mantém os registos MX (email).'),
            'current': {'A': _doh(RESOLVERS[0][2], domain, 'A') or [], 'AAAA': _doh(RESOLVERS[0][2], domain, 'AAAA') or [], 'www': _doh(RESOLVERS[0][2], 'www.' + domain, 'CNAME') or _doh(RESOLVERS[0][2], 'www.' + domain, 'A') or [], 'MX': _doh(RESOLVERS[0][2], domain, 'MX') or []},
            'server_ips': ips, 'records': records}


@router.get('/domains/propagation')
def domain_propagation(domain: str):
    domain = domain.strip().lower()
    if not DOMAIN_RE.fullmatch(domain):
        raise HTTPException(400, 'Domínio inválido.')
    ips = set(server_ips())
    out = []
    for name, ip, url in RESOLVERS:
        answer = _doh(url, domain, 'A')
        out.append({'resolver': name, 'ip': ip, 'answer': answer or [], 'ok': bool(answer) and bool(ips) and set(answer) <= ips, 'error': answer is None})
    from . import tunnel
    edge = tunnel.covers(domain)   # com túnel o DNS mostra endereços da Cloudflare: conta a resposta do próprio servidor
    http_ok = False
    try:
        r = httpx.get(f"{'https' if edge else 'http'}://{domain}/.well-known/xdc-check", timeout=6, follow_redirects=False)
        http_ok = r.status_code == 200 and r.text.strip() == hashlib.sha256(domain.encode()).hexdigest()[:16]
    except Exception:
        pass
    if edge:
        out = [{**r, 'ok': bool(r['answer'])} for r in out]
    return {'resolvers': out, 'all_ok': all(r['ok'] for r in out), 'http_ok': http_ok, 'server_ips': sorted(ips), 'tunnel': edge}


def domains_all():
    rows = [json.loads(r['config']) for r in store.query('SELECT config FROM domains ORDER BY name')]
    names = {r['name'] for r in rows}
    for site in store.sites():
        if site.get('domain') and site['domain'] not in names:
            rows.append({'name': site['domain'], 'site': site['id'], 'target': 'site', 'external': False, 'www': False, 'created': site.get('created_at')})
    return rows


@router.get('/domains')
def domains():
    from . import tunnel, zones
    roots = [z['name'] for z in zones.zones_all()]
    sites = {s['id']: s for s in store.sites()}
    certs = {c['name']: c for c in certificates()}
    out = []
    for d in domains_all():
        site = sites.get(d.get('site'))
        cert = next((c for c in certs.values() if d['name'] in c['domains']), None)
        # com Cloudflare Tunnel o HTTPS é da Cloudflare; um projeto num nome por baixo de um domínio principal também é um subdomínio
        out.append({**d, 'tunnel': bool(d.get('tunnel')) or tunnel.covers(d['name']), 'parent': next((z for z in roots if d['name'].endswith('.' + z)), None), 'site_name': site['name'] if site else None, 'runtime': site['runtime'] if site else None,
                    'path': f"{deploy.ROOT}/{d['site']}/current/{site['public_dir']}" if site and site['runtime'] not in deploy.PROXIED and site['runtime'] != 'app' else (('aplicação completa' if site['runtime'] == 'app' else f"proxy → 127.0.0.1:{site['port']}") if site else None),
                    'certificate': {'expires': cert['expires'], 'days': cert['days']} if cert else None})
    # domínios servidos por proxies que já existiam no servidor (Nginx do sistema ou no Docker): só leitura
    known = {d['name'] for d in out}
    detected = [d for d in discovery.snapshot()['domains'] if not d['managed'] and d['domain'] not in known]
    return {'domains': out, 'server_ips': server_ips(), 'detected': detected, 'proxies': discovery.snapshot()['proxies'], 'errors': discovery.snapshot()['errors']}


class DomainConnect(BaseModel):
    domain: str
    site: str
    www: bool = True
    https: bool = True
    email: str = ''


def _vhost(site, names):
    text = deploy.nginx_text(site)
    challenge = '\n    location = /.well-known/xdc-check { default_type text/plain; return 200 "' + hashlib.sha256(names[0].encode()).hexdigest()[:16] + '"; }'
    return text.replace(f"server_name {site['domain']};", 'server_name ' + ' '.join(names) + ';' + challenge, 1)


@router.post('/domains/connect')
def domain_connect(data: DomainConnect):
    system.require_linux()
    domain = data.domain.strip().lower()
    site = store.site(data.site)
    if not DOMAIN_RE.fullmatch(domain) or not site:
        raise HTTPException(400, 'Domínio ou site inválido.')
    if any(d['name'] == domain for d in domains_all()):
        raise HTTPException(409, 'Este domínio já está ligado.')
    if data.https and not re.fullmatch(r'[A-Za-z0-9._+%-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}', data.email):
        raise HTTPException(400, 'Indica um email válido para o certificado.')
    names = [domain] + (['www.' + domain] if data.www else [])
    config = {'name': domain, 'site': site['id'], 'target': 'site', 'external': True, 'www': data.www, 'https': data.https, 'created': time.time(), 'status': 'pending'}
    store.execute('INSERT INTO domains VALUES (?,?)', (domain, json.dumps(config)))
    store.audit('domain.connect', f'{domain} → {site["id"]}')

    def perform(log):
        path = Path('/etc/nginx/conf.d') / f"xdc-{site['id']}--{domain}.conf"
        path.write_text(_vhost(site, names))
        try:
            system.run(['nginx', '-t'])
            system.run(['systemctl', 'reload', 'nginx'])
        except Exception:
            path.unlink(missing_ok=True)
            raise
        log('Virtual host ativo: ' + ' '.join(names))
        from . import tunnel
        if tunnel.covers(domain):
            log('Domínio servido pelo Cloudflare Tunnel: o HTTPS já é feito pela Cloudflare.')
        elif data.https:
            for _ in range(40):
                if domain_propagation(domain)['all_ok']:
                    break
                log('A aguardar propagação do DNS…')
                time.sleep(30)
            else:
                raise RuntimeError('O DNS ainda não aponta para este servidor. Volta a tentar o certificado depois da propagação.')
            log(system.run(['certbot', '--nginx', '--non-interactive', '--agree-tos', '--redirect', '-m', data.email, *sum([['-d', n] for n in names], [])], timeout=300))
        config['status'] = 'active'
        store.execute('INSERT OR REPLACE INTO domains VALUES (?,?)', (domain, json.dumps(config)))
    return _core().enqueue(f'domain.{domain}.connect', perform)


def certificates():
    if not system.LINUX or not shutil.which('openssl'):
        return []

    def read():
        out = []
        for cert in sorted(glob.glob('/etc/letsencrypt/live/*/cert.pem')):
            raw = system.run(['openssl', 'x509', '-noout', '-enddate', '-issuer', '-ext', 'subjectAltName', '-in', cert], check=False)
            end = re.search(r'notAfter=(.+)', raw)
            try:
                expires = time.mktime(time.strptime(end[1].strip().replace(' GMT', ''), '%b %d %H:%M:%S %Y')) if end else None
            except ValueError:
                expires = None
            issuer = re.search(r'O\s*=\s*([^,\n]+)', raw)
            cn = re.search(r'CN\s*=\s*([^,\n]+)', raw.split('issuer', 1)[-1])
            out.append({'name': Path(cert).parent.name, 'domains': re.findall(r'DNS:([^,\s]+)', raw), 'expires': expires,
                        'days': int((expires - time.time()) // 86400) if expires else None, 'issuer': ((issuer[1] if issuer else '') + ' ' + (cn[1] if cn else '')).strip()})
        return out
    return cached('certs', 300, read)


@router.get('/certificates')
def certificates_list():
    return certificates() + discovery.external_certificates()


@router.post('/certificates/{name}/renew')
def certificate_renew(name: str):
    system.require_linux()
    if name not in {c['name'] for c in certificates()}:
        raise HTTPException(404, 'Certificado não encontrado.')
    _cache.pop('certs', None)
    return _core().enqueue(f'certificate.{name}.renew', lambda log: system.run(['certbot', 'renew', '--cert-name', name, '--force-renewal', '--non-interactive'], timeout=300))


# ---------------------------------------------------------------- docker resources
@router.get('/docker/resources')
def docker_resources():
    if not shutil.which('docker'):
        return {'installed': False, 'images': [], 'volumes': [], 'networks': [], 'stacks': []}

    def lines(args):
        return [json.loads(l) for l in system.run(args, check=False, timeout=30).splitlines() if l.startswith('{')]
    containers = system.containers()
    stacks = collections.defaultdict(list)
    for c in containers:
        m = re.search(r'com\.docker\.compose\.project=([^,]+)', c.get('Labels', ''))
        if m:
            stacks[m[1]].append({'name': c['Names'], 'state': c['State']})
    return {'installed': True, 'images': lines(['docker', 'image', 'ls', '--format', '{{json .}}']), 'volumes': lines(['docker', 'volume', 'ls', '--format', '{{json .}}']),
            'networks': lines(['docker', 'network', 'ls', '--format', '{{json .}}']), 'stacks': [{'name': k, 'services': v} for k, v in stacks.items()]}


@router.get('/docker/stats')
def docker_stats():
    if not shutil.which('docker'):
        return []
    return cached('docker-stats', 10, lambda: [json.loads(l) for l in system.run(['docker', 'stats', '--no-stream', '--format', '{{json .}}'], check=False, timeout=30).splitlines() if l.startswith('{')])


# ---------------------------------------------------------------- sessions and panel info
@router.get('/sessions')
def sessions(request: Request):
    current = hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest()
    return [{'id': r['token'][:12], 'created': r['created'], 'ip': r['ip'], 'agent': r['agent'], 'expires': r['expires'], 'current': r['token'] == current}
            for r in store.query('SELECT * FROM sessions WHERE expires>? ORDER BY created DESC', (time.time(),))]


@router.delete('/sessions/{session_id}')
def session_end(session_id: str, request: Request):
    current = hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest()
    if current.startswith(session_id):
        raise HTTPException(400, 'Usa "Terminar sessão" para a sessão atual.')
    if not re.fullmatch(r'[0-9a-f]{12}', session_id):
        raise HTTPException(400, 'Sessão inválida.')
    store.execute("DELETE FROM sessions WHERE substr(token,1,12)=?", (session_id,))
    store.audit('session.revoked', session_id)
    return {'ok': True}



# ---------------------------------------------------------------- firewall management and recommendations
DANGEROUS = {3306: 'MySQL/MariaDB', 5432: 'PostgreSQL', 6379: 'Redis', 27017: 'MongoDB', 9200: 'Elasticsearch', 11211: 'Memcached',
             2375: 'Docker API (sem TLS)', 5984: 'CouchDB', 8086: 'InfluxDB', 9000: 'PHP-FPM / admin', 15672: 'RabbitMQ admin'}
KNOWN = {80: 'HTTP', 443: 'HTTPS', 25: 'SMTP', 465: 'SMTPS', 587: 'Submission', 993: 'IMAPS', 995: 'POP3S', 53: 'DNS', 51820: 'WireGuard', 1194: 'OpenVPN'}


def ssh_port(root=Path('/etc/ssh')):
    """A porta onde o SSH escuta de facto. O sshd usa o primeiro valor que lê, e no Debian/Ubuntu os ficheiros de
    sshd_config.d entram antes do resto do sshd_config: ler só o ficheiro principal dava a porta errada e as regras que
    «garantem o SSH» abriam a porta errada (risco de ficar sem acesso)."""
    def read(path):
        try:
            return path.read_text(errors='replace')
        except OSError:
            return ''
    if not system.LINUX and root == Path('/etc/ssh'):
        return 22
    main = read(root / 'sshd_config')
    texts = []
    for line in main.splitlines():
        found = re.match(r'\s*Include\s+(\S+)', line, re.I)
        if found:
            pattern = Path(found[1]) if Path(found[1]).is_absolute() else root / found[1]
            texts += [read(p) for p in sorted(pattern.parent.glob(pattern.name))] if pattern.parent.is_dir() else []
        else:
            texts.append(line)
    m = re.search(r'(?mi)^\s*Port\s+(\d{1,5})', '\n'.join(texts))
    return int(m[1]) if m else 22


def _ssh_allowed(rules, port):
    """Há uma regra que deixa entrar o SSH de qualquer lado (uma regra «negar», ou só para um IP, não chega para não ficar de fora)."""
    return any(r.get('action') in {'ALLOW', 'LIMIT', 'ALLOW IN', 'LIMIT IN'} and r.get('from', 'Anywhere').startswith('Anywhere') and _covered([r], port)
               for r in rules)


def _covered(rules, port, proto='tcp'):
    for r in rules:
        to = r['to'].split(' ')[0]
        if to in {str(port), f'{port}/{proto}'} or to.lower() in {'openssh', 'ssh'} and port == ssh_port() or ('nginx' in to.lower() and port in {80, 443}):
            return r
    return None


@router.get('/firewall/recommendations')
def firewall_recommendations(request: Request):
    fw = cached('firewall', 6, firewall)
    rules, recs = fw['rules'], []
    sp = ssh_port()
    add = lambda **r: recs.append({'applied': False, **r})
    if not fw['engine']:
        pkg = 'firewalld' if shutil.which('dnf') or shutil.which('yum') else 'ufw'
        add(id='install-ufw', level='critical', title=f'Instalar a firewall {pkg.upper() if pkg == "ufw" else pkg}', detail='Nenhuma firewall ativa foi detetada. É simples, auditável e gerida por este painel.', op='install', package=pkg)
    public = [p for p in ports() if p['exposure'] == 'public']
    ssh_rule = _covered(rules, sp)
    if not ssh_rule or ssh_rule['action'] == 'ALLOW':
        add(id='ssh', level='critical' if not ssh_rule else 'info', title=f'SSH na porta {sp}: permitir com limite de tentativas',
            detail='Garante o teu acesso antes de ativar a firewall e trava ataques de força bruta (6 ligações em 30 s).',
            rule={'action': 'limit', 'port': f'{sp}/tcp', 'source': 'any', 'comment': 'SSH limitado'}, applied=bool(ssh_rule and ssh_rule['action'] == 'LIMIT'))
    web = shutil.which('nginx') or any(p['port'] in {80, 443} for p in public)
    if web:
        for port, label in [(80, 'HTTP'), (443, 'HTTPS')]:
            add(id=f'web-{port}', level='warning', title=f'Permitir {label} ({port}/tcp)', detail='Necessário para os sites, APIs e emissão de certificados Let’s Encrypt.',
                rule={'action': 'allow', 'port': f'{port}/tcp', 'source': 'any', 'comment': label}, applied=bool(_covered(rules, port)))
    panel_port = int(os.environ.get('XDC_PORT', '8095'))
    me = request.client.host if request.client else ''
    tunnel_required = _core().tunnel_only()
    if any(p['port'] == panel_port for p in public):
        if tunnel_required:
            # Com o túnel obrigatório o painel recusa quem vem da rede; fechar a porta é só uma camada a mais.
            add(id='panel', level='info', title=f'Porta {panel_port} aberta: o painel só responde por túnel SSH', optional=True,
                detail='O acesso pela rede já é recusado pelo painel. Fechar também a porta na firewall é uma camada extra.',
                rule={'action': 'deny', 'port': f'{panel_port}/tcp', 'source': 'any', 'comment': 'Painel XDC'}, applied=bool(_covered(rules, panel_port)))
        elif not _loopback(me):
            # Estás a aceder pela rede (IP público ou da LAN): bloquear a porta cortava-te o acesso. Só o teu IP fica permitido.
            add(id='panel', level='critical', title=f'Painel exposto na porta {panel_port}: permitir só o teu IP ({me})',
                detail='O painel deve ficar atrás do Nginx com HTTPS ou de um túnel SSH. Esta regra limita o acesso direto ao teu IP atual e bloqueia os restantes.',
                rule={'action': 'allow', 'port': f'{panel_port}/tcp', 'source': me, 'comment': 'Painel XDC (admin)'}, applied=bool(_covered(rules, panel_port)), then_deny=True)
        else:
            add(id='panel', level='critical', title=f'Painel exposto publicamente na porta {panel_port}', detail='Estás a aceder por túnel SSH, por isso bloquear a porta é seguro. Usa depois o Nginx com HTTPS se quiseres acesso direto.',
                rule={'action': 'deny', 'port': f'{panel_port}/tcp', 'source': 'any', 'comment': 'Painel XDC'}, applied=bool(_covered(rules, panel_port)))
    # 0.9 · a porta interna de um projeto servido pelo Nginx ou pelo túnel não precisa de estar aberta à rede: quem a usa contorna o
    # Nginx (sem HTTPS, sem limites, sem «Acesso privado»). Fechá-la na firewall não muda nada ao site (o Nginx e o túnel ligam por
    # 127.0.0.1). Conta para a nota de proteção, ao contrário das portas desconhecidas, que são só para rever.
    project_ports = {int(s['port']): s for s in store.sites() if s.get('port') and s.get('deployed_at') and s.get('access') != 'port' and s.get('runtime') not in ('static', 'php')}
    for p in public:
        site = project_ports.get(p['port'])
        if site and p['proto'] == 'TCP' and p['port'] not in {80, 443, sp, panel_port}:
            add(id=f'project-port-{p["port"]}', level='warning', title=f'Porta interna de «{site.get("name") or site["id"]}» acessível pela rede ({p["port"]}/tcp)',
                detail='O site é servido pelo Nginx ou pelo túnel, que ligam por 127.0.0.1. Fechar a porta impede que alguém contorne o HTTPS e as proteções do Nginx; o site continua igual.',
                rule={'action': 'deny', 'port': f'{p["port"]}/tcp', 'source': 'any', 'comment': f'Interna de {site["id"]}'[:40]}, applied=bool(_covered(rules, p['port'])))
            continue
        if p['port'] in DANGEROUS and p['proto'] == 'TCP':
            add(id=f'deny-{p["port"]}', level='critical', title=f'{DANGEROUS[p["port"]]} acessível da Internet ({p["port"]}/tcp)',
                detail=f'O processo {p["process"]} escuta em {p["address"]}. Serviços de dados devem escutar apenas em 127.0.0.1; bloqueia a porta já.',
                rule={'action': 'deny', 'port': f'{p["port"]}/tcp', 'source': 'any', 'comment': DANGEROUS[p['port']]}, applied=bool(_covered(rules, p['port'])))
        elif p['port'] not in {80, 443, sp, panel_port} and p['port'] not in DANGEROUS and not _covered(rules, p['port'], p['proto'].lower()):
            known = KNOWN.get(p['port'])
            add(id=f'review-{p["port"]}-{p["proto"]}', level='info', title=f'Porta {p["port"]}/{p["proto"].lower()} aberta por {p["process"]}' + (f' ({known})' if known else ''),
                detail='Com a política "negar entradas" fica bloqueada. Permite-a só se for um serviço público intencional.',
                rule={'action': 'allow', 'port': f'{p["port"]}/{p["proto"].lower()}', 'source': 'any', 'comment': known or p['process'][:40]}, optional=True)
    docker_public = [p for p in ports() if p['exposure'] == 'docker']
    for p in docker_public:
        if p['port'] in DANGEROUS and p['proto'] == 'TCP':
            add(id=f'docker-data-{p["port"]}', level='critical', title=f'{DANGEROUS[p["port"]]} publicado na rede pelo Docker ({p["address"]}:{p["port"]})',
                detail=f'Quem alcança este endereço liga-se diretamente à base de dados e a firewall não o impede. Publica como 127.0.0.1:{p["port"]}:{p["port"]} no compose, ou limita o acesso na rede.', op='info')
    if docker_public:
        add(id='docker', level='warning', title=f'{len(docker_public)} portas publicadas pelo Docker contornam o UFW',
            detail='O Docker escreve regras iptables próprias. Publica as portas como 127.0.0.1:PORTA:PORTA e expõe-nas através do Nginx.', op='info')
    if fw['engine'] in {'ufw', 'firewalld'} and fw['defaults'].get('incoming') not in {'deny', 'reject'}:
        add(id='default-deny', level='critical', title='Política padrão: negar ligações de entrada', detail='Tudo o que não tiver uma regra explícita fica bloqueado.', op='default')
    if fw['engine'] in {'ufw', 'firewalld'} and not fw['active']:
        add(id='enable', level='critical', title='Ativar a firewall', detail=f'É ativada depois de garantir a regra SSH na porta {sp}.', op='enable')
    if not shutil.which('fail2ban-client'):
        add(id='fail2ban', level='warning', title='Instalar o Fail2ban', detail='Bloqueia automaticamente IPs com tentativas repetidas de login (SSH, Nginx).', op='install', package='fail2ban')
    # ---- camadas extra: deteção, regras inseguras, SSH, painel e kernel
    tunnel = _core().tunnel_only()
    if fw['engine'] == 'ufw' and fw['active'] and (fw.get('logging') or '').lower().startswith('off'):
        add(id='logging', level='warning', title='Registar as ligações bloqueadas', detail='Sem registos não sabes quem tentou entrar. O nível «low» é leve e rotativo (/var/log/ufw.log).', op='logging')
    for r in rules:
        port = re.match(r'^(\d{1,5})(?:/(tcp|udp))?', r['to'])
        anywhere = r['from'].lower().startswith('anywhere')
        if r['action'] == 'ALLOW' and port and int(port[1]) in DANGEROUS and anywhere:
            add(id=f'unsafe-{port[1]}', level='critical', title=f'Regra insegura: {DANGEROUS[int(port[1])]} aberto à Internet ({r["to"]})',
                detail='Bases de dados e caches nunca devem aceitar ligações da Internet. Remove a regra e acede por túnel SSH ou por uma origem restrita.',
                op='remove', rule={'action': 'allow', 'port': f'{port[1]}/{port[2] or "tcp"}', 'source': 'any', 'comment': ''})
        elif r['action'] == 'ALLOW' and r['to'].lower().startswith('anywhere') and anywhere and not _private_interface(r['to']):
            add(id=f'allow-all-{r["n"]}', level='critical', title=f'A regra {r["n"]} permite todo o tráfego de entrada',
                detail='Esta regra anula a política «negar entradas». Remove-a na tabela de regras e deixa só as portas necessárias.', op='info')
    if not tunnel and any(p['port'] == panel_port for p in public):
        add(id='tunnel', level='warning', title='Exigir túnel SSH para aceder ao painel',
            detail='O painel está acessível diretamente pela rede. Com o túnel obrigatório só quem tem SSH ao servidor o consegue abrir' + (' (a tua ligação direta atual é cortada; abre o túnel antes).' if not _loopback(me) else '.'), op='panel-tunnel')
    try:
        from . import hardware
        facts = hardware.collect_facts()
        sshd = facts.get('sshd') or {}
        kernel_pending = [p for p in hardware.build_plan(facts=facts) if p['group'] == 'Segurança' and p['status'] == 'todo' and p['op'] != 'manual']
    except Exception:
        sshd, kernel_pending = {}, []
    if sshd.get('passwordauthentication') == 'yes':
        add(id='ssh-password', level='warning', title='O SSH aceita palavra-passe', detail='Ataques de força bruta visam sobretudo palavras-passe. Adiciona a tua chave SSH (Servidor → Acessos) e depois define PasswordAuthentication no.', op='info')
    if sshd.get('permitrootlogin') == 'yes':
        add(id='ssh-root', level='warning', title='O SSH permite login direto como root', detail='Usa um utilizador normal com sudo e define PermitRootLogin no.', op='info')
    if kernel_pending:
        add(id='kernel-sec', level='warning', title=f'{len(kernel_pending)} ajustes de segurança do kernel em falta', detail='Proteções de rede e do sistema (SYN flood, redirecionamentos, dmesg…). Aplica-as em Servidor → Ajustes.', op='info', link='#server/ajustes')
    if shutil.which('fail2ban-client') and not any(j['jail'] == 'sshd' for j in (fw.get('jails') or [])):
        add(id='f2b-sshd', level='warning', title='Ativar a proteção SSH do Fail2ban', detail='O Fail2ban está instalado mas sem a jail «sshd»: tentativas repetidas de login não são bloqueadas.', op='f2b-config')
    order = {'critical': 0, 'warning': 1, 'info': 2}
    categories = {'install-ufw': 'Base', 'enable': 'Base', 'default-deny': 'Base', 'ssh': 'Acesso', 'ssh-password': 'Acesso', 'ssh-root': 'Acesso', 'panel': 'Painel', 'tunnel': 'Painel',
                  'docker': 'Docker', 'fail2ban': 'Deteção', 'f2b-sshd': 'Deteção', 'logging': 'Deteção', 'kernel-sec': 'Sistema'}
    for r in recs:
        key = r['id']
        r['category'] = categories.get(key) or ('Serviços web' if key.startswith('web-') else 'Portas e regras')
    recs.sort(key=lambda r: (r['applied'], order[r['level']]))
    pending = [r for r in recs if not r['applied'] and r.get('op') != 'info' and not r.get('optional')]
    score = max(0, 100 - sum({'critical': 25, 'warning': 10, 'info': 0}[r['level']] for r in pending))
    done = lambda rid: not any(r['id'] == rid and not r['applied'] for r in recs)
    exposed = any(r['level'] == 'critical' and not r['applied'] and (r['id'].startswith(('deny-', 'unsafe-', 'allow-all', 'docker-data-')) or r['id'] == 'panel') for r in recs)
    posture = [
        {'key': 'firewall', 'label': 'Firewall', 'state': 'ok' if fw['active'] else 'bad', 'detail': (fw['engine'] or 'não instalada') + (' ativa' if fw['active'] else ' inativa')},
        {'key': 'policy', 'label': 'Entradas bloqueadas por omissão', 'state': 'ok' if fw['defaults'].get('incoming') in {'deny', 'reject'} else 'bad', 'detail': fw['defaults'].get('incoming') or '—'},
        {'key': 'ssh', 'label': 'SSH com limite de tentativas', 'state': 'ok' if any(r['action'] == 'LIMIT' for r in rules) else 'warn', 'detail': f'porta {sp}'},
        {'key': 'panel', 'label': 'Painel só por túnel', 'state': 'ok' if tunnel else 'warn', 'detail': 'túnel SSH obrigatório' if tunnel else 'acesso direto permitido'},
        {'key': 'f2b', 'label': 'Fail2ban', 'state': 'ok' if any(j['jail'] == 'sshd' for j in (fw.get('jails') or [])) else 'warn', 'detail': f"{len(fw.get('jails') or [])} jails" if fw.get('jails') else 'inativo'},
        {'key': 'ports', 'label': 'Portas sensíveis fechadas', 'state': 'bad' if exposed else 'ok', 'detail': 'há portas sensíveis acessíveis pela rede' if exposed else 'sem bases de dados expostas'},
        {'key': 'kernel', 'label': 'Proteções do kernel', 'state': 'ok' if done('kernel-sec') else 'warn', 'detail': 'sysctl de segurança'},
    ]
    grade = 'A' if score >= 90 else 'B' if score >= 75 else 'C' if score >= 55 else 'D'
    return {'recommendations': recs, 'score': score, 'grade': grade, 'posture': posture, 'tunnel_only': tunnel, 'ssh_port': sp, 'engine': fw['engine'], 'active': fw['active'], 'your_ip': me}


F2B_FILE = Path('/etc/fail2ban/jail.d/xdc.local')


def f2b_configure(ssh_port_number):
    """Jail do SSH ativa, bloqueio de 1 h que dobra a cada reincidência e 5 tentativas em 10 minutos."""
    F2B_FILE.parent.mkdir(parents=True, exist_ok=True)
    F2B_FILE.write_text('# Managed by XDC Control\n[DEFAULT]\nbantime = 1h\nfindtime = 10m\nmaxretry = 5\nbantime.increment = true\nbantime.maxtime = 4w\n\n'
                        f'[sshd]\nenabled = true\nport = {int(ssh_port_number)}\n')
    system.run(['systemctl', 'enable', 'fail2ban'], check=False)
    system.run(['systemctl', 'restart', 'fail2ban'], check=False)
    return f'Fail2ban configurado: jail sshd na porta {ssh_port_number}, bloqueio de 1 h com escalada.'


class ApplyRecs(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=50)


@router.post('/firewall/apply')
def firewall_apply(data: ApplyRecs, request: Request):
    system.require_linux()
    recs = {r['id']: r for r in firewall_recommendations(request)['recommendations']}
    chosen = [recs[i] for i in data.ids if i in recs and not recs[i]['applied']]
    if not chosen:
        raise HTTPException(400, 'Nada para aplicar.')
    me = request.client.host if request.client else ''
    for r in chosen:
        if r.get('rule') and r['rule']['action'] in {'deny', 'reject'} and r['rule']['port'].split('/')[0] == os.environ.get('XDC_PORT', '8095') and not _loopback(me):
            raise HTTPException(400, 'Recusado: esta regra fechava a porta do painel e ficavas sem acesso. Acede por túnel SSH ou permite só o teu IP.')
    sp = ssh_port()

    def perform(log):
        rank = lambda r: 0 if r.get('op') == 'install' else 1 if r['id'] == 'ssh' else 2 if r.get('rule') else 3 if r.get('op') == 'default' else 5 if r.get('op') in {'panel-tunnel'} else 4
        if any(r.get('op') in {'enable', 'default'} for r in chosen) and not _ssh_allowed(firewall()['rules'], sp):
            log(fw_ensure_ssh(sp))
            log(f'Regra SSH {sp}/tcp garantida antes de alterar a política.')
        for r in sorted(chosen, key=rank):
            if r.get('op') == 'install':
                log(f"A instalar {r['package']}…")
                log(system.install(r['package']))
                if r['package'] in {'fail2ban', 'firewalld'}:
                    system.run(['systemctl', 'enable', '--now', r['package']], check=False)
                if r['package'] == 'fail2ban':
                    log(f2b_configure(sp))
            elif r.get('op') == 'remove' and r.get('rule'):
                spec = r['rule']['port']
                if not re.fullmatch(r'\d{1,5}/(tcp|udp)', spec):
                    raise RuntimeError('Regra inválida.')
                if fw_engine() == 'firewalld':
                    log(firewalld.remove_rule('port:' + spec))
                else:
                    log(system.run(['ufw', '--force', 'delete', 'allow', spec]))
            elif r.get('op') == 'logging':
                log(system.run(['ufw', 'logging', 'low']))
            elif r.get('op') == 'f2b-config':
                log(f2b_configure(sp))
            elif r.get('op') == 'panel-tunnel':
                store.set_setting('panel:access', {'tunnel_only': True})
                _core()._access_cache['at'] = 0
                log('O painel passa a aceitar apenas ligações por túnel SSH.')
            elif r.get('rule'):
                rule = r['rule']
                log(fw_apply_rule(rule, re.sub(r'[^\w .,:-]', '', rule['comment'])[:60]))
                if r.get('then_deny'):
                    log(fw_apply_rule({'action': 'deny', 'port': rule['port'], 'source': 'any'}, 'Painel XDC (resto)'))
            elif r.get('op') == 'default':
                if fw_engine() == 'firewalld':
                    log(firewalld.set_default('deny'))
                else:
                    log(system.run(['ufw', 'default', 'deny', 'incoming']))
                    log(system.run(['ufw', 'default', 'allow', 'outgoing']))
            elif r.get('op') == 'enable':
                log(firewalld.set_state(True) if fw_engine() == 'firewalld' else system.run(['ufw', '--force', 'enable']))
        _cache.pop('ports', None)
    store.audit('firewall.recommendations', ', '.join(r['id'] for r in chosen))
    return _core().enqueue('firewall.apply', perform)


class FirewallState(BaseModel):
    enabled: bool


@router.post('/firewall/state')
def firewall_state(data: FirewallState):
    system.require_linux()
    if not fw_engine():
        raise HTTPException(409, 'Nenhuma firewall gerida (UFW ou firewalld) está instalada.')
    sp = ssh_port()
    engine = fw_engine()

    def perform(log):
        if data.enabled:
            if engine == 'firewalld':
                log(firewalld.ensure_ssh(sp))
                log(firewalld.set_state(True))
                return
            if not _ssh_allowed(firewall()['rules'], sp):
                log(fw_ensure_ssh(sp))
            log(system.run(['ufw', '--force', 'enable']))
        elif engine == 'firewalld':
            log(firewalld.set_state(False))
        else:
            log(system.run(['ufw', 'disable']))
    return _core().enqueue('firewall.' + ('enable' if data.enabled else 'disable'), perform)


class FirewallDefault(BaseModel):
    incoming: str


@router.post('/firewall/default')
def firewall_default(data: FirewallDefault):
    system.require_linux()
    if data.incoming not in {'deny', 'reject', 'allow'}:
        raise HTTPException(400, 'Política inválida.')
    sp = ssh_port()

    def perform(log):
        if data.incoming != 'allow' and not _ssh_allowed(firewall()['rules'], sp):
            log(fw_ensure_ssh(sp))
        log(firewalld.set_default(data.incoming) if fw_engine() == 'firewalld' else system.run(['ufw', 'default', data.incoming, 'incoming']))
    return _core().enqueue('firewall.default.' + data.incoming, perform)


# ---------------------------------------------------------------- notifications (server alerts, updates, failures)
def _disk_trend():
    rows = store.query('SELECT time, disk FROM metric_points WHERE time>? ORDER BY time', (time.time() - 7 * 86400,))
    if len(rows) < 20:
        return None
    n = len(rows)
    xs, ys = [r['time'] for r in rows], [r['disk'] for r in rows]
    mx, my = sum(xs) / n, sum(ys) / n
    den = sum((x - mx) ** 2 for x in xs)
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0
    per_day = slope * 86400
    days = (90 - ys[-1]) / per_day if per_day > 0.01 else None
    return {'per_day': round(per_day, 3), 'current': ys[-1], 'days_to_90': round(days) if days else None}


LOGIN_ALERT = 5        # entradas falhadas na última hora a partir das quais se avisa


def notifications():
    from . import apis, gitops
    core = _core()
    metric = core.latest or system.sample()
    out = []
    add = lambda level, title, detail, href='', kind='alert', **extra: out.append({'id': hashlib.sha1((kind + title).encode()).hexdigest()[:10], 'level': level, 'title': title, 'detail': detail, 'href': href, 'kind': kind, **extra})
    panel = store.setting('panel:status') or {}
    if panel.get('available') and panel.get('latest') and store.setting('panel:dismissed') != panel['latest']['sha']:
        n = (panel.get('compare') or {}).get('ahead_by')
        add('update', 'Atualização do painel disponível', f"{n} commit(s) novos · {panel['latest']['message']}" if n else panel['latest']['message'], '#settings/atualizacoes', 'panel-update', sha=panel['latest']['sha'])
    for kind, rows, label in [('site', store.sites(), 'sites'), ('api', apis.all_apis(), 'apis')]:
        for p in rows:
            st = store.setting(gitops.status_key(kind, p['id']))
            if st and st.get('behind'):
                ahead = (st.get('compare') or {}).get('ahead_by')
                add('update', f"{p['name']}: nova versão no GitHub", f"{ahead or 'Novos'} commit(s) em {p.get('branch')} · {st['remote']['message']}", f"#{label}/{p['id']}?tab=git", 'project-update', auto=bool(p.get('auto_deploy')))
    for r in system.recommendations(metric):
        if r['level'] == 'warning':
            add('warning', r['title'], r['detail'], '#server', 'metrics')
    trend = _disk_trend()
    if trend and trend['days_to_90'] and trend['days_to_90'] < 60:
        add('warning', f"O disco chega a 90% em ~{trend['days_to_90']} dias", f"Cresce {trend['per_day']} pontos percentuais por dia.", '#server/armazenamento', 'disk')
    if system.capabilities()['systemd']:
        for unit in [l.split()[0] for l in system.run(['systemctl', '--failed', '--no-legend', '--plain'], check=False).splitlines() if l.split()][:5]:
            add('danger', f'{unit} falhou', 'Consulta o journal do serviço antes de o reiniciar.', '#services', 'service')
    denied = store.query("SELECT detail, time FROM audit WHERE action='vigil.tunnel.denied' AND time>? ORDER BY id DESC LIMIT 1",
                         (time.time() - 86400,))
    if denied:
        add('warning', 'Tentativa de acesso bloqueada pela Vigil', 'Os detalhes estão na Auditoria.', '#settings/auditoria',
            'vigil-access', time=denied[0]['time'])
    wrong = store.query("SELECT COUNT(*) AS n, MAX(time) AS t FROM audit WHERE action='session.login.failed' AND time>?", (time.time() - 3600,))[0]
    if wrong['n'] >= LOGIN_ALERT:
        add('danger', 'Várias entradas falhadas no painel', 'Alguém está a tentar adivinhar uma palavra-passe. A origem está na Auditoria.', '#settings/auditoria',
            'login-failed', time=wrong['t'])
    for c in certificates():
        if c['days'] is not None and c['days'] < 21:
            add('warning', f"Certificado {c['name']} expira em {c['days']} dias", 'Confirma que o DNS aponta para este servidor e renova.', '#domains/certificados', 'cert')
    # uma operação falhada deixa de alertar quando, depois dela, correu bem outra operação sobre o mesmo assunto
    # (repetir «tunnel.x.enable», ou remover o domínio que falhou ao criar): o problema já foi resolvido
    def resolved(job):
        subject = job['kind'].rsplit('.', 1)[0]
        return bool(store.query("SELECT 1 FROM jobs WHERE status='success' AND finished>? AND kind IN (?,?) LIMIT 1", (job['finished'], job['kind'], subject + '.delete')))
    failed = [j for j in store.query("SELECT kind, finished, id FROM jobs WHERE status='failed' AND finished>? ORDER BY finished DESC LIMIT 20", (time.time() - 86400,)) if not resolved(j)]
    for j in failed[:3]:
        add('danger', f"Operação falhada: {j['kind']}", 'Abre o log da operação para ver o erro.', '', 'job', job=j['id'], time=j['finished'])
    if system.LINUX:
        from . import backupsets
        copies = backupsets.status()
        if copies['failed']:
            add('danger', 'A última cópia de segurança falhou', 'Abre Definições → Backups para ver o motivo.', '#settings/backups', 'backup')
        elif copies['overdue']:
            add('warning', 'Há cópias de segurança em atraso', 'A cópia agendada não correu a tempo.', '#settings/backups', 'backup')
        elif not copies['enabled']:
            add('warning', 'Sem cópias de segurança automáticas', 'Se o disco avariar, perdes os dados. Configura um destino em poucos minutos.', '#settings/backups', 'backup')
        if copies['enabled'] and store.setting('backup:key') and not store.setting('backup:key_saved'):
            # 0.9 · sem a chave guardada fora do servidor, as cópias não servem de nada se o servidor morrer
            add('warning', 'Chave de recuperação dos backups por guardar', 'Sem ela não consegues abrir as cópias noutro servidor. Descarrega-a e guarda-a fora deste servidor.', '#settings/backups', 'backup-key')
        from . import heartbeat, restoretest
        tested = restoretest.summary()
        if tested['last'] and tested['ok'] is False:
            add('danger', 'O restauro de teste das cópias falhou', 'Uma cópia que não se restaura não protege nada. Abre o relatório em Definições → Backups.', '#settings/backups', 'restore-test')
        beat = heartbeat.public()
        if beat['mode'] and beat['level'] == 'warn' and (beat['runtime'].get('failures') or 0) >= 5:
            add('warning', 'O vigia externo não recebe os sinais', f"Há {beat['runtime']['failures']} minutos que o sinal falha ({beat['runtime'].get('last_error') or '?'}). O vigia pode avisar que o servidor está em baixo.", '#settings/alertas', 'heartbeat')
    if system.LINUX and system.host_extra().get('reboot_required'):
        add('warning', 'Reinício do servidor pendente', 'Foram instaladas atualizações que exigem reiniciar o sistema.', '#server/sistema', 'reboot')
    out.extend(advice())
    return out


def advice():
    """Verificação de boas práticas: o que falta para o servidor estar gerido como deve ser. São conselhos (nível «info»): aparecem nas
    notificações mas não contam como alertas, não vão por email nem para o ecrã do monitor."""
    out = []
    add = lambda title, detail, href: out.append({'id': hashlib.sha1(('advice' + title).encode()).hexdigest()[:10], 'level': 'info', 'title': title, 'detail': detail, 'href': href, 'kind': 'advice'})
    try:
        admins = store.query("SELECT username, totp_enabled FROM users WHERE role='admin' OR role IS NULL")
        if any(not u.get('totp_enabled') for u in admins):
            add('Administrador sem verificação em dois passos', 'Quem souber a palavra-passe entra e abre um terminal como root. Ativa o segundo passo (aplicação de códigos) na conta de cada administrador.', '#settings/utilizadores')
        from . import alerts, apis, ops
        cfg = alerts.config()
        if not cfg.get('enabled') or not alerts.any_channel(cfg):
            add('Alertas desligados', 'Se um serviço falhar, o disco encher ou um site cair, ninguém é avisado. Liga um canal (email, Telegram, Discord, Slack, ntfy…) em poucos minutos.', '#settings/alertas')
        if (store.sites() or apis.all_apis()) and not any(m.get('enabled') for m in ops.monitors()):
            add('Sites sem monitor de disponibilidade', 'O painel pode verificar os teus sites de minuto a minuto e avisar quando deixam de responder.', '#server/uptime')
    except Exception:       # um conselho nunca pode impedir as notificações de aparecer
        pass
    return out


@router.get('/notifications')
def notifications_list():
    return cached('notifications', 15, notifications)
