# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:4274536586e57f58 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Containers: criar containers a partir de uma imagem e publicar stacks Docker Compose.

Segurança por omissão: as portas publicam-se em 127.0.0.1 (a exposição pública passa pelo Nginx), não se aceita
modo privilegiado, rede/PID do host nem o socket do Docker. Os ficheiros Compose são validados com
`docker compose config --format json` antes de qualquer arranque."""
import json
import os
import posixpath
import re
import shutil
import subprocess
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import store, system

router = APIRouter(prefix='/api')
STACKS = Path(os.environ.get('XDC_STACKS', '/srv/xdc/stacks'))
NAME = re.compile(r'[a-z0-9][a-z0-9_.-]{1,62}')
IMAGE = re.compile(r'[a-z0-9][a-z0-9._/-]{0,200}(?::[A-Za-z0-9._-]{1,128})?(?:@sha256:[a-f0-9]{64})?')
PORT = re.compile(r'(?:(?P<host>\d{1,3}(?:\.\d{1,3}){3}):)?(?P<out>\d{1,5}):(?P<in>\d{1,5})(?:/(?:tcp|udp))?')
ENV_KEY = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,79}')
# /run tem o socket do Docker e de outros serviços; as pastas do painel têm a base de dados e a chave dos segredos.
BLOCKED_MOUNTS = ('/run', '/var/run', '/etc', '/root', '/proc', '/sys', '/boot', '/dev', '/var/lib/docker', '/var/lib/xdc-panel', '/opt/xdc-panel')


def _core():
    from . import app
    return app


def _docker():
    system.require_linux()
    if not shutil.which('docker'):
        raise HTTPException(409, 'O Docker não está instalado neste servidor.')


def _bad_mount(source):
    if not source.startswith('/'):
        return False  # volume nomeado
    norm = posixpath.normpath(source)
    # bloqueia a pasta, o que está dentro dela e também as pastas acima (montar /var dava acesso a /var/lib/xdc-panel)
    return norm == '/' or any(norm == b or norm.startswith(b + '/') or b.startswith(norm + '/') for b in BLOCKED_MOUNTS)


# ---------------------------------------------------------------- criar container
class ContainerIn(BaseModel):
    image: str = Field(max_length=300)
    name: str = Field(max_length=63)
    ports: list[str] = Field(default_factory=list, max_length=20)
    env: dict[str, str] = Field(default_factory=dict)
    volumes: list[str] = Field(default_factory=list, max_length=20)
    restart: str = 'unless-stopped'
    memory: str = Field('', max_length=10)
    command: str = Field('', max_length=500)


def run_arguments(data: ContainerIn):
    """Valida o pedido e devolve a lista de argumentos para `docker run`. Levanta ValueError com mensagem em português."""
    if not NAME.fullmatch(data.name):
        raise ValueError('Nome inválido: letras minúsculas, números, ponto, hífen ou sublinhado (2–63).')
    if not IMAGE.fullmatch(data.image):
        raise ValueError('Imagem inválida (ex.: nginx:1.27 ou ghcr.io/org/app:latest).')
    if data.restart not in {'no', 'always', 'unless-stopped', 'on-failure'}:
        raise ValueError('Política de reinício inválida.')
    if data.memory and not re.fullmatch(r'\d{2,6}[mg]', data.memory):
        raise ValueError('Limite de memória no formato 512m ou 2g.')
    args = ['docker', 'run', '-d', '--name', data.name, '--restart', data.restart, '--label', 'xdc.managed=true']
    for port in data.ports:
        m = PORT.fullmatch(port.strip())
        if not m:
            raise ValueError(f'Porta inválida: {port}. Usa 8080:80 (publicada só em 127.0.0.1).')
        if not (1 <= int(m['out']) <= 65535 and 1 <= int(m['in']) <= 65535):
            raise ValueError(f'Porta fora do intervalo: {port}.')
        args += ['-p', f"{m['host'] or '127.0.0.1'}:{m['out']}:{m['in']}" + ('/' + port.split('/')[1] if '/' in port else '')]
    for key, value in data.env.items():
        if not ENV_KEY.fullmatch(key) or '\n' in value or '\x00' in value or len(value) > 4096:
            raise ValueError(f'Variável de ambiente inválida: {key}.')
        args += ['-e', f'{key}={value}']
    for volume in data.volumes:
        source, _, rest = volume.partition(':')
        if not rest or _bad_mount(source) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,200}', source) or '..' in source:
            raise ValueError(f'Volume recusado: {volume}. Usa um volume nomeado (dados:/var/lib/app) ou uma pasta fora de áreas do sistema.')
        args += ['-v', volume]
    if data.memory:
        args += ['--memory', data.memory]
    args += ['--security-opt', 'no-new-privileges:true', '--', data.image]
    if data.command.strip():
        import shlex
        args += shlex.split(data.command)
    return args


@router.post('/containers')
def container_create(data: ContainerIn):
    _docker()
    try:
        args = run_arguments(data)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    store.audit('container.create', f'{data.name} · {data.image}')

    def perform(log):
        log(f'A descarregar a imagem {data.image}…')
        system.run_stream(['docker', 'pull', data.image], log, timeout=1800)
        log(system.run(args, timeout=120))
        _changed()
    return _core().enqueue(f'container.create.{data.name}', perform, unique=True)


# ---------------------------------------------------------------- stacks Compose
def stack_path(name):
    if not NAME.fullmatch(name):
        raise HTTPException(400, 'Nome de stack inválido.')
    return STACKS / name


# Lista fechada: uma opção que não está aqui é recusada. O Compose ganha opções novas a cada versão, e com uma lista do que é proibido
# bastava uma por conhecer (devices, post_start, provider…) para um repositório chegar a root no servidor.
SERVICE_KEYS = {
    'annotations', 'attach', 'blkio_config', 'build', 'cap_add', 'cap_drop', 'command', 'configs', 'container_name', 'cpu_count', 'cpu_percent',
    'cpu_period', 'cpu_quota', 'cpu_shares', 'cpus', 'cpuset', 'depends_on', 'deploy', 'develop', 'dns', 'dns_opt', 'dns_search', 'domainname',
    'entrypoint', 'env_file', 'environment', 'expose', 'extra_hosts', 'group_add', 'healthcheck', 'hostname', 'image', 'init', 'ipc', 'isolation',
    'labels', 'links', 'logging', 'mac_address', 'mem_limit', 'mem_reservation', 'mem_swappiness', 'memswap_limit', 'network_mode', 'networks',
    'oom_kill_disable', 'oom_score_adj', 'pid', 'pids_limit', 'platform', 'ports', 'privileged', 'profiles', 'pull_policy', 'read_only', 'restart',
    'runtime', 'scale', 'secrets', 'security_opt', 'shm_size', 'stdin_open', 'stop_grace_period', 'stop_signal', 'storage_opt', 'sysctls', 'tmpfs',
    'tty', 'ulimits', 'user', 'userns_mode', 'uts', 'volumes', 'working_dir',
}
SAFE_CAPS = {'CHOWN', 'DAC_OVERRIDE', 'FOWNER', 'FSETID', 'KILL', 'SETGID', 'SETUID', 'SETPCAP', 'SETFCAP', 'NET_BIND_SERVICE', 'SYS_CHROOT', 'AUDIT_WRITE', 'IPC_LOCK', 'SYS_NICE'}
SAFE_SECURITY = {'no-new-privileges', 'no-new-privileges:true', 'no-new-privileges=true'}


def _outside(path, base):
    """O caminho sai da pasta do projeto? (endereços https:// e git de contextos de build não são caminhos)"""
    text = str(path or '')
    if not text or base is None or re.match(r'(https?|git|ssh|docker-image|oci-layout|target|service)://|git@', text):
        return False
    return not (Path(base) / text).resolve().is_relative_to(Path(base).resolve())


def _lint_build(sname, build, base):
    build = {'context': build} if isinstance(build, str) else build or {}
    errors = []
    if build.get('privileged') or build.get('entitlements') or build.get('ssh') or build.get('network') not in (None, '', 'default', 'none'):
        errors.append(f'{sname}: o build não pode pedir privilégios, chaves SSH nem a rede do servidor.')
    contexts = build.get('additional_contexts') or {}
    contexts = list(contexts.values()) if isinstance(contexts, dict) else [str(c).split('=', 1)[-1] for c in contexts]
    if any(_outside(p, base) for p in [build.get('context'), *contexts]) or (
            build.get('dockerfile') and base and _outside(Path(str(build.get('context') or '.')) / str(build['dockerfile']), base)
            and not re.match(r'(https?|git|ssh)://|git@', str(build.get('context') or ''))):
        errors.append(f'{sname}: o build usa uma pasta fora do projeto.')
    return errors


def lint(config: dict, base=None):
    """Examina o resultado de `docker compose config --format json`. Devolve (erros, avisos). `base`: a pasta do projeto, de onde os
    ficheiros e os contextos de build não podem sair."""
    errors, warnings = [], []
    if config.get('models'):
        errors.append('A secção «models» não é permitida.')
    for kind in ('secrets', 'configs'):
        for name, item in (config.get(kind) or {}).items():
            if (item or {}).get('file') and (_bad_mount(str(item['file'])) or _outside(item['file'], base)):
                errors.append(f'{kind} «{name}»: o ficheiro fica fora do projeto.')
    for name, item in (config.get('volumes') or {}).items():
        if (item or {}).get('driver_opts') or (item or {}).get('driver') not in (None, '', 'local'):
            errors.append(f'Volume «{name}»: opções de montagem não são permitidas (usa um volume normal).')
    for name, item in (config.get('networks') or {}).items():
        if (item or {}).get('driver') not in (None, '', 'bridge') or (item or {}).get('name') == 'host' or (item or {}).get('driver_opts'):
            errors.append(f'Rede «{name}»: só redes bridge normais.')
    for sname, svc in (config.get('services') or {}).items():
        unknown = sorted(k for k, v in svc.items() if k not in SERVICE_KEYS and not k.startswith('x-') and v not in (None, [], {}, '', False))
        if unknown:
            errors.append(f"{sname}: opções não permitidas: {', '.join(unknown)}.")
        if svc.get('privileged'):
            errors.append(f'{sname}: modo privilegiado não é permitido.')
        shared = [str(svc.get(k) or '') for k in ('network_mode', 'pid', 'ipc', 'uts', 'userns_mode')]
        if any(v == 'host' or v.startswith('container:') for v in shared):
            errors.append(f'{sname}: rede, PID ou IPC do host (ou de outro container) não são permitidos.')
        for cap in svc.get('cap_add') or []:
            if str(cap).upper().removeprefix('CAP_') not in SAFE_CAPS:
                errors.append(f'{sname}: capacidade {cap} não é permitida.')
        for option in svc.get('security_opt') or []:
            if str(option).replace(' ', '') not in SAFE_SECURITY:
                errors.append(f'{sname}: security_opt {option} não é permitido.')
        if svc.get('runtime') not in (None, '', 'runc'):
            errors.append(f"{sname}: runtime {svc['runtime']} não é permitido.")
        if svc.get('build'):
            errors += _lint_build(sname, svc['build'], base)
        for vol in svc.get('volumes') or []:
            source = vol.get('source', '') if isinstance(vol, dict) else str(vol).split(':')[0]
            is_bind = vol.get('type') == 'bind' if isinstance(vol, dict) else source.startswith('/')
            # uma pasta do repositório pode ser uma ligação para /etc: conta o sítio para onde ela aponta
            real = str(Path(source).resolve()) if is_bind and base is not None and os.name == 'posix' else source
            if is_bind and (_bad_mount(source) or _bad_mount(real)):
                errors.append(f'{sname}: montagem {source} não é permitida.')
        for p in svc.get('ports') or []:
            host_ip = p.get('host_ip') if isinstance(p, dict) else None
            published = p.get('published') if isinstance(p, dict) else p
            if published and host_ip not in {'127.0.0.1', '::1'}:
                warnings.append(f'{sname}: a porta {published} fica pública e contorna a firewall. Publica como 127.0.0.1:{published}:… e expõe-na pelo Nginx.')
    return errors, warnings


def _clean():
    """Ambiente limpo: com o do painel, `${XDC_SECRET_KEY}` numa stack mostrava a chave que cifra os segredos."""
    from .deploy import clean_env
    return clean_env({k: os.environ[k] for k in ('HOME', 'DOCKER_HOST', 'DOCKER_CONFIG') if os.environ.get(k)})


def compose(path: Path, *args, timeout=600):
    return system.run([*_clean(), 'docker', 'compose', '-p', path.name, '-f', str(path / 'docker-compose.yml'), *args], timeout=timeout, cwd=str(path))


def compose_stream(path: Path, log, *args, timeout=1800):
    """`docker compose` com a saída a aparecer no registo enquanto descarrega."""
    return system.run_stream([*_clean(), 'docker', 'compose', '--progress', 'plain', '-p', path.name, '-f', str(path / 'docker-compose.yml'), *args], log, timeout=timeout, cwd=str(path))


def parse_config(path: Path):
    raw = compose(path, 'config', '--format', 'json', timeout=60)
    return json.loads(raw)


class StackIn(BaseModel):
    name: str = Field(max_length=63)
    compose: str = Field(min_length=10, max_length=200_000)
    env: str = Field('', max_length=50_000)
    start: bool = True


@router.get('/stacks')
def stacks_list():
    if not (system.LINUX and shutil.which('docker')):
        return {'installed': False, 'stacks': []}
    rows = []
    if STACKS.is_dir():
        for d in sorted(p for p in STACKS.iterdir() if p.is_dir() and (p / 'docker-compose.yml').exists()):
            ps = system.run(['docker', 'compose', '-p', d.name, 'ps', '--format', 'json', '-a'], check=False, cwd=str(d))
            services = []
            for line in ps.splitlines():
                try:
                    j = json.loads(line)
                    services.append({'service': j.get('Service'), 'state': j.get('State'), 'status': j.get('Status'), 'image': j.get('Image')})
                except ValueError:
                    continue
            rows.append({'name': d.name, 'services': services, 'running': sum(1 for s in services if s['state'] == 'running'), 'compose': (d / 'docker-compose.yml').read_text(errors='replace')[:200_000]})
    return {'installed': True, 'stacks': rows, 'root': str(STACKS)}


@router.post('/stacks')
def stack_publish(data: StackIn):
    _docker()
    path = stack_path(data.name)
    if any(c in data.env for c in ['\x00']):
        raise HTTPException(400, 'Ficheiro .env inválido.')
    path.mkdir(parents=True, exist_ok=True)
    previous = (path / 'docker-compose.yml').read_text() if (path / 'docker-compose.yml').exists() else None
    (path / 'docker-compose.yml').write_text(data.compose)
    if data.env.strip():
        (path / '.env').write_text(data.env)
        (path / '.env').chmod(0o600)
    try:
        errors, warnings = lint(parse_config(path), path)
    except (RuntimeError, ValueError) as exc:
        _restore(path, previous)
        raise HTTPException(400, 'O ficheiro Compose é inválido: ' + str(exc)[-600:])
    if errors:
        _restore(path, previous)
        raise HTTPException(400, 'Compose recusado: ' + ' '.join(errors))
    store.audit('stack.publish', data.name)
    if not data.start:
        return {'warnings': warnings, 'job_id': None}

    def perform(log):
        compose_stream(path, log, 'pull')
        compose_stream(path, log, 'up', '-d', '--remove-orphans', timeout=900)
        _changed()
    return {**_core().enqueue(f'stack.up.{data.name}', perform), 'warnings': warnings}


def _restore(path, previous):
    if previous is None:
        shutil.rmtree(path, ignore_errors=True)
    else:
        (path / 'docker-compose.yml').write_text(previous)


@router.post('/stacks/{name}/{action}')
def stack_action(name: str, action: str):
    _docker()
    path = stack_path(name)
    if not (path / 'docker-compose.yml').exists():
        raise HTTPException(404, 'Stack não encontrada.')
    commands = {'up': [['pull'], ['up', '-d', '--remove-orphans']], 'down': [['down']], 'restart': [['restart']], 'pull': [['pull']], 'stop': [['stop']]}
    if action not in commands:
        raise HTTPException(400, 'Ação inválida.')
    store.audit(f'stack.{action}', name)
    return _core().enqueue(f'stack.{action}.{name}', lambda log: [log(compose(path, *c, timeout=1800)) for c in commands[action]])


@router.get('/stacks/{name}/logs')
def stack_logs(name: str, lines: int = 200):
    _docker()
    path = stack_path(name)
    if not (path / 'docker-compose.yml').exists():
        raise HTTPException(404, 'Stack não encontrada.')
    return {'log': compose(path, 'logs', '--no-color', '--tail', str(min(max(lines, 10), 1000)), timeout=60)}


@router.delete('/stacks/{name}')
def stack_delete(name: str, volumes: bool = False):
    _docker()
    path = stack_path(name)
    if not (path / 'docker-compose.yml').exists():
        raise HTTPException(404, 'Stack não encontrada.')
    store.audit('stack.delete', name + (' · volumes' if volumes else ''))

    def perform(log):
        log(compose(path, 'down', '--remove-orphans', *(['--volumes'] if volumes else [])))
        shutil.rmtree(path, ignore_errors=True)
        _changed()
    return _core().enqueue(f'stack.delete.{name}', perform)


# ---------------------------------------------------------------- eliminar e limpar
RESOURCE = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,127}')
PROJECT = re.compile(r'[a-z0-9][a-z0-9_-]{0,62}')


