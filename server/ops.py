# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:f8923ae482f969d9 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Operação do servidor: manutenção (limpeza e espaço), tarefas agendadas (cron), utilizadores Linux e chaves SSH, e monitor de disponibilidade.

Tudo é só para administradores e fica na auditoria. As ações perigosas têm travões: não se remove a última chave que dá acesso ao
servidor, a palavra-passe SSH só se desliga se houver uma chave a funcionar, e a limpeza nunca toca em dados dos sites."""
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import store, system

router = APIRouter(prefix='/api/ops')


def _core():
    from . import app
    return app


def _linux_root():
    return bool(system.LINUX and system.capabilities()['privileged'])


def _human_to_bytes(text):
    m = re.search(r'([\d.,]+)\s*([KMGT]?)i?B?', text or '', re.I)
    if not m:
        return 0
    return int(float(m[1].replace(',', '.')) * {'': 1, 'K': 1 << 10, 'M': 1 << 20, 'G': 1 << 30, 'T': 1 << 40}[m[2].upper()])


@router.get('/needs')
def project_needs(runtime: str = '', build: str = 'none', kinds: str = ''):
    """O que o painel vai instalar sozinho para este tipo de projeto (mostrado no assistente antes de criar)."""
    from . import runtimes
    components = [{'kind': k} for k in kinds.split(',') if k]
    return {'needs': runtimes.project_needs({'runtime': runtime, 'build': build, 'components': components}) if system.LINUX else []}


# ================================================================ manutenção
def _du(path):
    try:
        out = system.run(['du', '-sb', str(path)], check=False, timeout=30).split()
    except RuntimeError:  # pastas enormes ou lentas não podem deitar abaixo a página de manutenção
        return 0
    return int(out[0]) if out and out[0].isdigit() else 0


def _rotated_logs():
    files = []
    for p in Path('/var/log').rglob('*'):
        try:
            if p.is_file() and not p.is_symlink() and (p.suffix in {'.gz', '.xz', '.old'} or re.search(r'\.\d+$', p.name)):
                files.append(p)
        except OSError:
            continue
    return files


def _docker_df():
    try:
        out = system.run(['docker', 'system', 'df', '--format', '{{json .}}'], check=False, timeout=60)
    except RuntimeError:
        return {}
    rows = [json.loads(l) for l in out.splitlines() if l.startswith('{')]
    return {r.get('Type', ''): _human_to_bytes(r.get('Reclaimable', '')) for r in rows}


def _stopped_containers():
    try:
        return [c for c in system.containers() if c.get('State') in {'exited', 'created', 'dead'}]
    except (RuntimeError, ValueError):
        return []


def _old_images(keep):
    from . import containers
    try:
        return containers._stale(keep)
    except (RuntimeError, ValueError, KeyError):
        return []


def _item(cid, title, detail, size, default=True, entries=None, **extra):
    entries = entries or []
    return {'id': cid, 'title': title, 'detail': detail, 'size': size, 'default': default, 'entries': entries,
            'count': extra.pop('count', len(entries)), **extra}


def cleanup_items(keep=3):
    """Tudo o que se pode limpar, com a lista exata do que sai. `default` = marcado à partida (nada que se não recrie)."""
    items = []
    if not system.LINUX:
        return items
    if shutil.which('apt-get'):
        size = _du('/var/cache/apt/archives')
        items.append(_item('apt', 'Cache de pacotes (apt)', 'Ficheiros .deb descarregados que já não são precisos.', size, count=1 if size > 1 << 20 else 0))
    if shutil.which('journalctl'):
        try:
            usage = system.run(['journalctl', '--disk-usage'], check=False, timeout=15)
        except RuntimeError:
            usage = ''
        size = max(0, _human_to_bytes(usage) - (200 << 20))
        items.append(_item('journal', 'Logs do systemd', 'Mantém só os últimos 200 MB de registos.', size, count=1 if size else 0))
    rotated = _rotated_logs()
    items.append(_item('rotated', 'Logs antigos rodados', 'Ficheiros .gz/.1 em /var/log que o sistema já arquivou.', sum(p.stat().st_size for p in rotated if p.exists()),
                       entries=[{'name': str(p)} for p in rotated[:100]], count=len(rotated)))
    if shutil.which('docker'):
        df = _docker_df()
        cache = df.get('Build Cache', 0)
        dangling = [i for i in _old_images(10_000) if i['ref'] == i['id']]
        items.append(_item('docker-cache', 'Cache de build e camadas soltas do Docker', 'Restos de compilações e imagens sem nome. Voltam a ser criados quando for preciso.',
                           cache + sum(_human_to_bytes(i['size']) for i in dangling), count=len(dangling) + (1 if cache else 0)))
        old = [i for i in _old_images(keep) if i['ref'] != i['id']]
        items.append(_item('docker-images', 'Versões antigas de imagens Docker',
                           f'Imagens sem nenhum container; ficam as {keep} mais recentes de cada nome. O tamanho é o máximo, porque as versões partilham camadas.',
                           sum(_human_to_bytes(i['size']) for i in old), default=False, entries=[{'name': i['ref'], 'size': i['size']} for i in old], keep=keep))
        stopped = _stopped_containers()
        items.append(_item('docker-containers', 'Containers parados', 'Containers que não estão a correr. Os volumes e as imagens ficam. Confirma que não precisas de nenhum.',
                           df.get('Containers', 0), default=False, entries=[{'name': c.get('Names', c['ID']), 'size': c.get('Status', '')} for c in stopped]))
    old = _old_releases(keep)
    if old:
        sizes = _du_many([p for _, p in old])
        items.append(_item('releases', 'Versões antigas dos sites',
                           f'Publicações anteriores de cada site, com as dependências instaladas; ficam as {keep} mais recentes e nunca a que está em uso. '
                           'Com menos versões guardadas, há menos para onde voltar atrás no histórico de publicações.',
                           sum(sizes.values()), default=False, keep=keep,
                           entries=[{'name': f'{sid} · {p.name}', 'size': f'{sizes.get(str(p), 0) / (1 << 20):.0f} MB'} for sid, p in old[:100]], count=len(old)))
    from . import gitops
    backups, n = _panel_backups(), gitops.PANEL_BACKUPS_KEEP
    if len(backups) > n:
        items.append(_item('panel-backups', 'Cópias antigas do painel', f'Guarda as {n} mais recentes e apaga {len(backups) - n}.', sum(_du(p) for p in backups[:-n]),
                           entries=[{'name': p.name} for p in backups[:-n]]))
    return items


def _old_releases(keep):
    """Versões publicadas dos sites além das `keep` mais recentes (nunca a que está em uso). Cada uma leva as dependências
    instaladas (node_modules, compilação .NET), por isso são o que mais ocupa em /srv/xdc."""
    from . import deploy
    out = []
    for site in store.sites():
        try:
            base = deploy.site_path(site)
        except (ValueError, RuntimeError, KeyError):
            continue
        releases = base / 'releases'
        if not releases.is_dir():
            continue
        current = (base / 'current').resolve() if (base / 'current').exists() else None
        folders = sorted([p for p in releases.iterdir() if p.is_dir() and not p.is_symlink()], key=lambda p: p.name)
        out += [(site['id'], p) for p in (folders[:-keep] if keep else folders) if p.resolve() != current]
    return out


def _du_many(paths):
    """Tamanho de várias pastas numa só chamada ao `du` (com tempo limite: a página de manutenção nunca fica presa)."""
    if not paths:
        return {}
    try:
        out = system.run(['du', '-sb', *[str(p) for p in paths]], check=False, timeout=60)
    except RuntimeError:
        return {}
    sizes = {}
    for line in out.splitlines():
        size, _, path = line.partition('\t')
        if size.isdigit():
            sizes[path] = int(size)
    return sizes


def _panel_backups():
    folder = store.DATA / 'panel-backups'
    return sorted([p for p in folder.iterdir() if p.exists()], key=lambda p: p.stat().st_mtime) if folder.exists() else []


_top_cache = {'at': 0, 'rows': []}


def top_folders():
    if time.time() - _top_cache['at'] < 120 or not system.LINUX:
        return _top_cache['rows']
    rows = []
    try:
        output = system.run(['du', '-x', '-b', '--max-depth=1', '/var', '/srv', '/opt', '/home', '/usr', '/root'], check=False, timeout=45)
    except RuntimeError:  # demorou demais: mantém a última lista e só tenta de novo daqui a 2 minutos
        _top_cache['at'] = time.time()
        return _top_cache['rows']
    for line in output.splitlines():
        size, _, path = line.partition('\t')
        if size.isdigit() and path.count('/') <= 2 and path not in {'/var', '/srv', '/opt', '/home', '/usr', '/root'}:
            rows.append({'path': path, 'size': int(size)})
    _top_cache.update(at=time.time(), rows=sorted(rows, key=lambda r: -r['size'])[:12])
    return _top_cache['rows']


@router.get('/maintenance')
def maintenance_get(keep: int = 3):
    import psutil
    disks = []
    for p in system.partitions(all=False):
        try:
            u = psutil.disk_usage(p.mountpoint)
        except OSError:
            continue
        if u.total:
            disks.append({'mount': p.mountpoint, 'device': p.device, 'total': u.total, 'used': u.used, 'free': u.free, 'percent': u.percent})
    return {'supported': bool(system.LINUX), 'privileged': _linux_root(), 'disks': disks, 'items': cleanup_items(max(0, min(keep, 20))), 'keep': keep, 'top': top_folders()}


class CleanIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=10)
    keep: int = Field(3, ge=0, le=20)


def _free_bytes():
    import psutil
    return psutil.disk_usage('/' if system.LINUX else str(store.DATA)).free


def _each(log, targets, command, done):
    """Elimina um a um: um erro num item não impede os restantes e fica explicado no registo."""
    failed = 0
    for target, label in targets:
        try:
            system.run([*command, target], timeout=180)
            log(f'{done} {label}')
        except RuntimeError as exc:
            failed += 1
            log(f'Mantido {label}: {str(exc).strip()[-300:]}')
    return len(targets), failed


def _clean_one(cid, keep, log):
    """Executa uma limpeza. Devolve (tentados, falhados)."""
    if cid == 'apt':
        system.run(['apt-get', 'clean'], timeout=300)
        log('Cache do apt limpa.')
    elif cid == 'journal':
        system.run(['journalctl', '--rotate'], check=False, timeout=60)  # sem rodar, o ficheiro ativo nunca é reduzido
        log(system.run(['journalctl', '--vacuum-size=200M'], timeout=180).strip()[-600:] or 'Journal reduzido.')
    elif cid == 'rotated':
        removed = failed = 0
        for p in _rotated_logs():
            try:
                p.unlink()
                removed += 1
            except OSError as exc:
                failed += 1
                log(f'Mantido {p}: {exc}')
        log(f'{removed} logs antigos apagados.')
        return removed + failed, failed
    elif cid == 'docker-cache':
        log(system.run(['docker', 'builder', 'prune', '-a', '-f'], timeout=600).strip()[-600:])
        log(system.run(['docker', 'image', 'prune', '-f'], timeout=600).strip()[-600:])
    elif cid == 'docker-images':
        old = [i for i in _old_images(keep) if i['ref'] != i['id']]
        return _each(log, [(i['ref'], i['ref']) for i in old], ['docker', 'image', 'rm'], 'Eliminada a imagem')
    elif cid == 'docker-containers':
        return _each(log, [(c['ID'], c.get('Names', c['ID'])) for c in _stopped_containers()], ['docker', 'rm'], 'Eliminado o container')
    elif cid == 'releases':
        removed = failed = 0
        for sid, p in _old_releases(keep):              # volta a calcular: a que está em uso pode ter mudado entretanto
            try:
                shutil.rmtree(p)
                removed += 1
            except OSError as exc:
                failed += 1
                log(f'Mantida {sid} · {p.name}: {exc}')
        log(f'{removed} versões antigas dos sites apagadas.')
        return removed + failed, failed
    elif cid == 'panel-backups':
        from . import gitops
        for p in _panel_backups()[:-gitops.PANEL_BACKUPS_KEEP]:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        log('Cópias antigas do painel apagadas.')
    return 1, 0


@router.post('/maintenance/clean')
def maintenance_clean(data: CleanIn):
    system.require_linux()
    valid = {i['id'] for i in cleanup_items(data.keep)}
    # os containers saem primeiro: libertam as imagens que ainda referem
    order = ['docker-containers', 'docker-images', 'docker-cache']
    chosen = sorted([i for i in dict.fromkeys(data.ids) if i in valid], key=lambda i: order.index(i) if i in order else len(order))
    if not chosen:
        raise HTTPException(400, 'Nada para limpar.')

    def perform(log):
        from . import discovery
        before, total, failed = _free_bytes(), 0, 0
        for cid in chosen:
            log(f'— {cid}')
            try:
                done, bad = _clean_one(cid, data.keep, log)
            except (RuntimeError, OSError) as exc:
                done, bad = 1, 1
                log(f'Falhou: {str(exc).strip()[-500:]}')
            total, failed = total + done, failed + bad
        _top_cache['at'] = 0
        discovery.invalidate()
        freed = max(0, _free_bytes() - before)
        log(f'Espaço realmente libertado no disco: {freed / (1 << 20):.0f} MB.')
        if total and failed == total:
            raise RuntimeError('Nada foi limpo. Vê os motivos acima.')
        log('Limpeza concluída.' if not failed else f'Limpeza concluída com {failed} item(s) mantido(s).')
    store.audit('maintenance.clean', ', '.join(chosen))
    return _core().enqueue('maintenance.clean', perform, unique=True)


# ================================================================ cron
CRON_FILE = Path('/etc/cron.d/xdc-panel')
CRON_LOGS = Path('/var/log/xdc-cron')
FIELD = r'(\*|\d{1,2})(-\d{1,2})?(/\d{1,2})?(,(\d{1,2})(-\d{1,2})?(/\d{1,2})?)*|\*/\d{1,2}'
SCHEDULE = re.compile(rf'^(@(reboot|hourly|daily|weekly|monthly|yearly)|(({FIELD})\s+){{4}}({FIELD}))$')


def cron_jobs():
    return store.setting('ops:cron', []) or []


class CronIn(BaseModel):
    id: str | None = Field(None, pattern=r'^[0-9a-f]{8}$')
    name: str = Field(min_length=1, max_length=80)
    schedule: str = Field(max_length=60)
    user: str = Field('root', pattern=r'^[a-z_][a-z0-9_-]{0,31}$')
    command: str = Field(min_length=1, max_length=500)
    enabled: bool = True


def _cron_render(jobs):
    lines = ['# Gerido pelo XDC Control: edita no painel (Servidor → Tarefas agendadas).', 'SHELL=/bin/bash', 'PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin', '']
    for j in jobs:
        if j['enabled']:
            lines.append(f"# {j['id']} · {re.sub(r'[^\w .-]', '', j['name'])}")
            lines.append(f"{j['schedule']} {j['user']} {j['command'].replace('%', chr(92) + '%')} >> {CRON_LOGS}/{j['id']}.log 2>&1")
    return '\n'.join(lines) + '\n'


def _cron_apply(jobs):
    if not _linux_root():
        return False
    CRON_LOGS.mkdir(parents=True, exist_ok=True)
    if any(j['enabled'] for j in jobs):
        tmp = CRON_FILE.with_suffix('.tmp'); tmp.write_text(_cron_render(jobs)); tmp.chmod(0o644); tmp.replace(CRON_FILE)
    else:
        CRON_FILE.unlink(missing_ok=True)
    return True


@router.get('/cron')
def cron_get():
    jobs = cron_jobs()
    for j in jobs:
        log = CRON_LOGS / f"{j['id']}.log"
        j['last_run'] = log.stat().st_mtime if log.exists() else None
    return {'supported': _linux_root(), 'jobs': jobs, 'daemon': bool(shutil.which('cron') or shutil.which('crond')), 'users': _login_users()}


@router.post('/cron')
def cron_save(data: CronIn):
    if not SCHEDULE.match(data.schedule.strip()):
        raise HTTPException(400, 'Horário inválido. Usa 5 campos (minuto hora dia mês dia-da-semana), por exemplo 0 3 * * * ou */15 * * * *.')
    if '\n' in data.command or '\r' in data.command or '\x00' in data.command:
        raise HTTPException(400, 'O comando tem de ter uma só linha.')
    if data.user not in _login_users(include_system=True):
        raise HTTPException(400, 'Utilizador inexistente.')
    jobs = cron_jobs()
    job = {'id': data.id or secrets.token_hex(4), 'name': data.name.strip(), 'schedule': data.schedule.strip(), 'user': data.user, 'command': data.command.strip(), 'enabled': data.enabled}
    jobs = [job if j['id'] == job['id'] else j for j in jobs] if any(j['id'] == job['id'] for j in jobs) else jobs + [job]
    store.set_setting('ops:cron', jobs)
    applied = _cron_apply(jobs)
    store.audit('cron.save', f"{job['name']} · {job['schedule']} · {job['user']}")
    return {'ok': True, 'applied': applied, 'id': job['id']}


@router.delete('/cron/{job_id}')
def cron_delete(job_id: str):
    jobs = [j for j in cron_jobs() if j['id'] != job_id]
    store.set_setting('ops:cron', jobs)
    _cron_apply(jobs)
    store.audit('cron.delete', job_id)
    return {'ok': True}


@router.post('/cron/{job_id}/run')
def cron_run(job_id: str):
    system.require_linux()
    job = next((j for j in cron_jobs() if j['id'] == job_id), None)
    if not job:
        raise HTTPException(404, 'Tarefa não encontrada.')
    store.audit('cron.run', job['name'])
    return _core().enqueue(f"cron.{job['name'][:30]}", lambda log: log(system.run(['runuser', '-u', job['user'], '--', 'bash', '-lc', job['command']], check=False, timeout=600) or 'Concluída sem saída.'))


@router.get('/cron/{job_id}/log')
def cron_log(job_id: str):
    path = CRON_LOGS / f'{job_id}.log' if re.fullmatch(r'[0-9a-f]{8}', job_id) else None
    return {'log': path.read_text(errors='replace')[-8000:] if path and path.exists() else ''}


# ================================================================ utilizadores Linux e chaves SSH
KEY = re.compile(r'^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(?:256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com) ([A-Za-z0-9+/]+={0,3})(?: (.{0,120}))?$')
SSHD_DROPIN = Path('/etc/ssh/sshd_config.d/99-xdc.conf')


def _login_users(include_system=False):
    from .terminal import login_users
    users = login_users()
    return users if not include_system else sorted(set(users) | {'root'}, key=lambda u: (u != 'root', u))


def _fingerprint(blob_b64):
    try:
        return 'SHA256:' + base64.b64encode(hashlib.sha256(base64.b64decode(blob_b64)).digest()).decode().rstrip('=')
    except Exception:
        return ''


CANNOT_SEE = 'O painel não consegue ler as chaves SSH neste servidor. Vê-as por SSH, em ~/.ssh/authorized_keys.'
READ_KEYS = '''mark=$1; shift
while [ $# -gt 1 ]; do printf '%s %s\\n' "$mark" "$1"; f="$2/.ssh/authorized_keys"; [ -f "$f" ] && head -c 400000 -- "$f"; echo; shift 2; done; printf '%s\\n' "$mark"'''
WRITE_KEYS = '''set -e; umask 077; mkdir -p -- "$1/.ssh"; chmod 700 -- "$1/.ssh"; t=$(mktemp "$1/.ssh/.keys.XXXXXX"); trap 'rm -f -- "$t"' EXIT
cat > "$t"; chmod 600 -- "$t"; mv -fT -- "$t" "$1/.ssh/authorized_keys"'''


def homes_hidden(mountinfo=None):
    """O serviço do painel corre com ProtectHome: /home e /root parecem vazios, sem dar erro. Ler dali «0 chaves» era falso."""
    text = system._read('/proc/self/mountinfo') if mountinfo is None else mountinfo
    fields = [line.split() for line in text.splitlines()]
    return any(len(f) > 4 and f[4] in ('/home', '/root') and 'inaccessible' in f[3] for f in fields)


def outside(args):
    """O mesmo comando, mas fora do isolamento do painel quando ele esconde as pastas pessoais."""
    return ['systemd-run', '--quiet', '--collect', '--wait', '--pipe', '--', *args] if homes_hidden() else list(args)


def _key_files(users):
    """{utilizador: texto do authorized_keys}, tudo numa leitura. O valor é None quando não se conseguiu ver (nunca «sem chaves»)."""
    import pwd
    homes = {}
    for user in users:
        try:
            homes[user] = pwd.getpwnam(user).pw_dir
        except KeyError:
            continue
    if not homes:
        return {}
    mark = 'xdc-' + secrets.token_hex(16)
    try:
        result = subprocess.run(outside(['sh', '-c', READ_KEYS, 'sh', mark, *[x for pair in homes.items() for x in pair]]), capture_output=True, timeout=20)
        text = result.stdout.decode(errors='replace')
    except (OSError, subprocess.SubprocessError):
        text = ''
    if not text.rstrip().endswith(mark):          # a leitura não chegou ao fim
        return dict.fromkeys(homes)
    found, current = {}, None
    for line in text.splitlines():
        if line.startswith(mark):
            current = line[len(mark):].strip()
            found.setdefault(current, [])
        elif current:
            found[current].append(line)
    return {user: '\n'.join(found.get(user, [])).strip() for user in homes}


def _parse_keys(text):
    if text is None:
        return None
    keys = []
    for line in text.splitlines():
        m = KEY.match(line.strip())
        if m:
            keys.append({'type': m[1], 'fp': _fingerprint(m[2]), 'comment': m[3] or '', 'line': line.strip()})
    return keys


def _read_keys(user):
    """As chaves de um utilizador, ou None se não se conseguem ver."""
    return _parse_keys(_key_files([user]).get(user))


def _write_keys(user, lines):
    """Grava como o próprio utilizador: escrever como root dentro da pasta dele seguia uma ligação que ele lá tivesse posto."""
    import pwd
    text = '\n'.join(lines) + ('\n' if lines else '')
    result = subprocess.run(outside(['runuser', '-u', user, '--', 'sh', '-c', WRITE_KEYS, 'sh', pwd.getpwnam(user).pw_dir]), input=text.encode(), capture_output=True, timeout=20)
    if result.returncode:
        raise HTTPException(500, 'Não consegui gravar as chaves SSH: ' + (result.stderr or result.stdout).decode(errors='replace')[-600:])


def _sshd_state():
    text = system._read('/etc/ssh/sshd_config') + '\n' + '\n'.join(system._read(str(p)) for p in sorted(Path('/etc/ssh/sshd_config.d').glob('*.conf'))) if system.LINUX else ''
    get = lambda k, d: (re.findall(rf'(?mi)^\s*{k}\s+(\S+)', text) or [d])[0].lower()
    return {'password_auth': get('PasswordAuthentication', 'yes') == 'yes', 'root_login': get('PermitRootLogin', 'prohibit-password'), 'port': int(get('Port', '22')), 'managed': SSHD_DROPIN.exists()}


def _sudoers():
    try:
        import grp
        return {m for g in ('sudo', 'wheel') for m in (grp.getgrnam(g).gr_mem if g in {x.gr_name for x in grp.getgrall()} else [])}
    except (ImportError, KeyError):
        return set()


@router.get('/access')
def access_get():
    if not system.LINUX:
        return {'supported': False, 'users': [], 'sshd': {}}
    import pwd
    sudo = _sudoers()
    users, names = [], _login_users(include_system=True)
    files = _key_files(names) if _linux_root() else {}
    for name in names:
        try:
            p = pwd.getpwnam(name)
        except KeyError:
            continue
        keys = _parse_keys(files.get(name))
        users.append({'name': name, 'uid': p.pw_uid, 'home': p.pw_dir, 'shell': p.pw_shell, 'sudo': name == 'root' or name in sudo,
                      'keys': None if keys is None else [{k: v for k, v in key.items() if k != 'line'} for key in keys]})
    return {'supported': True, 'keys_visible': all(u['keys'] is not None for u in users), 'privileged': _linux_root(), 'users': users, 'sshd': _sshd_state()}


class KeyIn(BaseModel):
    user: str = Field(pattern=r'^[a-z_][a-z0-9_-]{0,31}$')
    key: str = Field(max_length=4000)


def _add_key(user, key):
    key = key.strip()
    if '\n' in key or not KEY.match(key):
        raise HTTPException(400, 'Chave inválida. Cola a linha inteira do ficheiro .pub (começa por ssh-ed25519 ou ssh-rsa).')
    if user not in _login_users(include_system=True):
        raise HTTPException(400, 'Esse utilizador não tem shell de login.')
    text = _key_files([user]).get(user)
    if text is None:         # gravar sem ver o que lá está apagava as chaves que já dão acesso
        raise HTTPException(409, CANNOT_SEE)
    existing = text.splitlines()
    fp = _fingerprint(KEY.match(key)[2])
    if any(_fingerprint((KEY.match(l.strip()) or [None, None, ''])[2] or '') == fp for l in existing):
        raise HTTPException(409, 'Essa chave já está autorizada.')
    _write_keys(user, [l for l in existing if l.strip()] + [key])
    return fp


@router.post('/access/keys')
def access_add_key(data: KeyIn):
    system.require_linux()
    fp = _add_key(data.user, data.key)
    store.audit('ssh.key.add', f'{data.user} {fp}')
    return {'ok': True, 'fp': fp}


@router.delete('/access/keys')
def access_remove_key(user: str, fp: str):
    system.require_linux()
    if not re.fullmatch(r'[a-z_][a-z0-9_-]{0,31}', user) or not re.fullmatch(r'SHA256:[A-Za-z0-9+/]{43}', fp):
        raise HTTPException(400, 'Pedido inválido.')
    files = _key_files({user, *_login_users(include_system=True)})
    if user in files and files[user] is None:
        raise HTTPException(409, CANNOT_SEE)
    keys = _parse_keys(files.get(user, ''))
    keep = [k for k in keys if k['fp'] != fp]
    if len(keep) == len(keys):
        raise HTTPException(404, 'Chave não encontrada.')
    if not _sshd_state()['password_auth'] and not any(_parse_keys(text) for u, text in files.items() if u != user) and not keep:
        raise HTTPException(400, 'Recusado: é a última chave com acesso e o SSH já não aceita palavra-passe. Ficavas sem acesso ao servidor.')
    gone = {k['line'] for k in keys if k['fp'] == fp}        # o resto do ficheiro (comentários, chaves com opções) fica como estava
    _write_keys(user, [l for l in files[user].splitlines() if l.strip() and l.strip() not in gone])
    store.audit('ssh.key.remove', f'{user} {fp}')
    return {'ok': True}


class UserIn(BaseModel):
    name: str = Field(pattern=r'^[a-z_][a-z0-9_-]{0,30}$')
    sudo: bool = False
    key: str = Field(max_length=4000)


@router.post('/access/users')
def access_create_user(data: UserIn):
    system.require_linux()
    import pwd
    if data.name in {p.pw_name for p in pwd.getpwall()}:
        raise HTTPException(409, 'Já existe um utilizador com esse nome.')
    if not KEY.match(data.key.strip()):
        raise HTTPException(400, 'Cola a chave pública SSH do utilizador: a conta fica sem palavra-passe e só entra com chave.')
    system.run(outside(['useradd', '--create-home', '--shell', '/bin/bash', data.name]))
    system.run(['passwd', '-l', data.name], check=False)
    if data.sudo:
        group = 'sudo' if any(g.gr_name == 'sudo' for g in __import__('grp').getgrall()) else 'wheel'
        system.run(['usermod', '-aG', group, data.name])
        (Path('/etc/sudoers.d') / f'xdc-{data.name}').write_text(f'{data.name} ALL=(ALL) NOPASSWD:ALL\n')
        (Path('/etc/sudoers.d') / f'xdc-{data.name}').chmod(0o440)
    _add_key(data.name, data.key)
    store.audit('user.create', f"{data.name}{' (sudo)' if data.sudo else ''}")
    return {'ok': True}


class SshdIn(BaseModel):
    password_auth: bool
    root_login: str = Field('prohibit-password', pattern=r'^(yes|no|prohibit-password)$')


@router.post('/access/sshd')
def access_sshd(data: SshdIn):
    """Endurece o SSH num ficheiro próprio (nunca mexe no sshd_config). Recusa se ninguém tiver chave com sudo."""
    system.require_linux()
    sudo = _sudoers() | {'root'}
    files = {} if data.password_auth else _key_files([u for u in sudo if u in _login_users(include_system=True)])
    if files and all(text is None for text in files.values()):
        raise HTTPException(409, CANNOT_SEE)
    if not data.password_auth and not any(_parse_keys(text) for text in files.values()):
        raise HTTPException(400, 'Recusado: nenhum administrador (root ou sudo) tem uma chave SSH. Adiciona uma chave primeiro, senão ficavas sem acesso.')
    previous = SSHD_DROPIN.read_text() if SSHD_DROPIN.exists() else None
    SSHD_DROPIN.parent.mkdir(exist_ok=True)
    SSHD_DROPIN.write_text(f"# Gerido pelo XDC Control\nPasswordAuthentication {'yes' if data.password_auth else 'no'}\nPermitRootLogin {data.root_login}\n")
    try:
        system.run(['sshd', '-t'])
    except RuntimeError as exc:
        SSHD_DROPIN.write_text(previous) if previous is not None else SSHD_DROPIN.unlink(missing_ok=True)
        raise HTTPException(400, f'A configuração SSH ficou inválida e foi revertida: {exc}')
    system.run(['systemctl', 'reload', 'ssh'], check=False) if shutil.which('systemctl') else None
    system.run(['systemctl', 'reload', 'sshd'], check=False) if shutil.which('systemctl') else None
    store.audit('ssh.harden', f"password={'sim' if data.password_auth else 'não'} root={data.root_login}")
    return {'ok': True, 'sshd': _sshd_state()}


# ================================================================ monitor de disponibilidade
class MonitorIn(BaseModel):
    id: str | None = Field(None, pattern=r'^[0-9a-f]{8}$')
    name: str = Field(min_length=1, max_length=80)
    kind: str = Field('http', pattern=r'^(http|tcp)$')
    target: str = Field(min_length=3, max_length=300)
    interval: int = Field(2, ge=1, le=60)
    enabled: bool = True


def monitors():
    return store.setting('ops:uptime', []) or []


def _state():
    return store.setting('ops:uptime_state', {}) or {}


_probe = {'client': None}
_probe_lock = threading.Lock()
DNS_ERRORS = ('name resolution', 'name or service not known', 'nodename nor servname', 'getaddrinfo failed')


def probe_client():
    """Um só cliente HTTP para todas as verificações: criar um por pedido carregava de cada vez os certificados de raiz (memória e CPU
    a mais no serviço do ecrã, que verifica dezenas de sites em paralelo)."""
    with _probe_lock:
        if _probe['client'] is None:
            _probe['client'] = httpx.Client(timeout=8, follow_redirects=True, headers={'User-Agent': 'XDC-Control-Uptime/1'},
                                            limits=httpx.Limits(max_connections=12, max_keepalive_connections=0))
        return _probe['client']


def check_monitor(m):
    started = time.time()
    try:
        if m['kind'] == 'tcp':
            host, _, port = m['target'].rpartition(':')
            with socket.create_connection((host, int(port)), timeout=6):
                pass
            return True, int((time.time() - started) * 1000), ''
        from . import offline
        if offline.switched_off(m['target']):
            return True, 0, 'Desligado no painel'          # desligado por completo de propósito: não responde, não está em baixo
        for attempt in (1, 2):
            try:
                r = probe_client().get(m['target'])
                break
            except httpx.ConnectError as exc:
                # um DNS que perde pedidos (router doméstico) não é o site em baixo: tenta outra vez antes de o dar como falhado
                if attempt == 2 or not any(w in str(exc).lower() for w in DNS_ERRORS):
                    raise
                time.sleep(1.5)
        if r.status_code == 503 and r.headers.get('x-xdc-offline'):
            # de propósito: não é uma falha («Offline no painel» ou «Em desenvolvimento no painel»)
            return True, int((time.time() - started) * 1000), offline.detail_for(m['target'])
        return r.status_code < 500 and r.status_code != 404, int((time.time() - started) * 1000), f'HTTP {r.status_code}'
    except Exception as exc:
        return False, int((time.time() - started) * 1000), str(exc)[:120]


def tick(now=None):
    """Chamado a cada minuto: verifica os monitores em atraso e avisa (email/Telegram) quando um fica em baixo ou volta."""
    now = now or time.time()
    state, changed = _state(), False
    for m in monitors():
        if not m['enabled']:
            continue
        s = state.setdefault(m['id'], {'up': None, 'since': now, 'last': 0, 'fails': 0, 'history': []})
        if now - s['last'] < m['interval'] * 60 - 5:
            continue
        ok, ms, detail = check_monitor(m)
        s['last'], s['latency'], s['detail'] = now, ms, detail
        s['history'] = (s['history'] + [[int(now), 1 if ok else 0, ms]])[-120:]
        s['fails'] = 0 if ok else s['fails'] + 1
        was, down_since = s['up'], s['since']
        if ok and was is not True:
            s['up'], s['since'] = True, now
            if was is False:
                _notify(f"🟢 {m['name']} voltou", f"{m['name']} ({m['target']}) está novamente disponível.", m, True, detail, now - (down_since or now))
        elif not ok and s['fails'] >= 2 and was is not False:
            s['up'], s['since'] = False, now
            _notify(f"🔴 {m['name']} está em baixo", f"{m['name']} ({m['target']}) não responde: {detail}", m, False, detail)
        changed = True
    if changed:
        store.set_setting('ops:uptime_state', state)


def _notify(subject, body, m, up, detail='', down=0):
    try:
        from . import alerts, notify
        cfg = alerts.config()
        if cfg.get('enabled'):
            e = notify.event('uptime.up' if up else 'uptime.down', f"{m['name']} {'voltou' if up else 'está em baixo'}", level='success' if up else 'danger', project=m['name'],
                             fields=[('Endereço', m['target']), ('Esteve em baixo', notify.duration(down) if up and down else ''), ('Resposta', '' if up else detail)],
                             links=[('Abrir', m['target'])])
            alerts.dispatch(subject, body, cfg, 'warning' if up else 'danger', event=e)
    except Exception:
        pass
    store.audit('uptime.alert', subject)


@router.get('/uptime')
def uptime_get():
    state = _state()
    rows = []
    for m in monitors():
        s = state.get(m['id'], {})
        hist = s.get('history', [])
        rows.append({**m, 'up': s.get('up'), 'since': s.get('since'), 'latency': s.get('latency'), 'detail': s.get('detail', ''), 'last': s.get('last'), 'history': hist[-40:],
                     'uptime': round(100 * sum(h[1] for h in hist) / len(hist), 2) if hist else None})
    sites = [{'name': s['name'], 'url': f"https://{s['domain']}"} for s in store.sites() if s.get('domain')]
    return {'monitors': rows, 'suggestions': sites[:20]}


@router.post('/uptime')
def uptime_save(data: MonitorIn):
    target = data.target.strip()
    if data.kind == 'http' and not re.match(r'^https?://[^\s/]+', target):
        raise HTTPException(400, 'O endereço deve começar por http:// ou https://.')
    if data.kind == 'tcp' and not re.fullmatch(r'[A-Za-z0-9.\-]+:\d{1,5}', target):
        raise HTTPException(400, 'Indica host:porta, por exemplo 127.0.0.1:5432.')
    item = {'id': data.id or secrets.token_hex(4), 'name': data.name.strip(), 'kind': data.kind, 'target': target, 'interval': data.interval, 'enabled': data.enabled}
    rows = monitors()
    rows = [item if m['id'] == item['id'] else m for m in rows] if any(m['id'] == item['id'] for m in rows) else rows + [item]
    if len(rows) > 50:
        raise HTTPException(400, 'Máximo de 50 monitores.')
    store.set_setting('ops:uptime', rows)
    store.audit('uptime.save', item['name'])
    return {'ok': True, 'id': item['id']}


@router.delete('/uptime/{monitor_id}')
def uptime_delete(monitor_id: str):
    store.set_setting('ops:uptime', [m for m in monitors() if m['id'] != monitor_id])
    state = _state(); state.pop(monitor_id, None); store.set_setting('ops:uptime_state', state)
    return {'ok': True}


@router.post('/uptime/{monitor_id}/check')
def uptime_check(monitor_id: str):
    m = next((x for x in monitors() if x['id'] == monitor_id), None)
    if not m:
        raise HTTPException(404, 'Monitor não encontrado.')
    ok, ms, detail = check_monitor(m)
    return {'ok': ok, 'latency': ms, 'detail': detail}
