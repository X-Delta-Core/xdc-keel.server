# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:8f36f09993f84f44 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""DNS local: um resolvedor `unbound` só para este servidor (127.0.0.1 e ::1), com DNSSEC e cache.

Porquê: o servidor perguntava os nomes ao DNS do Tailscale (100.100.100.100). Quando esse caminho falha, o próprio servidor deixa de
encontrar os seus domínios (aconteceu com um domínio atrás do Cloudflare) e o monitor de disponibilidade dá falsos «em baixo». Com o unbound o
servidor pergunta diretamente aos servidores raiz da internet, valida as respostas com DNSSEC e guarda-as em cache.

O Tailscale continua a funcionar: os nomes *.ts.net (MagicDNS) são encaminhados pelo unbound para 100.100.100.100, e o Tailscale deixa de
reescrever o /etc/resolv.conf (accept-dns=false), senão desfazia a mudança. Tudo o que muda fica guardado para o botão «Reverter».

A aplicação é feita por passos, cada um verificado antes do seguinte: o servidor só passa a usar o unbound depois de o unbound responder
bem; se a verificação final falhar, tudo é revertido sozinho."""
import json
import os
import random
import re
import shutil
import socket
import struct
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import store, system

router = APIRouter(prefix='/api/localdns')

CONF = Path('/etc/unbound/unbound.conf.d/xdc-local.conf')
RESOLV = Path('/etc/resolv.conf')
RESOLVED_DROPIN = Path('/etc/systemd/resolved.conf.d/xdc-local-dns.conf')
NM_DROPIN = Path('/etc/NetworkManager/conf.d/90-xdc-local-dns.conf')
ANCHOR = '/var/lib/unbound/root.key'
QUAD100 = '100.100.100.100'
STUB = ('127.0.0.53', '127.0.0.54')
PUBLIC_TEST = 'cloudflare.com'           # assinado com DNSSEC: a resposta tem de vir validada (bit AD)
BROKEN_TEST = 'dnssec-failed.org'        # assinatura propositadamente errada: um resolvedor que valida tem de recusar (SERVFAIL)
FALLBACK = '1.1.1.1'
MARK = '# Gerido pelo XDC Control (DNS local)'


def _core():
    from . import app
    return app


# ---------------------------------------------------------------- consulta DNS mínima (sem bibliotecas externas)
def build_query(name, qtype=1, ident=None):
    """Pergunta DNS com recursão, o bit AD (pede ao resolvedor que diga se validou) e EDNS com DO (quer as assinaturas DNSSEC)."""
    ident = random.randint(0, 0xFFFF) if ident is None else ident
    header = struct.pack('>HHHHHH', ident, 0x0120, 1, 0, 0, 1)        # RD + AD, 1 pergunta, 1 registo adicional (OPT)
    labels = [p for p in name.rstrip('.').split('.') if p]
    if not labels or any(len(p) > 63 for p in labels):
        raise ValueError('Nome inválido.')
    qname = b''.join(bytes([len(p.encode('idna'))]) + p.encode('idna') for p in labels) + b'\0'
    opt = b'\0' + struct.pack('>HHIH', 41, 1232, 0x00008000, 0)          # OPT, 1232 bytes, DO
    return ident, header + qname + struct.pack('>HH', qtype, 1) + opt


def parse_response(data, ident):
    if len(data) < 12:
        raise ValueError('Resposta DNS demasiado curta.')
    rid, flags, _qd, an, _ns, _ar = struct.unpack('>HHHHHH', data[:12])
    if rid != ident:
        raise ValueError('Resposta DNS de outra pergunta.')
    rcode = flags & 0x000F
    return {'rcode': {0: 'NOERROR', 2: 'SERVFAIL', 3: 'NXDOMAIN', 5: 'REFUSED'}.get(rcode, f'RCODE{rcode}'), 'answers': an,
            'ad': bool(flags & 0x0020), 'truncated': bool(flags & 0x0200)}


def query(server, name, qtype=1, timeout=3.0, port=53):
    """Pergunta `name` diretamente ao `server` (UDP 53). Devolve rcode, número de respostas, AD e o tempo, ou o erro."""
    family = socket.AF_INET6 if ':' in server else socket.AF_INET
    started = time.monotonic()
    try:
        ident, packet = build_query(name, qtype)
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(timeout)
            sock.sendto(packet, (server, port))
            while True:
                data, _ = sock.recvfrom(4096)
                try:
                    out = parse_response(data, ident)
                    break
                except ValueError as exc:
                    if 'outra pergunta' not in str(exc):
                        raise
    except (OSError, ValueError) as exc:
        return {'rcode': None, 'answers': 0, 'ad': False, 'error': 'sem resposta' if isinstance(exc, socket.timeout) else str(exc)[:160],
                'ms': round((time.monotonic() - started) * 1000)}
    return {**out, 'ms': round((time.monotonic() - started) * 1000)}


def system_resolves(name):
    """O que o resto do servidor vê (glibc, através do /etc/resolv.conf ou do systemd-resolved)."""
    try:
        return bool(socket.getaddrinfo(name, None))
    except (socket.gaierror, UnicodeError, OSError):
        return False


# ---------------------------------------------------------------- o que está instalado e quem gere o DNS
def nameservers(text):
    return [m for m in re.findall(r'(?m)^\s*nameserver\s+(\S+)', text or '')]


def _systemctl(*args):
    if not shutil.which('systemctl'):
        return ''
    return system.run(['systemctl', *args], check=False, timeout=20).strip()


def _active(unit):
    return _systemctl('is-active', unit).splitlines()[:1] == ['active']


def tailscale_info():
    """Tailscale presente? Que sufixo MagicDNS, que nome tem este servidor e se o Tailscale está a gerir o DNS (accept-dns)."""
    out = {'present': bool(shutil.which('tailscale')), 'running': False, 'suffix': None, 'self': None, 'accept_dns': None}
    if not out['present'] or not system.LINUX:
        return out
    try:
        status = json.loads(system.run(['tailscale', 'status', '--json'], check=False, timeout=10) or '{}')
        out['running'] = status.get('BackendState') == 'Running'
        out['suffix'] = (status.get('MagicDNSSuffix') or (status.get('CurrentTailnet') or {}).get('MagicDNSSuffix') or '').strip('.') or None
        out['self'] = ((status.get('Self') or {}).get('DNSName') or '').strip('.') or None
    except (ValueError, RuntimeError):
        pass
    try:
        prefs = json.loads(system.run(['tailscale', 'debug', 'prefs'], check=False, timeout=10) or '{}')
        if 'CorpDNS' in prefs:
            out['accept_dns'] = bool(prefs['CorpDNS'])
    except (ValueError, RuntimeError):
        pass
    return out


def port53_owners():
    """Quem já escuta na porta 53 deste servidor (para não chocar com dnsmasq, bind, etc.)."""
    found = []
    try:
        import psutil
        for c in psutil.net_connections(kind='inet'):
            if c.laddr and c.laddr.port == 53 and (c.status in ('LISTEN', 'NONE')):
                name = ''
                try:
                    name = psutil.Process(c.pid).name() if c.pid else ''
                except Exception:
                    pass
                found.append({'ip': c.laddr.ip, 'process': name})
    except Exception:
        pass
    return found


def ipv6_loopback():
    try:
        return '00000000000000000000000000000001' in Path('/proc/net/if_inet6').read_text()
    except OSError:
        return False


def other_anchor():
    """O pacote do Debian já traz a âncora DNSSEC (root-auto-trust-anchor-file.conf). Repeti-la impedia o unbound de arrancar."""
    folder = CONF.parent
    if not folder.is_dir():
        return False
    for path in folder.glob('*.conf'):
        if path != CONF and re.search(r'(?m)^\s*(auto-)?trust-anchor-file:', system._read(str(path))):
            return True
    return 'auto-trust-anchor-file' in system._read('/etc/unbound/unbound.conf')


def facts():
    if not system.LINUX:
        return {'linux': False}
    resolv_text = system._read(str(RESOLV))
    link = os.path.realpath(RESOLV) if RESOLV.is_symlink() else None
    return {'linux': True, 'privileged': system.capabilities()['privileged'], 'apt': bool(shutil.which('apt-get')),
            'installed': bool(shutil.which('unbound')), 'active': _active('unbound'), 'managed': CONF.exists(),
            'resolv': {'text': resolv_text[:2000], 'link': link, 'nameservers': nameservers(resolv_text)},
            'resolved': _active('systemd-resolved'), 'networkmanager': _active('NetworkManager'),
            'tailscale': tailscale_info(), 'port53': port53_owners(), 'ipv6': ipv6_loopback()}


def mode_for(f):
    """Quem escreve o /etc/resolv.conf neste servidor, e por isso por onde se aponta para o unbound."""
    servers = f.get('resolv', {}).get('nameservers') or []
    link = f.get('resolv', {}).get('link') or ''
    if f.get('resolved') and (any(s in STUB for s in servers) or '/run/systemd/resolve' in link):
        return 'resolved'
    if f.get('networkmanager'):
        return 'networkmanager'
    return 'file'


def fallbacks(servers):
    """DNS de recurso, se o unbound parar: os anteriores que não sejam o próprio servidor nem o Tailscale, sem repetidos (o gateway do router
    costuma ser também o DNS do operador); se sobrar só um, junta-se um público como último recurso; senão, a Cloudflare."""
    keep = list(dict.fromkeys(s for s in servers if s not in ('127.0.0.1', '::1', QUAD100, *STUB) and not s.startswith('127.')))[:2]
    if FALLBACK not in keep and len(keep) < 2:
        keep.append(FALLBACK)
    return keep


def conflicts(f):
    """Outro programa já ocupa a porta 53 em 127.0.0.1 (ou em todos os endereços)?"""
    return [o for o in f.get('port53') or [] if o['process'] != 'unbound' and o['ip'] in ('127.0.0.1', '0.0.0.0', '::', '::1')]


# ---------------------------------------------------------------- ficheiros que o painel escreve
def render_unbound(ipv6=True, anchor=True, forward_tailnet=True):
    lines = [MARK, 'server:', '    interface: 127.0.0.1']
    if ipv6:
        lines.append('    interface: ::1')
    lines += ['    port: 53', '    access-control: 127.0.0.0/8 allow', '    access-control: ::1/128 allow',
              '    # cache: respostas guardadas e renovadas antes de expirar; se a internet falhar um bocado, serve a última resposta conhecida',
              '    prefetch: yes', '    prefetch-key: yes', '    serve-expired: yes', '    serve-expired-ttl: 86400',
              '    msg-cache-size: 32m', '    rrset-cache-size: 64m',
              '    # privacidade e DNSSEC', '    qname-minimisation: yes', '    harden-glue: yes', '    harden-dnssec-stripped: yes',
              '    hide-identity: yes', '    hide-version: yes']
    if anchor:
        lines.append(f'    auto-trust-anchor-file: "{ANCHOR}"')
    if forward_tailnet:
        lines += ['    # os nomes do Tailscale (MagicDNS) não são assinados: o unbound não os pode validar', '    domain-insecure: "ts.net"',
                  '', 'forward-zone:', '    name: "ts.net."', f'    forward-addr: {QUAD100}']
    return '\n'.join(lines) + '\n'


def render_resolv(fallback):
    rows = [f'{MARK}. Para voltar ao anterior: painel > Rede e firewall > DNS local > Reverter.', 'nameserver 127.0.0.1']
    rows += [f'nameserver {s}' for s in fallback[:2]]
    return '\n'.join(rows + ['options edns0 trust-ad timeout:2 attempts:2']) + '\n'


def render_resolved():
    return f'{MARK}\n[Resolve]\nDNS=127.0.0.1\nDomains=~.\n'


def render_nm():
    return f'{MARK}: o NetworkManager deixa de reescrever o /etc/resolv.conf.\n[main]\ndns=none\nrc-manager=unmanaged\n'


def plan(f):
    """Os passos que «Aplicar» vai dar, em linguagem simples (é o que aparece na confirmação)."""
    if not f.get('linux'):
        return []
    mode, ts = mode_for(f), f.get('tailscale') or {}
    steps = []
    if not f.get('installed'):
        steps.append('Instalar o unbound (pacote do Debian).')
    steps.append('Configurar o unbound só em 127.0.0.1' + (' e ::1' if f.get('ipv6') else '') + ', com DNSSEC e cache. Ninguém de fora o consegue usar.')
    if ts.get('present'):
        steps.append(f'Encaminhar os nomes *.ts.net (Tailscale/MagicDNS) para {QUAD100}, para continuarem a funcionar.')
    steps.append('Arrancar o unbound e confirmar que responde, que valida DNSSEC e que recusa respostas falsificadas.')
    if ts.get('present') and ts.get('accept_dns') is not False:
        steps.append('Dizer ao Tailscale para deixar de gerir o DNS deste servidor (tailscale set --accept-dns=false); a VPN continua igual.')
    steps.append({'resolved': 'Pôr o systemd-resolved a perguntar ao unbound (ficheiro próprio em /etc/systemd/resolved.conf.d).',
                  'networkmanager': 'Impedir o NetworkManager de reescrever o /etc/resolv.conf e apontá-lo para o unbound, com um DNS de recurso.',
                  'file': 'Apontar o /etc/resolv.conf para o unbound, com um DNS de recurso (guardando o ficheiro atual).'}[mode])
    steps.append('Confirmar que o servidor resolve a internet, o Tailscale e os teus domínios. Se não resolver, tudo volta atrás sozinho.')
    return steps


# ---------------------------------------------------------------- verificação
def project_hosts(limit=6):
    """Nomes dos projetos e domínios deste painel: são os que o monitor de disponibilidade precisa de encontrar."""
    names = []
    try:
        from . import zones
        names += [z['name'] for z in zones.zones_all()]
        names += [d.get('name') for d in zones.subdomains() if d.get('name')]
    except Exception:
        pass
    try:
        for site in store.sites():
            names += [d for d in (site.get('domains') or []) if isinstance(d, str)]
    except Exception:
        pass
    seen = []
    for n in names:
        n = (n or '').strip().lower().rstrip('.')
        if n and '*' not in n and n not in seen:
            seen.append(n)
    return seen[:limit]


def check_unbound(tailnet_name=None):
    """Perguntas diretas ao unbound. Devolve (tudo bem?, linhas do resultado)."""
    rows = []
    good = query('127.0.0.1', PUBLIC_TEST)
    rows.append({'id': 'public', 'label': f'Resolve a internet ({PUBLIC_TEST})', 'ok': good.get('rcode') == 'NOERROR' and good.get('answers', 0) > 0, 'detail': good})
    rows.append({'id': 'dnssec', 'label': 'Valida DNSSEC (resposta assinada e confirmada)', 'ok': bool(good.get('ad')), 'detail': good})
    bad = query('127.0.0.1', BROKEN_TEST)
    rows.append({'id': 'forged', 'label': f'Recusa respostas com assinatura falsa ({BROKEN_TEST})', 'ok': bad.get('rcode') == 'SERVFAIL', 'detail': bad})
    if tailnet_name:
        ts = query('127.0.0.1', tailnet_name)
        rows.append({'id': 'tailnet', 'label': f'Resolve o Tailscale ({tailnet_name})', 'ok': ts.get('rcode') == 'NOERROR' and ts.get('answers', 0) > 0, 'detail': ts})
    return all(r['ok'] for r in rows), rows


def check_system(tailnet_name=None, hosts=()):
    """O que o servidor inteiro vê depois da mudança. Os domínios dos projetos aparecem no relatório mas não decidem a reversão
    (um domínio pode não existir ainda)."""
    rows = [{'id': 'sys-public', 'label': f'O servidor resolve {PUBLIC_TEST}', 'ok': system_resolves(PUBLIC_TEST), 'required': True}]
    if tailnet_name:
        rows.append({'id': 'sys-tailnet', 'label': f'O servidor resolve {tailnet_name}', 'ok': system_resolves(tailnet_name), 'required': True})
    for h in hosts:
        rows.append({'id': 'sys-' + h, 'label': f'O servidor resolve {h}', 'ok': system_resolves(h), 'required': False})
    return all(r['ok'] for r in rows if r['required']), rows


# ---------------------------------------------------------------- estado
def saved():
    return store.setting('localdns:state') or {}


def status(check=False):
    f = facts()
    out = {'supported': bool(f.get('linux')), 'facts': {k: v for k, v in f.items() if k != 'port53'}, 'state': saved(), 'plan': plan(f)}
    if not f.get('linux'):
        return {**out, 'level': 'na', 'summary': 'Disponível num servidor Linux.'}
    servers = f['resolv']['nameservers']
    applied = bool(saved().get('applied')) and f['managed']
    using = applied and (('127.0.0.1' in servers[:1]) or (mode_for(f) == 'resolved' and RESOLVED_DROPIN.exists()))
    out.update(mode=mode_for(f), applied=applied, using=using, conflicts=conflicts(f), apt=f['apt'],
               upstream=servers, last_check=store.setting('localdns:check'))
    if check:
        ts = f['tailscale']
        ok, rows = check_unbound(ts.get('self')) if f['active'] else (False, [])
        sys_ok, sys_rows = check_system(ts.get('self'), project_hosts())
        report = {'time': time.time(), 'unbound_ok': ok, 'system_ok': sys_ok, 'rows': rows + sys_rows}
        store.set_setting('localdns:check', report)
        out['last_check'] = report
    if using and f['active']:
        out.update(level='ok', summary='O servidor usa o seu próprio DNS (unbound) com DNSSEC e cache.')
    elif applied and not f['active']:
        out.update(level='bad', summary='O unbound está parado: o servidor está a usar o DNS de recurso. Verifica ou reverte.')
    else:
        out.update(level='todo', summary=f"O servidor pergunta os nomes a {', '.join(servers) or 'ninguém'}." + (' É o DNS do Tailscale: se esse caminho falhar, o servidor deixa de encontrar os teus domínios.' if QUAD100 in servers else ''))
    return out


# ---------------------------------------------------------------- aplicar e reverter
def _wait_unbound(seconds=12):
    end = time.time() + seconds
    while time.time() < end:
        if query('127.0.0.1', PUBLIC_TEST, timeout=2).get('rcode'):
            return True
        time.sleep(1)
    return False


def _restore_resolv(backup):
    if not backup:
        return
    if backup.get('link'):
        RESOLV.unlink(missing_ok=True)
        os.symlink(backup['link'], RESOLV)
    elif backup.get('text') is not None:
        if RESOLV.is_symlink():
            RESOLV.unlink()
        RESOLV.write_text(backup['text'], encoding='utf-8')


def apply(log):
    """Instala, configura, verifica e só depois aponta o servidor para o unbound. Qualquer falha volta ao estado anterior."""
    system.require_linux()
    f = facts()
    if not f['privileged']:
        raise RuntimeError('O painel precisa de correr como root para mudar o DNS do servidor.')
    if not f['apt']:
        raise RuntimeError('Por agora o DNS local só é configurado automaticamente em Debian e Ubuntu.')
    busy = conflicts(f)
    if busy:
        raise RuntimeError('A porta 53 já está ocupada por ' + ', '.join(sorted({o['process'] or '?' for o in busy})) + '. Nada foi alterado.')
    ts, mode = f['tailscale'], mode_for(f)
    state = {'mode': mode, 'resolv': {'link': f['resolv']['link'], 'text': None if f['resolv']['link'] else f['resolv']['text']},
             'tailscale_accept_dns': ts.get('accept_dns'), 'installed_by_panel': not f['installed'], 'resolvconf_unit': False, 'started': time.time()}
    if not f['installed']:
        log('A instalar o unbound…')
        log(system.install('unbound', log))
    if not CONF.parent.is_dir():
        raise RuntimeError('Esta instalação do unbound não tem /etc/unbound/unbound.conf.d. Nada foi alterado no DNS do servidor.')
    CONF.write_text(render_unbound(ipv6=f['ipv6'], anchor=not other_anchor(), forward_tailnet=True), encoding='utf-8')
    log(f'Configuração escrita em {CONF}.')
    if not other_anchor() and shutil.which('unbound-anchor'):
        system.run(['unbound-anchor', '-a', ANCHOR], check=False, timeout=60)     # 1 = âncora atualizada: não é erro
    try:
        system.run(['unbound-checkconf'], timeout=30)
    except RuntimeError as exc:
        CONF.unlink(missing_ok=True)
        raise RuntimeError(f'A configuração do unbound ficou inválida e foi apagada: {exc}')
    # no Debian, este serviço passava ao unbound os DNS do resolv.conf (que vai passar a ser o próprio unbound): um ciclo
    if _systemctl('is-enabled', 'unbound-resolvconf.service').startswith('enabled'):
        _systemctl('disable', '--now', 'unbound-resolvconf.service')
        state['resolvconf_unit'] = True
    store.set_setting('localdns:state', state)
    _systemctl('enable', 'unbound')
    _systemctl('restart', 'unbound')
    if not _wait_unbound():
        _undo(state, log)
        raise RuntimeError('O unbound não respondeu depois de arrancar. Tudo foi revertido; vê `journalctl -u unbound`.')
    ok, rows = check_unbound(ts.get('self') if ts.get('running') else None)
    for r in rows:
        log(('✓ ' if r['ok'] else '✗ ') + r['label'])
    if not ok:
        _undo(state, log)
        raise RuntimeError('O unbound não passou nas verificações (acima). O DNS do servidor não foi mudado e tudo foi revertido.')
    # a partir daqui muda o DNS do servidor: cada passo fica guardado para poder ser desfeito
    try:
        if ts.get('present') and ts.get('accept_dns') is not False:
            system.run(['tailscale', 'set', '--accept-dns=false'], timeout=30)
            state['tailscale_changed'] = True
            store.set_setting('localdns:state', state)
            log('Tailscale: deixa de gerir o DNS deste servidor (a VPN continua igual).')
        if mode == 'resolved':
            RESOLVED_DROPIN.parent.mkdir(parents=True, exist_ok=True)
            RESOLVED_DROPIN.write_text(render_resolved(), encoding='utf-8')
            _systemctl('restart', 'systemd-resolved')
            log('systemd-resolved passa a perguntar ao unbound.')
        else:
            if mode == 'networkmanager':
                NM_DROPIN.parent.mkdir(parents=True, exist_ok=True)
                NM_DROPIN.write_text(render_nm(), encoding='utf-8')
                _systemctl('reload', 'NetworkManager')
                log('NetworkManager: deixa de reescrever o /etc/resolv.conf.')
            fresh = nameservers(system._read(str(RESOLV)))            # o Tailscale pode ter reposto o ficheiro anterior entretanto
            backup = fallbacks(fresh + f['resolv']['nameservers'])
            if RESOLV.is_symlink():
                RESOLV.unlink()
            RESOLV.write_text(render_resolv(backup), encoding='utf-8')
            log(f"/etc/resolv.conf aponta para o unbound (recurso: {', '.join(backup)}).")
        state['applied'] = time.time()
        store.set_setting('localdns:state', state)
        time.sleep(1)
        sys_ok, sys_rows = check_system(ts.get('self') if ts.get('running') else None, project_hosts())
        for r in sys_rows:
            log(('✓ ' if r['ok'] else ('✗ ' if r['required'] else '· ')) + r['label'] + ('' if r['ok'] or r['required'] else ' (não decide)'))
        if not sys_ok:
            raise RuntimeError('o servidor não resolve os nomes essenciais com a mudança')
    except (RuntimeError, OSError) as exc:
        _undo(state, log)
        raise RuntimeError(f'Falhou ({exc}). O DNS do servidor voltou ao que estava.')
    store.set_setting('localdns:check', {'time': time.time(), 'unbound_ok': True, 'system_ok': True, 'rows': rows + sys_rows})
    store.audit('localdns.apply', mode)
    log('✓ DNS local ativo: o servidor resolve os nomes sozinho, com DNSSEC e cache.')


def _undo(state, log):
    """Desfaz o que `apply` mudou, pela ordem inversa. Cada passo é independente: uma falha num não impede os outros."""
    steps = []
    if state.get('mode') == 'resolved' or RESOLVED_DROPIN.exists():
        steps.append(('systemd-resolved', lambda: (RESOLVED_DROPIN.unlink(missing_ok=True), _systemctl('restart', 'systemd-resolved') if _active('systemd-resolved') else None)))
    if NM_DROPIN.exists():
        steps.append(('NetworkManager', lambda: (NM_DROPIN.unlink(missing_ok=True), _systemctl('reload', 'NetworkManager'))))
    if state.get('mode') in ('file', 'networkmanager') and state.get('applied'):
        steps.append(('/etc/resolv.conf', lambda: _restore_resolv(state.get('resolv'))))
    if state.get('tailscale_changed') and state.get('tailscale_accept_dns') is not False and shutil.which('tailscale'):
        steps.append(('Tailscale', lambda: system.run(['tailscale', 'set', '--accept-dns=true'], timeout=30)))
    steps.append(('unbound', lambda: (_systemctl('disable', '--now', 'unbound'), CONF.unlink(missing_ok=True))))
    if state.get('resolvconf_unit'):
        steps.append(('unbound-resolvconf', lambda: _systemctl('enable', 'unbound-resolvconf.service')))
    for label, step in steps:
        try:
            step()
            log(f'↺ {label} reposto.')
        except (RuntimeError, OSError) as exc:
            log(f'✗ {label}: não foi possível repor ({exc}).')
    store.set_setting('localdns:state', None)


def revert(log):
    system.require_linux()
    state = saved()
    if not state and not CONF.exists():
        raise RuntimeError('O DNS local não foi configurado pelo painel: nada para reverter.')
    _undo(state or {'mode': None}, log)
    ok = system_resolves(PUBLIC_TEST)
    log('✓ O servidor resolve nomes com a configuração anterior.' if ok else '✗ Atenção: o servidor não resolve nomes. Verifica o /etc/resolv.conf.')
    store.audit('localdns.revert', '')


# ---------------------------------------------------------------- rotas
@router.get('')
def localdns_get(check: bool = False):
    return status(check)


class ConfirmIn(BaseModel):
    confirm: bool = False


@router.post('/apply')
def localdns_apply(data: ConfirmIn):
    system.require_linux()
    if not data.confirm:
        raise HTTPException(400, 'Confirma a mudança do DNS do servidor.')
    return _core().enqueue('localdns.apply', apply, unique=True)


@router.post('/revert')
def localdns_revert(data: ConfirmIn):
    system.require_linux()
    if not data.confirm:
        raise HTTPException(400, 'Confirma a reversão do DNS do servidor.')
    return _core().enqueue('localdns.revert', revert, unique=True)