def _changed():
    from . import discovery, features
    discovery.invalidate()
    features._cache.pop('services', None)


def _existing(container_id):
    if not re.fullmatch(r'[a-f0-9]{12,64}', container_id):
        raise HTTPException(400, 'Identificador de container inválido.')
    row = next((c for c in system.containers() if container_id.startswith(c['ID']) or c['ID'].startswith(container_id)), None)
    if not row:
        raise HTTPException(404, 'Container não encontrado.')
    return row


@router.delete('/containers/{container_id}')
def container_delete(container_id: str, force: bool = False, volumes: bool = False):
    """Elimina um container. Em execução só com `force`. `volumes` apaga apenas volumes anónimos (os nomeados ficam)."""
    _docker()
    row = _existing(container_id)
    if row.get('State') == 'running' and not force:
        raise HTTPException(409, 'O container está em execução. Para-o primeiro ou confirma a eliminação forçada.')
    store.audit('container.delete', row.get('Names', container_id))

    def perform(log):
        log(system.run(['docker', 'rm', *(['-f'] if force else []), *(['-v'] if volumes else []), container_id], timeout=90))
        log(f"Container {row.get('Names')} eliminado. A imagem e os volumes nomeados foram mantidos.")
        _changed()
    return _core().enqueue(f'container.{container_id}.delete', perform, unique=True)


