# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:c7fbce475271e0bc - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
# XDC Keel - (c) 2026 X Delta Core - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""0.9.3 · Reinício seguro do servidor.

* Explica PORQUÊ há reinício pendente (/var/run/reboot-required.pkgs) e se basta reiniciar serviços ou se é preciso um reinício completo.
* Agenda opcional (semanal, quinzenal, mensal) executada pelo ciclo de manutenção: só reinicia com motivo e fora de ações críticas.
* Antes de reiniciar (manual ou agendado): backup completo; se falhar, não reinicia e avisa.
* Conta visitantes e ações em curso (login, compra, pagamento…) nos registos do Nginx dos últimos minutos.
* Drena os pedidos em curso antes de reiniciar; depois do arranque verifica serviços e sites, tenta recuperar o que falhou e regista o relatório."""
import platform
import re
import shutil
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import store, system

router = APIRouter(prefix='/api/restart')

DEFAULT = {'mode': 'off', 'weekday': 6, 'monthday': 1, 'at': '04:00', 'window_hours': 2, 'min_uptime_days': 30,
           'only_if_needed': True, 'max_wait_minutes': 180, 'drain_seconds': 45}
ACTIVITY_MINUTES = 5
TAIL_BYTES = 400_000
DAY = 86400

# (expressão, tipo, razão): a primeira que servir ganha
PACKAGE_KINDS = [
    (r'^linux-(image|modules|base|generic|signed|kvm|aws|azure|gcp|oracle|raspi)|^linux-image', 'kernel', 'Novo kernel do sistema: só passa a valer depois de reiniciar o servidor.'),
    (r'^(libc6|libc-bin|glibc)', 'libc', 'Biblioteca C do sistema (glibc): todos os programas a usam, por isso o mais seguro é reiniciar.'),
    (r'^(systemd|libsystemd|udev|dbus)', 'systemd', 'Gestor de serviços do sistema (systemd): a atualização completa-se no arranque.'),
    (r'^(openssl|libssl|ca-certificates)', 'openssl', 'Biblioteca de cifra (OpenSSL): basta reiniciar os serviços que a usam (nginx, ssh, apps).'),
    (r'^(intel-microcode|amd64-microcode|linux-firmware)', 'firmware', 'Microcódigo ou firmware do processador: só se aplica no arranque.'),
]


def config():
    return {**DEFAULT, **(store.setting('restart:config') or {})}


def uptime_seconds():
    try:
        return float(Path('/proc/uptime').read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return 0.0


def classify(name):
    for pattern, kind, reason in PACKAGE_KINDS:
        if re.search(pattern, name):
            return {'name': name, 'kind': kind, 'reason': reason}
    return {'name': name, 'kind': 'other', 'reason': 'Atualização que pede reinício; normalmente chega reiniciar os serviços afetados.'}


def _version(text):
    return tuple(int(x) for x in re.findall(r'\d+', text)[:5])


def newest_kernel():
    try:
        names = [p.name[len('vmlinuz-'):] for p in Path('/boot').glob('vmlinuz-*')]
    except OSError:
        return None
    return max(names, key=_version) if names else None


def services_to_restart():
    """Serviços com bibliotecas antigas em memória (needrestart); lista vazia se a ferramenta não existe."""
    if not shutil.which('needrestart'):
        return None
    out = system.run(['needrestart', '-r', 'l', '-b'], check=False, timeout=60)
    return sorted({m.group(1) for m in re.finditer(r'(?m)^NEEDRESTART-SVC:\s*(\S+)', out)})


def reasons():
    """Estado do reinício: porque está pendente, se tem de ser completo e há quantos dias o servidor está ligado."""
    up = uptime_seconds()
    out = {'required': False, 'packages': [], 'kernel_running': platform.release(), 'kernel_new': None, 'full_needed': False,
           'services': None, 'uptime_seconds': int(up), 'uptime_days': round(up / DAY, 1), 'advice': '', 'livepatch': None}
    if not system.LINUX:
        return out
    out['required'] = Path('/var/run/reboot-required').exists()
    try:
        names = [l.strip() for l in Path('/var/run/reboot-required.pkgs').read_text(errors='replace').splitlines() if l.strip()]
    except OSError:
        names = []
    out['packages'] = [classify(n) for n in sorted(set(names))]
    newest = newest_kernel()
    if newest and _version(newest) > _version(platform.release()):
        out['kernel_new'] = newest
    kinds = {p['kind'] for p in out['packages']}
    out['full_needed'] = bool(out['kernel_new'] or kinds & {'kernel', 'libc', 'systemd', 'firmware'})
    if out['required']:
        out['services'] = services_to_restart()
        if out['full_needed']:
            out['advice'] = 'Reinício completo recomendado: há um kernel ou componente base atualizado que só vale após reiniciar.'
        else:
            out['advice'] = 'Não é preciso reiniciar o servidor: reinicia só os serviços afetados (needrestart) e o aviso desaparece quando nada ficar pendente.' if out['services'] is not None else 'Provavelmente basta reiniciar os serviços afetados; um reinício completo limpa o aviso de vez.'
    out['livepatch'] = bool(shutil.which('canonical-livepatch'))
    return out


# ---------------------------------------------------------------- atividade
_CRITICAL = [
    ('login', 'a fazer login', re.compile(r'/(login|signin|sign-in|auth|session|wp-login\.php|entrar|api/auth)', re.I)),
    ('pagamento', 'a fazer um pagamento', re.compile(r'/(pay|payment|payments|stripe|paypal|mbway|multibanco|webhook|pagamento)', re.I)),
    ('compra', 'a fazer uma compra', re.compile(r'/(checkout|order|orders|cart|encomenda|compra|carrinho)', re.I)),
]
_WRITES = {'POST', 'PUT', 'DELETE', 'PATCH'}


def classify_request(method, path):
    """(chave, rótulo, crítica?) de um pedido, ou None se for só leitura."""
    if method not in _WRITES:
        return None
    for key, label, pattern in _CRITICAL:
        if pattern.search(path):
            return key, label, True
    if re.search(r'/(upload|import|restore|deploy)', path, re.I):
        return 'envio', 'a enviar ficheiros', True
    return 'escrita', 'a guardar dados', False


def _tail(path, size=TAIL_BYTES):
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - size))
            return f.read().decode(errors='replace').splitlines()
    except OSError:
        return []


def activity(now=None, minutes=ACTIVITY_MINUTES):
    """Visitantes e ações dos últimos minutos, por site, a partir dos registos de acesso do Nginx."""
    from . import features
    from .siteanalytics import LINE, _stamp
    now = now or time.time()
    since = now - minutes * 60
    sites, total_visitors, critical = [], set(), 0
    for site in store.sites():
        visitors, actions = set(), {}
        try:
            logs = features.access_logs(site['id'])
        except Exception:
            logs = []
        for log in logs:
            for line in _tail(log):
                m = LINE.match(line)
                if not m:
                    continue
                ts = _stamp(m[2])
                if ts is None or ts < since or re.search(r'bot|crawl|spider|monitor|uptime|xdc-', m[8], re.I):
                    continue
                visitors.add(m[1])
                kind = classify_request(m[3], m[4].split('?')[0])
                if kind:
                    key, label, crit = kind
                    item = actions.setdefault(key, {'key': key, 'label': label, 'critical': crit, 'people': set()})
                    item['people'].add(m[1])
        acts = [{'key': a['key'], 'label': a['label'], 'critical': a['critical'], 'people': len(a['people'])} for a in actions.values()]
        if visitors or acts:
            sites.append({'site': site['id'], 'name': site.get('name') or site['id'], 'visitors': len(visitors), 'actions': sorted(acts, key=lambda a: (not a['critical'], -a['people']))})
        total_visitors |= {(site['id'], v) for v in visitors}
        critical += sum(a['people'] for a in acts if a['critical'])
    acting = sum(a['people'] for s in sites for a in s['actions'])
    return {'minutes': minutes, 'visitors': len(total_visitors), 'acting': acting, 'critical': critical, 'sites': sites}


# ---------------------------------------------------------------- agenda
def _hhmm(text):
    hh, mm = (int(x) for x in text.split(':'))
    return hh, mm


def slot_open(cfg, last_run, now=None):
    """O dia e a hora da agenda chegaram (e ainda não houve reinício neste ciclo)?"""
    if cfg['mode'] == 'off':
        return False
    now = now or time.time()
    local = time.localtime(now)
    if (local.tm_hour, local.tm_min) < _hhmm(cfg['at']):
        return False
    gap = {'weekly': 6, 'biweekly': 13, 'monthly': 27}[cfg['mode']] * DAY
    if now - last_run < gap:
        return False
    if cfg['mode'] == 'monthly':
        return local.tm_mday == min(int(cfg['monthday']), 28)
    return local.tm_wday == int(cfg['weekday'])


def in_window(cfg, now=None):
    local = time.localtime(now or time.time())
    hh, mm = _hhmm(cfg['at'])
    minutes = local.tm_hour * 60 + local.tm_min - (hh * 60 + mm)
    return 0 <= minutes < cfg['window_hours'] * 60


def decide(cfg, reason, act, state, now=None):
    """Decisão do agendador: ('skip'|'wait'|'give_up'|'go', texto)."""
    now = now or time.time()
    if cfg['only_if_needed'] and not reason['required'] and reason['uptime_days'] < cfg['min_uptime_days']:
        return 'skip', 'Sem motivo para reiniciar (nenhuma atualização pendente e uptime abaixo do limite).'
    since = state.get('since') or now
    if now - since > cfg['max_wait_minutes'] * 60:
        return 'give_up', f"Reinício adiado demasiado tempo ({cfg['max_wait_minutes']} min); fica para a próxima janela."
    if act['critical']:
        return 'wait', f"{act['critical']} pessoa(s) em ações críticas; a aguardar janela livre."
    return 'go', 'Condições cumpridas.'


def state():
    return store.setting('restart:state') or {}


def _save(**changes):
    s = {**state(), **changes}
    store.set_setting('restart:state', s)
    return s


def _alert(subject, body):
    try:
        from . import alerts, notify
        cfg = alerts.config()
        if cfg.get('enabled'):
            alerts.dispatch(subject, body, cfg, event=notify.event('server', subject, body, 'warning'))
    except Exception:
        pass
    store.audit('restart.alert', subject)


# ---------------------------------------------------------------- reiniciar
def full_backup(log=print):
    """Backup completo antes de reiniciar: cópias do restic (se configuradas) e dumps das bases de dados. Falha = exceção."""
    from . import backups, backupsets
    ran = False
    if backupsets.tools().get('restic') and any(t['enabled'] for t in backupsets.tasks()):
        log('Backup completo (tarefas de cópia)…')
        backupsets.run(log)
        ran = True
    log('Backup das bases de dados…')
    backups.run_scheduled(log)
    ran = True
    return ran


def connections():
    out = system.run(['ss', '-Htn', 'state', 'established', '( sport = :80 or sport = :443 )'], check=False, timeout=10) if shutil.which('ss') else ''
    return len([l for l in out.splitlines() if l.strip()])


def drain(seconds, log=print):
    """Espera que os pedidos em curso acabem (até ao limite). O Nginx continua a servir a página de manutenção quando os sites caem."""
    if shutil.which('nginx'):
        system.run(['nginx', '-s', 'reload'], check=False, timeout=20)       # reload gracioso: os workers antigos acabam os pedidos em curso
    deadline, left = time.time() + seconds, connections()
    log(f'A drenar ligações em curso ({left})…')
    while left > 2 and time.time() < deadline:
        time.sleep(3)
        left = connections()
    log(f'Ligações restantes: {left}.')
    return left


def perform(log=print, scheduled=False, actor='admin', drain_seconds=45):
    """Backup → drenar → agendar o reinício. Se o backup falhar, não reinicia."""
    _save(phase='backup', error='', started=time.time())
    try:
        full_backup(log)
    except Exception as exc:
        _save(phase='failed', error=f'Backup falhou: {exc}')
        _alert('Reinício cancelado: o backup falhou', f'O servidor não foi reiniciado porque o backup terminou com erro: {exc}')
        raise RuntimeError(f'Backup falhou, o servidor não foi reiniciado: {exc}')
    _save(phase='drain')
    drain(drain_seconds, log)
    _save(phase='rebooting', verify={'time': time.time(), 'boot_uptime': uptime_seconds(), 'attempts': 0, 'scheduled': scheduled}, last_run=time.time())
    store.audit('power.reboot', 'agendado' if scheduled else 'manual', actor=actor)
    log('A reiniciar dentro de 5 segundos.')
    if shutil.which('systemd-run'):
        system.run(['systemctl', 'stop', 'xdc-power.timer'], check=False)
        system.run(['systemd-run', '--unit=xdc-power', '--on-active=5s', 'systemctl', 'reboot'])
    else:
        system.run(['shutdown', '-r', '+0'], check=False)


def start(actor, force=False, scheduled=False):
    """Pedido manual: valida e põe o fluxo seguro na fila. 409 se houver ações críticas e não foi confirmado."""
    from . import app
    act = activity()
    if act['critical'] and not force:
        raise HTTPException(409, {'critical': True, 'activity': act, 'message': 'Há pessoas a fazer ações críticas neste momento. Confirma para reiniciar mesmo assim.'})
    cfg = config()
    return app.enqueue('server.restart', lambda log: perform(log, scheduled, actor, cfg['drain_seconds']), unique=True)


# ---------------------------------------------------------------- verificação pós-arranque
def verify_boot():
    """Serviços e sites ativos? Tenta recuperar o que falhou. Devolve o relatório {ok:[], failed:[], recovered:[]}."""
    from . import ops
    report = {'ok': [], 'failed': [], 'recovered': [], 'time': time.time()}
    if not system.capabilities()['systemd']:
        return report
    for row in system.services():
        name = row['name']
        if not (name in system.SERVICES or name.startswith('xdc-site-')) or row['load'] != 'loaded' or name == 'xdc-panel':
            continue
        enabled = system.run(['systemctl', 'is-enabled', name + '.service'], check=False, timeout=10).strip() == 'enabled'
        if not enabled:
            continue
        if row['active'] == 'active':
            report['ok'].append(name)
            continue
        try:
            system.run(['systemctl', 'restart', name + '.service'], check=False, timeout=60)
            time.sleep(3)
            alive = system.run(['systemctl', 'is-active', name + '.service'], check=False, timeout=10).strip() == 'active'
        except Exception:
            alive = False
        (report['recovered'] if alive else report['failed']).append(name)
    for m in ops.monitors():
        if not m.get('enabled'):
            continue
        try:
            ok, _, detail = ops.check_monitor(m)
        except Exception as exc:
            ok, detail = False, str(exc)
        (report['ok'] if ok else report['failed']).append(f"{m['name']} ({detail})" if not ok else m['name'])
    return report


def tick(now=None):
    """Ciclo de manutenção (1/min): verifica o arranque após reinício e corre a agenda."""
    if not system.LINUX:
        return
    now = now or time.time()
    st = state()
    pending = st.get('verify')
    if pending:
        # só depois de o servidor ter arrancado de novo (uptime menor) e assentado 90 s
        if uptime_seconds() < pending.get('boot_uptime', 0) or now - pending['time'] > 3600:
            if uptime_seconds() < 90:
                return
            report = verify_boot()
            attempts = pending.get('attempts', 0) + 1
            if report['failed'] and attempts < 3:
                _save(verify={**pending, 'attempts': attempts})
                return
            report['uptime'] = int(uptime_seconds())
            _save(verify=None, phase='done', report=report)
            store.audit('restart.verify', f"{len(report['ok'])} bem · {len(report['recovered'])} recuperados · {len(report['failed'])} falhas")
            body = (f"Correu bem: {', '.join(report['ok']) or '—'}\nRecuperado: {', '.join(report['recovered']) or '—'}\nFalhou: {', '.join(report['failed']) or '—'}")
            _alert('Reinício concluído com falhas' if report['failed'] else 'Servidor reiniciado: tudo a funcionar', body)
        return
    cfg = config()
    if cfg['mode'] == 'off':
        return
    if not st.get('since') and not (slot_open(cfg, st.get('last_run', 0), now) and in_window(cfg, now)):
        return
    reason, act = reasons(), activity(now)
    verdict, text = decide(cfg, reason, act, st, now)
    if verdict == 'skip':
        _save(since=None, note=text, note_time=now, last_run=now)
    elif verdict == 'give_up':
        _save(since=None, note=text, note_time=now, last_run=now)
        _alert('Reinício agendado adiado', text)
    elif verdict == 'wait':
        _save(since=st.get('since') or now, note=text, note_time=now)
    else:
        _save(since=None, note='A reiniciar…', note_time=now)
        try:
            start('agenda', force=True, scheduled=True)
        except Exception as exc:
            _save(note=f'Não foi possível iniciar: {exc}')


# ---------------------------------------------------------------- API
class ConfigIn(BaseModel):
    mode: str = Field('off', pattern=r'^(off|weekly|biweekly|monthly)$')
    weekday: int = Field(6, ge=0, le=6)
    monthday: int = Field(1, ge=1, le=28)
    at: str = Field('04:00', pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    window_hours: int = Field(2, ge=1, le=12)
    min_uptime_days: int = Field(30, ge=1, le=365)
    only_if_needed: bool = True
    max_wait_minutes: int = Field(180, ge=10, le=1440)
    drain_seconds: int = Field(45, ge=0, le=300)


@router.get('')
def get(request: Request):
    from .terminal import _admin
    _admin(request)
    st = state()
    return {'config': config(), 'reasons': reasons(), 'activity': activity(), 'phase': st.get('phase'), 'error': st.get('error', ''), 'note': st.get('note', ''),
            'last_run': st.get('last_run'), 'report': st.get('report'), 'privileged': bool(system.LINUX and system.capabilities()['privileged'])}


@router.post('/config')
def config_set(data: ConfigIn, request: Request):
    from .terminal import _admin
    user, _ = _admin(request)
    store.set_setting('restart:config', data.model_dump())
    store.audit('restart.config', f'{data.mode} · {data.at}', actor=user['username'])
    return {'config': config()}


@router.post('/services')
def restart_services(request: Request):
    """Reinicia só os serviços afetados (needrestart), sem reiniciar o servidor."""
    from .terminal import _admin
    user, _ = _admin(request)
    system.require_linux()
    if not shutil.which('needrestart'):
        raise HTTPException(409, 'O needrestart não está instalado (apt install needrestart).')
    store.audit('restart.services', 'needrestart', actor=user['username'])
    system.run(['needrestart', '-r', 'a', '-b'], check=False, timeout=300)
    return {'ok': True, 'services': services_to_restart()}
