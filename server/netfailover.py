# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:9f14d03434674350 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Ligações de rede com failover automático: cabo, Wi-Fi, pen/modem 4G/5G e telemóvel (partilha por USB ou Bluetooth).

- Deteta as interfaces (NetworkManager/nmcli; sem ele, /sys/class/net e ip) e mostra estado, IP, gateway, sinal e tempo de resposta.
- A ordem de prioridade aplica-se com métricas de rota, sem derrubar ligações. As placas que o NetworkManager não gere (por exemplo o
  cabo em Debian, que fica com o ifupdown/dhcpcd) recebem uma rota própria, marcada com ROUTE_PROTO para se poder retirar.
- Um monitor testa a internet real em cada interface. Só troca após N falhas seguidas e só volta à principal após M sucessos (histerese).
- As ligações «só reserva» são testadas raramente, para poupar dados, e de imediato quando a principal falha.
- Dá para escolher à mão a ligação em uso e simular uma falha; as duas coisas acabam sozinhas.
- Cada troca fica no histórico (de, para, motivo, duração do corte) e segue pelos alertas existentes.
- Ações que podem cortar o acesso exigem palavra-passe, ficam na auditoria e têm reversão automática em 60 s se não forem confirmadas.
- A palavra-passe do Wi-Fi vai ao nmcli por stdin: nunca em argumentos, registos nem auditoria. Os dados móveis estão em modem.py."""
import hashlib
import ipaddress
import os
import re
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import accounts, modem, store, system

router = APIRouter(prefix='/api/netfo')   # tudo só para administradores (accounts.ADMIN_ONLY / ADMIN_READ)
KEY, HISTORY_KEY, DATA_KEY, PIN_KEY = 'netfo:config', 'netfo:history', 'netfo:data', 'netfo:pin'
TARGETS = ('1.1.1.1', '8.8.8.8', '9.9.9.9')
HTTP_CHECK = 'http://connectivitycheck.gstatic.com/generate_204'
KINDS = ('ethernet', 'wifi', 'modem', 'phone')
METERED = ('modem', 'phone')
KIND_LABEL = {'ethernet': 'Cabo', 'wifi': 'Wi-Fi', 'modem': 'Pen 4G/5G', 'phone': 'Telemóvel'}
ROLES = ('auto', 'backup', 'off')
DEFAULTS = {'enabled': False, 'order': list(KINDS), 'modem_backup_only': True, 'limit_mb': 0, 'fails': 3, 'recover': 6, 'interval': 5,
            'backup_probe': 60, 'max_ms': 0, 'limit_action': 'warn', 'limit_day': 1, 'notify': True, 'targets': [], 'ifaces': {}}
ROLLBACK_SECONDS = 60
DRILL_SECONDS = 60
HISTORY_MAX = 100
TRAIL_MAX = 30
ROUTE_PROTO = '197'
OFF_METRIC = 9000
_lock = threading.Lock()
_runtime = {'active': None, 'fails': {}, 'oks': {}, 'down_since': {}, 'last_probe': {}, 'health': {}, 'thread': None}
_live = {'trail': {}, 'ms': {}, 'drill': None, 'offline_since': None, 'applied': 0, 'mode_for': None, 'chosen': False}
_pending = {}


def supported():
    return bool(system.LINUX and (shutil.which('nmcli') or Path('/sys/class/net').exists()))


# ---------------------------------------------------------------- execução
def _run(args, timeout=15, stdin=None):
    """Corre um comando e devolve (código, saída). Nunca levanta exceção. LC_ALL=C: a saída é lida por este código."""
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout, input=stdin, env={**os.environ, 'LC_ALL': 'C'})
        return r.returncode, (r.stdout or '') + (r.stderr or '')
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, str(exc)


def _out(args, timeout=15):
    code, out = _run(args, timeout)
    return out if code == 0 else ''


# ---------------------------------------------------------------- leitura (funções puras, testadas com saídas simuladas)
def split_terse(line):
    """Divide uma linha do `nmcli -t`: separador «:» com «\\:» e «\\\\» escapados."""
    parts, cur, i = [], '', 0
    while i < len(line):
        c = line[i]
        if c == '\\' and i + 1 < len(line):
            cur += line[i + 1]
            i += 2
            continue
        if c == ':':
            parts.append(cur)
            cur = ''
        else:
            cur += c
        i += 1
    parts.append(cur)
    return parts


def kind_of(name, nm_type='', driver='', vendor=''):
    """Cabo, Wi-Fi, pen ou telemóvel. Pens, telemóveis e placas de rede USB usam os mesmos controladores: o fabricante desempata."""
    n = name.lower()
    if nm_type == 'wifi' or n.startswith(('wl', 'wlan')):
        return 'wifi'
    if nm_type == 'bt' or n.startswith('bnep') or driver == 'ipheth' or vendor in modem.PHONE_VENDORS:
        return 'phone'
    if nm_type == 'gsm' or n.startswith(('ww', 'ppp')) or vendor in modem.MODEM_VENDORS:
        return 'modem'
    if vendor in modem.ADAPTER_VENDORS:
        return 'ethernet'
    if driver in ('rndis_host', 'cdc_ether', 'cdc_ncm', 'qmi_wwan', 'cdc_mbim', 'huawei_cdc_ncm') or n.startswith('usb'):
        return 'modem'
    return 'ethernet'


def parse_devices(text):
    """`nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device` -> lista de dicionários."""
    rows = []
    for line in text.splitlines():
        p = split_terse(line)
        if len(p) < 4 or p[0].startswith('t2_') or p[1] in ('loopback', 'bridge', 'tun', 'wireguard', 'veth', 'dummy', 'bond', 'vlan', 'wifi-p2p') or system.is_virtual_nic(p[0]):
            continue
        rows.append({'name': p[0], 'nm_type': p[1], 'state': p[2], 'connection': p[3]})
    return rows


def parse_ip_ifaces(text):
    """`nmcli -t -f GENERAL.DEVICE,GENERAL.IP-IFACE device show` -> {'cdc-wdm0': 'wwan0'}: num modem, quem tem o IP é outra interface."""
    out, device = {}, ''
    for line in text.splitlines():
        p = split_terse(line)
        value = ':'.join(p[1:])
        if p[0] == 'GENERAL.DEVICE':
            device = value
        elif p[0] == 'GENERAL.IP-IFACE' and device and value:
            out[device] = value
    return out


def parse_wifi_list(text):
    """`nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY,BSSID dev wifi list` -> redes únicas (a melhor por SSID)."""
    best = {}
    for line in text.splitlines():
        p = split_terse(line)
        if len(p) < 4 or not p[1]:
            continue
        net = {'in_use': p[0].strip() == '*', 'ssid': p[1], 'signal': int(p[2] or 0), 'security': p[3] or 'Aberta'}
        old = best.get(net['ssid'])
        if not old or net['in_use'] or (not old['in_use'] and net['signal'] > old['signal']):
            best[net['ssid']] = net
    return sorted(best.values(), key=lambda n: (not n['in_use'], -n['signal']))


def parse_routes(text):
    """`ip route show default` -> {interface: {'gateway', 'metric'}}, com a rota de menor métrica de cada interface."""
    routes = {}
    for line in text.splitlines():
        m = re.match(r'default(?: via (\S+))? dev (\S+)(?:.*?metric (\d+))?', line.strip())
        if m:
            row = {'gateway': m.group(1) or '', 'metric': int(m.group(3) or 0)}
            old = routes.get(m.group(2))
            if not old or row['metric'] < old['metric']:
                routes[m.group(2)] = row
    return routes


def parse_addrs(text):
    """`ip -4 -o addr show` -> {interface: 'a.b.c.d/24'}."""
    addrs = {}
    for line in text.splitlines():
        m = re.match(r'\d+:\s+(\S+)\s+inet\s+(\S+)', line.strip())
        if m:
            addrs.setdefault(m.group(1), m.group(2))
    return addrs


def _sys_driver(name):
    try:
        return Path(f'/sys/class/net/{name}/device/driver').resolve().name
    except OSError:
        return ''


def _carrier(name):
    """Cabo encaixado? None quando a placa está desligada e o sistema não sabe dizer."""
    try:
        return Path(f'/sys/class/net/{name}/carrier').read_text().strip() == '1'
    except OSError:
        return None


def _sys_devices():
    """Sem NetworkManager: interfaces físicas a partir de /sys/class/net."""
    rows = []
    base = Path('/sys/class/net')
    if not base.exists():
        return rows
    for p in sorted(base.iterdir()):
        if p.name == 'lo' or system.is_virtual_nic(p.name) or not ((p / 'device').exists() or p.name.startswith(('ppp', 'bnep'))):
            continue
        try:
            up = (p / 'operstate').read_text().strip() == 'up'
        except OSError:
            up = False
        rows.append({'name': p.name, 'nm_type': 'wifi' if (p / 'wireless').exists() else 'ethernet', 'state': 'connected' if up else 'disconnected', 'connection': ''})
    return rows


def is_up(item):
    return item['state'].startswith('connected') or bool(item['ip'])


def order_interfaces(items, cfg):
    """Por prioridade: primeiro a ordem dos tipos; as «só reserva» escolhidas à mão vão para o fim e as «fora das trocas» depois delas."""
    rank, custom = {k: i for i, k in enumerate(cfg['order'])}, cfg.get('ifaces') or {}
    return sorted(items, key=lambda i: (ROLES.index((custom.get(i['name']) or {}).get('role', 'auto')), rank.get(i['kind'], 9), i['name']))


def interfaces(cfg=None):
    cfg = cfg or config()
    if not supported():
        return []
    nm = bool(shutil.which('nmcli'))
    devices = parse_devices(_out(['nmcli', '-t', '-f', 'DEVICE,TYPE,STATE,CONNECTION', 'device'])) if nm else _sys_devices()
    if nm and not devices:
        devices = _sys_devices()
    ip_iface = parse_ip_ifaces(_out(['nmcli', '-t', '-f', 'GENERAL.DEVICE,GENERAL.IP-IFACE', 'device', 'show'])) if any(d['nm_type'] in ('gsm', 'bt') for d in devices) else {}
    addrs, routes = parse_addrs(_out(['ip', '-4', '-o', 'addr', 'show'])), parse_routes(_out(['ip', 'route', 'show', 'default']))
    counters = {}
    try:
        import psutil
        counters = psutil.net_io_counters(pernic=True)
    except Exception:
        pass
    signal = {}
    if nm and any(d['nm_type'] == 'wifi' and d['state'].startswith('connected') for d in devices):
        for n in parse_wifi_list(_out(['nmcli', '-t', '-f', 'IN-USE,SSID,SIGNAL,SECURITY', 'dev', 'wifi', 'list', '--rescan', 'no'])):
            if n['in_use']:
                signal = {'ssid': n['ssid'], 'signal': n['signal']}
    taken = {ip_iface[d['name']] for d in devices if d['nm_type'] in ('gsm', 'bt') and ip_iface.get(d['name'], d['name']) != d['name']}
    items = []
    for d in devices:
        if d['name'] in taken:
            continue                      # a wwan0 já aparece como a interface do modem cdc-wdm0
        name = ip_iface.get(d['name'], d['name']) if d['nm_type'] in ('gsm', 'bt') else d['name']
        if d['nm_type'] == 'gsm' and name == d['name'] and name not in addrs and any(x['name'].startswith('ww') for x in devices):
            continue                      # porta de controlo do modem, com a interface de rede listada à parte
        mine = (cfg.get('ifaces') or {}).get(name) or {}
        found = kind_of(name, d['nm_type'], _sys_driver(name), modem.usb_vendor(name))
        kind = mine.get('kind') or found
        ip, route, c = addrs.get(name, ''), routes.get(name), counters.get(name)
        wifi_on = d['nm_type'] == 'wifi' and d['state'].startswith('connected')
        items.append({'name': name, 'device': d['name'], 'kind': kind, 'found': found, 'label': mine.get('label') or KIND_LABEL[kind], 'role': mine.get('role') or 'auto',
                      'managed': nm and d['state'] != 'unmanaged', 'state': d['state'], 'connection': d['connection'], 'ip': ip, 'carrier': _carrier(name) if kind == 'ethernet' else None,
                      'gateway': (route or {}).get('gateway', ''), 'metric': (route or {}).get('metric'), 'has_default': bool(route),
                      'signal': signal.get('signal') if wifi_on else None, 'ssid': signal.get('ssid') if wifi_on else None,
                      'rx': c.bytes_recv if c else 0, 'tx': c.bytes_sent if c else 0})
    return order_interfaces(items, cfg)


def wifi_list():
    if not supported() or not shutil.which('nmcli'):
        return []
    return parse_wifi_list(_out(['nmcli', '-t', '-f', 'IN-USE,SSID,SIGNAL,SECURITY', 'dev', 'wifi', 'list', '--rescan', 'yes'], 25))


def saved_wifi():
    """Redes Wi-Fi guardadas, com a prioridade de ligação automática."""
    if not shutil.which('nmcli'):
        return []
    rows = []
    for line in _out(['nmcli', '-t', '-f', 'NAME,TYPE,AUTOCONNECT-PRIORITY,ACTIVE', 'connection', 'show']).splitlines():
        p = split_terse(line)
        if len(p) >= 4 and p[1] == '802-11-wireless':
            rows.append({'name': p[0], 'priority': int(p[2] or 0), 'active': p[3] == 'yes'})
    return sorted(rows, key=lambda r: -r['priority'])


# ---------------------------------------------------------------- configuração, histórico, dados móveis
def _targets(values):
    """Até três endereços IP para testar a internet; os inválidos são ignorados."""
    out = []
    for value in values or []:
        try:
            out.append(str(ipaddress.ip_address(str(value).strip())))
        except ValueError:
            continue
    return out[:3]


def _ifaces(values):
    out = {}
    for name, row in (values or {}).items():
        if not re.fullmatch(r'[\w.:-]{1,40}', name) or not isinstance(row, dict):
            continue
        clean = {'label': re.sub(r'\s+', ' ', str(row.get('label') or '')).strip()[:40], 'role': row.get('role') if row.get('role') in ROLES else 'auto',
                 'kind': row.get('kind') if row.get('kind') in KINDS else ''}
        if clean != {'label': '', 'role': 'auto', 'kind': ''}:
            out[name] = clean
    return out


def config():
    saved = store.setting(KEY) or {}
    cfg = {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}
    order = [k for k in cfg['order'] if k in KINDS]
    cfg['order'] = order + [k for k in KINDS if k not in order]
    for k, lo, hi in (('fails', 1, 20), ('recover', 1, 60), ('interval', 3, 120), ('limit_mb', 0, 10_000_000), ('backup_probe', 30, 3600), ('max_ms', 0, 5000), ('limit_day', 1, 28)):
        cfg[k] = max(lo, min(hi, int(cfg[k] or 0)))
    cfg['limit_action'] = cfg['limit_action'] if cfg['limit_action'] in ('warn', 'stop') else 'warn'
    cfg['targets'], cfg['ifaces'] = _targets(cfg['targets']), _ifaces(cfg['ifaces'])
    return cfg


def history():
    return store.setting(HISTORY_KEY) or []


def log_switch(src, dst, reason, outage=0, now=None):
    now = now or time.time()
    event = {'ts': int(now), 'from': src, 'to': dst, 'reason': reason, 'outage': int(outage)}
    store.set_setting(HISTORY_KEY, (history() + [event])[-HISTORY_MAX:])
    return event


def month_key(now=None, day=1):
    """Período de faturação. Com o dia 1 é o mês («2026-12»); com outro dia, a data em que o período começou."""
    today = date.fromtimestamp(now or time.time())
    if day <= 1:
        return today.strftime('%Y-%m')
    year, month = (today.year, today.month) if today.day >= day else (today.year - (today.month == 1), (today.month - 2) % 12 + 1)
    return date(year, month, day).isoformat()


def data_usage(totals, now=None, state=None, day=1):
    """Soma dos bytes das ligações móveis no período. `totals` = {interface: rx+tx}. Trata o reinício dos contadores."""
    d = state if state is not None else (store.setting(DATA_KEY) or {})
    if d.get('month') != month_key(now, day):
        d = {'month': month_key(now, day), 'bytes': 0, 'last': d.get('last', {}), 'warned': False}
    last = d.setdefault('last', {})
    for name, total in totals.items():
        delta = total - last[name] if name in last and total >= last[name] else (total if name in last else 0)
        d['bytes'] = d.get('bytes', 0) + delta
        last[name] = total
    return d


def over_limit(cfg, now=None):
    usage = store.setting(DATA_KEY) or {}
    return bool(cfg['limit_mb']) and usage.get('month') == month_key(now, cfg['limit_day']) and usage.get('bytes', 0) >= cfg['limit_mb'] * 1048576


def pinned(now=None):
    """Ligação escolhida à mão: {'name', 'until'}; `until` 0 = até a pessoa mudar."""
    pin = store.setting(PIN_KEY) or {}
    return pin if pin.get('name') and (not pin.get('until') or pin['until'] > (now or time.time())) else None


def is_backup(item, cfg):
    return item['role'] == 'backup' or (item['role'] == 'auto' and item['kind'] in METERED and cfg['modem_backup_only'])


def ranking(items, cfg, now=None):
    """Nomes por prioridade, só com as ligações que podem ser usadas agora."""
    blocked = cfg['limit_action'] == 'stop' and over_limit(cfg, now)
    names = [i['name'] for i in items if is_up(i) and i['role'] != 'off' and not (blocked and i['kind'] in METERED)]
    pin = pinned(now)
    if pin and pin['name'] in names:
        names.remove(pin['name'])
        names.insert(0, pin['name'])
    return names


# ---------------------------------------------------------------- decisão (pura)
def decide(cfg, rt, ranked, results, now=None):
    """Atualiza contadores com `results` {interface: bool} e devolve (nova_ativa, motivo|None, corte_s).
    `ranked` = nomes por prioridade. Falha só após cfg['fails'] seguidas; regresso só após cfg['recover'] sucessos seguidos."""
    now = now or time.time()
    for name, ok in results.items():
        if ok:
            rt['fails'][name] = 0
            rt['oks'][name] = rt['oks'].get(name, 0) + 1
            rt['down_since'].pop(name, None)
        else:
            rt['oks'][name] = 0
            rt['fails'][name] = rt['fails'].get(name, 0) + 1
            if rt['fails'][name] == 1:
                rt['down_since'][name] = now
    healthy = lambda n: rt['fails'].get(n, 0) < cfg['fails'] and n in rt['oks']
    active = rt.get('active')
    good = [n for n in ranked if healthy(n)]
    if active not in ranked:
        if good:
            return good[0], f'{active} deixou de estar disponível' if active else 'primeira deteção', 0
        return active, None, 0
    if not healthy(active):
        # só para uma que respondeu no último teste: mudar para outra também em baixo era um corte a mais, sem ganho
        sure = [n for n in good if n != active and not rt['fails'].get(n, 0)]
        if sure:
            return sure[0], f'{active} sem internet ({rt["fails"].get(active, 0)} falhas seguidas)', int(now - rt['down_since'].get(active, now))
        return active, None, 0
    best = good[0] if good else active
    if best != active and ranked.index(best) < ranked.index(active) and rt['oks'].get(best, 0) >= cfg['recover']:
        return best, f'{best} recuperou ({rt["oks"][best]} testes seguidos)', 0
    return active, None, 0


def metrics_for(ranked, active):
    """Métricas de rota: a ativa fica com 50; as outras 100, 200, ... pela ordem de prioridade."""
    out = {}
    for i, name in enumerate(ranked):
        out[name] = 50 if name == active else 100 * (i + 1)
    if active not in out and active:
        out[active] = 50
    return out


def _set_metric(item, metric):
    """metric None = devolver ao sistema."""
    if item['managed']:
        value = '-1' if metric is None else str(metric)
        _run(['nmcli', 'device', 'modify', item['device'], 'ipv4.route-metric', value, 'ipv6.route-metric', value], 15)
        return
    gateway = item['gateway']
    _run(['ip', 'route', 'flush', 'proto', ROUTE_PROTO, 'dev', item['name']], 10)
    if metric is not None and gateway and is_up(item):
        _run(['ip', 'route', 'replace', 'default', 'via', gateway, 'dev', item['name'], 'proto', ROUTE_PROTO, 'metric', str(metric)], 10)


def apply_metrics(ranked, active, items):
    metrics = metrics_for(ranked, active)
    # a nova principal primeiro: nunca há um momento sem rota
    for item in sorted(items, key=lambda i: i['name'] != active):
        if item['name'] in metrics or is_up(item) or not item['managed']:
            _set_metric(item, metrics.get(item['name'], OFF_METRIC) if is_up(item) else None)
    _live['applied'] = time.time()


def restore_metrics(items):
    """Failover desligado: as prioridades voltam a ser as do sistema."""
    for item in items:
        if is_up(item) or not item['managed']:
            _set_metric(item, None)


def drifted(items, ranked, active):
    """A rota principal já não é a da ligação ativa (o cabo voltou a pedir endereço, o Wi-Fi religou-se…)?"""
    metric = {i['name']: i['metric'] for i in items if i['has_default']}
    return active in metric and any(metric[n] < metric[active] for n in ranked if n != active and n in metric)


# ---------------------------------------------------------------- sondagem
def probe(name, targets=None):
    """Internet real por esta interface: (ok, milissegundos). Ping a vários alvos; se nenhum responder, um pedido HTTP.
    Um portal de autenticação (Wi-Fi de hotel) responde ao pedido mas não com 204: não conta como internet."""
    ping = lambda t: _run(['ping', '-n', '-I', name, '-c', '1', '-W', '1', t], 4)
    first, *rest = targets or TARGETS
    answers = [ping(first)]
    if answers[0][0] and rest:           # o primeiro falhou: os outros ao mesmo tempo, para saber em 4 s e não em 6
        with ThreadPoolExecutor(max_workers=len(rest)) as pool:
            answers = list(pool.map(ping, rest))
    for code, out in answers:
        if code == 0:
            m = re.search(r'time[=<]([\d.]+)', out)
            return True, round(float(m.group(1)), 1) if m else None
    code, out = _run(['curl', '-s', '-o', os.devnull, '-w', '%{http_code} %{time_total}', '--interface', name, '-m', '2', HTTP_CHECK], 4)
    parts = out.split()
    if code == 0 and parts and parts[0] == '204':
        return True, round(float(parts[1].replace(',', '.')) * 1000, 1) if len(parts) > 1 else None
    return False, None


def probe_interface(name, targets=None):
    return probe(name, targets)[0]


def _probe_many(names, cfg):
    """Testa em paralelo: uma ligação morta demora 6 s a desistir e não pode atrasar as outras."""
    if not names:
        return {}
    with ThreadPoolExecutor(max_workers=min(6, len(names))) as pool:
        rows = dict(zip(names, pool.map(lambda n: probe(n, cfg['targets']), names)))
    out = {}
    for name, (ok, ms) in rows.items():
        slow = bool(cfg['max_ms'] and ms and ms > cfg['max_ms'])
        _live['ms'][name] = ms
        _live['trail'][name] = (_live['trail'].get(name, []) + [ms if ok else -1])[-TRAIL_MAX:]
        out[name] = ok and not slow
    return out


def _due(items, cfg, now):
    """Que ligações testar neste ciclo. As de reserva só de vez em quando, exceto se a ativa acabou de falhar."""
    rt = _runtime
    alarm = bool(rt['fails'].get(rt.get('active'), 0))
    return [i['name'] for i in items if alarm or i['name'] == rt.get('active') or not is_backup(i, cfg) or now - rt['last_probe'].get(i['name'], 0) >= cfg['backup_probe']]


def tick(now=None):
    """Um ciclo do monitor: sonda, decide, troca, regista e alerta. Devolve o evento da troca (ou None)."""
    if not supported():
        return None
    cfg = config()
    now = now or time.time()
    every = interfaces(cfg)
    items = [i for i in every if is_up(i)]
    _count_data(items, cfg, now)
    rt = _runtime
    usable = [i for i in items if i['role'] != 'off']
    if not cfg['enabled']:               # só para mostrar o estado na página; não mexe em nada e quase não gasta dados móveis
        due = [i['name'] for i in usable if now - rt['last_probe'].get(i['name'], 0) >= (900 if i['kind'] in METERED else 30)]
        rt['last_probe'].update(dict.fromkeys(due, now))
        rt['health'].update(_probe_many(due, cfg))
        return None
    due = _due(usable, cfg, now)
    drill = _live['drill'] if (_live['drill'] or {}).get('until', 0) > now else None
    results = _probe_many([n for n in due if not drill or n != drill['name']], cfg)
    if drill and drill['name'] in due:
        results[drill['name']] = False
        _live['trail'][drill['name']] = (_live['trail'].get(drill['name'], []) + [-1])[-TRAIL_MAX:]
    for name in due:
        rt['last_probe'][name] = now
    rt['health'].update(results)
    ranked = ranking(items, cfg, now)          # lido depois dos testes: a pessoa pode ter escolhido outra ligação entretanto
    new, reason, outage = decide(cfg, rt, ranked, results, now)
    chosen, _live['chosen'] = _live['chosen'], bool(pinned(now))
    if reason and drill and rt.get('active') == drill['name']:
        reason = 'teste de falha pedido no painel'
    elif reason and chosen and not _live['chosen'] and 'recuperou' in reason:
        reason = 'fim da escolha manual'
    names = _live['names'] = {**_live.get('names', {}), **{i['name']: i['label'] for i in every}}      # guarda o nome de quem já saiu (pen retirada)
    who = (reason or '').split(' ', 1)
    if len(who) == 2 and who[0] in names:
        reason = f'{names[who[0]]} {who[1]}'      # «Cabo recuperou», não «enp4s0 recuperou»
    event = None
    if new and new != rt.get('active'):
        old = rt.get('active')
        rt['active'] = new
        apply_metrics(ranked, new, every)
        if old:
            offline, _live['offline_since'] = _live['offline_since'], None
            event = log_switch(old, new, reason, max(outage, int(now - offline)) if offline else outage, now)
            store.audit('netfo.switch', f'{old} -> {new} · {reason}', actor='sistema')
            better = old not in ranked or ranked.index(new) < ranked.index(old)
            _alert('Internet de volta à ligação principal' if better and 'recuperou' in reason else 'Ligação à internet trocada',
                   f'{names.get(old, old)} → {names.get(new, new)}. Motivo: {reason}. Corte: {event["outage"]} s.', cfg, 'success' if better and 'recuperou' in reason else 'warning')
        return event
    active = rt.get('active')
    if active in ranked and rt['fails'].get(active, 0) >= cfg['fails']:
        _live['offline_since'] = _live['offline_since'] or rt['down_since'].get(active, now)
    elif active in ranked and _live['offline_since'] and results.get(active):
        event = log_switch(active, active, 'todas as ligações estiveram sem internet', now - _live['offline_since'], now)
        _live['offline_since'] = None
        _alert('Internet de volta', f'O servidor esteve {event["outage"]} s sem internet em todas as ligações. Voltou por {names.get(active, active)}.', cfg, 'success')
    if active in ranked and now - _live['applied'] > 30 and drifted(items, ranked, active):
        apply_metrics(ranked, active, every)
    return event


def _count_data(items, cfg, now):
    """Consumo das ligações móveis e avisos de limite. Conta mesmo com o failover desligado."""
    mobile = {i['name']: i['rx'] + i['tx'] for i in items if i['kind'] in METERED}
    if not mobile:
        return
    before = store.setting(DATA_KEY) or {}
    usage = data_usage(mobile, now, {**before, 'last': dict(before.get('last', {}))}, cfg['limit_day'])
    if cfg['limit_mb']:
        limit, mb = cfg['limit_mb'] * 1048576, usage['bytes'] // 1048576
        if usage['bytes'] >= limit and not usage.get('warned'):
            usage['warned'] = usage['warned80'] = True
            after = ' Os dados móveis deixam de ser usados até ao próximo período.' if cfg['limit_action'] == 'stop' else ''
            _alert('Limite de dados móveis atingido', f'Já foram usados {mb} MB neste período (limite {cfg["limit_mb"]} MB).{after}', cfg)
        elif usage['bytes'] >= limit * .8 and not usage.get('warned80'):
            usage['warned80'] = True
            _alert('80% dos dados móveis usados', f'Já foram usados {mb} MB dos {cfg["limit_mb"]} MB deste período.', cfg)
    if usage != before:
        store.set_setting(DATA_KEY, usage)


def _alert(subject, body, cfg=None, level='warning'):
    """Noutra linha de execução: um servidor de email lento não pode parar os testes da ligação."""
    if cfg is not None and not cfg.get('notify', True):
        return

    def send():
        try:
            from . import alerts, notify
            settings = alerts.config()
            if settings.get('enabled'):
                alerts.dispatch(subject, body, settings, event=notify.event('server', subject, body, level))
        except Exception:
            pass
    threading.Thread(target=send, name='netfo-alert', daemon=True).start()


def _keep_mode():
    """Uma pen que foi desencaixada volta sem a escolha 4G/5G: aplica-a outra vez."""
    mode = modem.settings()['mode']
    if mode == 'auto' or not shutil.which('mmcli'):
        return
    items = modem.modems()
    now_for = ','.join(m['index'] for m in items) + mode
    if items and now_for != _live['mode_for']:
        modem.apply_mode(mode, items)
        _live['mode_for'] = now_for


def _loop():
    count = 0
    while True:
        try:
            tick()
            if count % 12 == 0:
                _keep_mode()
        except Exception:
            pass
        count += 1
        time.sleep(config()['interval'])


def start():
    """Arranca o monitor (uma vez, só em Linux). Só conta dados móveis enquanto a opção estiver desligada."""
    if not supported() or _runtime['thread']:
        return
    _runtime['thread'] = threading.Thread(target=_loop, name='netfailover', daemon=True)
    _runtime['thread'].start()


# ---------------------------------------------------------------- reversão automática
def begin_rollback(revert, description):
    """Guarda como desfazer a alteração e desfaz sozinho em 60 s se o painel não a confirmar."""
    token = hashlib.sha256(os.urandom(16)).hexdigest()[:12]
    with _lock:
        timer = _pending.get('timer')
        if timer:
            timer.cancel()
        t = threading.Timer(ROLLBACK_SECONDS, _rollback, args=(token,))
        t.daemon = True
        _pending.clear()
        _pending.update({'token': token, 'deadline': time.time() + ROLLBACK_SECONDS, 'revert': revert, 'description': description, 'timer': t})
        t.start()
    return token


def _rollback(token):
    with _lock:
        if _pending.get('token') != token:
            return
        revert, description = _pending['revert'], _pending['description']
        _pending.clear()
    try:
        revert()
    finally:
        store.audit('netfo.rollback', description, actor='sistema')
        _alert('Alteração de rede revertida', f'O painel não confirmou em {ROLLBACK_SECONDS} s: «{description}» foi desfeita.')


def confirm_pending():
    with _lock:
        timer = _pending.get('timer')
        if timer:
            timer.cancel()
        had = bool(_pending)
        _pending.clear()
    return had


def pending_info():
    with _lock:
        if not _pending:
            return None
        return {'description': _pending['description'], 'seconds': max(0, int(_pending['deadline'] - time.time()))}


def admin_interface(client_ip, items):
    """Interface por onde o administrador está a aceder: a da sub-rede dele ou, se vier por túnel (SSH, Tailscale, Cloudflare), a da internet."""
    try:
        ip = ipaddress.ip_address(client_ip)
    except ValueError:
        return None
    for i in items:
        try:
            if i['ip'] and ip in ipaddress.ip_network(i['ip'], strict=False):
                return i['name']
        except ValueError:
            continue
    routed = [i for i in items if i.get('has_default')]
    return min(routed, key=lambda i: i['metric'] or 0)['name'] if routed else None


# ---------------------------------------------------------------- API
def _admin(request: Request):
    token = hashlib.sha256(request.cookies.get('xdc_session', '').encode()).hexdigest()
    user = accounts.user_for_token_hash(token)
    if not user or (user.get('role') or 'admin') != 'admin':
        raise HTTPException(403, 'A gestão de ligações exige uma conta de administrador.')
    return user


class Auth(BaseModel):
    password: str = Field('', max_length=256)
    otp: str = Field('', max_length=20)
    ack: bool = False        # o administrador aceitou o aviso de que pode perder o acesso


class IfaceIn(BaseModel):
    label: str = Field('', max_length=40)
    role: str = Field('auto', pattern='^(auto|backup|off)$')
    kind: str = Field('', pattern='^(|ethernet|wifi|modem|phone)$')


class ConfigIn(Auth):
    """Só mudam os campos enviados: a mesma rota serve a ordem, o modo e as opções de uma ligação."""
    enabled: bool | None = None
    order: list[str] | None = Field(None, max_length=8)
    modem_backup_only: bool | None = None
    limit_mb: int | None = Field(None, ge=0, le=10_000_000)
    limit_action: str | None = Field(None, pattern='^(warn|stop)$')
    limit_day: int | None = Field(None, ge=1, le=28)
    fails: int | None = Field(None, ge=1, le=20)
    recover: int | None = Field(None, ge=1, le=60)
    interval: int | None = Field(None, ge=3, le=120)
    backup_probe: int | None = Field(None, ge=30, le=3600)
    max_ms: int | None = Field(None, ge=0, le=5000)
    notify: bool | None = None
    targets: list[str] | None = Field(None, max_length=3)
    ifaces: dict[str, IfaceIn] | None = None


class UseIn(Auth):
    name: str = Field('', max_length=40)
    minutes: int = Field(0, ge=0, le=10080)


class ModemIn(Auth):
    apn: str = Field('', max_length=100)
    username: str = Field('', max_length=100)
    apn_password: str = Field('', max_length=100)
    pin: str = Field('', max_length=8)
    roaming: bool = False
    mode: str = Field('auto', pattern='^(auto|4g5g|5g|4g)$')


class ModemActionIn(Auth):
    action: str = Field(pattern='^(connect|disconnect|restart|forget)$')


class LinkIn(Auth):
    name: str = Field(max_length=40, min_length=1)
    up: bool = True


class WifiIn(Auth):
    ssid: str = Field(max_length=64, min_length=1)
    psk: str = Field('', max_length=128)
    hidden: bool = False


class WifiNameIn(Auth):
    name: str = Field(max_length=128, min_length=1)
    priority: int = Field(0, ge=-999, le=999)


def _need_linux():
    if not supported():
        raise HTTPException(409, 'A gestão de ligações só está disponível num servidor Linux.')


def _label(name):
    return next((i['label'] for i in interfaces(config()) if i['name'] == name), name)


def _guard(request, data, affects, undo=True):
    """Palavra-passe (+2FA) e, se a ação pode cortar o acesso do administrador, aviso prévio (`ack`)."""
    user = _admin(request)
    _need_linux()
    accounts.confirm_identity(user, data.password, data.otp or '')
    if affects and not data.ack:
        after = f'Se o painel deixar de responder, a alteração é desfeita automaticamente em {ROLLBACK_SECONDS} s.' if undo else 'Esta alteração não se desfaz sozinha: garante que tens outra forma de chegar ao servidor.'
        return user, {'ok': False, 'needs_ack': True, 'message': f'Estás a aceder ao painel por «{_label(affects)}». Esta alteração pode cortar a ligação. {after}'}
    return user, None


def _client_iface(request, items):
    return admin_interface(request.client.host if request.client else '', items)


def _forget_active():
    _runtime['active'] = None            # volta a decidir já no próximo ciclo


@router.get('/state')
def get_state(request: Request):
    _admin(request)
    cfg = config()
    items = interfaces(cfg)
    usage = store.setting(DATA_KEY) or {}
    now = time.time()
    drill = _live['drill'] if (_live['drill'] or {}).get('until', 0) > now else None
    active = _runtime['active'] if cfg['enabled'] else None
    if not active:                       # sem o monitor, a ligação em uso é a da rota principal
        routed = [i for i in items if i['has_default']]
        active = min(routed, key=lambda i: i['metric'] or 0)['name'] if routed else None
    mobile = {'modems': [], 'pens': [], 'checks': [], 'service': False}
    if supported():
        found, pens = modem.modems(), modem.usb_pens()
        service = bool(found) or modem.daemon_running()
        mobile = {'modems': [modem.public(m) for m in found], 'pens': pens, 'service': service,
                  'checks': modem.checks(found, pens, modem.settings(), items, _runtime['health'], service)}
    return {'supported': supported(), 'nmcli': bool(shutil.which('nmcli')), 'config': cfg, 'interfaces': items, 'active': active,
            'health': _runtime['health'], 'ms': _live['ms'], 'trail': _live['trail'], 'you': _client_iface(request, items), 'history': history()[::-1][:30], 'pending': pending_info(),
            'pin': pinned(now), 'drill': {'name': drill['name'], 'seconds': int(drill['until'] - now)} if drill else None, 'offline': bool(_live['offline_since']),
            'data': {'bytes': usage.get('bytes', 0) if usage.get('month') == month_key(now, cfg['limit_day']) else 0, 'limit_mb': cfg['limit_mb'], 'over': over_limit(cfg, now)},
            'modem': {**modem.settings(), **mobile, 'apns': [{'country': c, 'name': n, 'apn': a, 'username': u, 'password': p} for c, n, a, u, p in modem.APNS]},
            'saved_wifi': saved_wifi()}


@router.post('/config')
def set_config(data: ConfigIn, request: Request):
    old = config()
    cfg = {**old, **data.model_dump(exclude={'password', 'otp', 'ack'}, exclude_none=True)}
    cfg['order'] = [k for k in dict.fromkeys(cfg['order']) if k in KINDS] + [k for k in KINDS if k not in cfg['order']]
    if data.targets and len(_targets(data.targets)) != len(data.targets):
        raise HTTPException(400, 'Os endereços de teste têm de ser IPs (por exemplo, 1.1.1.1).')
    cfg['targets'], cfg['ifaces'] = _targets(cfg['targets']), _ifaces(cfg['ifaces'])
    before = interfaces(old)
    you = _client_iface(request, before)
    changes = {k for k in DEFAULTS if cfg[k] != old[k]}
    first = None
    if cfg['enabled'] and changes & {'enabled', 'order', 'ifaces', 'limit_mb', 'limit_action'}:
        kinds = {n: r['kind'] for n, r in cfg['ifaces'].items() if r['kind']}
        items = [{**i, 'kind': kinds.get(i['name'], i['found']), 'role': (cfg['ifaces'].get(i['name']) or {}).get('role', 'auto')} for i in before]
        first = next(iter(ranking(order_interfaces(items, cfg), cfg)), None)
    affects = you if you and first and first != you else ''
    user, warn = _guard(request, data, affects)
    if warn:
        return warn
    store.set_setting(KEY, cfg)
    store.audit('netfo.config', f'ordem {">".join(cfg["order"])} · ligado={cfg["enabled"]} · móvel só reserva={cfg["modem_backup_only"]}', actor=user['username'])
    if old['enabled'] and not cfg['enabled']:
        restore_metrics(before)
        store.set_setting(PIN_KEY, None)
    if affects:
        def undo():
            store.set_setting(KEY, old)
            _forget_active()
            if not old['enabled']:
                restore_metrics(interfaces(old))
        begin_rollback(undo, 'mudança da ordem de prioridade das ligações')
    if first or 'enabled' in changes:
        _forget_active()
    return {'ok': True, 'pending': pending_info()}


@router.post('/use')
def use_link(data: UseIn, request: Request):
    """Usa já esta ligação, durante `minutes` ou até se escolher outra. Nome vazio = voltar ao automático."""
    cfg = config()
    items = interfaces(cfg)
    you = _client_iface(request, items)
    if not cfg['enabled']:
        raise HTTPException(409, 'Liga primeiro a troca automática: é ela que protege o servidor se a ligação escolhida falhar.')
    if data.name and data.name not in {i['name'] for i in items if is_up(i)}:
        raise HTTPException(404, 'Essa ligação não está disponível agora.')
    user, warn = _guard(request, data, you if data.name and you and you != data.name else '')
    if warn:
        return warn
    old_pin = store.setting(PIN_KEY)
    if not data.name:
        store.set_setting(PIN_KEY, None)
        store.audit('netfo.use', 'automático', actor=user['username'])
        return {'ok': True}
    if not probe_interface(data.name, cfg['targets']):
        raise HTTPException(409, 'Essa ligação não tem internet agora. Nada foi mudado.')
    now = time.time()
    store.set_setting(PIN_KEY, {'name': data.name, 'until': now + data.minutes * 60 if data.minutes else 0})
    previous = _runtime['active']
    _runtime['oks'].setdefault(data.name, 1)
    _runtime['fails'][data.name] = 0
    _runtime['active'] = data.name
    apply_metrics(ranking(items, cfg), data.name, items)
    if previous and previous != data.name:
        log_switch(previous, data.name, 'escolha manual')
    store.audit('netfo.use', f'{data.name} · {data.minutes or "sem limite"} min', actor=user['username'])
    if you and you != data.name:
        begin_rollback(lambda: (store.set_setting(PIN_KEY, old_pin), _forget_active()), f'usar a ligação «{_label(data.name)}»')
    return {'ok': True, 'pending': pending_info()}


@router.post('/drill')
def drill(data: Auth, request: Request):
    """Simula a falha da ligação em uso: o monitor trata-a como morta durante um minuto. Nada é desligado."""
    cfg = config()
    items = interfaces(cfg)
    active = _runtime['active']
    if not cfg['enabled'] or not active:
        raise HTTPException(409, 'Liga primeiro a troca automática e espera uns segundos.')
    user, warn = _guard(request, data, _client_iface(request, items) or '')
    if warn:
        return warn
    others = [n for n in ranking(items, cfg) if n != active]
    results = _probe_many(others, cfg)
    ready = [n for n in others if results.get(n)]
    if not ready:
        raise HTTPException(409, 'Não há outra ligação com internet para onde mudar. Liga um cabo, uma rede Wi-Fi ou uma pen 4G/5G e volta a testar.')
    for n in ready:                      # acabaram de responder: podem receber o tráfego já
        _runtime['oks'].setdefault(n, 1)
        _runtime['fails'][n] = 0
    # tempo para detetar a falha e mais algum para se ver a outra ligação a funcionar
    _live['drill'] = {'name': active, 'until': time.time() + max(DRILL_SECONDS, cfg['fails'] * cfg['interval'] * 2)}
    store.audit('netfo.drill', active, actor=user['username'])
    return {'ok': True, 'to': ready[0]}


@router.post('/confirm')
def confirm(request: Request):
    user = _admin(request)
    if confirm_pending():
        store.audit('netfo.confirm', '', actor=user['username'])
    return {'ok': True}


@router.post('/link')
def set_link(data: LinkIn, request: Request):
    """Liga ou desliga uma placa no NetworkManager (por exemplo, um telemóvel já emparelhado por Bluetooth)."""
    items = interfaces(config())
    item = next((i for i in items if i['name'] == data.name), None)
    if not item:
        raise HTTPException(404, 'Ligação não encontrada.')
    you = _client_iface(request, items)
    affects = you if not data.up and you == data.name else ''
    user, warn = _guard(request, data, affects)
    if warn:
        return warn
    if not item['managed']:
        raise HTTPException(409, 'Esta placa é gerida pelo sistema e não pelo NetworkManager: liga ou desliga o cabo.')
    code, _ = _run(['nmcli', '-w', '40', 'device', 'connect' if data.up else 'disconnect', item['device']], 50)
    store.audit('netfo.link', f'{data.name} {"ligar" if data.up else "desligar"} · {"ok" if code == 0 else "falhou"}', actor=user['username'])
    if code:
        raise HTTPException(400, 'O sistema não conseguiu mudar esta ligação. Num telemóvel, confirma que a partilha de internet está ligada.')
    if affects:
        begin_rollback(lambda: _run(['nmcli', '-w', '40', 'device', 'connect', item['device']], 50), f'desligar «{item["label"]}»')
    return {'ok': True, 'pending': pending_info()}


# ---------------------------------------------------------------- dados móveis
@router.post('/modem')
def set_modem(data: ModemIn, request: Request):
    user, _ = _guard(request, data, '')
    cfg = {'apn': data.apn.strip(), 'username': data.username.strip(), 'roaming': data.roaming, 'mode': data.mode}
    try:
        modem.save(cfg, data.apn_password, data.pin.strip())
    except (modem.ModemError, OSError) as exc:
        raise HTTPException(400, str(exc) if isinstance(exc, modem.ModemError) else 'Não foi possível guardar o perfil dos dados móveis.') from exc
    store.audit('netfo.modem', f'APN {cfg["apn"] or "automático"} · {cfg["mode"]} · roaming={cfg["roaming"]}', actor=user['username'])
    _live['mode_for'] = None
    if not modem.modems():
        return {'ok': True, 'connected': False, 'message': 'Definições guardadas. Ligam sozinhas quando a pen for encaixada.'}
    try:
        modem.connect()
    except modem.ModemError as exc:
        return {'ok': True, 'connected': False, 'message': f'Definições guardadas, mas a ligação falhou. {exc}'}
    return {'ok': True, 'connected': True, 'message': 'Dados móveis ligados.'}


@router.post('/modem/action')
def modem_action(data: ModemActionIn, request: Request):
    items = interfaces(config())
    you = _client_iface(request, items)
    mobile = {i['name'] for i in items if i['kind'] == 'modem'}
    affects = you if data.action != 'connect' and you in mobile else ''
    user, warn = _guard(request, data, affects, undo=data.action == 'disconnect')
    if warn:
        return warn
    store.audit('netfo.modem.action', data.action, actor=user['username'])
    try:
        if data.action == 'connect':
            modem.connect()
        elif data.action == 'disconnect':
            modem.disconnect()
            if affects:
                begin_rollback(modem.connect, 'desligar os dados móveis')
        elif data.action == 'restart':
            modem.restart()
            _live['mode_for'] = None
            return {'ok': True, 'message': 'Pen a reiniciar. Volta a aparecer dentro de um minuto.'}
        else:
            modem.forget()
    except modem.ModemError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {'ok': True, 'message': 'Feito.', 'pending': pending_info()}


# ---------------------------------------------------------------- Wi-Fi
@router.get('/wifi')
def get_wifi(request: Request):
    _admin(request)
    _need_linux()
    return {'networks': wifi_list(), 'saved': saved_wifi()}


@router.post('/wifi/connect')
def wifi_connect(data: WifiIn, request: Request):
    items = interfaces(config())
    you = _client_iface(request, items)
    wifi_if = next((i for i in items if i['kind'] == 'wifi'), None)
    affects = you if you and wifi_if and you == wifi_if['name'] else ''
    user, warn = _guard(request, data, affects)
    if warn:
        return warn
    if not shutil.which('nmcli'):
        raise HTTPException(409, 'Sem o NetworkManager (nmcli) não é possível gerir o Wi-Fi.')
    previous = next((s['name'] for s in saved_wifi() if s['active']), '')
    args = ['nmcli', '--ask', 'device', 'wifi', 'connect', data.ssid] + (['hidden', 'yes'] if data.hidden else [])
    code, out = _run(args, 45, stdin=(data.psk + '\n') if data.psk else '\n')
    store.audit('netfo.wifi.connect', f'{data.ssid} · {"ok" if code == 0 else "falhou"}', actor=user['username'])
    if code:
        if previous and previous != data.ssid:       # a tentativa desligou a rede anterior: volta já a ela
            _run(['nmcli', '-w', '30', 'connection', 'up', 'id', previous], 40)
        raise HTTPException(400, 'Não foi possível ligar. Confirma a palavra-passe e o sinal da rede.' + (f' O servidor voltou a «{previous}».' if previous and previous != data.ssid else ''))
    if affects and previous:
        begin_rollback(lambda: _run(['nmcli', 'connection', 'up', 'id', previous], 30), f'ligação ao Wi-Fi «{data.ssid}»')
    _forget_active()
    return {'ok': True, 'pending': pending_info()}


@router.post('/wifi/forget')
def wifi_forget(data: WifiNameIn, request: Request):
    items = interfaces(config())
    you = _client_iface(request, items)
    saved = {s['name']: s for s in saved_wifi()}
    in_use = saved.get(data.name, {}).get('active') and any(i['name'] == you and i['kind'] == 'wifi' for i in items)
    user, warn = _guard(request, data, you if in_use else '', undo=False)
    if warn:
        return warn
    if data.name not in saved:
        raise HTTPException(404, 'Rede não encontrada.')
    _run(['nmcli', 'connection', 'delete', 'id', data.name], 20)
    store.audit('netfo.wifi.forget', data.name, actor=user['username'])
    return {'ok': True}


@router.post('/wifi/priority')
def wifi_priority(data: WifiNameIn, request: Request):
    user, _ = _guard(request, data, '')
    if data.name not in {s['name'] for s in saved_wifi()}:
        raise HTTPException(404, 'Rede não encontrada.')
    _run(['nmcli', 'connection', 'modify', 'id', data.name, 'connection.autoconnect-priority', str(data.priority)], 20)
    store.audit('netfo.wifi.priority', f'{data.name} = {data.priority}', actor=user['username'])
    return {'ok': True}
