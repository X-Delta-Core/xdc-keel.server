# XDC Keel - (c) 2026 X Delta Core - XDC-SIG:0f9f087798a7b631 - XDC Source-Available License 1.0: free to use, no modification, no resale - github.com/X-Delta-Core/xdc-keel.server
"""O Nginx não lê .htaccess. Um site PHP/estático vindo da Hostinger (Apache/LiteSpeed) usa-o para esconder pastas internas
(config, dados, src) e responder 404 a caminhos como /admin: sem tradução, essas pastas ficavam públicas no servidor.

Só se traduzem as regras de bloqueio, que são seguras e mecânicas:
- `RewriteRule ^pasta(/|$) - [F]`             → 403
- `RewriteRule ^(a|b)(/|$) - [R=404]`         → 404
- `<FilesMatch "regex"> … Require all denied` / `Deny from all` → 403
- um .htaccess com `Require all denied` / `Deny from all` numa subpasta → a pasta inteira dá 403
HTTPS, front controller (index.php) e cache já são feitos pelo painel e pela Cloudflare; o resto é ignorado."""
import re
from pathlib import Path

SEGMENT = re.compile(r'[A-Za-z0-9_.-]{1,80}')
RULE = re.compile(r'^\s*RewriteRule\s+\^(?P<pat>\S+?)\s+-\s+\[(?P<flags>[^\]]+)\]', re.I | re.M)
FILES = re.compile(r'<FilesMatch\s+"(?P<rx>[^"]{1,200})"\s*>(?P<body>.*?)</FilesMatch>', re.I | re.S)
DENY = re.compile(r'^\s*(Require\s+all\s+denied|Deny\s+from\s+all)\s*$', re.I | re.M)
SKIP_DIRS = {'node_modules', 'vendor', '.git', 'cache', '_blob'}


def _names(pattern):
    """`app(/|$)` → ['app']; `(admin|painel)(/|$)` → ['admin', 'painel']. Outros padrões não se traduzem (None)."""
    m = re.fullmatch(r'\(?(?P<alt>[A-Za-z0-9_.|-]+)\)?(?:\(/\|\$\)|/\?|/|\$)?', pattern)
    if not m:
        return None
    names = m['alt'].split('|')
    return names if all(SEGMENT.fullmatch(n) and n not in {'.', '..'} for n in names) else None


def _status(flags):
    flags = flags.replace(' ', '').upper().split(',')
    if 'F' in flags:
        return 403
    gone = next((f for f in flags if re.fullmatch(r'R=(403|404|410)', f)), None) or ('G' in flags and 'R=410')
    return int(gone[2:]) if gone else None


def rules(text, prefix='/'):
    """Lista de (tipo, alvo, estado): ('dir', '/app', 403) ou ('regex', '^(\\.env)$', 403)."""
    out = []
    for m in RULE.finditer(text or ''):
        status, names = _status(m['flags']), _names(m['pat'])
        if status and names:
            out += [('dir', prefix + n, status) for n in names]
    for m in FILES.finditer(text or ''):
        if DENY.search(m['body']):
            try:
                re.compile(m['rx'])
            except re.error:
                continue
            if '"' not in m['rx'] and '{' not in m['rx'] and ';' not in m['rx'] and m['rx'].isprintable():
                out.append(('regex', m['rx'], 403))
    return out


def collect(public: Path, depth=3):
    """Regras de todos os .htaccess da pasta pública (raiz e subpastas, até `depth` níveis)."""
    found = []
    root = public / '.htaccess'
    if root.is_file():
        found += rules(root.read_text(errors='replace'))
    for path in sorted(public.rglob('.htaccess')):
        rel = path.parent.relative_to(public)
        if path == root or len(rel.parts) > depth or SKIP_DIRS & set(rel.parts):
            continue
        text = path.read_text(errors='replace')
        prefix = '/' + rel.as_posix()
        # bloqueio total da pasta (sem FilesMatch à volta): a pasta inteira fica fechada
        if DENY.search(FILES.sub('', text)):
            found.append(('dir', prefix, 403))
        found += rules(text, prefix + '/')
    seen, out = set(), []
    for item in found:
        if item[:2] not in seen:
            seen.add(item[:2])
            out.append(item)
    return out


PLAIN = re.compile(r'[A-Za-z0-9_./~-]+')


def _quoted(path):
    """O nome da pasta vem do site e entra no ficheiro do Nginx: fora do habitual vai entre aspas e escapado, para ser sempre um nome e
    nunca uma regra. Com caracteres de controlo recusa-se: saltar a pasta deixava público o que o .htaccess fechava."""
    if re.search(r'[\x00-\x1f\x7f]', path):
        raise RuntimeError(f'O .htaccess fecha uma pasta com um nome inválido ({path[:80]!r}). Muda-lhe o nome e publica de novo.')
    return path if PLAIN.fullmatch(path) else '"' + path.replace('\\', '\\\\').replace('"', '\\"') + '"'


def nginx(items):
    """Blocos location. `^~` ganha às regex (incluindo a do PHP): nem um .php dentro de uma pasta bloqueada corre."""
    lines = []
    for kind, target, status in items:
        if kind == 'dir':
            lines.append(f'location = {_quoted(target)} {{ return {status}; }}\n    location ^~ {_quoted(target + "/")} {{ return {status}; }}')
        else:
            pattern = target.lstrip('^').rstrip('$')
            lines.append(f'location ~ "(^|/){pattern}$" {{ return {status}; }}')
    return ('# regras de bloqueio traduzidas do .htaccess\n    ' + '\n    '.join(lines)) if lines else ''