@router.post('/apps/{name}/{action}')
def app_action(name: str, action: str):
    """Ação sobre uma aplicação detetada (projeto Compose ou container solto): atua nos containers, sem tocar em volumes."""
    _docker()
    from . import discovery
    if action not in {'start', 'stop', 'restart', 'remove', 'clean'}:
        raise HTTPException(400, 'Ação inválida.')
    app = next((a for a in discovery.snapshot(True)['apps'] if a['id'] == name), None)
    if not app:
        raise HTTPException(404, 'Aplicação não encontrada.')
    if action == 'clean':
        targets = [c for c in app['containers'] if c['leftover']]
    elif action == 'remove':
        targets = app['containers']
    else:
        targets = [c for c in app['containers'] if not c['leftover']]
    if not targets:
        raise HTTPException(409, 'Não há containers a que aplicar esta ação.')
    # as bases de dados arrancam primeiro e param por último
    order = {'database': 0, 'app': 1, 'tool': 1, 'proxy': 2}
    targets = sorted(targets, key=lambda c: order[c['role']], reverse=action == 'stop')
    command = ['rm', '-f'] if action in {'remove', 'clean'} else [action]
    store.audit(f'app.{action}', name)

    def perform(log):
        for c in targets:
            log(f"docker {' '.join(command)} {c['name']}")
            system.run(['docker', *command, c['id']], timeout=120)
        _changed()
    return _core().enqueue(f'app.{name}.{action}', perform, unique=True)


