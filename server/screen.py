# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:403fecdf052efb96 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Ecrã de estado para o monitor ligado ao servidor.

É só de leitura: não aceita comandos e não mostra segredos. Modos:
  python -m server.screen --serve    ecrã gráfico: serve web/screen em 127.0.0.1:8096 para o navegador em modo quiosque (xdc-screen-data)
  python -m server.screen            recolhe e desenha na consola de texto (alternativa sem navegador, tty1, como root)
  python -m server.screen --publish  recolhe e grava um instantâneo em /run/xdc-screen (servidores com ambiente gráfico)
  python -m server.screen --view     desenha a partir do instantâneo (qualquer utilizador, numa janela de terminal)
  python -m server.screen --once     desenha uma vez e termina
"""
import argparse
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import textwrap
import threading
import time
from collections import deque
from pathlib import Path

from . import applesmc

SNAPSHOT = Path(os.environ.get('XDC_SCREEN_SNAPSHOT', '/run/xdc-screen/status.json'))
RESET, BOLD, DIM = '\033[0m', '\033[1m', '\033[2m'
RED, GREEN, YELLOW, BLUE, MAGENTA, CYAN, WHITE = (f'\033[{n}m' for n in range(31, 38))
BAR_TITLE = '\033[1;37;44m'

TEXT = {
    'en': {'cpu': 'CPU', 'mem': 'Memory', 'disk': 'Disk', 'swap': 'Swap', 'net': 'Network', 'in': 'in', 'out': 'out', 'up': 'up', 'load': 'load',
           'sites': 'SITES & MONITORS', 'services': 'SERVICES', 'containers': 'Containers', 'running': 'running', 'stopped': 'stopped',
           'backups': 'BACKUPS', 'alerts': 'ALERTS', 'ok': ' OK ', 'down': 'DOWN', 'wait': ' .. ', 'warn': 'WARN',
           'no_sites': 'No sites or monitors yet.', 'all_good': 'Everything within limits.', 'more': 'more',
           'bk_off': 'Auto backups are OFF', 'bk_never': 'No backup made yet', 'bk_last': 'Last backup', 'bk_next': 'Next',
           'bk_failed': 'Last backup FAILED', 'bk_old': 'Backups are overdue', 'bk_local': 'Copy only on this server: add another disk or cloud.',
           'ago': '{} ago', 'access': 'Panel', 'panel_down': 'The panel service is not responding.',
           'waiting': 'Waiting for the first reading...',
           'disks': 'DISKS', 'free': 'free', 'procs': 'TOP PROCESSES', 'temp': 'Temp', 'fan': 'Fan', 'updates': 'updates', 'uptodate': 'System up to date', 'security': 'security',
           'reboot': 'Restart pending', 'fw_on': 'Firewall on', 'fw_off': 'Firewall off'},
    'pt': {'cpu': 'CPU', 'mem': 'Memória', 'disk': 'Disco', 'swap': 'Swap', 'net': 'Rede', 'in': 'entra', 'out': 'sai', 'up': 'ligado há', 'load': 'carga',
           'sites': 'SITES E MONITORES', 'services': 'SERVIÇOS', 'containers': 'Containers', 'running': 'a correr', 'stopped': 'parados',
           'backups': 'BACKUPS', 'alerts': 'AVISOS', 'ok': ' OK ', 'down': 'FALHA', 'wait': ' .. ', 'warn': 'AVISO',
           'no_sites': 'Ainda não há sites nem monitores.', 'all_good': 'Tudo dentro dos limites.', 'more': 'mais',
           'bk_off': 'Backup automático OFF', 'bk_never': 'Sem backups feitos', 'bk_last': 'Último backup', 'bk_next': 'Próximo',
           'bk_failed': 'O último backup FALHOU', 'bk_old': 'Há backups em atraso', 'bk_local': 'Só há cópia neste servidor: junta outro disco ou a nuvem.',
           'ago': 'há {}', 'access': 'Painel', 'panel_down': 'O serviço do painel não responde.',
           'waiting': 'À espera da primeira leitura...',
           'disks': 'DISCOS', 'free': 'livres', 'procs': 'PROCESSOS PRINCIPAIS', 'temp': 'Temp', 'fan': 'Ventoinha', 'updates': 'atualizações', 'uptodate': 'Sistema atualizado', 'security': 'de segurança',
           'reboot': 'Reinício pendente', 'fw_on': 'Firewall ativa', 'fw_off': 'Firewall desligada'},
}
TEXT['pt-br'] = {**TEXT['pt'], 'running': 'rodando', 'reboot': 'Reinicialização pendente', 'fw_on': 'Firewall ativo', 'fw_off': 'Firewall desligado', 'bk_local': 'Só há cópia neste servidor: adicione outro disco ou a nuvem.', 'waiting': 'Aguardando a primeira leitura...'}


def words(lang):
    return TEXT.get(lang) or TEXT['en']


# ---------------------------------------------------------------- formatação
def size(n):
    n = float(n or 0)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or unit == 'TB':
            return f'{n:.0f} {unit}' if unit in ('B', 'KB') or n >= 100 else f'{n:.1f} {unit}'
        n /= 1024


def span(seconds):
    s = int(max(0, seconds))
    d, h, m = s // 86400, s % 86400 // 3600, s % 3600 // 60
    return f'{d}d {h}h' if d else f'{h}h {m}min' if h else f'{m}min' if m else f'{s}s'


def tone(percent, warn=75, crit=90):
    return RED if percent >= crit else YELLOW if percent >= warn else GREEN


def visible(text):
    out, skip = 0, False
    for c in text:
        if skip:
            skip = c != 'm'
        elif c == '\033':
            skip = True
        else:
            out += 1
    return out


def fit(text, width):
    """Corta ou completa até à largura exata, sem contar os códigos de cor."""
    if visible(text) <= width:
        return text + ' ' * (width - visible(text))
    out, count, skip = '', 0, False
    for c in text:
        if skip:
            skip = c != 'm'
        elif c == '\033':
            skip = True
        else:
            if count >= width - 1:
                break
            count += 1
        out += c
    return out + '~' + RESET + ' ' * max(0, width - count - 1)


def clean(value):
    """Texto vindo de fora (nomes, respostas) nunca pode mexer no terminal."""
    return ''.join(c for c in str(value) if c.isprintable())


def bar(percent, width, color):
    filled = int(round(max(0, min(100, percent)) / 100 * width))
    return color + '█' * filled + RESET + DIM + '░' * (width - filled) + RESET


def graph(values, width, height, top=100.0, color=CYAN):
    """Gráfico de colunas com meio bloco: duas alturas por linha, legível com o tipo de letra da consola."""
    data = list(values)[-width:]
    data = [0.0] * (width - len(data)) + data
    top = max(top or max(data, default=0), 1e-9)
    levels = [min(height * 2, max(1 if v > 0 else 0, int(round(v / top * height * 2)))) for v in data]
    rows = []
    for row in range(height - 1, -1, -1):
        rows.append(color + ''.join('█' if n >= row * 2 + 2 else '▄' if n == row * 2 + 1 else ' ' for n in levels) + RESET)
    return rows


def badge(t, state):
    key, color = {True: ('ok', '\033[1;37;42m'), False: ('down', '\033[1;37;41m'), 'warn': ('warn', '\033[1;30;43m')}.get(state, ('wait', '\033[1;30;47m'))
    return f'{color}{t[key]:^5}{RESET}'


def heading(text, width):
    return f'{BOLD}{BLUE}{text}{RESET} ' + DIM + '─' * max(0, width - len(text) - 1) + RESET


def listing(rows, height, t):
    if len(rows) <= height:
        return rows + [''] * (height - len(rows))
    return rows[:height - 1] + [f'{DIM}+{len(rows) - height + 1} {t["more"]}{RESET}']


def columns(left, right, wl, wr):
    return [fit(a, wl) + '  ' + fit(b, wr) for a, b in zip(left, right)]


def health_line(data, t):
    """Uma linha com o estado físico e de manutenção: temperatura, ventoinha, atualizações, reinício e firewall."""
    h, parts = data.get('health') or {}, []
    if h.get('temp') is not None:
        parts.append(f'{t["temp"]} {tone(h["temp"], 70, 85)}{h["temp"]:.0f}°C{RESET}')
    if h.get('fan'):
        parts.append(f'{t["fan"]} {h["fan"]:.0f} rpm')
    if h.get('updates') is not None:
        extra = f' ({h["security"]} {t["security"]})' if h.get('security') else ''
        parts.append(f'{YELLOW}{h["updates"]} {t["updates"]}{extra}{RESET}' if h['updates'] else f'{GREEN}{t["uptodate"]}{RESET}')
    if h.get('reboot'):
        parts.append(f'{YELLOW}{t["reboot"]}{RESET}')
    if h.get('firewall') is not None:
        parts.append(f'{GREEN}{t["fw_on"]}{RESET}' if h['firewall'] else f'{RED}{t["fw_off"]}{RESET}')
    return f' {DIM}|{RESET} '.join(parts)


def disk_lines(disks, t, width):
    bw = max(8, width - 40)
    return [f'{fit(clean(d.get("label") or d["mount"]), 14)} {bar(d["percent"], bw, tone(d["percent"], 80, 90))} {d["percent"]:3.0f}% {DIM}{size(d["free"])} {t["free"]}{RESET}' for d in disks]


def process_lines(processes, width):
    return [f'{fit(clean(p["name"]), max(10, width - 22))} {p["cpu"]:5.1f}% {DIM}{size(p["memory"])}{RESET}' for p in processes]


# ---------------------------------------------------------------- desenho
def render(data, history, cols=80, rows=25):
    """Devolve exatamente `rows` linhas com `cols` colunas visíveis."""
    t = words(data.get('lang'))
    now = data.get('time') or time.time()
    cols, rows = max(60, cols), max(20, rows)
    width = cols - 2
    left = (width - 2) // 2
    right = width - 2 - left
    clock = time.strftime('%d/%m/%Y %H:%M:%S', time.localtime(now))
    title = f' XDC CONTROL {data.get("version", "")}  {clean(data.get("hostname", ""))}'
    out = [BAR_TITLE + fit(title, cols - len(clock) - 1) + BAR_TITLE + clock + ' ' + RESET]
    m = data.get('metric')
    info = [clean(data.get('ip') or ''), clean(data.get('os') or '')]
    if m:
        info.append(f'{t["up"]} {span(m.get("uptime", 0))}')
        if m.get('load'):
            info.append(f'{t["load"]} ' + ' '.join(f'{v:.2f}' for v in m['load']))
    out.append(' ' + fit(DIM + '  ·  '.join(i for i in info if i) + RESET, width))
    if not m:
        out += ['', ' ' + t['waiting']]
        return [fit(line, cols) for line in (out + [''] * rows)[:rows]]

    health = health_line(data, t)
    if health:
        out.append(' ' + fit(health, width))
    tall = rows >= 32
    gh = 6 if rows >= 56 else 4 if tall else 2
    cpu, mem = m['cpu'], m['memory']['percent']

    def head(label, percent, extra):
        return f'{BOLD}{label}{RESET} {tone(percent)}{percent:5.1f}%{RESET} {DIM}{extra}{RESET}'
    out += [' ' + line for line in columns([head(t['cpu'], cpu, f'{m.get("cores", "")} cores')], [head(t['mem'], mem, f'{size(m["memory"]["used"])} / {size(m["memory"]["total"])}')], left, right)]
    out += [' ' + line for line in columns(graph(history['cpu'], left, gh, 100, CYAN), graph(history['mem'], right, gh, 100, MAGENTA), left, right)]
    disk, swap = m['disk'], m['swap']
    bw = max(8, left - 30)
    out.append(' ' + columns([f'{BOLD}{t["disk"]:<7}{RESET} {bar(disk["percent"], bw, tone(disk["percent"], 80, 90))} {disk["percent"]:4.0f}% {DIM}{size(disk["free"])}{RESET}'],
                             [f'{BOLD}{t["swap"]:<7}{RESET} {bar(swap["percent"], max(8, right - 30), tone(swap["percent"], 50, 80))} {swap["percent"]:4.0f}% {DIM}{size(swap["total"])}{RESET}'], left, right)[0])
    net = m['network']
    netline = f'{BOLD}{t["net"]:<7}{RESET} {GREEN}{t["in"]} {size(net["rx"])}/s{RESET}  {YELLOW}{t["out"]} {size(net["tx"])}/s{RESET}'
    if tall:
        peak = max(1024.0, *history['rx'], *history['tx']) if history['rx'] else 1024.0
        out.append(' ' + netline)
        out += [' ' + line for line in columns(graph(history['rx'], left, 2, peak, GREEN), graph(history['tx'], right, 2, peak, YELLOW), left, right)]
    else:
        out.append(' ' + netline)

    footer = 2
    disks, processes = data.get('disks') or [], data.get('processes') or []
    extra = 5 if rows >= 56 else 3 if rows >= 32 else 0
    if extra and (disks or processes):
        out.append(' ' + columns([heading(t['disks'], left)], [heading(t['procs'], right)], left, right)[0])
        out += [' ' + line for line in columns(listing(disk_lines(disks, t, left), extra, t), listing(process_lines(processes[:extra], right), extra, t), left, right)]
    remaining = rows - len(out) - footer
    block = max(7, remaining)
    low = max(3, min(7, block // 3))          # linhas para backups e avisos
    top = max(3, block - low - 2)             # linhas para sites e serviços

    sites = []
    for s in sorted(data.get('sites') or [], key=lambda s: (s.get('up') is True, s.get('name', ''))):
        extra = f' {DIM}{s["latency"]} ms{RESET}' if s.get('up') and s.get('latency') is not None else f' {DIM}{clean(s.get("detail") or "")}{RESET}'
        sites.append(f'{badge(t, s.get("up"))} {clean(s.get("name", ""))}{extra}')
    services = [f'{badge(t, s["up"])} {clean(s["name"])}' for s in data.get('services') or []]
    c = data.get('containers')
    if c:
        services.insert(0, f'{badge(t, True if not c["stopped"] else "warn")} {t["containers"]}: {c["running"]} {t["running"]}, {c["stopped"]} {t["stopped"]}')
    out.append(' ' + columns([heading(t['sites'], left)], [heading(t['services'], right)], left, right)[0])
    out += [' ' + line for line in columns(listing(sites or [DIM + t['no_sites'] + RESET], top, t), listing(services, top, t), left, right)]

    b = data.get('backup') or {}
    backups = []
    if b.get('failed'):
        backups.append(f'{badge(t, False)} {t["bk_failed"]}')
    if not b.get('enabled'):
        backups.append(f'{badge(t, "warn")} {t["bk_off"]}')
    elif b.get('overdue'):
        backups.append(f'{badge(t, "warn")} {t["bk_old"]}')
    if b.get('last'):
        good = not (b.get('failed') or b.get('overdue'))
        backups.append(f'{badge(t, True if good else "warn")} {t["bk_last"]}: {t["ago"].format(span(now - b["last"]))}')
    else:
        backups.append(f'{badge(t, "warn")} {t["bk_never"]}')
    if b.get('next'):
        backups.append(f'{DIM}{t["bk_next"]}: {time.strftime("%d/%m %H:%M", time.localtime(b["next"]))}{RESET}')
    if b.get('local_only'):
        backups += [f'{DIM}{line}{RESET}' for line in textwrap.wrap(t['bk_local'], left)]
    alerts = [f'{badge(t, False if a.get("level") == "danger" else "warn")} {clean(a.get("title", ""))}' for a in data.get('alerts') or []]
    if data.get('panel') is False:
        alerts.insert(0, f'{badge(t, False)} {t["panel_down"]}')
    out.append(' ' + columns([heading(t['backups'], left)], [heading(t['alerts'], right)], left, right)[0])
    out += [' ' + line for line in columns(listing(backups, low, t), listing(alerts or [f'{badge(t, True)} {t["all_good"]}'], low, t), left, right)]

    out = out[:rows - footer]
    out += [''] * (rows - footer - len(out))
    out.append(' ' + DIM + '─' * width + RESET)
    out.append(' ' + fit(f'{t["access"]}: {BOLD}{clean(data.get("access", ""))}{RESET}', width))
    return [fit(line, cols) for line in out]


# ---------------------------------------------------------------- recolha
# ---------------------------------------------------------------- adaptação ao servidor (panel.env)
# Servidores que já tinham serviços, discos e cópias próprias antes do painel: o ecrã mostra-os sem o painel os gerir.
#   XDC_SCREEN_SERVICES="E-mail=postfix+dovecot,Túnel=cloudflared,redis-server"   grupos (rótulo=unidade+unidade) ou unidades soltas;
#                                                                                   substitui a lista por omissão (as unidades com falha aparecem sempre)
#   XDC_SCREEN_DISK_LABELS="/srv/nas=NAS"                                         nome a mostrar para um ponto de montagem
#   XDC_SCREEN_BACKUPS=/caminho/estado.json                                       cópias feitas fora do painel: {"destinations": [{"name", "ok", "last", "present", "detail"}]}
#   XDC_SCREEN_MAX_SITES=30                                                       quantos domínios encontrados são verificados
def service_groups(raw=None):
    """Lê XDC_SCREEN_SERVICES: [(rótulo, [unidades])]. Vazio = lista por omissão."""
    raw = os.environ.get('XDC_SCREEN_SERVICES', '') if raw is None else raw
    groups = []
    for part in (p.strip() for p in raw.split(',')):
        if not part:
            continue
        label, _, units = part.partition('=') if '=' in part else (part, '', part)
        units = [u.strip().removesuffix('.service') for u in units.split('+') if re.fullmatch(r'[\w@.:-]+', u.strip())]
        if units:
            groups.append((label.strip()[:40] or units[0], units))
    return groups


def disk_labels(raw=None):
    raw = os.environ.get('XDC_SCREEN_DISK_LABELS', '') if raw is None else raw
    out = {}
    for part in raw.split(','):
        mount, _, label = part.partition('=')
        if mount.strip().startswith('/') and label.strip():
            out[mount.strip().rstrip('/') or '/'] = label.strip()[:30]
    return out


def external_backups(path=None):
    """Destinos de cópia geridos fora do painel (lidos de um JSON escrito pelos scripts do servidor). None = não configurado."""
    path = path or os.environ.get('XDC_SCREEN_BACKUPS', '')
    if not path:
        return None
    try:
        raw = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    rows = []
    for d in (raw.get('destinations') if isinstance(raw, dict) else raw) or []:
        if not isinstance(d, dict) or not d.get('name'):
            continue
        last = d.get('last')
        rows.append({'name': str(d['name'])[:40], 'ok': bool(d.get('ok')), 'present': d.get('present', True) is not False,
                     'last': float(last) if isinstance(last, (int, float)) else None, 'detail': str(d.get('detail') or '')[:60]})
    return rows[:6]



# Nomes legíveis dos sensores do SMC da Apple (Mac mini, MacBook…); os códigos que não estão na lista ficam de fora
# (a mesma lista branca do pico de temperatura, em `applesmc.py`).
APPLESMC_NAMES = applesmc.NAMES


def sensor_rows(t):
    """Todos os sensores de temperatura que fazem sentido, com nomes legíveis: processador primeiro, depois o resto, discos no fim."""
    rows, seen = [], set()
    for s in t.get('sensors') or []:
        source, label = str(s.get('source') or ''), str(s.get('label') or '')
        if source == 'applesmc':
            name = APPLESMC_NAMES.get(label)
        elif source in ('coretemp', 'k10temp', 'zenpower'):
            name = 'CPU (pacote)' if label.startswith(('Package', 'Tctl', 'Tdie')) else re.sub(r'^Core (\d+)$', r'Núcleo \1', label)
        elif source == 'smartctl':
            name = 'Disco ' + label.rsplit('/', 1)[-1]
        else:
            name = label
        if not name or name in seen or not isinstance(s.get('current'), (int, float)):
            continue
        seen.add(name)
        rank = 0 if name == 'CPU (pacote)' else 1 if name.startswith('Núcleo') else 3 if s.get('group') == 'Discos' else 2
        rows.append((rank, -s['current'] if rank == 2 else 0, len(rows), {'name': name[:32], 'value': round(float(s['current']), 1), 'level': s.get('level') or 'ok'}))
    return [r[3] for r in sorted(rows)][:40]


def fan_rows(base='/sys/class/hwmon', fallback=()):
    """Ventoinhas: rotação atual e, quando o controlador os dá, os limites (para a barra)."""
    names = {'exhaust': 'Ventoinha (exaustão)', 'master': 'Ventoinha', 'cpu': 'Ventoinha do CPU', 'odd': 'Ventoinha (unidade ótica)', 'hdd': 'Ventoinha do disco'}
    out = []
    for path in sorted([*Path(base).glob('hwmon*/fan*_input'), *Path(base).glob('hwmon*/device/fan*_input')]):   # applesmc põe-nos em device/
        stem = path.name[:-len('_input')]
        read = lambda suffix: (path.parent / f'{stem}_{suffix}').read_text().strip()
        try:
            rpm = int(read('input'))
        except (OSError, ValueError):
            continue
        try:
            label = read('label')
        except OSError:
            label = ''
        limits = []
        for suffix in ('min', 'max'):
            try:
                limits.append(int(read(suffix)))
            except (OSError, ValueError):
                limits.append(None)
        out.append({'name': names.get(label.strip().lower(), label.strip() or f'Ventoinha {stem[3:]}')[:32], 'rpm': rpm, 'min': limits[0], 'max': limits[1]})
    if not out:
        out = [{'name': names.get(str(f.get('label') or '').strip().lower(), str(f.get('label') or 'Ventoinha'))[:32], 'rpm': int(f['rpm']), 'min': None, 'max': None} for f in fallback if isinstance(f.get('rpm'), (int, float))]
    return out[:6]


def traffic(path=None):
    """Visitas, acessos e outros números que o servidor já recolhe (JSON escrito pelos scripts do servidor). None = não configurado."""
    path = os.environ.get('XDC_SCREEN_TRAFFIC', '') if path is None else path
    if not path:
        return None
    try:
        raw = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(raw, dict):
        return {}
    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    pick = lambda d, keys: {k: num(d.get(k)) for k in keys} if isinstance(d, dict) else {}
    out = {'generated': num(raw.get('generated')), 'totals': pick(raw.get('totals'), ('visitors', 'pages', 'requests')),
           'series': [pick(s, ('ts', 'pages', 'requests')) for s in (raw.get('series') or [])[-48:] if isinstance(s, dict)],
           'top_sites': [{'host': str(s.get('host') or '')[:48], 'pages': num(s.get('pages')) or 0, 'visitors': num(s.get('visitors')) or 0}
                         for s in (raw.get('top_sites') or [])[:8] if isinstance(s, dict) and s.get('host')],
           'events': pick(raw.get('security_events'), ('firewall', 'bans')), 'banned_now': num((raw.get('security') or {}).get('banned_now')),
           'mail_queue': num(raw.get('mail_queue'))}
    if isinstance(raw.get('nas'), dict):
        out['nas'] = {'mounted': bool(raw['nas'].get('mounted')), **pick(raw['nas'], ('total', 'used', 'percent'))}
    if isinstance(raw.get('disk_health'), dict):
        out['disk_health'] = {'passed': bool(raw['disk_health'].get('passed')), **pick(raw['disk_health'], ('pending', 'reallocated'))}
    return out


# ---------------------------------------------------------------- página 3 sem ficheiro externo: visitas lidas dos registos do Nginx
NGINX_LOGS = Path(os.environ.get('XDC_NGINX_LOGS', '/var/log/nginx'))
ACCESS_LINE = re.compile(r'^(\S+) \S+ \S+ \[([^\]]+)\] "(\S+) (\S+)[^"]*" (\d{3}) \S+ "[^"]*" "([^"]*)"')
STATIC_ASSET = re.compile(r'\.(?:js|css|png|jpe?g|gif|svg|webp|ico|woff2?|ttf|map|avif|mp4|json|xml|txt)(?:\?|$)', re.I)
ROBOT = re.compile(r'bot|crawl|spider|slurp|curl|wget|python|monitor|uptime|headless|xdc-screen', re.I)
_builtin_cache = {'at': 0.0, 'value': None}


def _tail_lines(path, max_bytes):
    """Linhas do fim de um ficheiro, uma a uma (o serviço do ecrã tem pouca memória: nunca se carrega o registo inteiro)."""
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            start = max(0, f.tell() - max_bytes)
            f.seek(start)
            if start:
                f.readline()           # a primeira linha vem cortada a meio
            for raw in f:
                yield raw.decode(errors='replace')
    except OSError:
        return


def _log_hosts():
    """Nome de cada registo xdc-<id>.access.log: o domínio do site (ou o próprio id)."""
    names = {}
    try:
        from . import store
        for s in store.sites():
            names[str(s.get('id'))] = s.get('domain') or s.get('name') or s.get('id')
    except Exception:
        pass
    return names


def _count_since(path, since, pattern, stamp):
    """Quantas linhas de um registo de sistema batem com `pattern` desde `since` (fail2ban e firewall, últimas 24 h)."""
    from datetime import datetime
    total = 0
    year = time.localtime().tm_year
    for line in _tail_lines(path, 4_000_000):
        if pattern not in line:
            continue
        m = stamp.match(line)
        if not m:
            continue
        text = m.group(1)
        try:
            if text[:4].isdigit():
                ts = datetime.fromisoformat(text.replace(',', '.').replace(' ', 'T')[:26]).timestamp()
            else:
                ts = time.mktime(time.strptime(f'{year} {text}', '%Y %b %d %H:%M:%S'))
        except (ValueError, OverflowError):
            continue
        total += ts >= since
    return total


def _log_host(name, hosts):
    """O site a que pertence um registo: xdc-<id>.access.log → domínio; access.log → «nginx» (sites fora do painel)."""
    stem = name[:-len('.access.log')] if name.endswith('.access.log') else ''
    key = stem[4:]
    if key.startswith(('sub-', 'api-')):      # subdomínios e APIs escrevem em xdc-sub-<nome> e xdc-api-<nome>: o nome já é o endereço
        key = key[4:]
    return hosts.get(key, key) if stem.startswith('xdc-') else ('nginx' if stem in ('', 'access') else stem)


class LiveTraffic:
    """Visitas das últimas 24 h, ao vivo. A primeira leitura percorre o fim dos registos do Nginx; as seguintes leem só as linhas novas
    (posição guardada por ficheiro, rotação detetada pelo inode), por isso pode correr de poucos em poucos segundos sem custo.
    Contas por minuto; sem cookies: um visitante é a rede /24 + navegador, por dia."""
    WINDOW = 24 * 3600
    STEP_MAX = 4_000_000        # no máximo isto por ficheiro e por leitura: um pico de tráfego nunca prende o serviço do ecrã

    def __init__(self, logs=None):
        self.logs = NGINX_LOGS if logs is None else Path(logs)
        self.pos = {}                 # ficheiro → (inode, posição)
        self.minutes = {}             # minuto → [pedidos, páginas]
        self.host_pages = {}          # site → {minuto: páginas}
        self.visitors = {}            # visitante → última vez
        self.host_visitors = {}       # site → {visitante: última vez}
        self.found = False
        self.lock = threading.Lock()

    def _take(self, line, host, since, now):
        import hashlib
        import ipaddress
        from datetime import datetime
        m = ACCESS_LINE.match(line)
        if not m:
            return
        self.found = True
        try:
            ts = datetime.strptime(m[2], '%d/%b/%Y:%H:%M:%S %z').timestamp()
        except ValueError:
            return
        if ts < since or ts > now + 60:
            return
        minute = int(ts // 60)
        slot = self.minutes.setdefault(minute, [0, 0])
        slot[0] += 1
        code, ua = int(m[5]), m[6]
        if m[3] != 'GET' or code >= 400 or ROBOT.search(ua) or STATIC_ASSET.search(m[4]):
            return
        slot[1] += 1
        try:
            net = str(ipaddress.ip_network(m[1] + ('/24' if '.' in m[1] else '/48'), strict=False))
        except ValueError:
            net = m[1]
        who = hashlib.sha256(f'{net}|{ua}|{time.strftime("%Y%m%d", time.localtime(ts))}'.encode()).hexdigest()[:16]
        self.visitors[who] = max(ts, self.visitors.get(who, 0))
        pages = self.host_pages.setdefault(host, {})
        pages[minute] = pages.get(minute, 0) + 1
        seen = self.host_visitors.setdefault(host, {})
        seen[who] = max(ts, seen.get(who, 0))

    def _new_lines(self, path, inode, size, limit):
        """Só o que foi escrito desde a última leitura; uma linha ainda a meio fica para a próxima."""
        known = self.pos.get(path)
        start = known[1] if known and known[0] == inode and known[1] <= size else 0      # rodado ou truncado: recomeça do princípio
        skipped = size - start > limit
        if skipped:
            start = size - limit
        try:
            with open(path, 'rb') as f:
                f.seek(start)
                data = f.read(size - start)
        except OSError:
            return
        begin = data.find(b'\n') + 1 if skipped and start else 0      # saltou para a frente: a primeira linha vem cortada a meio
        end = data.rfind(b'\n') + 1
        self.pos[path] = (inode, start + max(begin, end))
        for raw in data[begin:end].splitlines():
            yield raw.decode(errors='replace')

    def update(self, now=None):
        now = time.time() if now is None else now
        since = now - self.WINDOW
        files = sorted(self.logs.glob('*access.log')) if self.logs.is_dir() else []
        hosts = _log_hosts() if files else {}
        with self.lock:
            for current in files:
                host, key = _log_host(current.name, hosts), str(current)
                try:
                    st = current.stat()
                except OSError:
                    continue
                first = key not in self.pos
                if first:                      # primeira vez: também o fim do registo já rodado
                    for line in _tail_lines(current.with_name(current.name + '.1'), 3_000_000):
                        self._take(line, host, since, now)
                for line in self._new_lines(key, st.st_ino, st.st_size, 8_000_000 if first else self.STEP_MAX):
                    self._take(line, host, since, now)
            for gone in [k for k in self.pos if not Path(k).exists()]:
                del self.pos[gone]
            self._prune(since)
        return self

    def _prune(self, since):
        floor = int(since // 60)
        for minute in [m for m in self.minutes if m < floor]:
            del self.minutes[minute]
        for table in (self.visitors, *self.host_visitors.values()):
            for who in [w for w, ts in table.items() if ts < since]:
                del table[who]
        for host in list(self.host_pages):
            pages = self.host_pages[host]
            for minute in [m for m in pages if m < floor]:
                del pages[minute]
            if not pages:
                del self.host_pages[host]
                self.host_visitors.pop(host, None)

    def snapshot(self, now=None, buckets=24):
        now = time.time() if now is None else now
        since, step = now - self.WINDOW, self.WINDOW / buckets
        series = [{'ts': int(since + i * step), 'pages': 0, 'requests': 0} for i in range(buckets)]
        with self.lock:
            for minute, (requests, pages) in self.minutes.items():
                ts = minute * 60 + 59          # o minuto conta inteiro enquanto o seu fim estiver dentro das 24 h
                if ts < since:
                    continue
                b = max(0, min(buckets - 1, int((minute * 60 - since) / step)))
                series[b]['requests'] += requests
                series[b]['pages'] += pages
            top = sorted(({'host': str(h)[:48], 'pages': sum(p.values()), 'visitors': len(self.host_visitors.get(h, {}))} for h, p in self.host_pages.items()),
                         key=lambda x: -x['pages'])[:8]
            # últimos 5 minutos: o que está a acontecer agora
            recent = int(now // 60) - 4
            live = {'requests': sum(v[0] for m, v in self.minutes.items() if m >= recent), 'pages': sum(v[1] for m, v in self.minutes.items() if m >= recent),
                    'visitors': sum(1 for ts in self.visitors.values() if ts >= now - 300)}
            return {'generated': int(now), 'source': 'nginx', 'available': self.found,
                    'totals': {'visitors': len(self.visitors), 'pages': sum(s['pages'] for s in series), 'requests': sum(s['requests'] for s in series)},
                    'series': series, 'top_sites': top, 'live': live}


_events_cache = {'at': 0.0, 'value': {'firewall': None, 'bans': None}}


def security_events(now=None, ttl=60):
    """Bloqueios do Fail2ban e da firewall nas últimas 24 h (percorre o fim dos registos: guardado um minuto)."""
    now = time.time() if now is None else now
    if time.time() - _events_cache['at'] < ttl:
        return _events_cache['value']
    since = now - 24 * 3600
    stamp_iso = re.compile(r'^(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?)')
    stamp_any = re.compile(r'^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?|[A-Z][a-z]{2} [ \d]\d \d{2}:\d{2}:\d{2})')
    bans = _count_since('/var/log/fail2ban.log', since, ' Ban ', stamp_iso) if Path('/var/log/fail2ban.log').exists() else None
    fw_log = next((p for p in ('/var/log/ufw.log', '/var/log/firewalld') if Path(p).exists()), None)
    firewall = _count_since(fw_log, since, 'BLOCK', stamp_any) if fw_log else None
    _events_cache.update(at=time.time(), value={'firewall': firewall, 'bans': bans})
    return _events_cache['value']


def builtin_traffic(now=None, logs=None):
    """Visitas das últimas 24 h a partir dos registos de acesso do Nginx (os sites publicados pelo painel escrevem em xdc-<id>.access.log
    e o resto em access.log), mais os bloqueios do Fail2ban e da firewall. Leitura completa, de uma vez (o painel e os testes)."""
    now = time.time() if now is None else now
    return {**LiveTraffic(logs).update(now).snapshot(now), 'events': security_events(now), 'banned_now': None, 'mail_queue': None}


_live_traffic = None


def screen_traffic():
    """Página 3: o JSON de XDC_SCREEN_TRAFFIC quando existe (os scripts do servidor sabem mais), senão os registos do Nginx seguidos ao vivo."""
    global _live_traffic
    external = traffic()
    if external:
        return external
    try:
        if _live_traffic is None:
            _live_traffic = LiveTraffic()
        _builtin_cache['value'] = {**_live_traffic.update().snapshot(), 'events': security_events(), 'banned_now': None, 'mail_queue': None}
    except Exception as exc:       # um registo estranho nunca apaga a página
        print(f'xdc-screen: traffic: {exc}', file=sys.stderr)
        _live_traffic = None
        _builtin_cache['value'] = _builtin_cache['value'] or {}
    _builtin_cache['at'] = time.time()
    return _builtin_cache['value']


def unit_states(units):
    """Estado de várias unidades systemd numa só chamada."""
    if not units or not shutil.which('systemctl'):
        return {}
    try:
        out = subprocess.run(['systemctl', 'is-active', '--', *units], capture_output=True, text=True, timeout=10).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return {}
    return dict(zip(units, out)) if len(out) == len(units) else {}


def _proc_text(path):
    try:
        return Path(path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''


def process_summary(top=(), proc='/proc'):
    """Quantos processos há e em que estado, threads, ficheiros abertos, ligações TCP e o arranque da máquina.
    Lê o /proc diretamente (barato mesmo com milhares de ligações); `top` são os processos já medidos por system.processes()."""
    import psutil
    states, threads, users = {'running': 0, 'sleeping': 0, 'zombie': 0, 'stopped': 0}, 0, set()
    for p in psutil.process_iter(['status', 'num_threads', 'username']):
        try:
            i = p.info
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
        status = i.get('status') or ''
        key = 'running' if status == psutil.STATUS_RUNNING else 'zombie' if status == psutil.STATUS_ZOMBIE else \
              'stopped' if status in (psutil.STATUS_STOPPED, getattr(psutil, 'STATUS_TRACING_STOP', 'tracing-stop')) else 'sleeping'
        states[key] += 1
        threads += i.get('num_threads') or 0
        if i.get('username'):
            users.add(i['username'])
    out = {'total': sum(states.values()), **states, 'threads': threads, 'users': len(users), 'boot': int(psutil.boot_time()),
           'forks': None, 'fds': None, 'fds_max': None, 'tcp': None, 'tcp_tw': None,
           'top': [{'pid': r['pid'], 'name': r['name'], 'user': r.get('user') or '', 'cpu': round(r['cpu'], 1), 'memory': r['memory']}
                   for r in sorted(top, key=lambda r: (r['cpu'], r['memory']), reverse=True)[:8]]}
    for line in _proc_text(f'{proc}/stat').splitlines():
        if line.startswith('processes '):       # processos criados desde o arranque
            out['forks'] = int(line.split()[1])
    nr = _proc_text(f'{proc}/sys/fs/file-nr').split()
    if len(nr) == 3:
        out['fds'], out['fds_max'] = int(nr[0]) - int(nr[1]), int(nr[2])
    tcp = tw = 0
    for name in ('sockstat', 'sockstat6'):
        for line in _proc_text(f'{proc}/net/{name}').splitlines():
            if line.startswith(('TCP:', 'TCP6:')):
                parts = line.split()
                fields = dict(zip(parts[1::2], parts[2::2]))
                tcp += int(fields.get('inuse', 0))
                tw += int(fields.get('tw', 0))
    if tcp or tw or Path(f'{proc}/net/sockstat').exists():
        out['tcp'], out['tcp_tw'] = tcp, tw
    return out


class Collector:
    """Lê o servidor em segundo plano: o desenho nunca fica à espera de uma verificação lenta."""

    def __init__(self):
        self.data = {'lang': os.environ.get('XDC_LANG') or 'en'}
        self.history = {k: deque(maxlen=400) for k in ('cpu', 'mem', 'rx', 'tx')}
        self.lock = threading.Lock()
        self.updates = (0, 0, 0)

    def seed(self):
        from . import store
        try:
            rows = store.query('SELECT cpu, memory, rx, tx FROM metric_points WHERE time>? ORDER BY time', (time.time() - 1800,))[-400:]
        except Exception as exc:     # base de dados ainda sem tabelas (painel nunca arrancou): o gráfico começa vazio
            print(f'xdc-screen: seed: {exc}', file=sys.stderr)
            return
        for row in rows:
            for key, column in (('cpu', 'cpu'), ('mem', 'memory'), ('rx', 'rx'), ('tx', 'tx')):
                self.history[key].append(row[column] or 0)

    def fast(self):
        from . import system
        m = system.sample()
        with self.lock:
            self.data.update(metric=m, time=time.time())
            for key, value in (('cpu', m['cpu']), ('mem', m['memory']['percent']), ('rx', m['network']['rx']), ('tx', m['network']['tx'])):
                self.history[key].append(value or 0)

    # (parte, segundos entre leituras): cada uma corre no seu próprio fio, por isso um site que não responde
    # ou um `docker` lento nunca atrasa as outras.
    # Ecrã ao vivo: o que muda depressa (processos, visitas, atividade) lê-se de 5 em 5 s; o que custa mais (sites, segurança) um pouco mais devagar.
    PARTS = (('_identity', 20), ('_health', 15), ('_processes', 5), ('_sites', 30), ('_services', 10), ('_backup', 30), ('_alerts', 15),
             ('_security', 20), ('_certs', 300), ('_apps', 15), ('_activity', 5), ('_network', 15), ('_system', 30), ('_internet', 10), ('_traffic', 5))

    def refresh(self, name):
        part = getattr(self, name)
        try:
            result = part()
        except Exception as exc:   # uma verificação que falha não apaga o ecrã: fica o último valor, que envelhece em `ages`
            print(f'xdc-screen: {name}: {exc}', file=sys.stderr)
            return
        with self.lock:
            self.data.update(result)
            self.data['ages'] = {**self.data.get('ages', {}), name.lstrip('_'): time.time()}   # novo dicionário: quem está a serializar o antigo não é afetado

    def slow(self):
        for name, _ in self.PARTS:
            self.refresh(name)

    def start(self):
        """Arranca um fio por parte, desfasados para não pedirem tudo no mesmo segundo."""
        for index, (name, every) in enumerate(self.PARTS):
            threading.Thread(target=self._loop, args=(name, every, index * 0.4), daemon=True, name=f'xdc-screen{name}').start()

    def _loop(self, name, every, delay):
        time.sleep(delay)
        while True:
            self.refresh(name)
            time.sleep(every)

    def _identity(self):
        from . import app, system
        host = system.host()
        ip = next((a['address'] for a in host['addresses'] if '.' in a['address'] and not a['address'].startswith('127.') and not system.is_virtual_nic(a['interface'])), '')
        port = os.environ.get('XDC_PORT', '8095')
        try:
            with socket.create_connection(('127.0.0.1', int(port)), timeout=3):
                panel = True
        except OSError:
            panel = False
        access = f'ssh -L {port}:127.0.0.1:{port} user@{ip or "SERVER"}  ->  http://127.0.0.1:{port}' if app.tunnel_only() else f'http://{ip or "SERVER"}:{port}'
        labels = disk_labels()
        disks = [{'mount': d['mount'], 'percent': d['percent'], 'free': d['free'], **({'label': labels[d['mount']]} if d['mount'] in labels else {})}
                 for d in host['disks'] if not d['mount'].startswith(('/boot', '/snap', '/var/lib/docker', '/run'))]
        return {'hostname': host['hostname'], 'os': host['os'], 'ip': ip, 'version': 'v' + app.VERSION, 'access': access, 'panel': panel, 'lang': app.default_language() or 'en', 'disks': disks[:6],
                'kernel': host.get('kernel'), 'arch': host.get('arch'), 'cpu_model': system._cpu_model() if hasattr(system, '_cpu_model') else None}

    def _health(self):
        from . import features, hardware, system
        t = hardware.temperatures()
        cpu = [s['current'] for s in t['sensors'] if s['group'] == 'Processador'] or [s['current'] for s in t['sensors'][:1]]
        fans = fan_rows(fallback=t['fans'])
        health = {'temp': max(cpu) if cpu else None, 'fan': max((f['rpm'] for f in fans if f['rpm']), default=None), 'sensors': sensor_rows(t), 'fans': fans,
                  'reboot': bool(system.host_extra().get('reboot_required')), 'updates': None, 'security': 0, 'firewall': None}
        if system.LINUX:
            if time.time() - self.updates[0] > 3600:      # perguntar ao gestor de pacotes é lento: uma vez por hora chega
                rows = features.list_updates()
                self.updates = (time.time(), len(rows), sum(r['security'] for r in rows))
            health.update(updates=self.updates[1], security=self.updates[2])
            fw = features.firewall_view()
            if fw['engine']:
                health['firewall'] = fw['active']
        return {'health': health}

    def _traffic(self):
        return {'traffic': screen_traffic()}

    def _processes(self):
        """O que mais pesa, por aplicação (somando os processos com o mesmo nome): é o que o ecrã mostra, na mesma medição do painel."""
        from . import system
        top = system.processes()
        return {'processes': top[:6], 'consumers': {k: system.CONSUMERS[k][:5] for k in ('memory', 'cpu')}, 'procs': process_summary(top)}
    def _sites(self):
        from . import ops, store
        state, found, seen = ops._state(), [], set()
        for monitor in ops.monitors():
            if not monitor['enabled']:
                continue
            s = state.get(monitor['id'], {})
            found.append({'name': monitor['name'], 'up': s.get('up'), 'latency': s.get('latency'), 'detail': s.get('detail', '')})
            seen.add(monitor['target'].split('//')[-1].strip('/'))
        domains = [(s['name'], s['domain']) for s in store.sites() if s.get('domain')]
        try:
            from . import discovery
            domains += [(d['domain'], d['domain']) for d in discovery.snapshot()['domains'] if not d.get('managed')]
        except Exception:
            pass
        try:
            limit = max(1, min(200, int(os.environ.get('XDC_SCREEN_MAX_SITES', '30'))))
        except ValueError:
            limit = 30
        # o mesmo domínio aparece uma vez por proxy (p.ex. cloudflared e nginx): o limite conta domínios distintos
        todo = []
        for name, domain in domains:
            if len(todo) >= limit:
                break
            if domain in seen or '*' in domain:
                continue
            seen.add(domain)
            todo.append((name, domain))
        # verificados em paralelo: dezenas de sites em série atrasavam a primeira leitura alguns minutos
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=6, thread_name_prefix='xdc-screen-site') as pool:
            results = list(pool.map(lambda item: ops.check_monitor({'kind': 'http', 'target': 'https://' + item[1]}), todo))
        for (name, _), (up, ms, detail) in zip(todo, results):
            found.append({'name': name, 'up': up, 'latency': ms, 'detail': detail if len(detail) < 20 else detail[:19]})
        return {'sites': found}

    def _services(self):
        from . import system
        groups = service_groups()
        wanted = ('xdc-panel', 'nginx', 'apache2', 'docker', 'ssh', 'sshd', 'cron', 'crond', 'postgresql', 'mariadb', 'mysql', 'fail2ban', 'ufw')
        listed = system.services()
        if groups:
            # lista escolhida no panel.env: um grupo está OK com todas as unidades ativas, em FALHA se alguma falhou
            covered = {u for _, units in groups for u in units} | {'xdc-panel'}
            states = unit_states(sorted(covered))
            services = []
            for label, units in [('xdc-panel', ['xdc-panel']), *groups]:
                got = [states.get(u, 'unknown') for u in units]
                services.append({'name': label, 'up': True if all(s == 'active' for s in got) else False if any(s in ('failed', 'inactive') for s in got) else 'warn'})
            services += [{'name': s['name'].removesuffix('.service'), 'up': False} for s in listed
                         if s['active'] == 'failed' and s['name'].removesuffix('.service') not in covered]
        else:
            services = [{'name': s['name'].removesuffix('.service'), 'up': True if s['active'] == 'active' else False if s['active'] == 'failed' else 'warn'}
                        for s in listed if s['name'].removesuffix('.service') in wanted or s['active'] == 'failed']
        services.sort(key=lambda s: (s['up'] is True, s['name']))
        out = {'services': services}
        if shutil.which('docker'):
            states = system.run(['docker', 'ps', '-a', '--format', '{{.State}}'], check=False).split()
            out['containers'] = {'running': states.count('running'), 'stopped': len(states) - states.count('running')}
        return out

    def _backup(self):
        from . import backupsets
        return {'backup': {**backupsets.status(), 'external': external_backups()}}

    def _alerts(self):
        from . import features
        found = features.notifications()
        rows = [n for n in found if n['level'] in ('danger', 'warning')]
        if external_backups():      # as cópias são feitas fora do painel: o aviso «sem cópias automáticas» seria falso
            rows = [n for n in rows if n.get('kind') != 'backup']
        rows.sort(key=lambda n: n['level'] != 'danger')
        update = next((n for n in found if n.get('kind') == 'panel-update'), None)
        return {'alerts': [{'level': n['level'], 'title': n['title'], 'kind': n.get('kind', '')} for n in rows],
                'panel_update': {'title': update['title'], 'detail': update['detail']} if update else None}

    def _security(self):
        """Quem tenta entrar e quem está lá dentro: fail2ban, sessões SSH, ligações externas e portas abertas a toda a rede."""
        import psutil
        from . import features, netsec
        out = {'f2b': False, 'jails': [], 'banned': 0, 'failed': 0, 'logins': [], 'external': 0, 'connections': 0, 'remotes': [], 'exposed': []}
        try:
            f2b = netsec.fail2ban()
            out['f2b'] = f2b['installed']
            out['jails'] = [{'jail': j['jail'], 'banned': j['banned'], 'failed': j['failed'], 'total': j['total']} for j in f2b['jails']][:8]
            out['banned'] = sum(j['banned'] for j in f2b['jails'])
            out['failed'] = sum(j['failed'] for j in f2b['jails'])
        except Exception as exc:
            print(f'xdc-screen: fail2ban: {exc}', file=sys.stderr)
        try:
            out['logins'] = [{'user': u.name, 'host': u.host or 'local', 'since': u.started} for u in psutil.users()][:8]
        except Exception:
            pass
        try:
            conn = netsec.connections()
            out.update(external=conn['external'], connections=conn['total'], remotes=conn['top_remotes'][:6])
        except Exception as exc:
            print(f'xdc-screen: connections: {exc}', file=sys.stderr)
        try:
            seen = {}
            for c in psutil.net_connections(kind='inet'):
                if c.status == psutil.CONN_LISTEN and c.laddr and c.laddr.ip in ('0.0.0.0', '::') and c.laddr.port in features.DANGEROUS:
                    seen[c.laddr.port] = features.DANGEROUS[c.laddr.port]
            out['exposed'] = [{'port': p, 'name': n} for p, n in sorted(seen.items())]
        except (psutil.Error, OSError):
            pass
        return {'security': out}

    def _certs(self):
        from . import features
        rows = [{'name': c['name'], 'days': c['days']} for c in features.certificates() if c.get('days') is not None]
        rows.sort(key=lambda c: c['days'])
        return {'certs': rows[:30]}

    def _docker(self):
        if not shutil.which('docker'):
            return {'docker': None}
        from . import features, system
        stats = {}
        try:
            stats = {s.get('Name'): s for s in features.docker_stats()}
        except Exception:
            pass
        items = []
        for c in system.containers()[:80]:
            s = stats.get(c.get('Names'), {})
            try:
                cpu = float(str(s.get('CPUPerc', '')).rstrip('%'))
            except ValueError:
                cpu = None
            items.append({'name': c.get('Names', '?'), 'state': c.get('State', ''), 'status': c.get('Status', ''), 'cpu': cpu, 'mem': str(s.get('MemUsage', '')).split('/')[0].strip()})
        items.sort(key=lambda c: (c['state'] == 'running', c['name']))
        return {'docker': {'containers': items}}

    def _apps(self):
        """O que o painel publica: sites e APIs com domínio e estado."""
        from . import apis, store
        rows = []
        for kind, found in (('site', store.sites()), ('api', apis.all_apis())):
            for item in found:
                rows.append({'name': item.get('name') or item.get('id', '?'), 'kind': kind, 'domain': item.get('domain') or '', 'status': str(item.get('status') or '')})
        return {'apps': rows[:60]}

    def _activity(self):
        """Operações do painel (em curso e recentes) e as últimas ações no registo. Só se mostra o tipo de ação, nunca o detalhe."""
        from . import store
        jobs = store.query('SELECT kind, status, created, finished FROM jobs ORDER BY created DESC LIMIT 8')
        audit = store.query('SELECT time, action FROM audit ORDER BY id DESC LIMIT 8')
        return {'jobs': [{'kind': j['kind'], 'status': j['status'], 'time': j['finished'] or j['created']} for j in jobs],
                'audit': [{'time': a['time'], 'action': a['action']} for a in audit]}

    def _network(self):
        import psutil
        from . import system
        out = {'internet': None, 'latency': None, 'ifaces': []}
        if os.environ.get('XDC_NO_PUBLIC_LOOKUP') != '1':     # a mesma opção que desliga a pergunta do IP público
            started = time.time()
            try:
                with socket.create_connection(('1.1.1.1', 53), timeout=3):
                    out.update(internet=True, latency=int((time.time() - started) * 1000))
            except OSError:
                out['internet'] = False
        try:
            for name, st in psutil.net_if_stats().items():
                if not system.is_virtual_nic(name):
                    out['ifaces'].append({'name': name, 'up': st.isup, 'speed': st.speed or None})
        except Exception:
            pass
        return {'network': out}

    def _internet(self):
        """A qualidade real da ligação (latência, velocidade, ligação física, capacidade), medida pelo painel e lida da base de dados."""
        from . import netquality
        s = netquality.summary()
        link = s['link'] or {}
        return {'netq': {'latency': s['latency'], 'lat_history': s['lat_history'][-60:], 'speed': s['speed'], 'speed_history': s['speed_history'][-12:],
                         'link': {k: link.get(k) for k in ('iface', 'kind', 'speed', 'signal', 'quality')}, 'grade': s['grade'], 'capacity': s['capacity'], 'running': s['running']}}

    def _system(self):
        """Relógio sincronizado, fuso horário e inodes: o que falha em silêncio."""
        out = {'tz': time.strftime('%Z') or '', 'ntp': None, 'inodes': None,
               'display': [{'connector': m['connector'], 'mode': m['preferred']} for m in drm_monitors() if m['connected']][:3]}
        if hasattr(os, 'statvfs'):
            try:
                st = os.statvfs('/')
                out['inodes'] = round(100 * (st.f_files - st.f_ffree) / st.f_files, 1) if st.f_files else None
            except OSError:
                pass
        if shutil.which('timedatectl'):
            from . import system
            raw = system.run(['timedatectl', 'show', '-p', 'Timezone', '-p', 'NTPSynchronized'], check=False)
            for line in raw.splitlines():
                key, _, value = line.partition('=')
                if key == 'NTPSynchronized':
                    out['ntp'] = value.strip() == 'yes'
                elif key == 'Timezone' and value.strip():
                    out['tz'] = value.strip()
        return {'clock': out}

    def view(self):
        with self.lock:
            return dict(self.data), {k: list(v) for k, v in self.history.items()}


# ---------------------------------------------------------------- ecrã gráfico (navegador em modo quiosque)
KIOSK_PORT = int(os.environ.get('XDC_SCREEN_PORT', '8096'))
KIOSK_WEB = Path(__file__).resolve().parent.parent / 'web'
KIOSK_ROUTES = {'/': ('screen/index.html', 'text/html; charset=utf-8'), '/screen.css': ('screen/screen.css', 'text/css; charset=utf-8'),
                '/screen.js': ('screen/screen.js', 'text/javascript; charset=utf-8'), '/favicon.svg': ('favicon.svg', 'image/svg+xml'),
                # os ficheiros de todas as marcas prontas (TechLab, X Delta Core…), servidos pelo próprio ecrã
                **{f'/brand/{p.name}': (f'brand/{p.name}', 'image/svg+xml' if p.suffix == '.svg' else 'image/png')
                   for p in (Path(__file__).resolve().parent.parent / 'web' / 'brand').iterdir() if p.suffix in ('.png', '.svg')}}
CONSOLE_COMMAND = '/usr/local/bin/xdc-screen'
KIOSK_CSP = "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"
KIOSK_THEMES = ('azul', 'indigo', 'esmeralda', 'ambar', 'rubi', 'claro')


def current_brand():
    """Nome e logótipo que o utilizador definiu no painel (Definições → Aparência); o ecrã usa exatamente os mesmos."""
    from . import panel
    b = panel.branding()
    logo = b.get('logo')      # o painel dá /api/branding/logo?v=…; o ecrã serve o mesmo ficheiro em /logo
    brand = {'name': b.get('name') or 'XDC Control', 'subtitle': b.get('subtitle') or '', 'logo': '/logo?' + logo.split('?', 1)[1] if logo and '?' in logo else None,
             'preset': b.get('preset') or '', 'icon': None, 'wordmark': None, 'lockup': None, 'accent': b.get('accent')}
    if b.get('preset'):      # marca pronta: ícone e logótipo completo (claro e escuro) servidos pelo próprio ecrã
        brand['icon'] = _brand_url(b['icon'])
        brand['wordmark'] = {k: _brand_url(v) for k, v in (b.get('wordmark') or {}).items()} or None
        if b.get('lockup'):  # logótipo único: o X e o nome num só desenho (o ecrã esconde o ícone à parte)
            brand['lockup'] = {k: _brand_url(v) for k, v in b['lockup'].items()}
    return brand


def _brand_url(value):
    """/brand/<ficheiro>?v=<data do ficheiro>: as imagens ficam em cache um dia, mas uma atualização do painel que mude o
    desenho (o logótipo DELTA CORE, por exemplo) aparece logo no monitor, porque o endereço muda."""
    name = str(value).split('?', 1)[0].rsplit('/', 1)[-1]
    try:
        version = int((KIOSK_WEB / 'brand' / name).stat().st_mtime)
    except OSError:
        return f'/brand/{name}'
    return f'/brand/{name}?v={version}'


def brand_logo():
    from . import panel
    logo = panel._logo_path()
    if not logo:
        return None
    return logo.read_bytes(), next(k for k, v in panel.LOGO_TYPES.items() if v == logo.suffix[1:])


KIOSK_VIEWS = ('main', 'details', 'traffic')   # visão geral, gráficos e detalhe, visitas (registos do Nginx ou XDC_SCREEN_TRAFFIC) com sensores e armazenamento
KIOSK_DEFAULT_VIEWS = list(KIOSK_VIEWS)           # por omissão o ecrã roda pelas três páginas
VIEWS_VERSION = 2       # configurações gravadas antes da v2 tinham a página 3 escondida: passam a ter as três
KIOSK_LANGS = ('', 'pt', 'pt-br', 'en', 'es', 'fr', 'de')
DEFAULT_CONFIG = {'theme': 'azul', 'lang': '', 'views': list(KIOSK_DEFAULT_VIEWS), 'views_version': VIEWS_VERSION, 'rotate': 10, 'page': 5, 'margin': 0, 'shift': True, 'mask_ips': True,
                  'dim_enabled': True, 'dim_from': '22:00', 'dim_to': '07:00', 'dim_level': 55}


def _clock(value, fallback):
    text = str(value or '')
    if len(text) == 5 and text[2] == ':' and text[:2].isdigit() and text[3:].isdigit() and int(text[:2]) < 24 and int(text[3:]) < 60:
        return text
    return fallback


def clean_config(raw):
    """Valida e completa as opções do ecrã; o que vier fora dos limites volta ao valor por omissão."""
    raw = raw if isinstance(raw, dict) else {}
    d = DEFAULT_CONFIG

    def number(key, low, high):
        try:
            return max(low, min(high, int(raw.get(key, d[key]))))
        except (TypeError, ValueError):
            return d[key]
    theme = os.environ.get('XDC_SCREEN_THEME') or raw.get('theme') or d['theme']
    chosen = raw.get('views') if isinstance(raw.get('views'), list) else d['views']
    if isinstance(raw.get('views'), list) and raw.get('views_version', 1) < VIEWS_VERSION and 'traffic' not in chosen and {'main', 'details'} <= set(chosen):
        chosen = [*chosen, 'traffic']     # antes a página 3 nem se podia escolher sem ficheiro externo: quem tinha as duas recebe as três
    views = [v for v in KIOSK_VIEWS if v in chosen] or ['main']
    flag = lambda key: bool(raw.get(key, d[key]))
    return {'theme': theme if theme in KIOSK_THEMES else d['theme'], 'lang': raw.get('lang') if raw.get('lang') in KIOSK_LANGS else '', 'views': views, 'views_version': VIEWS_VERSION,
            'rotate': number('rotate', 5, 120), 'page': number('page', 3, 30), 'margin': number('margin', 0, 8), 'shift': flag('shift'), 'mask_ips': flag('mask_ips'),
            'dim_enabled': flag('dim_enabled'), 'dim_from': _clock(raw.get('dim_from'), d['dim_from']), 'dim_to': _clock(raw.get('dim_to'), d['dim_to']), 'dim_level': number('dim_level', 20, 100)}


def screen_config():
    from . import store
    try:
        return clean_config(store.setting('screen', {}) or {})
    except Exception:     # base de dados ainda sem tabelas: valores por omissão
        return clean_config({})


def build_id():
    """Muda quando muda um ficheiro da página: o ecrã aberto recarrega-se sozinho depois de uma atualização do painel."""
    stamp = max((p.stat().st_mtime_ns for p in (KIOSK_WEB / 'screen').glob('*') if p.is_file()), default=0)
    return f'{stamp % 0xffffffffff:x}'


def kiosk_payload(collector, points=120):
    data, history = collector.view()
    try:
        data['brand'] = current_brand()
    except Exception as exc:    # sem marca o ecrã usa a predefinida; nunca deixa de desenhar
        print(f'xdc-screen: brand: {exc}', file=sys.stderr)
    config = screen_config()
    if config['lang']:
        data['lang'] = config['lang']
    return {'data': data, 'history': {k: v[-points:] for k, v in history.items()}, 'now': time.time(), 'theme': config['theme'], 'config': config, 'build': build_id()}


def make_handler(collector, port=KIOSK_PORT):
    from http.server import BaseHTTPRequestHandler
    hosts = {f'127.0.0.1:{port}', f'localhost:{port}', f'[::1]:{port}'}
    seen = {'at': 0.0}       # última vez que o navegador do monitor pediu dados: o vigia do quiosque usa-o para reiniciar um navegador bloqueado

    class Kiosk(BaseHTTPRequestHandler):
        server_version = 'xdc-screen'
        sys_version = ''

        def reply(self, status, body, kind, cache='no-store'):
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', cache)
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Security-Policy', KIOSK_CSP)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            # só o navegador desta máquina: um nome de anfitrião estranho (DNS rebinding) não passa
            if (self.headers.get('Host') or '').lower() not in hosts:
                return self.reply(403, b'forbidden', 'text/plain')
            path = self.path.split('?', 1)[0]
            if path == '/status.json':
                if not self.headers.get('X-XDC-Preview'):      # a pré-visualização do painel não conta como «o monitor está vivo»
                    seen['at'] = time.time()
                return self.reply(200, json.dumps(kiosk_payload(collector)).encode(), 'application/json')
            if path == '/heartbeat':
                return self.reply(200, str(int(time.time() - seen['at']) if seen['at'] else -1).encode(), 'text/plain')
            if path == '/logo':
                try:
                    found = brand_logo()
                except Exception:
                    found = None
                if not found:
                    return self.reply(404, b'', 'text/plain')
                return self.reply(200, found[0], found[1], 'public, max-age=300')
            route = KIOSK_ROUTES.get(path)
            if not route:
                return self.reply(404, b'not found', 'text/plain')
            try:
                # imagens da marca em cache: sem ela o navegador do monitor voltava a pedi-las e o logótipo piscava
                cache = 'public, max-age=86400' if path.startswith('/brand/') or path == '/favicon.svg' else 'no-store'
                return self.reply(200, (KIOSK_WEB / route[0]).read_bytes(), route[1], cache)
            except OSError:
                return self.reply(404, b'not found', 'text/plain')

        def do_POST(self):
            # «Ir para a consola»: só a partir deste computador e com o cabeçalho próprio da página (um site aberto noutro lado não o consegue enviar)
            if (self.headers.get('Host') or '').lower() not in hosts or self.path.split('?', 1)[0] != '/console' or not self.headers.get('X-XDC-Console'):
                return self.reply(403, b'forbidden', 'text/plain')
            origin = self.headers.get('Origin')
            if origin and origin.lower().removeprefix('http://') not in hosts:
                return self.reply(403, b'forbidden', 'text/plain')
            try:
                subprocess.Popen([CONSOLE_COMMAND, 'console'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            except OSError as exc:
                return self.reply(500, str(exc).encode(), 'text/plain')
            try:
                from . import store
                store.audit('screen.console', 'consola local aberta a partir do ecrã do monitor')
            except Exception:
                pass
            return self.reply(200, b'ok', 'text/plain')

        def log_message(self, *args):
            pass

    return Kiosk


def serve(every=2.0, port=KIOSK_PORT):
    """Recolhe os dados e serve a página do monitor em 127.0.0.1 (nunca na rede)."""
    from http.server import ThreadingHTTPServer
    collector = Collector()
    collector.seed()
    collector.fast()
    collector.start()
    server = ThreadingHTTPServer(('127.0.0.1', port), make_handler(collector, port))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        while True:
            time.sleep(every)
            try:
                collector.fast()
            except Exception as exc:
                print(f'xdc-screen: fast: {exc}', file=sys.stderr)
    except KeyboardInterrupt:
        server.shutdown()
        return 0


def publish(data, history, path=SNAPSHOT):
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix('.partial')
    partial.write_text(json.dumps({'data': data, 'history': history}), encoding='utf-8')
    if os.name != 'nt':
        partial.chmod(0o644)
    partial.replace(path)


def load(path=SNAPSHOT):
    try:
        saved = json.loads(path.read_text(encoding='utf-8'))
        return saved['data'], saved['history']
    except (OSError, ValueError, KeyError):
        return {'lang': os.environ.get('XDC_LANG') or 'en'}, {k: [] for k in ('cpu', 'mem', 'rx', 'tx')}


# ---------------------------------------------------------------- terminal
ASCII = str.maketrans({'█': '#', '▄': '=', '░': '.', '─': '-', '·': '|'})


def paint(lines, stream=sys.stdout):
    text = '\033[H' + '\n'.join(line + '\033[K' for line in lines) + '\033[J'
    if 'utf' not in (stream.encoding or '').lower():
        text = text.translate(ASCII).encode('ascii', 'replace').decode()
    stream.write(text)
    stream.flush()


BIG_FONTS = ('Uni2-TerminusBold32x16', 'Lat15-TerminusBold32x16', 'Uni3-TerminusBold32x16', 'ter-v32b', 'ter-132b', 'latarcyrheb-sun32', 'sun12x22')


def monitor_width(root=Path('/sys/class/drm')):
    """Largura em píxeis do primeiro monitor ligado, ou 0 se não houver nenhum."""
    for status in sorted(root.glob('card*-*/status')):
        try:
            if status.read_text().strip() == 'connected':
                return int((status.parent / 'modes').read_text().split('x', 1)[0])
        except (OSError, ValueError):
            continue
    return 0


def drm_monitors(root=Path('/sys/class/drm')):
    """Monitores vistos pelo núcleo: ligação, estado e modos (o primeiro é o preferido do próprio monitor, lido do EDID)."""
    found = []
    for status in sorted(root.glob('card*-*/status')):
        try:
            connected = status.read_text().strip() == 'connected'
            modes = (status.parent / 'modes').read_text().split() if connected else []
        except OSError:
            continue
        try:
            enabled = (status.parent / 'enabled').read_text().strip() == 'enabled'
        except OSError:
            enabled = False
        size_match = re.match(r'(\d+)x(\d+)', modes[0]) if modes else None
        width, height = (int(size_match[1]), int(size_match[2])) if size_match else (0, 0)
        found.append({'connector': status.parent.name.split('-', 1)[1], 'connected': connected, 'enabled': enabled, 'preferred': modes[0] if modes else '', 'width': width, 'height': height, 'modes': modes[:8]})
    return found


def fit_report(monitors=None):
    """Texto para `xdc-screen fit`: o que o servidor vê e o que vai usar."""
    monitors = drm_monitors() if monitors is None else monitors
    live = [m for m in monitors if m['connected']]
    if not live:
        return 'No monitor connected.'
    lines = []
    for m in live:
        lines.append(f'{m["connector"]}: {m["preferred"] or "?"} (monitor preferred mode){"" if m["enabled"] else " - not enabled yet"}; also {", ".join(m["modes"][1:4]) or "no other modes"}')
    return '\n'.join(lines)


PANEL_SCRIPT = Path(__file__).resolve().parent.parent / 'scripts' / 'xdc-screen'
INSTALLED_SCRIPT = Path('/usr/local/bin/xdc-screen')
SCREEN_UNIT = Path('/etc/systemd/system/xdc-screen.service')
SCREEN_MODE = Path('/etc/xdc-panel/screen.mode')


def screen_status():
    """O que está instalado para o monitor: o modo (gráfico, texto ou nada), se o script é o desta versão e se há Chromium e cage.
    Uma atualização do painel só muda /opt/xdc-panel; o script em /usr/local/bin, os serviços e os pacotes são do sistema e
    ficavam na versão antiga (o monitor continuava na consola de texto). É isto que a reparação corrige."""
    mode = 'none'
    try:
        if SCREEN_UNIT.exists():
            mode = 'kiosk' if 'kiosk-run' in SCREEN_UNIT.read_text(encoding='utf-8', errors='replace') else 'text'
    except OSError:
        mode = 'text'
    try:
        current = INSTALLED_SCRIPT.read_bytes() == PANEL_SCRIPT.read_bytes()
    except OSError:
        current = False
    try:
        forced_text = SCREEN_MODE.read_text().strip() == 'text'
    except OSError:
        forced_text = False
    browser = next((b for b in ('chromium', 'chromium-browser', 'google-chrome-stable', 'google-chrome', 'firefox') if shutil.which(b)), None)
    return {'mode': mode, 'script_current': current, 'cage': bool(shutil.which('cage')), 'browser': browser, 'forced_text': forced_text, 'service': service_state(),
            'monitors': [{'connector': m['connector'], 'mode': m['preferred']} for m in drm_monitors() if m['connected']]}


def service_state():
    """Se o serviço do ecrã está estável: quantas vezes reiniciou e há quanto tempo está ligado (um ecrã que reinicia sem parar pisca ao monitor)."""
    if os.name == 'nt' or not shutil.which('systemctl'):
        return {'active': False, 'restarts': 0, 'uptime': None, 'unstable': False}
    try:
        out = subprocess.run(['systemctl', 'show', 'xdc-screen.service', '-p', 'ActiveState', '-p', 'NRestarts', '-p', 'ActiveEnterTimestampMonotonic'],
                             capture_output=True, text=True, timeout=5).stdout
        info = dict(line.split('=', 1) for line in out.splitlines() if '=' in line)
        restarts = int(info.get('NRestarts') or 0)
        entered = int(info.get('ActiveEnterTimestampMonotonic') or 0) / 1e6
        uptime = max(0, float(Path('/proc/uptime').read_text().split()[0]) - entered) if entered else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return {'active': False, 'restarts': 0, 'uptime': None, 'unstable': False}
    # vários reinícios seguidos e o último há menos de 10 minutos: o monitor está a piscar
    return {'active': info.get('ActiveState') == 'active', 'restarts': restarts, 'uptime': None if uptime is None else int(uptime),
            'unstable': restarts >= 3 and uptime is not None and uptime < 600}


def needs_repair(status):
    """O ecrã foi ativado (há serviço) mas está desatualizado ou ainda na consola de texto sem o utilizador a ter pedido texto."""
    return status['mode'] != 'none' and not status['forced_text'] and (not status['script_current'] or status['mode'] != 'kiosk')


def repair(log=print, wait=True):
    """Instala o script desta versão e volta a ativar o ecrã gráfico (instala o Chromium e o cage se faltarem).
    Corre num serviço transitório do systemd: se o painel reiniciar a meio, a instalação de pacotes não é cortada."""
    if os.name == 'nt' or not shutil.which('systemd-run'):
        raise RuntimeError('Só num servidor Linux com systemd.')
    if not PANEL_SCRIPT.is_file():
        raise RuntimeError(f'Não encontro {PANEL_SCRIPT}.')
    partial = INSTALLED_SCRIPT.with_suffix('.new')
    try:
        shutil.copyfile(PANEL_SCRIPT, partial)
        partial.chmod(0o755)
        partial.replace(INSTALLED_SCRIPT)
    except OSError as exc:
        raise RuntimeError(f'Não consegui atualizar {INSTALLED_SCRIPT}: {exc}')
    log(f'Script do ecrã atualizado em {INSTALLED_SCRIPT}.')
    args = ['systemd-run', '--collect', '--quiet', '--unit', 'xdc-screen-upgrade', '--setenv=DEBIAN_FRONTEND=noninteractive', '-p', 'Nice=10', '-p', 'IOWeight=40', '-p', 'MemoryHigh=700M',*(['--wait', '--pipe'] if wait else ['--no-block']), str(INSTALLED_SCRIPT), 'enable', 'auto']
    log('A instalar o ecrã gráfico (Chromium e cage, se faltarem): pode levar alguns minutos…')
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=1800)
    except subprocess.TimeoutExpired:
        raise RuntimeError('A instalação do ecrã excedeu o tempo limite.')
    for line in (result.stdout + result.stderr).splitlines():
        if line.strip():
            log(line.strip())
    if result.returncode:
        raise RuntimeError('A instalação do ecrã falhou. Vê os detalhes acima ou corre «sudo journalctl -u xdc-screen-upgrade».')
    if not wait:
        log('Instalação iniciada em segundo plano (sudo journalctl -u xdc-screen-upgrade -f).')


def autofix(version):
    """Ao arrancar depois de uma atualização: se o ecrã ficou para trás, repara-o sozinho, uma vez por versão do painel."""
    from . import store
    if os.name == 'nt' or not hasattr(os, 'geteuid') or os.geteuid() != 0:
        return False
    status = screen_status()
    if not needs_repair(status):
        return False
    # Uma tentativa por versão do script (e não por número de versão do painel): uma atualização que mude só o ecrã também se aplica,
    # e uma instalação que falhou não se repete a cada arranque.
    import hashlib
    try:
        stamp = hashlib.sha256(PANEL_SCRIPT.read_bytes()).hexdigest()[:16]
    except OSError:
        stamp = version
    done = store.setting('screen:autofix') or {}
    if done.get('stamp') == stamp:
        return False
    store.set_setting('screen:autofix', {'stamp': stamp, 'version': version, 'at': time.time()})
    store.audit('screen.autofix', f"modo {status['mode']}, script {'atual' if status['script_current'] else 'antigo'}")
    repair(lambda m: print(f'xdc-screen: {m}', file=sys.stderr), wait=False)
    return True


class Console:
    """Na consola do Linux escolhe uma letra grande em ecrãs grandes; volta a escolher quando o monitor muda."""

    def __init__(self):
        self.width = None

    def adjust(self):
        if os.environ.get('TERM') != 'linux' or not shutil.which('setfont'):
            return False
        width = monitor_width()
        if width == self.width:
            return False
        self.width = width
        if width >= 1900:
            for font in BIG_FONTS:
                if subprocess.run(['setfont', font], capture_output=True).returncode == 0:
                    break
        elif width:
            subprocess.run(['setfont'], capture_output=True)
        sys.stdout.write('\033[2J')
        return True


def prepare_terminal():
    """Esconde o cursor, impede o ecrã de apagar e ignora o que se escrever no teclado."""
    sys.stdout.write('\033[?25l\033[9;0]\033[14;0]\033[2J')
    try:
        import termios
        attrs = termios.tcgetattr(sys.stdin)
        attrs[3] &= ~(termios.ECHO | termios.ICANON)
        termios.tcsetattr(sys.stdin, termios.TCSANOW, attrs)
    except Exception:
        pass


def main(argv=None):
    parser = argparse.ArgumentParser(prog='xdc-screen', description='XDC Control status screen')
    parser.add_argument('--publish', action='store_true')
    parser.add_argument('--view', action='store_true')
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--serve', action='store_true', help='serve the graphical status page on 127.0.0.1 for the kiosk browser')
    parser.add_argument('--fit', action='store_true', help='print what the connected monitor reports (used by `xdc-screen fit`)')
    parser.add_argument('--every', type=float, default=3.0)
    args = parser.parse_args(argv)
    if args.fit:
        print(fit_report())
        return 0
    if args.serve:
        return serve()
    collector = None
    if not args.view:
        collector = Collector()
        collector.seed()
        collector.fast()
        if args.once:
            collector.slow()
        else:
            def loop():
                while True:
                    collector.slow()
                    time.sleep(45)
            threading.Thread(target=loop, daemon=True).start()
    console = None
    if not (args.publish or args.once):
        prepare_terminal()
        console = Console()
    try:
        while True:
            if console:
                console.adjust()
            data, history = collector.view() if collector else load()
            if args.publish:
                publish(data, history)
            else:
                terminal = shutil.get_terminal_size((80, 25))
                lines = render(data, history, terminal.columns, terminal.lines)
                if args.once:
                    text = '\n'.join(lines)
                    if 'utf' not in (sys.stdout.encoding or '').lower():
                        text = text.translate(ASCII).encode('ascii', 'replace').decode()
                    print(text)
                    return 0
                paint(lines)
            if args.once:
                return 0
            time.sleep(args.every)
            if collector:
                collector.fast()
    except KeyboardInterrupt:
        return 0
    finally:
        if not (args.publish or args.once):
            sys.stdout.write('\033[?25h' + RESET + '\n')


if __name__ == '__main__':
    sys.exit(main())
