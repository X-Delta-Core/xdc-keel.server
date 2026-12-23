# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:52d171cd40ed800c - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""0.9.1 · Visitas de todos os sites do servidor, guardadas para sempre (Monitorização → Visitas).

Os registos do Nginx rodam (o logrotate apaga-os ao fim de umas semanas), por isso o painel lê-os aos bocados, de 5 em 5 minutos,
desde onde ficou da última vez, e guarda só contagens numa base própria (`data/visits.sqlite`):

- por hora e por site: pedidos, páginas vistas, bytes, erros 5xx, 404 e pedidos de robôs (guardado para sempre, é pequeno);
- visitantes únicos por dia e por hora (um visitante é a rede /24 + o navegador, cifrado com um sal deste painel; nada reversível)
  e a primeira vez que cada visitante apareceu, para contar visitantes novos;
- os tops de cada dia: países, páginas, IPs, origem (referrer), navegador, sistema, dispositivo e domínio. Os IPs só ficam
  30 dias e só os administradores os veem completos.

Na primeira leitura de um ficheiro conta-se também o que ainda resta nos registos rodados (até 30 ficheiros), para o «Todo o
tempo» começar com o histórico que o servidor ainda tem. Nada é estimado: o que não está nos registos aparece como sem dados.

Contadores das aplicações: o utilizador escolhe uma tabela e a coluna de data (ex.: `users.created_at` do XDC Main) e a página
mostra quantas linhas novas houve no período («Contas novas»). Só leitura, nomes validados, sem SQL livre."""
import collections
import gzip
import hashlib
import ipaddress
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import accounts, store, system
from .siteanalytics import COUNTRY, LINE, _stamp, is_error, is_page, is_person

router = APIRouter(prefix='/api')

RANGES = {'24h': 86400, '7d': 7 * 86400, '30d': 30 * 86400, '90d': 90 * 86400, 'all': None}
DIMS = ('country', 'page', 'ip', 'ref', 'browser', 'os', 'device', 'host', 'status')
IP_DAYS = 30                 # IPs completos: só 30 dias
KEEP_DAYS = 400              # visitantes por dia e tops: pouco mais de um ano
TOP_PER_DAY = 150            # por site, dia e dimensão: o resto é cauda sem interesse
READ_LIMIT = 60_000_000      # por ficheiro e por leitura (um registo enorme lê-se em várias passagens)
BACKFILL_LIMIT = 250_000_000
INGEST_EVERY = 300
_lock = threading.Lock()
_last = {'at': 0.0}


@contextmanager
def connect():
    db = sqlite3.connect(store.DATA / 'visits.sqlite', timeout=30)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA journal_mode=WAL')
    try:
        with db:
            yield db
    finally:
        db.close()


def init():
    with connect() as db:
        db.executescript('''
        CREATE TABLE IF NOT EXISTS vs_hour(site TEXT, hour INTEGER, requests INTEGER DEFAULT 0, pageviews INTEGER DEFAULT 0,
            bytes INTEGER DEFAULT 0, errors INTEGER DEFAULT 0, notfound INTEGER DEFAULT 0, bots INTEGER DEFAULT 0, PRIMARY KEY(site, hour));
        CREATE TABLE IF NOT EXISTS vs_day_visitor(site TEXT, day INTEGER, vid TEXT, PRIMARY KEY(site, day, vid)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS vs_hour_visitor(site TEXT, hour INTEGER, vid TEXT, PRIMARY KEY(site, hour, vid)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS vs_first(site TEXT, vid TEXT, first INTEGER, PRIMARY KEY(site, vid)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS vs_dim(site TEXT, day INTEGER, dim TEXT, key TEXT, n INTEGER DEFAULT 0, PRIMARY KEY(site, day, dim, key)) WITHOUT ROWID;
        CREATE TABLE IF NOT EXISTS vs_offset(path TEXT PRIMARY KEY, inode INTEGER, pos INTEGER, site TEXT);
        CREATE INDEX IF NOT EXISTS vs_first_time ON vs_first(first);
        ''')


# ---------------------------------------------------------------- leitura dos registos
def _salt():
    salt = store.setting('visits:salt')
    if not salt:
        salt = secrets.token_hex(16)
        store.set_setting('visits:salt', salt)
    return salt


def visitor_id(ip, ua, salt):
    try:
        net = str(ipaddress.ip_network(ip + ('/24' if '.' in ip else '/48'), strict=False))
    except ValueError:
        net = ip
    return hashlib.sha256((salt + net + ua).encode()).hexdigest()[:16]


def browser_of(ua):
    for name, mark in (('Edge', 'Edg'), ('Opera', 'OPR/'), ('Samsung Internet', 'SamsungBrowser'), ('Chrome', 'Chrome/'), ('Firefox', 'Firefox/'), ('Safari', 'Safari/')):
        if mark in ua:
            return name
    return 'Outro'


def os_of(ua):
    for name, pattern in (('Android', r'Android'), ('iOS', r'iPhone|iPad|iPod'), ('Windows', r'Windows'), ('macOS', r'Mac OS X|Macintosh'), ('Linux', r'Linux|X11')):
        if re.search(pattern, ua):
            return name
    return 'Outro'


def device_of(ua):
    return 'Tablet' if re.search(r'iPad|Tablet', ua) else 'Telemóvel' if re.search(r'Mobi|Android|iPhone', ua) else 'Computador'


def _ref(ref, own):
    if not ref or ref == '-':
        return 'Direto'
    host = re.sub(r'^[a-z]+://([^/:]+).*', r'\1', ref.lower()).removeprefix('www.')
    if not host or host in own:
        return None                       # navegação dentro do próprio site não é uma origem
    return host[:120]


class Batch:
    """Contagens de uma leitura, gravadas de uma vez numa só transação."""
    def __init__(self, salt, offline=()):
        self.salt, self.offline = salt, set(offline)        # `offline`: sites desligados de propósito, onde o 503 é o esperado
        self.hours = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0])
        self.day_v, self.hour_v, self.first = set(), set(), {}
        self.dims = collections.Counter()
        self.lines = 0

    def add(self, site, line, default_host, own, now):
        m = LINE.match(line)
        if not m:
            return
        ts = _stamp(m[2])
        if ts is None or ts > now + 300:
            return
        self.lines += 1
        hour, day = int(ts // 3600) * 3600, int(ts // 86400) * 86400
        code, size, ua, ip, path = int(m[5]), m[6], m[8], m[1], m[4]
        bot = not is_person(ua)
        human = is_page(m[3], code, path, ua)
        h = self.hours[(site, hour)]
        h[0] += 1
        h[1] += human
        h[2] += int(size) if size.isdigit() else 0
        h[3] += is_error(code, ua, site in self.offline)
        h[4] += code == 404
        h[5] += bot
        self.dims[(site, day, 'status', f'{code // 100}xx')] += 1
        if m[10] is not None:
            c = m[10].upper()
            self.dims[(site, day, 'country', c if COUNTRY.fullmatch(c) and c not in ('XX', 'T1') else 'XX')] += 1
        if not bot:
            self.dims[(site, day, 'ip', ip)] += 1
        host = (m[9] or default_host or '').lower().split(':')[0]
        if host and host != '_':
            self.dims[(site, day, 'host', host)] += 1
        if not human:
            return
        vid = visitor_id(ip, ua, self.salt)
        self.day_v.add((site, day, vid))
        self.hour_v.add((site, hour, vid))
        if vid not in self.first.get(site, {}) or ts < self.first[site][vid]:
            self.first.setdefault(site, {})[vid] = int(ts)
        self.dims[(site, day, 'page', path.split('?')[0][:160])] += 1
        ref = _ref(m[7], own)
        if ref:
            self.dims[(site, day, 'ref', ref)] += 1
        self.dims[(site, day, 'browser', browser_of(ua))] += 1
        self.dims[(site, day, 'os', os_of(ua))] += 1
        self.dims[(site, day, 'device', device_of(ua))] += 1

    def save(self, db):
        db.executemany('''INSERT INTO vs_hour VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(site, hour) DO UPDATE SET requests=requests+excluded.requests,
            pageviews=pageviews+excluded.pageviews, bytes=bytes+excluded.bytes, errors=errors+excluded.errors, notfound=notfound+excluded.notfound,
            bots=bots+excluded.bots''', [(s, hr, *v) for (s, hr), v in self.hours.items()])
        db.executemany('INSERT OR IGNORE INTO vs_day_visitor VALUES (?,?,?)', list(self.day_v))
        db.executemany('INSERT OR IGNORE INTO vs_hour_visitor VALUES (?,?,?)', list(self.hour_v))
        for site, seen in self.first.items():
            rows = [(site, vid, t) for vid, t in seen.items()] + [('*', vid, t) for vid, t in seen.items()]
            db.executemany('INSERT INTO vs_first VALUES (?,?,?) ON CONFLICT(site, vid) DO UPDATE SET first=MIN(first, excluded.first)', rows)
        db.executemany('INSERT INTO vs_dim VALUES (?,?,?,?,?) ON CONFLICT(site, day, dim, key) DO UPDATE SET n=n+excluded.n',
                       [(*k, n) for k, n in self.dims.items()])


def _read_from(path, pos, limit):
    """Bytes de `path` a partir de `pos`, até à última linha completa. Devolve (texto, posição nova)."""
    with open(path, 'rb') as f:
        f.seek(pos)
        data = f.read(limit)
    cut = data.rfind(b'\n')
    if cut < 0:
        return '', pos
    return data[:cut + 1].decode(errors='replace'), pos + cut + 1


def _backfill_files(path):
    """Os registos rodados de `path`, do mais antigo para o mais recente (sem o atual)."""
    out = [p for p in (f'{path}.{n}.gz' for n in range(30, 1, -1)) if os.path.exists(p)]
    if os.path.exists(f'{path}.1'):
        out.append(f'{path}.1')
    return out


def _sources():
    from . import features
    for site in store.sites():
        own = {d for d in (str(site.get('domain') or '').lower().removeprefix('www.'),) if d}
        domain = site.get('domain') if site.get('access') not in ('ip', 'internal') else ''
        for path in features.access_logs(site['id']):
            stem = path.name[:-len('.access.log')]
            host = stem[len('xdc-sub-'):] if stem.startswith('xdc-sub-') else domain or ''
            if host:
                own.add(host.lower().removeprefix('www.'))
            yield site['id'], str(path), host, own


def ingest(now=None):
    """Lê o que é novo nos registos de todos os sites e soma às contagens. Devolve o número de linhas lidas."""
    now = now or time.time()
    if not _lock.acquire(blocking=False):
        return 0                                       # outra leitura já está a correr
    try:
        init()
        batch, salt = Batch(_salt(), [s['id'] for s in store.sites() if s.get('offline')]), None
        with connect() as db:
            offsets = {r['path']: (r['inode'], r['pos']) for r in db.execute('SELECT path, inode, pos FROM vs_offset')}
        updates = []
        for site_id, path, host, own in _sources():
            try:
                info = os.stat(path)
            except OSError:
                continue
            saved = offsets.get(path)
            texts = []
            if saved is None:                           # primeira vez: o histórico que o servidor ainda tem
                budget = BACKFILL_LIMIT
                for old in _backfill_files(path):
                    try:
                        opener = gzip.open if old.endswith('.gz') else open
                        with opener(old, 'rb') as f:
                            data = f.read(budget)
                    except OSError:
                        continue
                    budget -= len(data)
                    texts.append(data.decode(errors='replace'))
                    if budget <= 0:
                        break
                text, pos = _read_from(path, 0, READ_LIMIT)
            else:
                inode, pos = saved
                if inode != info.st_ino:                 # rodou: acaba o ficheiro antigo (agora .1) e começa o novo do início
                    try:
                        if os.stat(f'{path}.1').st_ino == inode:
                            texts.append(_read_from(f'{path}.1', pos, READ_LIMIT)[0])
                    except OSError:
                        pass
                    pos = 0
                if info.st_size < pos:                   # truncado (copytruncate)
                    pos = 0
                text, pos = _read_from(path, pos, READ_LIMIT)
            texts.append(text)
            for chunk in texts:
                for line in chunk.splitlines():
                    batch.add(site_id, line, host, own, now)
            updates.append((path, info.st_ino, pos, site_id))
        with connect() as db:
            batch.save(db)
            db.executemany('INSERT OR REPLACE INTO vs_offset VALUES (?,?,?,?)', updates)
            prune(db, now)
        _last['at'] = now
        return batch.lines
    finally:
        _lock.release()


def prune(db, now):
    today = int(now // 86400) * 86400
    db.execute('DELETE FROM vs_hour_visitor WHERE hour < ?', (now - 3 * 86400,))
    db.execute('DELETE FROM vs_day_visitor WHERE day < ?', (today - KEEP_DAYS * 86400,))
    db.execute('DELETE FROM vs_dim WHERE day < ?', (today - KEEP_DAYS * 86400,))
    db.execute("DELETE FROM vs_dim WHERE dim='ip' AND day < ?", (today - IP_DAYS * 86400,))
    # dias fechados: fica só o top de cada dimensão (a cauda de páginas e IPs vistos uma vez não interessa e ocupa espaço)
    _prune_tail(db, today - 86400)


def _prune_tail(db, before):
    """Apaga a cauda dos tops dos últimos dias fechados (`vs_dim` é WITHOUT ROWID: por chave)."""
    rows = db.execute('''SELECT site, day, dim, key FROM (SELECT site, day, dim, key, ROW_NUMBER() OVER (PARTITION BY site, day, dim ORDER BY n DESC) AS r
        FROM vs_dim WHERE day < ? AND day >= ?) WHERE r > ?''', (before, before - 3 * 86400, TOP_PER_DAY)).fetchall()
    db.executemany('DELETE FROM vs_dim WHERE site=? AND day=? AND dim=? AND key=?', [tuple(r) for r in rows])


def fresh():
    """Antes de responder: se a última leitura tem mais de 2 minutos, lê o que é novo (rápido: só o fim dos ficheiros)."""
    if system.LINUX and time.time() - _last['at'] > 120:
        try:
            ingest()
        except Exception:
            import logging
            logging.exception('Falha a ler as visitas')


async def loop():
    import asyncio
    await asyncio.sleep(40)
    while True:
        if system.LINUX:
            try:
                await asyncio.to_thread(ingest)
            except Exception:
                import logging
                logging.exception('Falha a ler as visitas')
        await asyncio.sleep(INGEST_EVERY)


# ---------------------------------------------------------------- consulta
def _mask(ip):
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    return str(ipaddress.ip_network(f'{ip}/{24 if address.version == 4 else 48}', strict=False))


def _bounds(rng, now, db, where, args):
    seconds = RANGES[rng]
    if seconds:
        return now - seconds, seconds
    first = db.execute(f'SELECT MIN(hour) AS t FROM vs_hour WHERE {where}', args).fetchone()['t']
    start = first if first is not None else now - 86400
    return start, max(86400, now - start)


def summary(rng='24h', site=None, now=None, full_ips=True):
    if rng not in RANGES:
        raise HTTPException(400, 'Período inválido: usa 24h, 7d, 30d, 90d ou all.')
    now = now or time.time()
    init()
    with connect() as db:
        where, args = ('site = ?', (site,)) if site else ('1=1', ())
        start, seconds = _bounds(rng, now, db, where, args)
        if seconds > 2 * 86400:
            # períodos em dias começam à meia-noite (UTC): visitantes únicos e páginas vistas contam exatamente os mesmos dias
            start = int(start // 86400) * 86400
        prev_start = start - seconds

        def totals(a, b):
            row = db.execute(f'''SELECT COALESCE(SUM(requests),0) r, COALESCE(SUM(pageviews),0) p, COALESCE(SUM(bytes),0) b, COALESCE(SUM(errors),0) e,
                COALESCE(SUM(notfound),0) nf, COALESCE(SUM(bots),0) bots FROM vs_hour WHERE {where} AND hour >= ? AND hour < ?''', (*args, int(a // 3600) * 3600, b)).fetchone()
            if b - a <= 2 * 86400 + 1:
                visitors = db.execute(f'SELECT COUNT(DISTINCT vid) FROM vs_hour_visitor WHERE {where} AND hour >= ? AND hour < ?', (*args, int(a // 3600) * 3600, b)).fetchone()[0]
            else:
                visitors = db.execute(f'SELECT COUNT(DISTINCT vid) FROM vs_day_visitor WHERE {where} AND day >= ? AND day < ?', (*args, int(a // 86400) * 86400, b)).fetchone()[0]
            new = db.execute('SELECT COUNT(*) FROM vs_first WHERE site = ? AND first >= ? AND first < ?', (site or '*', a, b)).fetchone()[0]
            return {'requests': row['r'], 'pageviews': row['p'], 'bytes': row['b'], 'errors': row['e'], 'notfound': row['nf'], 'bots': row['bots'],
                    'visitors': visitors, 'new_visitors': new}

        cur = totals(start, now)
        prev = totals(prev_start, start) if RANGES[rng] else None
        change = {k: (round((cur[k] - prev[k]) / prev[k] * 100, 1) if prev and prev[k] else None) for k in cur}

        # gráfico: por hora em 24 h, por dia até 90 dias, por semana para lá disso
        if seconds <= 2 * 86400:
            step, table, col = 3600, 'vs_hour_visitor', 'hour'
        elif seconds <= 120 * 86400:
            step, table, col = 86400, 'vs_day_visitor', 'day'
        else:
            step, table, col = 7 * 86400, 'vs_day_visitor', 'day'
        first_slot = int(start // step) * step
        slots = {}
        for r in db.execute(f'''SELECT (hour / ?) * ? AS t, SUM(requests) r, SUM(pageviews) p, SUM(bytes) b, SUM(errors) e FROM vs_hour
                WHERE {where} AND hour >= ? GROUP BY t''', (step, step, *args, first_slot)):
            slots[r['t']] = {'requests': r['r'], 'pageviews': r['p'], 'bytes': r['b'], 'errors': r['e'], 'visitors': 0}
        for r in db.execute(f'SELECT ({col} / ?) * ? AS t, COUNT(DISTINCT vid) v FROM {table} WHERE {where} AND {col} >= ? GROUP BY t',
                            (step, step, *args, first_slot)):
            slots.setdefault(r['t'], {'requests': 0, 'pageviews': 0, 'bytes': 0, 'errors': 0, 'visitors': 0})['visitors'] = r['v']
        empty = {'requests': 0, 'pageviews': 0, 'bytes': 0, 'errors': 0, 'visitors': 0}
        series = [{'t': t, **slots.get(t, empty)} for t in range(first_slot, int(now) + 1, step)][-400:]

        day0 = int(start // 86400) * 86400
        top = {}
        for dim in DIMS:
            rows = db.execute(f'SELECT key, SUM(n) n FROM vs_dim WHERE {where} AND day >= ? AND dim = ? GROUP BY key ORDER BY n DESC LIMIT ?',
                              (*args, day0, dim, 25 if dim in ('page', 'ip', 'ref', 'country') else 12)).fetchall()
            top[dim] = [[(r['key'] if full_ips or dim != 'ip' else _mask(r['key'])), r['n']] for r in rows]
        if not full_ips:          # IPs agrupados por rede depois de mascarar
            merged = collections.Counter()
            for k, n in top['ip']:
                merged[k] += n
            top['ip'] = [list(x) for x in merged.most_common(25)]

        per_site = []
        if not site:
            names = {s['id']: s.get('name') or s['id'] for s in store.sites()}
            visitors = dict(db.execute('SELECT site, COUNT(DISTINCT vid) FROM vs_day_visitor WHERE day >= ? GROUP BY site', (day0,)).fetchall())
            for r in db.execute('''SELECT site, SUM(requests) r, SUM(pageviews) p, SUM(bytes) b, SUM(errors) e FROM vs_hour WHERE hour >= ?
                    GROUP BY site ORDER BY p DESC, r DESC''', (int(start // 3600) * 3600,)):
                per_site.append({'site': r['site'], 'name': names.get(r['site'], r['site']), 'requests': r['r'], 'pageviews': r['p'], 'bytes': r['b'],
                                 'errors': r['e'], 'visitors': visitors.get(r['site'], 0), 'exists': r['site'] in names})
        since = db.execute('SELECT MIN(hour) FROM vs_hour').fetchone()[0]
    countries_known = sum(n for k, n in top['country'] if k != 'XX')
    return {'range': rng, 'site': site, 'start': start, 'end': now, 'step': step, 'totals': cur, 'previous': prev, 'change': change,
            'series': series, 'top': top, 'sites': per_site, 'since': since, 'last_read': _last['at'] or None, 'full_ips': full_ips,
            'countries_missing': cur['requests'] > 0 and not countries_known, 'available': since is not None,
            'privacy': 'Sem cookies nem scripts nos sites: tudo vem dos registos do Nginx. Um visitante é a rede /24 + o navegador (cifrado com um sal deste painel). '
                       f'Robôs, ficheiros estáticos e erros não contam como visitas. Os IPs ficam {IP_DAYS} dias.'}


@router.get('/visits/summary')
def visits_summary(request: Request, range: str = '24h', site: str = ''):
    if site and not store.site(site):
        raise HTTPException(404, 'Site não encontrado.')
    full = ((accounts.current_user(request) or {}).get('role') or 'admin') == 'admin'
    fresh()
    from . import features
    return features.cached(f'visits-summary:{range}:{site}:{int(full)}', 30, lambda: summary(range, site or None, full_ips=full))


# ---------------------------------------------------------------- contadores das aplicações
COLUMN_KINDS = ('timestamp', 'epoch', 'epoch_ms')


class CounterIn(BaseModel):
    label: str = Field(..., min_length=1, max_length=60)
    key: str = Field(..., max_length=160)               # motor: postgresql, mariadb ou postgresql@container
    db: str = Field(..., min_length=1, max_length=63)
    schema_: str = Field('public', alias='schema', max_length=63)
    table: str = Field(..., min_length=1, max_length=63)
    column: str = Field(..., min_length=1, max_length=63)
    kind: str = Field('timestamp', pattern='^(timestamp|epoch|epoch_ms)$')
    site: str = Field('', max_length=63)


def counters():
    return store.setting('visits:counters') or []


def _counter_sql(t, c, since):
    col = t.ident(c['column'])
    table = t.table_ref(c.get('schema') or 'public', c['table'])
    if c.get('kind') == 'epoch':
        cond = f'{col} >= {int(since)}' if since else '1=1'
    elif c.get('kind') == 'epoch_ms':
        cond = f'{col} >= {int(since) * 1000}' if since else '1=1'
    elif t.pg:
        cond = f"{col} >= to_timestamp({int(since)})" if since else '1=1'
    else:
        cond = f'{col} >= FROM_UNIXTIME({int(since)})' if since else '1=1'
    return f'SELECT COUNT(*) AS total, SUM(CASE WHEN {cond} THEN 1 ELSE 0 END) AS recent FROM {table}'


def count(c, since):
    from . import dbexplorer
    t = dbexplorer.target(c['key'], c['db'])
    cols, rows = t.query(_counter_sql(t, c, since))
    row = dict(zip(cols, rows[0])) if rows else {}
    number = lambda v: int(float(v)) if v not in (None, '') else 0
    return {'total': number(row.get('total')), 'recent': number(row.get('recent'))}


@router.get('/visits/counters')
def counters_values(range: str = '24h'):
    if range not in RANGES:
        raise HTTPException(400, 'Período inválido.')
    since = time.time() - RANGES[range] if RANGES[range] else None
    out = []
    from . import features
    for c in counters():
        try:
            value = features.cached(f"visits-counter:{c['id']}:{range}", 60, lambda c=c: count(c, since))
            out.append({**c, **value, 'error': None})
        except Exception as exc:
            out.append({**c, 'total': None, 'recent': None, 'error': str(getattr(exc, 'detail', exc))[:200]})
    return {'range': range, 'counters': out}


@router.post('/visits/counters')
def counter_add(data: CounterIn, request: Request):
    from . import dbexplorer
    c = {'id': secrets.token_hex(4), 'label': data.label.strip(), 'key': data.key, 'db': data.db, 'schema': data.schema_ or 'public',
         'table': data.table, 'column': data.column, 'kind': data.kind, 'site': data.site}
    try:
        count(c, time.time() - 86400)                    # confirma já que a tabela e a coluna existem e que a contagem funciona
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(400, f'Não foi possível contar nesta tabela: {str(exc)[:300]}')
    items = [x for x in counters() if x['id'] != c['id']][:19] + [c]
    store.set_setting('visits:counters', items)
    store.audit('visits.counter.add', f"{c['label']} · {c['db']}.{c['table']}.{c['column']}")
    dbexplorer.forget()
    return {'ok': True, 'counter': c}


@router.delete('/visits/counters/{counter_id}')
def counter_delete(counter_id: str, request: Request):
    items = counters()
    if not any(c['id'] == counter_id for c in items):
        raise HTTPException(404, 'Contador não encontrado.')
    store.set_setting('visits:counters', [c for c in items if c['id'] != counter_id])
    store.audit('visits.counter.delete', counter_id)
    return {'ok': True}
