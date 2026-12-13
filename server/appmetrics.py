# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:d3cb895c4abdbf48 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Métricas de cada projeto ao longo do tempo: CPU, memória, processos, pedidos por minuto, erros 5xx e tempo de resposta.

Uma passagem por minuto para todos os projetos, barata:
- processos (Node, Python, componentes de uma aplicação): os ficheiros do cgroup de cada unidade systemd (`cpu.stat`,
  `memory.current`, `pids.current`), sem lançar comandos; sem acesso ao cgroup, um único `systemctl show` com todas as unidades;
- projetos Docker: um `docker ps` e um `docker stats --no-stream` para todos os contentores, agrupados pelo projeto compose;
- pedidos: só as linhas novas dos registos de acesso do Nginx de cada projeto (posição guardada por ficheiro, rotação detetada
  pelo inode, como o `screen.LiveTraffic`). O tempo de resposta vem do `$request_time` que o formato `xdc_combined` passou a gravar
  no fim de cada linha; as linhas antigas, sem ele, continuam a contar pedidos e erros.

Guardado em SQLite com redução de resolução: pontos de 1 minuto durante 48 h, de 15 minutos durante 30 dias e de 1 hora durante
um ano (no máximo ~15 mil linhas por projeto, apagadas com o projeto)."""
import asyncio
import logging
import math
import os
import re
import shutil
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException

from . import store, system

router = APIRouter(prefix='/api')
CGROUP = Path(os.environ.get('XDC_CGROUP', '/sys/fs/cgroup'))
STEP = 60
RESOLUTIONS = (60, 900, 3600)
KEEP = {60: 48 * 3600, 900: 30 * 86400, 3600: 366 * 86400}
# período → (duração, resolução guardada que se lê, largura de cada ponto do gráfico)
RANGES = {'1h': (3600, 60, 60), '24h': (86400, 60, 300), '7d': (7 * 86400, 900, 3600), '30d': (30 * 86400, 900, 10800), '1y': (365 * 86400, 3600, 86400)}
READ_LIMIT = 8_000_000          # por ficheiro e por minuto: um pico de tráfego nunca prende a recolha
SAMPLE_LIMIT = 20_000           # tempos de resposta guardados por minuto para o p95
# combined + "$host" "$http_cf_ipcountry" + $request_time "$upstream_response_time" (os dois grupos finais são opcionais)
LINE = re.compile(r'^\S+ \S+ \S+ \[[^\]]+\] "([^"]*)" (\d{3}) \S+ "[^"]*" "[^"]*"(?: "[^"]*" "[^"]*"(?: (\d+(?:\.\d+)?|-) "[^"]*")?)?')
# ligações que ficam abertas de propósito (long polling, WebSocket, eventos) contam como pedidos, mas não no tempo de resposta
HELD_OPEN = re.compile(r'[?&](?:wait|longpoll|long_poll|stream)=|/(?:events|sse|ws)(?:\?|\s)|/socket\.io/', re.I)
# formato que as versões anteriores escreviam: atualiza-se sozinho para o que acrescenta o tempo de resposta
OLD_LOG_FORMAT_TEXT = ('# Managed by XDC Control: registo de acesso com o domínio e o país (CF-IPCountry) para as Análises de cada site.\n'
                       "log_format xdc_combined '$remote_addr - $remote_user [$time_local] \"$request\" $status $body_bytes_sent "
                       "\"$http_referer\" \"$http_user_agent\" \"$host\" \"$http_cf_ipcountry\"';\n")
COLUMNS = ('cpu', 'mem', 'tasks', 'req', 'err', 'rt', 'p95')
_schema = set()
_lock = threading.Lock()


# ---------------------------------------------------------------- base de dados
def ensure_schema():
    key = str(store.DATA)
    if key in _schema:
        return
    with store.connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS app_metrics(site TEXT NOT NULL, res INTEGER NOT NULL, t INTEGER NOT NULL,
            cpu REAL, mem REAL, tasks REAL, req REAL, err REAL, rt REAL, p95 REAL, PRIMARY KEY(site, res, t)) WITHOUT ROWID;
        CREATE INDEX IF NOT EXISTS app_metrics_res_t ON app_metrics(res, t);
        ''')
    _schema.add(key)


def write_points(points, t):
    """`points`: {site: {cpu, mem, tasks, req, err, rt, p95}} de um minuto (t em segundos, alinhado ao minuto)."""
    ensure_schema()
    rows = [(site, STEP, int(t), *[p.get(c) for c in COLUMNS]) for site, p in points.items() if any(p.get(c) is not None for c in COLUMNS)]
    if rows:
        with store.connect() as db:
            db.executemany('INSERT OR REPLACE INTO app_metrics(site,res,t,cpu,mem,tasks,req,err,rt,p95) VALUES (?,?,?,?,?,?,?,?,?,?)', rows)
    return len(rows)


def downsample(now=None):
    """Junta os pontos de 1 minuto em pontos de 15 minutos e de 1 hora (só os intervalos já completos; recupera os que faltam
    depois de o painel ter estado parado) e apaga o que passou do prazo de cada resolução."""
    ensure_schema()
    now = time.time() if now is None else now
    with store.connect() as db:
        for res in RESOLUTIONS[1:]:
            current = int(now // res * res)
            last = db.execute('SELECT MAX(t) FROM app_metrics WHERE res=?', (res,)).fetchone()[0]
            if last is None:
                first = db.execute('SELECT MIN(t) FROM app_metrics WHERE res=?', (STEP,)).fetchone()[0]
                start = int(first // res * res) if first is not None else current
            else:
                start = int(last) + res
            start = max(start, current - KEEP[STEP] - res)
            if start >= current:
                continue
            db.execute(f'''INSERT OR REPLACE INTO app_metrics(site,res,t,cpu,mem,tasks,req,err,rt,p95)
                SELECT site, {res}, (t / {res}) * {res}, AVG(cpu), AVG(mem), AVG(tasks), AVG(req), AVG(err),
                       SUM(rt * req) / NULLIF(SUM(CASE WHEN rt IS NOT NULL THEN req END), 0), MAX(p95)
                FROM app_metrics WHERE res={STEP} AND t>=? AND t<? GROUP BY site, t / {res}''', (start, current))
        for res, keep in KEEP.items():
            db.execute('DELETE FROM app_metrics WHERE res=? AND t<?', (res, now - keep))


def forget(site_id):
    """O projeto foi eliminado: as métricas dele também."""
    ensure_schema()
    store.execute('DELETE FROM app_metrics WHERE site=?', (site_id,))
    with _lock:
        COLLECTOR.drop(site_id)


def prune_orphans():
    ensure_schema()
    known = {s['id'] for s in store.sites()}
    for row in store.query('SELECT DISTINCT site FROM app_metrics'):
        if row['site'] not in known:
            store.execute('DELETE FROM app_metrics WHERE site=?', (row['site'],))


# ---------------------------------------------------------------- leitura dos registos do Nginx
def parse_request(line):
    """(caminho pedido sem query, código, tempo de resposta em segundos ou None) de uma linha do registo de acesso, ou None."""
    m = LINE.match(line)
    if not m:
        return None
    status, rt = int(m[2]), m[3]
    if status == 101 or HELD_OPEN.search(m[1]):
        rt = None
    parts = m[1].split(' ')
    path = parts[1].split('?', 1)[0] if len(parts) > 1 else ''
    return path, status, (float(rt) if rt and rt != '-' else None)


def parse_line(line):
    """(código, tempo de resposta em segundos ou None) de uma linha do registo de acesso, ou None se não for uma linha de acesso."""
    parsed = parse_request(line)
    return parsed[1:] if parsed else None


def route_table(sites):
    """{site: [(prefixo, projeto que o serve)]} dos «Caminhos», do prefixo mais comprido para o mais curto (como o Nginx escolhe)."""
    known = {s['id'] for s in sites}
    table = {}
    for site in sites:
        routes = [(r['path'], r['site']) for r in site.get('routes') or [] if r.get('site') in known and r.get('path')]
        if routes:
            table[site['id']] = sorted(routes, key=lambda r: len(r[0]), reverse=True)
    return table


def served_by(routes, path):
    """O projeto que respondeu a `path` segundo os caminhos do site (None = o próprio site)."""
    for prefix, target in routes or ():
        if path == prefix or path.startswith(prefix + '/'):
            return target
    return None


def percentile(values, q):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, min(len(ordered) - 1, math.ceil(q * len(ordered)) - 1))]


class LogTail:
    """Só as linhas novas de cada registo desde a última leitura. Na primeira vez começa no fim (não relê o histórico);
    se o logrotate rodou o ficheiro, acaba primeiro o que faltava ler do `.1`."""

    def __init__(self):
        self.pos = {}          # caminho → (inode, posição)

    @staticmethod
    def _read(path, start, size):
        skipped = size - start > READ_LIMIT
        if skipped:
            start = size - READ_LIMIT
        try:
            with open(path, 'rb') as f:
                f.seek(start)
                data = f.read(size - start)
        except OSError:
            return b'', start
        begin = data.find(b'\n') + 1 if skipped and start else 0
        end = data.rfind(b'\n') + 1
        return data[begin:end], start + max(begin, end)

    def lines(self, path):
        path = Path(path)
        try:
            info = path.stat()
        except OSError:
            self.pos.pop(str(path), None)
            return []
        key, inode, size = str(path), (info.st_dev, info.st_ino), info.st_size
        known = self.pos.get(key)
        if known is None:
            self.pos[key] = (inode, size)
            return []
        chunks = []
        if known[0] != inode:
            rotated = Path(f'{path}.1')
            try:
                old = rotated.stat()
                if (old.st_dev, old.st_ino) == known[0] and old.st_size > known[1]:
                    chunks.append(self._read(rotated, known[1], old.st_size)[0])
            except OSError:
                pass
            start = 0
        else:
            start = known[1] if known[1] <= size else 0          # truncado: recomeça
        data, position = self._read(path, start, size)
        chunks.append(data)
        self.pos[key] = (inode, position)
        return [raw.decode(errors='replace') for chunk in chunks for raw in chunk.splitlines()]

    def forget(self, paths):
        for p in paths:
            self.pos.pop(str(p), None)


# ---------------------------------------------------------------- processos
def _cgroup_unit(unit):
    """(CPU em µs, memória em bytes, tarefas) de uma unidade, lidos do cgroup v2; None quando não há cgroup (parada, v1, sem acesso)."""
    base = CGROUP / 'system.slice' / f'{unit}.service'
    try:
        stat = (base / 'cpu.stat').read_text()
    except OSError:
        return None
    usage = next((int(line.split()[1]) for line in stat.splitlines() if line.startswith('usage_usec ')), None)

    def number(name):
        try:
            value = (base / name).read_text().strip()
            return int(value) if value.isdigit() else None
        except OSError:
            return None
    return usage, number('memory.current'), number('pids.current')


def _systemctl_units(units):
    """O mesmo que `_cgroup_unit`, para várias unidades num só `systemctl show` (quando o cgroup não se consegue ler)."""
    if not units or not system.LINUX or not shutil.which('systemctl'):
        return {}
    raw = system.run(['systemctl', 'show', *[f'{u}.service' for u in units], '-p', 'Id', '-p', 'CPUUsageNSec', '-p', 'MemoryCurrent', '-p', 'TasksCurrent', '-p', 'ActiveState'],
                     check=False, timeout=20)
    out = {}
    for block in raw.split('\n\n'):
        values = dict(line.split('=', 1) for line in block.splitlines() if '=' in line)
        unit = values.get('Id', '').removesuffix('.service')
        if not unit or values.get('ActiveState') not in ('active', 'reloading', 'activating'):
            continue
        num = lambda k: int(values[k]) if values.get(k, '').isdigit() and int(values[k]) < 2 ** 63 else None
        cpu = num('CPUUsageNSec')
        out[unit] = (cpu // 1000 if cpu is not None else None, num('MemoryCurrent'), num('TasksCurrent'))
    return out


SIZE = re.compile(r'([\d.]+)\s*([kKMGT]?i?B)')
FACTOR = {'B': 1, 'kB': 1e3, 'KB': 1e3, 'KiB': 1024, 'MB': 1e6, 'MiB': 1024 ** 2, 'GB': 1e9, 'GiB': 1024 ** 3, 'TB': 1e12, 'TiB': 1024 ** 4}


def _bytes(text):
    m = SIZE.match((text or '').strip())
    return int(float(m[1]) * FACTOR.get(m[2], 1)) if m else None


def docker_usage():
    """{projeto compose: {cpu %, memória, processos}} de todos os contentores a correr, em dois comandos."""
    if not system.LINUX or not shutil.which('docker'):
        return {}
    listing = system.run(['docker', 'ps', '--filter', 'label=com.docker.compose.project', '--format', '{{.ID}}\t{{.Label "com.docker.compose.project"}}'], check=False, timeout=20)
    owners = dict(line.split('\t', 1) for line in listing.splitlines() if line.count('\t') == 1)
    if not owners:
        return {}
    stats = system.run(['docker', 'stats', '--no-stream', '--format', '{{.ID}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.PIDs}}', *owners], check=False, timeout=40)
    out = {}
    for line in stats.splitlines():
        parts = line.split('\t')
        if len(parts) != 4 or parts[0] not in owners:
            continue
        project = out.setdefault(owners[parts[0]].strip(), {'cpu': 0.0, 'mem': 0, 'tasks': 0})
        try:
            project['cpu'] += float(parts[1].strip().rstrip('%') or 0)
        except ValueError:
            pass
        project['mem'] += _bytes(parts[2].split('/')[0]) or 0
        project['tasks'] += int(parts[3]) if parts[3].strip().isdigit() else 0
    return out


# ---------------------------------------------------------------- recolha
class Collector:
    def __init__(self):
        self.tail = LogTail()
        self.cpu = {}            # unidade → (µs, instante)
        self.last = None         # instante da última recolha
        self.logs = {}           # site → caminhos dos registos lidos

    def drop(self, site_id):
        self.tail.forget(self.logs.pop(site_id, []))

    def units(self, sites):
        from . import deploy, devaccess
        found = {}
        for site in sites:
            try:
                # «Em desenvolvimento» com acesso de desenvolvimento: os processos continuam a correr e contam
                found[site['id']] = [] if site.get('offline') and not devaccess.wanted(site) else deploy.units(site)
            except Exception:
                found[site['id']] = []
        return found

    def sample(self, sites, now=None):
        now = time.time() if now is None else now
        elapsed = now - self.last if self.last is not None else None
        self.last = now
        from . import features
        points = {}
        owned = self.units(sites)
        wanted = [u for units in owned.values() for u in units]
        readings = {u: _cgroup_unit(u) for u in wanted}
        missing = [u for u, r in readings.items() if r is None]
        if missing:
            readings.update(_systemctl_units(missing))
        from . import devaccess
        docker = docker_usage() if any(s.get('runtime') == 'docker' and (not s.get('offline') or devaccess.wanted(s)) for s in sites) else {}
        # pedidos lidos dos registos de cada site; um caminho servido por outro projeto (Caminhos, p.ex. /api/tim → a API só
        # interna) conta para esse projeto, que não tem registo próprio
        traffic, logged, routes = {}, set(), route_table(sites)
        for site in sites:
            try:
                paths = features.access_logs(site['id'])
            except Exception:
                paths = []
            self.logs[site['id']] = paths
            if not any(Path(x).exists() for x in paths):
                continue
            logged.add(site['id'])
            logged.update(target for _, target in routes.get(site['id'], ()))
            for path in paths:
                for line in self.tail.lines(path):
                    parsed = parse_request(line)
                    if not parsed:
                        continue
                    owner = served_by(routes.get(site['id']), parsed[0]) or site['id']
                    codes, times = traffic.setdefault(owner, ([0, 0], []))
                    codes[0] += 1
                    codes[1] += parsed[1] >= 500
                    if parsed[2] is not None and len(times) < SAMPLE_LIMIT:
                        times.append(parsed[2])
        for site in sites:
            p = dict.fromkeys(COLUMNS)
            units = owned.get(site['id'], [])
            if units:
                cpu_total, cpu_known, mem, tasks = 0.0, False, 0, 0
                for unit in units:
                    usage, memory, pids = readings.get(unit) or (None, None, None)
                    mem += memory or 0
                    tasks += pids or 0
                    before = self.cpu.get(unit)
                    if usage is not None:
                        self.cpu[unit] = (usage, now)
                        if before and now > before[1]:
                            delta = usage - before[0] if usage >= before[0] else usage      # reiniciado: o contador recomeçou
                            cpu_total += delta / ((now - before[1]) * 1e6) * 100
                            cpu_known = True
                    else:
                        self.cpu.pop(unit, None)
                if any(readings.get(u) for u in units):
                    p.update(mem=mem, tasks=tasks, cpu=round(cpu_total, 2) if cpu_known else None)
            elif site.get('runtime') == 'docker' and f"xdc-{site['id']}" in docker:
                d = docker[f"xdc-{site['id']}"]
                p.update(cpu=round(d['cpu'], 2), mem=d['mem'], tasks=d['tasks'])
            if elapsed and site['id'] in logged:
                codes, times = traffic.get(site['id'], ([0, 0], []))
                scale = 60 / max(1.0, elapsed)
                p.update(req=round(codes[0] * scale, 2), err=round(codes[1] * scale, 2))
                if times:
                    p.update(rt=round(sum(times) / len(times) * 1000, 1), p95=round(percentile(times, .95) * 1000, 1))
            points[site['id']] = p
        alive = {u for units in owned.values() for u in units}
        for unit in [u for u in self.cpu if u not in alive]:
            self.cpu.pop(unit, None)
        return points


COLLECTOR = Collector()
_state = {'format_checked': False, 'pruned': 0.0}


def ensure_log_format():
    """Servidores com o formato antigo passam a gravar também o tempo de resposta (validado com nginx -t; volta atrás se falhar)."""
    from . import deploy
    if not system.LINUX or not system.capabilities()['privileged'] or not deploy.LOG_FORMAT.is_file():
        return False
    try:
        current = deploy.LOG_FORMAT.read_text()
    except OSError:
        return False
    if current != OLD_LOG_FORMAT_TEXT or current == deploy.LOG_FORMAT_TEXT:
        return False
    if deploy._write_checked(deploy.LOG_FORMAT, deploy.LOG_FORMAT_TEXT, current):
        system.run(['systemctl', 'reload', 'nginx'], check=False)
        return True
    return False


def tick(now=None):
    now = time.time() if now is None else now
    if not _state['format_checked']:
        _state['format_checked'] = True
        try:
            ensure_log_format()
        except Exception:
            logging.getLogger('uvicorn.error').warning('Não consegui atualizar o formato dos registos do Nginx.', exc_info=True)
    sites = [s for s in store.sites() if s.get('id')]
    with _lock:
        points = COLLECTOR.sample(sites, now)
    write_points(points, now // STEP * STEP)
    downsample(now)
    if now - _state['pruned'] > 3600:
        _state['pruned'] = now
        prune_orphans()
    return points


async def loop():
    """Recolha por minuto dos projetos: métricas (aqui) e as execuções das tarefas agendadas (schedules.poll)."""
    from . import schedules
    await asyncio.sleep(25)
    while True:
        started = time.monotonic()
        for job in (tick, schedules.poll):
            try:
                await asyncio.to_thread(job)
            except Exception:
                logging.exception('Falha na recolha por minuto dos projetos (%s)', job.__name__)
        await asyncio.sleep(max(5.0, STEP - (time.monotonic() - started)))


# ---------------------------------------------------------------- consultas
def _query(where, args, bucket):
    return store.query(f'''SELECT site, (t / {bucket}) * {bucket} AS b, AVG(cpu) AS cpu, MAX(cpu) AS cpu_max, AVG(mem) AS mem, MAX(mem) AS mem_max,
        AVG(tasks) AS tasks, AVG(req) AS req, AVG(err) AS err, SUM(rt * req) / NULLIF(SUM(CASE WHEN rt IS NOT NULL THEN req END), 0) AS rt,
        MAX(p95) AS p95, SUM(req * res / 60.0) AS requests, SUM(err * res / 60.0) AS errors
        FROM app_metrics WHERE {where} GROUP BY site, b ORDER BY b''', args)


def _window(rng, now):
    span, res, bucket = RANGES[rng]
    start = int((now - span) // bucket * bucket) + bucket
    if res == STEP:
        return start, bucket, 'res=? AND t>=?', (STEP, start)
    last = store.query('SELECT MAX(t) AS t FROM app_metrics WHERE res=?', (res,))[0]['t']
    recent = int(last) + res if last is not None else start      # o intervalo ainda por juntar vem dos pontos de 1 minuto
    return start, bucket, '((res=? AND t>=?) OR (res=? AND t>=?))', (res, start, STEP, max(start, recent))


def _round(v, d=2):
    return None if v is None else round(v, d)


def series(site_id, rng='24h', now=None):
    ensure_schema()
    now = time.time() if now is None else now
    start, bucket, where, args = _window(rng, now)
    rows = {r['b']: r for r in _query(f'site=? AND {where}', (site_id, *args), bucket)}
    grid = list(range(start, int(now // bucket * bucket) + 1, bucket))
    pick = lambda k, d=2: [_round(rows[t][k], d) if t in rows else None for t in grid]
    have = [r for r in rows.values()]
    total = lambda k: sum(r[k] or 0 for r in have)
    cpu = [r['cpu'] for r in have if r['cpu'] is not None]
    mem = [r['mem'] for r in have if r['mem'] is not None]
    rts = [(r['rt'], r['req']) for r in have if r['rt'] is not None and r['req']]
    latest = store.query('SELECT t, cpu, mem, tasks, req, err, rt, p95 FROM app_metrics WHERE site=? AND res=? ORDER BY t DESC LIMIT 1', (site_id, STEP))
    summary = {
        'cpu_avg': _round(sum(cpu) / len(cpu)) if cpu else None, 'cpu_max': _round(max((r['cpu_max'] for r in have if r['cpu_max'] is not None), default=None)),
        'mem_avg': _round(sum(mem) / len(mem), 0) if mem else None, 'mem_max': _round(max((r['mem_max'] for r in have if r['mem_max'] is not None), default=None), 0),
        'requests': round(total('requests')), 'errors': round(total('errors')),
        'rt_avg': _round(sum(a * n for a, n in rts) / sum(n for _, n in rts), 1) if rts else None,
        'p95_max': _round(max((r['p95'] for r in have if r['p95'] is not None), default=None), 1),
    }
    summary['error_rate'] = round(summary['errors'] / summary['requests'] * 100, 2) if summary['requests'] else None
    return {'range': rng, 'start': start, 'end': now, 'step': bucket, 'times': grid,
            'cpu': pick('cpu'), 'cpu_max': pick('cpu_max'), 'mem': pick('mem', 0), 'tasks': pick('tasks', 1), 'req': pick('req'), 'err': pick('err'),
            'rt': pick('rt', 1), 'p95': pick('p95', 1), 'summary': summary, 'latest': latest[0] if latest else None,
            'has': {k: any(r[k] is not None for r in have) for k in ('cpu', 'mem', 'req', 'rt')}}


def overview(rng='1h', now=None, points=24):
    """Todos os projetos lado a lado (quem gasta mais), com uma linha pequena de CPU e de pedidos de cada um."""
    ensure_schema()
    now = time.time() if now is None else now
    start, bucket, where, args = _window(rng, now)
    span = RANGES[rng][0]
    coarse = max(bucket, int(math.ceil(span / points / bucket)) * bucket)
    rows = _query(where, args, coarse)
    sites = {s['id']: s for s in store.sites()}
    out = {}
    grid = list(range(int(start // coarse * coarse), int(now // coarse * coarse) + 1, coarse))
    for r in rows:
        if r['site'] not in sites:
            continue
        item = out.setdefault(r['site'], {'id': r['site'], 'name': sites[r['site']].get('name') or r['site'], 'runtime': sites[r['site']].get('runtime'),
                                          '_rows': {}, 'requests': 0.0, 'errors': 0.0})
        item['_rows'][r['b']] = r
        item['requests'] += r['requests'] or 0
        item['errors'] += r['errors'] or 0
    result = []
    for item in out.values():
        rs = list(item.pop('_rows').items())
        vals = lambda k: [r[k] for _, r in rs if r[k] is not None]
        cpu, mem = vals('cpu'), vals('mem')
        rts = [(r['rt'], r['req']) for _, r in rs if r['rt'] is not None and r['req']]
        by_time = dict(rs)
        result.append({**item, 'requests': round(item['requests']), 'errors': round(item['errors']),
                       'cpu': _round(sum(cpu) / len(cpu)) if cpu else None, 'cpu_max': _round(max(vals('cpu_max'), default=None)),
                       'mem': _round(mem[-1], 0) if mem else None, 'mem_max': _round(max(vals('mem_max'), default=None), 0),
                       'req_min': _round(item['requests'] / (span / 60), 2),
                       'rt': _round(sum(a * n for a, n in rts) / sum(n for _, n in rts), 1) if rts else None,
                       'spark_cpu': [_round(by_time[t]['cpu']) if t in by_time else None for t in grid],
                       'spark_req': [_round(by_time[t]['req']) if t in by_time else None for t in grid]})
    result.sort(key=lambda x: (-(x['cpu'] or 0), -(x['mem'] or 0), -x['requests']))
    return {'range': rng, 'start': start, 'end': now, 'times': grid, 'sites': result,
            'collecting': system.LINUX, 'interval': STEP}


@router.get('/sites/{site_id}/metrics')
def site_metrics(site_id: str, range: str = '24h'):
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    if range not in RANGES:
        raise HTTPException(400, 'Período inválido: usa 1h, 24h, 7d, 30d ou 1y.')
    from . import deploy
    data = series(site_id, range)
    try:
        format_ready = deploy.LOG_FORMAT.is_file() and '$request_time' in deploy.LOG_FORMAT.read_text()
    except OSError:
        format_ready = False
    process = 'docker' if site.get('runtime') == 'docker' else 'systemd' if deploy.units(site) else None
    return {**data, 'site': site_id, 'process': process, 'collecting': system.LINUX, 'interval': STEP, 'response_time_logged': format_ready,
            'retention': {'1m': '48 h', '15m': '30 dias', '1h': '1 ano'}}


@router.get('/metrics/apps')
def apps_overview(range: str = '1h'):
    if range not in RANGES:
        raise HTTPException(400, 'Período inválido: usa 1h, 24h, 7d, 30d ou 1y.')
    from . import features
    return features.cached(f'appmetrics:overview:{range}', 30, lambda: overview(range))