@router.delete('/docker/images/{image_id}')
def image_delete(image_id: str):
    _docker()
    if not re.fullmatch(r'(sha256:)?[a-f0-9]{12,64}', image_id):
        raise HTTPException(400, 'Imagem inválida.')
    store.audit('image.delete', image_id)
    return _core().enqueue(f'image.{image_id[-12:]}.delete', lambda log: log(system.run(['docker', 'image', 'rm', image_id], timeout=120)), unique=True)


def stale_images(images, used, keep):
    """Imagens sem nenhum container, deixando as `keep` mais recentes de cada repositório. `images`: linhas de `docker image ls`."""
    kept, stale = {}, []
    for image in sorted(images, key=lambda i: i.get('CreatedAt', ''), reverse=True):
        repo, tag = image.get('Repository', '<none>'), image.get('Tag', '<none>')
        reference = image['ID'] if '<none>' in (repo, tag) else f'{repo}:{tag}'
        if reference in used or image['ID'] in used:
            continue
        if repo != '<none>' and kept.get(repo, 0) < keep:
            kept[repo] = kept.get(repo, 0) + 1
            continue
        stale.append({'ref': reference, 'id': image['ID'], 'size': image.get('Size', '')})
    return stale


def _stale(keep):
    lines = lambda args: [json.loads(l) for l in system.run(args, timeout=60).splitlines() if l.startswith('{')]
    used = set()
    rows = system.containers()
    for c in rows:
        used.add(c.get('Image', ''))
    if rows:
        used |= {line.strip().removeprefix('sha256:')[:12] for line in system.run(['docker', 'inspect', '--format', '{{.Image}}', *[c['ID'] for c in rows]]).splitlines()}
    return stale_images(lines(['docker', 'image', 'ls', '--format', '{{json .}}']), used, keep)


