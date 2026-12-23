# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:56f6fd1f57c842b0 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Análises de um site, como no painel de alojamento: visitantes, pedidos, largura de banda e erros do servidor num período
(última hora, 6 h, 24 h, 7 dias) comparados com o período anterior, o gráfico de visitantes e o tráfego principal por país,
endereço IP, caminho e domínio.

Fonte: os registos de acesso do Nginx de cada projeto (`xdc-<id>.access.log` e os dos subdomínios ligados), incluindo os já
rodados pelo logrotate. O país vem do cabeçalho CF-IPCountry que a Cloudflare acrescenta (gravado no formato `xdc_combined`);
quando os registos ainda não o têm e o domínio está numa zona Cloudflare com token, pergunta-se à Cloudflare. Nada é estimado:
o que não existe nos registos aparece como sem dados."""
import collections
import datetime
import gzip
import hashlib
import ipaddress
import re
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from . import accounts, store

router = APIRouter(prefix='/api')

PERIODS = {'1h': (3600, 12), '6h': (6 * 3600, 24), '24h': (24 * 3600, 48), '7d': (7 * 86400, 42)}
# combined + "$host" "$http_cf_ipcountry" (formato xdc_combined); os registos antigos, sem os dois campos, também servem
LINE = re.compile(r'^(\S+) \S+ \S+ \[([^\]]+)\] "(\S+) (\S+)[^"]*" (\d{3}) (\d+|-) "([^"]*)" "([^"]*)"(?: "([^"]*)" "([^"]*)")?')
ASSET = re.compile(r'\.(?:js|css|png|jpe?g|gif|svg|webp|ico|woff2?|ttf|map|avif|mp4)(?:\?|$)', re.I)
BOT = re.compile(r'bot|crawl|spider|slurp|curl|wget|python|monitor|uptime|headless|xdc-screen|xdc-preview', re.I)
API_PATH = re.compile(r'^/(?:[^/?]+/)?(?:api|graphql)(?:[/?]|$)', re.I)
MONITOR = re.compile(r'^XDC-(?:Control|Keel)-Uptime/', re.I)


def is_person(ua):
    """Um navegador. Serviços e aplicações que falam com uma API não são visitas: só um deles fazia 16 mil «páginas» por dia."""
    return ua.startswith(('Mozilla/', 'Opera/')) and not BOT.search(ua)


def is_page(method, code, path, ua):
    return is_person(ua) and method == 'GET' and code < 400 and not ASSET.search(path) and not API_PATH.match(path)


def is_error(code, ua, offline=False):
    """Erro do servidor a sério: nem o 503 de um site que se desligou de propósito nem o que o próprio painel provoca ao testar."""
    return code >= 500 and not MONITOR.match(ua) and not (offline and code == 503)
COUNTRY = re.compile(r'[A-Z]{2}')
MAX_BYTES = 120_000_000     # por pedido, somando todos os ficheiros lidos


def _lines(path: Path, oldest: float, budget):
    """Linhas de um registo e dos seus rodados (.1, .2.gz…) até à data mais antiga precisa, do mais recente para o mais antigo."""
    found = [path, Path(f'{path}.1')] + [Path(f'{path}.{n}.gz') for n in range(2, 32)]
    for file in found:
        try:
            info = file.stat()
        except OSError:
            continue
        if info.st_mtime < oldest:
            break                                    # tudo o que vem depois é ainda mais antigo
        if budget[0] <= 0:
            break
        try:
            if file.suffix == '.gz':
                with gzip.open(file, 'rb') as f:
                    data = f.read(budget[0])
            else:
                with open(file, 'rb') as f:
                    size = f.seek(0, 2)
                    f.seek(max(0, size - budget[0]))
                    data = f.read()
        except OSError:
            continue
        budget[0] -= len(data)
        yield from data.decode(errors='replace').splitlines()


def _stamp(text):
    try:
        return datetime.datetime.strptime(text, '%d/%b/%Y:%H:%M:%S %z').timestamp()
    except ValueError:
        return None


def _mask(ip):
    """Para quem não é administrador: a rede, sem o endereço completo do visitante."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    prefix = 24 if address.version == 4 else 48
    return str(ipaddress.ip_network(f'{ip}/{prefix}', strict=False))


def _visitor(ip, ua, ts):
    try:
        net = str(ipaddress.ip_network(ip + ('/24' if '.' in ip else '/48'), strict=False))
    except ValueError:
        net = ip
    return hashlib.sha256((net + ua + time.strftime('%Y%m%d', time.localtime(ts))).encode()).hexdigest()[:16]


def _sources(site):
    """(ficheiro, domínio por omissão) de cada registo do projeto: o do site e o de cada subdomínio ligado."""
    from . import features
    domain = site.get('domain') if site.get('access') not in ('ip', 'internal') else ''
    out = []
    for path in features.access_logs(site['id']):
        stem = path.name[:-len('.access.log')]
        out.append((path, stem[len('xdc-sub-'):] if stem.startswith('xdc-sub-') else domain or ''))
    return out


