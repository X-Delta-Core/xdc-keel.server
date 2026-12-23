# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:5ba142ff34a0adca - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Restauro de teste automático: prova, de mês a mês, que as cópias de segurança se conseguem mesmo recuperar.

Uma cópia que nunca foi restaurada é só uma esperança. Para cada tarefa de cópia o painel:

1. escolhe a cópia mais recente (no destino mais rápido: o disco local primeiro, depois servidor remoto, depois nuvem);
2. restaura-a numa pasta temporária, com `restic restore --verify` (o restic confere cada ficheiro com as somas guardadas na cópia).
   Se a cópia inteira não couber no espaço livre, restaura as bases de dados e configuração e uma amostra dos ficheiros;
3. confirma que cada ficheiro existe e tem o tamanho certo e, para os ficheiros que não mudaram desde a cópia, que a soma SHA-256 é igual
   à do original no disco;
4. carrega cada base de dados numa base temporária `xdc_restore_test_*` do mesmo motor (PostgreSQL ou MariaDB, no servidor ou no
   container de onde veio) e conta as linhas por tabela; no PostgreSQL compara com as linhas que o ficheiro da cópia diz ter;
5. apaga tudo (pasta e bases temporárias) e guarda um relatório. Se algo falhar, envia um alerta.

Nada do servidor é substituído: o teste nunca toca nos ficheiros nem nas bases de dados reais."""
import hashlib
import json
import os
import random
import re
import secrets
import shutil
import subprocess
import time
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from . import backups, backupsets, store, system

router = APIRouter(prefix='/api/backup/restore-test')
DEFAULT = {'enabled': False, 'every': 'monthly', 'day': 1, 'weekday': 6, 'at': '05:00', 'hours': 6}
PREFIX = 'xdc_restore_test_'
SAMPLE_FILES = 300            # ficheiros da amostra, quando a cópia inteira não cabe
HASH_FILES = 120              # ficheiros comparados por soma SHA-256 com o original
MAX_BUDGET = 20 * 1024 ** 3   # nunca mais de 20 GB restaurados num teste
STALE_DAYS = 45


def _core():
    from . import app
    return app


def config():
    return {**DEFAULT, **(store.setting('restoretest:config') or {})}


def last():
    return store.setting('restoretest:last')


def history():
    return store.setting('restoretest:history', []) or []


# ---------------------------------------------------------------- escolher o que restaurar
RANK = {'local': 0, 'remote': 1, 'cloud': 2}


def pick_destination(t):
    """O destino mais rápido desta tarefa: um teste mensal não deve gastar o tráfego da nuvem se houver um disco com a mesma cópia."""
    rows = backupsets.task_destinations(t)
    return min(rows, key=lambda d: RANK[backupsets.category(d['kind'])]) if rows else None


def latest_snapshot(dest, tag):
    rows = json.loads(backupsets.restic(dest, 'snapshots', '--json', '--tag', tag, '--latest', '1', timeout=600) or '[]')
    return rows[-1] if rows else None


def parse_ls(output):
    """Saída de `restic ls --json`: a primeira linha é a cópia, as outras são ficheiros e pastas."""
    nodes = []
    for line in (output or '').splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if item.get('struct_type') == 'snapshot' or 'path' not in item:
            continue
        if item.get('type') == 'file':
            nodes.append({'path': item['path'], 'size': int(item.get('size') or 0), 'mtime': item.get('mtime')})
    return nodes


def is_staging(path):
    return '/backup-staging/' in path


def choose(nodes, budget, seed):
    """Tudo, se couber; senão as bases de dados e a configuração (sempre) e uma amostra estável dos outros ficheiros."""
    total = sum(n['size'] for n in nodes)
    if total <= budget:
        return 'full', nodes
    must = [n for n in nodes if is_staging(n['path'])]
    used = sum(n['size'] for n in must)
    if used > budget:
        raise RuntimeError(f'Não há espaço livre para restaurar as bases de dados desta cópia ({backupsets._size(used)} precisos).')
    others = [n for n in nodes if not is_staging(n['path'])]
    random.Random(seed).shuffle(others)
    picked = []
    for n in others:
        if len(picked) >= SAMPLE_FILES:
            break
        if used + n['size'] <= budget:
            picked.append(n)
            used += n['size']
    return 'sample', must + picked


def glob_escape(path):
    """O `--include` do restic é um padrão: um ficheiro chamado «a[1].txt» tem de ser escrito à letra."""
    return re.sub(r'([\\*?\[])', r'\\\1', path)


def budget_for(folder):
    try:
        free = shutil.disk_usage(folder).free
    except OSError:
        free = 0
    return max(0, min(MAX_BUDGET, int(free * 0.4)))


# ---------------------------------------------------------------- verificar ficheiros
def _mtime(value):
    """mtime do restic (RFC 3339 com nanossegundos) em segundos."""
    if not value:
        return None
    text = re.sub(r'(\.\d{6})\d+', r'\1', value.replace('Z', '+00:00'))
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def verify_files(target, chosen, seed):
    """Cada ficheiro escolhido tem de existir com o tamanho certo. Os que não mudaram desde a cópia comparam-se por SHA-256 com o original."""
    problems, size = [], 0
    for n in chosen:
        restored = Path(target) / n['path'].lstrip('/')
        if not restored.is_file():
            problems.append(f"Ficheiro em falta no restauro: {n['path']}")
            continue
        got = restored.stat().st_size
        size += got
        if got != n['size']:
            problems.append(f"Tamanho diferente em {n['path']}: {got} em vez de {n['size']} bytes")
    candidates = [n for n in chosen if not is_staging(n['path'])]
    random.Random(seed).shuffle(candidates)
    compared = matched = 0
    for n in candidates:
        if compared >= HASH_FILES:
            break
        original, restored = Path(n['path']), Path(target) / n['path'].lstrip('/')
        stamp = _mtime(n['mtime'])
        try:
            st = original.stat()
        except OSError:
            continue
        if not restored.is_file() or st.st_size != n['size'] or stamp is None or abs(st.st_mtime - stamp) > 1:
            continue                                   # mudou desde a cópia: não há com que comparar
        compared += 1
        if sha256(original) == sha256(restored):
            matched += 1
        else:
            problems.append(f"Soma SHA-256 diferente do original em {n['path']}")
    return {'files': len(chosen), 'bytes': size, 'hashes_compared': compared, 'hashes_matched': matched}, problems


# ---------------------------------------------------------------- bases de dados
def expected_rows(path):
    """Linhas por tabela que um dump do PostgreSQL diz conter (blocos COPY … FROM stdin; terminados em «\\.»)."""
    counts, current = {}, None
    with open(path, 'r', encoding='utf-8', errors='replace') as handle:
        for line in handle:
            if current is None:
                m = re.match(r'^COPY (\S+)(?: \(.*\))? FROM stdin;$', line.rstrip('\n'))
                if m:
                    current = m[1]
                    counts[current] = 0
            elif line.rstrip('\n') == '\\.':
                current = None
            else:
                counts[current] += 1
    return counts


def expected_tables(path):
    """Tabelas que um dump do MariaDB/MySQL cria."""
    found = []
    with open(path, 'r', encoding='utf-8', errors='replace') as handle:
        for line in handle:
            m = re.match(r'^CREATE TABLE `((?:[^`]|``)+)`', line)
            if m:
                found.append(m[1].replace('``', '`'))
    return found


def engines():
    """Onde cada base pode ser carregada: (motor, instância) → container e utilizador, a partir do inventário atual."""
    places = {}
    if shutil.which('psql'):
        places[('postgres', 'host')] = {'engine': 'PostgreSQL', 'container': None, 'user': None}
    if shutil.which('mariadb') or shutil.which('mysql'):
        places[('mariadb', 'host')] = {'engine': 'MariaDB / MySQL', 'container': None, 'user': None}
    for d in system.databases():
        if d.get('container') and not d.get('error'):
            kind = 'postgres' if d['engine'] == 'PostgreSQL' else 'mariadb'
            places.setdefault((kind, backupsets._safe_name(d.get('instance') or 'host')), {'engine': d['engine'], 'container': d['container'], 'user': d.get('user')})
    return places


def _pg(place, *args):
    if place['container']:
        return ['docker', 'exec', place['container'], *args[:1], '-U', place['user'] or 'postgres', *args[1:]]
    return ['runuser', '-u', 'postgres', '--', *args]


def _my(place, sql):
    if place['container']:
        from . import dbexplorer
        return ['docker', 'exec', place['container'], 'sh', '-c', dbexplorer.MARIADB_IN_CONTAINER, 'sh', '--batch', '--skip-column-names', '-e', sql]
    return [shutil.which('mariadb') or 'mysql', '--batch', '--skip-column-names', '-e', sql]


def _run(args, stdin=None, timeout=1800):
    try:
        result = subprocess.run(args, stdin=stdin, capture_output=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(str(exc)) from exc
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).decode(errors='replace').strip()[-600:])
    return result.stdout.decode(errors='replace')


def create_db(place, name):
    if place['engine'] == 'PostgreSQL':
        _run(_pg(place, 'createdb', name), timeout=120)
    else:
        _run(_my(place, f'CREATE DATABASE `{name}`'), timeout=120)


def drop_db(place, name):
    if not name.startswith(PREFIX):
        raise RuntimeError('Recusado: só se apagam bases temporárias de teste.')
    if place['engine'] == 'PostgreSQL':
        _run(_pg(place, 'dropdb', '--if-exists', name), timeout=300)
    else:
        _run(_my(place, f'DROP DATABASE IF EXISTS `{name}`'), timeout=300)


def count_rows(place, name):
    """Linhas exatas por tabela da base temporária."""
    out = {}
    if place['engine'] == 'PostgreSQL':
        listing = _run(_pg(place, 'psql', '-X', '-At', '-d', name, '-c',
                           "SELECT quote_ident(schemaname)||'.'||quote_ident(tablename) FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema') ORDER BY 1 LIMIT 500"), timeout=300)
        tables = [t for t in listing.splitlines() if t.strip()]
        for chunk in range(0, len(tables), 50):
            sql = ' UNION ALL '.join(f"SELECT '{t.replace(chr(39), chr(39) * 2)}', count(*) FROM {t}" for t in tables[chunk:chunk + 50])
            for line in _run(_pg(place, 'psql', '-X', '-At', '-F', '\t', '-d', name, '-c', sql), timeout=1800).splitlines():
                table, _, n = line.rpartition('\t')
                out[table] = int(n)
        return out
    listing = _run(_my(place, f"SELECT table_name FROM information_schema.tables WHERE table_schema='{name}' AND table_type='BASE TABLE' ORDER BY 1 LIMIT 500"), timeout=300)
    tables = [t for t in listing.splitlines() if t.strip()]
    for chunk in range(0, len(tables), 50):
        sql = ' UNION ALL '.join(f"SELECT '{t.replace(chr(39), chr(39) * 2)}', COUNT(*) FROM `{name}`.`{t.replace('`', '``')}`" for t in tables[chunk:chunk + 50])
        for line in _run(_my(place, sql), timeout=1800).splitlines():
            table, _, n = line.rpartition('\t')
            out[table] = int(n)
    return out


def test_database(dump, places, log):
    """Carrega um dump numa base temporária do mesmo motor, conta as linhas e apaga a base. Devolve o resultado (nunca levanta)."""
    parts = dump.name[:-4].split('--')
    if len(parts) != 3:
        return None
    kind, instance, database = parts
    if database in backupsets.VIRTUAL_SCHEMAS:
        return None         # cópias antigas ainda as tinham: são vistas do motor, não se repõem
    row ={'database': database, 'engine': kind, 'instance': instance, 'sha256': sha256(dump)[:16], 'size': dump.stat().st_size}
    place = places.get((kind, instance)) or (places.get((kind, 'host')) if instance == 'host' else None)
    if not place:
        log(f'· {database}: motor {kind} ({instance}) não está disponível neste servidor; só o ficheiro foi verificado.')
        return {**row, 'ok': None, 'detail': 'Motor não disponível: só o ficheiro foi verificado.'}
    name = PREFIX + secrets.token_hex(4)
    created = False
    try:
        create_db(place, name)
        created = True
        with dump.open('rb') as handle:
            _run(backups.restore_command(place['engine'], name, place['container'], place['user']), stdin=handle, timeout=3600)
        counts = count_rows(place, name)
        row.update(tables=len(counts), rows=sum(counts.values()))
        problems = []
        if kind == 'postgres':
            wanted = expected_rows(dump)
            row['expected_rows'] = sum(wanted.values())
            for table, n in wanted.items():
                if counts.get(table) != n:
                    problems.append(f'{table}: {counts.get(table)} linhas em vez de {n}')
        else:
            missing = [t for t in expected_tables(dump) if t not in counts]
            problems += [f'tabela {t} em falta' for t in missing]
        row.update(ok=not problems, detail='; '.join(problems[:8]))
        log(f"{'✓' if not problems else '✗'} {database}: {row['tables']} tabelas, {row['rows']} linhas" + (f' — {row["detail"]}' if problems else ''))
    except RuntimeError as exc:
        row.update(ok=False, detail=backupsets.friendly(str(exc))[:500])
        log(f'✗ {database}: não carregou numa base temporária: {row["detail"]}')
    finally:
        if created:
            try:
                drop_db(place, name)
            except RuntimeError as exc:
                log(f'Aviso: a base temporária {name} não foi apagada ({exc}). Apaga-a à mão.')
    return row


# ---------------------------------------------------------------- o teste
def work_folder():
    path = store.DATA / 'restore-test'
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def test_task(t, log):
    dest = pick_destination(t)
    out = {'task': t['name'], 'task_id': t['id'], 'problems': [], 'databases': []}
    if not dest:
        out.update(ok=False, problems=['A tarefa não tem nenhum destino ativo.'])
        return out
    out['destination'] = dest['name']
    snap = latest_snapshot(dest, t['tag'])
    if not snap:
        out.update(ok=None, problems=['Ainda não há nenhuma cópia desta tarefa.'])
        log(f"· «{t['name']}»: ainda não há cópias para testar.")
        return out
    sid = snap.get('short_id') or snap['id'][:8]
    out.update(snapshot=sid, snapshot_time=snap.get('time'))
    log(f"▶ «{t['name']}»: cópia {sid} de {snap.get('time', '?')[:16].replace('T', ' ')} em «{dest['name']}»")
    nodes = parse_ls(backupsets.restic(dest, 'ls', '--json', sid, timeout=1800))
    target = work_folder() / f"{t['id']}-{sid}-{secrets.token_hex(3)}"
    try:
        mode, chosen = choose(nodes, budget_for(work_folder()), sid)
        out['mode'] = mode
        log(f"  A restaurar {'a cópia inteira' if mode == 'full' else 'as bases de dados e uma amostra de ficheiros'}: {len(chosen)} ficheiros, {backupsets._size(sum(n['size'] for n in chosen))}…")
        args = ['restore', sid, '--target', str(target), '--verify']
        if mode == 'sample':
            for n in chosen:
                args += ['--include', glob_escape(n['path'])]
        backupsets.restic(dest, *args, timeout=6 * 3600)
        stats, problems = verify_files(target, chosen, sid)
        out.update(stats)
        out['problems'] += problems
        log(f"  Ficheiros: {stats['files']} conferidos ({backupsets._size(stats['bytes'])}); somas SHA-256 iguais ao original: {stats['hashes_matched']} de {stats['hashes_compared']}.")
        dumps = sorted(p for p in target.rglob('*.sql') if '/databases/' in p.as_posix() and is_staging(p.as_posix()))
        if dumps:
            places = engines()
            for dump in dumps:
                row = test_database(dump, places, log)
                if row:
                    out['databases'].append(row)
                    if row['ok'] is False:
                        out['problems'].append(f"Base {row['database']}: {row['detail']}")
    except RuntimeError as exc:
        out['problems'].append(str(exc)[:600])
        log(f'✗ {exc}')
    finally:
        shutil.rmtree(target, ignore_errors=True)
    out['ok'] = not out['problems']
    return out


def run(log=print, task_id=None):
    if not backupsets.tools()['restic']:
        raise RuntimeError('O restic não está instalado. Instala-o em Definições → Backups.')
    chosen = [backupsets.task(task_id)] if task_id else [t for t in backupsets.tasks() if t['destinations']]
    if not chosen:
        raise RuntimeError('Não há tarefas de cópia para testar.')
    started = time.time()
    shutil.rmtree(work_folder(), ignore_errors=True)        # restos de um teste interrompido
    results = []
    try:
        for t in chosen:
            try:
                results.append(test_task(t, log))
            except RuntimeError as exc:
                results.append({'task': t['name'], 'task_id': t['id'], 'ok': False, 'problems': [str(exc)[:600]], 'databases': []})
                log(f"✗ «{t['name']}»: {exc}")
    finally:
        shutil.rmtree(work_folder(), ignore_errors=True)
    tested = [r for r in results if r.get('ok') is not None]
    ok = bool(tested) and all(r['ok'] for r in tested)
    report = {'time': started, 'seconds': round(time.time() - started, 1), 'ok': ok, 'tasks': results,
              'files': sum(r.get('files', 0) for r in results), 'bytes': sum(r.get('bytes', 0) for r in results),
              'databases': sum(len(r['databases']) for r in results)}
    if not tested:
        report.update(ok=False, error='Nenhuma tarefa tinha cópias para testar.')
    store.set_setting('restoretest:last', report)
    store.set_setting('restoretest:history', ([report] + history())[:12])
    store.audit('backup.restore_test', 'ok' if report['ok'] else 'falhou')
    if not report['ok']:
        _warn(report)
        log('✗ O restauro de teste falhou. Vê os problemas acima.')
        raise RuntimeError('O restauro de teste falhou.')
    log(f"✓ Restauro de teste concluído em {int(report['seconds'])} s: {report['files']} ficheiros e {report['databases']} bases de dados recuperados e conferidos. Tudo foi apagado.")


def _warn(report):
    try:
        from . import alerts, notify
        cfg = alerts.config()
        if cfg.get('enabled'):
            lines = [f"{r['task']}: {'; '.join(r['problems'][:3])}" for r in report['tasks'] if r.get('problems')]
            subject, why = 'O restauro de teste das cópias falhou', '\n'.join(lines) or report.get('error') or ''
            alerts.dispatch(subject, why or 'Consulta Definições → Backups.', cfg, 'danger', event=notify.event('backup', subject, 'Uma cópia que não se restaura não protege nada.', 'danger', error=why))
    except Exception:
        pass


# ---------------------------------------------------------------- agenda e resumo
def due(now=None):
    cfg = config()
    if not cfg['enabled']:
        return False
    previous = (last() or {}).get('time', 0)
    return max(previous, cfg.get('armed', 0)) < backupsets.slots({**cfg, 'enabled': True}, now or time.time())[0]


def tick():
    """De minuto a minuto: põe o teste na fila quando chega a hora (e só se não houver uma cópia a correr)."""
    if not system.LINUX or not due():
        return False
    if backupsets._busy.locked():
        return False
    cfg = config()
    store.set_setting('restoretest:config', {**cfg, 'armed': time.time()})
    try:
        _core().enqueue('backup.restore_test', lambda log: run(log), unique=True)
    except HTTPException:
        store.set_setting('restoretest:config', cfg)
        return False
    return True


def summary(now=None):
    """Para a Visão geral, o assistente e Definições → Backups: «Último restauro testado: há X dias, OK»."""
    now = now or time.time()
    cfg, report = config(), last()
    out = {'enabled': cfg['enabled'], 'every': cfg['every'], 'last': None, 'ok': None, 'days': None, 'stale': True,
           'next': backupsets.slots({**cfg, 'enabled': True}, now)[1] if cfg['enabled'] else None}
    if report:
        days = int((now - report['time']) // 86400)
        out.update(last=report['time'], ok=report['ok'], days=days, stale=days > STALE_DAYS)
    return out


# ---------------------------------------------------------------- rotas
@router.get('')
def restore_test_get():
    return {'config': config(), 'summary': summary(), 'last': last(), 'history': [{k: h.get(k) for k in ('time', 'ok', 'seconds', 'files', 'databases')} for h in history()],
            'running': _core().running_job('backup.restore_test')}


class ConfigIn(BaseModel):
    enabled: bool = True
    every: str = Field('monthly', pattern=r'^(weekly|monthly)$')
    day: int = Field(1, ge=1, le=28)
    weekday: int = Field(6, ge=0, le=6)
    at: str = Field('05:00', pattern=r'^([01]\d|2[0-3]):[0-5]\d$')


@router.post('')
def restore_test_config(data: ConfigIn):
    value = data.model_dump()
    store.set_setting('restoretest:config', {**value, 'armed': time.time()})
    store.audit('backup.restore_test.config', f"{'ativo' if data.enabled else 'desligado'} · {data.every}")
    return restore_test_get()


class RunIn(BaseModel):
    task: str | None = Field(None, pattern=r'^([0-9a-f]{8}|main)$')


@router.post('/run')
def restore_test_run(data: RunIn | None = None):
    system.require_linux()
    task_id = data.task if data else None
    if task_id:
        backupsets.task(task_id)
    if not backupsets.tasks():
        raise HTTPException(409, 'Cria primeiro uma tarefa de cópia em Definições → Backups.')
    return _core().enqueue('backup.restore_test', lambda log: run(log, task_id), unique=True)
