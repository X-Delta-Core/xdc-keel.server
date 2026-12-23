# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:cede57f9817a6904 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Backups de bases de dados: agendados, com retenção, restauro e cópia para fora do servidor.

* Agenda: um ciclo verifica a cada minuto se há backups em atraso e corre-os pela fila de operações.
* Retenção: mantém os N backups mais recentes de cada base de dados.
* Restauro: antes de repor um ficheiro, cria sempre um backup `pre-restore` da base atual.
* Cópia externa: `sftp` (scp com chave SSH e host key verificada) ou `rclone` (S3, Backblaze, Google Drive, etc.)."""
import re
import secrets
import shutil
import subprocess
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import dbexplorer, store, system

router = APIRouter(prefix='/api/backup')
NAME = re.compile(r'[a-zA-Z0-9_][a-zA-Z0-9_-]{0,62}')
FILE = re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,120}\.sql')
DEFAULT = {'enabled': False, 'every_hours': 24, 'at': '03:00', 'keep': 7, 'databases': [], 'remote': {'kind': 'none', 'target': '', 'port': 22, 'key': ''}}


def _core():
    from . import app
    return app


def root():
    path = store.DATA / 'backups'
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def config():
    saved = store.setting('backup:schedule', {}) or {}
    return {**DEFAULT, **saved, 'remote': {**DEFAULT['remote'], **saved.get('remote', {})}}


# ---------------------------------------------------------------- dump / restore
def dump_command(engine, name, container=None, db_user=None):
    # --clean --if-exists: o dump apaga primeiro o que vai recriar, para o restauro funcionar numa base que já tem dados.
    if container:
        if engine == 'PostgreSQL':
            return ['docker', 'exec', container, 'pg_dump', '--clean', '--if-exists', '-U', db_user or 'postgres', '--', name]
        return dbexplorer.container_dump(container, name, '--single-transaction', '--routines', '--events', '--triggers')
    if engine == 'PostgreSQL':
        return ['runuser', '-u', 'postgres', '--', 'pg_dump', '--clean', '--if-exists', '--', name]
    # --routines/--events: sem eles, procedimentos e eventos agendados perdiam-se no restauro
    return [shutil.which('mariadb-dump') or 'mysqldump', '--single-transaction', '--routines', '--events', '--triggers', '--', name]


def restore_command(engine, name, container=None, db_user=None):
    # -1: uma só transação; se algo falhar a base fica como estava, nunca a meio.
    if container:
        if engine == 'PostgreSQL':
            return ['docker', 'exec', '-i', container, 'psql', '-X', '-q', '-1', '-v', 'ON_ERROR_STOP=1', '-U', db_user or 'postgres', '-d', name]
        return dbexplorer.container_restore(container, name)
    if engine == 'PostgreSQL':
        return ['runuser', '-u', 'postgres', '--', 'psql', '-X', '-q', '-1', '-v', 'ON_ERROR_STOP=1', '-d', name]
    return [shutil.which('mariadb') or 'mysql', '-D', name]


def dump(engine, name, container=None, db_user=None, prefix=None, log=print):
    if not NAME.fullmatch(name):
        raise ValueError('Nome de base de dados não suportado para backup.')
    filename = root() / f"{prefix or name}-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}.sql"
    partial = filename.with_suffix('.partial')
    try:
        with partial.open('wb') as file:
            result = subprocess.run(dump_command(engine, name, container, db_user), stdout=file, stderr=subprocess.PIPE, timeout=1800)
        if result.returncode:
            raise RuntimeError(result.stderr.decode(errors='replace')[-4000:])
        partial.chmod(0o600)
        partial.replace(filename)
    finally:
        partial.unlink(missing_ok=True)
    log('Backup concluído: ' + filename.name)
    return filename


def restore(path: Path, engine, name, container=None, db_user=None, log=print):
    if not NAME.fullmatch(name):
        raise ValueError('Nome de base de dados inválido.')
    log('A criar backup de segurança antes de repor…')
    dump(engine, name, container, db_user, prefix=f'{name}-pre-restore', log=log)
    with path.open('rb') as file:
        result = subprocess.run(restore_command(engine, name, container, db_user), stdin=file, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3600)
    if result.returncode:
        raise RuntimeError('O restauro falhou: ' + result.stderr.decode(errors='replace')[-3000:] + '\nO backup de segurança ficou guardado.')
    log(f'Base de dados {name} reposta a partir de {path.name}.')


def apply_retention(keep, log=print):
    groups = {}
    for p in sorted(root().glob('*.sql'), key=lambda p: p.stat().st_mtime, reverse=True):
        if '-pre-restore-' in p.name:
            continue
        groups.setdefault(re.sub(r'-\d{8}-\d{6}-[0-9a-f]{6}\.sql$', '', p.name), []).append(p)
    removed = 0
    for files in groups.values():
        for old in files[max(1, keep):]:
            old.unlink(missing_ok=True)
            removed += 1
    if removed:
        log(f'Retenção: {removed} backup(s) antigos removidos.')


# ---------------------------------------------------------------- offsite
def remote_command(remote, path: Path):
    """Constrói o comando de cópia (lista de argumentos, sem shell)."""
    kind, target = remote.get('kind'), (remote.get('target') or '').strip()
    if kind == 'rclone':
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,40}:[A-Za-z0-9_./ -]{0,200}', target):
            raise ValueError('Destino rclone no formato remoto:pasta (ex.: b2:backups/xdc).')
        return ['rclone', 'copyto', str(path), target.rstrip('/') + '/' + path.name]
    if kind == 'sftp':
        if not re.fullmatch(r'[A-Za-z0-9_.-]{1,32}@[A-Za-z0-9.-]{1,253}:[A-Za-z0-9_./~-]{0,200}', target):
            raise ValueError('Destino SFTP no formato utilizador@servidor:/pasta.')
        key = remote.get('key') or ''
        if not re.fullmatch(r'/[A-Za-z0-9_./-]{1,200}', key):
            raise ValueError('Indica o caminho absoluto da chave privada SSH.')
        return ['scp', '-q', '-i', key, '-P', str(int(remote.get('port') or 22)), '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', str(path), target.rstrip('/') + '/' + path.name]
    raise ValueError('Cópia externa desativada.')


def upload(path: Path, remote, log=print):
    command = remote_command(remote, path)
    if not shutil.which(command[0]):
        raise RuntimeError(f'{command[0]} não está instalado neste servidor.')
    result = subprocess.run(command, capture_output=True, timeout=1800)
    if result.returncode:
        raise RuntimeError('Cópia externa falhou: ' + (result.stderr or result.stdout).decode(errors='replace')[-2000:])
    log(f'Cópia externa concluída: {path.name}')


def run_scheduled(log=print):
    cfg = config()
    targets = [d for d in system.databases() if not cfg['databases'] or f"{d['engine']}:{d['name']}" in cfg['databases']]
    made, failed = [], []
    for d in targets:
        if not NAME.fullmatch(d.get('name', '')):
            if d.get('name'):
                failed.append(f"{d['name']} (nome não suportado)")
                log(f"Falhou {d['name']}: nome de base de dados não suportado para backup.")
            continue
        try:
            made.append(dump(d['engine'], d['name'], d.get('container'), d.get('user'), log=log))
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            log(f"Falhou {d['name']}: {exc}")
            failed.append(d['name'])
    unsent = []
    if cfg['remote']['kind'] != 'none':
        for path in made:
            try:
                upload(path, cfg['remote'], log)
            except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
                log(str(exc))
                unsent.append(path.name)
    apply_retention(cfg['keep'], log)
    store.set_setting('backup:last', {'time': time.time(), 'count': len(made), 'failed': failed, 'unsent': len(unsent)})
    # uma cópia a meias não é uma cópia feita: a operação fica «falhada» e gera alerta, com o que se conseguiu já guardado
    problems = ([f"sem cópia: {', '.join(failed)}"] if failed else []) + ([f'{len(unsent)} cópia(s) não foram para fora do servidor'] if unsent else [])
    if targets and not made:
        raise RuntimeError('Nenhum backup foi criado. Consulta o log da operação.')
    if problems:
        raise RuntimeError(f"Backup incompleto ({len(made)} de {len(made) + len(failed)} bases): {'; '.join(problems)}.")
    return len(made)


def due(cfg, last, now=None):
    """Há um backup em atraso? Respeita o intervalo e, para intervalos de 24 h ou mais, a hora do dia."""
    if not cfg['enabled']:
        return False
    now = now or time.time()
    gap = cfg['every_hours'] * 3600
    last_time = (last or {}).get('time', 0)
    if now - last_time < gap - 60:
        return False
    if cfg['every_hours'] >= 24 and last_time:
        hh, mm = (int(x) for x in cfg['at'].split(':'))
        local = time.localtime(now)
        return (local.tm_hour, local.tm_min) >= (hh, mm)
    return True


def tick():
    """Chamado pelo ciclo de fundo; enfileira o backup se estiver em atraso."""
    if not system.LINUX or not due(config(), store.setting('backup:last')):
        return False
    try:
        _core().enqueue('database.backup.scheduled', run_scheduled)
    except Exception:
        return False          # fila cheia: fica por fazer e volta a tentar no próximo ciclo, em vez de se dar por feito
    store.set_setting('backup:last', {'time': time.time(), 'count': 0, 'queued': True})
    return True


# ---------------------------------------------------------------- API
class RemoteIn(BaseModel):
    kind: str = 'none'
    target: str = Field('', max_length=300)
    port: int = Field(22, ge=1, le=65535)
    key: str = Field('', max_length=300)


class ScheduleIn(BaseModel):
    enabled: bool = False
    every_hours: int = Field(24, ge=1, le=168)
    at: str = Field('03:00', pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    keep: int = Field(7, ge=1, le=90)
    databases: list[str] = []
    remote: RemoteIn = RemoteIn()


@router.get('/schedule')
def schedule_get():
    return {**config(), 'last': store.setting('backup:last'), 'tools': {t: bool(shutil.which(t)) for t in ('rclone', 'scp', 'pg_dump', 'mariadb-dump', 'mysqldump')},
            'files': [{'name': p.name, 'size': p.stat().st_size, 'created': p.stat().st_mtime} for p in sorted(root().glob('*.sql'), key=lambda p: p.stat().st_mtime, reverse=True)][:200]}


@router.post('/schedule')
def schedule_set(data: ScheduleIn):
    if data.remote.kind not in {'none', 'sftp', 'rclone'}:
        raise HTTPException(400, 'Tipo de cópia externa inválido.')
    if data.remote.kind != 'none':
        try:
            remote_command(data.remote.model_dump(), Path('x.sql'))
        except ValueError as exc:
            raise HTTPException(400, str(exc))
    store.set_setting('backup:schedule', data.model_dump())
    store.audit('backup.schedule', f"{'ativa' if data.enabled else 'desativada'} · {data.every_hours} h · reter {data.keep}")
    return schedule_get()


@router.post('/run')
def run_now():
    system.require_linux()
    return _core().enqueue('database.backup.all', run_scheduled)


def _file(name):
    if not FILE.fullmatch(name) or not (root() / name).is_file():
        raise HTTPException(404, 'Backup não encontrado.')
    return root() / name


class RestoreIn(BaseModel):
    engine: str
    database: str
    container: str | None = None
    confirm: str


@router.post('/files/{name}/restore')
def file_restore(name: str, data: RestoreIn):
    system.require_linux()
    path = _file(name)
    if data.confirm != data.database:
        raise HTTPException(400, 'Escreve o nome da base de dados para confirmar o restauro.')
    found = next((d for d in system.databases() if d.get('name') == data.database and d['engine'] == data.engine and d.get('container') == data.container), None)
    if not found:
        raise HTTPException(404, 'Base de dados não encontrada.')
    return _core().enqueue(f'database.restore.{data.database}', lambda log: restore(path, data.engine, data.database, data.container, found.get('user'), log))


@router.post('/files/{name}/upload')
def file_upload(name: str):
    path, remote = _file(name), config()['remote']
    if remote['kind'] == 'none':
        raise HTTPException(409, 'Configura primeiro a cópia externa.')
    return _core().enqueue('database.backup.upload', lambda log: upload(path, remote, log))


@router.delete('/files/{name}')
def file_delete(name: str):
    _file(name).unlink()
    store.audit('backup.deleted', name)
    return {'ok': True}
