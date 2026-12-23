# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:c2ce1e24bcf8645c - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""Variáveis de ambiente de um projeto (`shared/.env`).

O ficheiro vive só no servidor, com permissões 600 e dono o utilizador isolado do próprio projeto. A API nunca devolve valores:
só os nomes. As variáveis são lidas pelo systemd (e pelo Docker Compose) e, por serem do projeto, também pela própria aplicação."""
import os
import re
import secrets
import tempfile
from pathlib import Path

NAME = re.compile(r'[A-Za-z_][A-Za-z0-9_]{0,99}')
# definidas pelo painel em cada serviço (ou perigosas): não podem vir do ficheiro
MANAGED = {'PORT', 'HOST', 'NODE_ENV', 'PATH', 'HOME', 'LD_PRELOAD', 'LD_LIBRARY_PATH', 'ASPNETCORE_URLS'}
# prefixos que as ferramentas de frontend embutem no JavaScript: são públicas por definição e o build precisa delas
PUBLIC_PREFIXES = ('VITE_', 'REACT_APP_', 'NEXT_PUBLIC_', 'NUXT_PUBLIC_', 'PUBLIC_')
LIMIT = 200
MAX_VALUE = 8192
GENERATORS = {'hex32': lambda: secrets.token_hex(32), 'password': lambda: secrets.token_urlsafe(24), 'base64': lambda: secrets.token_urlsafe(48)}


def _unquote(raw):
    raw = raw.strip()
    if len(raw) >= 2 and raw[0] == raw[-1] == "'":
        return raw[1:-1]
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        return re.sub(r'\\(["\\])', r'\1', raw[1:-1])
    return raw


def parse(text):
    """Lê o formato habitual de um .env: comentários, `export`, aspas. Devolve {nome: valor} pela ordem do ficheiro."""
    values = {}
    for number, line in enumerate(str(text or '').splitlines(), 1):
        line = line.strip().lstrip('﻿')
        if not line or line.startswith('#'):
            continue
        line = re.sub(r'^export\s+', '', line)
        name, found, raw = line.partition('=')
        name = name.strip()
        if not found or not NAME.fullmatch(name):
            raise ValueError(f'Linha {number}: usa NOME=valor (nomes com letras, números e _).')
        raw = raw.strip()
        if raw and raw[0] not in '"\'':
            raw = re.split(r'\s+#', raw, maxsplit=1)[0]   # comentário no fim da linha
        values[name] = _unquote(raw)
    return values


def line(name, value):
    # entre plicas nada é interpretado (JSON, barras, aspas): é o formato que o systemd e o dotenv leem da mesma maneira
    if "'" not in value and ('"' in value or '\\' in value):
        return f"{name}='{value}'"
    escaped = value.replace('\\', '\\\\').replace('"', '\\"')
    return f'{name}="{escaped}"'


def check(name, value):
    if not NAME.fullmatch(str(name)) or not isinstance(value, str) or len(value) > MAX_VALUE or any(c in value for c in '\n\r\x00'):
        raise ValueError('Variáveis inválidas: nomes com letras, números e _ (ex.: ConnectionStrings__Default) e valores numa única linha.')
    if name.upper() in MANAGED:
        raise ValueError(f'{name} é gerida pelo sistema e não pode ser alterada.')


def _lenient(text):
    """Como `parse`, mas uma linha estranha (escrita à mão no servidor) é saltada em vez de esconder o ficheiro inteiro."""
    values = {}
    for raw in str(text or '').splitlines():
        try:
            values.update(parse(raw))
        except ValueError:
            continue
    return values


def read(path: Path):
    if not path.is_file() or path.is_symlink():
        return {}
    # antes só se viam as linhas NOME=valor exatas: `export X=1`, `X = 1` ou `X=1 # nota` ficavam de fora da lista
    return _lenient(path.read_text(errors='replace'))


def write(path: Path, values, keep=None):
    """`keep`: variáveis geridas pelo painel que já estavam no ficheiro (escritas à mão). Ficam como estavam, sem bloquear o resto."""
    keep = {k: v for k, v in (keep or {}).items() if k not in values}
    if len(values) + len(keep) > LIMIT:
        raise ValueError(f'Máximo de {LIMIT} variáveis.')
    for name, value in values.items():
        check(name, value)
    fd, temporary = tempfile.mkstemp(prefix='.env-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as file:
            file.write(''.join(line(name, re.sub(r'[\r\n\x00]', ' ', value)) + '\n' for name, value in keep.items()))
            file.write(''.join(line(name, value) + '\n' for name, value in values.items()))
        # o mkstemp já o cria só para o dono (0600); acertar de novo pelo nome seguiria uma ligação posta entretanto pelo site
        Path(temporary).replace(path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def managed(name):
    return name.upper() in MANAGED


def merged(current, set_values=None, remove=(), dotenv='', generate=None):
    """Aplica alterações a um conjunto de variáveis. Num texto colado, as geridas pelo painel são ignoradas (e devolvidas)."""
    out, skipped = dict(current), []
    for name, value in parse(dotenv).items():
        if name.upper() in MANAGED:
            skipped.append(name)
        else:
            out[name] = value
    out.update(set_values or {})
    for name, kind in (generate or {}).items():
        if kind not in GENERATORS:
            raise ValueError('Tipo de segredo desconhecido.')
        if out.get(name):
            raise ValueError(f'{name} já tem valor: apaga-a primeiro se queres mesmo gerar outra (dados cifrados com a antiga ficam ilegíveis).')
        out[name] = GENERATORS[kind]()
    for name in remove or ():
        out.pop(name, None)
    return out, skipped


def public(values):
    """As variáveis de frontend, as únicas passadas ao processo de build."""
    return {k: v for k, v in values.items() if k.startswith(PUBLIC_PREFIXES)}