@router.get('/docker/cleanup')
def cleanup_preview(keep: int = 3):
    _docker()
    return {'keep': keep, 'images': _stale(max(0, min(keep, 20)))}


class Cleanup(BaseModel):
    keep: int = Field(3, ge=0, le=20)


@router.post('/docker/cleanup')
def cleanup(data: Cleanup):
    _docker()
    store.audit('image.cleanup', f'manter {data.keep}')

    def perform(log):
        stale = _stale(data.keep)
        removed = 0
        for image in stale:
            try:
                system.run(['docker', 'image', 'rm', image['ref']], timeout=120)
                removed += 1
                log('Eliminada ' + image['ref'])
            except RuntimeError as exc:
                log(f"Mantida {image['ref']}: {str(exc).strip()[-200:]}")
        log(f'{removed} de {len(stale)} imagens eliminadas.')
    return _core().enqueue('image.cleanup', perform, unique=True)


@router.delete('/docker/volumes/{name}')
def volume_delete(name: str):
    _docker()
    if not RESOURCE.fullmatch(name):
        raise HTTPException(400, 'Volume inválido.')
    store.audit('volume.delete', name)
    return _core().enqueue(f'volume.{name}.delete', lambda log: log(system.run(['docker', 'volume', 'rm', name], timeout=120)), unique=True)


@router.delete('/docker/networks/{name}')
def network_delete(name: str):
    _docker()
    if not RESOURCE.fullmatch(name) or name in {'bridge', 'host', 'none'}:
        raise HTTPException(400, 'Esta rede não pode ser eliminada.')
    store.audit('network.delete', name)
    return _core().enqueue(f'network.{name}.delete', lambda log: log(system.run(['docker', 'network', 'rm', name], timeout=60)), unique=True)