def collect(site, period, now=None, full_ips=True):
    seconds, buckets = PERIODS[period]
    now = now or time.time()
    start, previous_start = now - seconds, now - 2 * seconds
    step = seconds / buckets
    series = [{'visitors': set(), 'requests': 0, 'bytes': 0, 'errors': 0} for _ in range(buckets)]
    current = {'visitors': set(), 'requests': 0, 'bytes': 0, 'errors': 0}
    before = {'visitors': set(), 'requests': 0, 'bytes': 0, 'errors': 0}
    countries, ips, paths, domains = (collections.Counter() for _ in range(4))
    with_country = lines_read = 0
    budget = [MAX_BYTES]
    files = _sources(site)
    for path, default_host in files:
        for line in _lines(path, previous_start - 86400, budget):
            m = LINE.match(line)
            if not m:
                continue
            ts = _stamp(m[2])
            if ts is None or ts < previous_start or ts > now:
                continue
            lines_read += 1
            bucket = current if ts >= start else before
            code, size, ua, ip = int(m[5]), m[6], m[8], m[1]
            bucket['requests'] += 1
            bucket['bytes'] += int(size) if size.isdigit() else 0
            failed = is_error(code, ua, bool(site.get('offline')))
            bucket['errors'] += failed
            human = is_page(m[3], code, m[4], ua)
            visitor = _visitor(ip, ua, ts) if human else None
            if visitor:
                bucket['visitors'].add(visitor)
            if bucket is not current:
                continue
            slot = series[min(buckets - 1, int((ts - start) / step))]
            slot['requests'] += 1
            slot['bytes'] += int(size) if size.isdigit() else 0
            slot['errors'] += failed
            if visitor:
                slot['visitors'].add(visitor)
            ips[ip if full_ips else _mask(ip)] += 1
            paths[m[4].split('?')[0][:160]] += 1
            host = (m[9] or default_host or '').lower().split(':')[0]
            if host and host != '_':
                domains[host] += 1
            if m[10] is not None:
                with_country += 1
                code2 = m[10].upper()
                countries[code2 if COUNTRY.fullmatch(code2) and code2 not in ('XX', 'T1') else 'XX'] += 1

    def totals(b):
        return {'visitors': len(b['visitors']), 'requests': b['requests'], 'bytes': b['bytes'], 'errors': b['errors']}

    now_totals, previous = totals(current), totals(before)
    has_previous = any(previous.values())
    change = {k: (round((now_totals[k] - previous[k]) / previous[k] * 100, 1) if previous[k] else None) if has_previous else None for k in now_totals}
    country_rows, country_source = [], None
    if with_country:
        country_rows, country_source = [{'code': c, 'requests': n} for c, n in countries.most_common(10)], 'nginx'
    return {'period': period, 'start': start, 'end': now, 'step': step, 'available': any(p.exists() for p, _ in files),
            'totals': now_totals, 'previous': previous, 'change': change,
            'series': [{'t': start + i * step, 'visitors': len(s['visitors']), 'requests': s['requests'], 'bytes': s['bytes'], 'errors': s['errors']} for i, s in enumerate(series)],
            'top': {'countries': country_rows, 'ips': ips.most_common(10), 'paths': paths.most_common(10), 'domains': domains.most_common(10)},
            'countries_source': country_source, 'countries_missing': bool(now_totals['requests']) and not with_country,
            'sources': [str(p) for p, _ in files], 'full_ips': full_ips, 'truncated': budget[0] <= 0,
            'privacy': 'Sem cookies: um visitante é a rede /24 + o navegador, por dia. Robôs, ficheiros estáticos e erros não contam como visitantes.'}


ADAPTIVE = '''query($zone: string, $from: Time, $to: Time, $host: string) { viewer { zones(filter: {zoneTag: $zone}) {
 top: httpRequestsAdaptiveGroups(limit: 10, filter: {datetime_geq: $from, datetime_lt: $to, clientRequestHTTPHost: $host}, orderBy: [count_DESC]) {
  count dimensions { clientCountryName } } } } }'''


def cloudflare_countries(site, start, end):
    """Países vistos pela Cloudflare para o domínio do projeto, quando os registos do Nginx ainda não têm o campo do país."""
    from . import cfmanage, zones
    host = site.get('domain') or ''
    if site.get('access') in ('ip', 'internal') or not host:
        return None
    zone = next((z for z in zones.zones_all() if z.get('mode') == 'cloudflare' and cfmanage._inside(host, z['name'])), None)
    token = store.setting('cf:token:' + zone['name'], '') if zone else ''
    if not token:
        return None
    iso = lambda t: datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    try:
        data = cfmanage.graphql(token, ADAPTIVE, {'zone': zone['zone_id'], 'from': iso(start), 'to': iso(end), 'host': host})
        groups = ((data.get('viewer') or {}).get('zones') or [{}])[0].get('top') or []
    except Exception:
        return None
    rows = [{'code': (g.get('dimensions') or {}).get('clientCountryName') or 'XX', 'requests': g.get('count', 0)} for g in groups]
    return [r for r in rows if r['requests']]


@router.get('/sites/{site_id}/traffic')
def traffic(site_id: str, request: Request, period: str = '24h'):
    from . import features
    site = store.site(site_id)
    if not site:
        raise HTTPException(404, 'Site não encontrado.')
    if period not in PERIODS:
        raise HTTPException(400, 'Período inválido: usa 1h, 6h, 24h ou 7d.')
    full = ((accounts.current_user(request) or {}).get('role') or 'admin') == 'admin'
    data = features.cached(f'traffic:{site_id}:{period}:{int(full)}', 60, lambda: collect(site, period, full_ips=full))
    if data['countries_missing'] and not data['top']['countries']:
        found = features.cached(f'traffic-cf:{site_id}:{period}', 300, lambda: cloudflare_countries(site, data['start'], data['end']))
        if found:
            data = {**data, 'top': {**data['top'], 'countries': found}, 'countries_source': 'cloudflare'}
    return data
