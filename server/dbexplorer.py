# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:d1105ef3fcdd4b9c - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Explorador de bases de dados: PostgreSQL e MariaDB/MySQL, no próprio sistema ou dentro de containers Docker.

A «chave» do motor identifica onde corre: `postgresql`, `mariadb`, `postgresql@nome-do-container`. As palavras-passe de um
container nunca saem dele (o cliente MariaDB lê-as do ambiente do próprio container). Tudo o que altera dados fica na
auditoria, e eliminar uma tabela ou coluna faz primeiro um dump da tabela."""
import csv
import io
import json
import re
import shutil
import subprocess
import time

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from . import store, system

router = APIRouter(prefix='/api/db')
KEY = re.compile(r'(postgresql|mariadb)(?:@([A-Za-z0-9][A-Za-z0-9_.-]{0,127}))?')
NAME = re.compile(r'[^\x00-\x1f]{1,63}')
NEW_NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,62}')
NULL = '\x02NULL'
csv.field_size_limit(2 ** 31 - 1)      # uma célula pode ter megabytes (JSON, texto longo); o limite normal (128 KB) dava erro 500
CELL_LIMIT = 4000                     # o navegador recebe só o início de uma célula grande; o resto pede-se à parte
# cliente dentro do container: a palavra-passe de root vem do ambiente do container e não aparece em lado nenhum
MARIADB_IN_CONTAINER = ('export MYSQL_PWD="${MARIADB_ROOT_PASSWORD:-$MYSQL_ROOT_PASSWORD}"; '
                        'c="$(command -v mariadb || command -v mysql)"; exec "$c" -uroot "$@"')


def _core():
    from . import app
    return app


def execute(args, stdin=None, timeout=45):
    try:
        result = subprocess.run(args, input=stdin, capture_output=True, text=True, errors='replace', timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(str(exc)) from exc
    if result.returncode:
        raise RuntimeError((result.stderr or result.stdout).strip()[-1500:] or f'Comando terminou com código {result.returncode}')
    return result.stdout


class Target:
    def __init__(self, engine, db, container=None, user='postgres'):
        self.engine, self.db, self.container, self.user = engine, db, container, user

    @property
    def pg(self):
        return self.engine == 'postgresql'

    @property
    def key(self):
        return self.engine + (f'@{self.container}' if self.container else '')

    def client(self):
        if self.pg:
            base = ['docker', 'exec', '-i', self.container, 'psql', '-U', self.user] if self.container else ['runuser', '-u', 'postgres', '--', 'psql']
            return base + ['-X', '-q', '-v', 'ON_ERROR_STOP=1', '-d', self.db]
        if self.container:
            base = ['docker', 'exec', '-i', self.container, 'sh', '-c', MARIADB_IN_CONTAINER, 'sh']
        else:
            base = [shutil.which('mariadb') or shutil.which('mysql') or 'mysql']
        return base + ['--binary-mode', '--batch', '--default-character-set=utf8mb4', '-D', self.db]

    def query(self, sql, read_only=True):
        """Executa SQL e devolve (colunas, linhas). NULL chega como None."""
        sql = sql.strip()
        if read_only and escapes_read_only(sql, self.pg):
            raise RuntimeError('Em modo só de leitura não se pode terminar a transação nem mudar o modo de leitura (COMMIT, SET … TRANSACTION, '
                               'set_config…). Ativa «Permitir escrita» se precisas mesmo disso.')
        if self.pg:
            if sql.startswith('\\'):
                raise RuntimeError('Os comandos do cliente psql (começados por \\) não são permitidos. Escreve SQL.')
            args = self.client() + ['--csv', '-P', 'null=' + NULL, '-c', "SET statement_timeout = '30s'"]
            if read_only:
                args += ['-c', 'SET default_transaction_read_only = on']
            return parse_csv(execute(args + ['-c', sql]))
        prefix = 'SET SESSION max_statement_time=30;\n' + ('SET SESSION TRANSACTION READ ONLY;\n' if read_only else '')
        return parse_batch(execute(self.client(), stdin=prefix + sql.rstrip(';') + ';\n'))

    def script(self, statements):
        """Instruções de alteração, pela entrada padrão (nada na lista de processos); para na primeira falha."""
        text = '\n'.join(s.rstrip(';') + ';' for s in statements) + '\n'
        if self.pg:
            return execute(self.client() + ['--single-transaction'], stdin=text, timeout=120)
        return execute(self.client(), stdin=text, timeout=120)

    def dump(self, schema, table):
        if self.pg:
            tool = ['docker', 'exec', self.container, 'pg_dump', '-U', self.user] if self.container else ['runuser', '-u', 'postgres', '--', 'pg_dump']
            return execute(tool + ['-t', f'{self.ident(schema)}.{self.ident(table)}', '--', self.db], timeout=900)
        if self.container:
            return execute(container_dump(self.container, self.db) + [table], timeout=900)
        return execute([shutil.which('mariadb-dump') or 'mysqldump', '--', self.db, table], timeout=900)

    def ident(self, name):
        if not NAME.fullmatch(name or ''):
            raise HTTPException(400, 'Nome de tabela ou coluna inválido.')
        return '"' + name.replace('"', '""') + '"' if self.pg else '`' + name.replace('`', '``') + '`'

    def literal(self, value):
        if value is None:
            return 'NULL'
        if isinstance(value, bool):
            return ('TRUE' if value else 'FALSE')
        if isinstance(value, (int, float)):
            return repr(value)
        text = str(value)
        if '\x00' in text:
            raise HTTPException(400, 'Os valores não podem conter o carácter nulo.')
        if not self.pg:
            text = text.replace('\\', '\\\\')
        return "'" + text.replace("'", "''") + "'"

    def table_ref(self, schema, table):
        return f'{self.ident(schema)}.{self.ident(table)}' if self.pg else self.ident(table)


# o modo só de leitura é uma propriedade da sessão/transação: sem este filtro, «SET default_transaction_read_only = off; COMMIT; DELETE …»
# (ou «SET SESSION TRANSACTION READ WRITE» no MariaDB) saía dele. Os textos entre aspas e os comentários não contam.
READ_ONLY_ESCAPE = re.compile(r'(?:^|;)\s*(?:COMMIT|ROLLBACK|ABORT|END|BEGIN|START\s+TRANSACTION|SAVEPOINT|RELEASE|RESET|DISCARD|SET\s+(?:SESSION\s+|LOCAL\s+|GLOBAL\s+|@@)?'
                              r'(?:CHARACTERISTICS|TRANSACTION|default_transaction_read_only|transaction_read_only|tx_read_only|ROLE|SESSION\s+AUTHORIZATION)'
                              r'|DO|CALL|PREPARE|EXECUTE|LOCK|COPY|LOAD|HANDLER|XA)\b|\bset_config\s*\(', re.I)


def escapes_read_only(sql, pg=True):
    comments = r'--[^\n]*|/\*.*?\*/' + ('' if pg else r'|#[^\n]*')
    strings = r"\b[Ee]'(?:[^'\\]|''|\\.)*'|'(?:[^']|'')*'" if pg else r"'(?:[^'\\]|''|\\.)*'"
    plain = re.sub(strings + r"|\"(?:[^\"]|\"\")*\"|`(?:[^`]|``)*`|" + comments + r"|\$(\w*)\$.*?\$\1\$", ' ', sql, flags=re.S)
    return bool(READ_ONLY_ESCAPE.search(plain))


def parse_csv(text):
    rows = [r for r in csv.reader(io.StringIO(text)) if r]
    if not rows:
        return [], []
    return rows[0], [[None if v == NULL else v for v in r] for r in rows[1:]]


def parse_batch(text):
    lines = [l for l in text.split('\n') if l]
    if not lines:
        return [], []
    unescape = lambda v: re.sub(r'\\(.)', lambda m: {'n': '\n', 't': '\t', '0': '\0'}.get(m[1], m[1]), v)
    return lines[0].split('\t'), [[None if v == 'NULL' else unescape(v) for v in l.split('\t')] for l in lines[1:]]


def split_key(key):
    m = KEY.fullmatch(key or '')
    if not m:
        raise HTTPException(400, 'Motor sem explorador: usa postgresql ou mariadb.')
    return m[1], m[2]


_seen = {'at': 0.0, 'rows': []}


def forget():
    _seen['at'] = 0.0


def _match(rows, engine, container, database):
    for d in rows:
        label = str(d.get('engine', '')).lower()
        if d.get('error') or not label.startswith('postgres' if engine == 'postgresql' else 'maria'):
            continue
        if (d.get('instance') if d.get('container') else None) != container:
            continue
        if database is None or d.get('name') == database:
            return d
    return None


def instance(engine, container, database=None):
    """A entrada do inventário que corresponde ao pedido (só se trabalha em bases que o painel detetou).
    O inventário é guardado por uns segundos para que paginar uma tabela não volte a inspecionar o Docker."""
    found = _match(_seen['rows'], engine, container, database) if time.monotonic() - _seen['at'] < 15 else None
    if not found:
        _seen.update(at=time.monotonic(), rows=system.databases())
        found = _match(_seen['rows'], engine, container, database)
    if not found:
        raise HTTPException(404, 'Base de dados não encontrada neste servidor.')
    return found


def container_dump(container, database, *options):
    script = MARIADB_IN_CONTAINER.replace('command -v mariadb || command -v mysql', 'command -v mariadb-dump || command -v mysqldump')
    return ['docker', 'exec', container, 'sh', '-c', script, 'sh', *options, '--', database]


def container_restore(container, database):
    return ['docker', 'exec', '-i', container, 'sh', '-c', MARIADB_IN_CONTAINER, 'sh', '--binary-mode', '-D', database]


def target(key, database):
    """Motor + base de dados validados contra o inventário."""
    engine, container = split_key(key)
    system.require_linux()
    found = instance(engine, container, database)
    return Target(engine, database, container, found.get('user') or 'postgres')


def _safe(callback):
    try:
        return callback()
    except (RuntimeError, csv.Error) as exc:
        raise HTTPException(400, str(exc))


def clip(rows):
    """Corta células muito grandes e diz quais foram: [linha, coluna, tamanho real]."""
    clipped = []
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            if value is not None and len(value) > CELL_LIMIT:
                clipped.append([i, j, len(value)])
                row[j] = value[:CELL_LIMIT]
    return clipped


def _records(t, sql):
    cols, rows = _safe(lambda: t.query(sql))
    return [dict(zip(cols, r)) for r in rows]


# ---------------------------------------------------------------- leitura
@router.get('/{key}/{db}/tables')
def tables(key: str, db: str):
    t = target(key, db)
    if t.pg:
        sql = ("SELECT n.nspname AS schema, c.relname AS name, CASE WHEN c.relkind IN ('v','m') THEN 'view' ELSE 'table' END AS kind, "
               "GREATEST(c.reltuples,0)::bigint AS rows, pg_total_relation_size(c.oid) AS size, "
               "(SELECT count(*) FROM pg_index i WHERE i.indrelid=c.oid) AS indexes, "
               "(SELECT count(*) FROM pg_attribute a WHERE a.attrelid=c.oid AND a.attnum>0 AND NOT a.attisdropped) AS columns "
               "FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE c.relkind IN ('r','p','v','m') "
               "AND n.nspname NOT IN ('pg_catalog','information_schema') AND n.nspname NOT LIKE 'pg\\_%' ORDER BY 1, 2")
    else:
        sql = ("SELECT t.table_schema AS `schema`, t.table_name AS name, IF(t.table_type='VIEW','view','table') AS kind, t.table_rows AS `rows`, "
               "COALESCE(t.data_length+t.index_length,0) AS size, "
               "(SELECT count(DISTINCT s.index_name) FROM information_schema.statistics s WHERE s.table_schema=t.table_schema AND s.table_name=t.table_name) AS indexes, "
               "(SELECT count(*) FROM information_schema.columns c WHERE c.table_schema=t.table_schema AND c.table_name=t.table_name) AS `columns` "
               f"FROM information_schema.tables t WHERE t.table_schema={t.literal(db)} ORDER BY 2")
    number = lambda v: int(float(v)) if v not in (None, '') else 0
    return [{'schema': r['schema'], 'name': r['name'], 'kind': r['kind'], 'rows': number(r['rows']), 'size': number(r['size']),
             'indexes': number(r['indexes']), 'columns': number(r['columns'])} for r in _records(t, sql)]


def columns_of(t, schema, table):
    if t.pg:
        regclass = t.literal(t.table_ref(schema, table)) + '::regclass'
        sql = ("SELECT a.attname AS name, format_type(a.atttypid,a.atttypmod) AS type, NOT a.attnotnull AS nullable, "
               "pg_get_expr(d.adbin,d.adrelid) AS dflt, a.attidentity <> '' AS identity, "
               "EXISTS(SELECT 1 FROM pg_index i WHERE i.indrelid=a.attrelid AND i.indisprimary AND a.attnum=ANY(i.indkey)) AS pk, "
               "EXISTS(SELECT 1 FROM pg_index i WHERE i.indrelid=a.attrelid AND i.indisunique AND NOT i.indisprimary AND a.attnum=ANY(i.indkey)) AS uniq "
               f"FROM pg_attribute a LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum WHERE a.attrelid={regclass} "
               "AND a.attnum>0 AND NOT a.attisdropped ORDER BY a.attnum")
        yes = lambda v: v == 't'
        return [{'name': r['name'], 'type': r['type'], 'nullable': yes(r['nullable']), 'default': r['dflt'], 'pk': yes(r['pk']),
                 'unique': yes(r['uniq']), 'auto': yes(r['identity']) or str(r['dflt'] or '').startswith('nextval(')} for r in _records(t, sql)]
    sql = ("SELECT column_name AS name, column_type AS type, is_nullable AS nullable, column_default AS dflt, column_key AS ckey, extra AS extra "
           f"FROM information_schema.columns WHERE table_schema={t.literal(t.db)} AND table_name={t.literal(table)} ORDER BY ordinal_position")
    return [{'name': r['name'], 'type': r['type'], 'nullable': r['nullable'] == 'YES', 'default': r['dflt'], 'pk': r['ckey'] == 'PRI',
             'unique': r['ckey'] == 'UNI', 'auto': 'auto_increment' in (r['extra'] or '')} for r in _records(t, sql)]


@router.get('/{key}/{db}/structure')
def structure(key: str, db: str, table: str, schema: str = 'public'):
    t = target(key, db)
    columns = columns_of(t, schema, table)
    if not columns:
        raise HTTPException(404, 'Tabela não encontrada.')
    if t.pg:
        regclass = t.literal(t.table_ref(schema, table)) + '::regclass'
        indexes = _records(t, f'SELECT indexname AS name, indexdef AS definition FROM pg_indexes WHERE schemaname={t.literal(schema)} AND tablename={t.literal(table)} ORDER BY 1')
        keys = _records(t, f"SELECT conname AS name, pg_get_constraintdef(oid) AS definition FROM pg_constraint WHERE conrelid={regclass} AND contype='f' ORDER BY 1")
    else:
        where = f'table_schema={t.literal(db)} AND table_name={t.literal(table)}'
        indexes = _records(t, f"SELECT index_name AS name, GROUP_CONCAT(column_name ORDER BY seq_in_index) AS definition FROM information_schema.statistics WHERE {where} GROUP BY index_name")
        keys = _records(t, "SELECT constraint_name AS name, CONCAT(column_name, ' → ', referenced_table_name, '(', referenced_column_name, ')') AS definition "
                           f"FROM information_schema.key_column_usage WHERE {where} AND referenced_table_name IS NOT NULL")
    return {'schema': schema, 'table': table, 'columns': columns, 'indexes': indexes, 'foreign_keys': keys}


@router.get('/{key}/{db}/rows')
def rows(key: str, db: str, table: str, schema: str = 'public', page: int = 0, size: int = 50, sort: str = '', dir: str = 'asc', q: str = ''):
    t = target(key, db)
    columns = columns_of(t, schema, table)
    if not columns:
        raise HTTPException(404, 'Tabela não encontrada.')
    names = [c['name'] for c in columns]
    size, page = max(10, min(size, 200)), max(0, page)
    ref, where = t.table_ref(schema, table), ''
    if q.strip():
        needle = t.literal('%' + q.strip()[:200].replace('!', '!!').replace('%', '!%').replace('_', '!_') + '%')
        match = (lambda n: f"{t.ident(n)}::text ILIKE {needle} ESCAPE '!'") if t.pg else (lambda n: f"CAST({t.ident(n)} AS CHAR) LIKE {needle} ESCAPE '!'")
        where = ' WHERE ' + ' OR '.join(match(n) for n in names)
    order = sort if sort in names else next((c['name'] for c in columns if c['pk']), '')
    direction = 'DESC' if dir == 'desc' else 'ASC'
    ordering = f' ORDER BY {t.ident(order)} {direction}' if order else ''
    listing = ', '.join(t.ident(n) for n in names)
    _, data = _safe(lambda: t.query(f'SELECT {listing} FROM {ref}{where}{ordering} LIMIT {size} OFFSET {page * size}'))
    _, count = _safe(lambda: t.query(f'SELECT count(*) FROM {ref}{where}'))
    clipped = clip(data)
    return {'columns': columns, 'rows': data, 'clipped': clipped, 'total': int(count[0][0]) if count else 0, 'page': page, 'size': size, 'sort': order, 'dir': direction.lower()}


@router.get('/{key}/{db}/cell')
def cell(key: str, db: str, table: str, column: str, pk: str, schema: str = 'public'):
    """O conteúdo completo de uma célula grande, identificada pela chave primária (pk é um objeto JSON)."""
    t = target(key, db)
    columns = columns_of(t, schema, table)
    primary = {c['name'] for c in columns if c['pk']}
    try:
        wanted = json.loads(pk)
    except ValueError:
        raise HTTPException(400, 'Chave inválida.')
    if column not in {c['name'] for c in columns}:
        raise HTTPException(404, 'Coluna não encontrada.')
    if not primary or not isinstance(wanted, dict) or set(wanted) != primary or not all(isinstance(v, (str, int, float, bool)) for v in wanted.values()):
        raise HTTPException(409, 'Para ler a célula completa a tabela precisa de chave primária.')
    _, found = _safe(lambda: t.query(f'SELECT {t.ident(column)} FROM {t.table_ref(schema, table)} WHERE {_where(t, wanted)} LIMIT 1'))
    if not found:
        raise HTTPException(404, 'A linha já não existe.')
    store.audit('db.cell.read', f'{key}/{db}.{table}.{column}')
    return PlainTextResponse(found[0][0] or '', headers={'Content-Disposition': f'attachment; filename="{re.sub(r"[^A-Za-z0-9_-]", "_", column)[:40]}.txt"'})


class Query(BaseModel):
    sql: str = Field(min_length=1, max_length=20_000)
    write: bool = False


@router.post('/{key}/{db}/query')
def run_query(key: str, db: str, data: Query):
    t = target(key, db)
    started = time.monotonic()
    if data.write:
        with _core().operation_lock:
            columns, found = _safe(lambda: t.query(data.sql, read_only=False))
    else:
        columns, found = _safe(lambda: t.query(data.sql))
    store.audit('db.query.write' if data.write else 'db.query', f'{key}/{db}: {data.sql[:160]}')
    shown = found[:1000]
    clipped = clip(shown)
    return {'columns': columns, 'rows': shown, 'clipped': clipped, 'ms': round((time.monotonic() - started) * 1000), 'truncated': len(found) > 1000}


# ---------------------------------------------------------------- linhas
class RowIn(BaseModel):
    schema_name: str = Field('public', alias='schema')
    table: str
    values: dict[str, str | int | float | bool | None] = Field(default_factory=dict, max_length=200)
    key: dict[str, str | int | float | bool | None] = Field(default_factory=dict, max_length=32)


def _prepare(key, db, data, need_key):
    t = target(key, db)
    columns = columns_of(t, data.schema_name, data.table)
    names = {c['name'] for c in columns}
    primary = {c['name'] for c in columns if c['pk']}
    if not columns:
        raise HTTPException(404, 'Tabela não encontrada.')
    if set(data.values) - names:
        raise HTTPException(400, 'Coluna desconhecida.')
    if need_key and (not primary or set(data.key) != primary or any(v is None for v in data.key.values())):
        raise HTTPException(409, 'Para alterar ou eliminar uma linha a tabela precisa de chave primária.')
    return t, t.table_ref(data.schema_name, data.table)


def _change(t, statement):
    """Altera exatamente uma linha e confirma quantas mudaram."""
    if t.pg:
        _, found = _safe(lambda: t.query(f'WITH changed AS ({statement} RETURNING 1) SELECT count(*) FROM changed', read_only=False))
    else:
        _, found = _safe(lambda: t.query(f'{statement}; SELECT ROW_COUNT()', read_only=False))
    return int(found[-1][0]) if found else 0


def _where(t, key):
    return ' AND '.join(f'{t.ident(k)} = {t.literal(v)}' for k, v in key.items())


@router.post('/{key}/{db}/rows')
def row_insert(key: str, db: str, data: RowIn):
    t, ref = _prepare(key, db, data, False)
    with _core().operation_lock:
        if data.values:
            statement = f"INSERT INTO {ref} ({', '.join(t.ident(k) for k in data.values)}) VALUES ({', '.join(t.literal(v) for v in data.values.values())})"
        else:
            statement = f'INSERT INTO {ref} DEFAULT VALUES' if t.pg else f'INSERT INTO {ref} () VALUES ()'
        _safe(lambda: t.script([statement]))
    store.audit('db.row.insert', f'{key}/{db}.{data.table}')
    return {'ok': True}


@router.put('/{key}/{db}/rows')
def row_update(key: str, db: str, data: RowIn):
    t, ref = _prepare(key, db, data, True)
    if not data.values:
        raise HTTPException(400, 'Sem alterações.')
    with _core().operation_lock:
        changed = _change(t, f"UPDATE {ref} SET {', '.join(f'{t.ident(k)} = {t.literal(v)}' for k, v in data.values.items())} WHERE {_where(t, data.key)}")
    store.audit('db.row.update', f'{key}/{db}.{data.table} · {data.key}')
    return {'changed': changed}


@router.delete('/{key}/{db}/rows')
def row_delete(key: str, db: str, data: RowIn):
    t, ref = _prepare(key, db, data, True)
    with _core().operation_lock:
        changed = _change(t, f'DELETE FROM {ref} WHERE {_where(t, data.key)}')
    store.audit('db.row.delete', f'{key}/{db}.{data.table} · {data.key}')
    return {'changed': changed}


# ---------------------------------------------------------------- estrutura
TYPES = {
    'id': ('bigint GENERATED BY DEFAULT AS IDENTITY', 'BIGINT AUTO_INCREMENT'),
    'integer': ('integer', 'INT'), 'bigint': ('bigint', 'BIGINT'), 'decimal': ('numeric(14,2)', 'DECIMAL(14,2)'),
    'double': ('double precision', 'DOUBLE'), 'text': ('text', 'TEXT'), 'varchar': ('varchar(255)', 'VARCHAR(255)'),
    'boolean': ('boolean', 'TINYINT(1)'), 'date': ('date', 'DATE'), 'datetime': ('timestamptz', 'DATETIME'),
    'uuid': ('uuid', 'CHAR(36)'), 'json': ('jsonb', 'JSON'),
}


class Column(BaseModel):
    name: str = Field(max_length=63)
    type: str = 'text'
    nullable: bool = True
    primary: bool = False
    unique: bool = False
    default: str = Field('', max_length=200)
    references: str = Field('', max_length=130)  # «tabela.coluna»


def column_sql(t, c: Column, schema='public'):
    if not NEW_NAME.fullmatch(c.name):
        raise HTTPException(400, f'Nome de coluna inválido: «{c.name}». Usa letras, números e _.')
    if c.type not in TYPES:
        raise HTTPException(400, 'Tipo de coluna desconhecido.')
    parts = [t.ident(c.name), TYPES[c.type][0 if t.pg else 1]]
    if not c.nullable or c.primary:
        parts.append('NOT NULL')
    value = c.default.strip()
    if value and c.type != 'id':
        if value.lower() in {'now', 'now()'} and c.type in {'date', 'datetime'}:
            parts.append('DEFAULT ' + ('CURRENT_DATE' if c.type == 'date' else 'CURRENT_TIMESTAMP'))
        elif value.lower() == 'uuid' and c.type == 'uuid':
            parts.append('DEFAULT ' + ('gen_random_uuid()' if t.pg else '(UUID())'))
        elif value.lower() in {'true', 'false'} and c.type == 'boolean':
            parts.append('DEFAULT ' + value.upper())
        else:
            parts.append('DEFAULT ' + t.literal(value))
    if c.unique and not c.primary:
        parts.append('UNIQUE')
    reference = None
    if c.references:
        table, _, column = c.references.partition('.')
        if not column:
            raise HTTPException(400, 'Referência no formato tabela.coluna.')
        reference = f'FOREIGN KEY ({t.ident(c.name)}) REFERENCES {t.table_ref(schema, table)} ({t.ident(column)})'
    return ' '.join(parts), reference


class TableIn(BaseModel):
    schema_name: str = Field('public', alias='schema')
    name: str = Field(max_length=63)
    columns: list[Column] = Field(min_length=1, max_length=80)
    preview: bool = False


def create_table_sql(t, data: TableIn):
    if not NEW_NAME.fullmatch(data.name):
        raise HTTPException(400, 'Nome de tabela inválido. Usa letras, números e _.')
    names = [c.name.lower() for c in data.columns]
    if len(set(names)) != len(names):
        raise HTTPException(400, 'Há colunas com o mesmo nome.')
    built = [column_sql(t, c, data.schema_name) for c in data.columns]
    lines = [b[0] for b in built]
    primary = [c.name for c in data.columns if c.primary]
    if any(c.type == 'id' and not c.primary for c in data.columns) and not t.pg:
        raise HTTPException(400, 'Em MariaDB a coluna automática tem de ser a chave primária.')
    if primary:
        lines.append(f"PRIMARY KEY ({', '.join(t.ident(n) for n in primary)})")
    lines += [b[1] for b in built if b[1]]
    body = ',\n  '.join(lines)
    return f'CREATE TABLE {t.table_ref(data.schema_name, data.name)} (\n  {body}\n)'


@router.post('/{key}/{db}/tables')
def table_create(key: str, db: str, data: TableIn):
    t = target(key, db)
    sql = create_table_sql(t, data)
    if data.preview:
        return {'sql': sql + ';'}
    with _core().operation_lock:
        _safe(lambda: t.script([sql]))
    store.audit('db.table.create', f'{key}/{db}.{data.name}')
    return {'ok': True, 'sql': sql + ';'}


class ColumnIn(BaseModel):
    schema_name: str = Field('public', alias='schema')
    table: str
    column: Column


@router.post('/{key}/{db}/columns')
def column_add(key: str, db: str, data: ColumnIn):
    t = target(key, db)
    if data.column.primary or data.column.type == 'id':
        raise HTTPException(400, 'A chave primária define-se ao criar a tabela.')
    if not data.column.nullable and not data.column.default.strip():
        raise HTTPException(400, 'Uma coluna obrigatória numa tabela existente precisa de valor por omissão.')
    definition, reference = column_sql(t, data.column, data.schema_name)
    ref = t.table_ref(data.schema_name, data.table)
    statements = [f'ALTER TABLE {ref} ADD COLUMN {definition}'] + ([f'ALTER TABLE {ref} ADD {reference}'] if reference else [])
    with _core().operation_lock:
        _safe(lambda: t.script(statements))
    store.audit('db.column.add', f'{key}/{db}.{data.table}.{data.column.name}')
    return {'ok': True}


class DropIn(BaseModel):
    schema_name: str = Field('public', alias='schema')
    table: str
    column: str = ''
    confirm: str


def _backup(t, schema, table, log):
    root = store.DATA / 'backups'
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    safe = re.sub(r'[^\w.-]', '_', f'{t.db}-{table}')
    path = root / f'{safe}-before-drop-{time.strftime("%Y%m%d-%H%M%S")}.sql'
    path.write_text(t.dump(schema, table), encoding='utf-8')
    path.chmod(0o600)
    log(f'Backup {path.name} criado.')


SYSTEM_DBS = {'postgres', 'template0', 'template1', 'mysql', 'information_schema', 'performance_schema', 'sys'}


class ResetIn(BaseModel):
    confirm: str


def dump_database(t):
    """Dump SQL da base inteira (estrutura e dados)."""
    if t.pg:
        tool = ['docker', 'exec', t.container, 'pg_dump', '-U', t.user] if t.container else ['runuser', '-u', 'postgres', '--', 'pg_dump']
        return execute(tool + ['--no-owner', '--', t.db], timeout=1800)
    if t.container:
        return execute(container_dump(t.container, t.db, '--single-transaction', '--routines'), timeout=1800)
    return execute([shutil.which('mariadb-dump') or 'mysqldump', '--single-transaction', '--routines', '--', t.db], timeout=1800)


def reset_statements(t, rows):
    """Esvazia todas as tabelas (não as vistas) e repõe os contadores automáticos; a estrutura fica."""
    names = [t.table_ref(r['schema'], r['name']) for r in rows if r['kind'] == 'table']
    if not names:
        return []
    if t.pg:
        return [f"TRUNCATE TABLE {', '.join(names)} RESTART IDENTITY CASCADE"]
    return ['SET FOREIGN_KEY_CHECKS=0', *[f'TRUNCATE TABLE {n}' for n in names], 'SET FOREIGN_KEY_CHECKS=1']


@router.post('/{key}/{db}/reset')
def reset(key: str, db: str, data: ResetIn):
    """Repor a base de dados: apaga todos os dados de todas as tabelas, mantém a estrutura (tabelas, colunas, índices,
    relações) e os utilizadores. Antes, guarda um dump completo nos backups."""
    if db in SYSTEM_DBS:
        raise HTTPException(400, 'As bases de dados do sistema não se podem repor.')
    if data.confirm != db:
        raise HTTPException(400, 'Escreve o nome exato da base de dados para confirmar.')
    t = target(key, db)
    rows = tables(key, db)

    def perform(log):
        from . import backups
        log('A guardar uma cópia completa antes de apagar os dados…')
        if backups.NAME.fullmatch(db):         # a cópia que a página de Backups sabe repor por cima da base esvaziada
            path = backups.dump('PostgreSQL' if t.pg else 'MariaDB/MySQL', db, t.container, t.user, prefix=f'{db}-before-reset', log=lambda m: None)
        else:
            path = backups.root() / f"{re.sub(r'[^\w.-]', '_', db)}-before-reset-{time.strftime('%Y%m%d-%H%M%S')}.sql"
            path.write_text(dump_database(t), encoding='utf-8')
            path.chmod(0o600)
        log(f'Backup {path.name} criado ({path.stat().st_size / 1048576:.1f} MB). Podes descarregá-lo em Bases de dados → Backups.')
        statements = reset_statements(t, rows)
        if not statements:
            log('A base de dados não tem tabelas: nada para apagar.')
            return
        t.script(statements)
        count = sum(1 for r in rows if r['kind'] == 'table')
        log(f'✓ {count} tabelas esvaziadas e contadores repostos. A estrutura e os utilizadores ficaram.')
    store.audit('db.reset', f'{key}/{db}')
    return _core().enqueue(f'database.reset.{key}.{db}', perform, unique=True)


@router.post('/{key}/{db}/drop')
def drop(key: str, db: str, data: DropIn):
    """Elimina uma tabela ou uma coluna, sempre depois de guardar um dump da tabela."""
    t = target(key, db)
    expected = data.column or data.table
    if data.confirm != expected:
        raise HTTPException(400, 'Escreve o nome exato para confirmar.')
    ref = t.table_ref(data.schema_name, data.table)
    statement = f'ALTER TABLE {ref} DROP COLUMN {t.ident(data.column)}' if data.column else f'DROP TABLE {ref}'

    def perform(log):
        _backup(t, data.schema_name, data.table, log)
        t.script([statement])
        log(f"{'Coluna ' + data.column if data.column else 'Tabela ' + data.table} eliminada.")
    store.audit('db.column.drop' if data.column else 'db.table.drop', f'{key}/{db}.{data.table}' + (f'.{data.column}' if data.column else ''))
    return _core().enqueue(f'database.drop.{db}.{expected}', perform)
