# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:212d64ea8f481a6e - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Cópias de segurança do servidor, em tarefas independentes e para vários destinos (local, servidor remoto e nuvem).

Motor: `restic` — só envia o que mudou (deduplicação), comprime, cifra tudo antes de sair do servidor e permite
voltar a qualquer data. A nuvem é alcançada através do `rclone` (Google Drive, Dropbox, OneDrive, S3, Backblaze,
Nextcloud/WebDAV, SFTP e qualquer outro serviço que o rclone conheça).

Uma TAREFA diz o que copiar (bases de dados, painel, sites, Nginx, volumes, pastas), quando (de X em X horas, todos os dias,
todas as semanas ou todos os meses), para que destinos e quanto tempo guardar. Há quantas tarefas fizer falta: por exemplo as
bases de dados todos os dias e os sites uma vez por semana, cada uma para o disco e para a nuvem ao mesmo tempo.

Velocidade e segurança: os dumps das bases de dados e o envio para cada destino correm em paralelo; o `restic` corre fora do
limite de memória do serviço do painel (num «scope» do systemd, com prioridade baixa); a limpeza (prune), que é a parte lenta,
só corre de tempos a tempos; o destino é verificado antes de copiar (pasta, escrita e espaço) e as falhas de rede repetem-se."""
import configparser
import io
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import backups, store, system

router = APIRouter(prefix='/api/backup/center')

ID = re.compile(r'[0-9a-f]{8}')
SNAP = re.compile(r'[0-9a-f]{8,64}')
KINDS = ('local', 'drive', 'dropbox', 'onedrive', 'box', 'mega', 's3', 'b2', 'webdav', 'sftp', 'custom')
CATEGORIES = {'local': 'local', 'sftp': 'remote', 'webdav': 'remote'}      # tudo o resto é nuvem
EXCLUDES = ('node_modules', '.cache', '__pycache__', '.npm', '.venv', 'vendor/bundle', '*.tmp', '*.partial', '*.sock', '.Trash-*', 'lost+found')
EVERY = ('hours', 'hourly', 'daily', 'weekly', 'monthly')
PRUNE_EVERY = 7 * 86400          # a limpeza reescreve ficheiros no destino: uma vez por semana chega
READY_FOR = 12 * 3600            # um destino que já abriu bem não precisa de ser reaberto a cada cópia
MIN_FREE = 512 * 1024 * 1024
DEFAULT = {'enabled': False, 'every': 'daily', 'hours': 6, 'at': '03:00', 'weekday': 6, 'day': 1,
           'include': {'databases': True, 'panel': True, 'sites': True, 'web': True, 'volumes': False, 'paths': []},
           'keep': {'daily': 7, 'weekly': 4, 'monthly': 6}, 'destinations': []}
_busy = threading.Lock()
_scope = {'ok': True}
_version = {}


def _core():
    from . import app
    return app


def category(kind):
    return CATEGORIES.get(kind, 'cloud')


# ---------------------------------------------------------------- tarefas, destinos e estado
def normalize(task):
    out = {**DEFAULT, **task}
    out['include'] = {**DEFAULT['include'], **(task.get('include') or {})}
    out['keep'] = {**DEFAULT['keep'], **(task.get('keep') or {})}
    out['destinations'] = list(task.get('destinations') or [])
    out['name'] = (task.get('name') or 'Cópia').strip()[:60] or 'Cópia'
    out['tag'] = task.get('tag') or ('xdc' if task.get('id') == 'main' else 'xdc-' + str(task.get('id', 'x')))
    return out


def tasks():
    """As tarefas guardadas. Quem vem da versão com uma só agenda recebe a tarefa «Cópia completa», com as mesmas opções,
    todos os destinos e o mesmo histórico (as cópias antigas continuam a ser reconhecidas e limpas pela etiqueta «xdc»)."""
    saved = store.setting('backup:tasks')
    if saved is not None:
        return [normalize(t) for t in saved]
    legacy = store.setting('backup:plan')
    if not legacy:
        return []
    main = normalize({**legacy, 'id': 'main', 'name': 'Cópia completa', 'tag': 'xdc', 'destinations': [d['id'] for d in destinations() if d.get('enabled', True)]})
    store.set_setting('backup:tasks', [main])
    current = state()
    carry = {k: current[k] for k in ('last_attempt', 'last_ok', 'armed', 'ok', 'failed_databases') if k in current}
    if carry:
        current.setdefault('tasks', {})['main'] = carry
        store.set_setting('backup:state', current)
    return [main]


def task(task_id):
    found = next((t for t in tasks() if t['id'] == task_id), None)
    if not found:
        raise HTTPException(404, 'Tarefa não encontrada.')
    return found


def destinations():
    return store.setting('backup:destinations', []) or []


def state():
    return store.setting('backup:state', {}) or {}


def destination(dest_id):
    found = next((d for d in destinations() if d['id'] == dest_id), None)
    if not found:
        raise HTTPException(404, 'Destino não encontrado.')
    return found


def task_destinations(t, only=None):
    wanted = [d for d in destinations() if d['id'] in t['destinations'] and d.get('enabled', True)]
    return [d for d in wanted if only is None or d['id'] == only]


# ---------------------------------------------------------------- chave e ferramentas
def key():
    value = store.setting('backup:key')
    if not value:
        value = '-'.join(secrets.token_hex(3) for _ in range(5))
        store.set_setting('backup:key', value)
    return value


def tools():
    return {name: bool(shutil.which(name)) for name in ('restic', 'rclone')}


def rclone_config():
    return store.DATA / 'rclone.conf'


def environment(dest):
    cache = store.DATA / 'cache'
    cache.mkdir(mode=0o700, exist_ok=True)
    # GOGC/GOMEMLIMIT: o restic é feito em Go e, sem teto, deixa a memória crescer; assim fica dentro do orçamento do servidor.
    return {**os.environ, 'RESTIC_REPOSITORY': repository(dest), 'RESTIC_PASSWORD': key(), 'RCLONE_CONFIG': str(rclone_config()),
            'XDG_CACHE_HOME': str(cache), 'RESTIC_PROGRESS_FPS': '0.1', 'GOGC': '60', 'GOMEMLIMIT': '400MiB'}


def repository(dest):
    if dest['kind'] == 'local':
        return str(Path(dest['path']) / 'xdc-backups')
    return f"rclone:xdc{dest['id']}:{dest.get('folder') or 'xdc-backups'}"


def execute(args, env=None, timeout=3600, stdin=None, on_line=None):
    """Ponto único de execução (sem shell); os testes substituem-no. Com `on_line` lê a saída à medida que sai (progresso)."""
    try:
        if on_line is None:
            result = subprocess.run(args, env=env, input=stdin, capture_output=True, timeout=timeout)
            return result.returncode, result.stdout.decode(errors='replace'), result.stderr.decode(errors='replace')
        proc = subprocess.Popen(args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as exc:
        raise RuntimeError(f'Não foi possível executar {args[0]}: {exc}')
    except subprocess.TimeoutExpired:
        raise RuntimeError(f'{args[0]} excedeu o tempo limite.')
    errors, expired = [], []
    reader = threading.Thread(target=lambda: errors.append(proc.stderr.read()), daemon=True)
    reader.start()
    timer = threading.Timer(timeout, lambda: (expired.append(1), proc.kill()))
    timer.start()
    kept = []
    try:
        for raw in proc.stdout:
            line = raw.decode(errors='replace').rstrip()
            if not on_line(line):
                kept.append(line)
        proc.wait()
    finally:
        timer.cancel()
    reader.join(5)
    if expired:
        raise RuntimeError(f'{args[0]} excedeu o tempo limite.')
    return proc.returncode, '\n'.join(kept), (errors[0] if errors else b'').decode(errors='replace')


def restic_version():
    if 'v' not in _version:
        code, out, _ = execute(['restic', 'version'], dict(os.environ), 20)
        found = re.search(r'restic (\d+)\.(\d+)', out) if code == 0 else None
        _version['v'] = (int(found[1]), int(found[2])) if found else (0, 0)
    return _version['v']


def speed_options(dest):
    """Opções que aceleram o envio. Só as que esta versão do restic conhece; se alguma falhar, repete-se sem elas."""
    version, options = restic_version(), []
    if version >= (0, 14):
        options += ['--pack-size', '64' if category(dest['kind']) == 'cloud' else '32']
    if version >= (0, 15) and category(dest['kind']) != 'local':
        options += ['-o', 'rclone.connections=8']
    return options


RCLONE_WAIT = '5m'


def remote_options(dest):
    """Tempo que o restic espera pela primeira resposta do rclone. O valor de origem (1 min) não chega quando o Google Drive
    demora a listar uma pasta grande: a cópia falhava com «Client.Timeout exceeded while awaiting headers» sem nada estar avariado."""
    if dest.get('kind') == 'local' or restic_version() < (0, 14):
        return []
    return ['-o', f'rclone.timeout={RCLONE_WAIT}']


def scoped(args):
    """O restic corre à parte do serviço do painel: não herda o seu limite de memória (que o deixava lento) e leva prioridade baixa."""
    if _scope['ok'] and system.LINUX and shutil.which('systemd-run') and hasattr(os, 'geteuid') and os.geteuid() == 0:
        return ['systemd-run', '--scope', '--quiet', '--collect', '-p', 'MemoryHigh=640M', '-p', 'MemoryMax=800M', '-p', 'CPUWeight=40', '-p', 'IOWeight=40', '--', 'nice', '-n', '10', *args]
    return args


def friendly(text):
    """Põe em português o que costuma correr mal, antes do texto técnico."""
    low = (text or '').lower()
    hints = (
        (('no space left', 'disk quota', 'enospc'), 'Sem espaço no destino ou no disco do servidor.'),
        (('read-only file system', 'erofs'), 'O disco do destino está só de leitura (verifica se foi montado corretamente).'),
        (('permission denied', 'operation not permitted', 'eacces'), 'Sem permissão para escrever na pasta do destino.'),
        (('not a mountpoint', 'no such file or directory'), 'A pasta do destino não existe ou o disco não está montado.'),
        (('invalid_grant', 'token expired', 'unauthorized_client', '401 unauthorized'), 'A autorização da conta expirou: volta a ligar o destino.'),
        (('quota', 'storagequotaexceeded', 'rate limit', 'ratelimit', '429'), 'A conta de nuvem atingiu o limite de espaço ou de pedidos.'),
        (('connection reset', 'i/o timeout', 'no such host', 'network is unreachable', 'timeout', 'tls'), 'Falha de rede a falar com o destino.'),
        (('wrong password', 'no key found'), 'O destino foi criado com outra chave de recuperação.'),
    )
    for words, hint in hints:
        if any(w in low for w in words):
            return hint + ' ' + (text or '').strip()[-500:]
    return (text or '').strip()[-900:]


NETWORK_ERRORS = ('connection reset', 'i/o timeout', 'no such host', 'network is unreachable', 'client.timeout', 'context deadline exceeded', 'tls handshake', 'temporary failure')
RETRY_WAIT = 20


def restic(dest, *args, timeout=3600, on_line=None, fast=False):
    command = ['restic', *remote_options(dest), *(speed_options(dest) if fast else []), *args]
    network_tries = 0
    for attempt in range(6):
        code, out, err = execute(scoped(command), environment(dest), timeout, on_line=on_line) if on_line else execute(scoped(command), environment(dest), timeout)
        text = (err or out).lower()
        if code and ('transient scope' in text or 'failed to connect to bus' in text) and _scope['ok']:
            _scope['ok'] = False                    # sem systemd-run utilizável: corre diretamente, como antes
            continue
        if code and command[1] != args[0] and any(w in text for w in ('unknown flag', 'unknown option', 'unknown shorthand', 'unknown extended option')):
            command = ['restic', *args]             # esta versão não conhece as opções extra
            continue
        if code not in (0, 3) and dest.get('kind') != 'local' and network_tries < 2 and any(w in text for w in NETWORK_ERRORS):
            network_tries += 1                      # a nuvem demorou a responder (ligação lenta): espera e repete, em vez de falhar a cópia
            time.sleep(RETRY_WAIT)
            continue
        break
    # 3 = cópia criada, mas algum ficheiro não pôde ser lido
    if code not in (0, 3):
        raise RuntimeError(f'restic {args[0]}: ' + friendly(err or out))
    return out


# ---------------------------------------------------------------- verificar o destino antes de copiar
def mount_of(path):
    """Sistema de ficheiros em que a pasta vive (para avisar de FAT/NTFS, que não guardam permissões Linux)."""
    best = ('', '')
    try:
        for line in Path('/proc/mounts').read_text().splitlines():
            parts = line.split()
            if len(parts) >= 3 and (path == parts[1] or path.startswith(parts[1].rstrip('/') + '/')) and len(parts[1]) >= len(best[0]):
                best = (parts[1], parts[2])
    except OSError:
        pass
    return best


def check_mounted(dest):
    """Um disco externo desligado deixa a pasta vazia no disco do sistema: nunca copiar para lá sem avisar."""
    if dest['kind'] != 'local':
        return
    mount = dest.get('mount')
    if mount and mount != '/' and system.LINUX and not os.path.ismount(mount):
        raise RuntimeError(f'O disco montado em {mount} não está ligado. Liga-o e monta-o antes de copiar.')


def prepare_local(dest, log):
    """Cria a pasta, prova que se consegue escrever e confirma o espaço: os erros de «não consigo criar pastas» aparecem aqui, claros."""
    check_mounted(dest)
    target = Path(dest['path'])
    try:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / '.xdc-write-test'
        with probe.open('wb') as handle:
            handle.write(b'xdc')
            handle.flush()
            os.fsync(handle.fileno())
        probe.unlink()
    except PermissionError:
        raise RuntimeError(f'Sem permissão para escrever em {target}. Se for um disco externo, monta-o com as permissões certas (ou usa uma pasta em /mnt ou /srv).')
    except OSError as exc:
        raise RuntimeError(f'Não consegui criar ou escrever em {target}: {friendly(str(exc))}')
    try:
        free = shutil.disk_usage(target).free
    except OSError:
        free = None
    if free is not None and free < MIN_FREE:
        raise RuntimeError(f'Só há {_size(free)} livres em {target}: liberta espaço (mínimo 512 MB) antes de copiar.')
    fstype = mount_of(str(target.resolve()))[1]
    if fstype in ('vfat', 'exfat', 'ntfs', 'ntfs3', 'fuseblk', 'msdos'):
        log(f'Aviso: {target} está em {fstype}, que não guarda permissões Linux. Funciona, mas um disco ext4 é mais rápido e fiável.')


def ensure_repository(dest, log, force=False):
    ready = state().get('ready', {})
    if dest['kind'] == 'local':
        prepare_local(dest, log)
    if not force and time.time() - ready.get(dest['id'], 0) < READY_FOR:
        return
    code, out, err = 1, '', ''
    for attempt in range(3):
        code, out, err = execute(scoped(['restic', *remote_options(dest), 'cat', 'config']), environment(dest), 600)
        text = (err or out).lower()
        if code and remote_options(dest) and 'unknown extended option' in text:
            code, out, err = execute(scoped(['restic', 'cat', 'config']), environment(dest), 600)
            text = (err or out).lower()
        # a nuvem demorou a responder: antes desistia logo à primeira e a tarefa inteira falhava
        if code == 0 or dest.get('kind') == 'local' or attempt == 2 or not any(w in text for w in NETWORK_ERRORS):
            break
        log(f"  «{dest['name']}» demorou a responder. Nova tentativa em {RETRY_WAIT * (attempt + 1)} s…")
        time.sleep(RETRY_WAIT * (attempt + 1))
    if code == 0:
        _remember(dest['id'], 'ready')
        return
    text = (err or out).lower()
    if 'wrong password' in text or 'no key found' in text:
        raise RuntimeError('Este destino já tem cópias feitas com outra chave. Importa a chave de recuperação dessas cópias.')
    if not any(sign in text for sign in ('is there a repository', 'unable to open config', 'does not exist', 'not found')):
        raise RuntimeError('Não foi possível aceder ao destino: ' + friendly(err or out))
    log(f"A preparar o destino «{dest['name']}» pela primeira vez…")
    restic(dest, 'init', timeout=600)
    _remember(dest['id'], 'ready')


_write = threading.Lock()


def _remember(dest_id, bucket, value=None):
    with _write:
        current = state()
        current.setdefault(bucket, {})[dest_id] = value if value is not None else time.time()
        store.set_setting('backup:state', current)


def _forget_ready(dest_id):
    with _write:
        current = state()
        current.get('ready', {}).pop(dest_id, None)
        store.set_setting('backup:state', current)


# ---------------------------------------------------------------- o que entra na cópia
def staging(task_id='main'):
    return store.DATA / 'backup-staging' / _safe_name(task_id)


def _safe_name(value):
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', value)[:80]


VIRTUAL_SCHEMAS = {'information_schema', 'performance_schema'}


def dump_databases(folder, log):
    """Nomes estáveis e SQL sem compressão (o restic só guarda as linhas que mudaram). Vários dumps ao mesmo tempo."""
    folder.mkdir(parents=True, exist_ok=True)
    listed = system.databases() if system.LINUX else []
    # information_schema e performance_schema são vistas do próprio motor (não têm dados para guardar nem se conseguem repor)
    rows = [d for d in listed if backups.NAME.fullmatch(d.get('name', '')) and d.get('name') not in VIRTUAL_SCHEMAS]
    # um motor que não respondeu não pode passar por «0 bases copiadas»: a cópia tem de terminar com erro
    unreachable = [f"{d['engine']}{' (' + str(d['instance']) + ')' if d.get('instance') else ''}" for d in listed if d.get('error')]
    for d in listed:
        if d.get('error'):
            log(f"✗ {d['engine']}: não foi possível listar as bases de dados: {friendly(str(d['error']))}")

    def one(d):
        name = d['name']
        engine = 'postgres' if d['engine'] == 'PostgreSQL' else 'mariadb'
        file = folder / f"{engine}--{_safe_name(d.get('instance') or 'host')}--{name}.sql"
        try:
            with file.open('wb') as handle:
                result = subprocess.run(backups.dump_command(d['engine'], name, d.get('container'), d.get('user')), stdout=handle, stderr=subprocess.PIPE, timeout=1800)
            if result.returncode:
                raise RuntimeError(result.stderr.decode(errors='replace').strip()[-600:])
            return file.name, None
        except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            file.unlink(missing_ok=True)
            log(f'✗ Base de dados {name}: {friendly(str(exc))}')
            return None, name
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(one, rows))
    made = [m for m, _ in results if m]
    failed = [f for _, f in results if f] + unreachable
    log(f'Bases de dados copiadas: {len(made)}' + (f' · falharam: {", ".join(failed)}' if failed else ''))
    return made, failed


def copy_panel(folder, log):
    folder.mkdir(parents=True, exist_ok=True)
    source, target = sqlite3.connect(store.DATA / 'panel.sqlite'), sqlite3.connect(folder / 'panel.sqlite')
    try:
        source.backup(target)   # cópia consistente mesmo com o painel a escrever
        target.execute('DELETE FROM sessions')
        target.execute('DELETE FROM metrics')
        target.commit()
    finally:
        source.close()
        target.close()
    for extra in (store.DATA / 'secret.key', rclone_config(), Path('/etc/xdc-panel/panel.env')):
        if extra.is_file():
            shutil.copy2(extra, folder / extra.name)
    log('Configuração e chaves do painel copiadas.')


def volume_paths():
    if not (system.LINUX and shutil.which('docker')):
        return []
    names = system.run(['docker', 'volume', 'ls', '-q'], check=False).split()
    if not names:
        return []
    return system.run(['docker', 'volume', 'inspect', '--format', '{{.Mountpoint}}', *names[:200]], check=False).split()


def file_paths(include):
    paths = []
    if include['sites']:
        paths += [os.environ.get(k, d) for k, d in (('XDC_SITES', '/srv/xdc/sites'), ('XDC_APIS', '/srv/xdc/apis'), ('XDC_WWW', '/srv/xdc/www'), ('XDC_STACKS', '/srv/xdc/stacks'))]
    if include['web']:
        paths += ['/etc/nginx', '/etc/letsencrypt', '/etc/cron.d']
    if include['volumes']:
        paths += volume_paths()
    paths += include.get('paths', [])
    seen = []
    for p in paths:
        if p and os.path.exists(p) and p not in seen:
            seen.append(p)
    return seen


def prepare(t, log):
    """Prepara só o que esta tarefa leva: dumps e cópia do painel numa pasta própria da tarefa, mais as pastas escolhidas."""
    include, folder = t['include'], staging(t['id'])
    shutil.rmtree(folder, ignore_errors=True)
    failed, paths = [], []
    try:
        folder.mkdir(mode=0o700, parents=True)
        if include['databases']:
            failed = dump_databases(folder / 'databases', log)[1]
        if include['panel']:
            copy_panel(folder / 'panel', log)
    except OSError as exc:
        raise RuntimeError(f'Não consegui preparar a cópia em {folder}: {friendly(str(exc))}')
    if include['databases'] or include['panel']:
        paths.append(str(folder))
    paths += file_paths(include)
    if not paths:
        raise RuntimeError('Esta tarefa não tem nada para copiar. Escolhe o que incluir.')
    return paths, failed


# ---------------------------------------------------------------- execução
def summary(output):
    for line in reversed(output.splitlines()):
        try:
            data = json.loads(line)
        except ValueError:
            continue
        if data.get('message_type') == 'summary':
            return data
    return {}


def progress(log, label):
    """Escreve no registo, de 20 em 20 segundos, quanto já foi analisado; as outras linhas ficam para o resumo final."""
    last = [0.0]

    def handle(line):
        if line.startswith('{') and '"message_type":"status"' in line.replace(' ', ''):
            if time.time() - last[0] > 20:
                last[0] = time.time()
                try:
                    s = json.loads(line)
                    log(f"  {label}: {round(100 * float(s.get('percent_done', 0)))}% · {s.get('files_done', 0)} ficheiros · {_size(s.get('bytes_done'))}")
                except (ValueError, TypeError):
                    pass
            return True
        return False
    return handle


def copy_to(t, dest, paths, log):
    """Uma tarefa num destino: verifica, envia (repete se a rede falhar), apaga o que passou do prazo e, de vez em quando, limpa."""
    started = time.time()
    ensure_repository(dest, log)
    log(f"A enviar para «{dest['name']}»…")
    restic(dest, 'unlock', timeout=300)
    excludes = [x for pattern in EXCLUDES for x in ('--exclude', pattern)]
    own = ['--exclude', str(store.DATA / 'cache'), '--exclude', str(store.DATA / 'backups'), '--exclude', str(store.DATA / 'restores')]
    if dest['kind'] == 'local':
        own += ['--exclude', repository(dest)]
    attempts = 1 if dest['kind'] == 'local' else 3
    for attempt in range(1, attempts + 1):
        try:
            out = restic(dest, 'backup', '--json', '--tag', t['tag'], '--exclude-caches', '--exclude-if-present', '.nobackup', *excludes, *own, *paths,
                         timeout=8 * 3600, on_line=progress(log, dest['name']), fast=True)
            break
        except RuntimeError as exc:
            if attempt == attempts or not any(w in str(exc).lower() for w in ('rede', 'timeout', 'connection', 'reset', 'tls', '429', 'rate limit', 'temporar')):
                _forget_ready(dest['id'])
                raise
            wait = 20 * attempt
            log(f"  «{dest['name']}»: falhou ({str(exc)[:120]}). Nova tentativa em {wait} s ({attempt}/{attempts - 1})…")
            time.sleep(wait)
    done = summary(out)
    forget_space(dest['id'])
    log(f"✓ «{dest['name']}»: {done.get('total_files_processed', '?')} ficheiros, {_size(done.get('total_bytes_processed'))} analisados, só {_size(done.get('data_added'))} novos.")
    keep = t['keep']
    restic(dest, 'forget', '--tag', t['tag'], '--group-by', 'host,tags',
           '--keep-daily', str(keep['daily']), '--keep-weekly', str(keep['weekly']), '--keep-monthly', str(keep['monthly']), '--keep-last', '3', timeout=3600)
    if time.time() - state().get('prune', {}).get(dest['id'], 0) > PRUNE_EVERY:
        log(f"A limpar «{dest['name']}» (uma vez por semana)…")
        restic(dest, 'prune', '--max-unused', '10%', timeout=4 * 3600)
        _remember(dest['id'], 'prune')
    return {'snapshot': (done.get('snapshot_id') or '')[:8], 'size': done.get('total_bytes_processed'), 'added': done.get('data_added'),
            'files': done.get('total_files_processed'), 'seconds': round(time.time() - started, 1)}


def _size(n):
    if n is None:
        return '?'
    n = float(n)
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if n < 1024 or unit == 'TB':
            return f'{n:.1f} {unit}'
        n /= 1024


def run_task(t, log=print, only=None):
    """Executa uma tarefa. Devolve True se tudo correu bem em todos os destinos."""
    targets = task_destinations(t, only)
    if not targets:
        raise RuntimeError(f"A tarefa «{t['name']}» não tem nenhum destino ativo.")
    started = time.time()
    results, failed_db, paths = {}, [], []
    log(f"▶ Tarefa «{t['name']}» → {', '.join(d['name'] for d in targets)}")
    try:
        paths, failed_db = prepare(t, log)

        def one(dest):
            def say(message):
                log(message if len(targets) == 1 else f"[{dest['name']}] {message}")
            try:
                return dest['id'], {'time': time.time(), 'ok': True, **copy_to(t, dest, paths, say)}
            except (RuntimeError, OSError) as exc:
                log(f"✗ «{dest['name']}»: {exc}")
                return dest['id'], {'time': time.time(), 'ok': False, 'error': str(exc)[:600]}
        # um destino lento (nuvem) não faz esperar o outro (disco)
        with ThreadPoolExecutor(max_workers=min(3, len(targets))) as pool:
            results = dict(pool.map(one, targets))
    except RuntimeError as exc:
        log(f'✗ {exc}')
        results = {d['id']: {'time': time.time(), 'ok': False, 'error': str(exc)[:600]} for d in targets}
    finally:
        shutil.rmtree(staging(t['id']), ignore_errors=True)   # os dumps em claro não ficam no disco
        good = bool(results) and all(r['ok'] for r in results.values()) and not failed_db
        with _write:
            current = state()
            mine = current.setdefault('tasks', {}).setdefault(t['id'], {})
            mine.update(last_attempt=started, ok=good, failed_databases=failed_db, seconds=round(time.time() - started, 1), runs={**mine.get('runs', {}), **results})
            if any(r['ok'] for r in results.values()):
                mine['last_ok'] = started
            current['destinations'] = {**current.get('destinations', {}), **results}
            current.update(last_attempt=started, ok=good)        # resumo global (ecrã do servidor e avisos)
            if any(r['ok'] for r in results.values()):
                current['last_ok'] = started
            store.set_setting('backup:state', current)
        if not good:
            _warn(t, results, failed_db)
    log(f"{'✓' if good else '✗'} «{t['name']}» {'concluída' if good else 'terminou com falhas'} em {int(time.time() - started)} s.")
    return good


def run(log=print, only=None, task_id=None):
    """Corre uma tarefa (ou todas as ativas, uma a seguir à outra). Levanta erro se alguma falhar."""
    if not tools()['restic']:
        raise RuntimeError('O restic não está instalado. Instala-o em Definições → Backups.')
    chosen = [task(task_id)] if task_id else [t for t in tasks() if t['enabled']]
    if not chosen:
        raise RuntimeError('Não há nenhuma tarefa de cópia. Cria uma tarefa e escolhe os destinos.')
    if not _busy.acquire(blocking=False):
        raise RuntimeError('Já há uma cópia de segurança a correr.')
    try:
        outcomes = [run_task(t, log, only) for t in chosen]
    finally:
        _busy.release()
    if not all(outcomes):
        raise RuntimeError('A cópia de segurança terminou com falhas. Consulta o registo acima.')


def _warn(t, results, failed_db):
    try:
        from . import alerts, notify
        cfg = alerts.config()
        if cfg.get('enabled'):
            bad = [r.get('error', '') for r in results.values() if not r['ok']]
            subject, why = f"Falha na cópia de segurança «{t['name']}»", '\n'.join(bad + failed_db)
            alerts.dispatch(subject, why or 'Consulta o painel.', cfg, 'danger', event=notify.event('backup', subject, level='danger', error=why, action='Abre Definições → Backups e corre a tarefa outra vez.'))
    except Exception:
        pass


def verify(dest, log):
    """Lê uma parte das cópias e confirma que estão íntegras (a verificação completa de um destino na nuvem custaria muito tráfego)."""
    ensure_repository(dest, log, force=True)
    log(f"A verificar «{dest['name']}»…")
    restic(dest, 'unlock', timeout=300)
    restic(dest, 'check', '--read-data-subset=3%', timeout=3 * 3600)
    log(f"✓ «{dest['name']}»: estrutura íntegra e uma amostra de 3% dos dados lida sem erros.")


# ---------------------------------------------------------------- agenda
def _at(p):
    return (int(x) for x in p['at'].split(':'))


def slots(p, now):
    """O último momento agendado que já passou e o próximo."""
    every = p['every']
    t = time.localtime(now)
    if every == 'hourly':
        base = now - now % 3600
        return base, base + 3600
    hh, mm = _at(p)
    if every == 'hours':
        step = max(1, int(p.get('hours', 6))) * 3600
        midnight = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))
        last = midnight + ((now - midnight) // step) * step
        return last, last + step
    if every == 'monthly':
        day = min(28, max(1, int(p.get('day', 1))))
        this = time.mktime((t.tm_year, t.tm_mon, day, hh, mm, 0, 0, 0, -1))
        before = (t.tm_year, t.tm_mon - 1, day, hh, mm, 0, 0, 0, -1)
        after = (t.tm_year, t.tm_mon + 1, day, hh, mm, 0, 0, 0, -1)
        if this <= now:
            return this, time.mktime(after)
        return time.mktime(before), this
    today = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, hh, mm, 0, 0, 0, -1))
    step = 86400
    if every == 'weekly':
        today -= ((t.tm_wday - p['weekday']) % 7) * 86400
        step = 7 * 86400
    last = today if today <= now else today - step
    return last, last + step


def due(p, current, now=None):
    now = now or time.time()
    if not p['enabled']:
        return False
    return max(current.get('last_attempt', 0), current.get('armed', 0)) < slots(p, now)[0]


def tick():
    """Chamado a cada minuto pelo ciclo de fundo: põe na fila as tarefas que chegaram à hora."""
    if not system.LINUX:
        return False
    queued = False
    for t in tasks():
        current = state()
        mine = current.get('tasks', {}).get(t['id'], {})
        if not due(t, mine):
            continue
        before = mine.get('last_attempt')
        current.setdefault('tasks', {}).setdefault(t['id'], {})['last_attempt'] = time.time()
        store.set_setting('backup:state', current)
        try:
            _core().enqueue(f"backup.task.{t['id']}", lambda log, t=t: _run_scheduled(t, log), unique=True)
            queued = True
        except HTTPException:                       # fila cheia: volta a tentar no minuto seguinte
            current = state()
            current['tasks'][t['id']]['last_attempt'] = before or 0
            store.set_setting('backup:state', current)
    return queued


def _run_scheduled(t, log):
    run(log, task_id=t['id'])


def status(now=None):
    """Resumo para o painel, os avisos e o ecrã do servidor. Considera também a agenda antiga só de bases de dados."""
    now = now or time.time()
    rows, current = tasks(), state()
    legacy, legacy_last = backups.config(), store.setting('backup:last') or {}
    live = [t for t in rows if t['enabled']]
    mine = {t['id']: current.get('tasks', {}).get(t['id'], {}) for t in rows}
    last = max([m.get('last_ok', 0) for m in mine.values()] + [0]) or (legacy_last.get('time') if legacy_last.get('count') else None)
    out = {'enabled': bool(live or legacy['enabled']), 'last': last, 'failed': any(mine[t['id']].get('ok') is False for t in live),
           'overdue': False, 'next': None, 'local_only': False, 'tasks': len(rows), 'active_tasks': len(live)}
    upcoming = []
    for t in live:
        previous, following = slots(t, now)
        reference = mine[t['id']].get('last_ok') or mine[t['id']].get('armed') or now
        upcoming.append(following)
        if now - reference > (following - previous) + 6 * 3600:
            out['overdue'] = True
    out['next'] = min(upcoming) if upcoming else None
    used = {d for t in live for d in t['destinations']}
    active = [d for d in destinations() if d.get('enabled', True) and d['id'] in used]
    out['local_only'] = bool(active) and all(d['kind'] == 'local' and d.get('same_disk') for d in active)
    return out


# ---------------------------------------------------------------- destinos
def disks():
    rows = []
    try:
        root_device = os.stat('/').st_dev
    except OSError:
        root_device = None
    for part in system.partitions():
        if part.mountpoint.startswith(('/boot', '/snap', '/tmp', '/var/tmp')):
            continue
        try:
            usage = shutil.disk_usage(part.mountpoint)
            same = os.stat(part.mountpoint).st_dev == root_device
        except OSError:
            continue
        rows.append({'mount': part.mountpoint, 'device': part.device, 'free': usage.free, 'total': usage.total, 'system': same})
    return rows


def locate(path):
    """Ponto de montagem onde a pasta vive e se é o mesmo disco do sistema."""
    probe = Path(path)
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    mount = probe.resolve()
    while system.LINUX and not os.path.ismount(mount) and mount != mount.parent:
        mount = mount.parent
    try:
        same = os.stat(probe).st_dev == os.stat(Path(probe.anchor or '/')).st_dev
    except OSError:
        same = True
    return str(mount), same


def hidden_from_service(path):
    """O serviço corre com ProtectHome: estas pastas aparecem-lhe vazias e a cópia ficaria sem nada, sem aviso."""
    return any(path == root or path.startswith(root + '/') for root in ('/home', '/root', '/run/user'))


def _one_line(value, label, limit=4000):
    value = (value or '').strip()
    if '\n' in value or '\r' in value or len(value) > limit:
        raise HTTPException(400, f'O campo «{label}» não pode ter várias linhas.')
    return value


def obscure(secret):
    code, out, err = execute(['rclone', 'obscure', '-'], dict(os.environ), 30, secret.encode())
    if code:
        raise HTTPException(500, 'O rclone não conseguiu proteger a palavra-passe: ' + err[-200:])
    return out.strip()


def token(value):
    value = (value or '').strip()
    start, end = value.find('{'), value.rfind('}')
    try:
        parsed = json.loads(value[start:end + 1])
    except ValueError:
        parsed = None
    if start < 0 or not isinstance(parsed, dict) or 'access_token' not in parsed:
        raise HTTPException(400, 'Cola o código completo que o «rclone authorize» mostrou (começa por {"access_token").')
    return json.dumps(parsed, separators=(',', ':'))


def remote_settings(kind, fields, previous=None):
    """Converte o formulário na secção rclone do destino. Campos secretos em branco mantêm o valor anterior."""
    previous = previous or {}

    def need(name, label):
        value = _one_line(fields.get(name), label)
        if not value:
            raise HTTPException(400, f'Preenche o campo «{label}».')
        return value
    if kind == 'custom' or (kind == 'onedrive'):
        text = (fields.get('config') or '').strip()
        if not text and previous:
            return previous
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read_string(text if text.startswith('[') else '[remote]\n' + text)
            section = dict(parser[parser.sections()[0]])
        except (configparser.Error, IndexError):
            raise HTTPException(400, 'Cola o bloco de configuração tal como o «rclone config show» o mostra.')
        if not section.get('type') or section['type'] in ('local', 'alias'):
            raise HTTPException(400, 'A configuração tem de indicar um serviço de nuvem (linha «type = …»).')
        return section
    if kind in ('drive', 'dropbox', 'box'):
        if not (fields.get('token') or '').strip() and previous.get('token'):
            return previous
        section = {'type': kind, 'token': token(fields.get('token'))}
        if kind == 'drive':
            section['scope'] = 'drive'
        for name in ('client_id', 'client_secret'):
            if fields.get(name):
                section[name] = _one_line(fields[name], name)
        return section
    if kind == 's3':
        section = {'type': 's3', 'provider': _one_line(fields.get('provider'), 'Fornecedor') or 'Other', 'access_key_id': need('access_key_id', 'Chave de acesso'),
                   'secret_access_key': _one_line(fields.get('secret_access_key'), 'Chave secreta') or previous.get('secret_access_key') or need('secret_access_key', 'Chave secreta')}
        for name in ('region', 'endpoint'):
            if fields.get(name):
                section[name] = _one_line(fields[name], name)
        return section
    if kind == 'b2':
        return {'type': 'b2', 'account': need('account', 'ID da chave'), 'key': _one_line(fields.get('key'), 'Chave') or previous.get('key') or need('key', 'Chave'), 'hard_delete': 'true'}
    secret = _one_line(fields.get('password'), 'Palavra-passe')
    if kind == 'mega':
        section = {'type': 'mega', 'user': need('user', 'Email')}
        section['pass'] = obscure(secret) if secret else previous.get('pass') or need('password', 'Palavra-passe')
        return section
    if kind == 'webdav':
        url = need('url', 'Endereço')
        if not re.match(r'https?://', url):
            raise HTTPException(400, 'O endereço WebDAV começa por https://.')
        section = {'type': 'webdav', 'url': url, 'vendor': _one_line(fields.get('vendor'), 'Tipo') or 'other', 'user': need('user', 'Utilizador')}
        section['pass'] = obscure(secret) if secret else previous.get('pass') or need('password', 'Palavra-passe')
        return section
    section = {'type': 'sftp', 'host': need('host', 'Servidor'), 'user': need('user', 'Utilizador'), 'port': str(int(fields.get('port') or 22)), 'shell_type': 'unix'}
    key_file = _one_line(fields.get('key_file'), 'Chave SSH')
    if key_file:
        section['key_file'] = key_file
    elif secret:
        section['pass'] = obscure(secret)
    elif previous.get('pass') or previous.get('key_file'):
        section.update({k: previous[k] for k in ('pass', 'key_file') if k in previous})
    else:
        raise HTTPException(400, 'Indica a palavra-passe ou o caminho da chave SSH.')
    return section


def read_remotes():
    parser = configparser.ConfigParser(interpolation=None)
    if rclone_config().is_file():
        parser.read(rclone_config(), encoding='utf-8')
    return parser


def write_remote(dest_id, section):
    parser = read_remotes()
    name = 'xdc' + dest_id
    parser.remove_section(name)
    if section:
        parser[name] = section
    buffer = io.StringIO()
    parser.write(buffer)
    path = rclone_config()
    partial = path.with_suffix('.partial')
    descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w', encoding='utf-8') as handle:
        handle.write(buffer.getvalue())
    partial.replace(path)


# ---------------------------------------------------------------- restauro
def tag_names():
    """etiqueta → nome da tarefa, para mostrar de que tarefa é cada cópia."""
    return {t['tag']: t['name'] for t in tasks()}


def snapshots(dest):
    check_mounted(dest)
    names = tag_names()
    rows = json.loads(restic(dest, 'snapshots', '--json', timeout=600) or '[]')
    found = []
    for r in reversed(rows):
        mine = [x for x in (r.get('tags') or []) if x == 'xdc' or x.startswith('xdc-')]
        if not mine:
            continue
        found.append({'id': r['short_id'], 'time': r['time'], 'host': r.get('hostname'), 'paths': r.get('paths', []), 'task': names.get(mine[0]) or 'Cópia',
                      'size': (r.get('summary') or {}).get('total_bytes_processed')})
    return found


def snapshot_databases(dest, snap):
    out = restic(dest, 'find', '--json', '-s', snap, '*.sql', timeout=600)
    found = []
    try:
        blocks = json.loads(out or '[]')
    except ValueError:
        blocks = []
    for block in blocks:
        for node in block.get('matches', []):
            name = node.get('path', '').rsplit('/', 1)[-1]          # o `restic find` não devolve o nome, só o caminho completo
            if node.get('type') == 'file' and name.endswith('.sql') and '/databases/' in node.get('path', ''):
                parts = name[:-4].split('--')
                if len(parts) == 3:
                    found.append({'file': name, 'path': node['path'], 'engine': parts[0], 'instance': parts[1], 'database': parts[2], 'size': node.get('size')})
    return found


def restore_folder():
    path = store.DATA / 'restores'
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def extract(dest, snap, include, log):
    target = restore_folder() / f"{time.strftime('%Y%m%d-%H%M%S')}-{snap}"
    args = ['restore', snap, '--target', str(target)]
    if include:
        args += ['--include', include]
    log(f'A recuperar para {target}…')
    restic(dest, *args, timeout=6 * 3600)
    log(f'✓ Ficheiros recuperados em {target}. Nada foi substituído no servidor.')
    return target


def restore_database(dest, snap, item, target, log):
    folder = extract(dest, snap, item['path'], log)
    try:
        found = next(folder.rglob(item['file']), None)
        if not found:
            raise RuntimeError('O ficheiro da base de dados não veio na cópia.')
        backups.restore(found, target['engine'], target['name'], target.get('container'), target.get('user'), log)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


# ---------------------------------------------------------------- espaço no destino
SPACE_FOR = 3600
_space = {}
_space_lock = threading.Lock()


def _json_or_empty(code, out):
    try:
        value = json.loads(out) if code == 0 and out else {}
    except ValueError:
        value = {}
    return value if isinstance(value, dict) else {}


def _folder_bytes(path):
    total, files = 0, 0
    for root, _, names in os.walk(path):
        for n in names:
            try:
                total += os.stat(os.path.join(root, n)).st_size
                files += 1
            except OSError:
                pass
    return total, files


def space(dest, refresh=False):
    """Espaço da conta ou do disco: total, ocupado no total, livre e quanto ocupam as cópias deste servidor.
    Na nuvem lê-se com `rclone about` (quota da conta) e `rclone size` (pasta das cópias). É lento no Google Drive,
    por isso guarda-se durante uma hora; depois de cada cópia bem-sucedida volta a medir."""
    with _space_lock:
        cached = _space.get(dest['id'])
        if cached and not refresh and time.time() - cached['measured'] < SPACE_FOR:
            return cached
    result = {'total': None, 'used': None, 'free': None, 'trashed': None, 'other': None, 'occupied': None,
              'backups': None, 'backup_files': None, 'supported': False, 'measured': time.time()}
    if dest['kind'] == 'local':
        repo = Path(repository(dest))
        try:
            usage = shutil.disk_usage(repo if repo.exists() else dest['path'])
            result.update(total=usage.total, used=usage.used, free=usage.free, occupied=usage.used, supported=True)
        except OSError:
            pass
        if repo.is_dir():
            result['backups'], result['backup_files'] = _folder_bytes(repo)
    else:
        env = environment(dest)
        about = _json_or_empty(*execute(['rclone', 'about', '--json', f"xdc{dest['id']}:"], env, 120)[:2])
        for key in ('total', 'used', 'free', 'trashed', 'other'):
            if isinstance(about.get(key), (int, float)):
                result[key] = int(about[key])
        if result['total'] is not None and result['free'] is not None:
            result['occupied'] = result['total'] - result['free']         # tudo o que a conta gasta (no Google: Drive, Gmail e Fotos)
        elif result['used'] is not None:
            result['occupied'] = result['used'] + (result['other'] or 0) + (result['trashed'] or 0)
        result['supported'] = bool(about)
        size = _json_or_empty(*execute(['rclone', 'size', '--json', '--fast-list', repository(dest)[len('rclone:'):]], env, 600)[:2])
        if isinstance(size.get('bytes'), (int, float)):
            result['backups'], result['backup_files'] = int(size['bytes']), int(size.get('count') or 0)
    with _space_lock:
        _space[dest['id']] = result
    return result


def forget_space(dest_id):
    with _space_lock:
        _space.pop(dest_id, None)


# ---------------------------------------------------------------- API
class IncludeIn(BaseModel):
    databases: bool = True
    panel: bool = True
    sites: bool = True
    web: bool = True
    volumes: bool = False
    paths: list[str] = Field([], max_length=40)


class KeepIn(BaseModel):
    daily: int = Field(7, ge=1, le=90)
    weekly: int = Field(4, ge=0, le=52)
    monthly: int = Field(6, ge=0, le=60)


class TaskIn(BaseModel):
    id: str | None = Field(None, pattern=r'^([0-9a-f]{8}|main)$')
    name: str = Field('Cópia', min_length=1, max_length=60)
    enabled: bool = True
    every: str = Field('daily', pattern=r'^(hours|hourly|daily|weekly|monthly)$')
    hours: int = Field(6, ge=1, le=12)
    at: str = Field('03:00', pattern=r'^([01]\d|2[0-3]):[0-5]\d$')
    weekday: int = Field(6, ge=0, le=6)
    day: int = Field(1, ge=1, le=28)
    include: IncludeIn = IncludeIn()
    keep: KeepIn = KeepIn()
    destinations: list[str] = Field([], max_length=8)


class DestinationIn(BaseModel):
    id: str | None = Field(None, pattern=r'^[0-9a-f]{8}$')
    name: str = Field(min_length=1, max_length=60)
    kind: str
    enabled: bool = True
    path: str = Field('', max_length=300)
    folder: str = Field('xdc-backups', max_length=200)
    fields: dict[str, str] = {}
    session: str | None = Field(None, pattern=r'^[0-9a-f]{24}$')


def overview():
    current = state()
    rows = tasks()
    names = {d['id']: d['name'] for d in destinations()}
    return {'tasks': [{**t, 'state': current.get('tasks', {}).get(t['id'], {}), 'next': slots(t, time.time())[1] if t['enabled'] else None,
                       'destination_names': [names[i] for i in t['destinations'] if i in names]} for t in rows],
            'destinations': [{**d, 'category': category(d['kind']), 'last': current.get('destinations', {}).get(d['id']), 'repository': repository(d),
                              'used_by': [t['id'] for t in rows if d['id'] in t['destinations']]} for d in destinations()],
            'state': {k: current.get(k) for k in ('last_attempt', 'last_ok', 'ok', 'failed_databases')}, 'status': status(), 'tools': tools(), 'disks': disks(),
            'running': _core().running_job('backup.run') or next((j for t in rows if (j := _core().running_job(f"backup.task.{t['id']}"))), None),
            'has_key': bool(store.setting('backup:key')), 'key_saved': bool(store.setting('backup:key_saved'))}


@router.get('')
def center():
    return overview()


def _check_task(value):
    for p in value['include']['paths']:
        if not re.fullmatch(r'/[^\x00\n]{0,250}', p) or p.rstrip('/') in ('', '/proc', '/sys', '/dev', '/run'):
            raise HTTPException(400, f'Pasta inválida: {p[:80]}')
        if hidden_from_service(p):
            raise HTTPException(400, 'O painel não tem acesso a /home nem a /root. Move os ficheiros para /srv ou /var/www.')
    known = {d['id'] for d in destinations()}
    if any(i not in known for i in value['destinations']):
        raise HTTPException(400, 'Um dos destinos escolhidos já não existe.')
    inc = value['include']
    if not (inc['databases'] or inc['panel'] or inc['sites'] or inc['web'] or inc['volumes'] or inc['paths']):
        raise HTTPException(400, 'Escolhe pelo menos uma coisa para copiar.')
    if value['enabled'] and not value['destinations']:
        raise HTTPException(409, 'Escolhe pelo menos um destino para esta tarefa (outro disco, um servidor ou a nuvem).')
    if value['enabled'] and not any(d.get('enabled', True) and d['id'] in value['destinations'] for d in destinations()):
        raise HTTPException(409, 'Os destinos escolhidos estão em pausa. Ativa um deles.')


@router.post('/tasks')
def task_save(data: TaskIn):
    value = data.model_dump()
    rows = tasks()
    old = next((t for t in rows if t['id'] == data.id), None) if data.id else None
    if data.id and not old:
        raise HTTPException(404, 'Tarefa não encontrada.')
    if not old and len(rows) >= 12:
        raise HTTPException(400, 'Máximo de 12 tarefas.')
    _check_task(value)
    item = normalize({**value, 'id': old['id'] if old else secrets.token_hex(4), 'tag': old['tag'] if old else None})
    if not old:
        item['tag'] = 'xdc-' + item['id']
    store.set_setting('backup:tasks', [item if t['id'] == item['id'] else t for t in rows] if old else rows + [item])
    schedule_changed = not old or any(old.get(k) != item[k] for k in ('every', 'hours', 'at', 'weekday', 'day', 'enabled'))
    if item['enabled'] and schedule_changed:
        current = state()
        current.setdefault('tasks', {}).setdefault(item['id'], {})['armed'] = time.time()   # a primeira cópia é na próxima hora marcada, não já
        store.set_setting('backup:state', current)
    store.audit('backup.task', f"{item['name']} · {'ativa' if item['enabled'] else 'em pausa'} · {item['every']} {item['at']}")
    return {**overview(), 'saved': item['id']}


@router.delete('/tasks/{task_id}')
def task_delete(task_id: str):
    item = task(task_id)
    store.set_setting('backup:tasks', [t for t in tasks() if t['id'] != task_id])
    current = state()
    current.get('tasks', {}).pop(task_id, None)
    store.set_setting('backup:state', current)
    store.audit('backup.task.delete', item['name'])
    return overview()


class ToggleIn(BaseModel):
    enabled: bool


@router.post('/tasks/{task_id}/toggle')
def task_toggle(task_id: str, data: ToggleIn):
    item = task(task_id)
    return task_save(TaskIn(**{**{k: item[k] for k in ('id', 'name', 'every', 'hours', 'at', 'weekday', 'day', 'include', 'keep', 'destinations')}, 'enabled': data.enabled}))


class RunIn(BaseModel):
    destination: str | None = Field(None, pattern=r'^[0-9a-f]{8}$')
    task: str | None = Field(None, pattern=r'^([0-9a-f]{8}|main)$')


@router.post('/tasks/{task_id}/run')
def task_run(task_id: str, data: RunIn | None = None):
    system.require_linux()
    task(task_id)
    only = data.destination if data else None
    if only:
        destination(only)
    return _core().enqueue(f'backup.task.{task_id}', lambda log: run(log, only, task_id), unique=True)


@router.post('/destinations')
def destination_save(data: DestinationIn):
    if data.kind not in KINDS:
        raise HTTPException(400, 'Tipo de destino desconhecido.')
    rows = destinations()
    old = next((d for d in rows if d['id'] == data.id), None) if data.id else None
    if data.id and not old:
        raise HTTPException(404, 'Destino não encontrado.')
    if old and old['kind'] != data.kind:
        raise HTTPException(400, 'Para mudar o tipo, cria um destino novo.')
    if not old and len(rows) >= 8:
        raise HTTPException(400, 'Máximo de 8 destinos.')
    item = {'id': old['id'] if old else secrets.token_hex(4), 'name': data.name.strip(), 'kind': data.kind, 'enabled': data.enabled}
    if data.kind == 'local':
        path = data.path.strip().rstrip('/')
        if not re.fullmatch(r'(/|[A-Za-z]:)[^\x00\n]{1,250}', path) or path.startswith(('/proc', '/sys', '/dev', '/run/')):
            raise HTTPException(400, 'Indica a pasta completa no outro disco, por exemplo /mnt/backup.')
        if hidden_from_service(path):
            raise HTTPException(400, 'O painel não tem acesso a /home nem a /root. Monta o disco em /mnt ou /srv.')
        item['path'] = path
        item['mount'], item['same_disk'] = locate(path)
    else:
        if not tools()['rclone']:
            raise HTTPException(409, 'Instala primeiro o rclone (botão no topo desta página).')
        folder = data.folder.strip().strip('/') or 'xdc-backups'
        if not re.fullmatch(r'[^\x00\n:]{1,200}', folder):
            raise HTTPException(400, 'Pasta na nuvem inválida.')
        item['folder'] = folder
        name = 'xdc' + item['id']
        parser = read_remotes()
        previous = dict(parser[name]) if parser.has_section(name) else None
        if data.session:
            from . import backupconnect
            write_remote(item['id'], backupconnect.section_for(data.session, data.kind))
            backupconnect.discard(data.session)
        elif not (previous and not data.fields):   # só mudou a pasta ou o nome: a ligação mantém-se
            write_remote(item['id'], remote_settings(data.kind, data.fields, previous))
    key()   # a chave existe a partir do primeiro destino
    store.set_setting('backup:destinations', [item if d['id'] == item['id'] else d for d in rows] if old else rows + [item])
    _forget_ready(item['id'])
    store.audit('backup.destination', f"{item['name']} · {item['kind']}")
    return {**overview(), 'saved': item['id']}


@router.delete('/destinations/{dest_id}')
def destination_delete(dest_id: str):
    item = destination(dest_id)
    store.set_setting('backup:destinations', [d for d in destinations() if d['id'] != dest_id])
    if item['kind'] != 'local':
        write_remote(dest_id, None)
    current = state()
    current.get('destinations', {}).pop(dest_id, None)
    for bucket in ('ready', 'prune'):
        current.get(bucket, {}).pop(dest_id, None)
    store.set_setting('backup:state', current)
    # as tarefas deixam de apontar para ele; uma que fique sem nenhum destino pára, em vez de escolher outros por conta própria
    fixed = []
    for t in tasks():
        t = {**t, 'destinations': [i for i in t['destinations'] if i != dest_id]}
        if not t['destinations']:
            t['enabled'] = False
        fixed.append(t)
    store.set_setting('backup:tasks', fixed)
    store.audit('backup.destination.delete', item['name'])
    return overview()


@router.post('/destinations/{dest_id}/test')
def destination_test(dest_id: str):
    item = destination(dest_id)
    if not tools()['restic']:
        raise HTTPException(409, 'Instala primeiro o restic.')
    return _core().enqueue(f'backup.test.{dest_id}', lambda log: (ensure_repository(item, log, force=True), log(f"✓ «{item['name']}» está ligado e pronto.")) and None, unique=True)


@router.post('/destinations/{dest_id}/verify')
def destination_verify(dest_id: str):
    item = destination(dest_id)
    if not tools()['restic']:
        raise HTTPException(409, 'Instala primeiro o restic.')
    return _core().enqueue(f'backup.verify.{dest_id}', lambda log: verify(item, log), unique=True)


@router.post('/run')
def run_now(data: RunIn):
    system.require_linux()
    if data.destination:
        destination(data.destination)
    if data.task:
        task(data.task)
    return _core().enqueue('backup.run', lambda log: run(log, data.destination, data.task), unique=True)


@router.get('/destinations/{dest_id}/space')
def destination_space(dest_id: str, refresh: bool = False):
    return space(destination(dest_id), refresh)


@router.get('/destinations/{dest_id}/snapshots')
def snapshot_list(dest_id: str):
    try:
        return snapshots(destination(dest_id))
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(502, str(exc))


@router.get('/destinations/{dest_id}/snapshots/{snap}')
def snapshot_contents(dest_id: str, snap: str):
    if not SNAP.fullmatch(snap):
        raise HTTPException(400, 'Cópia inválida.')
    try:
        return {'databases': snapshot_databases(destination(dest_id), snap)}
    except RuntimeError as exc:
        raise HTTPException(502, str(exc))


class RestoreIn(BaseModel):
    destination: str = Field(pattern=r'^[0-9a-f]{8}$')
    snapshot: str = Field(pattern=r'^[0-9a-f]{8,64}$')
    include: str = Field('', max_length=300)
    database_file: str = Field('', max_length=200)
    engine: str = ''
    database: str = ''
    container: str | None = None
    confirm: str = ''


@router.post('/restore')
def restore(data: RestoreIn):
    system.require_linux()
    dest = destination(data.destination)
    if not data.database_file:
        if data.include and not data.include.startswith('/'):
            raise HTTPException(400, 'Indica o caminho completo, começado por «/».')
        return _core().enqueue('backup.restore.files', lambda log: extract(dest, data.snapshot, data.include, log) and None)
    if data.confirm != data.database:
        raise HTTPException(400, 'Escreve o nome da base de dados para confirmar o restauro.')
    found = next((d for d in system.databases() if d.get('name') == data.database and d['engine'] == data.engine and d.get('container') == data.container), None)
    if not found:
        raise HTTPException(404, 'Base de dados não encontrada.')
    item = next((x for x in snapshot_databases(dest, data.snapshot) if x['file'] == data.database_file), None)
    if not item:
        raise HTTPException(404, 'Essa base de dados não está nesta cópia.')
    if item['engine'] != ('postgres' if data.engine == 'PostgreSQL' else 'mariadb'):
        raise HTTPException(400, 'A cópia é de outro motor de base de dados.')
    return _core().enqueue(f'backup.restore.{data.database}', lambda log: restore_database(dest, data.snapshot, item, found, log))


class KeyIn(BaseModel):
    password: str = Field(min_length=1, max_length=256)
    key: str = Field('', max_length=200)


def _confirm_password(request, password):
    from . import accounts
    user = accounts.current_user(request)
    if (user.get('role') or 'admin') != 'admin':
        raise HTTPException(403, 'Esta ação exige uma conta de administrador.')
    accounts.confirm_identity(user, password)


@router.post('/key')
def key_reveal(data: KeyIn, request: Request):
    _confirm_password(request, data.password)
    store.set_setting('backup:key_saved', True)
    store.audit('backup.key.reveal', '')
    return {'key': key()}


@router.post('/key/import')
def key_import(data: KeyIn, request: Request):
    _confirm_password(request, data.password)
    if len(data.key.strip()) < 8:
        raise HTTPException(400, 'Chave de recuperação demasiado curta.')
    store.set_setting('backup:key', data.key.strip())
    store.set_setting('backup:key_saved', True)
    store.audit('backup.key.import', '')
    return {'ok': True}
